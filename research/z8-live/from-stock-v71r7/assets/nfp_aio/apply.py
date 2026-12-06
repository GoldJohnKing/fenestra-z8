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

Three checks the final review of the first freeze added (fix wave 1):

  * redirect completeness -- every site of every redirect rule must be
    rewritten at least once; a site that no applied edit reaches means
    a stale rule or a missing edit, and the run stops with the site
    named.  The first freeze redirected the opengate unit's Q3_STASH
    literal but not the three MOVZ/MOVK chains the vendored generator
    (vendor/z8opengate/quality.py) emits into the Q3 code, so the stash
    stayed at 0xA0FF50000, the RAM alias of 0x40950000 inside the
    fenestra cjk_ext_1 font window (review finding C-1);
  * the RAM alias census -- every 64-bit RAM constant the fork writes
    (a MOVZ/MOVK chain or an 8-byte literal in [0xA00000000,
    0xB00000000)) minus the vendored alias offset Q3_ALIAS
    (0x9CF600000: the image section's RAM address is its VA plus this)
    must not land in one of the fenestra regions (the 16 custom banks
    of build.py's audit and the two font windows of
    integration.json).  A hit names fenestra code as scratch RAM, and
    a store through it rewrites that code at run time (finding I-3);
  * the Q3 stash fact -- every materialization of the stash page
    0xA0FF5xxxx in the whole image must equal the unit literal's
    value 0xA0FF52000, and there must be exactly four (three chains
    and one literal).  The stash word's image alias 0x40952000 is a
    zero hole there (vanilla r31's region D).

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
import re
import struct
import subprocess
from dataclasses import dataclass, asdict, field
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
INTEGRATION_PATH = HERE / 'integration.json'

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
    # The Q3 stash moves with vanilla r31's region D: the RW alias
    # 0xa0ff50000 (image VA 0x40950000, inside the fenestra cjk_ext_1
    # font window on this line) -> 0xa0ff52000 (image VA 0x40952000, a
    # zero hole between the Q3 code end 0x40951538 and Q3_DATA).  The
    # fork materializes the address four times, and every form needs
    # its own rewrite:
    #   0x409628F0  the opengate unit's pool literal (the low half of
    #                the qword; windows.json opengate.word_diffs);
    #   0x40951400  Q3 code, movz x10 chain head (+0x1400 of the Q3 code
    #   0x40951424  edit), x8 chain heads at +0x1424 and +0x14B8: the
    #   0x409514B8  vendored generator emits `movz xN,#0` followed by
    #                three movk (quality.py mov_x64 over STASH_AT), so
    #                only the movz immediate changes, #0 -> #0x2000.
    # vanilla's builder patched the generator constant (region D of
    # build_nfp_v050_bundle.py); the vendored tree is frozen here, so
    # the redirect carries all four sites (review finding C-1).
    dict(kind='redirect',
         sites=[(0x409628F0, 0x409628F8),
                (0x40951400, 0x40951404),
                (0x40951424, 0x40951428),
                (0x409514B8, 0x409514BC)],
         values={0x0FF50000: 0x0FF52000,
                 0xD280000A: 0xD284000A,     # movz x10,#0 -> movz x10,#0x2000
                 0xD2800008: 0xD2840008},    # movz x8, #0 -> movz x8, #0x2000
         note='Q3 stash: the RW alias 0xa0ff50000 -> 0xa0ff52000 in all '
              'four materializations (the opengate unit literal at '
              '0x409628F0 and the three movz/movk chains the vendored '
              'generator emits into the Q3 code at 0x40951400/0x40951424/'
              '0x409514B8); the Q3 code/data/gui tables at '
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
    """What apply() did; every count is over the run that produced it.

    The write ranges are MAIN-relative merged sorted [start, end)
    intervals.  edit_write_ranges holds the fork edit payloads,
    unit_write_ranges the relocated unit placements,
    revert_write_ranges the v0.4 revert rows, write_ranges their union
    (everything apply() wrote) and write_plan_ranges what write_plan()
    predicted for the edits and units: apply() iterates that plan, so
    the two agree by construction (diff_audit.py's apply_replay is the
    check that compares them on the real base).  diff_audit.py
    attributes the integrated-versus-vanilla difference with these
    ranges, never with the rule regions.
    """
    schema: str = 'nfp-aio.apply/v2'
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
    redirect_sites_unrewritten: list[int] = field(default_factory=list)
    value_scan_words: int = 0
    value_scan_ram_qwords: int = 0
    value_scan_flagged: int = 0
    ram_alias_chains: int = 0
    ram_alias_literals: int = 0
    ram_alias_flagged: int = 0
    stash_materializations: dict[str, int] = field(default_factory=dict)
    edit_write_ranges: list[tuple[int, int]] = field(default_factory=list)
    unit_write_ranges: list[tuple[int, int]] = field(default_factory=list)
    revert_write_ranges: list[tuple[int, int]] = field(default_factory=list)
    write_ranges: list[tuple[int, int]] = field(default_factory=list)
    write_plan_ranges: list[tuple[int, int]] = field(default_factory=list)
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
                      counter: list[int],
                      hits: dict[int, int] | None = None) -> bytes:
    """The edit's new bytes with every ruled word value rewritten.

    hits, when given, collects per site (its start VA) how many words
    the rewrite replaced there; apply() refuses a site that stays at
    zero (redirect completeness).
    """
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
                    if hits is not None:
                        hits[lo] = hits.get(lo, 0) + 1
    return bytes(data)


class _Writes:
    """The byte ranges one writer class wrote, merged on demand."""

    def __init__(self):
        self.ranges: list[tuple[int, int]] = []

    def write(self, off: int, data: bytes) -> None:
        self.ranges.append((off, off + len(data)))

    def merged(self) -> list[tuple[int, int]]:
        return _merge(self.ranges)


def write_plan(edits: list[dict], rules: list[dict[str, Any]] | None = None,
               units_table: dict[str, Any] | None = None) -> dict[str, Any]:
    """The fork edits apply() will write, decided before any write.

    Two edit classes never reach the image: an edit whose span equals a
    units_relocated unit's placement span (apply() drops it and writes
    the frozen unit file instead) and an edit a skip rule covers (a
    single-writer site fenestra owns).  An edit a skip rule only partly
    covers is an error here exactly as in apply(): the rule is extended
    or the edit is split, never partially applied.  Everything else is
    written.  apply() iterates this plan, so the plan's ranges are by
    construction the ranges apply() writes; diff_audit.py and
    contract_runner.py read the same plan to attribute bytes.

    Returns {'stream': the edits to write, in order, 'edit_ranges':
    their merged MAIN-relative spans, 'unit_ranges': the merged spans
    of the unit placements, 'skipped_edits': the edits the skip rules
    suppress (apply() still asserts their stock pre-image), 'dropped':
    the units whose placement edit was dropped, 'skipped' and
    'superseded': the counts}.
    """
    rules = RULES if rules is None else rules
    units_table = {} if units_table is None else units_table
    skip_sites = [(lo, hi) for rule in rules if rule['kind'] == 'skip'
                  for lo, hi in rule['sites']]
    placement_spans = {
        (int(record['base'], 16), int(record['base'], 16) + record['bytes']):
        name for name, record in units_table.items()}
    stream, skipped_edits, dropped = [], [], {}
    for edit in edits:
        span = (BASE + edit['offset'], BASE + edit['end'])
        name = placement_spans.get(span)
        if name is not None and units_table[name].get(
                'placement_source', 'units_relocated') == 'units_relocated':
            dropped.setdefault(name, []).append(edit)
            continue
        skipping = [(lo, hi) for lo, hi in skip_sites
                    if lo < span[1] and span[0] < hi]
        if skipping:
            if not _Cover(skipping).contains(span[0], span[1]):
                raise ValueError(
                    f'apply: edit at {span[0]:#x}..{span[1]:#x} is only '
                    'partly covered by a skip rule -- extend the rule or '
                    'split the edit')
            skipped_edits.append(edit)
            continue
        stream.append(edit)
    unit_ranges = sorted(
        (int(record['base'], 16) - BASE,
         int(record['base'], 16) - BASE + record['bytes'])
        for record in units_table.values()
        if record.get('placement_source', 'units_relocated') == 'units_relocated')
    return {
        'stream': stream,
        'skipped_edits': skipped_edits,
        'skipped': len(skipped_edits),
        'superseded': sum(len(v) for v in dropped.values()),
        'dropped': {name: len(edits) for name, edits in dropped.items()},
        'edit_ranges': _merge([(e['offset'], e['end']) for e in stream]),
        'unit_ranges': _merge(unit_ranges),
    }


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
    plan = write_plan(edits, rules, units_table)
    stream: list[dict] = plan['stream']
    report.edits_dropped_for_placement = plan['superseded']
    for name, record in units_table.items():
        base_va, nbytes = int(record['base'], 16), record['bytes']
        span = (base_va, base_va + nbytes)
        source = record.get('placement_source', 'units_relocated')
        if source not in ('units_relocated', 'compose_placements'):
            raise ValueError(f'apply: unit {name} has unknown '
                             f'placement_source {source!r}')
        present = span in span_to_unit and any(
            (BASE + e['offset'], BASE + e['end']) == span for e in stream)
        if source == 'units_relocated' and name not in plan['dropped']:
            raise ValueError(
                f'apply: unit {name} ({record["base"]}, {nbytes} B) has no '
                'compose placement edit to drop -- the collected edits and '
                'windows.json disagree')
        if source == 'compose_placements' and not present:
            raise ValueError(
                f'apply: unit {name} ({record["base"]}, {nbytes} B) has no '
                'mapped compose placement edit -- the collected edits and '
                'windows.json disagree')

    # ---- 3. every planned edit through the rules -------------------------
    edits_written = _Writes()
    units_written = _Writes()
    revert_written = _Writes()
    redirect_hits: dict[int, int] = {}
    redirect_count = [0]
    report.edits = len(stream)
    d_stops = [s.stop for s in d_spans]
    for rec in revert_rows:
        revert_written.write(rec['offset'], bytes(rec['size']))

    # The skip rules' stock pre-image assertions run on the reverted
    # base for every edit the plan suppresses.
    for edit in plan['skipped_edits']:
        off, end = edit['offset'], edit['end']
        site = (BASE + off, BASE + end)
        for rule in skip_rules:
            if not any(s < site[1] and site[0] < e for s, e in rule['sites']):
                continue
            if rule.get('expect_stock') and bytes(img[off:end]) != edit['old']:
                raise ValueError(
                    f'apply: skip rule at {site[0]:#x} asserts the '
                    'stock pre-image, but the base holds '
                    f'{bytes(img[off:end]).hex()} (edit old '
                    f'{edit["old"].hex()}) -- {rule["note"]}')
        report.edits_skipped += 1

    for edit in stream:
        off, end = edit['offset'], edit['end']
        site = (BASE + off, BASE + end)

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
            payload = _redirect_payload(edit, redirect_rules, redirect_count,
                                        redirect_hits)
            img[off:end] = payload
            edits_written.write(off, payload)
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
            payload = _redirect_payload(edit, redirect_rules, redirect_count,
                                        redirect_hits)
            img[off:end] = payload
            edits_written.write(off, payload)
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
        payload = _redirect_payload(edit, redirect_rules, redirect_count,
                                    redirect_hits)
        img[off:end] = payload
        edits_written.write(off, payload)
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
        units_written.write(off, data)
        report.units_placed += 1
        report.unit_placement_bytes += nbytes

    # ---- the write ranges, and their agreement with the plan -------------
    report.redirect_rewrites = redirect_count[0]
    report.edit_write_ranges = edits_written.merged()
    report.unit_write_ranges = units_written.merged()
    report.revert_write_ranges = revert_written.merged()
    # fork_ranges: what the fork layer wrote (edits and units); the
    # guards, the value scan and the census read it.  The revert rows
    # restored stock and are reported apart.
    fork_ranges = _merge(edits_written.ranges + units_written.ranges)
    merged = fork_ranges
    report.write_ranges = _merge(edits_written.ranges + units_written.ranges
                                 + revert_written.ranges)
    report.written_bytes = sum(hi - lo for lo, hi in report.write_ranges)
    plan_ranges = _merge(plan['edit_ranges'] + plan['unit_ranges'])
    report.write_plan_ranges = plan_ranges
    # Fix wave 2 (C): no write-ranges-equal-plan assertion here.  apply()
    # iterates plan['stream'] itself, so the equality holds by
    # construction and the check could never fire.  The real defense
    # against a drift between the plan and the image is diff_audit.py's
    # apply_replay(), which re-runs apply() on the apply-point base and
    # compares the writes it read off the final image with the plan.

    # ---- redirect completeness --------------------------------------------
    unrewritten = sorted(
        lo for rule in redirect_rules for lo, _hi in rule['sites']
        if not redirect_hits.get(lo))
    report.redirect_sites_unrewritten = unrewritten
    if unrewritten:
        raise ValueError(
            'apply: redirect site(s) never rewritten: '
            + ', '.join(f'{va:#x}' for va in unrewritten)
            + ' -- no applied edit carried a mapped word there (a stale '
            'rule, or the edit that carries it was skipped or dropped)')

    # ---- guards -----------------------------------------------------------
    writes = merged
    for va, va_end in FINAL_SITES:
        if _touches(writes, va - BASE, va_end - BASE):
            raise ValueError(
                f'apply: the final site {va:#x} was written -- apply must '
                'never write it (apply_final owns it; add a skip rule)')
    for rule in skip_rules:
        for lo, hi in rule['sites']:
            if _touches(writes, lo - BASE, hi - BASE):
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

    # ---- 5b. the RAM alias census over everything the fork wrote ---------
    hits = ram_constants(img, BASE, ranges=fork_ranges)
    report.ram_alias_chains = sum(h['kind'] == 'chain' for h in hits)
    report.ram_alias_literals = sum(h['kind'] == 'literal' for h in hits)
    flagged = ram_alias_census(hits, fenestra_regions())
    report.ram_alias_flagged = len(flagged)
    if flagged:
        raise ValueError('apply: RAM alias census failures (a fork '
                         'constant names a fenestra region as RAM):\n  '
                         + '\n  '.join(flagged[:8])
                         + (f'\n  (+{len(flagged) - 8} more)'
                            if len(flagged) > 8 else ''))

    # ---- 5c. the Q3 stash fact over the whole image ----------------------
    stash = ram_constants(img, BASE, band=STASH_PAGE)
    report.stash_materializations = {
        'chains': sum(h['kind'] == 'chain' for h in stash),
        'literals': sum(h['kind'] == 'literal' for h in stash)}
    wrong = [h for h in stash if h['value'] != STASH_VALUE]
    if wrong:
        raise ValueError(
            'apply: Q3 stash materializations that differ from '
            f'{STASH_VALUE:#x}:\n  '
            + '\n  '.join(f"{h['kind']} {h['value']:#x} at {h['va']:#x}"
                          + (f" (chain start {h['start']:#x})"
                             if h['kind'] == 'chain' else '')
                          for h in wrong[:8])
            + (f'\n  (+{len(wrong) - 8} more)' if len(wrong) > 8 else ''))
    # The count pin holds for the vendored compose's own edit set (the
    # default path); a test's hand-written edit list carries what it
    # carries, and the value check above still applies to it.
    if edits is None and report.stash_materializations != dict(STASH_EXPECTED):
        raise ValueError(
            'apply: the image carries '
            + ', '.join(f'{n} {kind}' for kind, n in sorted(
                report.stash_materializations.items()))
            + f' materialization(s) of the Q3 stash page '
            f'[{STASH_PAGE[0]:#x}..{STASH_PAGE[1]:#x}); the fork emits '
            + ', '.join(f'{n} {kind}' for kind, n in sorted(
                STASH_EXPECTED.items()))
            + ' (three generator chains and the opengate unit literal) '
            '-- re-audit the redirect rule and the vendored generator')

    # ---- revert rows the fork writes never touch --------------------------
    for rec in revert_rows:
        if not _touches(fork_ranges, rec['offset'],
                        rec['offset'] + rec['size']):
            report.revert_rows_not_rewritten += 1

    report.out_sha256 = hashlib.sha256(bytes(img)).hexdigest()
    return report


def _touches(merged: list[tuple[int, int]], lo: int, hi: int) -> bool:
    """[lo, hi) intersects a sorted merged interval list."""
    pos = bisect.bisect_right(merged, (lo, 1 << 62)) - 1
    if pos >= 0 and merged[pos][0] < hi and lo < merged[pos][1]:
        return True
    # pos names the last interval that starts at or before lo.  When it
    # ends at or before lo (a gap), or when no interval starts at or
    # before lo, the query can still reach into merged[pos + 1] (fix
    # wave 2, review finding A1: the guards and the revert-rows count
    # missed every intersection that sat across a gap).
    pos += 1
    return pos < len(merged) and merged[pos][0] < hi and lo < merged[pos][1]


# ------------------------------------------------ the RAM constant scanner
#
# The firmware's main image section also lives in RAM at its image VA
# plus the vendored alias offset (z8opengate/patcher.py Q3_ALIAS =
# 0x9CF600000: section VA 0x40200000 is RAM 0xA0F800000), so a fork
# constant in [0xA00000000, 0xB00000000) names an image VA as RAM.  The
# fork writes zero holes of the image that way (the Q3 movie-block
# stash); the same arithmetic turns a fenestra bank into scratch RAM
# when a reconciliation moves the wrong half of a value (review finding
# C-1).  A value in that band is materialized in exactly two forms: a
# 64-bit MOVZ/MOVK chain (the band needs the shift-32 half, so the
# chain always contains a wide move with hw 2 or 3) or an 8-byte
# literal.  Both prefilters below select candidate positions at C
# speed; the Python side decodes a few words per candidate.

_MASK64 = (1 << 64) - 1
_CHAIN_REACH = 36       # bytes between two words of one chain (the
                        # vendored planner's nine words)
_CHAIN_BACK = 64        # bytes scanned back for the chain's seed
# 64-bit MOVZ/MOVN/MOVK, little-endian bytes b0 b1 b2 b3: b3 is
# 0x92/0xD2/0xF2 (sf=1, opc 00/10/11) and b2 carries the fixed bits 1,0,
# hw and the top five immediate bits, so b2 is 0x80..0xEF.
_WIDE_OPCODES = b'[\x92\xd2\xf2]'
# A RAM-band value needs its shift-32 half, so one word of every chain
# is a wide move with hw 2 or 3 (b2 = 0xC0..0xEF): the band-wide
# prefilter.  A 64 KiB page of the band also fixes the shift-16 half,
# so a page band selects on that word instead (built per band below).
_WIDE_HW2_3 = re.compile(rb'(?=[\x00-\xff][\x00-\xff][\xc0-\xef]'
                         + _WIDE_OPCODES + b')')
_PREFILTERS: dict[tuple[int, int], tuple] = {}


def _prefilters(band: tuple[int, int]) -> tuple:
    """(chain regex, literal tail regex, tail offset) for a value band.

    The literal tail is the fixed high part of every in-band value: for
    a band no wider than one page that is bytes 2..7 of the qword, for
    a wider band bytes 4..7 must all agree (the RAM band reads
    0x0000000A_xxxxxxxx, so they are 0A 00 00 00).
    """
    lo, hi = band
    if band in _PREFILTERS:
        return _PREFILTERS[band]
    if hi - lo == 0x10000 and lo % 0x10000 == 0:
        imm = (lo >> 16) & 0xFFFF
        low, high = (imm & 7) << 5, ((imm & 7) << 5) | 0x1F
        chain_re = re.compile(
            rb'(?=[' + bytes([low]) + b'-' + bytes([high])
            + bytes([(imm >> 3) & 0xFF, 0xA0 | (imm >> 11)])
            + _WIDE_OPCODES + b')')
        tail, shift = lo.to_bytes(8, 'little')[2:], 2
    else:
        assert (lo | (hi - 1)) >> 40 == 0, 'band wider than the RAM band'
        assert (lo >> 32, (hi - 1) >> 32) == (0xA, 0xA), \
            'the literal tail rule holds for the RAM band only'
        chain_re, tail, shift = _WIDE_HW2_3, b'\x0a\x00\x00\x00', 4
    built = (chain_re, re.compile(b'(?=' + re.escape(tail) + b')'), shift)
    _PREFILTERS[band] = built
    return built


# The Q3 stash facts: vanilla r31's region D value, the page the fork's
# own value shares with it, and the materializations the fork emits.
STASH_VALUE = 0xA0FF52000
STASH_PAGE = (0xA0FF50000, 0xA0FF60000)
STASH_EXPECTED = {'chains': 3, 'literals': 1}


def q3_alias() -> int:
    """The vendored image-VA-to-RAM alias offset (z8opengate.patcher
    Q3_ALIAS), read from the vendored module and provenance-checked."""
    bundle.ensure_vendor()
    import z8opengate.patcher as opengate
    bundle.require_vendored(opengate, 'z8opengate.patcher')
    return opengate.Q3_ALIAS


def fenestra_regions() -> list[tuple[str, int, int]]:
    """The regions the fork must not name as RAM: the sixteen custom RX
    banks of build.py's audit_nofenestra_final and the two font windows
    of integration.json fenestra_font_windows."""
    font = json.loads(INTEGRATION_PATH.read_text()).get(
        'fenestra_font_windows', {})
    return list(bundle.fenestra_banks()) + [
        (name, int(lo, 16), int(hi, 16)) for name, (lo, hi) in font.items()]


def _wide_move(word: int) -> tuple[str, int, int, int] | None:
    """(kind, hw, imm16, rd) of a 64-bit MOVZ/MOVN/MOVK word, else None."""
    shape = word & 0xFF800000
    if shape == 0xD2800000:
        kind = 'movz'
    elif shape == 0xF2800000:
        kind = 'movk'
    elif shape == 0x92800000:
        kind = 'movn'
    else:
        return None
    return kind, (word >> 21) & 3, (word >> 5) & 0xFFFF, word & 31


def _previous_move(word, end: int, register: int):
    """The nearest earlier wide move on `register` within _CHAIN_REACH
    bytes before `end`: (offset, decoded) or None."""
    probe = end - 4
    while probe >= 0 and end - probe <= _CHAIN_REACH:
        move = _wide_move(word(probe))
        if move is not None and move[3] == register:
            return probe, move
        probe -= 4
    return None


def _chain_through(data, base_va: int, off: int) -> list[dict]:
    """Every RAM-band value the MOVZ/MOVK chain over the wide move at
    `off` puts into its register.

    The chain starts at the nearest MOVZ/MOVN on the same register
    with each earlier word within _CHAIN_REACH bytes and at most
    _CHAIN_BACK bytes in all (a MOVK without a seed in that window is
    an unseeded chain: the halves below its first shift are unknown and
    read as zero, flagged seeded=False).  It ends at the last MOVK on
    that register with each next word within _CHAIN_REACH bytes, the
    reach the vendored value planner (relocation._plan_value_rewrites)
    reads; a new MOVZ/MOVN on the register ends it.  The fork's block
    assembler derives a second constant from a finished one with more
    MOVK words (mov_x64 then a low-half movk), so every word after
    which the register holds a RAM-band value is one hit, not only the
    last.  Instructions on other registers may interleave; a write to
    the chain register by any other instruction ends no chain here,
    the same limit the vendored planner has.
    """
    def word(at: int) -> int:
        return struct.unpack_from('<I', data, at)[0]

    move = _wide_move(word(off))
    if move is None:
        return []
    register = move[3]
    first = off
    while off - first < _CHAIN_BACK:
        previous = _previous_move(word, first, register)
        if previous is None:
            break
        first = previous[0]
        if previous[1][0] != 'movk':
            break
    value, previous, seeded, pos = 0, None, False, first
    hits = []
    while True:
        kind, hw, imm, _rd = _wide_move(word(pos))
        shift = 16 * hw
        if kind == 'movz':
            value, seeded = imm << shift, True
        elif kind == 'movn':
            value, seeded = ~(imm << shift) & _MASK64, True
        else:
            value = (value & ~(0xFFFF << shift) & _MASK64) | (imm << shift)
        # A MOVK that writes the half the register already holds (the
        # zero top half of mov_x64) leaves the value: no new constant.
        if RAM_BAND[0] <= value < RAM_BAND[1] and value != previous \
                and pos >= off:
            hits.append({'kind': 'chain', 'va': base_va + pos,
                         'start': base_va + first, 'value': value,
                         'register': register, 'seeded': seeded})
        previous = value
        following = None
        probe = pos + 4
        while probe <= pos + _CHAIN_REACH and probe + 4 <= len(data):
            nxt = _wide_move(word(probe))
            if nxt is not None and nxt[3] == register:
                if nxt[0] == 'movk':
                    following = probe
                break               # a new seed ends the chain
            probe += 4
        if following is None:
            break
        pos = following
    return hits


def ram_constants(data, base_va: int,
                  ranges: list[tuple[int, int]] | None = None,
                  band: tuple[int, int] = RAM_BAND) -> list[dict]:
    """Every 64-bit constant in `data` (mapped at `base_va`) whose value
    lies in `band`, as MOVZ/MOVK chains and 8-byte-aligned literals.

    `ranges` limits the scan to merged sorted data-relative [start,
    end) intervals (each one scanned as its own slice, widened by the
    chain reach); None scans everything.  A chain hit is one word of
    a chain after which the register holds an in-band value:
    {'kind': 'chain', 'va', 'start', 'value', 'register', 'seeded'}.
    A literal hit is {'kind': 'literal', 'va', 'value'}.  Hits come
    sorted by VA.
    """
    lo, hi = band
    chain_re, tail_re, tail_shift = _prefilters(band)
    # Without ranges the regexes run over the whole buffer once; with
    # ranges each merged range is scanned as its own slice, widened by
    # the chain reach on both sides so a chain word at a range edge
    # still finds its seed, and only hits inside the range count.
    if ranges is None:
        slices = [(0, len(data), 0, len(data))]
    else:
        slices = [(max(0, lo - _CHAIN_BACK), min(len(data), hi + _CHAIN_REACH),
                   lo, hi) for lo, hi in ranges]
    chains: dict[tuple[int, int], dict] = {}
    literals: dict[int, dict] = {}
    for begin, stop, keep_lo, keep_hi in slices:
        piece = data[begin:stop]
        piece_va = base_va + begin
        for match in chain_re.finditer(piece):
            off = match.start()
            if (piece_va + off) % 4:
                continue
            for hit in _chain_through(piece, piece_va, off):
                if lo <= hit['value'] < hi \
                        and keep_lo <= hit['va'] - base_va < keep_hi:
                    chains.setdefault((hit['start'], hit['va']), hit)
        for match in tail_re.finditer(piece):
            off = match.start() - tail_shift
            if off < 0 or off + 8 > len(piece) or (piece_va + off) % 8:
                continue
            value = struct.unpack_from('<Q', piece, off)[0]
            if lo <= value < hi and keep_lo <= begin + off < keep_hi:
                literals[begin + off] = {'kind': 'literal',
                                         'va': piece_va + off,
                                         'value': value}
    return sorted(list(chains.values()) + list(literals.values()),
                  key=lambda h: (h['va'], h['kind']))


def ram_alias_census(hits: list[dict],
                     regions: list[tuple[str, int, int]],
                     alias: int | None = None) -> list[str]:
    """The hits whose RAM alias (value minus the vendored Q3_ALIAS) lies
    inside one of `regions`, one message per hit."""
    alias = q3_alias() if alias is None else alias
    flagged = []
    for hit in hits:
        va = hit['value'] - alias
        for name, lo, hi in regions:
            # An unseeded chain reads its halves below the first shift
            # as zero: the real alias lies somewhere in that 64 KiB page.
            page = 0x10000 if hit.get('seeded') is False else 1
            if lo < va + page and va < hi:
                where = (f" (chain start {hit['start']:#x}"
                         + (', unseeded' if page != 1 else '') + ')'
                         if hit['kind'] == 'chain' else '')
                flagged.append(
                    f"{hit['kind']} constant {hit['value']:#x} at "
                    f"{hit['va']:#x}{where} aliases {va:#x} inside the "
                    f"fenestra region {name} [{lo:#x}..{hi:#x})")
    return flagged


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


__all__ = ['apply', 'RULES', 'ApplyReport', 'rule_intervals', 'write_plan',
           'ram_constants', 'ram_alias_census', 'fenestra_regions',
           'q3_alias']
