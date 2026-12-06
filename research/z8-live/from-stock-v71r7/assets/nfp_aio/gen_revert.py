#!/usr/bin/env python3
"""Cross-check the pinned v0.4 revert list against the rc2 toolkit.

The bundle's revert_manifest.json is a pinned copy of the nfp_v050
manifest's 451 revert_v040 rows with the stock bytes embedded (the six
rows that nfp_v050 restores from its zlib blob carry their bytes inline
here, so the bundle never reads the nfp_v050 artifacts at apply time).
This tool does not regenerate it on the real path; it re-exports the
4-group rc2 image from the third-party toolkit and mechanically
reconciles three things, failing loudly on any surprise:

  1. every row's v0.4 SHA-256 matches the rc2 re-export at its window,
     and every row's embedded stock bytes match the stock MAIN -- the
     pinned copy says what the rc2 layer really wrote;
  2. the byte difference between the rc2 re-export and the stock MAIN is
     exactly the 451 windows plus the five adjudicated exclusions (the
     three identity sites and 0x407138D0 / 0x41184D8C, all single-writer
     sites the revert deliberately leaves alone);
  3. against the live fork compose, the count of revert rows no fork
     edit touches matches the frozen expectation (the design's 32).

The toolkit runs in a subprocess with its own sys.path: its `features`
module has the same name as the vendored fork's, so importing it in
process would shadow the vendored tree.

Usage: python3 gen_revert.py [--generate]   (default: cross-check only)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
NFP_V050 = HERE.parent / 'nfp_v050'
REVERT_PATH = HERE / 'revert_manifest.json'

BASE = 0x40160000
MAIN_BYTES = 81807709

# The pinned third-party toolkit (build.py DEPENDENCIES['rc2']): the
# v0.4.0-rc.2 public toolkit zip, size and SHA-256 both pinned.
TOOLKIT_REL = 'research/z8-live/from-stock/third-party/' \
    'NikonFirmwarePatch-v0.4.0-rc.2-toolkit.zip'
TOOLKIT_TAG = 'v0.4.0-rc.2'
TOOLKIT_BYTES = 8046605
TOOLKIT_SHA256 = ('9a00183b54ee80e02e89445a59f5806a1e738ea22e'
                  '2400538221ca27c21d9b4c')
TOOLKIT_DIRNAME = f'NikonFirmwarePatch-{TOOLKIT_TAG}'

# The 4-group rc2 selection build.py's build_nfp_rc2_4group uses for the
# seed's NFP layer (log-colour included).
RC2_GROUPS = ['framing', 'video-quality', 'log-colour', 'photo-tools']

# The single-writer sites the 451-row list deliberately does not revert
# (design section 6.2): the fork identity writes and the two commutative
# hook/loader sites.  EG offsets.
EXCLUSIONS = [
    ('identity public version', 0xEB29FC, 12),
    ('identity runtime text', 0x14EAA90, 8),
    ('identity trailer text', MAIN_BYTES - 11, 9),
    ('PLAYBACK_FIT 0x407138D0', 0x407138D0 - BASE, 4),
    ('loader_copy_end 0x41184D8C', 0x41184D8C - BASE, 8),
]

# The fork-coverage expectation pinned by the design (section 6.2:
# 32 of the 451 rows carry rc2 bytes no six-group fork edit rewrites).
ROWS_NOT_REWRITTEN = 32

# The subprocess that runs inside the extracted toolkit (sys.path
# isolation: `features` there must not shadow the vendored fork's).
_EXPORTER = r'''
import sys
from pathlib import Path

toolkit = Path(sys.argv[1])
package_path = Path(sys.argv[2])
stock_path = Path(sys.argv[3])
rc2_path = Path(sys.argv[4])
sys.path.insert(0, str(toolkit))
from z8prores.package import Package
from features import build

package = Package(package_path.read_bytes())
eg4, _ = build(package.eg, '04.06', 'p0',
               ['framing', 'video-quality', 'log-colour', 'photo-tools'],
               code_source='prebuilt')
rc2_path.write_bytes(eg4[:-2])
stock_path.write_bytes(package.eg[:-2])
'''


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _stock_package() -> Path | None:
    override = None
    import os
    if os.environ.get('NFP_AIO_STOCK_FW'):
        override = Path(os.environ['NFP_AIO_STOCK_FW'])
    root = HERE.parents[4]
    candidates = []
    if override:
        candidates.append(override)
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


def _extract_toolkit(out: Path) -> Path:
    """Extract and verify the pinned rc2 toolkit zip into `out`."""
    root = HERE.parents[4]
    archive = root / TOOLKIT_REL
    if not archive.is_file():
        raise SystemExit(f'gen_revert: toolkit archive missing at {archive}')
    if archive.stat().st_size != TOOLKIT_BYTES \
            or _sha(archive.read_bytes()) != TOOLKIT_SHA256:
        raise SystemExit(f'gen_revert: toolkit archive {archive} fails the '
                         'pinned size/SHA-256 check')
    with zipfile.ZipFile(archive) as zf:
        zf.extractall(out)
    toolkit = out / TOOLKIT_DIRNAME
    if not toolkit.is_dir():
        raise SystemExit(f'gen_revert: {toolkit} missing after extraction')
    return toolkit


def export_rc2(stock_pkg: Path) -> tuple[bytes, bytes]:
    """(stock MAIN, rc2 4-group MAIN) re-exported by the toolkit itself."""
    with tempfile.TemporaryDirectory() as tmp:
        toolkit = _extract_toolkit(Path(tmp))
        stock_path = Path(tmp) / 'stock.main'
        rc2_path = Path(tmp) / 'rc2-4group.main'
        script = Path(tmp) / 'export_rc2.py'
        script.write_text(_EXPORTER)
        subprocess.run([sys.executable, '-B', str(script), str(toolkit),
                        str(stock_pkg), str(stock_path), str(rc2_path)],
                       check=True, cwd=tmp)
        return stock_path.read_bytes(), rc2_path.read_bytes()


def load_pinned() -> dict:
    return json.loads(REVERT_PATH.read_text())


def generate() -> dict:
    """Write revert_manifest.json from the nfp_v050 manifest.

    One-time pinning: copies the 451 revert_v040 rows, embedding the
    stock bytes for every row (the six stock_blob_off rows read them
    out of the nfp_v050 zlib blob so the bundle never needs it again).
    The cross-check mode below is what proves the copy.
    """
    import zlib
    man = json.loads((NFP_V050 / 'manifest.json').read_text())
    blob = zlib.decompress((NFP_V050 / 'v050_bundle.bin').read_bytes())
    if len(man['revert_v040']) != 451:
        raise SystemExit(f"gen_revert: expected 451 revert rows, got "
                         f"{len(man['revert_v040'])}")
    rows = []
    for rec in man['revert_v040']:
        row = {'offset': rec['offset'], 'va': rec['va'],
               'size': rec['size'], 'v040_sha256': rec['v040_sha256'],
               'purpose': rec['purpose']}
        if rec['stock_zero']:
            row['stock_zero'] = True
        elif 'stock_hex' in rec:
            row['stock_hex'] = rec['stock_hex']
        else:
            bo = rec['stock_blob_off']
            row['stock_hex'] = blob[bo:bo + rec['size']].hex()
            row['stock_sha256'] = rec['stock_sha256']
        # The digest comes from the source row, the bytes from the row
        # about to be written: the six zlib-blob rows carry their bytes
        # only on the output row (fix wave 1, finding M-4 -- the test
        # used to read the source row for both and skipped those six).
        if 'stock_sha256' in rec and 'stock_hex' in row:
            assert _sha(bytes.fromhex(row['stock_hex'])) \
                == rec['stock_sha256'], rec['va']
        rows.append(row)
    manifest = {
        'schema': 'nfp-aio.revert/v1',
        'source': {
            'manifest': 'assets/nfp_v050/manifest.json revert_v040 rows '
                        '(451), stock bytes embedded; generated by '
                        'gen_revert.py --generate and pinned',
            'excluded_sites': [
                {'name': name, 'va': hex(BASE + off), 'bytes': size}
                for name, off, size in EXCLUSIONS],
            'rows_not_rewritten_expected': ROWS_NOT_REWRITTEN,
        },
        'rows': rows,
    }
    REVERT_PATH.write_text(json.dumps(manifest, indent=1) + '\n')
    total = sum(r['size'] for r in rows)
    print(f'gen_revert: wrote {REVERT_PATH} '
          f'({len(rows)} rows, {total} revert bytes)')
    return manifest


def crosscheck(stock_pkg: Path) -> int:
    """Re-export the rc2 4-group image and reconcile the pinned list."""
    manifest = load_pinned()
    rows = manifest['rows']
    problems: list[str] = []

    if len(rows) != 451:
        problems.append(f'row count {len(rows)} != 451')

    # export_rc2() extracts the toolkit into a temporary directory it
    # removes itself; the first freeze left an empty mkdtemp directory
    # behind on every cross-check (review finding M-4).
    stock, rc2 = export_rc2(stock_pkg)
    if len(stock) != MAIN_BYTES or len(rc2) != MAIN_BYTES:
        problems.append('exported MAIN length is not 81,807,709')
    if _sha(stock) != '2b43a31c9de838f84b12416de4348a7004e65be07f853ec56ec2b10f3a8e3853':
        problems.append('the toolkit-decoded stock MAIN hash differs from '
                        'the pinned C3.11 hash')

    # 1. every row's v0.4 and stock bytes.
    bad_rows = 0
    for rec in rows:
        off, size = rec['offset'], rec['size']
        if _sha(rc2[off:off + size]) != rec['v040_sha256']:
            problems.append(f"row at {rec['va']}: v0.4 SHA differs from the "
                            'rc2 re-export')
            bad_rows += 1
        want = (bytes(size) if rec.get('stock_zero')
                else bytes.fromhex(rec['stock_hex']))
        if stock[off:off + size] != want:
            problems.append(f"row at {rec['va']}: embedded stock bytes "
                            'differ from the stock MAIN')
            bad_rows += 1
        if bad_rows > 8:
            break

    # 2. the rc2-vs-stock difference must be rows + exclusions, exactly.
    row_cover = bytearray(MAIN_BYTES)
    for rec in rows:
        off, size = rec['offset'], rec['size']
        row_cover[off:off + size] = b'\x01' * size
    excl_cover = bytearray(MAIN_BYTES)
    for _, off, size in EXCLUSIONS:
        excl_cover[off:off + size] = b'\x01' * size
    overlap = sum(1 for a, b in zip(row_cover, excl_cover) if a and b)
    if overlap:
        problems.append(f'{overlap} row bytes overlap the adjudicated '
                        'exclusion sites -- the list must leave the '
                        'single-writer sites alone')
    for name, off, size in EXCLUSIONS:
        if stock[off:off + size] == rc2[off:off + size]:
            problems.append(f'exclusion {name} does not differ in the rc2 '
                            're-export -- stale exclusion')
    residue: list[tuple[int, int]] = []
    start = None
    unchanged_in_rows = 0
    for at in range(MAIN_BYTES):
        differs = stock[at] != rc2[at]
        covered = row_cover[at] or excl_cover[at]
        if differs and not covered:
            if start is None:
                start = at
        elif start is not None:
            residue.append((start, at))
            start = None
        if not differs and row_cover[at]:
            unchanged_in_rows += 1
    if start is not None:
        residue.append((start, MAIN_BYTES))
    for lo, hi in residue:
        problems.append(f'unreverted rc2 difference at {BASE + lo:#x}..'
                        f'{BASE + hi:#x} ({hi - lo} B) -- adjudicate it: '
                        'extend the rows or the exclusion list')

    # 3. the fork-coverage count (needs the vendored compose).
    fork_checked = False
    if not problems:
        sys.path.insert(0, str(HERE))
        try:
            import bundle
            import relocation
            import apply as apply_mod
            eg = bundle.extract_eg(stock_pkg.read_bytes())
            collected, _, _, _ = bundle.collect(eg)
            mapped = relocation.map_edits(collected)
            touches = bytearray(MAIN_BYTES)
            for edit in mapped:
                touches[edit['offset']:edit['end']] = \
                    b'\x01' * (edit['end'] - edit['offset'])
            untouched = sum(
                1 for rec in rows
                if not any(touches[rec['offset']:rec['offset']
                                   + rec['size']]))
            expected = manifest['source']['rows_not_rewritten_expected']
            if untouched != expected:
                problems.append(
                    f'{untouched} revert rows carry no fork edit '
                    f'(expected {expected}) -- the fork recipe drifted, '
                    're-adjudicate the expectation')
            fork_checked = True
        except (ImportError, FileNotFoundError) as exc:
            print(f'gen_revert: fork-coverage check skipped ({exc})')

    print(f'gen_revert: cross-check over {len(rows)} rows '
          f'({unchanged_in_rows} of the {sum(r["size"] for r in rows)} row '
          f'bytes already equal stock -- window semantics, expected; '
          f'fork coverage '
          f'{"checked" if fork_checked else "skipped"})')
    if problems:
        for problem in problems:
            print(f'  MISMATCH: {problem}')
        print('gen_revert: FAILED')
        return 1
    print('gen_revert: the pinned revert list matches the rc2 toolkit '
          're-export exactly (rows + the five adjudicated exclusions)')
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--generate', action='store_true',
                        help='write revert_manifest.json from nfp_v050 '
                             '(one-time pinning; the default only checks)')
    args = parser.parse_args()
    if args.generate:
        generate()
        return
    stock = _stock_package()
    if stock is None:
        raise SystemExit('gen_revert: stock C3.11 package not found '
                         '(set NFP_AIO_STOCK_FW)')
    raise SystemExit(crosscheck(stock))


if __name__ == '__main__':
    main()
