"""P3 contract re-run: contract_runner.py.

The runner re-runs the vendored z8patch/contract.py verify_contract() on
the integrated MAIN image.  verify_contract() is one function whose facts
are literals (the shutter-sound cave 0x40981000, the sp-af entry
0x401A0040, the area tables 0x40B80000, the movie output slot 0x18D800,
...), so the runner compiles a parameterized copy of it in memory: every
literal the integration moves is replaced by a pinned substitution whose
original text and occurrence count are asserted, and the vendored file on
disk stays untouched (vendor.lock.json keeps verifying).

Two proofs frame that mechanism:

  * identity: under the fork's own layout parameters the parameterized
    function passes the fork's own six-group image exactly like the
    unpatched vendored function and returns the same result;
  * bite: under the relocated parameters the same fork image fails at a
    relocation-dependent fact.

The integrated-image cases use the pipeline output directory
(NFP_AIO_BUILD_DIR, default <worktree>/out-aio-f1) and skip when absent.
"""
import hashlib
import inspect
import json
import os
import struct
import subprocess
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
AIO = TESTS.parent
if str(AIO) not in sys.path:
    sys.path.insert(0, str(AIO))

import bundle  # noqa: E402  (module under test, one directory up)
bundle.ensure_vendor()

import contract_runner as runner  # noqa: E402  (module under test)

from z8patch import contract as vendored  # noqa: E402  (the vendored original)

WORKTREE_ROOT = TESTS.parents[5]
BASE = bundle.BASE
SIX = [f for f in ('video-recording', 'log-colour', 'still-photo-tools',
                   'raw-precapture', 'custom-shutter-sound', 'sp-af')]
FENESTRA_KEPT = (0x40D60EC8, 0x40618B84, 0x40618BE0)


def _stock_package() -> Path | None:
    override = os.environ.get('NFP_AIO_STOCK_FW')
    candidates = [override, WORKTREE_ROOT / 'refs/NikonFirmwarePatch/firmware/Z_8_0311.bin']
    try:
        common = subprocess.run(
            ['git', '-C', str(WORKTREE_ROOT), 'rev-parse',
             '--path-format=absolute', '--git-common-dir'],
            capture_output=True, text=True, check=True).stdout.strip()
        for parent in Path(common).parents:
            if (parent / 'refs/NikonFirmwarePatch').is_dir():
                candidates.append(parent / 'refs/NikonFirmwarePatch/firmware/Z_8_0311.bin')
                break
    except (OSError, subprocess.SubprocessError):
        pass
    for candidate in candidates:
        if candidate and Path(candidate).is_file() \
                and Path(candidate).stat().st_size == 99051117:
            return Path(candidate)
    return None


def _word(image, va):
    return struct.unpack_from('<I', image, va - BASE)[0]


