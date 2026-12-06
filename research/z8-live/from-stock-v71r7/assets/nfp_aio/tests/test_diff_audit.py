"""P3 differential audit: diff_audit.py.

The integrated main.main against the vanilla r31 main.main (out-p0-b):
every differing byte must fall inside an expected window derived from
the artifacts -- the R write windows (apply.RULES), the relocated units
(windows.json), the v0.4 revert windows (revert_manifest.json), the
applied fork edits, the two words apply_final writes (CHAIN) and the
Build ID site.  One byte outside fails and names its site.  The fenestra
banks and the single-writer sites must be byte-identical to vanilla.

The audit closes apply_final: restoring the two pinned pre-images and
restamping the Build ID must give back the Stage 3 main.main hash the
pipeline printed before apply_final ran.

Integrated-image cases use the pipeline output directories
(NFP_AIO_BUILD_DIR, default <worktree>/out-aio-a, and out-p0-b beside
it) and skip when absent.
"""
import hashlib
import json
import os
import struct
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
AIO = TESTS.parent
if str(AIO) not in sys.path:
    sys.path.insert(0, str(AIO))

import bundle  # noqa: E402  (module under test, one directory up)
bundle.ensure_vendor()

import apply as apply_mod  # noqa: E402
import diff_audit as audit_mod  # noqa: E402  (module under test)

WORKTREE_ROOT = TESTS.parents[5]
BASE = bundle.BASE
BUILD_ID_VA = bundle.BUILD_ID_VA


def _word(image, va):
    return struct.unpack_from('<I', image, va - BASE)[0]


def _target(va, word):
    if word >> 26 not in (5, 37):
        return None
    return va + (((word & 0x3FFFFFF) ^ 0x2000000) - 0x2000000) * 4


def _off(va):
    return va - BASE


class WindowTests(unittest.TestCase):
    def test_static_windows_derive_from_the_artifacts(self):
        windows = audit_mod.static_windows()
        self.assertEqual(sorted(windows), ['build_id', 'chain_final_sites',
                                           'r_write_windows', 'relocated_units',
                                           'revert_windows'])
        # CHAIN: the two words apply_final writes
        self.assertEqual(windows['chain_final_sites'],
                         [(_off(bundle.SITE_HEAD), _off(bundle.SITE_HEAD) + 4),
                          (_off(bundle.SITE_SPAF), _off(bundle.SITE_SPAF) + 4)])
        self.assertEqual(windows['build_id'],
                         [(_off(BUILD_ID_VA), _off(BUILD_ID_VA) + 4)])
        # windows.json units: every relocated unit span, nothing more
        pinned = json.loads((AIO / 'windows.json').read_text())['units']
        want = sorted((_off(int(r['base'], 16)), _off(int(r['base'], 16)) + r['bytes'])
                      for r in pinned.values())
        self.assertEqual(sorted(windows['relocated_units']), want)
        self.assertIn((_off(0x40A08000), _off(0x40A0C920)), windows['relocated_units'])
        # the R write windows carry the relocated family windows and the
        # whole-region fork writes ...
        r = windows['r_write_windows']
        for lo, hi in ((0x40A08000, 0x40A10000), (0x40A31168, 0x40A33DB0),
                       (0x40A50000, 0x40AEE4B0), (0x40A30000, 0x40A31168),
                       (0x40A12000, 0x40A1F000), (0x40AF8000, 0x40AFA000),
                       (0x40B00000, 0x40B488D0), (0x4327C5A0, 0x4327C6C0)):
            self.assertTrue(audit_mod.covers(r, _off(lo), _off(hi)), (hex(lo), hex(hi)))
        # ... but never a skip-rule site (single writer)
        for lo, hi in audit_mod.skip_sites():
            self.assertFalse(audit_mod.covers(r, lo, hi), (hex(lo + BASE), hex(hi + BASE)))
            self.assertFalse(audit_mod.covers(windows['relocated_units'], lo, hi))
        # the 451 revert rows merge into windows
        rows = json.loads((AIO / 'revert_manifest.json').read_text())['rows']
        self.assertLessEqual(len(windows['revert_windows']), len(rows))
        total = sum(e - s for s, e in windows['revert_windows'])
        self.assertGreater(total, 900_000)
        self.assertLessEqual(total, sum(r['size'] for r in rows))

    def test_fork_edit_windows_exclude_skipped_and_superseded(self):
        dirs = audit_mod.default_dirs()
        if dirs is None:
            self.skipTest('integrated build directory missing')
        ctx = audit_mod.load_context_from_dirs(*dirs)
        edits = audit_mod.fork_edit_windows(ctx)
        self.assertEqual(edits['skipped'], 8)
        self.assertEqual(edits['superseded'], 14)
        # the inner link is one of the applied stock-site edits
        self.assertTrue(audit_mod.covers(edits['windows'], _off(0x4032E134),
                                         _off(0x4032E134) + 4))
        # the overlay site is applied by Stage 0 (Stage 1 overwrites it)
        self.assertTrue(audit_mod.covers(edits['windows'], _off(0x40EA3638),
                                         _off(0x40EA3638) + 4))

    def test_covers_and_subtract(self):
        merged = [(10, 20), (30, 40)]
        self.assertTrue(audit_mod.covers(merged, 10, 20))
        self.assertTrue(audit_mod.covers(merged, 12, 14))
        self.assertFalse(audit_mod.covers(merged, 12, 22))
        self.assertEqual(audit_mod.uncovered(merged, 5, 45), [(5, 10), (20, 30), (40, 45)])
        self.assertEqual(audit_mod.uncovered(merged, 12, 14), [])


