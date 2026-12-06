"""P2 Stage 0 application: the v0.4 revert, the RULES table, apply().

apply() runs the design's section 7 sequence -- revert (the pinned 451-row
v0.4 manifest with per-window pre-image checks), compute_d, every fork edit
through RULES (an unruled base diff fails with the site named), the unit
placement per windows.json placement_source (zero pre-image at the new
windows), and the value-domain scan (an address-shaped word outside the
valid domains that no rule covers fails with the site named).  apply never
writes the two final sites 0x4032E130 and 0x403DB694.

Two fixture tiers: synthetic 4 KiB images with small hand-written rule
tables exercise every rule kind and failure mode, and larger synthetic
images run the real RULES against seeded sites.  The real-fixture tests
(extracted apply-point base plus the stock package) run the full default
pipeline; they skip when the fixtures are absent.
"""
import contextlib
import hashlib
import io
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
AIO = TESTS.parent
if str(AIO) not in sys.path:
    sys.path.insert(0, str(AIO))

import bundle  # noqa: E402  (module under test, one directory up)
import apply as apply_mod  # noqa: E402  (module under test)
from test_ram_alias_census import (  # noqa: E402  (the Q3 stash edits)
    CHAIN_SITES, OPENGATE_LITERAL, VANILLA_STASH, opengate_edit,
    q3_code_edit, word_at)

WORKTREE_ROOT = TESTS.parents[5]
BASE = bundle.BASE
MAIN_BYTES = bundle.MAIN_BYTES
BASE_FIX = WORKTREE_ROOT / 'build' / 'base_stage0_pre_nfp.bin'
FIXTURE_REL = 'refs/NikonFirmwarePatch/firmware/Z_8_0311.bin'

# The value-domain scan's pinned shape (the design's historical
# counterexample family: 0x44F64960..0x44F6EA48).
BAD_POINTER = 0x44F64960

# The two final sites apply must never write (design section 7/9).
FINAL_SITES = (0x4032E130, 0x403DB694)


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


def _word(value: int) -> bytes:
    return struct.pack('<I', value)


def _edit(off: int, new: bytes, old: bytes | None = None,
          purpose: str = 'synthetic') -> dict:
    if old is None:
        old = bytes(len(new))
    return {'offset': off, 'end': off + len(new), 'old': old, 'new': new,
            'purpose': purpose}


def _va_edit(va: int, new: bytes, old: bytes | None = None,
             purpose: str = 'synthetic') -> dict:
    return _edit(va - BASE, new, old, purpose)


def _seed(img: bytearray, va: int, word: int) -> None:
    struct.pack_into('<I', img, va - BASE, word)


# ------------------------------------------------------------- revert tests
class RevertTests(unittest.TestCase):
    """The 451-row reuse: per-window pre-image check, stock restore."""

    ROWS = [
        {'offset': 64, 'va': '0x40160040', 'size': 4,
         'v040_sha256': hashlib.sha256(b'\x01\x02\x03\x04').hexdigest(),
         'stock_zero': False, 'stock_hex': 'aabbccdd',
         'purpose': 'synthetic hex row'},
        {'offset': 128, 'va': '0x40160080', 'size': 8,
         'v040_sha256': hashlib.sha256(bytes(range(1, 9))).hexdigest(),
         'stock_zero': True,
         'purpose': 'synthetic zero row'},
    ]

    def _img(self) -> bytearray:
        img = bytearray(4096)
        img[64:68] = b'\x01\x02\x03\x04'
        img[128:136] = bytes(range(1, 9))
        return img

    def test_revert_restores_stock_bytes(self):
        img = self._img()
        report = apply_mod.apply(img, stock=bytes(4096), edits=[],
                                 rules=[], revert_rows=self.ROWS, units={})
        self.assertEqual(report.reverted_windows, 2)
        self.assertEqual(report.reverted_bytes, 12)
        self.assertEqual(img[64:68].hex(), 'aabbccdd')
        self.assertEqual(img[128:136], bytes(8))

    def test_revert_rejects_wrong_preimage(self):
        img = self._img()
        img[64:68] = b'\x0f\x0f\x0f\x0f'
        with self.assertRaises(ValueError) as ctx:
            apply_mod.apply(img, stock=bytes(4096), edits=[], rules=[],
                            revert_rows=self.ROWS, units={})
        self.assertIn('0x40160040', str(ctx.exception))


