"""P2 relocation: the frozen window map, unit recompilation, edit rewriting.

Design sections 5 and 6 own this module.  The fenestra r31 base cannot
host the fork's category-3 units at their own addresses (the shutter
sound window collides with fenestra's lut_menu, the sp-af family with
its z8_disp_lib/ext_menu/primary banks, the heif/area families with the
C64 and cjk_ext_2 banks), so every category-3 unit is recompiled at a
new window and the compose edits are rewritten under the same map.

Two primitives, deliberately separate:

relocate(overrides)  Recompiles units through the vendored
                     z8patch.compiled.compile_unit() with SPECS
                     placements patched in memory (load() is bypassed
                     on purpose: its source mode compares against the
                     frozen recipe hashes, which a moved unit can never
                     match).  Each recompiled unit then gets the
                     address-dependent byte rewrites the fork's
                     assembler-linker does not perform: branch targets
                     that point into an old window follow their family,
                     MOVZ/MOVK immediates that assemble an old-window
                     address are re-sliced, absolute pointer words move
                     with the unit, and four pinned sites carry their
                     own asserted rewrites (the spaf-core MOVZ self
                     references and their LDR pool offsets, the
                     area-quick MOVK, the shutter-sound back-jump to
                     the chain target T1).

map_edits(edits, mapping)
                     Rewrites the collected compose edits under the
                     window map, applying the three rules of design
                     section 7 step 3: B/BL words are re-encoded when
                     their site moves or their target follows a family;
                     MOVZ/MOVK pairs that assemble one address across
                     separate edits are rewritten together; 4-byte
                     aligned data values that point into an old window
                     shift with it (which covers the data-mirror 64-bit
                     pointers).

The two paths agree byte-for-byte on every unit whose compose placement
is the raw unit bytes (the integration test asserts this).  The
placement bytes Task 7/8 must apply come from two sources, and
windows.json names the right one per unit in units[].placement_source:
units_relocated/ for fourteen units -- including spaf-core (its LDR
pool offsets only exist in the recompiled unit) and shuttersound (the
T1 back-jump and the replay-slot fill) -- and the mapped compose
placement edit for the three units the fork post-processes at compose
time (opengate's 632-word tier-table patching, heif-format's drive
redirects and template fills, area-quick's quick-record fill); the
window rules carry those edits' address-sensitive parts, so the mapped
placement is the complete byte set for them.

Artifacts: windows.json (the frozen map with every relocated unit's
base, limit, bytes, sha256, entry table and placement source) and
units_relocated/<name> (the recompiled unit bytes; extension-less so
the repository's *.bin ignore rule does not hide them).

Only the standard library and the vendored tree are imported.
"""
from __future__ import annotations

import hashlib
import json
import os
import struct
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import bundle

HERE = Path(__file__).resolve().parent
UNITS_DIR = HERE / 'units_relocated'
WINDOWS_PATH = HERE / 'windows.json'

BASE = bundle.BASE
# The loader-copy bound of design section 5: every relocated window
# must end strictly below it (the C64 and font banks start there).
BOUND = 0x40B50000
# The data mirror (z8patch/image.py): RAM 0xA02808000 rides at EG
# offsets [0x4B13000, 0x4DC0000).  Edit offsets in that band are mirror
# records; the 64-bit pointer rule counts them separately.
MIRROR_OFF, MIRROR_END = 0x4B13000, 0x4DC0000
MIRROR_VA = (BASE + MIRROR_OFF, BASE + MIRROR_END)

# The fenestra chain target (reference/facts.json chain 0x4032E130:
# the Stage 1 branch to live_ui_menu_text).  The shutter-sound label
# hook's back-jump is retargeted here so the 0x4032E130 chain runs
# shutter sound -> fenestra -> spaf (design section 9).
T1 = 0x401EC470

# The canonical window map (design section 5, category 3).  Each entry
# maps old [lo, hi) to new [lo, hi); a family may carry several
# segments with independent deltas.
WINDOWS: dict[str, list[tuple[int, int, int, int]]] = {
    # The shutter-sound full window: the unit (0..0x5000), the RP/EP/CP
    # table pages (+0x5000/+0x6000/+0x7000), content to +0x7C69.  The
    # 32 KB window the six-group form frees by dropping video
    # orientation fits it exactly and touches neither the fenestra
    # occupancy (the movie hook at 0x40A02000) nor any other fork edit.
    'shuttersound': [(0x40981000, 0x40990000, 0x40A08000, 0x40A10000)],
    # The sp-af family compacts into the window between the video
    # pointer table end and quality's sites.  core keeps its nine
    # pinned entry offsets; text/menu/gate are independent islands
    # wired only through stock-site edits, so they pack page-tight.
    'spaf-core': [(0x401A0000, 0x401A8000, 0x40A31168, 0x40A31800)],
    'spaf-text': [(0x401A8000, 0x401AA000, 0x40A31800, 0x40A31A00)],
    'spaf-menu': [(0x401AA000, 0x401B2000, 0x40A31A00, 0x40A31E00)],
    'spaf-gate': [(0x401B2000, 0x401B4000, 0x40A31E00, 0x40A32000)],
    # arena + the Z9 producer slice + dualbox keep their relative
    # layout (the arena's baked BL into the slice follows the block).
    'spaf-arena-block': [(0x401E4000, 0x401E5DB0, 0x40A32000, 0x40A33DB0)],
    # heif: v0.5.1's region A, vacating the C64 bank.
    'heif-region': [(0x40B70000, 0x40B72000, 0x40AF8000, 0x40AFA000)],
    # area: v0.5.1's regions B and C, vacating the C64 and cjk_ext_2
    # banks.  Region B reuses the gap inside the log family's zone
    # (its own edits leave 0x40B10D08..0x40B20000 free).
    'area-region': [(0x40B7C000, 0x40B85000, 0x40B12000, 0x40B1B000),
                    (0x40B90000, 0x40B97000, 0x40AF0000, 0x40AF7000)],
    # opengate stays at its cave; only the Q3 stash flag moves.
    'opengate': [(0x40960000, 0x40970000, 0x40960000, 0x40970000)],
}