def _branch(va, target, link=False):
    delta = target - va
    return (0x94000000 if link else 0x14000000) | ((delta // 4) & 0x3FFFFFF)


def _target(va, word):
    if word >> 26 not in (5, 37):
        return None
    return va + (((word & 0x3FFFFFF) ^ 0x2000000) - 0x2000000) * 4


class SubstitutionTests(unittest.TestCase):
    def test_substitution_table_matches_the_vendored_source(self):
        original = runner.vendored_source()
        text, notes = runner.patched_source()
        self.assertNotEqual(text, original)
        self.assertEqual(len(notes), len(runner.SUBSTITUTIONS))
        # patched_source raises unless every substitution found exactly
        # its pinned occurrence count; the signature is the one other
        # change.
        self.assertEqual(text.count('def verify_contract(old,new,features,P):'), 1)
        self.assertIn('def verify_contract(old,new,features):', original)
        # The vendored file on disk is untouched: its bytes still match
        # the lock.
        lock = json.loads((AIO / 'vendor.lock.json').read_text())
        raw = Path(vendored.__file__).read_bytes()
        self.assertEqual(len(raw), lock['files']['z8patch/contract.py']['bytes'])
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         lock['files']['z8patch/contract.py']['sha256'])

    def test_hook_sites_relocate_and_drop_the_fenestra_kept_sites(self):
        sites = runner.reloc_hook_sites()
        self.assertEqual(len(sites), len(vendored.SPAF_HOOK_SITES) - len(FENESTRA_KEPT))
        delta = runner.relocated(0x401A0000) - 0x401A0000
        kept = {(va, link) for va, link, _ in vendored.SPAF_HOOK_SITES
                if va in FENESTRA_KEPT}
        for va, link, entry in vendored.SPAF_HOOK_SITES:
            if (va, link) in kept:
                continue
            self.assertIn((va, link, entry + delta), sites)
        # The fork entries the three fenestra-kept sites would have named
        # are pass-through stubs of spaf-core: the drop loses no logic.
        stubs = runner.fork_stub_entries()
        self.assertEqual(set(stubs), {'0x40d60ec8', '0x40618b84', '0x40618be0'})
        for va, (entry, relocated) in stubs.items():
            self.assertEqual(relocated, entry + delta)

    def test_relocated_follows_windows_json(self):
        windows = json.loads((AIO / 'windows.json').read_text())
        self.assertEqual(runner.relocated(0x40981000), 0x40A08000)
        self.assertEqual(runner.relocated(0x401A0040), 0x40A311A8)
        self.assertEqual(runner.relocated(0x40B91040), 0x40AF1040)
        self.assertEqual(runner.relocated(0x40B80000), 0x40B16000)
        self.assertEqual(runner.relocated(0x40B84000), 0x40B1A000)
        self.assertEqual(runner.relocated(0x401E4000), 0x40A32000)
        self.assertEqual(runner.relocated(0x401E5D50), 0x40A33D50)
        self.assertEqual(runner.relocated(0x40960000), 0x40960000)   # opengate stays
        self.assertEqual(runner.relocated(0x4032E130), 0x4032E130)   # stock site
        self.assertEqual(runner.relocated(0x40B50000), 0x40B50000)   # outside every window
        self.assertEqual(int(windows['units']['shuttersound']['base'], 16),
                         runner.relocated(0x40981000))


@unittest.skipUnless(_stock_package() is not None, 'stock package fixture missing')
class IdentityTests(unittest.TestCase):
    """The parameterized function is the vendored one under the fork's
    own layout, and the relocated parameters bite on the fork image."""

    @classmethod
    def setUpClass(cls):
        # The recorder must be in place before the vendored features
        # module is imported anywhere in this interpreter: the fork
        # image needs features.build(), and IntegratedTests below then
        # calls bundle.collect(), whose Task 5 guard refuses a features
        # module that was imported ahead of the recorder.
        bundle._install_load_recorder()
        import features
        package = _stock_package().read_bytes()
        cls.stock = bundle.extract_eg(package)[:bundle.MAIN_BYTES]
        eg, _ = features.build(bundle.extract_eg(package), '04.47', 'p0', SIX)
        cls.fork_main = eg[:-2]

    def test_fork_layout_passes_like_the_vendored_function(self):
        expected = vendored.verify_contract(self.stock, self.fork_main, SIX)
        verify = runner.parameterized(runner.fork_layout(),
                                      vendored.SPAF_HOOK_SITES)
        got = verify(self.stock, self.fork_main, SIX)
        self.assertEqual(got, expected)
        self.assertEqual(got['status'], 'PASS')

    def test_relocated_layout_fails_on_the_fork_image(self):
        verify = runner.parameterized(runner.integrated_layout(),
                                      runner.reloc_hook_sites())
        with self.assertRaises(ValueError) as ctx:
            verify(self.stock, self.fork_main, SIX)
        self.assertIn('Composition contract', str(ctx.exception))

    def test_a_stale_substitution_is_refused(self):
        text = runner.vendored_source().replace('cave,tables_at,cave_end=0x40981000',
                                                'cave,tables_at,cave_end=0x00981000')
        with self.assertRaises(ValueError) as ctx:
            runner.apply_substitutions(text)
        self.assertIn('cave,tables_at,cave_end=0x40981000,0x40986000,0x40990000',
                      str(ctx.exception))

    def test_vendored_refuses_a_foreign_contract_module(self):
        """Fix wave 1 (M-8): the provenance guard of vendored() names a
        z8patch.contract cached from another toolkit (the rc2 one the
        host imported earlier), instead of running its facts."""
        import types
        import z8patch
        real = sys.modules['z8patch.contract']
        saved_cache = dict(runner._VENDORED)
        fake = types.ModuleType('z8patch.contract')
        fake.__file__ = '/elsewhere/z8patch/contract.py'
        fake.verify_contract = lambda old, new, features: {'status': 'PASS'}
        try:
            # The shape an earlier toolkit leaves behind: the dotted name
            # in sys.modules and the attribute on the package.
            sys.modules['z8patch.contract'] = fake
            z8patch.contract = fake
            runner._VENDORED.pop('contract', None)
            with self.assertRaises(ValueError) as ctx:
                runner.vendored()
            self.assertIn('foreign z8patch.contract module', str(ctx.exception))
            self.assertIn('/elsewhere/z8patch/contract.py', str(ctx.exception))
            # Nothing was cached from the foreign module.
            self.assertNotIn('contract', runner._VENDORED)
        finally:
            sys.modules['z8patch.contract'] = real
            z8patch.contract = real
            runner._VENDORED.clear()
            runner._VENDORED.update(saved_cache)
        self.assertIs(runner.vendored(), real)

    def test_build_id_site_is_build_py_s_site(self):
        """Fix wave 1 (M-1): bundle.ID_OFF must be the offset build.py
        stamps (parsed from the source by AST), or the restamp lands
        four bytes away from the host's Build ID."""
        geometry = runner.build_id_geometry()
        self.assertEqual(geometry, {'build_id_va': bundle.BUILD_ID_VA,
                                    'base': bundle.BASE,
                                    'id_off': bundle.ID_OFF})
        self.assertEqual(geometry['id_off'], 0x9E060)
        # A build.py whose ID_OFF disagrees with the bundle is refused.
        import tempfile
        source = (runner.HERE.parents[1] / 'build.py').read_text()
        with tempfile.TemporaryDirectory() as tmp:
            broken = Path(tmp) / 'build.py'
            broken.write_text(source.replace(
                'ID_OFF = BUILD_ID_VA - BASE', 'ID_OFF = BUILD_ID_VA - BASE + 4'))
            with self.assertRaises(ValueError) as ctx:
                runner.build_id_geometry(broken)
        self.assertIn('ID_OFF', str(ctx.exception))


def _build_dir() -> Path | None:
    override = os.environ.get('NFP_AIO_BUILD_DIR')
    for candidate in (override, WORKTREE_ROOT / 'out-aio-f1'):
        if candidate and (Path(candidate) / 'main.main').is_file() \
                and (Path(candidate) / 'stage1' / 'stage1-ranges.json').is_file():
            return Path(candidate)
    return None


@unittest.skipUnless(_stock_package() is not None and _build_dir() is not None,
                     'stock package or integrated build directory missing')
class IntegratedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        package = _stock_package().read_bytes()
        cls.stock = bundle.extract_eg(package)[:bundle.MAIN_BYTES]
        cls.build = _build_dir()
        cls.vanilla = WORKTREE_ROOT / 'out-p0-b'
        cls.ctx = runner.load_context(cls.build, cls.vanilla if
                                      (cls.vanilla / 'main.main').is_file() else None)
        cls.main = (cls.build / 'main.main').read_bytes()

    def test_integrated_image_passes(self):
        report = runner.verify(self.main, self.stock, self.ctx)
        self.assertEqual(report['status'], 'PASS')
        self.assertEqual(report['vendored']['status'], 'PASS')
        # 29 relocated core hooks through the vendored loop, the three
        # fenestra-kept sites through the runner's own facts.
        self.assertEqual(report['vendored']['sp-af']['core_hooks'],
                         len(vendored.SPAF_HOOK_SITES) - 3)
        self.assertEqual(len(report['fenestra_kept_sites']), 3)
        self.assertEqual(report['fenestra_overlay_site']['site'], '0x40ea3638')
        self.assertTrue(report['fenestra_overlay_site']['closes_through_live_old_writer'])
        edits = report['fork_edits_present']
        self.assertEqual(edits['overwritten_by_fenestra'], ['0x40ea3638'])
        self.assertEqual(edits['present'] + edits['skipped_by_rule']
                         + edits['replaced_by_units_relocated']
                         + len(edits['overwritten_by_fenestra']), edits['edits'])
        census = report['cross_region_pointers']
        self.assertEqual(census['fenestra_qwords_into_fork_units'], 0)
        self.assertEqual(census['fenestra_regions'], len(census['fenestra_region_names']))
        self.assertEqual(report['guard_a']['units'], len(report['guard_a']['unit_names']))
        self.assertGreaterEqual(report['guard_a']['units'], 7)
        # The Z9 slice: carried code, 30 external BL words re-encoded.
        self.assertEqual(report['z9_slice']['reencoded_bl'], 30)
        self.assertEqual(report['z9_slice']['internal_branches'], 109)
        self.assertEqual(report['vendored']['sp-af']['z9_slice_sha256'],
                         report['z9_slice']['relocated_sha256'])
        self.assertEqual(report['fenestra_readback'],
                         {'stage1_hooks': 82, 'ram_init_patches': 12,
                          'build_id': self.ctx.integration['build_id'].lower()})
        # Fix wave 1: the RAM alias census, the Q3 stash fact and the
        # Build ID pre-image (their own tests pin the details).
        self.assertEqual(report['ram_alias']['flagged'], 0)
        self.assertEqual(report['q3_stash']['value'], '0xa0ff52000')
        self.assertTrue(report['q3_stash']['vanilla_identical'])
        self.assertEqual(report['build_id_preimage']['pre_build_id'],
                         self.ctx.integration['pre_final_build_id'])

    def test_ram_alias_census_passes_on_the_integrated_image(self):
        census = runner.ram_alias_fact(self.main, self.ctx)
        self.assertEqual((census['chains'], census['literals'],
                          census['flagged']), (309, 253, 0))
        self.assertEqual(census['fenestra_regions'], 18)
        self.assertEqual(census['unseeded'], 3)
        self.assertGreater(census['write_ranges'], 1000)

    def test_ram_constant_aliasing_a_fenestra_bank_fails(self):
        # The opengate unit literal back at the fork value: 0xA0FF50000
        # aliases 0x40950000 inside the cjk_ext_1 font window.
        def mutate(image):
            struct.pack_into('<Q', image, 0x409628F0 - BASE, 0xA0FF50000)
        self._fact_fails(runner.ram_alias_fact, mutate, 'cjk_ext_1')

    def test_q3_stash_fact_passes_and_equals_vanilla(self):
        stash = runner.q3_stash_fact(self.main, self.ctx)
        self.assertEqual(stash, {
            'value': '0xa0ff52000', 'chains': 3, 'literals': 1,
            'sites': [['chain', '0x40951408'], ['chain', '0x4095142c'],
                      ['chain', '0x409514c0'], ['literal', '0x409628f0']],
            'image_alias': '0x40952000', 'hole_zero': True,
            'vanilla_identical': True})

    def test_a_second_redirect_rule_keeps_out_of_the_stash_expectation(self):
        """Fix wave 2 (A4): only the redirect rule that rewrites the
        fork stash word names stash materialization sites.  A redirect
        rule for another value names its own sites; the old fact folded
        every redirect rule's sites into the expectation, so a second
        rule would have failed the fact on a correct image."""
        import copy
        ctx = copy.copy(self.ctx)
        ctx.redirect_rules = list(self.ctx.redirect_rules) + [dict(
            kind='redirect', sites=[(0x40A50000, 0x40A50008)],
            values={0x11223344: 0x55667788},
            note='a future second value redirect (test decoy)')]
        self.assertEqual(runner.q3_stash_fact(self.main, ctx),
                         runner.q3_stash_fact(self.main, self.ctx))

    def test_q3_generator_chain_back_at_the_fork_value_fails(self):
        # The C-1 defect reproduced: the first generator chain's movz
        # reset to the fork word.  The whole-image run stops at the
        # fork-edit fact; the stash fact itself names the chain word.
        def mutate(image):
            struct.pack_into('<I', image, 0x40951400 - BASE, 0xD280000A)
        self._fact_fails(runner.q3_stash_fact, mutate, '0x40951408')
        self._fails(mutate, 'fork edit at 0x40951402')

    def test_q3_stash_hole_filled_fails(self):
        def mutate(image):
            image[0x40952000 - BASE] = 1
        self._fact_fails(runner.q3_stash_fact, mutate, '0x40952000')

    def test_build_id_preimage_is_the_pinned_pre_final_id(self):
        pre = runner.build_id_preimage(self.main, self.ctx)
        self.assertEqual(pre, {
            'pre_build_id': self.ctx.integration['pre_final_build_id'],
            'pre_final_main_sha256':
                self.ctx.integration['pre_final_main_sha256']})
        # A chain word changed after apply_final: the pre-image no
        # longer restamps to the pinned pre-final hash.
        def mutate(image):
            image[0x40A08000 - BASE] ^= 0xFF
        # Any changed byte moves the pre-image Build ID first; that
        # pin fails before the hash is compared.
        self._fact_fails(runner.build_id_preimage, mutate,
                         'pre_final_build_id')

    def _fails(self, mutate, needle: str):
        image = bytearray(self.main)
        mutate(image)
        with self.assertRaises(ValueError) as ctx:
            runner.verify(bytes(image), self.stock, self.ctx)
        message = str(ctx.exception)
        self.assertIn(needle, message.lower())

    def test_mutated_shutter_sound_unit_fails(self):
        def mutate(image):
            image[0x40A0C710 - BASE] ^= 0xFF       # inside the relocated unit
        self._fails(mutate, 'custom-shutter-sound filled unit')

    def test_mutated_chain_patch_fails(self):
        def mutate(image):
            struct.pack_into('<I', image, 0x4032E134 - BASE,
                             _branch(0x4032E134, 0x40A311A8 + 4))
        self._fails(mutate, 'sp-af chain patch')

    def test_mutated_core_hook_fails(self):
        def mutate(image):
            struct.pack_into('<I', image, 0x403AF53C - BASE,
                             _branch(0x403AF53C, 0x40A31234 + 8))
        self._fails(mutate, 'sp-af core hook')

    def test_mutated_fenestra_kept_site_fails(self):
        def mutate(image):
            # the fork's pass-through stub would have gone here
            struct.pack_into('<I', image, 0x40D60EC8 - BASE,
                             _branch(0x40D60EC8, runner.relocated(0x401A00CC)))
        self._fails(mutate, '0x40d60ec8')

    def test_mutated_overlay_site_fails(self):
        def mutate(image):
            # the fork word instead of the fenestra wrap: the fork hook
            # would bypass Live Photo pairing
            struct.pack_into('<I', image, 0x40EA3638 - BASE,
                             _branch(0x40EA3638, 0x409F262C, link=True))
        self._fails(mutate, '0x40ea3638')

    def test_broken_live_old_writer_bake_fails(self):
        def mutate(image):
            struct.pack_into('<I', image, 0x401E3DCC - BASE,
                             _branch(0x401E3DCC, 0x406CC134, link=True))
        self._fails(mutate, 'live_old_writer')

    def _fact_fails(self, group, mutate, needle: str):
        """One fact group on a mutated image: the group names its site."""
        image = bytearray(self.main)
        mutate(image)
        takes_stock = len(inspect.signature(group).parameters) == 3
        with self.assertRaises(ValueError) as ctx:
            group(bytes(image), *((self.stock,) if takes_stock else ()), self.ctx)
        self.assertIn(needle, str(ctx.exception).lower())

    def test_mutated_back_jump_fails(self):
        def mutate(image):
            # a back-jump to the stock continuation would close the ring
            # the design section 9 chain order exists to avoid
            struct.pack_into('<I', image, 0x40A0C724 - BASE,
                             _branch(0x40A0C724, 0x4032E134))
        # The relocated unit is byte-pinned, so the whole-image run
        # stops at that pin first; the decoded chain fact names the
        # back-jump itself.
        self._fails(mutate, 'custom-shutter-sound filled unit')
        self._fact_fails(runner.chain_facts, mutate, 'back-jump at 0x40a0c724')

    def test_z9_slice_is_the_carried_code_with_reencoded_calls(self):
        carried = runner.carried_z9_slice()
        moved, facts = runner.relocated_z9_slice()
        self.assertEqual(facts['carried_sha256'], vendored.SPAF_Z9_SLICE_SHA256)
        changed = [offset for offset in range(0, len(carried), 4)
                   if carried[offset:offset + 4] != moved[offset:offset + 4]]
        self.assertEqual(len(changed), 30)
        for offset in changed:
            before = struct.unpack_from('<I', carried, offset)[0]
            after = struct.unpack_from('<I', moved, offset)[0]
            self.assertEqual(before >> 26, 0x25, hex(offset))      # BL
            self.assertEqual(after >> 26, 0x25, hex(offset))
            self.assertEqual(_target(0x401E4500 + offset, before),
                             _target(0x40A32500 + offset, after), hex(offset))
        self.assertIn(0x40DB7650, [_target(0x401E4500 + o,
                                           struct.unpack_from('<I', carried, o)[0])
                                   for o in changed])

        def mutate(image):
            # one call word left in its fork-address encoding
            offset = changed[0]
            image[0x40A32500 - BASE + offset:0x40A32500 - BASE + offset + 4] = \
                carried[offset:offset + 4]
        self._fact_fails(runner.z9_slice_fact, mutate, 'z9 slice at 0x40a32500')

    def test_missing_fork_edit_fails(self):
        # One byte of the h265 menu data, a region no vendored fact reads
        # byte for byte: the runner's own "every fork edit is present"
        # fact names the site.
        va = 0x40A13000
        edit = next(e for e in self.ctx.edits
                    if BASE + e['offset'] <= va < BASE + e['end'])
        index = next(i for i, b in enumerate(edit['new']) if b)
        site = BASE + edit['offset'] + index

        def mutate(image):
            image[site - BASE] ^= 0x5A
        self._fails(mutate, f'fork edit at {site:#x}')

    def test_stale_build_id_fails(self):
        def mutate(image):
            struct.pack_into('<I', image, 0x401FE060 - BASE, 0x01000000)
        self._fails(mutate, 'build id')

    def test_cross_region_pointer_into_fenestra_bank_is_flagged(self):
        with self.assertRaises(ValueError) as ctx:
            runner.census_with_extra_edit(self.ctx, 0x43D9EE68, 0x401EC470 + 0x10)
        self.assertIn('0x43d9ee68', str(ctx.exception))
        self.assertIn('not a registered entry', str(ctx.exception))

    def test_derived_pins_equal_the_committed_block(self):
        """integration.json contract.pins is the --derive output of the
        pinned build: the block re-derives without a difference."""
        derived = runner.derive_pins(self.build)
        committed = json.loads((AIO / 'integration.json').read_text())['contract']['pins']
        self.assertEqual(derived, committed)
        self.assertEqual(set(derived['fenestra_kept_sites']),
                         {'0x40d60ec8', '0x40618b84', '0x40618be0'})
        self.assertEqual(derived['fenestra_overlay_site']['fork_target'], '0x409f262c')
        kept = derived['fenestra_kept_sites']
        self.assertIn('spaf_system_dispatch', kept['0x40d60ec8']['fork_stub'])
        self.assertIn('spaf_ui_wait', kept['0x40618b84']['fork_stub'])
        self.assertIn('spaf_ui_poll', kept['0x40618be0']['fork_stub'])


if __name__ == '__main__':
    unittest.main()