# ------------------------------------------------------- edit / rule tests
class RuleKindTests(unittest.TestCase):
    """Every rule kind on a synthetic 4 KiB image, plus failure modes."""

    def setUp(self):
        self.stock = bytes(4096)

    def test_apply_fails_on_unruled_base_diff(self):
        img = bytearray(self.stock)
        img[100] = 0xAA                     # fenestra byte, never reverted
        edit = _edit(96, b'XYZWQRS' + b'\0')
        with self.assertRaises(ValueError) as ctx:
            apply_mod.apply(img, stock=self.stock, edits=[edit], rules=[],
                            revert_rows=[], units={})
        message = str(ctx.exception)
        self.assertIn('0x40160064', message)   # the differing VA
        self.assertIn('unruled', message.lower())

    def test_apply_rejects_value_outside_domains(self):
        img = bytearray(self.stock)
        edit = _edit(200, _word(BAD_POINTER))
        with self.assertRaises(ValueError) as ctx:
            apply_mod.apply(img, stock=self.stock, edits=[edit], rules=[],
                            revert_rows=[], units={})
        message = str(ctx.exception)
        self.assertIn('0x44f64960', message.lower())
        self.assertIn('0x401600c8', message.lower())

    def test_apply_skips_pool6_and_asserts_fenestra_value(self):
        rule = dict(kind='skip', sites=[(BASE + 300, BASE + 304)],
                    expect_words={BASE + 300: 0x11223344},
                    note='synthetic pool6 stand-in')
        img = bytearray(self.stock)
        _seed(img, BASE + 300, 0x11223344)
        edit = _va_edit(BASE + 300, _word(0x55667788), _word(0x11223344))
        report = apply_mod.apply(img, stock=self.stock, edits=[edit],
                                 rules=[rule], revert_rows=[], units={})
        self.assertEqual(report.edits_skipped, 1)
        self.assertEqual(img[300:304], _word(0x11223344))  # untouched

    def test_skip_rule_assertion_fails_on_wrong_fenestra_value(self):
        rule = dict(kind='skip', sites=[(BASE + 300, BASE + 304)],
                    expect_words={BASE + 300: 0x11223344}, note='t')
        img = bytearray(self.stock)
        _seed(img, BASE + 300, 0xDEADBEEF)
        with self.assertRaises(ValueError) as ctx:
            apply_mod.apply(img, stock=self.stock, edits=[], rules=[rule],
                            revert_rows=[], units={})
        self.assertIn('0x4016012c', str(ctx.exception))

    def test_apply_language_catalog_region_replace_not_idempotent(self):
        rule = dict(kind='region_replace',
                    sites=[(BASE + 400, BASE + 440)],
                    note='synthetic catalog stand-in')
        new = bytes(range(40))
        img = bytearray(self.stock)
        # The base differs from stock everywhere in the region; one chunk
        # even equals the fork value already (the idempotence trap).
        img[400:440] = new[:20] + b'\xee' * 20
        edits = [_edit(400, new)]
        report = apply_mod.apply(img, stock=self.stock, edits=edits,
                                 rules=[rule], revert_rows=[], units={})
        self.assertEqual(img[400:440], new)      # written, not skipped
        self.assertEqual(report.edits_applied, 1)
        self.assertGreaterEqual(report.written_bytes, 40)

    def test_apply_expect_rule_writes_over_base_diff(self):
        rule = dict(kind='expect', sites=[(BASE + 208, BASE + 216)],
                    note='synthetic expect rule')
        img = bytearray(self.stock)
        img[208:216] = b'fenestra'               # in D, no revert covers it
        edit = _edit(208, b'forkfork')
        report = apply_mod.apply(img, stock=self.stock, edits=[edit],
                                 rules=[rule], revert_rows=[], units={})
        self.assertEqual(img[208:216], b'forkfork')
        self.assertEqual(report.edits_d_tolerated, 1)

    def test_apply_redirect_rule_rewrites_value(self):
        rule = dict(kind='redirect', sites=[(BASE + 504, BASE + 512)],
                    values={0xAABBCCDD: 0x11223344}, note='synthetic Q3')
        img = bytearray(self.stock)
        payload = _word(0xAABBCCDD) + _word(0)
        edit = _edit(500, _word(0) + payload)
        report = apply_mod.apply(img, stock=self.stock, edits=[edit],
                                 rules=[rule], revert_rows=[], units={})
        self.assertEqual(img[504:508], _word(0x11223344))
        self.assertEqual(report.redirect_rewrites, 1)

    def test_apply_window_rule_covers_family_edits(self):
        windows = {'families': {'testfam': {'units': ['tu'],
                                            'new': [hex(BASE + 0x800),
                                                    hex(BASE + 0x880)]}},
                   'units': {}}
        rule = dict(kind='window', family='testfam', note='synthetic window')
        img = bytearray(self.stock)
        edit = _edit(0x800 + 16, b'window-bytes')
        report = apply_mod.apply(img, stock=self.stock, edits=[edit],
                                 rules=[rule], revert_rows=[],
                                 windows=windows, units={})
        self.assertEqual(report.edits_window_interior, 1)
        self.assertIn(b'window-bytes', img)

    def test_window_rule_rejects_nonzero_preimage(self):
        windows = {'families': {'testfam': {'new': [hex(BASE + 0x800),
                                                    hex(BASE + 0x880)]}},
                   'units': {}}
        rule = dict(kind='window', family='testfam', note='synthetic window')
        img = bytearray(self.stock)
        img[0x800 + 16] = 1
        edit = _edit(0x800 + 16, b'window-bytes')
        with self.assertRaises(ValueError) as ctx:
            apply_mod.apply(img, stock=self.stock, edits=[edit],
                            rules=[rule], revert_rows=[],
                            windows=windows, units={})
        self.assertIn(hex(BASE + 0x810), str(ctx.exception))

    def test_apply_adjacent_rules_cover_spanning_edit(self):
        """Task 5 review ruling: adjacent rule edges must not false-miss.

        The D bytes under one edit are covered by the UNION of rule
        intervals, not by any single rule.
        """
        rules = [dict(kind='expect', sites=[(BASE + 600, BASE + 608)],
                      note='left half'),
                 dict(kind='expect', sites=[(BASE + 608, BASE + 616)],
                      note='right half')]
        img = bytearray(self.stock)
        img[600:616] = b'\xee' * 16      # in D across both rule halves
        edit = _edit(600, b'\x0f' * 16)
        report = apply_mod.apply(img, stock=self.stock, edits=[edit],
                                 rules=rules, revert_rows=[], units={})
        self.assertEqual(img[600:616], b'\x0f' * 16)

    def test_apply_places_units_with_zero_preimage(self):
        with tempfile.TemporaryDirectory() as tmp:
            unit_file = Path(tmp) / 'tu.unit'
            unit_file.write_bytes(b'unit-placement-!')
            windows = {'families': {}, 'units': {
                'tu': {'base': hex(BASE + 0x900), 'bytes': 16,
                       'end': hex(BASE + 0x910), 'limit': hex(BASE + 0x980),
                       'placement_source': 'units_relocated',
                       'file': 'tu.unit'}}}
            img = bytearray(self.stock)
            placement = _edit(0x900, bytes(16))  # the compose placement
            report = apply_mod.apply(
                img, stock=self.stock, edits=[placement], rules=[],
                revert_rows=[], windows=windows, units=windows['units'],
                units_dir=Path(tmp))
            self.assertEqual(report.units_placed, 1)
            self.assertEqual(report.unit_placement_bytes, 16)
            self.assertEqual(report.edits_dropped_for_placement, 1)
            self.assertIn(b'unit-placement-!', img)

    def test_placement_rejects_nonzero_preimage(self):
        with tempfile.TemporaryDirectory() as tmp:
            unit_file = Path(tmp) / 'tu.unit'
            unit_file.write_bytes(b'unit-placement-!')
            windows = {'families': {}, 'units': {
                'tu': {'base': hex(BASE + 0x900), 'bytes': 16,
                       'limit': hex(BASE + 0x980),
                       'placement_source': 'units_relocated',
                       'file': 'tu.unit'}}}
            img = bytearray(self.stock)
            img[0x900] = 0x55
            placement = _edit(0x900, bytes(16))
            with self.assertRaises(ValueError) as ctx:
                apply_mod.apply(
                    img, stock=self.stock, edits=[placement], rules=[],
                    revert_rows=[], windows=windows,
                    units=windows['units'], units_dir=Path(tmp))
            self.assertIn(hex(BASE + 0x900), str(ctx.exception))

    def test_ram_pointer_passes_scan_va_pointer_does_not(self):
        # A 64-bit RAM-domain pointer word passes untouched...
        img = bytearray(self.stock)
        qword = struct.pack('<Q', 0xA0FF52000)
        edit = _edit(0x700, qword)
        apply_mod.apply(img, stock=self.stock, edits=[edit], rules=[],
                        revert_rows=[], units={})
        self.assertEqual(img[0x700:0x708], qword)
        # ...while the same position holding the bad VA fails.
        img = bytearray(self.stock)
        edit = _edit(0x700, _word(BAD_POINTER) + _word(0))
        with self.assertRaises(ValueError):
            apply_mod.apply(img, stock=self.stock, edits=[edit], rules=[],
                            revert_rows=[], units={})


