"""P2 Stage 0 application: the v0.4 revert, the rule table RULES, apply().

Design sections 6, 7 and 8 own this module.  apply() runs the section 7
sequence on a MAIN image (81,807,709 B) in place:

  1. revert      the pinned 451-row v0.4 manifest (revert_manifest.json,
                 the nfp_v050 manifest's revert_v040 rows with the stock
                 bytes embedded), each window checked against its pinned
                 v0.4 SHA-256 first -- the seed's rc2 layer must be gone
                 before any fork edit applies;
  2. compute_d   the byte-exact differing set between the reverted image
                 and the stock MAIN (the fenestra stage-0 content);
  3. RULES       every fork edit walks the table.  An edit whose site
                 differs from stock (is in D) without a rule covering it
                 fails with the site named; a skip rule suppresses the
                 write and asserts the pinned fenestra value; a window
                 rule places edits inside the relocated family windows
                 behind a zero pre-image; expect/redirect/region_replace
                 rules write over a ruled base difference;
  4. placement   the fourteen units_relocated units are written from
                 their frozen .unit files at the new windows (zero
                 pre-image), and the three compose-processed units
                 (opengate, heif-format, area-quick) ride the mapped
                 compose placement edits, per windows.json
                 units[].placement_source;
  5. scan        the value-domain scan over everything apply wrote.

Matching semantics (fixed here per the Task 5 review ruling): an edit is
covered by a rule when the rule's intervals fully contain the edit's
site, where several rules may combine -- coverage is the UNION of rule
intervals, so two adjacent rules cover one edit that straddles their
shared edge.  D coverage for the report() view is the same union at
byte level.  A rule that only partly overlaps an edit's site is an
error, never a partial application.

The value-domain scan (design section 6.6) flags ADDRESS-SHAPED words:
a 4-byte word whose value sits in the image-VA band
[0x40000000, 0x50000000) or an 8-byte qword in the RAM-shaped band
[0xA00000000, 0xB00000000), outside the three valid domains (EG
[0x40160000, 0x40C00000), data mirror [0x4B13000, 0x4DC0000), RAM
[0xA02A00000, 0xA30000000)).  Such a word must be covered by a rule
interval, else apply fails with the site named.  The design's wording
says "every 4-byte word outside the domains"; taken literally that
flags every instruction encoding and every UTF-16 text word, which no
rule table could carry meaningfully -- the band restriction keeps the
scan on the design's counterexample class (the 0x44F64960..0x44F6EA48
family) while branch encodings (0x14../0x94..), MOVZ/MOVK (0xD2../0xF2..)
and non-band data stay out of scope by value shape.  B/BL words are
relative encodings that map_edits already re-encoded; a bad branch
target shows up in the D gate or the window rules, not as a data word.

apply never writes the two final sites 0x4032E130 and 0x403DB694
(design section 9: they belong to apply_final after
audit_nofenestra_final); a hard guard fails the run if any write
reaches them.

Sibling module, like relocation.py: bundle.py re-exports apply/RULES/
ApplyReport lazily so the task interface bundle.apply(...) works.
Only the standard library, the vendored tree and the sibling modules
are imported.
"""
from __future__ import annotations

import bisect
import hashlib
import json
import os
import struct
import subprocess
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

import bundle
import relocation

HERE = Path(__file__).resolve().parent
BASE = bundle.BASE
MAIN_BYTES = bundle.MAIN_BYTES
BOUND = relocation.BOUND

REVERT_MANIFEST_PATH = HERE / 'revert_manifest.json'
WINDOWS_PATH = HERE / 'windows.json'
UNITS_DIR = HERE / 'units_relocated'
FACTS_PATH = HERE / 'reference' / 'facts.json'

# The valid value domains (design section 6.6).
EG_LO, EG_HI = 0x40160000, 0x40C00000
MIRROR_LO, MIRROR_HI = 0x4B13000, 0x4DC0000
RAM_LO, RAM_HI = 0xA02A00000, 0xA30000000
# The data mirror also exists as RAM (z8patch/image.py DATA_VA =
# 0xA02808000 rides the mirror band), so a qword pointing there is as
# valid as one in the design's RAM domain: the fork's mirror-table
# edits name the original RAM tables at 0xa028xxxxx/0xa029xxxxx.
MIRROR_RAM_LO = 0xA02808000
MIRROR_RAM_HI = 0xA02808000 + (MIRROR_HI - MIRROR_LO)
# Address-shaped value bands the scan treats as suspects.
VA_BAND = (0x40000000, 0x50000000)
RAM_BAND = (0xA00000000, 0xB00000000)

# apply never writes these (design section 9); apply_final owns them.
FINAL_SITES = ((0x4032E130, 0x4032E134), (0x403DB694, 0x403DB698))

# The fork identity sites (features.build's three writes; compose()
# emits none of them today).  VAs: 0xEB29FC + BASE, 0x14EAA90 + BASE,
# len(EG) - 11 + BASE.
IDENTITY_SITES = ((0x410129FC, 0x41012A08),      # public version words
                  (0x4164AA90, 0x4164AA98),      # runtime identity text
                  (0x44E443B4, 0x44E443BD))      # trailer identity text

