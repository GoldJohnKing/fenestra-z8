"""P2 relocation: unit recompilation, the window map, and edit rewriting.

relocate() drives the vendored z8patch compiler with overridden SPECS
placements so every category-3 unit lands in its new window (design
section 5); map_edits() rewrites the collected compose edits under the
three window-mapping rules (branch re-encode, MOVZ/MOVK pairing, 64-bit
pointer shift; design section 7 step 3).

Fixtures: the compiler is the official LLVM 19.1.7 binary (the same one
the fork's CI used for the sp-af and shutter-sound units; the vendored
assembly units reproduce bit-exact under it).  It is located through
NFP_AIO_CLANG or the primary checkout's tools/ behind this linked
worktree; the compiler tests skip when it is absent.  The real-compose
integration tests also need the stock C3.11 package (NFP_AIO_STOCK_FW or
the refs/ tree), like test_collect.
"""
import hashlib
import json
import os
import struct
import subprocess
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
AIO = TESTS.parent
if str(AIO) not in sys.path:
    sys.path.insert(0, str(AIO))

import bundle      # noqa: E402  (P1 skeleton: BASE, VENDOR, collect)
import relocation  # noqa: E402  (module under test)

WORKTREE_ROOT = TESTS.parents[5]
BASE = bundle.BASE
FIXTURE_REL = 'refs/NikonFirmwarePatch/firmware/Z_8_0311.bin'

# The prebuilt units under vendor/resources (the fork's frozen recipe
# bytes at the ORIGINAL addresses; the relocation recompiles from the
# same sources, so these are the reference for the word-diff audit).
def _prebuilt(name: str) -> bytes:
    return (bundle.VENDOR / 'resources' / (name + '.bin')).read_bytes()


def _stock_package() -> Path | None:
    """Locate the stock C3.11 package (same order as test_collect)."""
    candidates = []
    override = os.environ.get('NFP_AIO_STOCK_FW')
    if override:
        candidates.append(Path(override))
    candidates.append(WORKTREE_ROOT / FIXTURE_REL)
    try:
        common = subprocess.run(
            ['git', '-C', str(WORKTREE_ROOT), 'rev-parse',
             '--path-format=absolute', '--git-common-dir'],
            capture_output=True, text=True, check=True).stdout.strip()
        for candidate in Path(common).parents:
            if (candidate / 'refs/NikonFirmwarePatch').is_dir():
                candidates.append(candidate / FIXTURE_REL)
                break
    except (OSError, subprocess.SubprocessError):
        pass
    for candidate in candidates:
        if candidate.is_file() and candidate.stat().st_size == 99051117:
            return candidate
    return None