# ------------------------------------------------------ interval touching
class TouchesTests(unittest.TestCase):
    """Fix wave 2 (A1): _touches() across a gap between merged ranges.

    The bisect lands on the last interval that starts at or before the
    query.  When that interval ends at or before the query start, the
    query can still reach into the next interval; the old code never
    looked there, so the final-site guard, the skip-rule guard and the
    revert-rows count all missed intersections across gaps (the real
    run counted 33 revert rows not rewritten; the manifest expects 32).
    """

    def test_a_query_across_a_gap_touches_the_next_interval(self):
        merged = [(0, 10), (12, 20)]
        self.assertTrue(apply_mod._touches(merged, 10, 14))
        self.assertTrue(apply_mod._touches(merged, 11, 13))
        # A query that spans several intervals and gaps still touches.
        self.assertTrue(apply_mod._touches(
            [(0, 10), (12, 20), (25, 30)], 10, 26))

    def test_a_query_inside_the_gap_or_beyond_does_not_touch(self):
        merged = [(0, 10), (12, 20)]
        self.assertFalse(apply_mod._touches(merged, 10, 12))
        self.assertFalse(apply_mod._touches(merged, 21, 25))
        self.assertTrue(apply_mod._touches(merged, 2, 5))

    def test_a_query_before_the_first_interval(self):
        # pos is -1 here: no interval starts at or before the query,
        # but the first interval can still intersect it.
        self.assertTrue(apply_mod._touches([(10, 20)], 5, 12))
        self.assertFalse(apply_mod._touches([(10, 20)], 5, 7))
        self.assertFalse(apply_mod._touches([], 5, 7))