_KINDS = ('skip', 'expect', 'redirect', 'window', 'region_replace', 'write')


# ------------------------------------------------------------------ rules

RULES: list[dict[str, Any]] = [
    # ---- skip: single-writer sites apply never writes ------------------
    dict(kind='skip', sites=[(0x40CF4620, 0x40CF4634)],
         expect_words={0x40CF4620: 0x5284000D, 0x40CF4630: 0x72A0038D},
         note='Pool #6 movie-output slot: fenestra keeps the 0x001C2000 '
              'superset (facts.json fenestra_values pool6_0/pool6_30); the '
              'fork framing-fixes 0x18D800 write is its strict subset'),
    dict(kind='skip', sites=[(0x41184D8C, 0x41184D94)],
         expect_words={0x41184D8C: 0xD2940008, 0x41184D90: 0xF2A81708},
         note='loader_copy_end: keep the fenestra apply-point value '
              '0x40B8A000 (facts.json loader_end_apply; Stage 3 later '
              'raises it to 0x40C00000, both above the fork bound '
              '0x40BA0000)'),
    dict(kind='skip', sites=[(0x407138D0, 0x407138D4)],
         expect_words={0x407138D0: 0x17EA31BC},
         note='PLAYBACK_FIT: keep the fenestra aspect_fix branch (facts '
              'playback_fit_word, b 0x4019FFC0); the fork opengate '
              'evf_fit_hook write stays out'),
    dict(kind='skip', sites=[(0x40D60EC8, 0x40D60ECC)], expect_stock=True,
         note='spaf system_dispatch stub: fenestra Stage 1 owns this site '
              '(asserts the stock word, writes b 0x401EC514); forking the '
              'pass-through stub would re-run the prologue and unbalance '
              'the stack (design section 9)'),
    dict(kind='skip', sites=[(0x40618B84, 0x40618B88),
                             (0x40618BE0, 0x40618BE4)], expect_stock=True,
         note='spaf ui_wait/ui_poll stubs: fenestra Stage 0 writes '
              'pb_ui_wait_wrap/pb_ui_poll_wrap here after the bundle '
              'without a pre-image check -- single writer, the fork '
              'pass-through stubs lose nothing (design section 9)'),
    dict(kind='skip', sites=[(0x4032E130, 0x4032E134)], expect_stock=True,
         note='the 0x4032E130 chain head: apply never writes it; '
              'apply_final installs the shutter-sound branch after '
              'audit_nofenestra_final (design section 9)'),
    dict(kind='skip', sites=[(0x403DB694, 0x403DB698)], expect_stock=True,
         note='the delayed spaf_menu_page hook: apply never writes it; '
              'apply_final asserts the stock word 0x7100181F (the '
              'build.py 2122 gate) and writes the branch later'),
    dict(kind='skip', sites=list(IDENTITY_SITES),
         note='fork identity sites (public version words, runtime and '
              'trailer identity text): compose() emits no edit here '
              'today, the rule stands guard so a future identity edit '
              'stays skipped -- identity 04.16.p0 has the single '
              'fenestra writer (design section 11)'),

    # ---- window: relocated family windows (windows.json) ---------------
    dict(kind='window', family='shuttersound',
         note='the shutter-sound full window 0x40981000..0x40990000 -> '
              '0x40A08000..0x40A10000 (the 32 KiB the six-group form '
              'frees): unit, RP/EP/CP tables and the label-classifier CP '
              'bytes; map_edits already re-encoded the wiring, the '
              'placement comes from units_relocated'),
    dict(kind='window', family='spaf-core',
         note='spaf-core 0x401A0000..0x401A8000 -> 0x40A31168..0x40A31800 '
              '(low-16-bit LDR pool constraint pinned in windows.json)'),
    dict(kind='window', family='spaf-text',
         note='spaf-text trampolines -> 0x40A31800..0x40A31A00'),
    dict(kind='window', family='spaf-menu',
         note='spaf-menu page handlers -> 0x40A31A00..0x40A31E00'),
    dict(kind='window', family='spaf-gate',
         note='spaf-gate engine gate -> 0x40A31E00..0x40A32000'),
    dict(kind='window', family='spaf-arena-block',
         note='spaf-arena + the Z9 producer slice + dualbox keep their '
              'relative layout -> 0x40A32000..0x40A33DB0'),
    dict(kind='window', family='heif-region',
         note='the heif family -> region A 0x40AF8000..0x40AFA000 '
              '(v0.5.1 mapping, -0x78000); includes the Tone-mode menu '
              'data edit that follows the units'),
    dict(kind='window', family='area-region',
         note='the photo-areas family -> regions B/C 0x40B12000..0x40B1B000 '
              'and 0x40AF0000..0x40AF7000 (-0x6A000 / -0xA0000); the '
              'A12 icon PNGs and page-1068 event pointers ride region B'),
    dict(kind='window', family='opengate',
         note='opengate stays at its cave 0x40960000..0x40970000 (delta '
              'zero); only the Q3_STASH literal moves (region D redirect '
              'below); the compose placement edit is the placement source'),

    # ---- region_replace: whole-region fork writes ------------------------
    dict(kind='region_replace', sites=[(0x4327C5A0, 0x4327C6C0)],
         note='the 36-entry language directory (EG-offset 0x311C5A0 '
              'family): the fork six-group superset values are written '
              'unconditionally -- an idempotent skip would leave 36 '
              'languages reading NFP strings at stale offsets (design '
              'section 8)'),
    dict(kind='region_replace', sites=[(0x40A50000, 0x40AEE4B0)],
         note='the shared string region and the 36 language offset '
              'tables, written wholesale; the measured table tail '
              '0x40AEE4B0 stays below 0x40AF0000 (region C start, the '
              'design bound)'),
    dict(kind='region_replace', sites=[(0x40A30000, 0x40A31168)],
         note='the video menu row table (45 rows x 44 B) and the '
              'transition pointer table, written wholesale so Stage 1 '
              'gen_sq_native_tables clones the fork six-group values'),
    dict(kind='region_replace', sites=[(0x40A12000, 0x40A1F000)],
         note='the h265 menu data (submenu layout, 11 x 5 rows, five '
              'option tables), fork six-group version written wholesale'),

    # ---- redirect: value rewrites ---------------------------------------
    dict(kind='redirect', sites=[(0x409628F0, 0x409628F8)],
         values={0x0FF50000: 0x0FF52000},
         note='opengate Q3_STASH literal: fenestra region D moves the RW '
              'alias 0xa0ff50000 -> 0xa0ff52000 (windows.json '
              'opengate.word_diffs); the Q3 code/data/gui tables at '
              '0x40953000/0x409533F0 stay'),

    # ---- write: scan-coverage for stock-site writes ---------------------
    # Category 1/2 unit spans and the fork data regions whose new values
    # carry address-shaped words (stock pointers, PNG magic, UTF-16 text).
    # These edits apply normally (stock pre-image, D gate enforced); the
    # rules name the regions so the scan can check them.
    dict(kind='write', sites=[(0x40968000, 0x40968830)],
         note='framing-fixes unit (category 1, zero cave after revert)'),
    dict(kind='write', sites=[(0x40970000, 0x40970C80),
                              (0x40974000, 0x409756C8)],
         note='anamorphic AP4 code plus its submenu tables (category 2 '
              'same-address writes)'),
    dict(kind='write', sites=[(0x40A00000, 0x40A01958)],
         note='prores code/GUI unit (category 1; the fork edits stop at '
              '0x40A01958, the fenestra movie hook starts 0x40A02000)'),
    dict(kind='write', sites=[(0x40A10000, 0x40A10800)],
         note='h265 code and mode tables (the menu data region above '
              'carries the rest of the family)'),
    dict(kind='write', sites=[(0x40A20000, 0x40A239A0)],
         note='quality-family PNG icons (stars derived H.265 plain '
              'icons; PNG magic 0x89PNG words are address-shaped by '
              'value)'),
    dict(kind='write', sites=[(0x40A40F00, 0x40A4168C)],
         note='quality family: stars OK-action words and the combined '
              'star code/icon-map unit'),
    dict(kind='write', sites=[(0x40B00000, 0x40B488D0)],
         note='the log family zone: unit code, L1 colour tables, submenu '
              'tables, the 6242-entry icon table and the L2 icon PNGs '
              '(design section 5 category 2)'),
    dict(kind='write', sites=[(0x409F0000, 0x409F847D),
                              (0x409F9000, 0x409F9138)],
         note='pre-capture code and its RAW recording menu (category 1)'),
    dict(kind='write', sites=[(0x40990000, 0x409AFE68),
                              (0x409D8000, 0x409D83C8),
                              (0x409DA000, 0x409DA9D8),
                              (0x44D3AA40, 0x44D3AA90)],
         note='pixelshift P1 code/tables, PS11 AF kernel, the P5/P6 '
              'progress-events and submenu page, and the P5 hidden C5 '
              'modal progress page record in the mirror (stock page '
              'pointers in the record are address-shaped by value)'),
    dict(kind='write', sites=[(0x40980000, 0x40980118)],
         note='the shared bank/refresh code (280 B five-slot version)'),
    dict(kind='write', sites=[(0x40953000, 0x40953840),
                              (0x409547F8, 0x40954848),
                              (0x40957000, 0x409577E0)],
         note='opengate Q3 data: the Fine/Basic bit-rate record tables, '
              'the sub-page page record and the open-gate copies of the '
              'Q3 tables (stock VA pointers in the copies are '
              'address-shaped by value)'),
    dict(kind='write', sites=[(0x408C0000, 0x408C5B18)],
         note='the opengate N-RAW menu blocks: flag columns, 90 menu '
              'rows, 90 row-event pointers (stock menu VAs), the '
              'remaining-time records and both i-menu source blocks'),
    dict(kind='write', sites=[(0x43279498, 0x4327AA54),
                              (0x43A9AE58, 0x43A9B158),
                              (0x44D69D08, 0x44D69D10),
                              (0x44D69D30, 0x44D69D38),
                              (0x44D69F48, 0x44D69F50),
                              (0x44D69F70, 0x44D69F78),
                              (0x44E96070, 0x44E96078)],
         note='spaf wiring data: the checkbox page data and custom event '
              'pointer table (carried stock bytes), the photo/video '
              'hidden custom-state page records and the raw dynamic '
              'subtype record -- page-data pointer fields naming '
              '0x4327A550-family VAs (design section 8 spaf row)'),
    dict(kind='write', sites=[(0x42F2219C, 0x42F222CD),
                              (0x42FC9C14, 0x42FC9D4E),
                              (0x42EDFBD5, 0x42EDFCBE),
                              (0x430E7A41, 0x430E7B3F)],
         note='photo-areas in-place icon PNG replacements (icons 0x84a, '
              '0xd22, 0x59f and 0x13c8, 5:4 -> 4:3; the two unaligned '
              'payloads ride the same declaration -- PNG bytes are '
              'address-shaped by value)'),
    dict(kind='write', sites=[(0x43292FF2, 0x4329300C),
                              (0x43307796, 0x433077CC),
                              (0x4334EBE6, 0x4334EC10),
                              (0x4339210E, 0x43392146),
                              (0x433D5786, 0x433D57BC),
                              (0x43413A52, 0x43413A7E),
                              (0x43453346, 0x4345337E),
                              (0x43472B9E, 0x43472BC0),
                              (0x434A3832, 0x434A3854),
                              (0x434DAA16, 0x434DAA4C),
                              (0x4358DFBE, 0x4358DFEE),
                              (0x435CF91E, 0x435CF94C),
                              (0x4360D086, 0x4360D0B8),
                              (0x4364A0DE, 0x4364A114),
                              (0x4368531A, 0x43685352),
                              (0x436C455E, 0x436C4588),
                              (0x43700F96, 0x43700FCC),
                              (0x43784FDE, 0x43785014),
                              (0x437C823A, 0x437C826A),
                              (0x43808DFA, 0x43808E28),
                              (0x438A3D6E, 0x438A3D88),
                              (0x438C17DA, 0x438C17F4),
                              (0x438DF246, 0x438DF260),
                              (0x438FCCB2, 0x438FCCCC)],
         note='prores: the 26 language-dependent video file-type help '
              'strings the compose places at unaligned offsets (UTF-16 '
              'text, no address content; map_edits counts them as '
              'unaligned_edits and skips them, the scan still reads their '
              'aligned words)'),
    dict(kind='write', sites=[(0x44D37A60, 0x44D37A70)],
         note='sdr-heif Tone-mode factory secondary-action touch '
              'rectangles (stock VA data in the mirror)'),
]