# The SPECS field overrides that place each unit inside its window.
# compile_unit() copies the spec at call time, so patching SPECS in
# memory while it runs is enough; nothing in the vendored tree is
# modified on disk.
UNIT_OVERRIDES: dict[str, dict[str, Any]] = {
    'shuttersound': dict(cave=0x40A08000, limit=0x40A0D000),
    'spaf-core': dict(asm_base=0x40A31168, limit=0x40A31800),
    'spaf-text': dict(asm_base=0x40A31800, limit=0x40A31A00),
    'spaf-menu': dict(asm_base=0x40A31A00, limit=0x40A31E00),
    'spaf-gate': dict(asm_base=0x40A31E00, limit=0x40A32000),
    'spaf-arena': dict(asm_base=0x40A32000, limit=0x40A32500),
    'spaf-dualbox': dict(asm_base=0x40A33D50, limit=0x40A33DB0),
    'heif-format': dict(asm_base=0x40AF8000, limit=0x40AF98D0),
    'heif-capture': dict(asm_base=0x40AF98D0, limit=0x40AF9950),
    'heif-srgb': dict(asm_base=0x40AF9950, limit=0x40AF9A00),
    'heif-drive': dict(asm_base=0x40AF9B00, limit=0x40AF9D00),
    'heif-icc': dict(asm_base=0x40AF9D00, limit=0x40AFA000),
    'area-formula': dict(asm_base=0x40B13800, limit=0x40B14000),
    'area-sizes': dict(asm_base=0x40B18000, limit=0x40B1A000),
    'area-thumbnail': dict(asm_base=0x40AF1200, limit=0x40AF1400),
    'area-quick': dict(asm_base=0x40AF1800, limit=0x40AF2000),
    'opengate': dict(flags=[]),      # built from the vendored flags below
}

# The unit membership of each family (windows.json records it).
UNIT_FAMILY: dict[str, str] = {
    'shuttersound': 'shuttersound',
    'spaf-core': 'spaf-core', 'spaf-text': 'spaf-text',
    'spaf-menu': 'spaf-menu', 'spaf-gate': 'spaf-gate',
    'spaf-arena': 'spaf-arena-block', 'spaf-dualbox': 'spaf-arena-block',
    'heif-format': 'heif-region', 'heif-capture': 'heif-region',
    'heif-srgb': 'heif-region', 'heif-drive': 'heif-region',
    'heif-icc': 'heif-region',
    'area-formula': 'area-region', 'area-sizes': 'area-region',
    'area-thumbnail': 'area-region', 'area-quick': 'area-region',
    'opengate': 'opengate',
}

# The three units whose compose placement edit is not the raw unit
# bytes: the fork's patchers rewrite them at compose time (opengate's
# 632 words of tier tables and pointers, heif-format's six drive
# redirect branches and two template fills, area-quick's 26-word
# quick-record fill).  Their final placement bytes are the mapped
# compose placement edit, not the recompiled unit; windows.json records
# this per unit as placement_source = 'compose_placements' (every other
# unit reads 'units_relocated').
COMPOSE_PLACEMENT_UNITS = ('opengate', 'heif-format', 'area-quick')
PLACEMENT_SOURCE_COMPOSE = 'compose_placements'
PLACEMENT_SOURCE_RELOCATED = 'units_relocated'

# v0.5.1's region D: the Q3 stash RW alias moves 0xa0ff50000 ->
# 0xa0ff52000 (the fenestra cjk_ext_1 fix); the Q3 code/data/gui tables
# and both table VAs stay (design section 5, opengate row).
OPENGATE_Q3_FLAG = '-DQ3_STASH_RAM=0xa0ff52000'

# spaf-core pins: the two MOVZ self references load the unit's own
# 64 KiB floor and the two LDRs behind them read the pool at
# base + 0x5E0 (poll) and base + 0x5E8 (wait).  The LDR imm12 is
# scaled by 8, so the farthest pool word bounds the base's low half:
# low16 + 0x5E8 <= 0x7FF8.
CORE_MOVZ_WORD = 0xD2A80348            # movz x8,#0x401a,lsl #16
CORE_LDR_POLL = 0xF942F101             # ldr x1,[x8,#0x5e0]
CORE_LDR_WAIT = 0xF942F500             # ldr x0,[x8,#0x5e8]
CORE_POOL_POLL, CORE_POOL_WAIT = 0x5E0, 0x5E8

# area-quick pins: fill_list ends with the pair that loads the
# variants table 0x40B95000 (region C); the region delta keeps the low
# half so only the MOVK immediate changes.
QUICK_MOVZ_OFF, QUICK_MOVK_OFF = 0xD8, 0xDC
QUICK_MOVK_WORD = 0xF2A81721           # movk x1,#0x40b9,lsl #16
QUICK_VARIANTS_OLD = 0x40B95000

