"""P3 differential audit: diff_audit.py.

The integrated main.main against the vanilla r31 main.main (out-p0-b):
every differing byte must fall inside an expected window derived from
the artifacts, and the attribution is by the ranges apply() actually
wrote (fix wave 1, finding I-2).  The first freeze attributed a
differing byte to a class when it merely lay inside one of the 451
revert windows or one of the big rule regions; a byte that no fork
write explained was absorbed all the same.  Now:

  chain_final_sites   the two words apply_final writes: 0x4032E130 (the
                      chain head) and 0x403DB694 (the delayed sp-af
                      hook); bundle.CHAIN
  build_id            the Build ID word at 0x401FE060
  relocated_units     the windows.json unit spans that apply() wrote
  fork_edits          the rest of apply()'s edit payload writes
  revert_residual     the bytes inside the revert rows that no apply()
                      write covers: an explicit list, never a count

apply.write_plan() gives the ranges (apply() iterates that plan, so
they are the writes by construction; the replay below is the check
that compares them independently).  The differences inside the
revert windows that fork writes do explain come out as an explicit
list too, one group per revert row and writer.  A byte outside every
class fails and names its site.  The fenestra banks plus the
single-writer sites must be byte-identical.

With the apply-point base on disk (build/base_stage0_pre_nfp.bin, the
hash facts.json pins) the audit replays apply() and checks that the
fork writes reach the final image unchanged: the only later-stage
overwrite is the Stage 1 word at 0x40EA3638.

The audit also closes apply_final: restoring the two pinned pre-images
and restamping the Build ID must give back the main.main hash Stage 3
produced before apply_final ran (stage3/main.json, pinned in
integration.json as pre_final_main_sha256), with the pinned pre-final
Build ID.

Integrated-image cases use the pipeline output directories
(NFP_AIO_BUILD_DIR, default <worktree>/out-aio-f1, and out-p0-b beside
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


def _qword(image, va):
    return struct.unpack_from('<Q', image, va - BASE)[0]


def _target(va, word):
    if word >> 26 not in (5, 37):
        return None
    return va + (((word & 0x3FFFFFF) ^ 0x2000000) - 0x2000000) * 4


def _off(va):
    return va - BASE


def _dirs():
    build = os.environ.get('NFP_AIO_BUILD_DIR', WORKTREE_ROOT / 'out-aio-f1')
    vanilla = os.environ.get('NFP_AIO_VANILLA_DIR', WORKTREE_ROOT / 'out-p0-b')
    if (Path(build) / 'main.main').is_file() and (Path(vanilla) / 'main.main').is_file():
        return Path(build), Path(vanilla)
    return None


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
        # The rule windows carry the relocated family windows and the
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

    def test_rule_regions_no_longer_explain_a_difference(self):
        """Fix wave 1 (I-2): the attribution classes are the apply()
        write ranges and the explicit revert residual; the rule regions
        and the raw revert windows are reference lists only."""
        self.assertEqual(audit_mod.CLASSES,
                         ('chain_final_sites', 'build_id', 'relocated_units',
                          'fork_edits', 'revert_residual'))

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
                       'fork_edits'):
            self.assertIn(wanted, by_class)
            self.assertGreater(by_class[wanted]['bytes'], 0, wanted)
        # The fenestra banks are byte-identical: nothing of the diff
        # lands in them (they are not windows at all).
        self.assertEqual(len(report['must_be_identical']), 26)
        self.assertEqual(len(report['outside']), 0)
        self.assertTrue(report['apply_final_closure'])
        self.assertTrue(report['sq_clone_source_identical'])
        # The attribution came from apply()'s write ranges.
        self.assertEqual(report['attribution']['source'], 'apply.write_plan')
        self.assertGreater(report['attribution']['fork_write_ranges'], 1000)
        self.assertEqual(report['attribution']['unit_ranges'], 14)

    def test_revert_residual_is_empty_and_the_differences_are_listed(self):
        """Fix wave 1 (I-2).  Every differing byte inside a revert row
        was written by apply(): nothing is left over.  The fork writes
        that differ from the vanilla layer inside revert rows are two:
        the five-slot shared bank/refresh code (122 B, inside its rule
        region) and the one data byte at 0x44D53A80, the refresh entry
        the five-slot shared unit displaces (0x409800B0 against the
        vanilla 0x40980090)."""
        report = audit_mod.audit(self.main, self.ctx)
        self.assertEqual(report['revert_residual'], [])
        self.assertEqual({t['class']: t['bytes'] for t in report['tally']}
                         ['revert_residual'], 0)
        listed = report['revert_window_differences']
        self.assertEqual(len(listed), 2)
        self.assertEqual([(g['row'], g['bytes'], g['first']) for g in listed],
                         [('0x40980000', 122, '0x40980009'),
                          ('0x44d53a80', 1, '0x44d53a80')])
        self.assertEqual(listed[0]['purpose'], 'shared bank and refresh code')
        self.assertEqual(listed[1]['purpose'],
                         'shared video refresh dispatcher')
        self.assertEqual(listed[1]['integrated_qword'], '0x409800b0')
        self.assertEqual(listed[1]['vanilla_qword'], '0x40980090')
        self.assertEqual(listed[1]['writer'], 'shared video refresh dispatcher')
        # The C-1 bytes are gone: the Q3 code equals the vanilla image.
        q3 = slice(_off(0x40951000), _off(0x40951538))
        self.assertEqual(self.main[q3], self.vanilla[q3])
        self.assertEqual(_word(self.main, 0x40951400), 0xD284000A)

    @unittest.skipUnless(audit_mod.BASE_FIX.is_file(),
                         'apply-point base fixture missing')
    def test_apply_replay_reaches_the_final_image(self):
        """apply() replayed on the apply-point base writes exactly the
        plan's ranges, and its fork writes reach the final image except
        the Stage 1 word at 0x40EA3638.  The base dump is a gitignored
        build artifact, so a missing fixture skips the test (README.md:
        a missing fixture skips its test)."""
        report = audit_mod.audit(self.main, self.ctx)
        replay = report['apply_replay']
        facts = json.loads((AIO / 'reference' / 'facts.json').read_text())
        self.assertEqual(replay['base_sha256'], facts['base_pre_nfp_sha256'])
        self.assertTrue(replay['write_ranges_equal_plan'])
        self.assertEqual(replay['fork_write_ranges'],
                         report['attribution']['fork_write_ranges'])
        # The BL word differs in three of its four bytes.
        self.assertEqual(replay['later_stage_overwrites'],
                         [['0x40ea3638', '0x40ea363b']])

    def test_one_byte_outside_every_window_fails(self):
        image = bytearray(self.main)
        image[_off(0x40200000)] ^= 1            # stock code, no window there
        with self.assertRaises(ValueError) as ctx:
            audit_mod.audit(bytes(image), self.ctx)
        self.assertIn('0x40200000', str(ctx.exception))
        self.assertIn('outside', str(ctx.exception))

    def test_a_byte_only_a_revert_row_covers_is_a_residual(self):
        # A revert row the fork does not rewrite: the integrated image
        # holds stock there.  Corrupting that stock byte leaves the
        # revert row as the only cover, so the attribution lists it as
        # a residual instead of absorbing it into a count.
        rows = json.loads((AIO / 'revert_manifest.json').read_text())['rows']
        _ranges, plan = audit_mod.apply_write_ranges(self.ctx)
        covered = audit_mod.merge(plan['edit_ranges'] + plan['unit_ranges'])
        banks = [(lo - BASE, hi - BASE) for _n, lo, hi in self.ctx.regions]

        def free(row):
            lo, hi = row['offset'], row['offset'] + row['size']
            if any(a < hi and lo < b for a, b in covered + banks):
                return False
            return self.main[lo:hi] == self.vanilla[lo:hi]

        row = next(r for r in rows if free(r))
        at = row['offset']
        self.assertEqual(audit_mod.attribute(self.main, self.ctx)['revert_residual'], [])
        image = bytearray(self.main)
        image[at] ^= 0xFF
        attribution = audit_mod.attribute(bytes(image), self.ctx)
        self.assertEqual(attribution['revert_residual'],
                         [[hex(BASE + at), hex(BASE + at + 1)]])
        self.assertEqual(attribution['outside'], [])
        by_class = {t['class']: t['bytes'] for t in attribution['tally']}
        self.assertEqual(by_class['revert_residual'], 1)
        # The whole-image audit still stops at the stale Build ID.
        with self.assertRaises(ValueError) as ctx:
            audit_mod.audit(bytes(image), self.ctx)
        self.assertIn('build id', str(ctx.exception).lower())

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