# ---------------------------------------------------------------- report

@dataclass
class ApplyReport:
    """What apply() did; every count is over the run that produced it."""
    schema: str = 'nfp-aio.apply/v1'
    reverted_windows: int = 0
    reverted_bytes: int = 0
    revert_rows: int = 0
    revert_rows_not_rewritten: int = 0
    d_span_count: int = 0
    d_byte_count: int = 0
    edits: int = 0
    edits_applied: int = 0
    edits_skipped: int = 0
    edits_window_interior: int = 0
    edits_d_tolerated: int = 0
    edits_dropped_for_placement: int = 0
    units_placed: int = 0
    unit_placement_bytes: int = 0
    written_bytes: int = 0
    redirect_rewrites: int = 0
    value_scan_words: int = 0
    value_scan_ram_qwords: int = 0
    value_scan_flagged: int = 0
    out_sha256: str = ''

    def to_dict(self) -> dict:
        return asdict(self)


# ------------------------------------------------------------- geometry

def _validate_rules(rules: list[dict[str, Any]]) -> None:
    for index, rule in enumerate(rules):
        kind = rule.get('kind')
        if kind not in _KINDS:
            raise ValueError(f'RULES[{index}]: unknown kind {kind!r}')
        if not str(rule.get('note', '')).strip():
            raise ValueError(f'RULES[{index}] ({kind}): missing reason note')
        if kind == 'window':
            if 'family' not in rule:
                raise ValueError(f'RULES[{index}] (window): missing family')
        else:
            sites = rule.get('sites')
            if not sites or not all(
                    len(site) == 2 and site[0] < site[1] for site in sites):
                raise ValueError(f'RULES[{index}] ({kind}): bad sites')
        if kind == 'redirect' and not rule.get('values'):
            raise ValueError(f'RULES[{index}] (redirect): missing values')