# shuttersound pin: the label hook's back-jump sits at +0x4724 (the
# original 0x40985724) and targets the stock continuation 0x4032E134;
# the chain design retargets it to T1.
BACKJUMP_STOCK_TARGET = 0x4032E134
BACKJUMP_OFFSET = 0x4724

# AArch64 shapes the value rules recognise.
_MOVZ, _MOVK = 0xD2800000, 0xF2800000
_WORD_MASK = 0xFF800000


def default_compiler() -> Path:
    """The official LLVM 19.1.7 binary the fork's CI used.

    NFP_AIO_CLANG overrides; otherwise the primary checkout's tools/
    tree behind this linked worktree (tools/ is untracked, so it only
    exists there).
    """
    override = os.environ.get('NFP_AIO_CLANG')
    if override:
        candidate = Path(override)
        if candidate.is_file():
            return candidate
    root = HERE.parents[4]
    try:
        common = subprocess.run(
            ['git', '-C', str(root), 'rev-parse', '--path-format=absolute',
             '--git-common-dir'],
            capture_output=True, text=True, check=True).stdout.strip()
        for parent in Path(common).parents:
            candidate = parent / 'tools/llvm-19.1.7/bin/clang'
            if candidate.is_file():
                return candidate
    except (OSError, subprocess.SubprocessError):
        pass
    raise FileNotFoundError(
        'LLVM 19.1.7 clang not found; set NFP_AIO_CLANG to its path')


# ---------------------------------------------------------------- segments

def windows_mapping(mapping: dict[str, Any] | None = None
                    ) -> dict[str, list[tuple[int, int, int, int]]]:
    """Normalize a mapping argument to {name: [(old, old_hi, new, new_hi)]}.

    A bare 4-tuple names one segment; a list names several.  Without an
    argument the canonical WINDOWS table is returned.
    """
    if mapping is None:
        return {name: list(segs) for name, segs in WINDOWS.items()}
    out = {}
    for name, value in mapping.items():
        segments = [tuple(seg) for seg in
                    (value if isinstance(value, list) else [value])]
        for old, old_hi, new, new_hi in segments:
            if not old < old_hi or not new < new_hi:
                raise ValueError(f'{name}: empty window segment {segments}')
        out[name] = segments
    return out


def _flat_segments(mapping: dict[str, list[tuple[int, int, int, int]]]
                   ) -> list[tuple[int, int, int, int]]:
    segments = [seg for segs in mapping.values() for seg in segs]
    for i, (a, b, _, _) in enumerate(segments):
        for c, d, _, _ in segments[i + 1:]:
            if a < d and c < b:
                raise ValueError(f'overlapping old windows {hex(a)}..{hex(b)} '
                                 f'and {hex(c)}..{hex(d)}')
    return segments


def segment_of(address: int,
               mapping: dict[str, Any] | None = None
               ) -> tuple[int, int, int, int] | None:
    """The (old, old_hi, new, new_hi) segment whose old window holds
    `address`, or None."""
    for seg in _flat_segments(windows_mapping(mapping)):
        if seg[0] <= address < seg[1]:
            return seg
    return None


def family_windows(mapping: dict[str, Any] | None = None
                   ) -> list[tuple[str, int, int]]:
    """(family, new_lo, new_hi) for every segment of the mapping."""
    return [(name, seg[2], seg[3])
            for name, segs in windows_mapping(mapping).items()
            for seg in segs]


def unit_segment(name: str) -> tuple[int, int, int, int]:
    """The mapping segment that owns `name`'s OLD base address."""
    bundle.ensure_vendor()
    from z8patch import compiled
    old_base = compiled.unit_base(name)
    seg = segment_of(old_base)
    if seg is None:
        raise ValueError(f'{name}: old base {old_base:#x} is in no window')
    return seg


def unit_family(name: str) -> str:
    """The family (WINDOWS key) a relocated unit belongs to."""
    return UNIT_FAMILY[name]


# ---------------------------------------------------------------- words

def _w(data: bytes | bytearray, offset: int) -> int:
    return struct.unpack_from('<I', data, offset)[0]


def _btarget(word: int, at: int) -> int:
    """Decode a B/BL word's target (imm26 is signed, word units)."""
    imm = word & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    return at + imm * 4


