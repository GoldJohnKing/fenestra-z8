"""Fix wave 1: the Q3 stash redirect (C-1) and the RAM alias census (I-3).

The vendored opengate generator (vendor/z8opengate/quality.py, mov_x64 in
vendor/z8prores/a64.py) emits the Q3 movie-block stash address as three
four-word MOVZ/MOVK chains in the Q3 code, and the opengate unit carries
it once more as an 8-byte pool literal.  The fork value is
0xA0FF50000, the RAM alias of image VA 0x40950000.  On the integrated
line that VA lies inside the fenestra cjk_ext_1 font window
(0x408C6000..0x40951000): a store through the alias rewrites font data
at run time.  The vanilla r31 line moves the stash to 0xA0FF52000 (image
VA 0x40952000, a zero hole).  RULES must redirect all four
materializations, and a census must prove that no fork-written RAM
constant aliases any fenestra region.

Two layers:

* the pure scanner (ram_constants) and the census (ram_alias_census) on
  synthetic byte buffers;
* apply() on the synthetic 81 MB image of test_apply.RealRulesTests and
  on the real apply-point base (the fixture tests skip when absent).
"""
import hashlib
import struct
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
AIO = TESTS.parent
if str(AIO) not in sys.path:
    sys.path.insert(0, str(AIO))

import bundle  # noqa: E402  (module under test, one directory up)
import apply as apply_mod  # noqa: E402  (module under test)

BASE = bundle.BASE
MAIN_BYTES = bundle.MAIN_BYTES

# The vendored generator's three stash chains (Q3 code, fork words) and
# the vanilla words: only the MOVZ immediate differs.
FORK_X10 = (0xD280000A, 0xF2A1FEAA, 0xF2C0014A, 0xF2E0000A)
FORK_X8 = (0xD2800008, 0xF2A1FEA8, 0xF2C00148, 0xF2E00008)
VANILLA_X10 = (0xD284000A,) + FORK_X10[1:]
VANILLA_X8 = (0xD2840008,) + FORK_X8[1:]
Q3_CODE = 0x40951000
CHAIN_SITES = (Q3_CODE + 0x400, Q3_CODE + 0x424, Q3_CODE + 0x4B8)
OPENGATE_LITERAL = 0x409628F0
FORK_STASH, VANILLA_STASH = 0xA0FF50000, 0xA0FF52000


