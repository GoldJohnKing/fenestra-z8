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
must be importable for that (it is on sys.path for the tests).  A host
that loads this file by path, as the Stage 0 wiring in build.py does
through load_mod('nfp_aio', bundle.py), calls host_handoff() between
the load and apply(): it puts the AIO directory and the vendored tree on
sys.path and evicts the modules an earlier in-process NFP toolkit left
under the vendored names (see the hand-off block below).

P2's final step lives here directly: CHAIN and apply_final() (Task 8).
apply_final runs after audit_nofenestra_final and before final_main_sha
(design section 7): it owns exactly the two words apply() must never
write (0x4032E130, 0x403DB694) plus the Build ID restamp.  Everything
else about the four-site hook disposition is already settled -- 0x40EA3638
needs no wiring (the fork bl is the Stage 1 pre-image; the runtime chain
closes through live_writer_wrap's baked live_old_writer constant), and
0x40D60EC8, 0x40618B84 and 0x40618BE0 stay fenestra by the Task 7 skip
rules.

Only the standard library and the vendored tree are imported.  The
vendored modules are loaded with the vendor directory at the front of
sys.path, and features.compose() runs behind a load() recorder so the
unit placements (name, base, entry table) come back with the edits.
"""
from __future__ import annotations

import ast
import hashlib
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
VENDOR = HERE / 'vendor'
# The fenestra from-stock builder that hosts this bundle
# (research/z8-live/from-stock-v71r7/build.py): its audit's custom_banks
# and its Build ID site are read from the source by AST.
BUILD_PY = HERE.parents[1] / 'build.py'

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


# ------------------------------------------------------- the host hand-off
#
# build.py loads this file through its load_mod() helper
# (importlib spec_from_file_location), which puts no directory on
# sys.path, and it does so in an interpreter that composed the rc2 NFP
# toolkit in-process a moment earlier (build_nfp_rc2_4group: `from
# features import build`, `from z8prores.package import Package`; the
# toolkit path is popped again, the imported modules stay in
# sys.modules).  Two things follow for the Stage 0 call site:
#
#   * the AIO directory must be importable, because __getattr__ below
#     resolves apply/relocation as sibling modules (import apply);
#   * the cached rc2 modules hold the vendored tree's top-level names
#     (features, z8patch, z8prores, z8anamorphic, ...), and a cached
#     module wins over sys.path -- collect() would either refuse (its
#     foreign-features guard) or, worse, compose with rc2 code.
#
# host_handoff() is the explicit bridge: the host calls it once between
# load_mod and apply.  It adds the two directories and evicts every
# cached module that holds a vendored top-level name without having been
# imported from the vendored tree.  The eviction is not automatic inside
# ensure_vendor() on purpose: dropping another toolkit's modules from
# sys.modules is the host's decision to state, not a side effect of an
# import.  A module that does come from the vendored tree is never
# evicted, so collect()'s second guard (the vendored features imported
# before bundle, recorder bypassed) keeps firing.


def vendor_namespace() -> tuple[str, ...]:
    """The top-level import names the vendored tree owns, sorted.

    vendor.lock.json lists every file of the snapshot: a root-level *.py
    is a module name, a directory with an __init__.py is a package name,
    anything else (resources/) is data and stays out.
    """
    files = json.loads((HERE / 'vendor.lock.json').read_text())['files']
    names = {rel[:-3] for rel in files
             if '/' not in rel and rel.endswith('.py')}
    names.update(rel.split('/')[0] for rel in files
                 if '/' in rel and f'{rel.split("/")[0]}/__init__.py' in files)
    return tuple(sorted(names))


def foreign_namespace_holders(namespace: tuple[str, ...] | None = None
                              ) -> list[str]:
    """sys.modules names that hold a vendored top-level name but were not
    imported from the vendored tree, sorted.

    A module is vendored when its __file__ (and every __path__ entry)
    lies under vendor/.  A module with no origin at all cannot prove
    that, so it counts as foreign.
    """
    namespace = vendor_namespace() if namespace is None else namespace
    holders = []
    for name, module in list(sys.modules.items()):
        if module is None or name.split('.')[0] not in namespace:
            continue
        origins = []
        file = getattr(module, '__file__', None)
        if isinstance(file, str):
            origins.append(Path(file).resolve())
        origins.extend(Path(str(entry)).resolve()
                       for entry in getattr(module, '__path__', ()) or ())
        if not origins or any(origin != VENDOR and VENDOR not in origin.parents
                              for origin in origins):
            holders.append(name)
    return sorted(holders)


def host_handoff() -> dict:
    """Prepare a host interpreter for the bundle; returns what it changed.

    Puts the vendored tree and the AIO directory at the front of sys.path
    (vendored tree first, each once) and evicts the foreign holders of
    the vendored namespace (foreign_namespace_holders).  Returns
    {'sys_path_added': [...], 'evicted': [...]} for the host's log; a
    second call on a prepared interpreter changes nothing.
    """
    vendor, here = str(VENDOR), str(HERE)
    added = []
    if here not in sys.path:
        sys.path.insert(0, here)
        added.append(here)
    if vendor not in sys.path:
        sys.path.insert(0, vendor)
        added.append(vendor)
    evicted = foreign_namespace_holders()
    for name in evicted:
        del sys.modules[name]
    # Path order in the report: the vendored tree sits in front.
    return {'sys_path_added': [p for p in (vendor, here) if p in added],
            'evicted': evicted}


def is_vendored(module) -> bool:
    """Does this module object come from the vendored tree?  Every
    origin it names (its __file__ and its __path__ entries) must lie
    under vendor/; a module with no origin cannot prove it."""
    origins = []
    file = getattr(module, '__file__', None)
    if isinstance(file, str):
        origins.append(Path(file).resolve())
    origins.extend(Path(str(entry)).resolve()
                   for entry in getattr(module, '__path__', ()) or ())
    return bool(origins) and all(
        origin == VENDOR or VENDOR in origin.parents for origin in origins)


def require_vendored(module, name: str) -> None:
    """Refuse a module that holds a vendored name but was imported from
    elsewhere (the rc2 toolkit the host composed earlier, or any other
    tree).  collect() ran this check for `features` only; the fix wave
    of the first freeze extended it to the z8patch package and its
    compiled and contract modules (review finding M-8)."""
    if not is_vendored(module):
        raise RuntimeError(
            f'a foreign "{name}" module is already imported: '
            f'{getattr(module, "__file__", None) or getattr(module, "__path__", None)}; '
            'import bundle first, or call bundle.host_handoff() when the '
            'host composed another NFP toolkit in this interpreter '
            '(build.py build_nfp_rc2_4group)')


def integration_json() -> dict:
    """The pins of the integrated line (integration.json)."""
    return json.loads((HERE / 'integration.json').read_text())


def _literal_assignments(build_py: Path, names: tuple[str, ...]) -> dict:
    """Module-level constants of `build_py` by AST: int literals and
    differences of two of those names (BUILD_ID_VA, BASE, ID_OFF)."""
    wanted: dict[str, int] = {}
    for node in ast.parse(build_py.read_text()).body:
        if not (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)):
            continue
        name, value = node.targets[0].id, node.value
        if name not in names or name in wanted:
            continue
        if isinstance(value, ast.Constant) and isinstance(value.value, int):
            wanted[name] = value.value
        elif (isinstance(value, ast.BinOp) and isinstance(value.op, ast.Sub)
              and isinstance(value.left, ast.Name)
              and isinstance(value.right, ast.Name)
              and value.left.id in wanted and value.right.id in wanted):
            wanted[name] = wanted[value.left.id] - wanted[value.right.id]
    return wanted


def fenestra_banks(build_py: Path | None = None
                   ) -> list[tuple[str, int, int]]:
    """build.py audit_nofenestra_final's custom_banks list, by AST: the
    sixteen fenestra RX banks the pipeline's own audit scans, as
    (name, low VA, high VA).  apply()'s RAM alias census and
    contract_runner's cross-region pointer census both read the regions
    from here, so the two checks cannot drift apart."""
    build_py = BUILD_PY if build_py is None else Path(build_py)
    tree = ast.parse(build_py.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) \
                and node.name == 'audit_nofenestra_final':
            for statement in node.body:
                if not (isinstance(statement, ast.Assign) and any(
                        isinstance(target, ast.Name)
                        and target.id == 'custom_banks'
                        for target in statement.targets)):
                    continue
                banks = []
                rows = getattr(statement.value, 'elts', None)
                for element in rows or []:
                    fields = getattr(element, 'elts', None)
                    if not fields or len(fields) != 3 or not all(
                            isinstance(field, ast.Constant) for field in fields):
                        raise ValueError(
                            f'{build_py}: custom_banks holds a row that is '
                            'not three literals (name, low VA, high VA)')
                    name, lo, hi = (field.value for field in fields)
                    if not (isinstance(name, str) and isinstance(lo, int)
                            and isinstance(hi, int) and lo < hi):
                        raise ValueError(
                            f'{build_py}: bad custom_banks row '
                            f'{name!r} {lo!r} {hi!r}')
                    banks.append((name, lo, hi))
                if banks:
                    return banks
    raise ValueError(f'{build_py} carries no audit_nofenestra_final '
                     'custom_banks list')


def build_id_geometry(build_py: Path | None = None) -> dict[str, int]:
    """The Build ID site as build.py computes it, parsed from the
    source by AST: BUILD_ID_VA, BASE and ID_OFF.  bundle.ID_OFF must
    equal it, or apply_final would restamp four bytes (or more) away
    from the host's Build ID (review finding M-1)."""
    build_py = BUILD_PY if build_py is None else Path(build_py)
    wanted = _literal_assignments(
        build_py, ('BUILD_ID_VA', 'BASE', 'ID_OFF'))
    geometry = {'build_id_va': wanted.get('BUILD_ID_VA'),
                'base': wanted.get('BASE'), 'id_off': wanted.get('ID_OFF')}
    if None in geometry.values():
        raise ValueError(f'{build_py}: BUILD_ID_VA, BASE or ID_OFF is not '
                         'a literal or a literal difference')
    if (geometry['build_id_va'], geometry['base'], geometry['id_off']) \
            != (BUILD_ID_VA, BASE, ID_OFF):
        raise ValueError(
            f'{build_py}: BUILD_ID_VA {geometry["build_id_va"]:#x}, BASE '
            f'{geometry["base"]:#x} and ID_OFF {geometry["id_off"]:#x} '
            f'disagree with the bundle ({BUILD_ID_VA:#x}, {BASE:#x}, '
            f'{ID_OFF:#x}) -- apply_final would restamp the wrong word')
    return geometry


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
    import z8patch
    import z8patch.compiled as compiled
    # Provenance: every module the compose runs through must come from
    # the vendored tree.  The check covers features and the z8patch
    # package (the parent, compiled and, below, contract): a cached
    # rc2 toolkit module under one of these names would compose with
    # the wrong code or fail under a misleading message.
    require_vendored(features, 'features')
    require_vendored(z8patch, 'z8patch')
    require_vendored(compiled, 'z8patch.compiled')
    if features.load is not compiled.load:
        raise RuntimeError(
            'the vendored features module was imported before bundle, so '
            'its load() bypasses the recorder; import bundle first')
    six = [f for f in features.FEATURES if f != 'video-orientation']
    _LOAD_LOG.clear()
    img, detail, rows = features.compose(stock, six,
                                         code_source='prebuilt',
                                         check_recipe=True)
    import z8patch.contract as contract_mod
    require_vendored(contract_mod, 'z8patch.contract')
    unit_base, unit_sources = compiled.unit_base, compiled.unit_sources
    registered_unit_entries = contract_mod.registered_unit_entries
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


# ------------------------------------------------------------- the chain
#
# The four-site hook disposition's final wiring (design section 9).
# apply() never writes these two sites (apply.py FINAL_SITES guards
# them); apply_final() owns them after audit_nofenestra_final.
#
# The runtime chain the two words install:
#
#   0x4032E130  (apply_final writes: b the relocated shutter-sound entry)
#     -> mark2_discovery_label: WAV labels 0xD00..0xD14 self-served; a
#        miss replays the stock word (the displaced slot, already filled
#        from the stock image by the Task 6 builder) and back-jumps to
#        T1 = 0x401EC470 (the retargeted 0x40985724 back-jump, windows.json
#        pins.shuttersound_backjump)
#   -> live_ui_menu_text (fenestra Stage 1 bytes): fenestra labels
#      0x1F40..0x1F4A and 0x1F50..0x1F6F self-served; a miss tail-calls
#      live_old_menu_text (replays the stock 0x4032E130 word, an
#      idempotent movz x9, and resumes at its live_menu_text_resume
#      constant 0x4032E134)
#   -> 0x4032E134 (Stage 0 writes: b the relocated spaf_menu_text):
#      SP labels 0xC40/0xC41 self-served; a miss runs the inline stock
#      resolver and rets to the original caller.
#
# 0x403DB694 is a plain delayed hook, no chain: fenestra never hooks it
# (its Stage 1 gate build.py 2122 asserts the stock word), apply_final
# asserts the stock word and writes the branch after the audit.
#
# 0x40EA3638 needs no wiring at all: the fork's bl 0x409F262C is exactly
# the Stage 1 pre-image, Stage 1 overwrites it with the fenestra
# bl live_writer_wrap, and the runtime chain closes through the wrap's
# baked live_old_writer constant (the fork precapture entry) back to the
# original writer 0x406CC134.  0x40D60EC8, 0x40618B84 and 0x40618BE0
# stay fenestra by the Task 7 skip rules.
#
# Register semantics review (Task 8 step 4, read off the vendored
# shutter-sound source z8shuttersound/src/firmware.c 354..371 and the
# fenestra sources work/src-fix37/ui/live_ui.c 149..153 and
# work/src-fix37/hooks.S 136..141; no save/restore wrapper is needed):
#
# - The shutter-sound miss path (mark2_discovery_label's asm block)
#   executes two compare-and-branch gates, the displaced stock word and
#   the back-jump.  The gates write NZCV only; the displaced stock word
#   is the resolver entry's own movz x9, #0xac48, so the whole path
#   writes NZCV and x9 and never w0/w1/x2/x3.  Fenestra's
#   live_old_menu_text replays that same movz x9 again (hooks.S
#   138..141: live_old_menu_text = mov x9, #0xac48; b
#   live_menu_text_resume), an idempotent constant load -- the double
#   replay leaves x9 with the same value either way.
# - The fenestra entry live_ui_menu_text(language w0, id w1, text x2,
#   bytes x3) parks the four in w22/w21/x20/x19 right after its
#   prologue and restores them in front of both lookup calls and the
#   live_old_menu_text tail (0x401EC4A0..0x401EC4AC and
#   0x401EC4F4..0x401EC510 in the P0 image), so the spaf segment
#   receives them exactly as the stock caller passed them.
#   tests/test_chain_exec.py pins this by execution: each hit path
#   gates on w0/w1 and writes through x2/x3, so a corrupted argument
#   would misroute or write wrong outputs.
# - The spaf segment is a full wrapper (its own 0x30 frame, x19..x22
#   saved and restored before ret).
#
# Label spaces are disjoint: WAV 0xD00..0xD14, SP 0xC40/0xC41, fenestra
# 0x1F40..0x1F4A and 0x1F50..0x1F6F.  (The design section 9 wording
# "fenestra 0xC52..0xCB6" names the fork's feature-string space, which
# the chain serves through the final stock resolver reading the fork's
# NFP superset tables -- the same code path as the all-miss input; the
# fenestra segment's own label space is the 0x1F40/0x1F50 pair above.)

SITE_HEAD = 0x4032E130      # the chain head (the stock resolver entry)
SITE_INNER = 0x4032E134     # the inner link (Stage 0 writes it)
SITE_SPAF = 0x403DB694      # the delayed spaf_menu_page hook
T1 = 0x401EC470             # fenestra live_ui_menu_text

CHAIN: dict[str, dict[str, str]] = {
    '0x4032E130': {
        # The pinned pre-image: the fenestra Stage 1 word b 0x401EC470
        # (facts.json chain; P0 reference image verified).
        'pinned_word': '0x17faf8d0',
        # The relocated shutter-sound entry the head branch encodes
        # (windows.json units.shuttersound.entries.mark2_discovery_label).
        'fork_entry': '0x40a0c710',
    },
    '0x403DB694': {
        # The pinned pre-image: the stock word 0x7100181F (cmp w0, #6;
        # facts.json chain, the build.py 2122 gate asserts it).
        'pinned_word': '0x7100181F',
        # The relocated spaf_menu_page entry the delayed hook encodes
        # (windows.json units.spaf-core.entries.spaf_menu_page).
        'fork_entry': '0x40a31168',
    },
}

# The fenestra Build ID site (build.py 145..149 stamp_build_id; ID_OFF
# is the MAIN-relative offset build.py computes).  The four-line
# implementation is carried below as _stamp_build_id, verbatim.
BUILD_ID_VA = 0x401FE060
ID_OFF = BUILD_ID_VA - BASE


def _b_word(at: int, target: int) -> int:
    """Encode a 4-byte B word (the A64 fixed encoding, no relocation)."""
    delta = target - at
    if delta % 4 or not -(1 << 27) <= delta < (1 << 27):
        raise ValueError(f'branch {at:#x} -> {target:#x} is out of range')
    return 0x14000000 | ((delta // 4) & 0x3FFFFFF)


def _b_target(at: int, word: int) -> int:
    """Decode a B/BL word's target; raises on a non-branch word."""
    op = word >> 26
    if op not in (5, 37):
        raise ValueError(f'word {word:#010x} at {at:#x} is not a B/BL')
    imm = ((word & 0x3FFFFFF) ^ 0x2000000) - 0x2000000
    return at + imm * 4


def _formula_build_id(img: bytes | bytearray) -> int:
    """The fenestra stamp_build_id formula on an image whose Build ID
    site reads zero: sha256 over the whole image, the first four bytes
    little-endian, the 0x01 version bit set (build.py 152..156)."""
    scratch = bytearray(img)
    scratch[ID_OFF:ID_OFF + 4] = bytes(4)
    return struct.unpack('<I', hashlib.sha256(bytes(scratch)).digest()[:4])[0] \
        | 0x01000000


def _stamp_build_id(img: bytearray) -> int:
    """The fenestra stamp_build_id (build.py 145..149), carried
    verbatim: zero the site, hash the whole image, fold in the 0x01
    version bit, write the id back."""
    struct.pack_into('<I', img, ID_OFF, 0)
    bid = struct.unpack('<I', hashlib.sha256(img).digest()[:4])[0] | 0x01000000
    struct.pack_into('<I', img, ID_OFF, bid)
    return bid


def apply_final(img: bytearray) -> dict:
    """Install the two chain words and restamp the Build ID.

    Runs on the live MAIN image after audit_nofenestra_final and before
    final_main_sha (build.py 2578..2588; design section 7's final
    block).  The sequence:

    0. the Build ID pre-image: the host's stamp must already satisfy
       the fenestra formula on the incoming image, and build.py's
       ID_OFF must be this module's (read from build.py by AST).  The
       first freeze re-checked only the image it had just stamped, a
       check that could not fail (review finding M-1); this one can;
    1. cross-check CHAIN against the frozen references (windows.json
       entries, facts.json chain);
    2. assert the 0x4032E130 pre-image is the pinned fenestra word
       (b T1) and write the relocated shutter-sound chain-head branch;
    3. assert the 0x403DB694 pre-image is the pinned stock word and
       write the relocated spaf_menu_page branch;
    4. re-decode both written words and the inner link 0x4032E134
       (Stage 0 territory: apply_final verifies, never writes it);
    5. restamp the Build ID with the fenestra formula and read the
       written word back.

    Eight bytes plus the Build ID, nothing else.  Every failure names
    its site.  The return value and one printed line compare the
    result with integration.json (hashes.main, pre_final_build_id): a
    re-freeze builds before it updates the pins, so a mismatch is
    reported, never fatal.

    Returns {'build_id', 'pre_build_id', 'main_sha256',
    'pinned_main_sha256', 'pinned_pre_build_id', 'main_matches_pin',
    'pre_build_id_matches_pin'}.
    """
    if not isinstance(img, bytearray):
        raise TypeError('apply_final: img must be a mutable bytearray')
    need = max(SITE_SPAF - BASE + 4, ID_OFF + 4)
    if len(img) < need:
        raise ValueError(f'apply_final: image is {len(img)} bytes, needs at '
                         f'least {need} (the sites {SITE_HEAD:#x}/'
                         f'{SITE_SPAF:#x} and the Build ID {BUILD_ID_VA:#x})')

    windows = json.loads((HERE / 'windows.json').read_text())
    facts = json.loads((HERE / 'reference' / 'facts.json').read_text())
    chain_facts = facts['chain']
    units = windows['units']

    head = int(CHAIN['0x4032E130']['pinned_word'], 16)
    spaf = int(CHAIN['0x403DB694']['pinned_word'], 16)
    head_entry = int(CHAIN['0x4032E130']['fork_entry'], 16)
    spaf_entry = int(CHAIN['0x403DB694']['fork_entry'], 16)
    spaf_text = int(units['spaf-core']['entries']['spaf_menu_text'], 16)
    t1 = int(windows['t1'], 16)

    # ---- 0. the Build ID pre-image and the site build.py stamps --------
    # build_id_geometry() refuses a build.py whose BUILD_ID_VA, BASE or
    # ID_OFF disagree with this module's.
    build_id_geometry()
    pre_build_id = struct.unpack_from('<I', img, ID_OFF)[0]
    computed = _formula_build_id(img)
    if pre_build_id != computed:
        raise ValueError(
            f'apply_final: the Build ID pre-image at {BUILD_ID_VA:#x} is '
            f'{pre_build_id:#010x}, but the fenestra formula computes '
            f'{computed:#010x} on the incoming image -- the host did not '
            'stamp this image with that formula at that site, or the '
            'image changed after the stamp')

    # ---- 1. CHAIN against the frozen references ------------------------
    if head != int(chain_facts['0x4032E130']['word'], 16) \
            or t1 != int(chain_facts['0x4032E130']['target'], 16):
        raise ValueError(
            'apply_final: CHAIN 0x4032E130 disagrees with facts.json '
            f'(pinned {head:#010x} / T1 {t1:#x}); the frozen reference '
            'changed under the pinned table')
    if _b_target(SITE_HEAD, head) != t1:
        raise ValueError(
            f'apply_final: CHAIN 0x4032E130 pinned word {head:#010x} does '
            f'not decode to T1 {t1:#x}')
    if int(windows['t1'], 16) != T1:
        raise ValueError(
            f'apply_final: windows.json t1 {windows["t1"]} is not the '
            f'chain terminal T1 {T1:#x}')
    if head_entry != int(units['shuttersound']['entries']
                         ['mark2_discovery_label'], 16):
        raise ValueError(
            f'apply_final: CHAIN 0x4032E130 fork_entry {head_entry:#x} is '
            'not the relocated mark2_discovery_label windows.json pins')
    if spaf != int(chain_facts['0x403DB694']['word'], 16):
        raise ValueError(
            f'apply_final: CHAIN 0x403DB694 pinned word {spaf:#010x} '
            'disagrees with facts.json')
    if spaf_entry != int(units['spaf-core']['entries']['spaf_menu_page'], 16):
        raise ValueError(
            f'apply_final: CHAIN 0x403DB694 fork_entry {spaf_entry:#x} is '
            'not the relocated spaf_menu_page windows.json pins')
    # The back-jump inside the relocated unit must already point at T1
    # (the Task 6 rewrite; verified here because the whole chain hangs
    # off it).
    back = windows['pins']['shuttersound_backjump']
    if int(back['new_target'], 16) != T1 \
            or int(back['offset'], 16) + int(
                units['shuttersound']['base'], 16) != 0x40A0C724:
        raise ValueError(
            'apply_final: windows.json shuttersound_backjump does not '
            f'name the {0x40A0C724:#x} -> T1 {T1:#x} rewrite')

    # ---- 2. the chain head 0x4032E130 -----------------------------------
    word = struct.unpack_from('<I', img, SITE_HEAD - BASE)[0]
    if word != head:
        raise ValueError(
            f'apply_final: {SITE_HEAD:#x} holds {word:#010x}, expected the '
            f'pinned fenestra word {head:#010x} (b {T1:#x}, the Stage 1 '
            'state; a stock word means Stage 1 has not run, a fork word '
            'means apply() wrote the final site)')
    struct.pack_into('<I', img, SITE_HEAD - BASE, _b_word(SITE_HEAD,
                                                          head_entry))

    # ---- 3. the delayed spaf hook 0x403DB694 -----------------------------
    word = struct.unpack_from('<I', img, SITE_SPAF - BASE)[0]
    if word != spaf:
        raise ValueError(
            f'apply_final: {SITE_SPAF:#x} holds {word:#010x}, expected the '
            f'stock word {spaf:#010x} (cmp w0, #6; the build.py 2122 gate '
            'asserts it, so anything else means the base is wrong)')
    struct.pack_into('<I', img, SITE_SPAF - BASE, _b_word(SITE_SPAF,
                                                          spaf_entry))

    # ---- 4. decode re-check: both written words and the inner link -------
    for site, entry, what in ((SITE_HEAD, head_entry, 'the chain head'),
                              (SITE_SPAF, spaf_entry, 'the delayed hook')):
        word = struct.unpack_from('<I', img, site - BASE)[0]
        if _b_target(site, word) != entry:
            raise ValueError(
                f'apply_final: {site:#x} re-decodes to '
                f'{_b_target(site, word):#x}, expected {entry:#x} '
                f'({what})')
    word = struct.unpack_from('<I', img, SITE_INNER - BASE)[0]
    try:
        inner_target = _b_target(SITE_INNER, word)
    except ValueError:
        inner_target = None
    if inner_target != spaf_text:
        raise ValueError(
            f'apply_final: the inner link {SITE_INNER:#x} is '
            + ('not a branch' if inner_target is None
               else f'a branch to {inner_target:#x}')
            + f', expected the Stage 0 branch to the relocated '
            f'spaf_menu_text {spaf_text:#x} (apply() must have written '
            'it before apply_final runs)')

    # ---- 5. the Build ID restamp, and the word read back ----------------
    bid = _stamp_build_id(img)
    written = struct.unpack_from('<I', img, ID_OFF)[0]
    if written != bid or bid == pre_build_id:
        raise ValueError(
            f'apply_final: the Build ID at {BUILD_ID_VA:#x} reads back '
            f'{written:#010x} after the restamp wrote {bid:#010x} '
            f'(pre-image {pre_build_id:#010x})')

    # ---- the pins of integration.json, for the log and the caller --------
    main_sha256 = hashlib.sha256(bytes(img)).hexdigest()
    try:
        pins = integration_json()
    except (OSError, ValueError):
        pins = {}
    pinned_main = pins.get('hashes', {}).get('main')
    pinned_pre = pins.get('pre_final_build_id')
    result = {
        'build_id': bid,
        'pre_build_id': pre_build_id,
        'main_sha256': main_sha256,
        'pinned_main_sha256': pinned_main,
        'pinned_pre_build_id': int(pinned_pre, 16) if pinned_pre else None,
        'main_matches_pin': pinned_main == main_sha256,
        'pre_build_id_matches_pin':
            int(pinned_pre, 16) == pre_build_id if pinned_pre else None,
    }
    main_verdict = ('matches' if result['main_matches_pin']
                    else 'differs from')
    pre_verdict = ('matches' if result['pre_build_id_matches_pin']
                   else 'differs from')
    print(f'  [NFP-AIO] apply_final pins: main.main SHA-256 {main_sha256} '
          f'{main_verdict} integration.json hashes.main; pre-final Build '
          f'ID {pre_build_id:#010x} {pre_verdict} integration.json '
          'pre_final_build_id', flush=True)
    return result


def __getattr__(name: str):
    """Re-export the P2 sibling modules lazily (they import this module)."""
    if name in ('relocate', 'map_edits', 'map_edits_stats', 'build',
                'RelocatedUnit', 'WINDOWS', 'UNIT_OVERRIDES',
                'default_compiler'):
        import relocation
        return getattr(relocation, name)
    if name in ('apply', 'RULES', 'ApplyReport', 'rule_intervals'):
        import apply
        return getattr(apply, name)
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