def _load_windows(windows: dict[str, Any] | None) -> dict[str, Any]:
    if windows is None:
        return json.loads(WINDOWS_PATH.read_text())
    if 'families' not in windows or 'units' not in windows:
        raise ValueError('apply: the windows argument needs the '
                         'windows.json shape (families + units)')
    return windows


def _family_segments(windows: dict[str, Any],
                     family: str) -> list[tuple[int, int]]:
    record = windows['families'].get(family)
    if record is None:
        raise ValueError(f'apply: window rule names family {family!r} '
                         'which windows.json does not carry')
    raw = ([seg['new'] for seg in record['segments']]
           if 'segments' in record else [record['new']])
    segments = []
    for pair in raw:
        lo, hi = (int(pair[0], 16), int(pair[1], 16))
        if not lo < hi:
            raise ValueError(f'apply: family {family} has an empty '
                             f'segment {pair}')
        segments.append((lo, hi))
    return segments


def rule_intervals(rules: list[dict[str, Any]] | None = None,
                   windows: dict[str, Any] | None = None
                   ) -> list[tuple[int, int]]:
    """Every interval the table declares, as sorted merged (lo, hi) VAs.

    The union of these intervals is what "covered by R" means for the
    scan and for report()'s D view.
    """
    windows = _load_windows(windows)
    out: list[tuple[int, int]] = []
    for rule in (RULES if rules is None else rules):
        if rule['kind'] == 'window':
            out.extend(_family_segments(windows, rule['family']))
        else:
            out.extend((lo, hi) for lo, hi in rule['sites'])
    out.sort()
    return _merge(out)


