"""P1 bundle skeleton: vendored six-group compose collection and D computation.

collect() must reproduce the fork's frozen six-group recipe exactly (the
vendored compose runs its own recipe self-check), and compute_d() must turn
a base-versus-stock image pair into the list of differing byte intervals.

Fixtures: the official Nikon Z8 C3.11 package refs/NikonFirmwarePatch/
firmware/Z_8_0311.bin (99,051,117 B).  Tests skip when it is absent; set
NFP_AIO_STOCK_FW to point at a copy elsewhere.
"""
import hashlib
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
AIO = TESTS.parent
if str(AIO) not in sys.path:
    sys.path.insert(0, str(AIO))

import bundle  # noqa: E402  (module under test, one directory up)

WORKTREE_ROOT = TESTS.parents[5]
EG_BYTES = 81807711       # stock EG with its trailing CRC16
MAIN_BYTES = 81807709     # stock MAIN (EG minus the CRC16)
STOCK_PKG_SHA = 'd67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96'
STOCK_MAIN_SHA = '2b43a31c9de838f84b12416de4348a7004e65be07f853ec56ec2b10f3a8e3853'
FIXTURE_REL = 'refs/NikonFirmwarePatch/firmware/Z_8_0311.bin'


def _stock_package() -> Path | None:
    """Locate the stock C3.11 package: env override, worktree, then the
    primary checkout behind a linked worktree (refs/ is untracked there)."""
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


class CollectTests(unittest.TestCase):
    def test_collect_passes_recipe_self_check(self):
        package = _stock_package()
        if package is None:
            self.skipTest(f'missing fixture {FIXTURE_REL}')
        raw = package.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), STOCK_PKG_SHA)
        eg = bundle.extract_eg(raw)
        self.assertEqual(len(eg), EG_BYTES)
        edits, detail, rows, placements = bundle.collect(eg)
        self.assertTrue(rows, 'compose produced no patch rows')
        recipes = json.loads(
            (bundle.VENDOR / 'resources/combinations.json').read_text())
        profile = next(p for p in recipes['profiles'].values()
                       if 'video-orientation' not in p['features'])
        self.assertEqual(len(rows), len(profile['patches']),
                         'row count differs from the six-group frozen profile')
        self.assertEqual(len(edits), len(rows))
        for edit in edits:
            self.assertEqual(set(edit), {'offset', 'end', 'old', 'new', 'purpose'})
            self.assertIsInstance(edit['old'], bytes)
            self.assertIsInstance(edit['new'], bytes)
        units = [placement['unit'] for placement in placements]
        self.assertNotIn('video-orientation', units)
        self.assertEqual(len(units), len(set(units)), 'a unit was placed twice')
        for placement in placements:
            self.assertLess(placement['base'], placement['end'])
            self.assertEqual(placement['end'] - placement['base'],
                             placement['bytes'])
            # The fork's entry contract deliberately leaves some units
            # (pixelshift-af) without external entries: a dict is the shape.
            self.assertIsInstance(placement['entries'], dict)
            for symbol, address in placement['entries'].items():
                self.assertTrue(placement['base'] <= address < placement['end'],
                                f'{symbol} of {placement["unit"]} outside its span')


class ComputeDTests(unittest.TestCase):
    def test_compute_d_empty_on_stock(self):
        package = _stock_package()
        if package is None:
            self.skipTest(f'missing fixture {FIXTURE_REL}')
        main = bundle.stock_main(package.read_bytes())
        self.assertEqual(len(main), MAIN_BYTES)
        self.assertEqual(hashlib.sha256(main).hexdigest(), STOCK_MAIN_SHA)
        self.assertEqual(bundle.compute_d(main, main), [])

    def test_compute_d_finds_synthetic_diff(self):
        stock = bytes(4096)
        base = bytearray(4096)
        base[1024:1032] = b'\xde\xad\xbe\xef' * 2  # 8 contiguous changed bytes
        self.assertEqual(bundle.compute_d(bytes(base), stock),
                         [range(1024, 1032)])


if __name__ == '__main__':
    unittest.main()