def movz_x(rd, imm, shift=0):
    return 0xD2800000 | ((shift // 16) << 21) | (imm << 5) | rd


def movk_x(rd, imm, shift=0):
    return 0xF2800000 | ((shift // 16) << 21) | (imm << 5) | rd


def chain(rd, value, first_word=None):
    """The four words the vendored mov_x64 emits for a 64-bit value;
    first_word replaces the MOVZ (the fork generator's stash chains)."""
    words = [movz_x(rd, value & 0xFFFF),
             movk_x(rd, (value >> 16) & 0xFFFF, 16),
             movk_x(rd, (value >> 32) & 0xFFFF, 32),
             movk_x(rd, (value >> 48) & 0xFFFF, 48)]
    if first_word is not None:
        words[0] = first_word
    return b''.join(struct.pack('<I', word) for word in words)


def q3_code_edit():
    """The Q3 code placement edit as the fork compose emits it: a 1,336 B
    zero-anchored block whose only content here is the three stash chains."""
    data = bytearray(0x538)
    for va, words in zip(CHAIN_SITES, (FORK_X10, FORK_X8, FORK_X8)):
        at = va - Q3_CODE
        data[at:at + 16] = b''.join(struct.pack('<I', w) for w in words)
    return {'offset': Q3_CODE - BASE, 'end': Q3_CODE - BASE + len(data),
            'old': bytes(len(data)), 'new': bytes(data),
            'purpose': 'opengate-nraw: Q3: Q3 code'}


def opengate_edit(stash=FORK_STASH):
    """The opengate placement edit with its Q3_STASH pool literal."""
    data = bytearray(0x3000)
    struct.pack_into('<Q', data, OPENGATE_LITERAL - 0x40960000, stash)
    return {'offset': 0x40960000 - BASE, 'end': 0x40963000 - BASE,
            'old': bytes(data), 'new': bytes(data),
            'purpose': 'opengate unit placement'}


def seeded_image():
    """test_apply.RealRulesTests._image: the pinned words the skip rules
    assert, on an 81 MB zero image."""
    img = bytearray(MAIN_BYTES)
    for va, word in ((0x40CF4620, 0x5284000D), (0x40CF4630, 0x72A0038D),
                     (0x41184D8C, 0xD2940008), (0x41184D90, 0xF2A81708),
                     (0x407138D0, 0x17EA31BC), (0x4032E130, 0xd2958909),
                     (0x403DB694, 0x7100181f), (0x40D60EC8, 0xa9bc63f9),
                     (0x40618B84, 0x97f6f9f3), (0x40618BE0, 0x97f6f97d)):
        struct.pack_into('<I', img, va - BASE, word)
    return img


def word_at(img, va):
    return struct.unpack_from('<I', img, va - BASE)[0]


class ScannerTests(unittest.TestCase):
    """ram_constants: the MOVZ/MOVK chain and literal scanner."""

    def test_consecutive_chain_is_one_hit_with_start_and_end(self):
        data = chain(10, FORK_STASH)
        hits = apply_mod.ram_constants(data, 0x50000000)
        self.assertEqual(len(hits), 1)
        hit = hits[0]
        self.assertEqual((hit['kind'], hit['value']), ('chain', FORK_STASH))
        # The hit sits on the word where the value first reads in band
        # (the shift-32 MOVK); the shift-48 word writes the zero the
        # register already holds.
        self.assertEqual((hit['start'], hit['va']),
                         (0x50000000, 0x50000008))
        self.assertEqual((hit['register'], hit['seeded']), (10, True))

    def test_chain_tolerates_an_unrelated_instruction_between_words(self):
        # The vendored planner (relocation._plan_value_rewrites) lets a
        # chain spread over nine words; the scanner reads the same shape.
        words = chain(8, FORK_STASH)
        data = words[:4] + struct.pack('<I', 0xD503201F) + words[4:]
        hits = apply_mod.ram_constants(data, 0x50000000)
        self.assertEqual([(h['value'], h['start'], h['va']) for h in hits],
                         [(FORK_STASH, 0x50000000, 0x5000000C)])

    def test_two_chains_on_one_register_are_two_hits(self):
        data = chain(8, VANILLA_STASH) + struct.pack('<I', 0xD503201F) \
            + chain(8, 0xA03D49D08)
        hits = apply_mod.ram_constants(data, 0x50000000)
        self.assertEqual([(h['value'], h['start']) for h in hits],
                         [(VANILLA_STASH, 0x50000000),
                          (0xA03D49D08, 0x50000014)])

    def test_literal_is_an_eight_byte_aligned_qword(self):
        data = bytes(8) + struct.pack('<Q', FORK_STASH) + bytes(3) \
            + struct.pack('<Q', FORK_STASH)
        hits = apply_mod.ram_constants(data, 0x50000000)
        # The second copy sits at an odd offset: no aligned read sees it.
        self.assertEqual([(h['kind'], h['value'], h['va']) for h in hits],
                         [('literal', FORK_STASH, 0x50000008)])

    def test_thirty_two_bit_wide_moves_and_other_bands_stay_out(self):
        data = struct.pack('<I', 0x52800008) \
            + struct.pack('<I', 0x72A1FEA8) \
            + struct.pack('<I', 0x72C00148)      # mov w8 chains: 32 bit
        data += chain(9, 0x40952000)              # image VA, not RAM
        data += chain(9, 0xB00000000)             # the band's upper edge
        data += chain(9, 0x9FFFFFFFFF)            # below the band
        self.assertEqual(apply_mod.ram_constants(data, 0x50000000), [])

    def test_base_va_alignment_is_respected(self):
        data = chain(8, FORK_STASH)
        self.assertEqual(apply_mod.ram_constants(data, 0x50000002), [])


class CensusTests(unittest.TestCase):
    """ram_alias_census: hits whose RAM alias lands in a fenestra region."""

    REGIONS = (('pb_fix37', 0x40196000, 0x4019F020),
               ('cjk_ext_1', 0x408C6000, 0x40951000))

    def test_fork_stash_alias_lands_in_the_font_window(self):
        hit = apply_mod.ram_constants(chain(10, FORK_STASH), 0x50000000)[0]
        flagged = apply_mod.ram_alias_census([hit], self.REGIONS)
        self.assertEqual(len(flagged), 1)
        self.assertIn('0xa0ff50000', flagged[0])
        self.assertIn('cjk_ext_1', flagged[0])
        self.assertIn('0x40950000', flagged[0])

    def test_vanilla_stash_alias_is_free(self):
        hit = apply_mod.ram_constants(chain(10, VANILLA_STASH), 0x50000000)[0]
        self.assertEqual(apply_mod.ram_alias_census([hit], self.REGIONS), [])

    def test_a_literal_alias_is_flagged_like_a_chain(self):
        data = struct.pack('<Q', 0xA0F796600)      # alias 0x40196600
        hit = apply_mod.ram_constants(data, 0x50000000)[0]
        flagged = apply_mod.ram_alias_census([hit], self.REGIONS)
        self.assertEqual(len(flagged), 1)
        self.assertIn('pb_fix37', flagged[0])
        self.assertIn('literal', flagged[0])

    def test_alias_offset_is_the_vendored_q3_alias(self):
        # vendor/z8opengate/patcher.py line 10: Q3_ALIAS = 43209719808 -
        # 1075838976, the RAM offset of the image section.
        self.assertEqual(apply_mod.q3_alias(), 0x9CF600000)
        self.assertEqual(FORK_STASH - apply_mod.q3_alias(), 0x40950000)


class FenestraRegionTests(unittest.TestCase):
    def test_regions_are_the_sixteen_banks_and_two_font_windows(self):
        regions = apply_mod.fenestra_regions()
        self.assertEqual(len(regions), 18)
        names = [name for name, _lo, _hi in regions]
        self.assertIn('nfp_v051', names)
        self.assertIn('cjk_ext_1', names)
        self.assertIn('cjk_ext_2', names)
        cjk = next(r for r in regions if r[0] == 'cjk_ext_1')
        self.assertEqual(cjk, ('cjk_ext_1', 0x408C6000, 0x40951000))
        for _name, lo, hi in regions:
            self.assertLess(lo, hi)


class RedirectRuleTests(unittest.TestCase):
    """The RULES table carries the three generator sites."""

    def test_redirect_rule_covers_all_four_stash_materializations(self):
        sites = [site for rule in apply_mod.RULES if rule['kind'] == 'redirect'
                 for site in rule['sites']]
        for va in CHAIN_SITES:
            self.assertIn((va, va + 4), sites, hex(va))
        # The unit literal site spans its whole qword.
        self.assertIn((OPENGATE_LITERAL, OPENGATE_LITERAL + 8), sites)
        values = {}
        for rule in apply_mod.RULES:
            if rule['kind'] == 'redirect':
                values.update(rule['values'])
        self.assertEqual(values, {0x0FF50000: 0x0FF52000,
                                  0xD280000A: 0xD284000A,
                                  0xD2800008: 0xD2840008})


class ApplyStashTests(unittest.TestCase):
    """apply() on the synthetic 81 MB image with the stash edits."""

    def setUp(self):
        self.stock = bytes(MAIN_BYTES)

    def test_apply_redirects_every_stash_materialization(self):
        img = seeded_image()
        report = apply_mod.apply(img, stock=self.stock,
                                 edits=[q3_code_edit(), opengate_edit()],
                                 rules=None, revert_rows=[], units={})
        # The three generator chains now read the vanilla words.
        for va, words in zip(CHAIN_SITES,
                             (VANILLA_X10, VANILLA_X8, VANILLA_X8)):
            for index, want in enumerate(words):
                self.assertEqual(word_at(img, va + 4 * index), want,
                                 hex(va + 4 * index))
        self.assertEqual(
            struct.unpack_from('<Q', img, OPENGATE_LITERAL - BASE)[0],
            VANILLA_STASH)
        self.assertEqual(report.redirect_rewrites, 4)
        self.assertEqual(report.redirect_sites_unrewritten, [])
        self.assertEqual(report.stash_materializations,
                         {'chains': 3, 'literals': 1})

    def test_apply_fails_when_a_redirect_site_is_never_rewritten(self):
        # Only the opengate edit arrives: the three generator chains are
        # missing, so their sites stay unrewritten and the rule is stale.
        img = seeded_image()
        with self.assertRaises(ValueError) as ctx:
            apply_mod.apply(img, stock=self.stock, edits=[opengate_edit()],
                            rules=None, revert_rows=[], units={})
        message = str(ctx.exception)
        for va in CHAIN_SITES:
            self.assertIn(f'{va:#x}', message)
        self.assertIn('never rewritten', message)

    def test_apply_fails_on_a_stash_constant_outside_the_page_pin(self):
        # A fifth materialization in the 0xA0FF5xxxx page at a site no
        # rule redirects: the fact check names it.
        img = seeded_image()
        stray = bytearray(0x40)
        stray[0x10:0x18] = struct.pack('<Q', 0xA0FF50010)
        edit = {'offset': 0x40964000 - BASE, 'end': 0x40964040 - BASE,
                'old': bytes(0x40), 'new': bytes(stray), 'purpose': 'stray'}
        with self.assertRaises(ValueError) as ctx:
            apply_mod.apply(img, stock=self.stock,
                            edits=[q3_code_edit(), opengate_edit(), edit],
                            rules=None, revert_rows=[], units={})
        self.assertIn('0xa0ff50010', str(ctx.exception))
        self.assertIn('0x40964010', str(ctx.exception))

    def test_apply_fails_on_a_ram_constant_aliasing_a_fenestra_bank(self):
        # A chain to the RAM alias of 0x40196600, inside pb_fix37: no rule
        # redirects it, so the census stops the build and names the site.
        img = seeded_image()
        data = bytearray(0x20)
        data[8:24] = chain(8, 0xA0F796600)
        edit = {'offset': 0x40964000 - BASE, 'end': 0x40964020 - BASE,
                'old': bytes(0x20), 'new': bytes(data), 'purpose': 'stray'}
        with self.assertRaises(ValueError) as ctx:
            apply_mod.apply(img, stock=self.stock,
                            edits=[q3_code_edit(), opengate_edit(), edit],
                            rules=None, revert_rows=[], units={})
        self.assertIn('pb_fix37', str(ctx.exception))
        self.assertIn('0x40196600', str(ctx.exception))

    def test_the_untouched_fork_stash_chains_fail_the_census(self):
        """The C-1 regression: the generator's chains as the fork emits
        them, with the redirect rule removed, must stop the build."""
        img = seeded_image()
        rules = [dict(rule, values={k: v for k, v in rule['values'].items()
                                    if k == 0x0FF50000})
                 if rule['kind'] == 'redirect' else rule
                 for rule in apply_mod.RULES]
        rules = [dict(rule, sites=[site for site in rule['sites']
                                   if site[0] == OPENGATE_LITERAL])
                 if rule['kind'] == 'redirect' else rule for rule in rules]
        with self.assertRaises(ValueError) as ctx:
            apply_mod.apply(img, stock=self.stock,
                            edits=[q3_code_edit(), opengate_edit()],
                            rules=rules, revert_rows=[], units={})
        message = str(ctx.exception)
        self.assertIn('cjk_ext_1', message)
        for va in CHAIN_SITES:
            self.assertIn(f'{va:#x}', message)


class WriteRangeTests(unittest.TestCase):
    """ApplyReport carries the merged ranges apply() wrote."""

    def test_report_write_ranges_come_in_sorted_and_merged(self):
        img = seeded_image()
        edit_a = {'offset': 100, 'end': 108, 'old': bytes(8),
                  'new': b'\x01\x02\x03\x04\x05\x06\x07\x08',
                  'purpose': 'a'}
        edit_b = {'offset': 108, 'end': 112, 'old': bytes(4),
                  'new': b'\x11\x12\x13\x14',
                  'purpose': 'b'}                      # adjacent: merges
        report = apply_mod.apply(img, stock=bytes(MAIN_BYTES),
                                 edits=[edit_b, edit_a], rules=[],
                                 revert_rows=[], units={})
        self.assertEqual(report.edit_write_ranges, [(100, 112)])
        self.assertEqual(report.unit_write_ranges, [])
        self.assertEqual(report.revert_write_ranges, [])
        self.assertEqual(report.write_ranges, [(100, 112)])
        self.assertEqual(report.write_plan_ranges, [(100, 112)])

    def test_revert_and_unit_ranges_are_reported_separately(self):
        row = {'offset': 64, 'va': '0x40160040', 'size': 4,
               'v040_sha256': hashlib.sha256(b'\x01\x02\x03\x04').hexdigest(),
               'stock_zero': True, 'purpose': 'synthetic'}
        img = bytearray(4096)
        img[64:68] = b'\x01\x02\x03\x04'
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'tu.unit').write_bytes(b'unit-placement-!')
            units = {'tu': {'base': hex(BASE + 0x900), 'bytes': 16,
                            'limit': hex(BASE + 0x980),
                            'placement_source': 'units_relocated',
                            'file': 'tu.unit'}}
            placement = {'offset': 0x900, 'end': 0x910, 'old': bytes(16),
                         'new': bytes(16), 'purpose': 'placement'}
            report = apply_mod.apply(
                img, stock=bytes(4096), edits=[placement], rules=[],
                revert_rows=[row], units=units, units_dir=Path(tmp),
                windows={'families': {}, 'units': units})
        self.assertEqual(report.revert_write_ranges, [(64, 68)])
        self.assertEqual(report.unit_write_ranges, [(0x900, 0x910)])
        self.assertEqual(report.edit_write_ranges, [])
        self.assertEqual(report.write_ranges, [(64, 68), (0x900, 0x910)])


@unittest.skipUnless(
    (TESTS.parents[5] / 'build' / 'base_stage0_pre_nfp.bin').is_file()
    and apply_mod._resolve_stock_package() is not None,
    'apply-point base or stock package fixture missing')
class RealBaseStashTests(unittest.TestCase):
    """The real apply-point base: the vendored generator's own chains."""

    @classmethod
    def setUpClass(cls):
        cls.base = (TESTS.parents[5] / 'build' / 'base_stage0_pre_nfp.bin') \
            .read_bytes()
        assert hashlib.sha256(cls.base).hexdigest() == \
            '402dea02ab7941b35eb81a9126169f76470d0eb08a40921e8287d63b7767ce24'

    def test_generator_chains_read_the_vanilla_words(self):
        img = bytearray(self.base)
        report = apply_mod.apply(img)
        for va, words in zip(CHAIN_SITES,
                             (VANILLA_X10, VANILLA_X8, VANILLA_X8)):
            for index, want in enumerate(words):
                self.assertEqual(word_at(img, va + 4 * index), want,
                                 hex(va + 4 * index))
        self.assertEqual(
            struct.unpack_from('<Q', img, OPENGATE_LITERAL - BASE)[0],
            VANILLA_STASH)
        self.assertEqual(report.redirect_rewrites, 4)
        self.assertEqual(report.redirect_sites_unrewritten, [])
        self.assertEqual(report.stash_materializations,
                         {'chains': 3, 'literals': 1})

    def test_census_counts_the_fork_alias_chains_and_flags_none(self):
        # The fork's write ranges carry 309 MOVZ/MOVK chains and 253
        # literals in the RAM band at the vendored commit.  The final
        # review's own number (24 chains) was not reproducible; the
        # census's validity rests on three facts instead: it flags
        # nothing on this image, the same census flags exactly the
        # three C-1 chains on the pre-fix image (the redirect rule
        # removed, test_the_untouched_fork_stash_chains_fail_the_census
        # below), and the chain model is the vendored generator's own
        # materialization form (movz plus movk, the form quality.py
        # mov_x64 emits).  The census must see every constant and flag
        # none.
        img = bytearray(self.base)
        report = apply_mod.apply(img)
        self.assertEqual(report.ram_alias_chains, 309)
        self.assertEqual(report.ram_alias_literals, 253)
        self.assertEqual(report.ram_alias_flagged, 0)
        hits = apply_mod.ram_constants(
            bytes(img), BASE, band=(FORK_STASH, FORK_STASH + 0x10000))
        # One hit per chain (the shift-48 word writes the zero the
        # register already holds) and the unit literal: the vanilla
        # r31 image carries the same four at the same sites.
        self.assertEqual([(h['kind'], h['va'], h['value']) for h in hits],
                         [('chain', site + 8, VANILLA_STASH)
                          for site in CHAIN_SITES]
                         + [('literal', OPENGATE_LITERAL, VANILLA_STASH)])

    def test_write_ranges_equal_the_plan(self):
        img = bytearray(self.base)
        report = apply_mod.apply(img)
        fork = report.edit_write_ranges + report.unit_write_ranges
        # The fork writes (edits and units) are exactly the plan; the
        # reported total adds the revert rows.
        self.assertEqual(apply_mod._merge(fork), report.write_plan_ranges)
        self.assertEqual(report.write_ranges,
                         apply_mod._merge(fork + report.revert_write_ranges))
        self.assertGreater(len(report.edit_write_ranges), 1000)
        self.assertEqual(len(report.unit_write_ranges), 14)
        self.assertEqual(len(report.revert_write_ranges), 360)
        self.assertEqual(report.reverted_windows, 451)
        for ranges in (report.write_ranges,):
            self.assertEqual(ranges, sorted(ranges))
            for (_lo, hi), (next_lo, _next_hi) in zip(ranges, ranges[1:]):
                self.assertLessEqual(hi, next_lo)

    def test_stash_word_hole_is_free(self):
        img = bytearray(self.base)
        apply_mod.apply(img)
        at = (VANILLA_STASH - apply_mod.q3_alias()) - BASE
        self.assertEqual(img[at:at + 8], bytes(8))
        # The fork's hole is free at Stage 0, which is why no pre-image
        # check ever saw the conflict: Stage 3 fills the page with
        # 3,069 bytes of cjk_ext_1 font data (the vanilla reference
        # image shows the final state).
        page = img[0x40950000 - BASE:0x40951000 - BASE]
        self.assertEqual(sum(1 for b in page if b), 0)
        final = (TESTS.parents[5] / 'out-p0-b' / 'main.main').read_bytes()
        page = final[0x40950000 - BASE:0x40951000 - BASE]
        self.assertEqual(sum(1 for b in page if b), 3069)
        # The vanilla stash hole stays a hole to the end of the build.
        hole = final[0x40952000 - BASE:0x40952008 - BASE]
        self.assertEqual(hole, bytes(8))


if __name__ == '__main__':
    unittest.main()