def _merge(intervals: list[tuple[int, int]]) -> list[tuple[int, int]]:
    merged: list[tuple[int, int]] = []
    for lo, hi in sorted(intervals):
        if merged and lo <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
        else:
            merged.append((lo, hi))
    return merged


class _Cover:
    """Byte containment over a merged, sorted interval list (VA space)."""

    def __init__(self, intervals: list[tuple[int, int]]):
        self.intervals = _merge(intervals)

    def contains(self, lo: int, hi: int) -> bool:
        """[lo, hi) lies inside the merged union."""
        pos = bisect.bisect_right(self.intervals, (lo, 1 << 62)) - 1
        return (pos >= 0 and self.intervals[pos][0] <= lo
                and hi <= self.intervals[pos][1])

    def position(self, va: int) -> bool:
        return self.contains(va, va + 1)

    def covers_span(self, lo: int, hi: int) -> bool:
        """Same as contains: full-span coverage by the union."""
        return self.contains(lo, hi)


def _facts() -> dict:
    return json.loads(FACTS_PATH.read_text())


def _cross_check_facts(rules: list[dict[str, Any]]) -> None:
    """The pinned skip assertions must match reference/facts.json."""
    values = _facts()['fenestra_values']
    want = {0x40CF4620: int(values['pool6_0'], 16),
            0x40CF4630: int(values['pool6_30'], 16),
            0x407138D0: int(values['playback_fit_word'], 16)}
    end = int(values['loader_end_apply'], 16)
    want[0x41184D8C] = 0xD2800008 | ((end & 0xFFFF) << 5)
    want[0x41184D90] = 0xF2A00008 | ((end >> 16 & 0xFFFF) << 5)
    for rule in rules:
        for va, word in rule.get('expect_words', {}).items():
            if va in want and word != want[va]:
                raise ValueError(
                    f'apply: skip rule assertion at {va:#x} ({word:#010x}) '
                    f'differs from facts.json ({want[va]:#010x})')


# ------------------------------------------------------------ utilities

def _resolve_stock_package() -> Path | None:
    """The stock C3.11 package: env override, worktree, then the primary
    checkout behind this linked worktree (refs/ is untracked there)."""
    candidates = []
    override = os.environ.get('NFP_AIO_STOCK_FW')
    if override:
        candidates.append(Path(override))
    root = HERE.parents[4]
    candidates.append(root / 'refs/NikonFirmwarePatch/firmware/Z_8_0311.bin')
    try:
        common = subprocess.run(
            ['git', '-C', str(root), 'rev-parse', '--path-format=absolute',
             '--git-common-dir'],
            capture_output=True, text=True, check=True).stdout.strip()
        for parent in Path(common).parents:
            if (parent / 'refs/NikonFirmwarePatch').is_dir():
                candidates.append(
                    parent / 'refs/NikonFirmwarePatch/firmware/Z_8_0311.bin')
                break
    except (OSError, subprocess.SubprocessError):
        pass
    for candidate in candidates:
        if candidate.is_file() and candidate.stat().st_size == 99051117:
            return candidate
    return None


def _redirect_payload(edit: dict, redirect_rules: list[dict],
                      counter: list[int]) -> bytes:
    """The edit's new bytes with every ruled word value rewritten."""
    data = bytearray(edit['new'])
    edit_lo = BASE + edit['offset']
    edit_hi = BASE + edit['end']
    for rule in redirect_rules:
        for lo, hi in rule['sites']:
            start = max(lo, edit_lo)
            start = start + (-start % 4)       # first 4-aligned VA inside
            for va in range(start, min(hi, edit_hi), 4):
                off = va - BASE - edit['offset']
                word = struct.unpack_from('<I', data, off)[0]
                if word in rule['values']:
                    struct.pack_into('<I', data, off, rule['values'][word])
                    counter[0] += 1
    return bytes(data)