# ------------------------------------------------------ gen_revert manifest
class GenRevertManifestTests(unittest.TestCase):
    """Fix wave 1 (M-4): --generate reproduces the committed manifest,
    and every row that embeds stock bytes carries the stock digest
    those bytes must hash to."""

    def test_generate_reproduces_the_committed_manifest(self):
        import tempfile
        from unittest import mock
        import gen_revert
        committed = json.loads((AIO / 'revert_manifest.json').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'revert_manifest.json'
            with contextlib.redirect_stdout(io.StringIO()):
                with mock.patch.object(gen_revert, 'REVERT_PATH', out):
                    manifest = gen_revert.generate()
            self.assertEqual(json.loads(out.read_text()), committed)
        self.assertEqual(manifest, committed)
        self.assertEqual(len(committed['rows']), 451)

    def test_every_embedded_stock_row_hashes_to_its_digest(self):
        rows = json.loads((AIO / 'revert_manifest.json').read_text())['rows']
        source = json.loads((AIO.parent / 'nfp_v050' / 'manifest.json').read_text())
        pinned = {row['offset']: row['stock_sha256']
                  for row in source['revert_v040'] if 'stock_sha256' in row}
        hex_rows = [row for row in rows if 'stock_hex' in row]
        zero_rows = [row for row in rows if row.get('stock_zero')]
        self.assertEqual((len(hex_rows), len(zero_rows)), (373, 78))
        self.assertEqual(len(pinned), 373)
        for row in hex_rows:
            self.assertEqual(hashlib.sha256(bytes.fromhex(row['stock_hex'])).hexdigest(),
                             pinned[row['offset']], row['va'])

    def test_generate_asserts_the_digest_of_the_blob_rows_too(self):
        # The six zlib-blob rows carry their stock bytes only on the
        # row --generate writes; before fix wave 1 (M-4) the assertion
        # read the source row for the bytes and skipped exactly those
        # six.  A wrong digest stops --generate for a hex row and for a
        # blob row alike, before the manifest is replaced.
        import shutil
        import tempfile
        from unittest import mock
        import gen_revert
        source = gen_revert.NFP_V050
        manifest = json.loads((source / 'manifest.json').read_text())
        hex_index = next(i for i, row in enumerate(manifest['revert_v040'])
                         if 'stock_hex' in row)
        blob_index = next(i for i, row in enumerate(manifest['revert_v040'])
                          if 'stock_blob_off' in row)
        self.assertEqual(blob_index - hex_index > 0, True)
        for name, index in (('hex row', hex_index), ('blob row', blob_index)):
            with self.subTest(name):
                bad = json.loads(json.dumps(manifest))
                bad['revert_v040'][index]['stock_sha256'] = '0' * 64
                with tempfile.TemporaryDirectory() as tmp:
                    doctored = Path(tmp) / 'nfp_v050'
                    doctored.mkdir()
                    (doctored / 'manifest.json').write_text(json.dumps(bad))
                    shutil.copy(source / 'v050_bundle.bin',
                                doctored / 'v050_bundle.bin')
                    out = Path(tmp) / 'revert_manifest.json'
                    with mock.patch.object(gen_revert, 'NFP_V050', doctored), \
                            mock.patch.object(gen_revert, 'REVERT_PATH', out):
                        with self.assertRaises(AssertionError):
                            gen_revert.generate()
                    self.assertFalse(out.exists())


# --------------------------------------------- real RULES, synthetic images
class RealRulesTests(unittest.TestCase):
    """The shipped RULES against an 81 MB zero image with seeded sites.

    The real rule table, windows.json and reference/facts.json run here;
    only the image is synthetic (zeros plus the pinned words), so no
    firmware fixture is needed.
    """

    def setUp(self):
        self.stock = bytes(MAIN_BYTES)

    def _image(self) -> bytearray:
        img = bytearray(MAIN_BYTES)
        # Seed the pinned fenestra values the skip rules assert.
        _seed(img, 0x40CF4620, 0x5284000D)
        _seed(img, 0x40CF4630, 0x72A0038D)
        _seed(img, 0x41184D8C, 0xD2940008)
        _seed(img, 0x41184D90, 0xF2A81708)
        _seed(img, 0x407138D0, 0x17EA31BC)
        # Seed stock words at the later-fenestra sites (expect_stock rules).
        _seed(img, 0x4032E130, 0xd2958909)
        _seed(img, 0x403DB694, 0x7100181f)
        _seed(img, 0x40D60EC8, 0xa9bc63f9)
        _seed(img, 0x40618B84, 0x97f6f9f3)
        _seed(img, 0x40618BE0, 0x97f6f97d)
        return img

    def _special_edits(self):
        pool6_old = (0x5283000D).to_bytes(4, 'little') \
            + bytes.fromhex('eb031faa0f228252cc010c8b') \
            + (0x72A0028D).to_bytes(4, 'little')
        return [
            _va_edit(0x40CF4620, (0x529B000D).to_bytes(4, 'little')
                     + bytes.fromhex('eb031faa0f228252cc010c8b')
                     + (0x72A03ED8).to_bytes(4, 'little'), pool6_old,
                     'framing-fixes: movie output slot 0x18D800'),
            _va_edit(0x41184D8C,
                     struct.pack('<II', 0xD2800008 | (0xA000 << 5),
                                 0xF2A00008 | (0x40BA << 5)),
                     struct.pack('<II', 0xD29F1E08, 0xF2A81168),
                     'shared text copy boundary'),
            _va_edit(0x407138D0, _word(0x140952CC), _word(0xF75BBDA9),
                     'opengate-nraw: playback_fit_hook'),
            _va_edit(0x4032E130, _word(0x14195D78), _word(0xd2958909),
                     'custom-shutter-sound text resolver'),
            _va_edit(0x403DB694, _word(0x141956B5), _word(0x7100181f),
                     'sp-af: core hook: the stock word becomes b spaf_menu_page'),
            _va_edit(0x40D60EC8, _word(0x17F340DB), _word(0xa9bc63f9),
                     'sp-af: core hook: b spaf_system_dispatch'),
            _va_edit(0x40618B84, _word(0x941061B0), _word(0x97f6f9f3),
                     'sp-af: core hook: bl spaf_ui_wait'),
            _va_edit(0x40618BE0, _word(0x94106196), _word(0x97f6f97d),
                     'sp-af: core hook: bl spaf_ui_poll'),
            # The two edits that carry the Q3 stash materializations:
            # the redirect rule is strict (every site must be
            # rewritten), so the rule-table runs need all four sites.
            q3_code_edit(), opengate_edit(),
        ]

    def test_apply_skips_pool6_and_asserts_fenestra_value(self):
        img = self._image()
        report = apply_mod.apply(img, stock=self.stock,
                                 edits=self._special_edits(), rules=None,
                                 revert_rows=[], units={})
        self.assertEqual(report.edits_skipped, 8)
        # The fenestra pool #6 slot words survive untouched.
        self.assertEqual(struct.unpack_from('<I', img, 0x40CF4620 - BASE)[0],
                         0x5284000D)
        self.assertEqual(struct.unpack_from('<I', img, 0x40CF4630 - BASE)[0],
                         0x72A0038D)
        slot = (((struct.unpack_from('<I', img, 0x40CF4620 - BASE)[0] >> 5)
                 & 0xFFFF)
                | (((struct.unpack_from('<I', img, 0x40CF4630 - BASE)[0] >> 5)
                    & 0xFFFF) << 16))
        self.assertEqual(slot, 0x001C2000)
        # Loader end keeps the fenestra apply-point value 0x40B8A000.
        w0 = struct.unpack_from('<I', img, 0x41184D8C - BASE)[0]
        w1 = struct.unpack_from('<I', img, 0x41184D90 - BASE)[0]
        end = ((w0 >> 5) & 0xFFFF) | (((w1 >> 5) & 0xFFFF) << 16)
        self.assertEqual(end, 0x40B8A000)
        # PLAYBACK_FIT keeps the fenestra aspect_fix word.
        self.assertEqual(struct.unpack_from('<I', img, 0x407138D0 - BASE)[0],
                         0x17EA31BC)

    def test_skip_assertions_come_from_facts_json(self):
        facts = json.loads((AIO / 'reference' / 'facts.json').read_text())
        values = facts['fenestra_values']
        notes = [r['note'] for r in apply_mod.RULES]
        self.assertTrue(any('Pool #6' in n for n in notes))
        for rule in apply_mod.RULES:
            for va, word in rule.get('expect_words', {}).items():
                if va == 0x40CF4620:
                    self.assertEqual(word, int(values['pool6_0'], 16))
                if va == 0x40CF4630:
                    self.assertEqual(word, int(values['pool6_30'], 16))
                if va == 0x407138D0:
                    self.assertEqual(word,
                                     int(values['playback_fit_word'], 16))
                if va == 0x41184D8C:
                    end = int(values['loader_end_apply'], 16)
                    self.assertEqual(word, 0xD2800008 | ((end & 0xFFFF) << 5))
                if va == 0x41184D90:
                    end = int(values['loader_end_apply'], 16)
                    self.assertEqual(word,
                                     0xF2A00008 | ((end >> 16 & 0xFFFF) << 5))

    def test_apply_never_writes_final_sites(self):
        img = self._image()
        before = {va: struct.unpack_from('<I', img, va - BASE)[0]
                  for va in FINAL_SITES}
        apply_mod.apply(img, stock=self.stock,
                        edits=self._special_edits(), rules=None,
                        revert_rows=[], units={})
        for va, word in before.items():
            self.assertEqual(struct.unpack_from('<I', img, va - BASE)[0],
                             word, f'final site {va:#x} was written')

    def test_final_site_guard_fires_without_skip_rule(self):
        img = self._image()
        stock = bytes(img)                # D is empty: the edit would apply
        edit = _va_edit(0x4032E130, _word(0x14195D78), _word(0xd2958909))
        with self.assertRaises(ValueError) as ctx:
            apply_mod.apply(img, stock=stock, edits=[edit], rules=[],
                            revert_rows=[], units={})
        self.assertIn('0x4032e130', str(ctx.exception).lower())
        self.assertIn('final', str(ctx.exception).lower())

    def test_apply_redirect_rule_rewrites_all_stash_sites(self):
        # The Q3 stash redirect covers all four materializations: the
        # opengate unit literal and the three generator chains (the
        # details live in test_ram_alias_census).
        img = self._image()
        report = apply_mod.apply(img, stock=self.stock,
                                 edits=[q3_code_edit(), opengate_edit()],
                                 rules=None, revert_rows=[], units={})
        self.assertEqual(report.redirect_rewrites, 4)
        self.assertEqual(
            struct.unpack_from('<Q', img, OPENGATE_LITERAL - BASE)[0],
            VANILLA_STASH)
        for va, vanilla_word in zip(CHAIN_SITES,
                                    (0xD284000A, 0xD2840008, 0xD2840008)):
            self.assertEqual(word_at(img, va), vanilla_word, hex(va))

    def test_rules_carry_a_reason_note(self):
        for rule in apply_mod.RULES:
            self.assertIn('note', rule, f'rule {rule} has no reason note')
            self.assertTrue(rule['note'].strip())


# ------------------------------------------------------------- real fixture
@unittest.skipUnless(_stock_package() is not None and BASE_FIX.is_file(),
                     'apply-point base or stock package fixture missing')
class RealBaseTests(unittest.TestCase):
    """The full default pipeline on the extracted apply-point base."""

    @classmethod
    def setUpClass(cls):
        cls.package = _stock_package()
        cls.stock = bundle.stock_main(cls.package.read_bytes())
        cls.base = BASE_FIX.read_bytes()
        assert hashlib.sha256(cls.base).hexdigest() == \
            '402dea02ab7941b35eb81a9126169f76470d0eb08a40921e8287d63b7767ce24'

    def test_apply_on_real_base_is_green_and_reproducible(self):
        first = apply_mod.apply(bytearray(self.base))
        second = apply_mod.apply(bytearray(self.base))
        self.assertEqual(first.out_sha256, second.out_sha256)
        self.assertEqual(first.reverted_windows, 451)
        self.assertEqual(first.units_placed, 14)
        self.assertGreater(first.written_bytes, 1_000_000)
        self.assertEqual(first.value_scan_flagged, 0)
        # Fix wave 2 (A1): the gap miss in _touches() made this count
        # 33; the manifest's fork-coverage cross-check (gen_revert.py)
        # pins 32, and the two must agree.
        manifest = json.loads((AIO / 'revert_manifest.json').read_text())
        self.assertEqual(first.revert_rows_not_rewritten,
                         manifest['source']['rows_not_rewritten_expected'])

    def test_apply_keeps_pinned_fenestra_values(self):
        img = bytearray(self.base)
        apply_mod.apply(img)
        self.assertEqual(struct.unpack_from('<I', img, 0x40CF4620 - BASE)[0],
                         0x5284000D)
        self.assertEqual(struct.unpack_from('<I', img, 0x40CF4630 - BASE)[0],
                         0x72A0038D)
        w0 = struct.unpack_from('<I', img, 0x41184D8C - BASE)[0]
        w1 = struct.unpack_from('<I', img, 0x41184D90 - BASE)[0]
        end = ((w0 >> 5) & 0xFFFF) | (((w1 >> 5) & 0xFFFF) << 16)
        self.assertEqual(end, 0x40B8A000)
        self.assertEqual(struct.unpack_from('<I', img, 0x407138D0 - BASE)[0],
                         0x17EA31BC)
        for va, word in ((0x4032E130, 0xd2958909),
                         (0x403DB694, 0x7100181f),
                         (0x40D60EC8, 0xa9bc63f9),
                         (0x40618B84, 0x97f6f9f3),
                         (0x40618BE0, 0x97f6f97d)):
            self.assertEqual(struct.unpack_from('<I', img, va - BASE)[0],
                             word, f'site {va:#x} changed')

    def test_apply_places_the_q3_region_d_redirect(self):
        img = bytearray(self.base)
        apply_mod.apply(img)
        self.assertEqual(struct.unpack_from('<Q', img, 0x409628F0 - BASE)[0],
                         0xA0FF52000)

    def test_apply_lands_the_design_end_states(self):
        """The post-apply states Stage 1..3 and the contracts expect."""
        img = bytearray(self.base)
        apply_mod.apply(img)
        # 0x40EA3638 carries the fork word, exactly the pre-image the
        # Stage 1 hook assertion expects (the natural chain, design 9).
        self.assertEqual(
            struct.unpack_from('<I', img, 0x40EA3638 - BASE)[0], 0x97ED3BFD)
        # The video menu page record (mirror offset 0x4BCC2B0 + 0x10)
        # names the fork tables with 45 rows: Stage 1's S&Q clone
        # asserts exactly this shape (design section 10).
        rows, events, count = struct.unpack_from('<QQH', img, 0x4BCC2C0)
        self.assertEqual((rows, events, count),
                         (0x40A30000, 0x40A31000, 45))
        # The language directory points into the fork's offset tables.
        self.assertEqual(
            struct.unpack_from('<Q', img, 0x4327C5A0 - BASE)[0], 0x40A7C000)
        # The string region content stays below 0x40AF0000 (region C).
        stock = self.stock
        tail = next(va for va in range(0x40AEE4AF, 0x40A50000, -1)
                    if img[va - BASE] != stock[va - BASE])
        self.assertLess(tail, 0x40AF0000)
        # The 0x4032E134 chain segment branches into the relocated
        # spaf-core menu_text entry (new window + 0x40).
        word = struct.unpack_from('<I', img, 0x4032E134 - BASE)[0]
        self.assertEqual(word >> 26, 0x05)
        self.assertEqual(0x4032E134 + (word & 0x3FFFFFF) * 4, 0x40A311A8)

    def test_map_edits_data_mirror_pointer_count(self):
        """The 59-or-68 ruling: my measured口径 is 59 (Task 6 report)."""
        eg = bundle.extract_eg(self.package.read_bytes())
        edits, _, _, _ = bundle.collect(eg)
        stats = bundle.map_edits_stats(edits)
        self.assertEqual(stats['value_rewrites_data_mirror'], 59)

    def test_gen_revert_crosscheck_against_the_rc2_toolkit(self):
        """The pinned revert list equals the rc2 re-export (gen_revert)."""
        import gen_revert
        self.assertEqual(gen_revert.crosscheck(self.package), 0)


if __name__ == '__main__':
    unittest.main()
