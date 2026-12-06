#!/usr/bin/env python3
"""P3 differential audit: the integrated image against the vanilla r31 image.

Both images come out of the same fenestra pipeline with the same stock
input, the same fenestra sources and the same toolchain.  They differ
only where the NFP layer differs: the integrated image carries the fork
six-group layer through nfp_aio, the vanilla image carries the embedded
NFP v0.5.1 layer.  This audit proves that statement mechanically: every
byte where the two main.main images differ must lie inside a window
derived from the integration artifacts, and the fenestra banks plus the
single-writer sites must be byte-identical.

Attribution classes (MAIN-relative [start, end) intervals).  Fix
wave 1 (finding I-2) changed them from regions to writes: the first
freeze explained a differing byte whenever it lay inside one of the
451 revert windows or one of the big rule regions, whether or not a
fork write had put it there.  Now a byte is attributed to the writer
that put it in the image:

  chain_final_sites   the two words apply_final writes: 0x4032E130 (the
                      chain head) and 0x403DB694 (the delayed sp-af
                      hook); bundle.CHAIN
  build_id            the Build ID word at 0x401FE060
  relocated_units     the windows.json unit spans, as far as apply()
                      wrote them
  fork_edits          the rest of apply()'s edit payload writes
  revert_residual     the bytes inside the revert rows that no apply()
                      write covers: reported as an explicit list

apply.write_plan() gives the ranges: apply() iterates that plan, so the
plan is the build's actual fork writes.  apply_replay() below is the
independent defense: it re-runs apply() on the apply-point base and
compares.  The differences inside the revert rows that fork
writes do explain come out as an explicit list too, one group per
revert row and writer.  The rule regions (apply.RULES) stay in the
report as reference windows and explain nothing by themselves.  A
byte outside every class fails and names its site.  The fenestra
banks plus the single-writer sites must be byte-identical.

With the apply-point base on disk (build/base_stage0_pre_nfp.bin, the
hash facts.json pins) the audit replays apply() and reads two facts
off the replay: its fork writes equal the plan, and they reach the
final image unchanged except for the Stage 1 word at 0x40EA3638 (the
one documented overwrite, live_writer_wrap over the fork bl).

The audit also closes apply_final: restoring the two pinned pre-images
and restamping the Build ID must give back the main.main hash Stage 3
produced before apply_final ran (stage3/main.json, pinned in
integration.json as pre_final_main_sha256), and the restored Build ID
is the pinned pre_final_build_id.  So apply_final changed exactly
those eight bytes and the Build ID.

Usage (from research/z8-live/from-stock-v71r7/):

  python3 assets/nfp_aio/diff_audit.py --build-dir out-aio-f1 \
      --vanilla-dir out-p0-b [--json report.json]

The tool compares the five hashes of the build directory with
integration.json first (--skip-pins leaves that out).  Exit status 0
when the window list closes, 1 otherwise.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
import sys
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import bundle  # noqa: E402  (sibling: compute_d, CHAIN, the constants)
import contract_runner as runner  # noqa: E402  (sibling: the shared context)

BASE = bundle.BASE
MAIN_BYTES = bundle.MAIN_BYTES
BUILD_ID_VA = bundle.BUILD_ID_VA

CLASSES = ('chain_final_sites', 'build_id', 'relocated_units',
           'fork_edits', 'revert_residual')
# The apply-point base of the build (the dump the re-freeze steps of
# README.md make): with it the audit replays apply().
BASE_FIX = HERE.parents[4] / 'build' / 'base_stage0_pre_nfp.bin'
# The one custom bank of build.py's audit that is NFP-layer territory,
# not fenestra code: vanilla's v0.5.1 bank, free on the integrated line.
NFP_LAYER_BANK = 'nfp_v051'
# The one fork write a later stage overwrites on purpose: Stage 1 puts
# live_writer_wrap over the fork bl at 0x40EA3638 (design section 9).
OVERLAY_SITE_HEX = '0x40ea3638'


class AuditError(ValueError):
    """The window list did not close; the message names the site."""


def need(ok, message):
    if not ok:
        raise AuditError('Differential audit: ' + message)


# -------------------------------------------------------------- intervals

def merge(intervals) -> list[tuple[int, int]]:
    """Sorted merged [start, end) intervals."""
    out: list[tuple[int, int]] = []
    for lo, hi in sorted(intervals):
        if out and lo <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], hi))
        else:
            out.append((lo, hi))
    return out


def covers(merged, lo: int, hi: int) -> bool:
    """[lo, hi) lies inside the union of a sorted merged interval list."""
    import bisect
    pos = bisect.bisect_right(merged, (lo, 1 << 62)) - 1
    return pos >= 0 and merged[pos][0] <= lo and hi <= merged[pos][1]


def uncovered(merged, lo: int, hi: int) -> list[tuple[int, int]]:
    """The parts of [lo, hi) outside the union of a merged interval list."""
    import bisect
    out: list[tuple[int, int]] = []
    pos = lo
    index = bisect.bisect_right(merged, (pos, 1 << 62)) - 1
    if index < 0 or merged[index][1] <= pos:
        index += 1
    while pos < hi:
        if index >= len(merged) or merged[index][0] >= hi:
            out.append((pos, hi))
            break
        start, stop = merged[index]
        if start > pos:
            out.append((pos, start))
        pos = max(pos, stop)
        index += 1
    return out


def intersect(intervals, cover) -> list[tuple[int, int]]:
    """intervals minus the parts outside cover (both sorted merged)."""
    out: list[tuple[int, int]] = []
    for lo, hi in merge(intervals):
        out.extend(subtract([(lo, hi)], uncovered(merge(cover), lo, hi)))
    return out


def byte_spans(image: bytes, other: bytes, ranges) -> list[tuple[int, int]]:
    """The maximal [start, end) spans inside `ranges` where two images
    differ byte for byte."""
    out: list[tuple[int, int]] = []
    for lo, hi in merge(ranges):
        if image[lo:hi] == other[lo:hi]:
            continue
        run = None
        for at in range(lo, hi):
            if image[at] != other[at]:
                run = [at, at + 1] if run is None else [run[0], at + 1]
            elif run is not None:
                out.append(tuple(run))
                run = None
        if run is not None:
            out.append(tuple(run))
    return merge(out)


def subtract(intervals, gaps) -> list[tuple[int, int]]:
    """intervals minus gaps (both lists of sorted disjoint intervals)."""
    gaps = merge(gaps)
    out: list[tuple[int, int]] = []
    for lo, hi in intervals:
        pos = lo
        for start, stop in gaps:
            if stop <= pos or start >= hi:
                continue
            if start > pos:
                out.append((pos, start))
            pos = max(pos, stop)
            if pos >= hi:
                break
        if pos < hi:
            out.append((pos, hi))
    return out


# --------------------------------------------------------------- windows

def skip_sites() -> list[tuple[int, int]]:
    """The skip-rule sites of apply.RULES as MAIN-relative intervals: the
    single-writer sites apply() must never write."""
    import apply as apply_mod
    return merge([(lo - BASE, hi - BASE)
                  for rule in apply_mod.RULES if rule['kind'] == 'skip'
                  for lo, hi in rule['sites']])


def static_windows() -> dict[str, list[tuple[int, int]]]:
    """The reference windows that need no build directory.

    chain_final_sites from bundle.CHAIN, build_id from the fenestra
    Build ID site, relocated_units from windows.json, r_write_windows
    from the non-skip rules of apply.RULES (the window families' new
    segments included), revert_windows from revert_manifest.json.  All
    MAIN-relative.  chain_final_sites, build_id and relocated_units
    are attribution classes; r_write_windows and revert_windows are
    reference lists (the residual class is the part of revert_windows
    no apply() write covers).
    """
    import apply as apply_mod
    windows = runner.windows_json()
    chain_sites = sorted(int(site, 16) for site in bundle.CHAIN)
    write = []
    for rule in apply_mod.RULES:
        if rule['kind'] == 'window':
            record = windows['families'][rule['family']]
            write.extend((int(segment['new'][0], 16), int(segment['new'][1], 16))
                         for segment in record.get('segments') or [{'new': record['new']}])
        elif rule['kind'] != 'skip':
            write.extend(rule['sites'])
    rows = json.loads((HERE / 'revert_manifest.json').read_text())['rows']
    return {
        'chain_final_sites': merge([(va - BASE, va - BASE + 4) for va in chain_sites]),
        'build_id': [(BUILD_ID_VA - BASE, BUILD_ID_VA - BASE + 4)],
        'relocated_units': merge([(int(record['base'], 16) - BASE,
                                   int(record['base'], 16) - BASE + record['bytes'])
                                  for record in windows['units'].values()]),
        'r_write_windows': merge([(lo - BASE, hi - BASE) for lo, hi in write]),
        'revert_windows': merge([(row['offset'], row['offset'] + row['size'])
                                 for row in rows]),
    }


def fork_edit_windows(ctx: SimpleNamespace) -> dict:
    """The mapped compose edits that reach the image, as MAIN-relative
    windows (the reference list the first freeze attributed with).
    The eight edits a skip rule suppresses and the fourteen compose
    placement edits the units_relocated files replace are counted but
    not listed (the relocated_units class covers those).  ctx.
    skip_sites carries VA intervals (apply.RULES sites); the edit
    offsets and every window here are MAIN-relative."""
    skip = merge([(lo - BASE, hi - BASE) for lo, hi in ctx.skip_sites])
    superseded = {(int(record['base'], 16) - BASE,
                   int(record['base'], 16) - BASE + record['bytes'])
                  for record in ctx.windows['units'].values()
                  if record.get('placement_source', 'units_relocated') == 'units_relocated'}
    windows, n_skipped, n_superseded = [], 0, 0
    for edit in ctx.edits:
        span = (edit['offset'], edit['end'])
        if span in superseded:
            n_superseded += 1
            continue
        if any(s < span[1] and span[0] < e for s, e in skip):
            n_skipped += 1
            continue
        windows.append(span)
    return {'windows': merge(windows), 'skipped': n_skipped,
            'superseded': n_superseded, 'edits': len(ctx.edits)}


def apply_write_ranges(ctx: SimpleNamespace) -> tuple[list, dict]:
    """The ranges apply() wrote for the fork layer (MAIN-relative) and
    the plan they come from (contract_runner.fork_write_ranges: apply.
    write_plan over the mapped edits, RULES and windows.json)."""
    return runner.fork_write_ranges(ctx)


def default_dirs():
    """(integrated build directory, vanilla build directory) from the
    environment or the worktree defaults."""
    root = HERE.parents[4]
    build = os.environ.get('NFP_AIO_BUILD_DIR', root / 'out-aio-f1')
    vanilla = os.environ.get('NFP_AIO_VANILLA_DIR', root / 'out-p0-b')
    if (Path(build) / 'main.main').is_file() and (Path(vanilla) / 'main.main').is_file():
        return Path(build), Path(vanilla)
    return None


def load_context_from_dirs(build_dir, vanilla_dir):
    """load_context for two directories that may be absent (None then)."""
    build_dir, vanilla_dir = Path(build_dir), Path(vanilla_dir)
    if not ((build_dir / 'main.main').is_file()
            and (vanilla_dir / 'main.main').is_file()):
        return None
    return runner.load_context(build_dir, vanilla_dir)


def load_context(build_dir, vanilla_dir) -> SimpleNamespace:
    """The shared context (contract_runner.load_context): the mapped
    edits, windows.json, the pins, the fenestra regions and the vanilla
    image."""
    return runner.load_context(build_dir, vanilla_dir)


# ----------------------------------------------------------------- audit

def _word(image, va):
    return struct.unpack_from('<I', image, va - BASE)[0]


def _qword(image, va):
    return struct.unpack_from('<Q', image, va - BASE)[0]


def _target(va, word):
    if word >> 26 not in (5, 37):
        return None
    return va + (((word & 0x3FFFFFF) ^ 0x2000000) - 0x2000000) * 4


def _build_id(image: bytes) -> int:
    scratch = bytearray(image)
    struct.pack_into('<I', scratch, BUILD_ID_VA - BASE, 0)
    return struct.unpack('<I', hashlib.sha256(bytes(scratch)).digest()[:4])[0] | 0x01000000


def attribute(integrated: bytes, ctx: SimpleNamespace) -> dict:
    """Attribute every differing byte to the writer that put it there.

    Returns the diff spans, the per-class tally, the explicit lists
    (revert_residual: the revert-row bytes no apply() write covers;
    revert_window_differences: the revert-row bytes fork writes
    explain, one group per row and writer; outside: the bytes no class
    covers) and the attribution source.  Raises nothing: the caller
    decides what a non-empty list means.
    """
    import bisect
    static = static_windows()
    fork_ranges, plan = apply_write_ranges(ctx)
    rows = json.loads((HERE / 'revert_manifest.json').read_text())['rows']
    classes = [
        ('chain_final_sites', static['chain_final_sites']),
        ('build_id', static['build_id']),
        ('relocated_units', intersect(static['relocated_units'],
                                      fork_ranges)),
        ('fork_edits', subtract(fork_ranges, static['relocated_units'])),
        ('revert_residual', subtract(static['revert_windows'],
                                     fork_ranges)),
    ]
    spans = [(span.start, span.stop)
             for span in bundle.compute_d(integrated, ctx.vanilla)]
    tally = {name: {'class': name, 'spans': 0, 'bytes': 0}
             for name, _ in classes}
    outside, attributed = [], []
    for start, stop in spans:
        remaining = [(start, stop)]
        for name, merged in classes:
            still = []
            for lo, hi in remaining:
                gaps = uncovered(merged, lo, hi)
                covered = subtract([(lo, hi)], gaps)
                if covered:
                    tally[name]['spans'] += len(covered)
                    tally[name]['bytes'] += sum(end - begin
                                                for begin, end in covered)
                    attributed.extend((begin, end, name)
                                      for begin, end in covered)
                still.extend(gaps)
            remaining = still
            if not remaining:
                break
        outside.extend(remaining)
    residual = [[hex(BASE + lo), hex(BASE + hi)]
                for lo, hi, name in attributed if name == 'revert_residual']

    # The differences inside revert rows that fork writes explain, one
    # group per revert row and writer: for each revert row, the diff
    # bytes inside the fork write ranges, split by the edit or unit
    # that wrote them.
    writers = sorted((edit['offset'], edit['end'], edit['purpose'])
                     for edit in plan['stream'])
    units = sorted((int(record['base'], 16) - BASE,
                    int(record['base'], 16) - BASE + record['bytes'],
                    'unit:' + name)
                   for name, record in ctx.windows['units'].items()
                   if record.get('placement_source', 'units_relocated')
                   == 'units_relocated')
    writer_list = sorted(writers + units)
    writer_starts = [w[0] for w in writer_list]
    row_starts = [row['offset'] for row in rows]
    groups: dict[tuple, dict] = {}
    for lo, hi, name in attributed:
        if name not in ('relocated_units', 'fork_edits'):
            continue
        at = lo
        while at < hi:
            index = bisect.bisect_right(row_starts, at) - 1
            row = rows[index] if index >= 0 else None
            if row is None or at >= row['offset'] + row['size']:
                # not inside a revert row: jump to the next row inside
                # this piece, or past it
                nxt = bisect.bisect_right(row_starts, at)
                at = (row_starts[nxt]
                      if nxt < len(row_starts) and row_starts[nxt] < hi else hi)
                continue
            stop = min(hi, row['offset'] + row['size'])
            # Every fork byte lies inside one writer's span, so the
            # step below always advances.
            index = bisect.bisect_right(writer_starts, at) - 1
            _wlo, whi, purpose = writer_list[index]
            stop = min(stop, whi)
            key = (row['offset'], purpose)
            group = groups.setdefault(key, {
                'row': row['va'], 'purpose': row['purpose'],
                'writer': purpose, 'bytes': 0, 'first': BASE + at})
            group['bytes'] += stop - at
            group['first'] = min(group['first'], BASE + at)
            at = stop
    listed = []
    for _key, group in sorted(groups.items()):
        qword = group['first'] & ~7
        group['first'] = hex(group['first'])
        group['integrated_qword'] = hex(_qword(integrated, qword))
        group['vanilla_qword'] = hex(_qword(ctx.vanilla, qword))
        listed.append(group)
    return {
        'spans': spans,
        'tally': [tally[name] for name, _ in classes],
        'attributed': sorted(attributed),
        'outside': [[hex(BASE + lo), hex(BASE + hi)] for lo, hi in outside],
        'revert_residual': residual,
        'revert_window_differences': listed,
        'attribution': {
            'source': 'apply.write_plan',
            'fork_write_ranges': len(fork_ranges),
            'edit_ranges': len(plan['edit_ranges']),
            'unit_ranges': len(plan['unit_ranges']),
            'edits_written': len(plan['stream']),
            'edits_skipped': plan['skipped'],
            'edits_superseded': plan['superseded'],
        },
    }


def apply_replay(integrated: bytes, ctx: SimpleNamespace) -> dict | None:
    """Replay apply() on the apply-point base and read two facts.

    Returns None when the base dump is absent.  With it: the replay's
    fork writes (edit payloads and unit placements) equal the plan, and
    the bytes apply() wrote reach the final image unchanged; the
    differing spans inside the fork write ranges are listed as
    later_stage_overwrites.
    """
    import apply as apply_mod
    if not BASE_FIX.is_file():
        return None
    base = BASE_FIX.read_bytes()
    digest = hashlib.sha256(base).hexdigest()
    need(digest == ctx.facts['base_pre_nfp_sha256'],
         f'the apply-point base {BASE_FIX} hashes {digest}, not the '
         'pinned base_pre_nfp_sha256 '
         f'{ctx.facts["base_pre_nfp_sha256"]}')
    applied = bytearray(base)
    report = apply_mod.apply(applied)
    fork_ranges, plan = apply_write_ranges(ctx)
    written = merge(report.edit_write_ranges + report.unit_write_ranges)
    overwrites = [[hex(BASE + lo), hex(BASE + hi)] for lo, hi in
                  byte_spans(bytes(applied), integrated, fork_ranges)]
    return {
        'base_sha256': digest,
        'apply_out_sha256': report.out_sha256,
        'write_ranges_equal_plan': written == fork_ranges,
        'fork_write_ranges': len(fork_ranges),
        'later_stage_overwrites': overwrites,
        'ram_alias': {'chains': report.ram_alias_chains,
                      'literals': report.ram_alias_literals,
                      'flagged': report.ram_alias_flagged},
        'stash_materializations': report.stash_materializations,
        'redirect_rewrites': report.redirect_rewrites,
    }


def audit(integrated: bytes, ctx: SimpleNamespace) -> dict:
    """Run the differential audit of `integrated` against the vanilla
    image in ctx.  Raises AuditError naming the first failing site;
    returns the report when the window list closes."""
    vanilla = ctx.vanilla
    need(vanilla is not None and len(vanilla) == MAIN_BYTES,
         'the context carries no vanilla r31 main.main')
    need(hashlib.sha256(vanilla).hexdigest() == ctx.facts['vanilla_hashes']['main'],
         'the vanilla reference image does not hash to the pinned vanilla '
         f'r31 main {ctx.facts["vanilla_hashes"]["main"]}')
    need(len(integrated) == MAIN_BYTES,
         f'the integrated image is {len(integrated)} B, expected {MAIN_BYTES}')

    static = static_windows()
    spans = [(span.start, span.stop)
             for span in bundle.compute_d(integrated, vanilla)]

    # ---- must be identical: the fenestra banks and the single-writer sites
    chain = {int(site, 16) - BASE for site in bundle.CHAIN}
    identical = [(name, lo - BASE, hi - BASE) for name, lo, hi in ctx.regions
                 if name != NFP_LAYER_BANK]
    for lo, hi in skip_sites():
        if lo not in chain:
            identical.append((f'single-writer site {BASE + lo:#x}', lo, hi))
    violations = []
    for name, lo, hi in identical:
        touched = [(start, stop) for start, stop in spans if start < hi and lo < stop]
        if touched:
            first = max(touched[0][0], lo)
            violations.append({'region': name, 'first': hex(BASE + first),
                               'bytes': sum(min(stop, hi) - max(start, lo)
                                             for start, stop in touched)})
    need(not violations,
         'the fenestra banks and the single-writer sites must equal the '
         'vanilla image, but differ at '
         + '; '.join(f'{v["region"]} {v["first"]} ({v["bytes"]} B)'
                     for v in violations[:8]))

    # ---- every differing byte has a writer -----------------------------
    found = attribute(integrated, ctx)
    need(not found['outside'],
         f'{sum(int(hi, 16) - int(lo, 16) for lo, hi in found["outside"])} '
         'bytes outside every expected window, first at '
         + ', '.join(lo for lo, _ in found['outside'][:8]))
    tally = found['tally']
    attributed = found['attributed']
    outside = [(int(lo, 16) - BASE, int(hi, 16) - BASE)
               for lo, hi in found['outside']]
    diff_bytes = sum(stop - start for start, stop in spans)
    # ---- the words apply_final wrote, and its closure ------------------
    layout = ctx.layout
    facts = ctx.facts['chain']
    need(_word(vanilla, bundle.SITE_HEAD) == int(facts['0x4032E130']['word'], 16)
         and _word(vanilla, bundle.SITE_SPAF) == int(facts['0x403DB694']['word'], 16),
         'the vanilla image does not carry the pinned pre-images at '
         f'{bundle.SITE_HEAD:#x}/{bundle.SITE_SPAF:#x}')
    need(_target(bundle.SITE_HEAD, _word(integrated, bundle.SITE_HEAD)) == layout.ss_label_entry,
         f'the chain head {bundle.SITE_HEAD:#x} does not branch to the '
         f'relocated shutter-sound entry {layout.ss_label_entry:#x}')
    spaf_page = int(ctx.windows['units']['spaf-core']['entries']['spaf_menu_page'], 16)
    need(_target(bundle.SITE_SPAF, _word(integrated, bundle.SITE_SPAF)) == spaf_page,
         f'the delayed hook {bundle.SITE_SPAF:#x} does not branch to the '
         f'relocated spaf_menu_page {spaf_page:#x}')
    bid = _word(integrated, BUILD_ID_VA)
    need(bid == _build_id(integrated),
         f'the Build ID at {BUILD_ID_VA:#x} is {bid:#010x}, the fenestra formula '
         f'computes {_build_id(integrated):#010x}')
    need(bid != _word(vanilla, BUILD_ID_VA),
         'the Build ID equals the vanilla Build ID')
    undo = bytearray(integrated)
    struct.pack_into('<I', undo, bundle.SITE_HEAD - BASE, int(facts['0x4032E130']['word'], 16))
    struct.pack_into('<I', undo, bundle.SITE_SPAF - BASE, int(facts['0x403DB694']['word'], 16))
    struct.pack_into('<I', undo, BUILD_ID_VA - BASE, _build_id(bytes(undo)))
    undone = hashlib.sha256(bytes(undo)).hexdigest()
    pre_final = ctx.integration['pre_final_main_sha256']
    need(undone == pre_final,
         'restoring the two apply_final pre-images and restamping gives '
         f'{undone}, not the pre-final main.main hash {pre_final}')
    pre_build_id = struct.unpack_from('<I', undo, BUILD_ID_VA - BASE)[0]
    pinned_pre = ctx.integration.get('pre_final_build_id')
    need(pinned_pre and f'{pre_build_id:#010x}' == pinned_pre.lower(),
         f'the restored Build ID is {pre_build_id:#010x}, integration.json '
         f'pins pre_final_build_id {pinned_pre}')
    stage3 = ctx.build_dir / 'stage3' / 'main.json'
    if stage3.is_file():
        need(json.loads(stage3.read_text())['main_sha256'] == pre_final,
             'stage3/main.json disagrees with integration.json pre_final_main_sha256')

    # ---- the apply() replay, after the closure checks -------------------
    replay = apply_replay(integrated, ctx)
    if replay is not None:
        need(replay['write_ranges_equal_plan'] and replay['fork_write_ranges']
             == found['attribution']['fork_write_ranges'],
             'the apply() replay wrote '
             f'{replay["fork_write_ranges"]} fork ranges, the plan names '
             f'{found["attribution"]["fork_write_ranges"]}')
        overlay_lo, overlay_hi = int(OVERLAY_SITE_HEX, 16), \
            int(OVERLAY_SITE_HEX, 16) + 4
        stray = [span for span in replay['later_stage_overwrites']
                 if not (overlay_lo <= int(span[0], 16)
                         and int(span[1], 16) <= overlay_hi)]
        need(not stray,
             'bytes apply() wrote were changed by a later stage at '
             + str(stray[:8])
             + '; expected changes only inside the Stage 1 word at '
             f'{OVERLAY_SITE_HEX} (live_writer_wrap over the fork bl)')
        need(replay['ram_alias']['flagged'] == 0,
             'the apply() replay flags RAM alias hits: '
             + str(replay['ram_alias']))

    # ---- the S&Q clone source ------------------------------------------
    rom_rows = slice(0x40A30000 - BASE, 0x40A30000 - BASE + 45 * 44)
    rom_events = slice(0x40A31000 - BASE, 0x40A31000 - BASE + 45 * 8)
    need(integrated[rom_rows] == vanilla[rom_rows]
         and integrated[rom_events] == vanilla[rom_events],
         'the video menu row table or pointer table at 0x40a30000 differs '
         'from vanilla (the S&Q clone source)')

    largest = sorted(attributed, key=lambda item: item[1] - item[0],
                     reverse=True)[:12]
    return {
        'schema': 'nfp-aio.diff-audit/v2',
        'status': 'PASS',
        'integrated_sha256': hashlib.sha256(integrated).hexdigest(),
        'vanilla_sha256': hashlib.sha256(vanilla).hexdigest(),
        'diff': {'spans': len(spans), 'bytes': diff_bytes,
                 'pages': len({start // 4096 for start, stop in spans}
                              | {(stop - 1) // 4096 for start, stop in spans})},
        'windows': {name: {'intervals': len(merged),
                           'bytes': sum(hi - lo for lo, hi in merged)}
                    for name, merged in static.items()},
        'fork_edit_counts': {key: value for key, value in
                             fork_edit_windows(ctx).items() if key != 'windows'},
        'tally': tally,
        'attribution': found['attribution'],
        'largest_spans': [{'start': hex(BASE + start), 'end': hex(BASE + stop),
                           'bytes': stop - start, 'class': name}
                          for start, stop, name in largest],
        'must_be_identical': [name for name, _lo, _hi in identical],
        'must_be_identical_violations': violations,
        'outside': [[hex(BASE + start), hex(BASE + stop)]
                    for start, stop in outside],
        'revert_residual': found['revert_residual'],
        'revert_window_differences': found['revert_window_differences'],
        'apply_replay': replay,
        'chain': {'head': f'{bundle.SITE_HEAD:#x} -> {layout.ss_label_entry:#x}',
                  'delayed_hook': f'{bundle.SITE_SPAF:#x} -> {spaf_page:#x}'},
        'build_id': {'integrated': hex(bid),
                     'vanilla': hex(_word(vanilla, BUILD_ID_VA)),
                     'pre_final': f'{pre_build_id:#010x}'},
        'apply_final_closure': True,
        'sq_clone_source_identical': True,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--build-dir', type=Path, required=True,
                        help='integrated pipeline output directory (out-aio-*)')
    parser.add_argument('--vanilla-dir', type=Path, required=True,
                        help='vanilla r31 pipeline output (out-p0-b)')
    parser.add_argument('--json', type=Path, help='also write the report here')
    parser.add_argument('--skip-pins', action='store_true',
                        help='do not verify the build directory against '
                             'integration.json first')
    args = parser.parse_args(argv)
    try:
        if not args.skip_pins:
            # the five hashes and the Build ID against integration.json
            runner.check_build_dir(args.build_dir, runner.integration_json())
        ctx = load_context(args.build_dir, args.vanilla_dir)
        report = audit((args.build_dir / 'main.main').read_bytes(), ctx)
        if args.json:
            args.json.write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps(report, indent=2))
        return 0
    except (AuditError, ValueError) as error:
        print('FAIL: ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
