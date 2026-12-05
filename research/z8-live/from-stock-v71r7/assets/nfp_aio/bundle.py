"""P1 bundle skeleton for the fork-to-fenestra all-in-one integration.

This module owns the vendored fork tree under vendor/ (locked by
vendor.lock.json; see vendor_snapshot.py) and exposes the three P1 entry
points:

  collect(stock_eg)   Compose the vendored six-group patch set against the
                      exact stock EG (81,807,711 B with its trailing CRC16,
                      the fork's Package(firmware).eg).  The vendored
                      features.compose() runs with check_recipe=True, so a
                      drift between the vendored tree and its frozen recipe
                      fails loudly here.
  compute_d(base, stock)
                      Byte-exact differing intervals between two MAIN
                      images (81,807,709 B each: the apply-point base and
                      the stock MAIN -- MAIN is the EG minus its CRC16).
  report(base, stock) Read-only classification of those intervals against
                      the reconciliation rule table (apply.py's RULES,
                      Task 7; the D bytes are matched by the UNION of rule
                      intervals, so adjacent rule edges do not false-miss
                      -- the Task 5 review ruling).

_Object distinction: collect() eats the EG; compute_d()/report() eat MAIN
images.

P2 adds relocation.py (the window map, the category-3 unit
recompilation and the edit rewriting) and apply.py (the v0.4 revert
manifest, the full rule table, bundle.apply() with the value-domain scan
and the unit placement); both are sibling modules so this file stays the
compose-and-image skeleton, and their entry points are re-exported
lazily below so bundle.relocate()/bundle.map_edits()/bundle.apply()/
bundle.RULES work as the task interface documents.  The AIO directory
must be importable (it is on sys.path for the tests; the Stage-0 wiring
in build.py will need the same).

Only the standard library and the vendored tree are imported.  The
vendored modules are loaded with the vendor directory at the front of
sys.path, and features.compose() runs behind a load() recorder so the
unit placements (name, base, entry table) come back with the edits.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
VENDOR = HERE / 'vendor'

# MAIN image geometry (z8patch/image.py BASE; the fenestra side uses the
# same base for its stage images).
BASE = 0x40160000
EG_BYTES = 81807711      # stock EG: MAIN plus the trailing big-endian CRC16
MAIN_BYTES = 81807709

# Every vendored z8patch.compiled.load() call, in call order: the compose
# records one placement per load, so this log reconstructs them.
_LOAD_LOG: list[tuple[str, bytes, dict]] = []

# D scan granularity: differing 4 KiB pages get a byte-exact pass; whole
# image equality is checked page-wise first.
_PAGE = 4096


def ensure_vendor() -> None:
    """Put the vendored tree at the front of sys.path (once)."""
    if str(VENDOR) not in sys.path:
        sys.path.insert(0, str(VENDOR))


def _install_load_recorder() -> None:
    """Wrap vendored z8patch.compiled.load() so collect() sees placements."""
    import z8patch.compiled as compiled
    if getattr(compiled.load, '_nfp_aio_recorder', False):
        return
    original = compiled.load

    def load(name, code_source='prebuilt', compiler='clang'):
        code, meta = original(name, code_source, compiler)
        _LOAD_LOG.append((name, code, meta))
        return code, meta

    load._nfp_aio_recorder = True
    compiled.load = load


def extract_eg(package: bytes) -> bytes:
    """Stock EG (81,807,711 B) from the official C3.11 package bytes."""
    ensure_vendor()
    from z8prores.package import Package
    return Package(package).eg


def stock_main(package: bytes) -> bytes:
    """Stock MAIN (81,807,709 B): the EG minus its trailing CRC16."""
    eg = extract_eg(package)
    return eg[:MAIN_BYTES]


def collect(stock: bytes) -> tuple[list[dict], dict, list[dict], list[dict]]:
    """Run the vendored six-group compose against the stock EG.

    Returns (edits, detail, rows, placements):
      edits       one dict per composed edit: offset, end, old, new, purpose
                  (MAIN-relative offsets into the EG, fork convention).
      detail      the vendored compose's detail dict (menus, loader, groups).
      rows        the recipe rows the compose self-checked against the
                  frozen six-group profile (offset/bytes/purpose/hashes).
      placements  one dict per loaded unit, in load order: unit, base, end,
                  bytes, sha256, entries (the registered entry table).
    """
    ensure_vendor()
    _install_load_recorder()
    import features
    import z8patch.compiled as compiled
    if Path(features.__file__).resolve() != VENDOR / 'features.py':
        raise RuntimeError(
            'a foreign "features" module is already imported: '
            f'{features.__file__}; import bundle first')
    if features.load is not compiled.load:
        raise RuntimeError(
            'the vendored features module was imported before bundle, so '
            'its load() bypasses the recorder; import bundle first')
    six = [f for f in features.FEATURES if f != 'video-orientation']
    _LOAD_LOG.clear()
    img, detail, rows = features.compose(stock, six,
                                         code_source='prebuilt',
                                         check_recipe=True)
    from z8patch.compiled import unit_base, unit_sources
    from z8patch.contract import registered_unit_entries
    placements = []
    for name, code, meta in _LOAD_LOG:
        unit = unit_base(name)
        symbols = {k: int(v['va'], 16) for k, v in meta['symbols'].items()}
        placements.append({
            'unit': name,
            'base': unit,
            'end': unit + len(code),
            'bytes': len(code),
            'sha256': hashlib.sha256(code).hexdigest(),
            'entries': registered_unit_entries(name, symbols, unit_sources(name)),
        })
    edits = [dict(edit) for edit in img.edits]
    return edits, detail, rows, placements


def compute_d(base: bytes, stock: bytes) -> list[range]:
    """Byte-exact intervals where base differs from stock, ascending.

    Contiguous differing bytes merge into one range; a range covers
    offsets [start, stop) in MAIN image coordinates.  Identical 4 KiB
    pages are skipped wholesale first.
    """
    if len(base) != len(stock):
        raise ValueError(
            f'compute_d: image lengths differ ({len(base)} != {len(stock)})')
    spans: list[range] = []
    start: int | None = None
    for page in range(0, len(base), _PAGE):
        stop = min(page + _PAGE, len(base))
        if base[page:stop] == stock[page:stop]:
            if start is not None:
                spans.append(range(start, page))
                start = None
            continue
        for i in range(page, stop):
            if base[i] != stock[i]:
                if start is None:
                    start = i
            elif start is not None:
                spans.append(range(start, i))
                start = None
    if start is not None:
        spans.append(range(start, len(base)))
    return spans


def _span_entry(span: range, base: bytes, stock: bytes) -> dict:
    head = min(16, span.stop - span.start)
    return {
        'offset': span.start,
        'end': span.stop,
        'va': hex(BASE + span.start),
        'va_end': hex(BASE + span.stop),
        'bytes': span.stop - span.start,
        'base_head': base[span.start:span.start + head].hex(),
        'stock_head': stock[span.start:span.start + head].hex(),
    }


def _page_spans(spans: list[range]) -> tuple[list[int], list[dict]]:
    """Differing 4 KiB pages: the page list, plus merged contiguous spans."""
    pages = sorted({span.start // _PAGE for span in spans}
                   | {(span.stop - 1) // _PAGE for span in spans})
    merged: list[list[int]] = []
    for page in pages:
        if merged and merged[-1][1] == page:
            merged[-1][1] = page + 1
        else:
            merged.append([page, page + 1])
    entries = [{'offset': page * _PAGE, 'end': stop * _PAGE,
                'va': hex(BASE + page * _PAGE), 'va_end': hex(BASE + stop * _PAGE),
                'bytes': (stop - page) * _PAGE}
               for page, stop in merged]
    return pages, entries


def report(base: bytes, stock: bytes) -> dict:
    """Read-only D report: hits, and which hits no rule covers yet.

    d_spans / rule_unmatched / rule_matched carry [start, end) offset pairs
    (byte-exact, the design's per-byte D).  d_pages rolls the differing
    4 KiB pages up into merged spans for navigation, and unmatched_samples
    carries fully detailed entries (VA, heads) for the first spans.

    Task 7 semantics: a D span is matched when the UNION of the rule
    intervals (apply.RULES sites and family windows, expressed as MAIN
    offsets) covers it -- adjacent rule edges combine instead of
    false-missing a straddling span (the Task 5 review ruling).
    """
    import apply as _apply
    intervals = [(lo - BASE, hi - BASE)
                 for lo, hi in _apply.rule_intervals()]
    spans = compute_d(base, stock)
    pages, page_entries = _page_spans(spans)
    import bisect
    matched: list[list] = []
    unmatched: list[list[int]] = []
    samples: list[dict] = []
    for span in spans:
        pos, covered = span.start, True
        index = bisect.bisect_right(intervals, (pos, 1 << 62)) - 1
        if index < 0 or intervals[index][1] <= pos:
            index += 1
        while pos < span.stop and index < len(intervals):
            lo, hi = intervals[index]
            if lo > pos:
                covered = False
                break
            pos = max(pos, hi)
            index += 1
        if pos < span.stop:
            covered = False
        if covered:
            matched.append([span.start, span.stop])
        else:
            unmatched.append([span.start, span.stop])
            if len(samples) < 32:
                samples.append(_span_entry(span, base, stock))
    return {
        'schema': 'nfp-aio.report/p2',
        'image_bytes': len(base),
        'base_sha256': hashlib.sha256(base).hexdigest(),
        'stock_sha256': hashlib.sha256(stock).hexdigest(),
        'rules': len(_apply.RULES),
        'd_span_count': len(spans),
        'd_byte_count': sum(span.stop - span.start for span in spans),
        'd_page_count': len(pages),
        'd_page_span_count': len(page_entries),
        'd_pages': page_entries,
        'd_spans': [[span.start, span.stop] for span in spans],
        'rule_matched_count': len(matched),
        'rule_unmatched_count': len(unmatched),
        'rule_matched': matched,
        'rule_unmatched': unmatched,
        'unmatched_samples': samples,
    }


def __getattr__(name: str):
    """Re-export the P2 sibling modules lazily (they import this module)."""
    if name in ('relocate', 'map_edits', 'map_edits_stats', 'build',
                'RelocatedUnit', 'WINDOWS', 'UNIT_OVERRIDES', 'T1',
                'default_compiler'):
        import relocation
        return getattr(relocation, name)
    if name in ('apply', 'RULES', 'ApplyReport', 'rule_intervals'):
        import apply
        return getattr(apply, name)
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