def _dirs():
    build = os.environ.get('NFP_AIO_BUILD_DIR', WORKTREE_ROOT / 'out-aio-a')
    vanilla = os.environ.get('NFP_AIO_VANILLA_DIR', WORKTREE_ROOT / 'out-p0-b')
    if (Path(build) / 'main.main').is_file() and (Path(vanilla) / 'main.main').is_file():
        return Path(build), Path(vanilla)
    return None


@unittest.skipUnless(_dirs() is not None, 'integrated or vanilla build directory missing')
class AuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.build, cls.vanilla_dir = _dirs()
        cls.ctx = audit_mod.load_context(cls.build, cls.vanilla_dir)
        cls.main = (cls.build / 'main.main').read_bytes()
        cls.vanilla = (cls.vanilla_dir / 'main.main').read_bytes()

    def test_integrated_against_vanilla_closes(self):
        report = audit_mod.audit(self.main, self.ctx)
        self.assertEqual(report['status'], 'PASS')
        self.assertEqual(report['outside'], [])
        self.assertEqual(report['must_be_identical_violations'], [])
        self.assertGreater(report['diff']['spans'], 1000)
        tally = report['tally']
        self.assertEqual(sum(t['bytes'] for t in tally), report['diff']['bytes'])
        by_class = {t['class']: t for t in tally}
        self.assertEqual(by_class['chain_final_sites']['bytes'], 8)
        self.assertEqual(by_class['build_id']['bytes'], 4)
        for wanted in ('chain_final_sites', 'build_id', 'relocated_units',
                       'r_write_windows', 'revert_windows', 'fork_edits'):
            self.assertIn(wanted, by_class)
            self.assertGreater(by_class[wanted]['bytes'], 0, wanted)
        # The fenestra banks are byte-identical: nothing of the diff
        # lands in them (they are not windows at all).
        self.assertEqual(len(report['must_be_identical']), 26)
        self.assertEqual(len(report['outside']), 0)
        self.assertTrue(report['apply_final_closure'])
        self.assertTrue(report['sq_clone_source_identical'])

    def test_one_byte_outside_every_window_fails(self):
        image = bytearray(self.main)
        image[_off(0x40200000)] ^= 1            # stock code, no window there
        with self.assertRaises(ValueError) as ctx:
            audit_mod.audit(bytes(image), self.ctx)
        self.assertIn('0x40200000', str(ctx.exception))
        self.assertIn('outside', str(ctx.exception))

    def test_a_fenestra_bank_byte_fails(self):
        image = bytearray(self.main)
        image[_off(0x401B0100)] ^= 1            # the ext_menu bank
        with self.assertRaises(ValueError) as ctx:
            audit_mod.audit(bytes(image), self.ctx)
        self.assertIn('ext_menu', str(ctx.exception))
        self.assertIn('0x401b0100', str(ctx.exception).lower())

    def test_a_single_writer_site_change_fails(self):
        image = bytearray(self.main)
        struct.pack_into('<I', image, _off(0x40CF4620), 0x5283000D)   # the fork word
        with self.assertRaises(ValueError) as ctx:
            audit_mod.audit(bytes(image), self.ctx)
        self.assertIn('0x40cf4620', str(ctx.exception).lower())

    def test_a_stale_build_id_fails(self):
        image = bytearray(self.main)
        struct.pack_into('<I', image, _off(BUILD_ID_VA), 0x01000000)
        with self.assertRaises(ValueError) as ctx:
            audit_mod.audit(bytes(image), self.ctx)
        self.assertIn('build id', str(ctx.exception).lower())

    def test_the_s_q_clone_source_is_identical(self):
        rom = slice(_off(0x40A30000), _off(0x40A30000) + 45 * 44 + 45 * 8)
        self.assertEqual(self.main[rom], self.vanilla[rom])


if __name__ == '__main__':
    unittest.main()