class _Writes:
    """The byte ranges apply wrote, merged on demand."""

    def __init__(self):
        self.ranges: list[tuple[int, int]] = []

    def write(self, off: int, data: bytes) -> None:
        self.ranges.append((off, off + len(data)))

    def merged(self) -> list[tuple[int, int]]:
        return _merge(self.ranges)

    def touches(self, lo: int, hi: int) -> bool:
        return any(off < hi and lo < end for off, end in self.ranges)


# ------------------------------------------------------------------ apply

def apply(img: bytearray, *,
          stock: bytes | None = None,
          edits: list[dict] | None = None,
          rules: list[dict[str, Any]] | None = None,
          revert_rows: list[dict] | None = None,
          windows: dict[str, Any] | None = None,
          units: dict[str, Any] | None = None,
          units_dir: Path | None = None,
          ) -> ApplyReport:
    """Apply the fork's six-group patch set to a live MAIN image.

    Only `img` is required on the real path: the stock package, the
    mapped compose edits, the frozen rule table, the revert manifest and
    windows.json all resolve from the bundle directory.  Every other
    parameter exists for the tests (synthetic images and rule tables);
    None means "take the frozen default".
    """
    if not isinstance(img, bytearray):
        raise TypeError('apply: img must be a mutable bytearray')
    if not 0 < len(img) <= MAIN_BYTES:
        raise ValueError(f'apply: image is {len(img)} bytes, expected at '
                         f'most {MAIN_BYTES} (a MAIN image, the EG minus '
                         'CRC16; smaller images are the synthetic-test '
                         'path)')

    rules = RULES if rules is None else rules
    _validate_rules(rules)
    _cross_check_facts(rules)
    windows_json = _load_windows(windows)
    units_table = windows_json['units'] if units is None else units
    units_dir = UNITS_DIR if units_dir is None else Path(units_dir)

    eg = None
    if stock is None or edits is None:
        package = _resolve_stock_package()
        if package is None:
            raise ValueError('apply: the stock C3.11 package was not '
                             'found (set NFP_AIO_STOCK_FW); it is needed '
                             'for the stock MAIN and the compose edits')
        eg = bundle.extract_eg(package.read_bytes())
    if stock is None:
        stock = eg[:MAIN_BYTES]
    if len(stock) != len(img):
        raise ValueError(f'apply: stock is {len(stock)} bytes, expected '
                         f'{len(img)} (the stock reference must match the '
                         'image length)')
    if edits is None:
        collected, _, _, _ = bundle.collect(eg)
        edits = relocation.map_edits(collected)
    if revert_rows is None:
        revert_rows = json.loads(
            REVERT_MANIFEST_PATH.read_text())['rows']

    report = ApplyReport(revert_rows=len(revert_rows))

    # ---- 1. the v0.4 revert (pre-image == pinned rc2 SHA per window) ----
    for rec in revert_rows:
        off, size = rec['offset'], rec['size']
        if not 0 <= off <= len(img) - size:
            raise ValueError(f"apply: revert row at {rec['va']} is outside "
                             'the image')
        current = bytes(img[off:off + size])
        want = rec['v040_sha256']
        got = hashlib.sha256(current).hexdigest()
        if got != want:
            raise ValueError(
                f"apply: revert pre-image mismatch at {rec['va']} "
                f"({size} B, {rec['purpose']}): sha256 {got} != the pinned "
                'v0.4 rc2 value -- the base is not the expected '
                'apply-point state')
        if rec.get('stock_zero'):
            img[off:off + size] = bytes(size)
        else:
            img[off:off + size] = bytes.fromhex(rec['stock_hex'])
        report.reverted_windows += 1
        report.reverted_bytes += size

    # ---- 2. the difference set D ----------------------------------------
    d_spans = bundle.compute_d(bytes(img), stock)
    report.d_span_count = len(d_spans)
    report.d_byte_count = sum(s.stop - s.start for s in d_spans)
    d_starts = [s.start for s in d_spans]

    # ---- rule geometry ---------------------------------------------------
    skip_rules = [r for r in rules if r['kind'] == 'skip']
    tolerant_rules = [r for r in rules
                      if r['kind'] in ('expect', 'redirect', 'region_replace')]
    redirect_rules = [r for r in rules if r['kind'] == 'redirect']
    window_segments: list[tuple[int, int, str]] = []
    for rule in (r for r in rules if r['kind'] == 'window'):
        for lo, hi in _family_segments(windows_json, rule['family']):
            window_segments.append((lo, hi, rule['family']))
    window_segments.sort()
    tolerant_cover = _Cover([s for r in tolerant_rules
                             for s in r['sites']])
    coverage = _Cover(rule_intervals(rules, windows_json))

    # The pinned fenestra values must be present right after the revert.
    for rule in skip_rules:
        for va, word in rule.get('expect_words', {}).items():
            current = struct.unpack_from('<I', img, va - BASE)[0]
            if current != word:
                raise ValueError(
                    f'apply: skip rule assertion at {va:#x}: word '
                    f'{current:#010x} != the pinned fenestra value '
                    f'{word:#010x} ({rule["note"]})')

    # ---- placement-edit bookkeeping (before the edit stream runs) -------
    span_to_unit = {}
    for name, record in units_table.items():
        base_va, nbytes = int(record['base'], 16), record['bytes']
        span = (base_va, base_va + nbytes)
        if span_to_unit.get(span):
            raise ValueError(f'apply: units {span_to_unit[span]} and '
                             f'{name} share the placement span')
        span_to_unit[span] = name
    stream: list[dict] = []
    dropped: set[str] = set()
    for edit in edits:
        span = (BASE + edit['offset'], BASE + edit['end'])
        name = span_to_unit.get(span)
        if name is not None and \
                units_table[name].get('placement_source',
                                      'units_relocated') == 'units_relocated':
            dropped.add(name)
            report.edits_dropped_for_placement += 1
            continue
        stream.append(edit)
    for name, record in units_table.items():
        base_va, nbytes = int(record['base'], 16), record['bytes']
        span = (base_va, base_va + nbytes)
        source = record.get('placement_source', 'units_relocated')
        if source not in ('units_relocated', 'compose_placements'):
            raise ValueError(f'apply: unit {name} has unknown '
                             f'placement_source {source!r}')
        present = span in span_to_unit and any(
            (BASE + e['offset'], BASE + e['end']) == span for e in stream)
        if source == 'units_relocated' and name not in dropped:
            raise ValueError(
                f'apply: unit {name} ({record["base"]}, {nbytes} B) has no '
                'compose placement edit to drop -- the collected edits and '
                'windows.json disagree')
        if source == 'compose_placements' and not present:
            raise ValueError(
                f'apply: unit {name} ({record["base"]}, {nbytes} B) has no '
                'mapped compose placement edit -- the collected edits and '
                'windows.json disagree')

    # ---- 3. every edit through the rules ---------------------------------
    writes = _Writes()
    redirect_hits = [0]
    report.edits = len(stream)
    d_stops = [s.stop for s in d_spans]
    for edit in stream:
        off, end = edit['offset'], edit['end']
        site = (BASE + off, BASE + end)

        # skip rules first: never write, optionally assert the base.
        skipping = [r for r in skip_rules
                    if any(s < site[1] and site[0] < e for s, e in r['sites'])]
        if skipping:
            cover = _Cover([s for r in skipping for s in r['sites']])
            if not cover.contains(site[0], site[1]):
                raise ValueError(
                    f'apply: edit at {site[0]:#x}..{site[1]:#x} is only '
                    'partly covered by a skip rule -- extend the rule or '
                    'split the edit')
            for rule in skipping:
                if rule.get('expect_stock') and \
                        bytes(img[off:end]) != edit['old']:
                    raise ValueError(
                        f'apply: skip rule at {site[0]:#x} asserts the '
                        'stock pre-image, but the base holds '
                        f'{bytes(img[off:end]).hex()} (edit old '
                        f'{edit["old"].hex()}) -- {rule["note"]}')
            report.edits_skipped += 1
            continue

        # window-interior edits: the relocated family placement.
        segment = next(((lo, hi, fam) for lo, hi, fam in window_segments
                        if lo <= site[0] and site[1] <= hi), None)
        if segment is not None:
            if any(img[off:end]):
                raise ValueError(
                    f'apply: window {segment[2]} [{segment[0]:#x}..'
                    f'{segment[1]:#x}) has a non-zero pre-image under the '
                    f'edit at {site[0]:#x}..{site[1]:#x} -- the placement '
                    'pre-image must be the zero hole (occupancy conflict?)')
            payload = _redirect_payload(edit, redirect_rules, redirect_hits)
            img[off:end] = payload
            writes.write(off, payload)
            report.edits_applied += 1
            report.edits_window_interior += 1
            continue

        # D gate: a base difference needs a tolerant rule over the site.
        first = bisect.bisect_right(d_stops, off)
        last = bisect.bisect_left(d_starts, end)
        if first < last:
            if not tolerant_cover.covers_span(site[0], site[1]):
                diff_va = min(
                    max(s.start, off) for s in d_spans[first:last])
                raise ValueError(
                    f'apply: unruled base diff under the edit at '
                    f'{site[0]:#x}..{site[1]:#x} ({edit["purpose"]}): the '
                    f'base differs from stock first at {BASE + diff_va:#x} '
                    'and no expect/redirect/region rule covers the site')
            payload = _redirect_payload(edit, redirect_rules, redirect_hits)
            img[off:end] = payload
            writes.write(off, payload)
            report.edits_applied += 1
            report.edits_d_tolerated += 1
            continue

        # direct apply: the base must equal the stock pre-image.
        if bytes(img[off:end]) != edit['old']:
            raise ValueError(
                f'apply: pre-image mismatch at {site[0]:#x}..{site[1]:#x} '
                f'({edit["purpose"]}): the base is neither stock (edit old '
                f'{edit["old"][:8].hex()}) nor covered by a rule (base '
                f'{bytes(img[off:end])[:8].hex()})')
        payload = _redirect_payload(edit, redirect_rules, redirect_hits)
        img[off:end] = payload
        writes.write(off, payload)
        report.edits_applied += 1

    # ---- 4. place the units_relocated bytes ------------------------------
    for name in sorted(units_table,
                       key=lambda n: int(units_table[n]['base'], 16)):
        record = units_table[name]
        source = record.get('placement_source', 'units_relocated')
        if source != 'units_relocated':
            continue
        base_va, nbytes = int(record['base'], 16), record['bytes']
        limit = record.get('limit')
        if limit is None:
            raise ValueError(f'apply: unit {name} carries no window limit '
                             'in windows.json')
        limit = int(limit, 16)
        if base_va + nbytes > limit or base_va + nbytes > BOUND:
            raise ValueError(
                f'apply: unit {name} spans {base_va + nbytes:#x}, beyond '
                f'its limit {limit:#x} or the {BOUND:#x} bound')
        data = (units_dir / record['file']).read_bytes()
        if len(data) != nbytes:
            raise ValueError(f'apply: unit {name} file {record["file"]} is '
                             f'{len(data)} B, windows.json pins {nbytes}')
        off, end = base_va - BASE, base_va - BASE + nbytes
        if any(img[off:end]):
            raise ValueError(
                f'apply: unit {name} pre-image at {base_va:#x}..'
                f'{base_va + nbytes:#x} is not the zero hole')
        img[off:end] = data
        writes.write(off, data)
        report.units_placed += 1
        report.unit_placement_bytes += nbytes

    report.redirect_rewrites = redirect_hits[0]
    merged = writes.merged()
    report.written_bytes = sum(hi - lo for lo, hi in merged)

    # ---- guards -----------------------------------------------------------
    for va, va_end in FINAL_SITES:
        if writes.touches(va - BASE, va_end - BASE):
            raise ValueError(
                f'apply: the final site {va:#x} was written -- apply must '
                'never write it (apply_final owns it; add a skip rule)')
    for rule in skip_rules:
        for lo, hi in rule['sites']:
            if writes.touches(lo - BASE, hi - BASE):
                raise ValueError(
                    f'apply: a write landed in the skip rule window '
                    f'[{lo:#x}..{hi:#x}) ({rule["note"]})')

    # ---- 5. the value-domain scan ----------------------------------------
    failures = _value_scan(img, merged, coverage, report)
    if failures:
        raise ValueError('apply: value-domain scan failures:\n  '
                         + '\n  '.join(failures[:8])
                         + (f'\n  (+{len(failures) - 8} more)'
                            if len(failures) > 8 else ''))

    # ---- revert rows the fork writes never touch --------------------------
    for rec in revert_rows:
        if not writes.touches(rec['offset'], rec['offset'] + rec['size']):
            report.revert_rows_not_rewritten += 1

    report.out_sha256 = hashlib.sha256(bytes(img)).hexdigest()
    return report


