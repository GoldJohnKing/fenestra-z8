"""P3 host hand-off: bundle.host_handoff().

build.py loads this bundle with load_mod('nfp_aio', bundle.py) inside an
interpreter that imported the rc2 NFP toolkit earlier in the same process
(build.py build_nfp_rc2_4group: `from features import build`,
`from z8prores.package import Package`; the function pops the toolkit path
again but leaves the modules in sys.modules).  collect() refuses a foreign
"features" by design (Task 5), so the pipeline needs an explicit hand-off
before apply(): host_handoff() puts the vendored tree and the AIO
directory on sys.path and evicts the cached modules that hold a vendored
top-level name but were imported from elsewhere.  It never touches a
module imported from the vendored tree itself, so the second Task 5 guard
(vendored features imported before bundle, recorder bypassed) still fires.

The interpreter-state cases run in fresh subprocesses.  The real-fixture
case (rc2 toolkit zip, stock package, apply-point base) reproduces the
build.py sequence and skips when a fixture is absent.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

TESTS = Path(__file__).resolve().parent
AIO = TESTS.parent
if str(AIO) not in sys.path:
    sys.path.insert(0, str(AIO))

import bundle  # noqa: E402  (module under test, one directory up)

VENDOR = bundle.VENDOR
HERE = bundle.HERE

WORKTREE_ROOT = TESTS.parents[5]

# The rc2 toolkit build.py extracts for its own Stage 0 step 1 (the
# pollution source this hand-off exists for).
ZIPPED = AIO.parents[2] / 'from-stock' / 'third-party' \
    / 'NikonFirmwarePatch-v0.4.0-rc.2-toolkit.zip'
RC2_ROOT = 'NikonFirmwarePatch-v0.4.0-rc.2'
BASE_FIX = WORKTREE_ROOT / 'build' / 'base_stage0_pre_nfp.bin'
BASE_FIX_SHA = '402dea02ab7941b35eb81a9126169f76470d0eb08a40921e8287d63b7767ce24'
FIXTURE_REL = 'refs/NikonFirmwarePatch/firmware/Z_8_0311.bin'
BUNDLE_PY = str(HERE / 'bundle.py')

# The four feature groups build.py's Stage 0 step 1 composes with the rc2
# toolkit (build_nfp_rc2_4group, the four-group return value).
RC2_GROUPS = "['framing', 'video-quality', 'log-colour', 'photo-tools']"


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


# Exactly build.py's loader (research/z8-live/from-stock-v71r7/build.py
# load_mod), so the module under test is loaded the way the pipeline
# loads it.
PRELUDE = f'''
import json, sys
from pathlib import Path
# No sys.path change here: the subprocess starts as bare as build.py's
# interpreter, where neither the AIO directory nor the vendored tree is
# importable until host_handoff() runs.
def load_mod(name, path):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
def under_vendor(module):
    origins = []
    if isinstance(getattr(module, '__file__', None), str):
        origins.append(Path(module.__file__).resolve())
    for entry in getattr(module, '__path__', ()) or ():
        origins.append(Path(entry).resolve())
    return bool(origins) and all(
        origin == Path({str(VENDOR)!r}) or Path({str(VENDOR)!r}) in origin.parents
        for origin in origins)
'''


def _fresh(code: str, *args: str) -> dict:
    """Run `code` in a fresh interpreter and return the JSON object it
    prints on its last stdout line."""
    done = subprocess.run([sys.executable, '-B', '-c', PRELUDE + code, *args],
                          capture_output=True, text=True)
    if done.returncode != 0:
        raise AssertionError(f'subprocess failed ({done.returncode}):\n'
                             f'{done.stderr[-3000:]}')
    return json.loads(done.stdout.strip().splitlines()[-1])


class HandoffTests(unittest.TestCase):
    def test_vendor_namespace_is_the_locked_compose_closure(self):
        namespace = bundle.vendor_namespace()
        lock = json.loads((HERE / 'vendor.lock.json').read_text())
        want = set()
        for rel in lock['files']:
            top = rel.split('/')[0]
            if '/' not in rel and top.endswith('.py'):
                want.add(top[:-3])
            elif f'{top}/__init__.py' in lock['files']:
                want.add(top)
        self.assertEqual(set(namespace), want)
        # The names the rc2 toolkit shares with the vendored tree are in,
        # the resources directory (data, never a package) stays out.
        for name in ('features', 'patch', 'z8patch', 'z8prores', 'z8spaf',
                     'z8shuttersound', 'z8opengate'):
            self.assertIn(name, namespace)
        self.assertNotIn('resources', namespace)
        self.assertEqual(list(namespace), sorted(namespace))

    def test_handoff_is_idempotent(self):
        # Absolute counts are not this test's business: another module
        # may have put the AIO directory on sys.path already
        # (gen_revert.crosscheck inserts it unguarded).  The property is
        # that a hand-off never duplicates an entry and never evicts a
        # vendored module.  ensure_vendor() first, so the measured
        # "before" is a prepared interpreter even when this module runs
        # alone.
        bundle.ensure_vendor()
        before = (sys.path.count(str(VENDOR)), sys.path.count(str(HERE)))
        first = bundle.host_handoff()
        second = bundle.host_handoff()
        after = (sys.path.count(str(VENDOR)), sys.path.count(str(HERE)))
        self.assertEqual(set(first), {'sys_path_added', 'evicted'})
        # The test process imported bundle and its siblings the plain
        # way, so on a prepared interpreter nothing changes at all.
        self.assertEqual(second, {'sys_path_added': [], 'evicted': []})
        self.assertEqual(after, before)
        self.assertEqual(first['evicted'], [])
        # The path order (vendored tree in front of the AIO directory)
        # is the bare-interpreter case below.

    def test_handoff_adds_both_paths_once_in_a_bare_interpreter(self):
        result = _fresh(f'''
before = list(sys.path)
b = load_mod('nfp_aio', {BUNDLE_PY!r})
report = b.host_handoff()
again = b.host_handoff()
print(json.dumps(dict(
    report=report, again=again,
    vendor_count=sys.path.count({str(VENDOR)!r}),
    here_count=sys.path.count({str(HERE)!r}),
    order=[sys.path.index({str(VENDOR)!r}), sys.path.index({str(HERE)!r})],
    added_at_front=before and sys.path[:2] == [{str(VENDOR)!r}, {str(HERE)!r}])))
''')
        self.assertEqual(result['report']['sys_path_added'],
                         [str(VENDOR), str(HERE)])
        self.assertEqual(result['report']['evicted'], [])
        self.assertEqual(result['again'], {'sys_path_added': [], 'evicted': []})
        self.assertEqual((result['vendor_count'], result['here_count']), (1, 1))
        self.assertEqual(result['order'], [0, 1])
        self.assertTrue(result['added_at_front'])

    def test_handoff_evicts_only_foreign_namespace_holders(self):
        result = _fresh(f'''
import types
sys.path.insert(0, {str(VENDOR)!r})     # as ensure_vendor does
import z8patch.compiled                  # genuine vendored module: must survive
sys.path.pop(0)
foreign = {{}}
foreign['features'] = types.ModuleType('features')
foreign['features'].__file__ = '/elsewhere/features.py'
foreign['z8prores.package'] = types.ModuleType('z8prores.package')
foreign['z8prores.package'].__file__ = '/elsewhere/z8prores/package.py'
foreign['z8spaf'] = types.ModuleType('z8spaf')      # namespace package
foreign['z8spaf'].__path__ = ['/elsewhere/z8spaf']
foreign['z8patch'] = types.ModuleType('z8patch')    # parent of a survivor
foreign['z8patch'].__path__ = ['/elsewhere/z8patch']
sys.modules.update(foreign)
sys.modules['unrelated_keep'] = types.ModuleType('unrelated_keep')
b = load_mod('nfp_aio', {BUNDLE_PY!r})
report = b.host_handoff()
names = ('features', 'z8prores.package', 'z8spaf', 'z8patch',
         'z8patch.compiled', 'unrelated_keep')
print(json.dumps(dict(
    report=report,
    survived={{n: n in sys.modules for n in names}},
    survivor_is_vendored=under_vendor(sys.modules['z8patch.compiled']))))
''')
        # sorted(): the report lists the evicted names sorted.
        self.assertEqual(result['report']['evicted'],
                         ['features', 'z8patch', 'z8prores.package', 'z8spaf'])
        self.assertEqual(result['survived'],
                         {'features': False, 'z8prores.package': False,
                          'z8spaf': False, 'z8patch': False,
                          'z8patch.compiled': True, 'unrelated_keep': True})
        self.assertTrue(result['survivor_is_vendored'])

    def test_collect_refuses_a_foreign_features_without_handoff(self):
        """The Task 5 guard is intact: no hand-off, no composition."""
        with self.assertRaises(AssertionError) as ctx:
            _fresh(f'''
import types
fake = types.ModuleType('features'); fake.__file__ = '/elsewhere/features.py'
sys.modules['features'] = fake
b = load_mod('nfp_aio', {BUNDLE_PY!r})
b.collect(b'')
print(json.dumps(dict(leaked=True)))
''')
        self.assertIn('foreign "features" module is already imported',
                      str(ctx.exception))
        self.assertIn('host_handoff', str(ctx.exception))

    def test_collect_refuses_a_foreign_z8patch_module(self):
        """Fix wave 1 (M-8): the provenance guard names the vendored
        z8patch package and its modules, not only features.  A foreign
        z8patch.compiled cached in sys.modules used to fail with the
        recorder message (or to run, when the fake supplied load())."""
        with self.assertRaises(AssertionError) as ctx:
            _fresh(f'''
import types
sys.path.insert(0, {str(VENDOR)!r})
fake = types.ModuleType('z8patch.compiled')
fake.__file__ = '/elsewhere/z8patch/compiled.py'
fake.load = lambda *a, **k: (b'', {{}})
fake.unit_base = lambda name: 0
fake.unit_sources = lambda name: []
fake.unit_asm_sources = lambda: []
sys.modules['z8patch.compiled'] = fake
import features                  # vendored, but it binds the foreign load
sys.path.pop(0)
b = load_mod('nfp_aio', {BUNDLE_PY!r})
b.collect(b'')
print(json.dumps(dict(leaked=True)))
''')
        self.assertIn('foreign "z8patch.compiled" module', str(ctx.exception))
        self.assertIn('/elsewhere/z8patch/compiled.py', str(ctx.exception))
        self.assertIn('host_handoff', str(ctx.exception))

    def test_require_vendored_reads_origins_like_the_handoff(self):
        import types
        bundle.ensure_vendor()
        import z8patch.compiled as vendored
        bundle.require_vendored(vendored, 'z8patch.compiled')    # passes
        foreign = types.ModuleType('z8patch.contract')
        foreign.__file__ = '/elsewhere/z8patch/contract.py'
        with self.assertRaises(RuntimeError) as ctx:
            bundle.require_vendored(foreign, 'z8patch.contract')
        self.assertIn('foreign "z8patch.contract" module', str(ctx.exception))

    def test_fenestra_banks_come_from_build_py(self):
        """Fix wave 1 (I-3): the RAM alias census needs the sixteen
        custom banks of build.py's audit; one AST reader serves apply()
        and contract_runner.py."""
        banks = bundle.fenestra_banks()
        self.assertEqual(len(banks), 16)
        self.assertEqual(banks[0], ('pb_fix37', 0x40196000, 0x4019F020))
        self.assertEqual(banks[-1], ('nfp_v051', 0x40B66000, 0x40B70000))
        self.assertIn(('lut_menu', 0x40981000, 0x40990000), banks)

    def test_guard_still_refuses_vendored_features_imported_early(self):
        """After the hand-off, a vendored features that was imported
        before the bundle (recorder bypassed) still fails collect()."""
        with self.assertRaises(AssertionError) as ctx:
            _fresh(f'''
sys.path.insert(0, {str(VENDOR)!r})
import features
sys.path.pop(0)
b = load_mod('nfp_aio', {BUNDLE_PY!r})
report = b.host_handoff()
assert report['evicted'] == [], report
b.collect(b'')
print(json.dumps(dict(leaked=True)))
''')
        self.assertIn('imported before bundle', str(ctx.exception))


@unittest.skipUnless(ZIPPED.is_file() and BASE_FIX.is_file()
                     and _stock_package() is not None,
                     'rc2 toolkit, apply-point base or stock package missing')
class HostPipelineTests(unittest.TestCase):
    """The build.py sequence: the rc2 toolkit in-process, then the
    bundle through load_mod."""

    def test_apply_after_rc2_pollution_equals_the_clean_run(self):
        import apply as apply_mod
        base = BASE_FIX.read_bytes()
        self.assertEqual(hashlib.sha256(base).hexdigest(), BASE_FIX_SHA)
        clean = apply_mod.apply(bytearray(base))
        with tempfile.TemporaryDirectory() as td:
            with zipfile.ZipFile(ZIPPED) as archive:
                archive.extractall(td)
            rc2 = Path(td) / RC2_ROOT
            result = _fresh(f'''
# build.py build_nfp_rc2_4group, verbatim in effect: the toolkit path
# goes to the front, the two imports and the compose run, the path pops.
rc2 = Path(sys.argv[1])
sys.path.insert(0, str(rc2.resolve()))
try:
    from z8prores.package import Package
    from features import build as nfp_build
    package = Package(Path(sys.argv[2]).read_bytes())
    eg4, _ = nfp_build(package.eg, '04.06', 'p0', {RC2_GROUPS},
                       code_source='prebuilt')
finally:
    if sys.path and sys.path[0] == str(rc2.resolve()):
        sys.path.pop(0)
namespace = set(%r)
polluted = sorted(n for n in sys.modules if n.split('.')[0] in namespace)
nfp_aio = load_mod('nfp_aio', {BUNDLE_PY!r})
handoff = nfp_aio.host_handoff()
report = nfp_aio.apply(bytearray(Path(sys.argv[3]).read_bytes()))
holders = {{n: under_vendor(m) for n, m in sys.modules.items()
            if n.split('.')[0] in namespace}}
print(json.dumps(dict(polluted=polluted, handoff=handoff,
                      sha=report.out_sha256,
                      foreign_left=sorted(n for n, ok in holders.items()
                                          if not ok),
                      held=sorted(holders))))
''' % (tuple(bundle.vendor_namespace()), ),
                           str(rc2), str(_stock_package()), str(BASE_FIX))
        # The rc2 step really polluted every top-level name it shares.
        for name in ('features', 'z8anamorphic', 'z8h265', 'z8log',
                     'z8opengate', 'z8patch', 'z8patch.compiled',
                     'z8precapture', 'z8prores', 'z8prores.package',
                     'z8quality'):
            self.assertIn(name, result['polluted'])
        self.assertEqual(result['handoff']['evicted'], result['polluted'])
        self.assertEqual(result['sha'], clean.out_sha256)
        self.assertEqual(result['foreign_left'], [])
        # apply() re-imported the compose from the vendored tree.
        self.assertIn('z8spaf.patcher', result['held'])
        self.assertIn('z8heif.patcher', result['held'])


if __name__ == '__main__':
    unittest.main()