def _clang() -> Path | None:
    override = os.environ.get('NFP_AIO_CLANG')
    if override:
        candidate = Path(override)
        if candidate.is_file():
            return candidate
    try:
        common = subprocess.run(
            ['git', '-C', str(WORKTREE_ROOT), 'rev-parse',
             '--path-format=absolute', '--git-common-dir'],
            capture_output=True, text=True, check=True).stdout.strip()
        for parent in Path(common).parents:
            candidate = parent / 'tools/llvm-19.1.7/bin/clang'
            if candidate.is_file():
                return candidate
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def _word(data: bytes, offset: int) -> int:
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
    assert delta % 4 == 0 and -(1 << 27) <= delta < 1 << 27
    return (word & 0xFC000000) | ((delta // 4) & 0x03FFFFFF)


def _branches(data: bytes, base: int) -> list[tuple[int, int, int]]:
    """(offset, word, target) of every B/BL word in `data` mapped at `base`."""
    out = []
    for off in range(0, len(data) - 3, 4):
        word = _word(data, off)
        if word >> 26 in (0x05, 0x25):
            out.append((off, word, _btarget(word, base + off)))
    return out


def _movz_movk_imm_hits(data: bytes, imm: int) -> list[int]:
    """Offsets of MOVZ/MOVK-shaped words whose imm16 field equals `imm`."""
    hits = []
    for off in range(0, len(data) - 3, 4):
        word = _word(data, off)
        if (word & 0xFF800000) in (0xD2800000, 0xF2800000) \
                and (word >> 5) & 0xFFFF == imm:
            hits.append(off)
    return hits


# The vendored sp-af patcher's pinned core entries (z8spaf/patcher.py
# CORE_PINNED): the nine offsets the 32 stock hook words and the chain
# patch 0x4032E134 encode.
SPAF_CORE_PINNED = {
    'spaf_menu_page': 0x00, 'spaf_menu_text': 0x40,
    'spaf_menu_navigate': 0xC8, 'spaf_system_dispatch': 0xCC,
    'spaf_ui_poll': 0xD0, 'spaf_ui_wait': 0xDC,
    'spaf_font_enter': 0xE8, 'spaf_font_leave': 0x100,
    'spaf_font_line_metrics': 0x110,
}

# Word-diff classes the relocation audit accepts (per unit totals are
# pinned below; every diff must additionally classify into one of
# these shapes).
BRANCH_SAME = 'branch_same_target'
BRANCH_SHIFTED = 'branch_target_shifted'
BACKJUMP_T1 = 'backjump_t1'
MOVZ_MOVK = 'movz_movk_imm'
CORE_LDR = 'spaf_core_ldr_imm'
ABS_WORD = 'abs_word_shifted'
STASH = 'opengate_stash'


class RelocateTests(unittest.TestCase):
    """relocate() over the canonical window map (needs the compiler)."""

    @classmethod
    def setUpClass(cls):
        cls.clang = _clang()
        if cls.clang is None:
            raise unittest.SkipTest('LLVM 19.1.7 clang not found '
                                    '(set NFP_AIO_CLANG)')
        cls.units = relocation.relocate(compiler=cls.clang)

    def test_relocate_entries_within_new_windows(self):
        for name, unit in self.units.items():
            old, old_hi, new_lo, new_hi = relocation.unit_segment(name)
            self.assertGreaterEqual(unit.base, new_lo,
                                    f'{name} starts below its new window')
            self.assertLessEqual(unit.limit, new_hi,
                                 f'{name} limit exceeds the family window')
            self.assertLessEqual(unit.base + len(unit.bytes), unit.limit,
                                 f'{name} exceeds its new limit')
            for symbol, address in unit.entries.items():
                self.assertTrue(unit.base <= address < unit.base + len(unit.bytes),
                                f'{symbol} of {name} outside its span')

    def test_spaf_core_entry_offsets_preserved(self):
        core = self.units['spaf-core']
        prebuilt_symbols = self._prebuilt_symbols('spaf-core')
        for symbol, offset in SPAF_CORE_PINNED.items():
            self.assertEqual(core.entries[symbol] - core.base, offset,
                             f'{symbol} left its pinned offset +{offset:#x}')
            self.assertEqual(core.entries[symbol] - prebuilt_symbols[symbol],
                             core.base - 0x401A0000,
                             f'{symbol} moved by a foreign delta')
        # every symbol of the unit keeps its original in-unit offset
        for symbol, address in core.entries.items():
            self.assertEqual(address - core.base,
                             prebuilt_symbols[symbol] - 0x401A0000,
                             f'{symbol} changed offset inside spaf-core')

    def test_spaf_movz_selfrefs_rewritten(self):
        core = self.units['spaf-core']
        new_base = core.base
        old_word = 0xD2A80348        # movz x8,#0x401a,lsl #16
        new_imm = (new_base >> 16) & 0xFFFF
        new_word = (old_word & ~(0xFFFF << 5)) | (new_imm << 5)
        # the pinned self-reference words and the pool-load offsets
        # behind them follow the new base
        self.assertEqual(_word(core.bytes, 0xD0), new_word)
        self.assertEqual(_word(core.bytes, 0xDC), new_word)
        low16 = new_base & 0xFFFF
        self.assertEqual(_word(core.bytes, 0xD4),
                         (0xF942F101 & ~(0xFFF << 10)) | ((low16 + 0x5E0) // 8 << 10))
        self.assertEqual(_word(core.bytes, 0xE0),
                         (0xF942F500 & ~(0xFFF << 10)) | ((low16 + 0x5E8) // 8 << 10))
        # the window constraint: base low 16 bits plus the farthest pool
        # offset (0x5e8) stays inside the LDR imm12 reach (0x7ff8)
        self.assertLessEqual(low16 + 0x5E8, 0x7FF8)
        # the old immediate is fully gone, the new word sits exactly at
        # the two pinned offsets, and the old encoding has no residue
        self.assertEqual(_movz_movk_imm_hits(core.bytes, 0x401A), [])
        self.assertEqual(_movz_movk_imm_hits(core.bytes, new_imm),
                         [0xD0, 0xDC])
        self.assertEqual([off for off in range(0, len(core.bytes) - 3, 4)
                          if _word(core.bytes, off) == old_word], [])

    def test_area_quick_movk_rewritten(self):
        quick = self.units['area-quick']
        prebuilt = _prebuilt('area-quick')
        # +0xDC is movk x1,#0x40b9,lsl #16 (word 0xF2A81721); the movz
        # before it loads 0x5000.  The referenced table 0x40B95000 sits
        # in region C, whose delta (-0xa0000) keeps the low half.
        self.assertEqual(_word(prebuilt, 0xDC), 0xF2A81721)
        new_word = (0xF2A81721 & ~(0xFFFF << 5)) | (0x40AF << 5)
        self.assertEqual(_word(quick.bytes, 0xDC), new_word)
        self.assertEqual(_word(quick.bytes, 0xD8), _word(prebuilt, 0xD8),
                         'the movz low half moved with the region delta')
        # no stale 0x40b9 immediate remains in the unit
        self.assertEqual(_movz_movk_imm_hits(quick.bytes, 0x40B9), [])
        self.assertEqual(_movz_movk_imm_hits(quick.bytes, 0x40AF), [0xDC])

    def test_shuttersound_backjump_targets_t1(self):
        ss = self.units['shuttersound']
        prebuilt = _prebuilt('shuttersound')
        to_stock = [b for b in _branches(prebuilt, 0x40981000)
                    if b[2] == 0x4032E134]
        self.assertEqual([b[0] for b in to_stock], [0x4724],
                         'the prebuilt back-jump is not the pinned single site')
        # exactly one branch of the relocated unit targets T1, at the
        # pinned offset; nothing still targets the stock continuation
        t1 = relocation.T1
        hits = [b for b in _branches(ss.bytes, ss.base) if b[2] == t1]
        self.assertEqual([b[0] for b in hits], [0x4724])
        self.assertEqual([b for b in _branches(ss.bytes, ss.base)
                          if b[2] == 0x4032E134], [])
        # T1 is the fenestra chain target pinned by the P0 facts
        facts = json.loads((AIO / 'reference' / 'facts.json').read_text())
        self.assertEqual(int(facts['chain']['0x4032E130']['target'], 16), t1)

    def test_relocated_word_diffs_explained(self):
        """Every word the relocation changed is an explained re-encoding.

        The recompile at the original address is bit-exact (verified in
        this repo), so the only legitimate differences against the
        prebuilt units are: B/BL words re-encoded for the moved pc
        (target constant or shifted with its own family), the pinned
        MOVZ/MOVK/LDR immediate rewrites, absolute pointer words that
        moved with the unit, and the one opengate Q3 stash word.
        """
        for name, unit in self.units.items():
            prebuilt = _prebuilt(name)
            self.assertEqual(len(unit.bytes), len(prebuilt),
                             f'{name} changed size')
            old_base = self._prebuilt_base(name)
            delta = unit.base - old_base
            classes = {}
            for off in range(0, len(prebuilt), 4):
                w0 = _word(prebuilt, off)
                w1 = _word(unit.bytes, off)
                if w0 == w1:
                    continue
                kind = self._classify(name, w0, w1, old_base + off,
                                      unit.base + off, delta)
                self.assertIsNotNone(
                    kind, f'{name}: unexplained word diff at +{off:#x} '
                    f'({w0:#x} -> {w1:#x})')
                classes[kind] = classes.get(kind, 0) + 1
            expected = EXPECTED_DIFFS.get(name)
            if expected is not None:
                self.assertEqual(classes, expected,
                                 f'{name}: relocation diff profile changed')
            # no branch of a relocated unit may still target a window
            # that moved away (identity windows keep their targets)
            for off, word, target in _branches(unit.bytes, unit.base):
                seg = relocation.segment_of(target)
                if seg is not None and seg[2] != seg[0]:
                    self.fail(f'{name}: branch at +{off:#x} still targets '
                              f'the vacated window ({target:#x})')

    def test_spaf_arena_slice_call_follows_block(self):
        """The arena's baked BL into the carried Z9 slice follows the block.

        spaf-arena calls the slice through `bl original_401e4500`; the
        assembler-linker resolves that to the slice's OLD address, so
        the relocation retargets it to the slice's new address.  The
        block keeps its relative layout (slice = arena + 0x500), which
        restores the original displacement: the word comes out
        byte-identical to the prebuilt one.
        """
        arena = self.units['spaf-arena']
        hits = [b for b in _branches(arena.bytes, arena.base)
                if b[2] != 0x40E236B0 and not
                (arena.base <= b[2] < arena.base + len(arena.bytes))]
        self.assertEqual([b[0] for b in hits], [0x260])
        self.assertEqual(hits[0][2], arena.base + 0x500)
        prebuilt = _prebuilt('spaf-arena')
        self.assertEqual(_word(arena.bytes, 0x260), _word(prebuilt, 0x260))

    def test_opengate_q3_stash_word(self):
        gate = self.units['opengate']
        prebuilt = _prebuilt('opengate')
        diffs = [off for off in range(0, len(prebuilt), 4)
                 if gate.bytes[off:off + 4] != prebuilt[off:off + 4]]
        self.assertEqual(diffs, [0x28F0])
        self.assertEqual(_word(gate.bytes, 0x28F0), 0x0FF52000)
        self.assertEqual(_word(prebuilt, 0x28F0), 0x0FF50000)
        # same address, same symbols: the entries match the prebuilt table
        pre = self._prebuilt_symbols('opengate')
        self.assertEqual(gate.entries, pre)

    # ---- helpers ----
    @staticmethod
    def _prebuilt_symbols(name: str) -> dict[str, int]:
        profile = json.loads(
            (bundle.VENDOR / 'resources' / 'compiled.json').read_text()
        )['units'][name]
        return {k: int(v['va'], 16) for k, v in profile['symbols'].items()}

    @staticmethod
    def _prebuilt_base(name: str) -> int:
        import bundle as b
        b.ensure_vendor()
        from z8patch import compiled
        return compiled.unit_base(name)

    def _classify(self, name, w0, w1, old_va, new_va, delta):
        if (w0 >> 26) in (0x05, 0x25) and (w1 >> 26) == (w0 >> 26):
            t0, t1 = _btarget(w0, old_va), _btarget(w1, new_va)
            if t1 == t0:
                return BRANCH_SAME
            if name == 'shuttersound' and t0 == 0x4032E134 \
                    and t1 == relocation.T1:
                return BACKJUMP_T1
            if t1 - t0 == delta:
                return BRANCH_SHIFTED
            return None
        if (w0 & 0xFF800000) in (0xD2800000, 0xF2800000) \
                and (w1 & 0xFF800000) == (w0 & 0xFF800000) \
                and (w0 & 0x601F) == (w1 & 0x601F):
            return MOVZ_MOVK
        if name == 'spaf-core' and (w0 & 0xFFC00000) == 0xF9400000 \
                and (w1 & 0xFFC00000) == 0xF9400000:
            return CORE_LDR
        if name == 'shuttersound' and w1 == (w0 + delta) & 0xFFFFFFFF \
                and 0 < (w0 + delta) < (1 << 32):
            return ABS_WORD
        if name == 'opengate' and w0 == 0x0FF50000 and w1 == 0x0FF52000:
            return STASH
        return None


# Diff profile per unit, measured from the frozen recipe and the
# canonical windows (branch_same_target/branch_target_shifted/
# backjump_t1/movz_movk_imm/spaf_core_ldr_imm/abs_word_shifted/
# opengate_stash).  A cross-family reference that follows its family
# keeps its original displacement, so the rewritten word is
# byte-identical to the prebuilt one and shows no diff at all
# (spaf-arena's slice BL, heif-drive's four in-family references) --
# the profile still catches a missed rewrite, which would surface as
# an extra stale-target branch_same word.
EXPECTED_DIFFS = {
    'spaf-core': {MOVZ_MOVK: 2, CORE_LDR: 2},
    'spaf-text': {BRANCH_SAME: 10},
    'spaf-menu': {BRANCH_SAME: 5},
    'spaf-gate': {BRANCH_SAME: 1},
    'spaf-dualbox': {BRANCH_SAME: 1},
    'spaf-arena': {BRANCH_SAME: 4},
    'heif-format': {BRANCH_SAME: 40},
    'heif-capture': {},
    'heif-srgb': {BRANCH_SAME: 1},
    'heif-drive': {BRANCH_SAME: 1},
    'heif-icc': {BRANCH_SAME: 1},
    'area-formula': {BRANCH_SAME: 7},
    'area-sizes': {BRANCH_SAME: 20},
    'area-thumbnail': {BRANCH_SAME: 1},
    'area-quick': {BRANCH_SAME: 20, MOVZ_MOVK: 1},
    'shuttersound': {BRANCH_SAME: 9, BACKJUMP_T1: 1, ABS_WORD: 72},
    'opengate': {STASH: 1},
}


class MapEditsTests(unittest.TestCase):
    """The three window-mapping rewrite rules, on synthetic edits."""

    MAPPING = {'demo': (0x40B70000, 0x40B72000, 0x40AF8000, 0x40AFA000)}
    AREA_MAPPING = {'demo': (0x40B90000, 0x40B97000, 0x40AF0000, 0x40AF7000)}

    @staticmethod
    def _edit(va: int, data: bytes) -> dict:
        return {'offset': va - BASE, 'end': va - BASE + len(data),
                'old': bytes(len(data)), 'new': data, 'purpose': 'demo'}

    def test_map_edits_branch_reencode(self):
        # a hook edit outside the window whose branch targets inside it:
        # the site stays, the branch target follows the family
        site = 0x40600000
        target = 0x40B71000
        word = _bencode(0x14000000, site, target)
        edits = [self._edit(site, struct.pack('<I', word))]
        out = relocation.map_edits(edits, self.MAPPING)
        self.assertEqual(out[0]['offset'], site - BASE)
        new_word = _word(out[0]['new'], 0)
        self.assertEqual(_btarget(new_word, site), target - 0x78000)
        self.assertEqual(new_word >> 26, 0x05)          # still a B
        # a unit edit inside the window whose branch leaves to stock:
        # the site shifts, the branch is re-encoded so the stock target
        # is preserved
        site2 = 0x40B70100
        stock = 0x40600ABC
        word2 = _bencode(0x94000000, site2, stock)      # a BL
        edits2 = [self._edit(site2, struct.pack('<I', word2))]
        out2 = relocation.map_edits(edits2, self.MAPPING)
        self.assertEqual(out2[0]['offset'], site2 - 0x78000 - BASE)
        self.assertEqual(out2[0]['end'], site2 - 0x78000 - BASE + 4)
        new_word2 = _word(out2[0]['new'], 0)
        self.assertEqual(_btarget(new_word2, site2 - 0x78000), stock)
        self.assertEqual(new_word2 >> 26, 0x25)         # still a BL
        # inputs are not mutated
        self.assertEqual(edits2[0]['offset'], site2 - BASE)

    def test_map_edits_movz_movk_pairs(self):
        # two separate edits build one address: MOVZ x1,#0x5000 then
        # MOVK x1,#0x40b9,lsl#16 assemble 0x40B95000; both immediates
        # are rewritten as slices of the shifted address
        movz = 0xD2800000 | (0x5000 << 5) | 1
        movk = 0xF2800000 | (1 << 21) | (0x40B9 << 5) | 1
        site = 0x40400000
        edits = [self._edit(site, struct.pack('<I', movz)),
                 self._edit(site + 4, struct.pack('<I', movk))]
        out = relocation.map_edits(edits, self.AREA_MAPPING)
        new_value = 0x40B95000 - 0xA0000
        self.assertEqual(_word(out[0]['new'], 0),
                         (movz & ~(0xFFFF << 5)) | (new_value & 0xFFFF) << 5)
        self.assertEqual(_word(out[1]['new'], 0),
                         (movk & ~(0xFFFF << 5)) | (new_value >> 16 & 0xFFFF) << 5)
        # a four-word chain across four edits (the label classifier
        # shape) rewrites the words that carry the new value's halves
        w = [0xD2800000 | (0x8000 << 5) | 3,
             0xF2800000 | (1 << 21) | (0x4098 << 5) | 3,
             0xF2800000 | (2 << 21) | (0 << 5) | 3,
             0xF2800000 | (3 << 21) | (0 << 5) | 3]
        site = 0x40300000
        edits = [self._edit(site + 4 * i, struct.pack('<I', word))
                 for i, word in enumerate(w)]
        out = relocation.map_edits(edits,
                                   {'demo': (0x40980000, 0x40990000,
                                             0x40A00000, 0x40A10000)})
        value = 0x40988000 + 0x80000
        self.assertEqual(_word(out[0]['new'], 0) & (0xFFFF << 5),
                         (value & 0xFFFF) << 5)
        self.assertEqual(_word(out[1]['new'], 0) & (0xFFFF << 5),
                         (value >> 16 & 0xFFFF) << 5)
        self.assertEqual(out[2]['new'], edits[2]['new'])
        self.assertEqual(out[3]['new'], edits[3]['new'])

    def test_map_edits_qword_pointer_shift(self):
        # a data-mirror record edit holds a 64-bit pointer into the old
        # window; the whole qword shifts with the family
        site = 0x44D60000
        edits = [self._edit(site, struct.pack('<Q', 0x40B71850))]
        out = relocation.map_edits(edits, self.MAPPING)
        self.assertEqual(struct.unpack('<Q', out[0]['new'])[0],
                         0x40B71850 - 0x78000)
        self.assertEqual(out[0]['offset'], site - BASE)   # site not in a window
        # a 32-bit pointer word shifts the same way
        edits = [self._edit(site, struct.pack('<I', 0x40B71850))]
        out = relocation.map_edits(edits, self.MAPPING)
        self.assertEqual(_word(out[0]['new'], 0), 0x40B71850 - 0x78000)


class WindowsTests(unittest.TestCase):
    """windows.json: the frozen window map and the relocated unit bytes."""

    @classmethod
    def setUpClass(cls):
        cls.windows = json.loads(
            (AIO / 'windows.json').read_text())

    def _new_windows(self) -> list[tuple[str, int, int]]:
        out = []
        for family, entry in self.windows['families'].items():
            for seg in (entry['segments'] if 'segments' in entry
                        else [entry]):
                out.append((family, int(seg['new'][0], 16),
                            int(seg['new'][1], 16)))
        return out

    def test_windows_disjoint_from_occupancy(self):
        facts = json.loads((AIO / 'reference' / 'facts.json').read_text())
        occupancy = [(int(lo, 16), int(hi, 16)) for lo, hi in facts['occupancy']]
        windows = self._new_windows()
        self.assertTrue(windows)
        for family, lo, hi in windows:
            for olo, ohi in occupancy:
                self.assertTrue(hi <= olo or ohi <= lo,
                                f'{family} new window overlaps the fenestra '
                                f'occupancy [{olo:#x},{ohi:#x})')
        # the new windows are pairwise disjoint as well
        for i, (fa, la, ha) in enumerate(windows):
            for fb, lb, hb in windows[i + 1:]:
                self.assertTrue(ha <= lb or hb <= la,
                                f'{fa} and {fb} new windows overlap')

    def test_units_below_bound(self):
        bound = int(self.windows['bound'], 16)
        self.assertEqual(bound, 0x40B50000)
        for family, lo, hi in self._new_windows():
            self.assertLess(hi, bound, f'{family} reaches the bound')
        for name, unit in self.windows['units'].items():
            self.assertLess(int(unit['limit'], 16), bound,
                            f'{name} limit reaches the bound')
        # and every window sits above the image base, inside the EG
        for family, lo, hi in self._new_windows():
            self.assertGreater(lo, BASE)
            self.assertLessEqual(hi - BASE, bundle.MAIN_BYTES)

    def test_frozen_units_match_windows(self):
        self.assertEqual(sorted(self.windows['units']),
                         sorted(relocation.UNIT_OVERRIDES))
        for name, unit in self.windows['units'].items():
            path = AIO / 'units_relocated' / unit['file']
            self.assertTrue(path.is_file(), f'missing {path}')
            data = path.read_bytes()
            self.assertEqual(len(data), unit['bytes'], name)
            self.assertEqual(hashlib.sha256(data).hexdigest(),
                             unit['sha256'], name)
            base = int(unit['base'], 16)
            end = int(unit['end'], 16)
            self.assertEqual(end - base, len(data), name)
            for symbol, address in unit['entries'].items():
                self.assertTrue(base <= int(address, 16) < end,
                                f'{symbol} of {name} outside its span')
            # the placement-source field names where Task 7/8 take the
            # final placement bytes from, and old_base locates the
            # compose placement edit for the compose-sourced units
            self.assertIn(unit['placement_source'],
                          ('compose_placements', 'units_relocated'), name)
            old_base = int(unit['old_base'], 16)
            family = unit['family']
            segments = relocation.WINDOWS[family]
            self.assertTrue(any(lo <= old_base < hi
                                for lo, hi, _, _ in segments),
                            f'{name} old base outside its family window')

    def test_placement_source_split(self):
        """The frozen JSON records which placement source applies.

        The three units the fork's patchers post-process at compose time
        must take their placement bytes from the mapped compose
        placement edit; every other unit from units_relocated/ (spaf
        core and shuttersound because their pinned rewrites only exist
        in the recompiled bytes, the other twelve because the two paths
        are byte-identical there).
        """
        units = self.windows['units']
        compose = {name for name, unit in units.items()
                   if unit['placement_source'] == 'compose_placements'}
        self.assertEqual(compose, set(relocation.COMPOSE_PLACEMENT_UNITS))
        self.assertEqual(compose, {'opengate', 'heif-format', 'area-quick'})
        relocated = {name for name, unit in units.items()
                     if unit['placement_source'] == 'units_relocated'}
        self.assertEqual(len(relocated), 14)
        self.assertIn('spaf-core', relocated)
        self.assertIn('shuttersound', relocated)

    def test_windows_json_matches_code_constants(self):
        """The frozen map equals the in-code WINDOWS table (drift check)."""
        for family, segments in relocation.WINDOWS.items():
            entry = self.windows['families'][family]
            frozen = entry.get('segments', [entry])
            self.assertEqual([[hex(a), hex(b), hex(c), hex(d)]
                              for a, b, c, d in segments],
                             [[seg['old'][0], seg['old'][1],
                               seg['new'][0], seg['new'][1]]
                              for seg in frozen], family)
        # the opengate flag override is the design's region D fix
        self.assertEqual(self.windows['families']['opengate']['flags'],
                         ['-DQ3_STASH_RAM=0xa0ff52000'])
        diffs = self.windows['families']['opengate']['word_diffs']
        self.assertEqual(diffs, [{'va': '0x409628f0',
                                  'old': '0xff50000',
                                  'new': '0xff52000'}])

    def test_spaf_core_window_constraint(self):
        """The spaf-core new base satisfies the pool-reach constraint."""
        core = self.windows['units']['spaf-core']
        base = int(core['base'], 16)
        self.assertLessEqual((base & 0xFFFF) + 0x5E8, 0x7FF8,
                             'base low 16 bits exceed the LDR imm12 reach')


class IntegrationTests(unittest.TestCase):
    """map_edits() over the real six-group compose (needs the fixture)."""

    @classmethod
    def setUpClass(cls):
        cls.package = _stock_package()
        cls.clang = _clang()
        if cls.package is None:
            raise unittest.SkipTest('missing fixture ' + FIXTURE_REL)

    def test_map_edits_over_real_compose(self):
        eg = bundle.extract_eg(self.package.read_bytes())
        edits, detail, rows, placements = bundle.collect(eg)
        out = relocation.map_edits(edits)
        self.assertEqual(len(out), len(edits))
        # every mapped edit stays inside the MAIN image
        for edit in out:
            self.assertGreaterEqual(edit['offset'], 0)
            self.assertLessEqual(edit['end'], bundle.MAIN_BYTES)
        # no edit site remains inside an old window: every site that
        # was in one shifted out with its family
        for edit, mapped in zip(edits, out):
            va = BASE + edit['offset']
            seg = relocation.segment_of(va)
            if seg is None:
                continue
            delta = seg[2] - seg[0]
            self.assertEqual(mapped['offset'], edit['offset'] + delta)
        # no residual old-window value survives in any edit (a window
        # that did not move, like opengate's identity mapping, keeps
        # its values; unaligned string edits hold no aligned word for
        # the rules, so they are skipped the same way here)
        for mapped in out:
            data = mapped['new']
            va = BASE + mapped['offset']
            if va % 4:
                continue
            for off in range(0, len(data) - 3, 4):
                word = _word(data, off)
                seg = relocation.segment_of(word)
                if seg is not None and seg[2] != seg[0]:
                    self.fail(f'residual old-window value {word:#x} at '
                              f'{va + off:#x}')
                if word >> 26 in (0x05, 0x25):
                    target = _btarget(word, va + off)
                    seg = relocation.segment_of(target)
                    if seg is not None and seg[2] != seg[0]:
                        self.fail(f'residual branch to the vacated window '
                                  f'{target:#x} at {va + off:#x}')
        # the three compose-sourced units really carry compose-time
        # post-processing: their placement edits differ from the raw
        # prebuilt bytes, which is why placement_source names the
        # compose placements for them
        windows = json.loads((AIO / 'windows.json').read_text())
        for name, unit in windows['units'].items():
            if unit['placement_source'] != 'compose_placements':
                continue
            old_base = int(unit['old_base'], 16)
            edit = next(e for e in edits if BASE + e['offset'] == old_base)
            self.assertNotEqual(edit['new'], _prebuilt(name),
                                f'{name} placement is the raw unit bytes')
        # the rule workload matches the measured profile
        counts = relocation.map_edits_stats(edits)
        self.assertEqual(counts['site_shifted_edits'], 89)
        self.assertEqual(counts['chain_rewrites'], 16)
        self.assertEqual(counts['movz_rewrites'], 2)
        self.assertEqual(counts['unaligned_edits'], 30)
        self.assertGreater(counts['branch_rewrites'], 0)
        self.assertGreater(counts['value_rewrites'], 0)

    def test_mapped_units_equal_recompiled_units(self):
        """The edit-side mapping and the unit-side recompile agree.

        For every unit whose compose placement is the raw unit bytes
        (verified: every unit except the four the fork's patchers
        post-process at compose time), the mapped placement edit's
        bytes equal the recompiled unit: the two relocation paths
        (link-time re-encoding plus the generic value rules versus the
        fork's own compiler at the new base) must produce identical
        bytes.  The excluded units: spaf-core (the LDR pool offsets
        are only rewritten in the recompiled unit), shuttersound (the
        T1 back-jump is a recompile-time constant, plus the slot fill),
        and the three units whose compose placement carries the fork's
        compose-time post-processing (opengate's tier-table patching,
        heif-format's drive redirects and template fills, area-quick's
        quick-record fill) -- for those the mapped compose placement is
        the authoritative placement bytes, and the window rules carry
        their address-sensitive parts (the drive redirect branches and
        the area-quick MOVZ/MOVK pair both follow their families).
        """
        if self.clang is None:
            self.skipTest('LLVM 19.1.7 clang not found (set NFP_AIO_CLANG)')
        eg = bundle.extract_eg(self.package.read_bytes())
        edits, detail, rows, placements = bundle.collect(eg)
        placement = {p['unit']: p for p in placements}
        out = relocation.map_edits(edits)
        units = relocation.relocate(compiler=self.clang, stock_eg=eg)
        skip = ('spaf-core', 'shuttersound', 'opengate', 'heif-format',
                'area-quick')
        equal_units = [name for name in relocation.UNIT_OVERRIDES
                       if name not in skip]
        self.assertEqual(len(equal_units), 12)
        for name in equal_units:
            # the compose placement edit equals the raw prebuilt unit
            self.assertEqual(edits[edits.index(
                next(e for e in edits
                     if BASE + e['offset'] == placement[name]['base']))]['new'],
                _prebuilt(name), f'{name} compose placement is post-processed')
            pairs = [(e, m) for e, m in zip(edits, out)
                     if BASE + e['offset'] == placement[name]['base']]
            self.assertEqual(len(pairs), 1,
                             f'{name} placement edit not found exactly once')
            _, mapped = pairs[0]
            self.assertEqual(mapped['new'], bytes(units[name].bytes),
                             f'{name}: mapped and recompiled bytes differ')

    def test_new_windows_zero_in_stock(self):
        main = bundle.stock_main(self.package.read_bytes())
        for family, lo, hi in relocation.family_windows():
            span = main[lo - BASE:hi - BASE]
            self.assertFalse(any(span),
                             f'{family} new window is not stock-zero')


if __name__ == '__main__':
    unittest.main()