def _value_scan(img: bytearray, merged: list[tuple[int, int]],
                coverage: _Cover, report: ApplyReport) -> list[str]:
    """Flag address-shaped words outside the domains that no rule covers.

    Words: 4-byte-aligned positions inside the written ranges.  A word in
    the image-VA band outside the EG/mirror domains, or a qword in the
    RAM-shaped band outside the RAM domain, must be covered by a rule
    interval.  Everything else (instruction encodings, UTF-16 text, small
    integers, PNG payloads outside the band) is not address-shaped and
    passes; the rules carry the legitimate address-shaped data (stock
    pointer tables, icon PNG magic, CJK text pairs).
    """
    failures: list[str] = []
    for lo, hi in merged:
        pos = lo + (-lo % 4)
        while pos + 4 <= hi:
            word = struct.unpack_from('<I', img, pos)[0]
            report.value_scan_words += 1
            if not (EG_LO <= word < EG_HI or MIRROR_LO <= word < MIRROR_HI) \
                    and VA_BAND[0] <= word < VA_BAND[1] \
                    and not coverage.position(BASE + pos):
                failures.append(
                    f'word {word:#010x} at {BASE + pos:#x} is '
                    'address-shaped (image-VA band) but outside the valid '
                    'domains and covered by no rule')
            pos += 4
        pos = lo + (-lo % 8)
        while pos + 8 <= hi:
            value = struct.unpack_from('<Q', img, pos)[0]
            report.value_scan_ram_qwords += 1
            if not (RAM_LO <= value < RAM_HI
                    or MIRROR_RAM_LO <= value < MIRROR_RAM_HI) \
                    and RAM_BAND[0] <= value < RAM_BAND[1] \
                    and not coverage.position(BASE + pos):
                failures.append(
                    f'qword {value:#x} at {BASE + pos:#x} is RAM-shaped '
                    'but outside the RAM domain and covered by no rule')
            pos += 8
    report.value_scan_flagged = len(failures)
    return failures


__all__ = ['apply', 'RULES', 'ApplyReport', 'rule_intervals']