def _bencode(word: int, at: int, target: int) -> int:
    """Re-encode a B/BL word so it reaches `target` from VA `at`."""
    delta = target - at
    if delta % 4 or not -(1 << 27) <= delta < 1 << 27:
        raise ValueError(f'branch {at:#x} -> {target:#x} outside the '
                         '+-128 MiB window')
    return (word & 0xFC000000) | ((delta // 4) & 0x03FFFFFF)


def _branches(data: bytes | bytearray, base: int
              ) -> list[tuple[int, int, int]]:
    """(offset, word, target) of every B/BL word in `data` at `base`."""
    out = []
    for off in range(0, len(data) - 3, 4):
        word = _w(data, off)
        if word >> 26 in (0x05, 0x25):
            out.append((off, word, _btarget(word, base + off)))
    return out


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


# ------------------------------------------------- shared value planning

def _plan_value_rewrites(stream: list[tuple[int, int]],
                         segments: list[tuple[int, int, int, int]]
                         ) -> tuple[dict[int, int], dict[str, int]]:
    """Plan the MOVZ/MOVK and plain-value rewrites over a word stream.

    `stream` is (va, word) in ascending va order -- one unit's code, or
    the merged words of a whole edit list.  The returned plans map va
    to the word that must replace it:

    * a plain 4-byte-aligned value (data pointer, low half of a 64-bit
      pointer) that lands in an old window shifts with its family
      (values in [0x40000000, 0x40C00000) decode to unallocated
      instruction space, so no instruction word can collide);
    * a MOVZ whose own shifted half already assembles an old-window
      address (hw >= 1) is re-sliced -- the low bits it cannot carry
      move into the addressing that follows it (the spaf-core pool);
    * a MOVZ + same-register MOVK chain (within nine words, the
      vendored scanner's reach) that assembles an old-window address
      has every chain word re-sliced from the shifted address.
    """
    words = dict(stream)
    plans: dict[int, int] = {}
    stats = {'value_rewrites': 0, 'value_rewrites_qword': 0,
             'value_rewrites_data_mirror': 0, 'movz_rewrites': 0,
             'chain_rewrites': 0}

    def shift(value: int, at: int) -> int | None:
        for old, old_hi, new, _ in segments:
            if old <= value < old_hi:
                delta = new - old
                if delta == 0:
                    return None
                shifted = value + delta
                _require(0 < shifted < (1 << 32),
                         f'value {value:#x} at {at:#x} shifts to '
                         f'{shifted:#x}, outside the 32-bit image '
                         'address range')
                return shifted
        return None

    for va, word in stream:
        if word >> 26 in (0x05, 0x25):        # B/BL: the caller's rule
            continue
        if (word & _WORD_MASK) in (_MOVZ, _MOVK):
            continue
        shifted = shift(word, va)
        if shifted is not None:
            plans[va] = shifted
            stats['value_rewrites'] += 1
            if va % 8 == 0:
                stats['value_rewrites_qword'] += 1
            if MIRROR_VA[0] <= va < MIRROR_VA[1]:
                stats['value_rewrites_data_mirror'] += 1

    state: dict[int, tuple[list[tuple[int, int]], int, int]] = {}
    for va, word in stream:
        shape, reg = word & _WORD_MASK, word & 31
        hw, imm = (word >> 21) & 3, (word >> 5) & 0xFFFF
        if shape == _MOVZ:
            value = imm << (hw * 16)
            shifted = shift(value, va)
            if shifted is not None:
                plans[va] = (word & ~(0xFFFF << 5)) \
                    | ((shifted >> (hw * 16) & 0xFFFF) << 5)
                stats['movz_rewrites'] += 1
                state.pop(reg, None)
                continue
            state[reg] = ([(va, hw)], value, va)
        elif shape == _MOVK:
            held = state.get(reg)
            if held is not None and 0 < va - held[2] <= 36:
                positions, value, _ = held
                value = (value & ~(0xFFFF << hw * 16)) | (imm << hw * 16)
                positions = positions + [(va, hw)]
                shifted = shift(value, va)
                if shifted is not None:
                    for pva, phw in positions:
                        source = words[pva]
                        plans[pva] = (source & ~(0xFFFF << 5)) \
                            | ((shifted >> (phw * 16) & 0xFFFF) << 5)
                    stats['chain_rewrites'] += 1
                    state.pop(reg, None)
                else:
                    state[reg] = (positions, value, va)
            else:
                state.pop(reg, None)
    return plans, stats


# ---------------------------------------------------------------- relocate

@dataclass
class RelocatedUnit:
    """One recompiled unit at its new window.

    bytes    the placement bytes (the shutter-sound unit includes the
             replay-slot fill when relocate() got the stock EG).
    entries symbol -> VA (int), the registered entry table.
    base    the new placement base VA.
    limit   the new window limit (the placement ends at or below it).
    rewrites the applied byte rewrites, in order, as human notes.
    """
    name: str
    base: int
    limit: int
    bytes: bytearray
    entries: dict[str, int]
    rewrites: tuple[str, ...] = ()

    @property
    def end(self) -> int:
        return self.base + len(self.bytes)

    @property
    def sha256(self) -> str:
        return hashlib.sha256(bytes(self.bytes)).hexdigest()


def relocate(overrides: dict[str, dict[str, Any]] | None = None,
             mapping: dict[str, Any] | None = None,
             compiler: str | Path | None = None,
             stock_eg: bytes | None = None
             ) -> dict[str, RelocatedUnit]:
    """Recompile units with overridden SPECS placements.

    `overrides` patches the vendored z8patch.compiled.SPECS entries
    (asm_base/cave/limit/flags) in memory -- the vendored tree on disk
    stays untouched -- and each unit is then compiled through the
    fork's own compile_unit() (not load(): source mode would compare
    the moved bytes against the frozen recipe hashes).  Without an
    argument the canonical UNIT_OVERRIDES set runs, which relocates
    every category-3 unit of the design's section 5 table.

    `mapping` (default the canonical WINDOWS table) drives the
    address-dependent value rewrites.  `compiler` defaults to
    default_compiler().  `stock_eg` fills the shutter-sound unit's ten
    replay slots with their stock words when given.

    Returns {unit name: RelocatedUnit}.
    """
    bundle.ensure_vendor()
    from z8patch import compiled
    if overrides is None:
        overrides = UNIT_OVERRIDES
    segments = _flat_segments(windows_mapping(mapping))
    compiler = str(compiler) if compiler is not None else str(default_compiler())
    override_fields = {name: dict(fields) for name, fields in overrides.items()}
    if 'opengate' in override_fields and not override_fields['opengate'].get('flags'):
        override_fields['opengate'] = dict(
            override_fields['opengate'],
            flags=[flag if 'Q3_STASH_RAM' not in flag else OPENGATE_Q3_FLAG
                   for flag in compiled.SPECS['opengate']['flags']])

    units: dict[str, RelocatedUnit] = {}
    saved = {name: dict(compiled.SPECS[name]) for name in override_fields}
    try:
        for name, fields in override_fields.items():
            compiled.SPECS[name].update(fields)
        for name in override_fields:
            code, meta = compiled.compile_unit(name, compiler)
            entries = {k: int(v['va'], 16) for k, v in meta['symbols'].items()}
            base = compiled.unit_base(name)
            spec = compiled.SPECS[name]
            limit = spec.get('limit', 0x40970000 if name == 'opengate' else None)
            _require(limit is not None, f'{name}: SPECS carries no window limit')
            data = bytearray(code)
            rewrites: list[str] = []
            _apply_unit_rewrites(name, data, base, segments, rewrites)
            if name == 'shuttersound' and stock_eg is not None:
                from z8shuttersound import builder
                data = bytearray(builder.fill(bytes(data), entries, stock_eg))
                rewrites.append('filled the ten replay slots from the stock '
                                'image (z8shuttersound.builder.fill)')
            units[name] = RelocatedUnit(name, base, int(limit), data,
                                        entries, tuple(rewrites))
    finally:
        for name, spec in saved.items():
            compiled.SPECS[name].clear()
            compiled.SPECS[name].update(spec)
    return units


def _apply_unit_rewrites(name: str, data: bytearray, base: int,
                         segments: list[tuple[int, int, int, int]],
                         rewrites: list[str]) -> None:
    """The pinned rewrites first, then the generic address rules."""
    if name == 'spaf-core':
        _rewrite_core_pool(data, base, rewrites)
    if name == 'area-quick':
        _rewrite_quick_movk(data, segments, rewrites)
    if name == 'shuttersound':
        _rewrite_backjump(data, base, rewrites)

    # Generic rules over the recompiled words.  The word rules read
    # 4-byte-aligned positions; every unit base is page-aligned.
    _require(base % 4 == 0,
             f'{name}: base {base:#x} is not 4-byte aligned for the '
             'word rules')
    stream = [(base + off, _w(data, off))
              for off in range(0, len(data) - 3, 4)]
    plans, stats = _plan_value_rewrites(stream, segments)
    for va, new_word in plans.items():
        struct.pack_into('<I', data, va - base, new_word)
    if stats['value_rewrites'] or stats['movz_rewrites'] \
            or stats['chain_rewrites']:
        rewrites.append(
            'generic value rewrites: %d word shifts, %d lone MOVZ, %d '
            'MOVZ/MOVK chains' % (stats['value_rewrites'],
                                  stats['movz_rewrites'],
                                  stats['chain_rewrites']))
    for off, word, target in _branches(data, base):
        for old, old_hi, new, _ in segments:
            if old <= target < old_hi and new != old:
                delta = new - old
                struct.pack_into('<I', data, off,
                                 _bencode(word, base + off, target + delta))
                rewrites.append(
                    'branch at +%#x retargeted %#x -> %#x (family shift '
                    '%+#x)' % (off, target, target + delta, delta))


def _rewrite_core_pool(data: bytearray, base: int, rewrites: list[str]) -> None:
    """spaf-core: the two MOVZ self loads and their LDR pool offsets.

    The assembler-linker relocates nothing but B/BL, so the unit's own
    pool references move by hand: each MOVZ loads the new base's 64 KiB
    floor, and the two LDRs behind them stretch their imm12 (scaled by
    8) over the base's low half plus the pinned pool offsets.  The
    farthest pool word (base + 0x5E8) must stay inside the imm12 reach
    0x7FF8, which is the window constraint on the spaf-core base.
    """
    low16 = base & 0xFFFF
    _require(low16 + CORE_POOL_WAIT <= 0x7FF8,
             f'spaf-core base {base:#x}: low 16 bits {low16:#x} plus the '
             f'pool offset {CORE_POOL_WAIT:#x} exceeds the LDR imm12 reach '
             '0x7FF8 -- choose a base with a smaller low half')
    hits = [off for off in range(0, len(data) - 3, 4)
            if _w(data, off) == CORE_MOVZ_WORD]
    _require(hits == [0xD0, 0xDC],
             'spaf-core: the pinned MOVZ self references must sit exactly '
             f'at +0xD0 and +0xDC, found {[hex(o) for o in hits]}')
    imm16 = (base >> 16) & 0xFFFF
    for off in hits:
        struct.pack_into('<I', data, off,
                         (CORE_MOVZ_WORD & ~(0xFFFF << 5)) | (imm16 << 5))
    for off, old_word, pool in ((0xD4, CORE_LDR_POLL, CORE_POOL_POLL),
                                (0xE0, CORE_LDR_WAIT, CORE_POOL_WAIT)):
        word = _w(data, off)
        _require(word == old_word,
                 f'spaf-core: the pool load at +{off:#x} is {word:#x}, '
                 f'expected the pinned {old_word:#x}')
        offset = low16 + pool
        _require(offset % 8 == 0, f'spaf-core: pool offset {offset:#x} is '
                 'not 8-byte aligned for the LDR imm12')
        struct.pack_into('<I', data, off,
                         (old_word & ~(0xFFF << 10)) | (offset // 8 << 10))
        rewrites.append('spaf-core +%#x: pool load imm12 %#x -> %#x '
                        '(base low half %#x)' %
                        (off, (old_word >> 10) & 0xFFF, offset // 8, low16))
    rewrites.append('spaf-core +0xD0/+0xDC: MOVZ self reference imm %#x '
                    '-> %#x' % (0x401A, imm16))


def _rewrite_quick_movk(data: bytearray, segments: list[tuple[int, int, int, int]],
                        rewrites: list[str]) -> None:
    """area-quick: the MOVZ/MOVK pair that loads the variants table.

    fill_list ends by loading 0x40B95000 -- the immutable row store in
    region C -- through movz x1,#0x5000 + movk x1,#0x40b9,lsl #16.
    The pair is rewritten as slices of the table's region-C address;
    with the -0xa0000 delta only the MOVK immediate actually changes
    (v0.5.1's same-shape fix).
    """
    word = _w(data, QUICK_MOVK_OFF)
    _require(word == QUICK_MOVK_WORD,
             f'area-quick: the MOVK at +{QUICK_MOVK_OFF:#x} is {word:#x}, '
             f'expected the pinned {QUICK_MOVK_WORD:#x}')
    hits = [off for off in range(0, len(data) - 3, 4)
            if _w(data, off) == QUICK_MOVK_WORD]
    _require(len(hits) == 1,
             'area-quick: the MOVK word occurs %d times, expected exactly '
             'one' % len(hits))
    movz = _w(data, QUICK_MOVZ_OFF)
    _require((movz & _WORD_MASK) == _MOVZ
             and ((movz >> 5) & 0xFFFF) == (QUICK_VARIANTS_OLD & 0xFFFF),
             f'area-quick: the MOVZ at +{QUICK_MOVZ_OFF:#x} does not load '
             f'the pinned low half {QUICK_VARIANTS_OLD & 0xFFFF:#x}')
    shifted = None
    for old, old_hi, new, _ in segments:
        if old <= QUICK_VARIANTS_OLD < old_hi:
            shifted = QUICK_VARIANTS_OLD + (new - old)
    _require(shifted is not None,
             'area-quick: the variants table %#x lies in no window'
             % QUICK_VARIANTS_OLD)
    struct.pack_into('<I', data, QUICK_MOVZ_OFF,
                     (movz & ~(0xFFFF << 5)) | (shifted & 0xFFFF) << 5)
    struct.pack_into('<I', data, QUICK_MOVK_OFF,
                     (QUICK_MOVK_WORD & ~(0xFFFF << 5))
                     | (shifted >> 16 & 0xFFFF) << 5)
    rewrites.append('area-quick +0xD8/+0xDC: the variants table load '
                    '%#x -> %#x' % (QUICK_VARIANTS_OLD, shifted))


def _rewrite_backjump(data: bytearray, base: int, rewrites: list[str]) -> None:
    """shuttersound: the label hook's back-jump goes to the chain T1.

    The stock site 0x4032E130 branches to mark2_discovery_label; the
    hook replays the stock word and then jumps back.  The chain design
    (section 9) makes that jump the fenestra segment's entry instead:
    shutter sound -> T1 -> 0x4032E134 (spaf).  Exactly one branch of
    the unit targets the stock continuation, at the pinned offset.
    """
    hits = [(off, word) for off, word, target in _branches(data, base)
            if target == BACKJUMP_STOCK_TARGET]
    _require(len(hits) == 1,
             'shuttersound: %d branches target the stock continuation '
             '%#x, expected exactly one' % (len(hits), BACKJUMP_STOCK_TARGET))
    off, word = hits[0]
    _require(off == BACKJUMP_OFFSET,
             f'shuttersound: the back-jump sits at +{off:#x}, expected the '
             f'pinned +{BACKJUMP_OFFSET:#x}')
    _require(word >> 26 == 0x05, 'shuttersound: the back-jump is not a B')
    struct.pack_into('<I', data, off, _bencode(word, base + off, T1))
    rewrites.append('shuttersound +%#x: back-jump %#x -> T1 %#x (the '
                    '0x4032E130 chain)' % (off, BACKJUMP_STOCK_TARGET, T1))


# --------------------------------------------------------------- map_edits

def map_edits(edits: list[dict[str, Any]],
              mapping: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Rewrite the collected compose edits under the window map.

    The returned list keeps the input's order and shape (offset/end/
    old/new/purpose); the input is not mutated.  Three rules run (the
    design's section 7 step 3, the R table's window-mapping class):

    1. Sites: an edit whose site starts inside an old window moves with
       its family (offset and end shift by the segment delta).
    2. B/BL words re-encode by site: when the site moved, the branch is
       re-encoded so an out-of-window target stays put, and a target
       inside an old window follows its family (branch words are
       relative encodings, so a raw byte move would corrupt them).
    3. Values: 4-byte aligned words that hold an old-window address
       shift with their family.  This covers 64-bit pointers (their low
       half carries the address) and, through the MOVZ/MOVK planner,
       register chains that assemble one address across separate edits
       -- the label classifier's four words, the crop icon descriptor
       pairs and the like.  Edits the compose places at unaligned
       offsets (the prores help strings) hold no aligned word, so the
       rules skip them; map_edits_stats() counts them as
       unaligned_edits.

    Not covered here on purpose: the opengate Q3 stash word inside its
    placement (a RAM address, the region D redirect of the design's R
    table, Task 7's job; windows.json records the expected word), and
    the three compose post-processing blocks (the opengate tier tables,
    the heif-format drive redirects and template fills, the area-quick
    record fill) -- those ride along in the compose placement edits and
    their address-sensitive parts follow the families through rules 2
    and 3.

    The placement edits of the category-3 units are transformed by the
    same rules; Task 7/8 take each unit's placement bytes from the
    source that windows.json names in units[].placement_source:
    units_relocated/ for fourteen units (spaf-core and shuttersound
    must come from there, since only the recompiled units carry the
    pinned LDR pool offsets and the T1 back-jump), and the mapped
    compose placement edit for the three units the fork post-processes
    at compose time (opengate, heif-format, area-quick).  Use this
    mapping for the wiring edits in every case.
    """
    return _map_edits_impl(edits, mapping)[0]


def map_edits_stats(edits: list[dict[str, Any]],
                    mapping: dict[str, Any] | None = None) -> dict[str, int]:
    """The rule workload of map_edits() over `edits` (counts only)."""
    return _map_edits_impl(edits, mapping)[1]


def _map_edits_impl(edits: list[dict[str, Any]],
                    mapping: dict[str, Any] | None
                    ) -> tuple[list[dict[str, Any]], dict[str, int]]:
    segments = _flat_segments(windows_mapping(mapping))
    stats = {'edits': len(edits), 'site_shifted_edits': 0,
             'branch_rewrites': 0, 'value_rewrites': 0,
             'value_rewrites_qword': 0,
             'value_rewrites_data_mirror': 0, 'movz_rewrites': 0,
             'chain_rewrites': 0, 'unaligned_edits': 0}

    def shift(value: int, at: int) -> int | None:
        for old, old_hi, new, _ in segments:
            if old <= value < old_hi:
                delta = new - old
                return value + delta if delta else None
        return None

    # The MOVZ/MOVK plans run over the merged words of the ORIGINAL
    # edits (chains cross edit boundaries); they are keyed by VA.  The
    # three value rules read 4-byte-aligned words only (instructions
    # and pointers are aligned; the design words rule 3 exactly that
    # way), so the edits the compose places at unaligned offsets -- the
    # prores help strings around 0x43292ff2 -- are counted and skipped
    # instead of being decoded as garbage instructions.
    stream = []
    for edit in edits:
        va = BASE + edit['offset']
        if va % 4:
            stats['unaligned_edits'] += 1
            continue
        for off in range(0, len(edit['new']) - 3, 4):
            stream.append((va + off, _w(edit['new'], off)))
    stream.sort()
    for (va, _), (next_va, _) in zip(stream, stream[1:]):
        _require(va < next_va, f'overlapping edits around {va:#x}')
    plans, plan_stats = _plan_value_rewrites(stream, segments)
    stats.update({key: plan_stats[key] for key in (
        'value_rewrites', 'value_rewrites_qword',
        'value_rewrites_data_mirror', 'movz_rewrites', 'chain_rewrites')})

    out: list[dict[str, Any]] = []
    for edit in edits:
        new_edit = dict(edit)
        va = BASE + edit['offset']
        end_va = BASE + edit['end']
        for old, old_hi, new, _ in segments:
            if old <= va < old_hi:
                _require(end_va <= old_hi,
                         f'edit at {va:#x} straddles its window edge '
                         f'{old_hi:#x}')
                delta = new - old
                if delta:
                    new_edit['offset'] = edit['offset'] + delta
                    new_edit['end'] = edit['end'] + delta
                    stats['site_shifted_edits'] += 1
                break
        new_va = BASE + new_edit['offset']
        data = bytearray(edit['new'])
        if va % 4 == 0:
            for off in range(0, len(data) - 3, 4):
                word = _w(data, off)
                if word >> 26 in (0x05, 0x25):            # B/BL
                    target = _btarget(word, va + off)
                    moved = shift(target, va + off)
                    if moved is not None or new_va != va:
                        new_word = _bencode(word, new_va + off,
                                            moved if moved is not None else target)
                        if new_word != word:
                            struct.pack_into('<I', data, off, new_word)
                            stats['branch_rewrites'] += 1
                    continue
                site_va = va + off
                if site_va in plans:
                    struct.pack_into('<I', data, off, plans[site_va])
        elif len(data) >= 4:
            # unaligned data edit: the site shift above still applies,
            # but it holds no aligned word for the rules to read
            _require(new_va % 4 == va % 4,
                     f'edit at {va:#x} would lose its alignment class')
        new_edit['new'] = bytes(data)
        out.append(new_edit)
    return out, stats


# ------------------------------------------------------------------ build

def build(stock_eg: bytes | None = None) -> dict[str, Any]:
    """Regenerate units_relocated/ and windows.json from the code.

    Recompiles every category-3 unit under the canonical windows, fills
    the shutter-sound replay slots when `stock_eg` is given, writes the
    recompiled unit bytes to units_relocated/<name> and freezes the
    window map with per-unit hashes, entry tables and placement
    sources into windows.json.  Returns the summary dict that was
    written.
    """
    bundle.ensure_vendor()
    from z8patch import compiled
    compiler_path = str(default_compiler())
    units = relocate(compiler=compiler_path, stock_eg=stock_eg)
    compiler = subprocess.check_output(
        [compiler_path, '--version'], text=True).splitlines()[0]
    old_bases = {name: compiled.unit_base(name) for name in units}

    UNITS_DIR.mkdir(exist_ok=True)
    for stale in UNITS_DIR.iterdir():
        if stale.is_file():
            stale.unlink()

    unit_records = {}
    for name, unit in sorted(units.items()):
        path = UNITS_DIR / (name + '.unit')
        path.write_bytes(bytes(unit.bytes))
        unit_records[name] = {
            'family': UNIT_FAMILY[name],
            'base': hex(unit.base),
            'old_base': hex(old_bases[name]),
            'limit': hex(unit.limit),
            'end': hex(unit.end),
            'bytes': len(unit.bytes),
            'sha256': unit.sha256,
            'file': path.name,
            # Where Task 7/8 take the final placement bytes from:
            # units_relocated/ for every unit whose compose placement is
            # the raw unit bytes plus the two pinned-rewrite units;
            # compose_placements for the three units the fork
            # post-processes at compose time (locate the placement edit
            # in the collected compose by old_base).
            'placement_source': (PLACEMENT_SOURCE_COMPOSE
                                 if name in COMPOSE_PLACEMENT_UNITS
                                 else PLACEMENT_SOURCE_RELOCATED),
            'entries': {symbol: hex(address)
                        for symbol, address in sorted(unit.entries.items())},
            'rewrites': list(unit.rewrites),
        }

    def family_record(family: str) -> dict[str, Any]:
        segments = WINDOWS[family]
        record: dict[str, Any] = {
            'units': sorted(n for n, f in UNIT_FAMILY.items()
                            if f == family),
        }
        def seg_json(seg):
            old, old_hi, new, new_hi = seg
            delta = new - old
            return {'old': [hex(old), hex(old_hi)],
                    'new': [hex(new), hex(new_hi)],
                    'delta': ('%#x' % delta) if delta >= 0
                    else ('-%#x' % -delta)}
        if len(segments) == 1:
            record.update(seg_json(segments[0]))
        else:
            record['segments'] = [seg_json(seg) for seg in segments]
        return record

    families = {family: family_record(family) for family in WINDOWS}
    families['shuttersound']['layout'] = {
        'unit': [hex(0x40A08000), hex(0x40A0D000)],
        'rp': [hex(0x40A0D000), hex(0x40A0D000 + 264)],
        'ep': [hex(0x40A0E000), hex(0x40A0E000 + 208)],
        'cp': [hex(0x40A0F000), hex(0x40A0F000 + 3177)],
    }
    families['spaf-arena-block']['z9_slice'] = {
        'old': hex(0x401E4500), 'new': hex(0x40A32500), 'bytes': 6224}
    families['opengate']['flags'] = [OPENGATE_Q3_FLAG]
    gate_pre = (bundle.VENDOR / 'resources' / 'opengate.bin').read_bytes()
    families['opengate']['word_diffs'] = [
        {'va': hex(0x40960000 + off),
         'old': hex(_w(gate_pre, off)),
         'new': hex(_w(units['opengate'].bytes, off))}
        for off in range(0, len(gate_pre), 4)
        if gate_pre[off:off + 4] != units['opengate'].bytes[off:off + 4]]

    summary = {
        'schema': 'nfp-aio.windows/v1',
        'compiler': compiler,
        'bound': hex(BOUND),
        't1': hex(T1),
        'families': families,
        'units': unit_records,
        'pins': {
            'spaf_core_pool': {
                'movz_offsets': [hex(0xD0), hex(0xDC)],
                'ldr_offsets': [hex(0xD4), hex(0xE0)],
                'pool_offsets': [hex(CORE_POOL_POLL), hex(CORE_POOL_WAIT)],
                'imm12_reach': hex(0x7FF8),
                'base_low16': hex(units['spaf-core'].base & 0xFFFF),
                'low16_plus_wait': hex((units['spaf-core'].base & 0xFFFF)
                                       + CORE_POOL_WAIT),
            },
            'area_quick_movk': {
                'offset': hex(QUICK_MOVK_OFF), 'old_word': hex(QUICK_MOVK_WORD),
                'old_value': hex(QUICK_VARIANTS_OLD),
                'new_value': hex(QUICK_VARIANTS_OLD - 0xA0000),
            },
            'shuttersound_backjump': {
                'offset': hex(BACKJUMP_OFFSET),
                'old_target': hex(BACKJUMP_STOCK_TARGET), 'new_target': hex(T1),
                'source': 'reference/facts.json chain 0x4032E130 target',
            },
        },
    }
    WINDOWS_PATH.write_text(json.dumps(summary, indent=2) + '\n')
    return summary


if __name__ == '__main__':
    import sys

    candidates = []
    override = os.environ.get('NFP_AIO_STOCK_FW')
    if override:
        candidates.append(Path(override))
    candidates.append(HERE.parents[4] /
                      'refs/NikonFirmwarePatch/firmware/Z_8_0311.bin')
    try:
        common = subprocess.run(
            ['git', '-C', str(HERE.parents[4]), 'rev-parse',
             '--path-format=absolute', '--git-common-dir'],
            capture_output=True, text=True, check=True).stdout.strip()
        for parent in Path(common).parents:
            if (parent / 'refs/NikonFirmwarePatch').is_dir():
                candidates.append(
                    parent / 'refs/NikonFirmwarePatch/firmware/Z_8_0311.bin')
                break
    except (OSError, subprocess.SubprocessError):
        pass
    package = next((c for c in candidates
                    if c.is_file() and c.stat().st_size == 99051117), None)
    if package is None:
        sys.exit('stock C3.11 package not found (set NFP_AIO_STOCK_FW)')
    eg = bundle.extract_eg(package.read_bytes())
    result = build(eg)
    print(json.dumps({
        'units': len(result['units']),
        'units_relocated_bytes': sum(u['bytes']
                                     for u in result['units'].values()),
        'windows': str(WINDOWS_PATH),
        'compiler': result['compiler'],
    }, indent=2))
