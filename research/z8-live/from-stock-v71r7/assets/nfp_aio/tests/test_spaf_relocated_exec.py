"""Fix wave 1 (I-4): the fork's sp-af differential suite on the relocated units.

The fork proves its six sp-af units by differential runs under unicorn
(tests/test_spaf_diff_*.py and tests/test_spaf_toggle_unmocked.py at
the vendored commit 2eba932): the composed v36-lite oracle bytes and
the native compose run under the same initial state, and assert_same
checks that both runs ended the same way with the same visible
effects.  The integrated line places those six units (and the carried
Z9 producer slice) at new addresses, 0x40A31168..0x40A33DB0, with the
address-dependent words rewritten (relocation.py).  The first freeze
proved the rewritten bytes statically (the unit pins, Guard A, the
cross-region pointer census) and executed only spaf_menu_text through
the 0x4032E130 chain.  This module executes the relocated units the
way the fork executes its own: every scenario of the fork's suites,
with the oracle at its original address in one Lab and the frozen
relocated unit (units_relocated/, the bytes apply() places) at its new
base in the other.

The title message id move (2026-12-06, fork commit 2a514d8).  The SP
page title rode message id 0xC41, which is decimal 3137, the first
string id of opengate-nraw.  The oracle bytes still intercept 0xC41;
the relocated unit intercepts 0xCB3 (decimal 3251).  The hit scenarios
are therefore paired ones: the oracle runs with 0xC41 and the relocated
unit with 0xCB3, each side takes its own hit path, and the comparison
pins per side the register that echoes the input.  Two crossed
scenarios feed each side the id of the other and require a miss on
both.  A static test pins the two words of the move against the
oracle.

Port method.  The scenario inputs are the fork's, copied by hand from
its test files (the vendored tree carries the units and the oracle
bytes, not the tests): the synthetic state pages, the stock-function
mocks with their return values, the register sets, the canaries and
the scenario matrices, all with the fork's names.  Three things change.

  * The native side is the frozen relocated unit read from
    units_relocated/ at the base of windows.json, not a fresh
    compile_unit() at the fork's SPECS base; the entries come from
    the windows.json entry table.
  * assert_same becomes assert_same_relocated: the compared fields
    are the fork's (exit, branch target, x0..x18, x30, sp, calls,
    stores), and an address inside the unit is compared as its offset
    from the unit's own base, because the oracle and the relocated
    unit sit at different addresses.  A register that legitimately
    differs is named with a pin for each side (the spaf-core page
    floor of ui_poll and ui_wait; the input echo of the paired title
    scenarios).
  * The contract assertions of the fork (the pinned calls, stores and
    registers per scenario) run on both sides with the unit-internal
    values taken per side.

The suites, in file order: spaf-text (the nine trampolines), spaf-core
(the nine pinned entries), spaf-gate, spaf-dualbox, spaf-arena with the
real Z9 slice, spaf-menu (the page machinery and the toggle flow), and
the toggle under the genuine, unmocked stock settings core.  Two static
tests head them: the relocated sp-af units differ from the fork's
units only in the words the relocation rewrites, and the relocated
spaf-core differs from its oracle only in those words and the two of
the title id move.

Needs unicorn 2.1.4.  The unmocked settings-core class also needs the
stock C3.11 package; it skips when the fixture is absent.
"""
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

WORKTREE_ROOT = TESTS.parents[5]
BASE = bundle.BASE

try:
    bundle.ensure_vendor()
    from z8spaf.diff import Lab, RunResult  # noqa: E402  (the fork's harness)
    LAB_IMPORT_ERROR = None
except ImportError as exc:  # unicorn not installed in this environment
    Lab = None
    LAB_IMPORT_ERROR = exc

WINDOWS = json.loads((AIO / 'windows.json').read_text())
UNITS = WINDOWS['units']
ORACLE = bundle.VENDOR / 'z8spaf' / 'data' / 'oracle'
SLICE_FILE = bundle.VENDOR / 'z8spaf' / 'data' / 'z9-slice.bin'
STACK_TOP = 0x7E001000          # the Lab's sp at every call start
SENTINEL_VA = 0x7E100000        # where a returning function lands

# The oracle blocks at their original addresses.
TAIL = ORACLE / 'tail-region.bin'
TAIL_VA = 0x40F41028            # 9,156 B to 0x40F433EC
ARENA = ORACLE / 'arena-v35.bin'
ARENA_VA = 0x401E4000           # 7,600 B to 0x401E5DB0
CORE = ORACLE / 'core-lite.bin'
CORE_VA = 0x401A0000            # 1,552 B

# The relocated blocks: (oracle span, relocated span); both have the
# same length, so an offset means the same thing on either side.
SPANS = {
    'core': ((CORE_VA, CORE_VA + CORE.stat().st_size),
             (int(UNITS['spaf-core']['base'], 16),
              int(UNITS['spaf-core']['base'], 16) + UNITS['spaf-core']['bytes'])),
    'text': ((0x401A8000, 0x401A8000 + UNITS['spaf-text']['bytes']),
             (int(UNITS['spaf-text']['base'], 16),
              int(UNITS['spaf-text']['base'], 16) + UNITS['spaf-text']['bytes'])),
    'menu': ((0x401AA000, 0x401AA000 + UNITS['spaf-menu']['bytes']),
             (int(UNITS['spaf-menu']['base'], 16),
              int(UNITS['spaf-menu']['base'], 16) + UNITS['spaf-menu']['bytes'])),
    'gate': ((0x401B2000, 0x401B2000 + UNITS['spaf-gate']['bytes']),
             (int(UNITS['spaf-gate']['base'], 16),
              int(UNITS['spaf-gate']['base'], 16) + UNITS['spaf-gate']['bytes'])),
    'block': ((ARENA_VA, ARENA_VA + ARENA.stat().st_size),
              (int(UNITS['spaf-arena']['base'], 16),
               int(UNITS['spaf-arena']['base'], 16) + ARENA.stat().st_size)),
}
FORK_UNITS = bundle.VENDOR / 'resources'
RELOCATED = AIO / 'units_relocated'


def unit(name: str) -> bytes:
    return (RELOCATED / UNITS[name]['file']).read_bytes()


def entry(name: str, symbol: str) -> int:
    return int(UNITS[name]['entries'][symbol], 16)


def skip_without_lab(case):
    if Lab is None:
        return unittest.skip(f'unicorn import failed: {LAB_IMPORT_ERROR}')(case)
    return case


# ----------------------------------------------------- relocated assert_same

def assert_same_relocated(oracle, native, key: str, allow: dict | None = None):
    """The fork's assert_same for two runs at different unit addresses.

    An address inside the oracle block and the corresponding address
    inside the relocated block compare equal as offsets from their own
    base.  allow maps a compared register to (oracle value, native
    value) for a register that legitimately differs with the address
    (spaf-core's 64 KiB page floor); each side must equal its pin.
    """
    oracle_span, native_span = SPANS[key]

    def side(value, native_side):
        if value is None:
            return None
        span = native_span if native_side else oracle_span
        return ('unit', value - span[0]) if span[0] <= value < span[1] \
            else value

    def o(value):
        return side(value, False)

    def n(value):
        return side(value, True)

    assert oracle.exit == native.exit, \
        f'exit differs: {oracle.exit!r} vs {native.exit!r}'
    assert o(oracle.branch_target) == n(native.branch_target), \
        f'branch target differs: {oracle.branch_target:#x} vs ' \
        f'{native.branch_target:#x}'
    for reg in tuple(f'x{n}' for n in range(19)) + ('x30', 'sp'):
        assert reg in oracle.regs and reg in native.regs, \
            f'compared register {reg} is missing from one of the runs'
        if allow and reg in allow:
            assert oracle.regs[reg] == allow[reg][0], \
                f'oracle {reg} differs: {oracle.regs[reg]:#x} != ' \
                f'the pin {allow[reg][0]:#x}'
            assert native.regs[reg] == allow[reg][1], \
                f'native {reg} differs: {native.regs[reg]:#x} != ' \
                f'the pin {allow[reg][1]:#x}'
            continue
        assert o(oracle.regs[reg]) == n(native.regs[reg]), \
            f'{reg} differs: {oracle.regs[reg]:#x} vs {native.regs[reg]:#x}'
    assert [[name, *[o(v) for v in args]] for name, args in oracle.calls] \
        == [[name, *[n(v) for v in args]] for name, args in native.calls], \
        f'calls differ: {oracle.calls!r} vs {native.calls!r}'
    assert [[o(va), width, o(value)] for va, width, value in oracle.stores] \
        == [[n(va), width, n(value)] for va, width, value in native.stores], \
        f'stores differ: {oracle.stores!r} vs {native.stores!r}'


def bl(src: int, dst: int) -> int:
    return 0x94000000 | (((dst - src) // 4) & 0x3FFFFFF)


def b_word(src: int, dst: int) -> int:
    return 0x14000000 | (((dst - src) // 4) & 0x3FFFFFF)


def relocated_slice() -> bytes:
    """The Z9 slice as the integrated image holds it: the carried bytes
    with the 30 external BL words re-encoded (contract_runner)."""
    import contract_runner as runner
    return runner.relocated_z9_slice(WINDOWS)[0]


# ------------------------------------------------------- the static check

class StaticRelocationTests(unittest.TestCase):
    def test_relocated_units_differ_only_in_rewritten_words(self):
        """The relocation's whole effect on the six sp-af units: a word
        may differ from the fork's unit only when it is a B/BL whose
        target kept its meaning (a stock target unchanged, or a target
        that moved with its family) or one of the four pinned spaf-core
        pool words."""
        import relocation
        for name in ('spaf-core', 'spaf-text', 'spaf-menu', 'spaf-gate',
                     'spaf-arena', 'spaf-dualbox'):
            with self.subTest(name):
                fork = (FORK_UNITS / f'{name}.bin').read_bytes()
                moved = unit(name)
                self.assertEqual(len(fork), len(moved))
                record = UNITS[name]
                old_base = int(record['old_base'], 16)
                new_base = int(record['base'], 16)
                segment = relocation.segment_of(old_base)
                delta = new_base - old_base
                changed = []
                for off in range(0, len(fork), 4):
                    before = struct.unpack_from('<I', fork, off)[0]
                    after = struct.unpack_from('<I', moved, off)[0]
                    if before == after:
                        continue
                    if before >> 26 in (0x05, 0x25):
                        target = relocation._btarget(before, old_base + off)
                        moved_target = relocation._btarget(after, new_base + off)
                        expected = target + delta if segment[0] <= target < segment[1] \
                            else target
                        self.assertEqual(moved_target, expected,
                                         f'{name} +{off:#x}: branch target')
                        self.assertEqual(after >> 26, before >> 26)
                        continue
                    self.assertIn(name, ('spaf-core',), f'{name} +{off:#x}')
                    self.assertIn(off, (0xD0, 0xD4, 0xDC, 0xE0),
                                  f'{name} +{off:#x} differs')
                    changed.append(off)
                if name == 'spaf-core':
                    self.assertEqual(changed, [0xD0, 0xD4, 0xDC, 0xE0])

    def test_core_differs_from_the_oracle_in_the_relocation_and_the_id_move(self):
        """The fork's byte-identity gate (compiled unit against the
        oracle core), moved to the relocated unit: the words that
        differ are the four the relocation rewrites (the two MOVZ self
        references and their LDR pool offsets) and the two of the
        title id move, nothing else.  Each id-move word must be
        exactly the move: at +0x4D8 both sides carry a 32-bit cmp w1,
        the oracle with imm12 0xC41 and the relocated unit with imm12
        0xCB3, every field outside imm12 equal; at +0x5CC the words
        are the id values themselves (the data-tail SP message id the
        font index metadata carries)."""
        oracle, native = CORE.read_bytes(), unit('spaf-core')
        self.assertEqual(len(native), len(oracle))
        differing = [off for off in range(0, len(oracle), 4)
                     if oracle[off:off + 4] != native[off:off + 4]]
        self.assertEqual(differing,
                         [0xD0, 0xD4, 0xDC, 0xE0, *ID_MOVE_OFFSETS])
        oracle_word = struct.unpack_from('<I', oracle, CLASSIFY_CMP_OFF)[0]
        native_word = struct.unpack_from('<I', native, CLASSIFY_CMP_OFF)[0]
        for word, imm in ((oracle_word, TITLE_MSG_ORACLE),
                          (native_word, TITLE_MSG_UNIT)):
            # 32-bit cmp (SUBS immediate, 32-bit): bits 31..29 = 011,
            # bits 28..24 = 10001; the source register is w1.
            self.assertEqual((word >> 29) & 0x7, 0x3,
                             'the word at +0x4D8 is not a 32-bit SUBS')
            self.assertEqual((word >> 24) & 0x1F, 0x11,
                             'the word at +0x4D8 is not a SUBS immediate')
            self.assertEqual((word >> 10) & 0xFFF, imm,
                             f'the word at +0x4D8 does not compare {imm:#x}')
            self.assertEqual((word >> 5) & 0x1F, 1,
                             'the word at +0x4D8 does not read w1')
        self.assertEqual(oracle_word & ~(0xFFF << 10),
                         native_word & ~(0xFFF << 10),
                         'the compare at +0x4D8 changed beyond the imm12')
        self.assertEqual(struct.unpack_from('<I', oracle, ID_WORD_OFF)[0],
                         TITLE_MSG_ORACLE,
                         'the oracle data-tail id word is not 0xC41')
        self.assertEqual(struct.unpack_from('<I', native, ID_WORD_OFF)[0],
                         TITLE_MSG_UNIT,
                         'the relocated data-tail id word is not 0xCB3')


# ------------------------------------------------------------ spaf-text
#
# tests/test_spaf_diff_text.py: the nine title-lookup trampolines.

STUB1_EARLY_RETURN = 0x4032DB54  # the hit path: the stock accessor

# The title message id per side (the 2026-12-06 id move).  The oracle
# islands still intercept 0xC41, but 0xC41 is decimal 3137, the first
# opengate-nraw string id, and on a real camera the SP title replaced
# the N-RAW 3:2 image-size page's first row.  The relocated unit
# compares 0xCB3 (decimal 3251, past the highest registered string id
# 3250).  The paired scenarios below feed each side its own id and
# prove the downstream behavior matches.
TITLE_MSG_ORACLE = 0xC41        # the islands' title message
TITLE_MSG_UNIT = 0xCB3          # the relocated unit's title message
SUBSTITUTE_MSG = 0x70F          # the hit rewrite: look the title up as 0x70F
REPLAY_IMM = 0xCD5C             # the replayed site instruction's constant
W1_MISS = 0x100                 # stubs 2..9: a message neither side intercepts
X0_MISS = 0x200                 # stub 1: a group word neither side intercepts
DATA_VA = 0x50000000             # synthetic argument page for stub 1
W1_CANARY = 0x357
TEXT_X2_CANARY = 0x22224444
TEXT_X9_CANARY = 0x36366363
ISLAND_VAS = {1: 0x40F4123C, 2: 0x40F41294, 3: 0x40F412A8, 4: 0x40F412BC,
              5: 0x40F412D0, 6: 0x40F412E4, 7: 0x40F412F8, 8: 0x40F4130C,
              9: 0x40F41320}
from z8spaf.patcher import TRAMPOLINE_SITES  # noqa: E402


@skip_without_lab
class TextTests(unittest.TestCase):
    def run_pair(self, idx, word, w1, x9=None, word_unit=None, w1_unit=None):
        """Run the oracle island and the relocated trampoline.

        word_unit (defaulting to word) and w1_unit (defaulting to w1)
        carry the relocated side's group word and message register:
        the same input for the miss scenarios, each side's own title id
        for the paired hit ones and each side's crossed id for the
        crossed ones."""
        if word_unit is None:
            word_unit = word
        if w1_unit is None:
            w1_unit = w1
        labs = []
        for group_word, code, code_va in (
                (word, TAIL.read_bytes(), TAIL_VA),
                (word_unit, unit('spaf-text'),
                 int(UNITS['spaf-text']['base'], 16))):
            lab = Lab()
            lab.map(code_va, code)
            page = bytearray(0x1000)
            struct.pack_into('<I', page, 0, group_word)
            lab.map(DATA_VA, bytes(page))
            labs.append(lab)

        def call(lab, va, message):
            regs = dict(x0=DATA_VA, w1=message, x2=TEXT_X2_CANARY)
            if x9 is not None:
                regs['x9'] = x9
            return lab.call(va, **regs)

        return (call(labs[0], ISLAND_VAS[idx], w1),
                call(labs[1], entry('spaf-text', f'spaf_tramp_{idx}'), w1_unit))

    def assert_branch_exit(self, result, target):
        self.assertEqual(result.exit, 'branch')
        self.assertEqual(result.branch_target, target)

    def test_stub1_hit_takes_the_stock_accessor_early_return(self):
        # The paired hit: the oracle's group word 0xC41 and the
        # relocated unit's moved 0xCB3 both name the title message, so
        # each side takes its own hit path -- the branch to the stock
        # accessor 0x4032DB54 in front of the site; the replay and its
        # x9 write never run.  x8 holds the loaded group word, so it
        # echoes each side's id (pinned per side); everything
        # downstream must match.
        oracle, native = self.run_pair(1, TITLE_MSG_ORACLE, W1_CANARY,
                                       word_unit=TITLE_MSG_UNIT)
        for result, title in ((oracle, TITLE_MSG_ORACLE),
                              (native, TITLE_MSG_UNIT)):
            self.assert_branch_exit(result, STUB1_EARLY_RETURN)
            self.assertEqual(result.regs['x8'], title)       # the ldr word
            self.assertEqual(result.regs['x9'], 0)           # replay skipped
            self.assertEqual(result.regs['x1'], W1_CANARY)   # w1 passes through
            self.assertEqual(result.stores, [])
            self.assertEqual(result.calls, [])
        assert_same_relocated(oracle, native, 'text',
                              {'x8': (TITLE_MSG_ORACLE, TITLE_MSG_UNIT)})

    def test_stub1_miss_replays_the_site_instruction(self):
        # [x0] names no title message on either side: w8 keeps the
        # loaded word, the island replays mov x9, #0xCD5C and returns
        # to the site continuation.
        oracle, native = self.run_pair(1, X0_MISS, W1_CANARY)
        for result in (oracle, native):
            self.assert_branch_exit(result, TRAMPOLINE_SITES[1] + 4)
            self.assertEqual(result.regs['x8'], X0_MISS)
            self.assertEqual(result.regs['x9'], REPLAY_IMM)
            self.assertEqual(result.regs['x1'], W1_CANARY)
        assert_same_relocated(oracle, native, 'text')

    def test_stub1_w1_hit_with_x0_miss_still_replays(self):
        # The crossed case: each side's own title id rides in w1 but the
        # group word [x0] does not name it.  Stub 1 gates on the group
        # word alone, so this is the miss path -- the replay runs and w1
        # passes through untouched (x1 echoes each side's id).
        oracle, native = self.run_pair(1, X0_MISS, TITLE_MSG_ORACLE,
                                       w1_unit=TITLE_MSG_UNIT)
        for result, title in ((oracle, TITLE_MSG_ORACLE),
                              (native, TITLE_MSG_UNIT)):
            self.assert_branch_exit(result, TRAMPOLINE_SITES[1] + 4)
            self.assertEqual(result.regs['x9'], REPLAY_IMM)
            self.assertEqual(result.regs['x1'], title)
        assert_same_relocated(oracle, native, 'text',
                              {'x1': (TITLE_MSG_ORACLE, TITLE_MSG_UNIT)})

    def test_stub1_crossed_group_word_still_replays(self):
        # The crossed-id case: the unit's 0xCB3 fed to the oracle
        # islands and the islands' 0xC41 fed to the unit.  Neither
        # side intercepts the other's id, so both miss, replay
        # mov x9, #0xCD5C and return to the site continuation.  x8
        # echoes each side's crossed group word.
        oracle, native = self.run_pair(1, TITLE_MSG_UNIT, W1_CANARY,
                                       word_unit=TITLE_MSG_ORACLE)
        for result in (oracle, native):
            self.assert_branch_exit(result, TRAMPOLINE_SITES[1] + 4)
            self.assertEqual(result.regs['x9'], REPLAY_IMM)
            self.assertEqual(result.regs['x1'], W1_CANARY)
            self.assertEqual(result.stores, [])
            self.assertEqual(result.calls, [])
        assert_same_relocated(oracle, native, 'text',
                              {'x8': (TITLE_MSG_UNIT, TITLE_MSG_ORACLE)})

    def test_stubs_2_to_9_hit_rewrite_the_title_message(self):
        # The paired hit: w1 = the islands' 0xC41 on the oracle and the
        # unit's 0xCB3 on the relocated run.  Each side rewrites the
        # message to 0x70F, so x1 is equal on both sides and the full
        # comparison runs without a pin.
        for idx in range(2, 10):
            with self.subTest(idx=idx):
                oracle, native = self.run_pair(idx, X0_MISS,
                                               TITLE_MSG_ORACLE,
                                               x9=TEXT_X9_CANARY,
                                               w1_unit=TITLE_MSG_UNIT)
                for result in (oracle, native):
                    self.assert_branch_exit(result, TRAMPOLINE_SITES[idx] + 4)
                    self.assertEqual(result.regs['x1'], SUBSTITUTE_MSG)
                    self.assertEqual(result.regs['x8'], REPLAY_IMM)
                    self.assertEqual(result.regs['x9'], TEXT_X9_CANARY)
                    self.assertEqual(result.stores, [])
                assert_same_relocated(oracle, native, 'text')

    def test_stubs_2_to_9_miss_pass_the_message_through(self):
        # w1 = 0x100 on both sides: the rewrite is skipped, but the
        # replayed instruction still sets x8 = 0xCD5C (the miss path
        # replays the site instruction; it is not a pure passthrough).
        for idx in range(2, 10):
            with self.subTest(idx=idx):
                oracle, native = self.run_pair(idx, X0_MISS, W1_MISS, x9=TEXT_X9_CANARY)
                for result in (oracle, native):
                    self.assert_branch_exit(result, TRAMPOLINE_SITES[idx] + 4)
                    self.assertEqual(result.regs['x1'], W1_MISS)
                    self.assertEqual(result.regs['x8'], REPLAY_IMM)
                    self.assertEqual(result.regs['x9'], TEXT_X9_CANARY)
                assert_same_relocated(oracle, native, 'text')

    def test_stubs_2_to_9_crossed_message_passes_through(self):
        # The crossed-id case: the unit's 0xCB3 fed to the oracle
        # islands and the islands' 0xC41 fed to the unit.  Neither
        # side intercepts the other's id, so both take the miss path:
        # no rewrite, the replay sets x8 = 0xCD5C, and the crossed
        # message passes through unchanged (x1 echoes it, pinned per
        # side).
        for idx in range(2, 10):
            with self.subTest(idx=idx):
                oracle, native = self.run_pair(idx, X0_MISS,
                                               TITLE_MSG_UNIT,
                                               x9=TEXT_X9_CANARY,
                                               w1_unit=TITLE_MSG_ORACLE)
                for result, message in ((oracle, TITLE_MSG_UNIT),
                                        (native, TITLE_MSG_ORACLE)):
                    self.assert_branch_exit(result, TRAMPOLINE_SITES[idx] + 4)
                    self.assertEqual(result.regs['x1'], message)
                    self.assertEqual(result.regs['x8'], REPLAY_IMM)
                    self.assertEqual(result.regs['x9'], TEXT_X9_CANARY)
                    self.assertEqual(result.stores, [])
                assert_same_relocated(oracle, native, 'text',
                                      {'x1': (TITLE_MSG_UNIT, TITLE_MSG_ORACLE)})


# ------------------------------------------------------------ spaf-core
#
# tests/test_spaf_diff_core.py: the nine pinned entries.

PINNED_ENTRIES = {
    'spaf_menu_page': 0x00, 'spaf_menu_text': 0x40,
    'spaf_menu_navigate': 0xC8, 'spaf_system_dispatch': 0xCC,
    'spaf_ui_poll': 0xD0, 'spaf_ui_wait': 0xDC,
    'spaf_font_enter': 0xE8, 'spaf_font_leave': 0x100,
    'spaf_font_line_metrics': 0x110,
}
NAVIGATE_TARGET = 0x403AF54C
DISPATCH_TARGET = 0x40D60ED8
POLL_TARGET = 0x403D71D4
WAIT_TARGET = 0x403D7350
FONT_LOCK = 0x402E5550
FONT_UNLOCK = 0x402E5564
FONT_MEASURE = 0x4088C620
PROFILE_OFF = 0x578              # the font profile table inside the unit
EMPTY_STRING_OFF = 0x5D4         # the 0xC40 output: the in-unit empty string
TITLE_DEFAULT_VA, TITLE_DEFAULT_LEN = 0x4327AA00, 64
TITLE_LANG8_VA, TITLE_LANG8_LEN = 0x4327AA40, 20

LANG_DIR_VA = 0x4327C5A0
POOL_DIR_VA = 0x439DAF58
GLOBALS_PAGE_VA = 0xA02F2A000
LIMIT_VA = 0xA0281CD5C
LIMIT_PAGE_VA = 0xA0281C000
TEXT_LIMIT = 0x200
PAGE_TABLE_VA = 0xA032B50C8
PAGE_TABLE_PAGE_VA = 0xA032B5000
LANG0_TABLE_VA, LANG8_TABLE_VA = 0x50010000, 0x50012000
LANG0_POOL_VA, LANG8_POOL_VA = 0x50011000, 0x50013000
LANG0_POOL = b'\x11' * 0x10 + b'\x22' * 0x08
LANG8_POOL = b'\x33' * 0x20 + b'\x44' * 0x08
LANG0_TABLE = {0x0: (0x00, 0x10), 0x400: (0x10, 0x18)}
LANG8_TABLE = {0x0: (0x00, 0x20), 0x400: (0x20, 0x28)}
PAGE_GROUP_BASES = (0x50030000, 0x50031000, 0x50032000, 0x50033000,
                    0x50034000, 0, 0x50036000)
OUT_STR_VA = 0x50020000
OUT_LEN_VA = 0x50020008
OUT_PAGE_VA = 0x50020000
FONT_CTX_VA = 0x50050000
METRICS_ENGINE_VA, METRICS_LAYOUT_VA = 0x50060000, 0x50061000
METRICS_DIMS_VA = 0x50062000
X4_CANARY = 0x4444AAAA4444BBBB
X11_CANARY = 0x1111EEEE1111FFFF
X19_CANARY = 0x1907190719071907
X21_CANARY = 0x2107210721072107
X22_CANARY = 0x2207220722072207
X25_CANARY = 0x2507250725072507
TEXT_STR_X20_OFF = 0xB0
TEXT_STR_X19_OFF = 0xB4
CLASSIFY_CMP_OFF = 0x4D8    # the classifier's title compare (cmp w1, imm12)
ID_WORD_OFF = 0x5CC         # the data-tail SP message id word
# The two words of the title id move: the second exemption from byte
# identity with the oracle (the first is the relocation's own rewrites).
ID_MOVE_OFFSETS = (CLASSIFY_CMP_OFF, ID_WORD_OFF)
NOP = 0xD503201F


def lang_table_bytes(entries):
    page = bytearray(0x1000)
    for at, (start, end) in entries.items():
        struct.pack_into('<II', page, at, start, end)
    return bytes(page)


def dir_page():
    page = bytearray(0x1000)
    struct.pack_into('<Q', page, 0xA02F2AC38 - GLOBALS_PAGE_VA, POOL_DIR_VA)
    struct.pack_into('<Q', page, 0xA02F2AC48 - GLOBALS_PAGE_VA, LANG_DIR_VA)
    return bytes(page)


def dir_arrays_page(dir_va, lang0, lang8):
    page = bytearray(0x1000)
    base = dir_va & 0xFFF
    struct.pack_into('<Q', page, base, lang0)
    struct.pack_into('<Q', page, base + 8 * 8, lang8)
    return bytes(page)


@skip_without_lab
class CoreTests(unittest.TestCase):
    """The relocated spaf-core against the v36-lite core oracle."""

    def setUp(self):
        self.oracle = CORE.read_bytes()
        self.native = unit('spaf-core')
        self.new_base = int(UNITS['spaf-core']['base'], 16)
        self.native_entries = {name: entry('spaf-core', name)
                               for name in PINNED_ENTRIES}

    def mount_synthetic(self, lab):
        lab.map(GLOBALS_PAGE_VA, dir_page())
        limit = bytearray(0x1000)
        struct.pack_into('<I', limit, LIMIT_VA - LIMIT_PAGE_VA, TEXT_LIMIT)
        lab.map(LIMIT_PAGE_VA, bytes(limit))
        lab.map(LANG_DIR_VA & ~0xFFF,
                dir_arrays_page(LANG_DIR_VA, LANG0_TABLE_VA, LANG8_TABLE_VA))
        lab.map(POOL_DIR_VA & ~0xFFF,
                dir_arrays_page(POOL_DIR_VA, LANG0_POOL_VA, LANG8_POOL_VA))
        lab.map(LANG0_TABLE_VA, lang_table_bytes(LANG0_TABLE))
        lab.map(LANG8_TABLE_VA, lang_table_bytes(LANG8_TABLE))
        lab.map(LANG0_POOL_VA, LANG0_POOL)
        lab.map(LANG8_POOL_VA, LANG8_POOL)
        page = bytearray(0x1000)
        for group, base in enumerate(PAGE_GROUP_BASES):
            struct.pack_into('<Q', page,
                             PAGE_TABLE_VA - PAGE_TABLE_PAGE_VA + 8 * group,
                             base)
        lab.map(PAGE_TABLE_PAGE_VA, bytes(page))
        lab.map(OUT_PAGE_VA, bytes(0x1000))

    def twin_labs(self, native_code=None):
        labs = []
        for image, base in ((self.oracle, CORE_VA),
                            (self.native if native_code is None else native_code,
                             self.new_base)):
            lab = Lab()
            lab.map(base, image)
            self.mount_synthetic(lab)
            labs.append(lab)
        return labs

    def run_pair(self, name, native_code=None, msg_unit=None, **regs):
        """Run the oracle entry and the relocated entry with one state.

        msg_unit (defaulting to regs['w1']) carries the relocated
        side's message id: identical ids for the miss scenarios, each
        side's own title id for the paired hit ones."""
        oracle_lab, native_lab = self.twin_labs(native_code)
        unit_regs = dict(regs)
        if msg_unit is not None:
            unit_regs['w1'] = msg_unit
        return (oracle_lab.call(CORE_VA + PINNED_ENTRIES[name], **regs),
                native_lab.call(self.native_entries[name], **unit_regs))

    def run_mocked_pair(self, name, mocks, native_code=None, **regs):
        oracle_lab, native_lab = self.twin_labs(native_code)
        for fn_va, mock_name, ret in mocks:
            oracle_lab.mock(fn_va, mock_name, ret=ret)
            native_lab.mock(fn_va, mock_name, ret=ret)
        return (oracle_lab.call(CORE_VA + PINNED_ENTRIES[name], **regs),
                native_lab.call(self.native_entries[name], **regs))

    def assert_return(self, result):
        self.assertEqual(result.exit, 'return')
        self.assertEqual(result.regs['x30'], SENTINEL_VA)
        self.assertEqual(result.regs['sp'], STACK_TOP)

    def assert_branch(self, result, target, frame=0, x30=SENTINEL_VA):
        self.assertEqual(result.exit, 'branch')
        self.assertEqual(result.branch_target, target)
        self.assertEqual(result.regs['x30'], x30)
        self.assertEqual(result.regs['sp'], STACK_TOP - frame)

    def bases(self):
        return CORE_VA, self.new_base

    # -- placement ------------------------------------------------------

    def test_entries_keep_their_pinned_offsets(self):
        # The hook words and the chain patch encode absolute entry
        # addresses: every entry sits at its pinned offset inside the
        # relocated window (windows.json), and the unit is the oracle's
        # size.
        self.assertEqual(len(self.native), len(self.oracle))
        for name, offset in PINNED_ENTRIES.items():
            self.assertEqual(self.native_entries[name], self.new_base + offset,
                             f'{name} moved off its pinned offset')
        # The relocated spaf_menu_page is the delayed hook's target
        # (bundle.CHAIN 0x403DB694) and spaf_menu_text the inner link's.
        import contract_runner as runner
        self.assertEqual(self.native_entries['spaf_menu_page'], 0x40A31168)
        self.assertEqual(
            self.native_entries['spaf_menu_page'],
            int(bundle.CHAIN['0x403DB694']['fork_entry'], 16))
        self.assertEqual(self.native_entries['spaf_menu_text'],
                         runner.relocated(0x401A0040))

    # -- spaf_menu_text -------------------------------------------------

    def expected_text_stores(self, msg, lang, unit_base, title):
        """The two output stores menu_text performs for one cell.

        0xC40 writes the in-unit empty string with length 0 (the
        language is not consulted); the title message named by `title`
        (the oracle's 0xC41 or the relocated unit's 0xCB3) writes the
        page-data title string (64 B, or the 20 B language-8 variant);
        every other id falls through to the stock resolver body -- the
        boundary word clamps the index, so 0x100 reads its own entry
        while 0xC50 (the NFP extended range, past the synthetic limit)
        clamps to string 0.
        """
        if msg == 0xC40:
            return [(OUT_STR_VA, 8, unit_base + EMPTY_STRING_OFF),
                    (OUT_LEN_VA, 4, 0)]
        if msg == title:
            if lang == 8:
                return [(OUT_STR_VA, 8, TITLE_LANG8_VA),
                        (OUT_LEN_VA, 4, TITLE_LANG8_LEN)]
            return [(OUT_STR_VA, 8, TITLE_DEFAULT_VA),
                    (OUT_LEN_VA, 4, TITLE_DEFAULT_LEN)]
        table = LANG0_TABLE if lang == 0 else LANG8_TABLE
        pool = LANG0_POOL_VA if lang == 0 else LANG8_POOL_VA
        index = msg if msg < TEXT_LIMIT else 0
        start, end = table[4 * index]
        return [(OUT_STR_VA, 8, pool + start), (OUT_LEN_VA, 4, end - start)]

    def test_menu_text_matrix(self):
        # The scenario grid, two languages each:
        # - 0xC40 (the subtitle id that never moved) and the miss ids
        #   0x100 (stock range) and 0xC50 (NFP range, clamped) run with
        #   the same id on both sides: hit cells prove the intercept
        #   constant, miss cells prove the stock resolver body (the
        #   boundary word, the two directory loads, the offset pair,
        #   both output stores).
        # - The paired title cell: the oracle runs 0xC41 and the
        #   relocated unit its moved 0xCB3, each side hitting with its
        #   own id; the stores, the hit return in x0 and every register
        #   except the message echo x1 must match (x1 is pinned per
        #   side).
        # - The two crossed cells: 0xC41 fed to both sides (the oracle
        #   hits, the relocated unit must treat it as a miss through
        #   the stock resolver) and 0xCB3 fed to both sides (the
        #   relocated unit hits, the oracle must miss).  Each side is
        #   asserted against its own expected stores, so a side
        #   silently intercepting the other side's id fails here.
        sides = (TITLE_MSG_ORACLE, TITLE_MSG_UNIT)
        for lang in (0, 8):
            for msg in (0xC40, 0x100, 0xC50):
                with self.subTest(lang=lang, msg=msg):
                    oracle, native = self.run_pair(
                        'spaf_menu_text', x0=lang, w1=msg,
                        x2=OUT_STR_VA, x3=OUT_LEN_VA,
                        x4=X4_CANARY, x11=X11_CANARY)
                    for result, title, base in zip((oracle, native), sides,
                                                    self.bases()):
                        self.assert_return(result)
                        self.assertEqual(result.stores,
                                         self.expected_text_stores(msg, lang, base, title))
                        self.assertEqual(result.regs['x4'], X4_CANARY)
                        self.assertEqual(result.regs['x11'], X11_CANARY)
                    if msg == 0xC40:
                        # The classifier's hit return survives in x0.
                        for result in (oracle, native):
                            self.assertEqual(result.regs['x0'], 1)
                    else:
                        # The miss path leaves the string pointer in x9.
                        _, _, string_va = self.expected_text_stores(
                            msg, lang, CORE_VA, TITLE_MSG_ORACLE)[0]
                        for result in (oracle, native):
                            self.assertEqual(result.regs['x9'], string_va)
                    assert_same_relocated(oracle, native, 'core')
            with self.subTest(lang=lang, msg='paired title'):
                oracle, native = self.run_pair(
                    'spaf_menu_text', x0=lang, w1=TITLE_MSG_ORACLE,
                    x2=OUT_STR_VA, x3=OUT_LEN_VA,
                    x4=X4_CANARY, x11=X11_CANARY,
                    msg_unit=TITLE_MSG_UNIT)
                for result, msg, base in zip((oracle, native), sides,
                                              self.bases()):
                    self.assert_return(result)
                    self.assertEqual(result.stores,
                                     self.expected_text_stores(msg, lang, base, msg))
                    # The classifier's hit return survives in x0.
                    self.assertEqual(result.regs['x0'], 1)
                    self.assertEqual(result.regs['x4'], X4_CANARY)
                    self.assertEqual(result.regs['x11'], X11_CANARY)
                assert_same_relocated(oracle, native, 'core',
                                      {'x1': (TITLE_MSG_ORACLE, TITLE_MSG_UNIT)})
            for crossed in (TITLE_MSG_ORACLE, TITLE_MSG_UNIT):
                with self.subTest(lang=lang, msg='crossed', crossed=crossed):
                    oracle, native = self.run_pair(
                        'spaf_menu_text', x0=lang, w1=crossed,
                        x2=OUT_STR_VA, x3=OUT_LEN_VA,
                        x4=X4_CANARY, x11=X11_CANARY)
                    for result, title, base in zip((oracle, native), sides,
                                                    self.bases()):
                        self.assert_return(result)
                        self.assertEqual(
                            result.stores,
                            self.expected_text_stores(crossed, lang, base, title))
                        self.assertEqual(result.regs['x4'], X4_CANARY)
                        self.assertEqual(result.regs['x11'], X11_CANARY)
                        if crossed == title:
                            # The side that owns the crossed id hits:
                            # the classifier's return survives in x0.
                            self.assertEqual(result.regs['x0'], 1)
                        else:
                            # The other side treats the crossed id as a
                            # miss: the stock resolver leaves the string
                            # pointer in x9.
                            _, _, string_va = self.expected_text_stores(
                                crossed, lang, base, title)[0]
                            self.assertEqual(result.regs['x9'], string_va)
                    # The two sides behave differently here by design
                    # (one hits, one misses), so there is no
                    # assert_same_relocated: each side met its own
                    # expectation above.

    # -- spaf_menu_page: the delayed hook's target -----------------------

    def test_menu_page(self):
        cases = (
            (0, 0x21, PAGE_GROUP_BASES[0] + 0x21 * 0x60),
            (2, 0x10005, PAGE_GROUP_BASES[2] + 5 * 0x60),
            (5, 3, 0),
            (7, 3, 0),
        )
        for group, ident, expected in cases:
            with self.subTest(group=group, id=ident):
                oracle, native = self.run_pair(
                    'spaf_menu_page', w0=group, w1=ident,
                    x4=X4_CANARY, x11=X11_CANARY)
                for result in (oracle, native):
                    self.assert_return(result)
                    self.assertEqual(result.regs['x0'], expected)
                    self.assertEqual(result.stores, [])
                    self.assertEqual(result.regs['x4'], X4_CANARY)
                    self.assertEqual(result.regs['x11'], X11_CANARY)
                assert_same_relocated(oracle, native, 'core')

    # -- the branch-through entries -------------------------------------

    def test_menu_navigate(self):
        for event in (0, 0x9E37):
            with self.subTest(event=event):
                oracle, native = self.run_pair(
                    'spaf_menu_navigate', w0=event,
                    x19=X19_CANARY, x21=X21_CANARY, x22=X22_CANARY)
                for result in (oracle, native):
                    self.assert_branch(result, NAVIGATE_TARGET, frame=0x30)
                    self.assertEqual(result.regs['x16'], NAVIGATE_TARGET)
                    self.assertEqual(result.regs['x20'], event)
                    self.assertEqual(result.regs['x0'], event)
                    self.assertEqual(result.regs['x19'], X19_CANARY)
                    self.assertEqual(result.regs['x21'], X21_CANARY)
                    self.assertEqual(result.regs['x22'], X22_CANARY)
                    self.assertEqual(result.stores, [])
                assert_same_relocated(oracle, native, 'core')

    def test_system_dispatch(self):
        for message, sync in ((0x50040000, 0), (0x50040008, 1)):
            with self.subTest(message=message, sync=sync):
                oracle, native = self.run_pair(
                    'spaf_system_dispatch', x0=message, w1=sync,
                    x19=X19_CANARY, x25=X25_CANARY)
                for result in (oracle, native):
                    self.assert_branch(result, DISPATCH_TARGET, frame=0x40)
                    self.assertEqual(result.regs['x16'], DISPATCH_TARGET)
                    self.assertEqual(result.regs['x0'], message)
                    self.assertEqual(result.regs['x1'], sync)
                    self.assertEqual(result.regs['x19'], X19_CANARY)
                    self.assertEqual(result.regs['x25'], X25_CANARY)
                    self.assertEqual(result.stores, [])
                assert_same_relocated(oracle, native, 'core')

    def page_floor(self):
        # The MOVZ self reference loads the unit's 64 KiB floor: the
        # oracle's adrp computed 0x401A0000, the relocated unit's movz
        # computes 0x40A30000, and each LDR reads its own pool word.
        return {'x8': (CORE_VA, self.new_base & ~0xFFFF)}

    def test_ui_poll(self):
        for flags in (0, 0x7F3):
            with self.subTest(flags=flags):
                oracle, native = self.run_pair(
                    'spaf_ui_poll', x0=flags,
                    x4=X4_CANARY, x11=X11_CANARY)
                for result in (oracle, native):
                    self.assert_branch(result, POLL_TARGET, frame=0)
                    self.assertEqual(result.regs['x1'], POLL_TARGET)
                    self.assertEqual(result.regs['x0'], flags)
                    self.assertEqual(result.regs['x4'], X4_CANARY)
                    self.assertEqual(result.regs['x11'], X11_CANARY)
                    self.assertEqual(result.stores, [])
                assert_same_relocated(oracle, native, 'core', self.page_floor())

    def test_ui_wait(self):
        for counter in (0x123456, 0):
            with self.subTest(counter=counter):
                oracle, native = self.run_pair(
                    'spaf_ui_wait', x0=counter,
                    x4=X4_CANARY, x11=X11_CANARY)
                for result in (oracle, native):
                    self.assert_branch(result, WAIT_TARGET, frame=0)
                    self.assertEqual(result.regs['x0'], WAIT_TARGET)
                    self.assertEqual(result.regs['x4'], X4_CANARY)
                    self.assertEqual(result.regs['x11'], X11_CANARY)
                    self.assertEqual(result.stores, [])
                assert_same_relocated(oracle, native, 'core', self.page_floor())

    # -- the font observer entries --------------------------------------

    def test_font_enter(self):
        for context in (FONT_CTX_VA, 0):
            with self.subTest(context=context):
                oracle, native = self.run_pair(
                    'spaf_font_enter', x0=context,
                    x4=X4_CANARY, x11=X11_CANARY)
                for result, base in zip((oracle, native), self.bases()):
                    self.assert_branch(result, FONT_LOCK, frame=0x30,
                                       x30=base + 0x154)
                    self.assertEqual(result.regs['x0'], 0)
                    self.assertEqual(result.regs['x1'], base + PROFILE_OFF)
                    self.assertEqual(result.regs['x2'], 0)
                    self.assertEqual(result.regs['x3'], 0)
                    self.assertEqual(result.regs['x8'], FONT_LOCK)
                    self.assertEqual(result.regs['x20'], base + PROFILE_OFF)
                    self.assertEqual(result.regs['x4'], X4_CANARY)
                    self.assertEqual(result.regs['x11'], X11_CANARY)
                    self.assertEqual(result.stores, [])
                assert_same_relocated(oracle, native, 'core')

    def test_font_leave(self):
        for context in (FONT_CTX_VA, 0):
            with self.subTest(context=context):
                oracle, native = self.run_pair(
                    'spaf_font_leave', x0=context,
                    x4=X4_CANARY, x11=X11_CANARY)
                for result in (oracle, native):
                    self.assert_branch(result, FONT_UNLOCK, frame=0)
                    self.assertEqual(result.regs['x0'], FONT_UNLOCK)
                    self.assertEqual(result.regs['x4'], X4_CANARY)
                    self.assertEqual(result.regs['x11'], X11_CANARY)
                    self.assertEqual(result.stores, [])
                assert_same_relocated(oracle, native, 'core')

    def test_font_line_metrics(self):
        for engine, layout, dims in ((METRICS_ENGINE_VA, METRICS_LAYOUT_VA,
                                      METRICS_DIMS_VA),
                                     (0x50063000, 0x50064000, 0x50065000)):
            with self.subTest(engine=engine):
                oracle, native = self.run_pair(
                    'spaf_font_line_metrics', x0=engine, x1=layout, x2=dims,
                    x4=X4_CANARY, x11=X11_CANARY)
                for result, base in zip((oracle, native), self.bases()):
                    self.assert_branch(result, FONT_MEASURE, frame=0x60,
                                       x30=base + 0x29C)
                    self.assertEqual(result.regs['x0'], engine)
                    self.assertEqual(result.regs['x1'], layout)
                    self.assertEqual(result.regs['x2'], dims)
                    self.assertEqual(result.regs['x3'], layout)
                    self.assertEqual(result.regs['x4'], dims)
                    self.assertEqual(result.regs['x23'], base + PROFILE_OFF)
                    self.assertEqual(result.regs['x25'], FONT_MEASURE)
                    self.assertEqual(result.regs['x11'], X11_CANARY)
                    self.assertEqual(result.stores, [])
                assert_same_relocated(oracle, native, 'core')

    # -- the tails past the stock calls (mocked) -------------------------

    def test_font_enter_tail_runs_to_ret(self):
        oracle, native = self.run_mocked_pair(
            'spaf_font_enter', [(FONT_LOCK, 'font_lock', 0)],
            x0=FONT_CTX_VA, x4=X4_CANARY, x11=X11_CANARY)
        for result, base in zip((oracle, native), self.bases()):
            self.assert_return(result)
            self.assertEqual(result.calls,
                             [('font_lock',
                               [0, base + PROFILE_OFF, 0, 0, X4_CANARY, 0, 0, 0])])
            self.assertEqual(result.stores, [])
            self.assertEqual(result.regs['x0'], 0)
        assert_same_relocated(oracle, native, 'core')

    def test_font_line_metrics_tail_runs_to_ret(self):
        for measure_ret in (0, 0x35):
            with self.subTest(measure_ret=measure_ret):
                oracle, native = self.run_mocked_pair(
                    'spaf_font_line_metrics',
                    [(FONT_MEASURE, 'font_measure', measure_ret)],
                    x0=METRICS_ENGINE_VA, x1=METRICS_LAYOUT_VA,
                    x2=METRICS_DIMS_VA, x11=X11_CANARY)
                for result in (oracle, native):
                    self.assert_return(result)
                    self.assertEqual(
                        result.calls,
                        [('font_measure',
                          [METRICS_ENGINE_VA, METRICS_LAYOUT_VA,
                           METRICS_DIMS_VA, METRICS_LAYOUT_VA,
                           METRICS_DIMS_VA, 0, 0, 0])])
                    self.assertEqual(result.stores, [])
                    self.assertEqual(result.regs['x0'], measure_ret)
                assert_same_relocated(oracle, native, 'core')

    # -- the negative controls (a doctored relocated unit must fail) ----

    def doctor_word(self, offset, word, what, id_move=False):
        """Patch one instruction word of the relocated unit.  The word
        must still equal the oracle's there (the layout self-check),
        or the doctor would patch the wrong instruction.  The two words
        of the title id move differ from the oracle by design: a doctor
        there must name id_move and rely on the shape assertions the
        caller made."""
        if id_move:
            self.assertIn(offset, ID_MOVE_OFFSETS,
                          f'an id-move doctor must name one of {ID_MOVE_OFFSETS}')
        else:
            self.assertEqual(self.native[offset:offset + 4],
                             self.oracle[offset:offset + 4],
                             f'layout drift at {offset:#x}: cannot doctor {what}')
        doctored = bytearray(self.native)
        struct.pack_into('<I', doctored, offset, word)
        return bytes(doctored)

    def test_negative_wrong_message_id(self):
        # The classifier's title comparison doctored from the relocated
        # unit's 0xCB3 to 0xC42: the paired hit scenario (the oracle
        # running 0xC41, the relocated unit 0xCB3) now falls through to
        # the stock resolver body on the relocated side, reads the
        # synthetic tables with the clamped index and writes different
        # outputs, so assert_same_relocated must fail.
        word = struct.unpack_from('<I', self.native, CLASSIFY_CMP_OFF)[0]
        self.assertEqual((word >> 10) & 0xFFF, TITLE_MSG_UNIT,
                         f'the pinned word is not the {TITLE_MSG_UNIT:#x} compare')
        doctored = self.doctor_word(
            CLASSIFY_CMP_OFF, (word & ~(0xFFF << 10)) | (0xC42 << 10),
            'the title message compare', id_move=True)
        oracle, broken = self.run_pair(
            'spaf_menu_text', native_code=doctored, x0=0,
            w1=TITLE_MSG_ORACLE, msg_unit=TITLE_MSG_UNIT,
            x2=OUT_STR_VA, x3=OUT_LEN_VA)
        self.assertNotEqual(oracle.stores, broken.stores)
        with self.assertRaises(AssertionError):
            assert_same_relocated(oracle, broken, 'core',
                                  {'x1': (TITLE_MSG_ORACLE, TITLE_MSG_UNIT)})

    def test_negative_wrong_output_pointer(self):
        word = struct.unpack_from('<I', self.native, TEXT_STR_X20_OFF)[0]
        self.assertEqual((word >> 5) & 0x1F, 20)
        doctored = self.doctor_word(
            TEXT_STR_X20_OFF, (word & ~(0x1F << 5)) | (19 << 5),
            'the string output store')
        oracle, broken = self.run_pair(
            'spaf_menu_text', native_code=doctored, x0=0, w1=0x100,
            x2=OUT_STR_VA, x3=OUT_LEN_VA)
        with self.assertRaises(AssertionError):
            assert_same_relocated(oracle, broken, 'core')

    def test_negative_dropped_output_store(self):
        word = struct.unpack_from('<I', self.native, TEXT_STR_X19_OFF)[0]
        self.assertEqual((word >> 5) & 0x1F, 19)
        doctored = self.doctor_word(TEXT_STR_X19_OFF, NOP,
                                    'the length output store')
        oracle, broken = self.run_pair(
            'spaf_menu_text', native_code=doctored, x0=0, w1=0x100,
            x2=OUT_STR_VA, x3=OUT_LEN_VA)
        with self.assertRaises(AssertionError):
            assert_same_relocated(oracle, broken, 'core')

    def test_negative_wrong_pool_load_fails_the_poll_pin(self):
        # The relocation's own word: the pool load behind the MOVZ self
        # reference.  Doctoring its imm12 by one (8 bytes) makes ui_poll
        # read the next pool entry (the wait function): the differential
        # fails.
        word = struct.unpack_from('<I', self.native, 0xD4)[0]
        self.assertEqual((word >> 10) & 0xFFF, (0x1168 + 0x5E0) // 8)
        doctored = bytearray(self.native)
        struct.pack_into('<I', doctored, 0xD4, word + (1 << 10))
        oracle, native = self.run_pair(
            'spaf_ui_poll', native_code=bytes(doctored), x0=0x7F3,
            x4=X4_CANARY, x11=X11_CANARY)
        self.assertEqual(native.regs['x1'], WAIT_TARGET)
        with self.assertRaises(AssertionError):
            assert_same_relocated(oracle, native, 'core', self.page_floor())


# ------------------------------------------------------------ spaf-gate
#
# tests/test_spaf_diff_gate.py

GATE_VA = 0x40F41100              # the engine gate island: 260 B
GATE_EXIT_VA = 0x40F18DFC         # the gate's branch back into stock code
MASK_BASE = 0xA03D49D04
MASK_PAGE = MASK_BASE & -0x1000
MASK_OFF = MASK_BASE - MASK_PAGE
MAGIC = 0x3146415A
PHOTO_DEFAULT = 0x5F0
VIDEO_DEFAULT = 0x6F0
X20_VA = 0x50000000
X26_VA = 0x50001000
X20_MODE_OFF = 0xAC4
X20_ALT_OFF = 0x424
X26_WORD_OFF = 0xD8
CALLER_FRAME_VA = 0x7E001000
FRAME_WORD_OFF = 0xA4
W10_PASS = 0x99AABBCC
W10_WIDE = 0xAAAA000099AABBCC
GATE_X1_CANARY = 0x11112222
GATE_X2_CANARY = 0x22224444


def gate_sc(w0, w24, photo=0, video=0, frame_word=0, mode=0, x26_word=0,
            x20_alt=0, x10=W10_PASS):
    return dict(w0=w0, w24=w24, photo=photo, video=video,
                frame_word=frame_word, mode=mode, x26_word=x26_word,
                x20_alt=x20_alt, x10=x10)


def gate_bits(sc):
    w0, w24 = sc['w0'], sc['w24']
    if w0 > 0xd:
        return 0
    if w0 == 1:
        return 0x1
    if w0 == 2:
        if w24 != 0:
            return 0
        if sc['frame_word'] == 1:
            mode = sc['x26_word']
        elif sc['frame_word'] == 2:
            clamped = (sc['x20_alt'] - 1) & 0xFFFFFFFF
            mode = clamped if clamped < 4 else sc['mode']
        else:
            mode = sc['mode']
        return 0 if mode > 2 else (2 << mode)
    return {3: 0x10, 4: 0x20, 5: 0 if w24 != 0 else 0x100, 6: 0x400,
            0xb: 0x200 if w24 == 1 else 0, 0xc: 0x40, 0xd: 0x80}.get(w0, 0)


BOUNDARY_SCENARIOS = [
    ('d_photo_default', gate_sc(0xd, 0, PHOTO_DEFAULT, VIDEO_DEFAULT)),
    ('d_video_default', gate_sc(0xd, 1, PHOTO_DEFAULT, VIDEO_DEFAULT)),
    ('above_d_passes_through', gate_sc(0xe, 0, PHOTO_DEFAULT, VIDEO_DEFAULT)),
    ('far_above_d_passes', gate_sc(0x20, 1, 0xFFF, 0xFFF)),
    ('unmatched_0_zero_bits', gate_sc(0, 0, 0xFFF, 0xFFF)),
    ('unmatched_7_zero_bits', gate_sc(7, 1, 0xFFF, 0xFFF)),
    ('unmatched_9_zero_bits', gate_sc(9, 0, 0xFFF, 0xFFF)),
]
CONSTANT_SCENARIOS = [
    ('state_1_hit', gate_sc(1, 0, 0x1, 0)),
    ('state_1_miss', gate_sc(1, 0, 0, 0)),
    ('state_3_hit', gate_sc(3, 0, 0x10, 0)),
    ('state_4_video_hit', gate_sc(4, 1, 0, 0x20)),
    ('state_4_video_miss', gate_sc(4, 1, 0x20, 0)),
    ('state_5_photo_hit', gate_sc(5, 0, 0x100, 0)),
    ('state_5_w24_blocks', gate_sc(5, 2, 0x100, 0x100)),
    ('state_6_hit', gate_sc(6, 0, 0x400, 0)),
    ('state_b_video_hit', gate_sc(0xb, 1, 0, 0x200)),
    ('state_b_w24_0_blocks', gate_sc(0xb, 0, 0x200, 0x200)),
    ('state_b_w24_2_blocks', gate_sc(0xb, 2, 0x200, 0x200)),
    ('state_c_hit', gate_sc(0xc, 0, 0x40, 0)),
    ('all_off_zero_masks', gate_sc(0xd, 0, 0, 0)),
    ('all_off_zero_masks_video', gate_sc(1, 1, 0, 0)),
]
DYNAMIC_SCENARIOS = [
    ('w2_mode_0_hit', gate_sc(2, 0, 0x2, 0, frame_word=0, mode=0)),
    ('w2_mode_1_hit', gate_sc(2, 0, 0x4, 0, frame_word=0, mode=1)),
    ('w2_mode_2_hit', gate_sc(2, 0, 0x8, 0, frame_word=0, mode=2)),
    ('w2_mode_1_miss', gate_sc(2, 0, 0, 0, frame_word=0, mode=1)),
    ('w2_mode_3_over_clamp', gate_sc(2, 0, 0xF, 0, frame_word=0, mode=3)),
    ('w2_w24_blocks', gate_sc(2, 1, 0xF, 0xF, frame_word=0, mode=0)),
    ('w2_sp1_reads_x26', gate_sc(2, 0, 0x4, 0, frame_word=1, mode=0, x26_word=1)),
    ('w2_sp1_x26_over_clamp',
     gate_sc(2, 0, 0xF, 0, frame_word=1, mode=0, x26_word=3)),
    ('w2_sp2_csel_clamps', gate_sc(2, 0, 0x8, 0, frame_word=2, mode=0, x20_alt=3)),
    ('w2_sp2_csel_zero', gate_sc(2, 0, 0x2, 0, frame_word=2, mode=1, x20_alt=1)),
    ('w2_sp2_csel_keeps_mode',
     gate_sc(2, 0, 0x2, 0, frame_word=2, mode=0, x20_alt=0x10)),
    ('w2_sp2_sub_wraparound',
     gate_sc(2, 0, 0x4, 0, frame_word=2, mode=1, x20_alt=0)),
    ('w2_sp5_keeps_mode', gate_sc(2, 0, 0x2, 0, frame_word=5, mode=0)),
    ('w2_sp3_keeps_mode', gate_sc(2, 0, 0x2, 0, frame_word=3, mode=0)),
]
EDGE_SCENARIOS = [
    ('state_1_w24_2', gate_sc(1, 2, 0, 0x1)),
    ('w24_top_bit', gate_sc(0xd, 0x80000000, 0, 0x80)),
    ('w2_mode_80000001', gate_sc(2, 0, 0xF, 0, frame_word=0, mode=0x80000001)),
    ('x10_nonzero_upper_half', gate_sc(1, 0, 0x1, 0, x10=W10_WIDE)),
]


@skip_without_lab
class GateTests(unittest.TestCase):
    def setUp(self):
        self.native = unit('spaf-gate')
        self.base = entry('spaf-gate', 'spaf_gate')

    def map_state(self, lab, sc, marker, photo, video):
        mask = bytearray(0x1000)
        struct.pack_into('<I', mask, MASK_OFF, marker)
        struct.pack_into('<I', mask, MASK_OFF + 4, photo)
        struct.pack_into('<I', mask, MASK_OFF + 8, video)
        lab.map(MASK_PAGE, bytes(mask))
        x20 = bytearray(0x1000)
        struct.pack_into('<I', x20, X20_ALT_OFF, sc['x20_alt'])
        struct.pack_into('<I', x20, X20_MODE_OFF, sc['mode'])
        lab.map(X20_VA, bytes(x20))
        x26 = bytearray(0x1000)
        struct.pack_into('<I', x26, X26_WORD_OFF, sc['x26_word'])
        lab.map(X26_VA, bytes(x26))
        frame = bytearray(0x1000)
        struct.pack_into('<I', frame, FRAME_WORD_OFF, sc['frame_word'])
        lab.map(CALLER_FRAME_VA, bytes(frame))

    def call_regs(self, sc):
        return dict(w0=sc['w0'], w24=sc['w24'], x20=X20_VA, x26=X26_VA,
                    x10=sc['x10'], x1=GATE_X1_CANARY, x2=GATE_X2_CANARY)

    def run_pair(self, sc):
        labs = []
        for code, code_va, call_va in (
                (TAIL.read_bytes(), TAIL_VA, GATE_VA),
                (self.native, self.base, self.base)):
            lab = Lab()
            lab.map(code_va, code)
            self.map_state(lab, sc, MAGIC, sc['photo'], sc['video'])
            labs.append((lab, call_va))
        (oracle_lab, oracle_va), (unit_lab, unit_va) = labs
        regs = self.call_regs(sc)
        return oracle_lab.call(oracle_va, **regs), unit_lab.call(unit_va, **regs)

    def assert_gate_verdict(self, result, sc, mask_pair):
        self.assertEqual(result.exit, 'branch')
        self.assertEqual(result.branch_target, GATE_EXIT_VA)
        bits = gate_bits(sc)
        self.assertEqual(result.regs['x8'], bits)
        mask = mask_pair[0] if sc['w24'] == 0 else mask_pair[1]
        self.assertEqual(result.regs['x11'],
                         (sc['x10'] & 0xFFFFFFFF) if bits & mask else 0)

    def assert_passthrough(self, result, sc):
        self.assertEqual(result.regs['x10'], sc['x10'])
        self.assertEqual(result.regs['x1'], GATE_X1_CANARY)
        self.assertEqual(result.regs['x2'], GATE_X2_CANARY)
        self.assertEqual(result.regs['x20'], X20_VA)
        self.assertEqual(result.regs['x26'], X26_VA)
        self.assertEqual(result.calls, [])

    def run_matrix(self, scenarios):
        for name, sc in scenarios:
            with self.subTest(name=name):
                oracle, native = self.run_pair(sc)
                for result in (oracle, native):
                    self.assert_gate_verdict(
                        result, sc, (sc['photo'], sc['video']))
                    self.assert_passthrough(result, sc)
                    self.assertEqual(result.stores, [])
                assert_same_relocated(oracle, native, 'gate')

    def test_unit_sits_at_the_window_base_and_carries_the_literals(self):
        # The mode-gate patch word branches to the entry: it must sit
        # at the unit base (windows.json), and the mask base and the
        # magic must ride the unit as pool literals.
        self.assertEqual(self.base, int(UNITS['spaf-gate']['base'], 16))
        self.assertIn(struct.pack('<Q', MASK_BASE), self.native)
        self.assertIn(struct.pack('<I', MAGIC), self.native)
        import contract_runner as runner
        self.assertEqual(runner.relocated(0x401B2000), self.base)

    def test_gate_magic_present_boundary_w0(self):
        self.run_matrix(BOUNDARY_SCENARIOS)

    def test_gate_magic_present_constant_state_legs(self):
        self.run_matrix(CONSTANT_SCENARIOS)

    def test_gate_magic_present_dynamic_state_legs(self):
        self.run_matrix(DYNAMIC_SCENARIOS)

    def test_gate_magic_present_edge_inputs(self):
        self.run_matrix(EDGE_SCENARIOS)

    def native_lab(self, sc, marker, photo, video):
        lab = Lab()
        lab.map(self.base, self.native)
        self.map_state(lab, sc, marker, photo, video)
        return lab

    def test_gate_magic_absent_seeds(self):
        # No oracle counterpart: the designed seeding on the relocated
        # unit.  Data before marker, then the gate on the fresh masks;
        # a second entry stores nothing.
        for name, sc in (('photo_side', gate_sc(0xd, 0)),
                         ('video_side', gate_sc(0xb, 1))):
            with self.subTest(name):
                lab = self.native_lab(sc, 0, 0, 0)
                first = lab.call(self.base, **self.call_regs(sc))
                self.assertEqual(first.stores, [
                    (MASK_BASE + 4, 4, PHOTO_DEFAULT),
                    (MASK_BASE + 8, 4, VIDEO_DEFAULT),
                    (MASK_BASE, 4, MAGIC),
                ])
                self.assert_gate_verdict(first, sc, (PHOTO_DEFAULT, VIDEO_DEFAULT))
                self.assert_passthrough(first, sc)
                second = lab.call(self.base, **self.call_regs(sc))
                self.assertEqual(second.stores, [])
                self.assert_gate_verdict(second, sc, (PHOTO_DEFAULT, VIDEO_DEFAULT))
                self.assertEqual(second.regs['x11'], first.regs['x11'])

    def test_gate_interrupted_seed_self_heals(self):
        sc = gate_sc(0xd, 0)
        lab = self.native_lab(sc, 0, PHOTO_DEFAULT, VIDEO_DEFAULT)
        result = lab.call(self.base, **self.call_regs(sc))
        self.assertEqual(result.stores, [
            (MASK_BASE + 4, 4, PHOTO_DEFAULT),
            (MASK_BASE + 8, 4, VIDEO_DEFAULT),
            (MASK_BASE, 4, MAGIC),
        ])
        self.assert_gate_verdict(result, sc, (PHOTO_DEFAULT, VIDEO_DEFAULT))
        self.assertEqual(result.regs['x11'], W10_PASS)

    def test_gate_magic_present_zero_mask(self):
        # The user's all-off choice (marker present, both masks zero)
        # is never re-seeded.
        for name, sc in (('photo_state_d', gate_sc(0xd, 0)),
                         ('video_state_b', gate_sc(0xb, 1)),
                         ('photo_state_1', gate_sc(1, 0)),
                         ('dynamic_state_2', gate_sc(2, 0, frame_word=0, mode=1)),
                         ('unmatched_state_9', gate_sc(9, 0))):
            with self.subTest(name):
                lab = self.native_lab(sc, MAGIC, 0, 0)
                result = lab.call(self.base, **self.call_regs(sc))
                self.assertEqual(result.stores, [])
                self.assert_gate_verdict(result, sc, (0, 0))
                self.assert_passthrough(result, sc)


# ------------------------------------------------------------ spaf-dualbox
#
# tests/test_spaf_diff_dualbox.py

DUALBOX_VA = 0x401E5D50          # arena + 0x1D50
STOCK_RETURN_VA = 0x403852C8
DESC_VA = 0x50000000
DESC_ACTIVE_OFF = 0x48
DESC_BOX_CMD_OFF = 0xA0
DESC_BOX_DATA_OFF = 0xA4
DESC_ACTIVE = 1
DESC_BOX_CMD = 0x11223344
DESC_BOX_DATA = 0x55667788
BOX_PAGE_VA = 0xA03227000
BOX_CMD_VA = 0xA03227884
BOX_DATA_VA = 0xA0322788C
W8_COMBINED = 6
W8_SINGLE_A = 0x11
W8_SINGLE_B = 0x13
DB_X0_CANARY = 0x0A0B0C0D
DB_X9_CANARY = 0x19190001
DB_X10_CANARY = 0x1A1A0002
DB_X11_CANARY = 0x1B1B0003
DUALBOX_FRAME_CANARIES = dict(x9=DB_X9_CANARY, x10=DB_X10_CANARY, x11=DB_X11_CANARY)


@skip_without_lab
class DualboxTests(unittest.TestCase):
    def run_pair(self, w8, active):
        labs = []
        for code, code_va, call_va in (
                (ARENA.read_bytes(), ARENA_VA, DUALBOX_VA),
                (unit('spaf-dualbox'), entry('spaf-dualbox', 'spaf_dualbox'),
                 entry('spaf-dualbox', 'spaf_dualbox'))):
            lab = Lab()
            lab.map(code_va, code)
            descriptor = bytearray(0x1000)
            struct.pack_into('<I', descriptor, DESC_ACTIVE_OFF, active)
            struct.pack_into('<I', descriptor, DESC_BOX_CMD_OFF, DESC_BOX_CMD)
            struct.pack_into('<I', descriptor, DESC_BOX_DATA_OFF, DESC_BOX_DATA)
            lab.map(DESC_VA, bytes(descriptor))
            lab.map(BOX_PAGE_VA, b'\x00' * 0x1000)
            labs.append((lab, call_va))
        regs = dict(w8=w8, x23=DESC_VA, x0=DB_X0_CANARY, **DUALBOX_FRAME_CANARIES)
        return (labs[0][0].call(labs[0][1], **regs),
                labs[1][0].call(labs[1][1], **regs))

    def assert_contract(self, result, w8_after, stores):
        self.assertEqual(result.exit, 'branch')
        self.assertEqual(result.branch_target, STOCK_RETURN_VA)
        self.assertEqual(result.regs['x8'], w8_after)
        self.assertEqual(result.regs['x0'], DB_X0_CANARY)
        for reg, canary in DUALBOX_FRAME_CANARIES.items():
            self.assertEqual(result.regs[reg], canary)
        self.assertEqual(result.stores, stores)
        self.assertEqual(result.calls, [])

    def test_unit_sits_at_its_window_base(self):
        self.assertEqual(entry('spaf-dualbox', 'spaf_dualbox'),
                         int(UNITS['spaf-dualbox']['base'], 16))
        self.assertLessEqual(entry('spaf-dualbox', 'spaf_dualbox')
                             + len(unit('spaf-dualbox')),
                             int(UNITS['spaf-dualbox']['limit'], 16))
        self.assertEqual(len(unit('spaf-dualbox')), 0x60)

    def test_single17_routes_and_mails_the_box(self):
        oracle, native = self.run_pair(W8_SINGLE_A, DESC_ACTIVE)
        for result in (oracle, native):
            self.assert_contract(result, W8_COMBINED, [
                (BOX_CMD_VA, 4, DESC_BOX_CMD), (BOX_DATA_VA, 4, DESC_BOX_DATA)])
        assert_same_relocated(oracle, native, 'block')

    def test_single19_routes_and_mails_the_box(self):
        oracle, native = self.run_pair(W8_SINGLE_B, DESC_ACTIVE)
        for result in (oracle, native):
            self.assert_contract(result, W8_COMBINED, [
                (BOX_CMD_VA, 4, DESC_BOX_CMD), (BOX_DATA_VA, 4, DESC_BOX_DATA)])
        assert_same_relocated(oracle, native, 'block')

    def test_non_single_skips_the_box(self):
        oracle, native = self.run_pair(W8_SINGLE_B, 0)
        for result in (oracle, native):
            self.assert_contract(result, W8_SINGLE_B, [])
        assert_same_relocated(oracle, native, 'block')

    def test_other_state_skips_the_box(self):
        oracle, native = self.run_pair(W8_COMBINED, DESC_ACTIVE)
        for result in (oracle, native):
            self.assert_contract(result, W8_COMBINED, [])
        assert_same_relocated(oracle, native, 'block')


# ------------------------------------------------------------ spaf-arena
#
# tests/test_spaf_diff_shim.py: the producer shim with the real Z9 slice.

SHIM_LEN = 0x39C
SLICE_VA = 0x401E4500
FALLBACK_VA = 0x40E236B0
CTX_VA = 0xA037D68B8
CTX_END = 0xA037D9420
X1_MAGIC = 0xA038FD9B0
W10_SRC = X1_MAGIC - 0x298
W10_REC = 0x50040000
ENGINE_VA = 0xA0382E8F0
CHAIN_ROOT = 0xA034F7998
P1_VA = 0x50020000
P2_VA = 0x50030000
PHOTO_MODE = 1
VIDEO_MODE = 0xC
OUT_VA = 0xA0100000
OUT_HIGH_VA = 0x900000000
FLAG_PAGE = 0xA02920000
MARK_X0, MARK_X1, MARK_X2, MARK_CHAIN = 0x12, 0x13, 0x14, 0x15
SLICE_CALLEES = (
    (0x40DB7650, 'fn_40db7650'), (0x40DFE878, 'fn_40dfe878'),
    (0x40DFE898, 'fn_40dfe898'), (0x40DFE988, 'fn_40dfe988'),
    (0x40DFEA00, 'fn_40dfea00'), (0x40E03740, 'fn_40e03740'),
    (0x40E038E8, 'fn_40e038e8'), (0x40E03DB0, 'fn_40e03db0'),
    (0x40E116E8, 'fn_40e116e8'), (0x40E24E18, 'fn_40e24e18'),
)
LIVE_RET = 0x53000001
STACK_PLANT = 0x7E001000
ENTRY_SP = 0x7E003880
FRAME = 0x870
SPILL_BASE = ENTRY_SP - FRAME
REQ_VA = SPILL_BASE + 0x50
SCRATCH_VA = SPILL_BASE + 0x810
BOX_SLOTS = (0x0, 0x128, 0x240, 0x358, 0x470, 0x588, 0x6A0)
BOX_SOURCES = (0x0, 0x110, 0x210, 0x310, 0x410, 0x510, 0x610)
CTX_RECORD_VA = 0xA037D9414
RECORD_SLOT = 0x7B4
RECORD_LEN = 0xC
SHIM_X19_CANARY = 0x19190001
SHIM_X20_CANARY = 0x20200002
SHIM_X21_CANARY = 0x21210003
SHIM_X22_CANARY = 0x22220004
SHIM_X23_CANARY = 0x23230005
SHIM_X24_CANARY = 0x24240006
SHIM_X25_CANARY = 0x25250007
SHIM_X26_CANARY = 0x26260008
SHIM_FRAME_CANARIES = dict(x19=SHIM_X19_CANARY, x20=SHIM_X20_CANARY, x21=SHIM_X21_CANARY,
                      x22=SHIM_X22_CANARY, x23=SHIM_X23_CANARY, x24=SHIM_X24_CANARY,
                      x25=SHIM_X25_CANARY, x26=SHIM_X26_CANARY)


def ctx_byte(off):
    return (off * 7 + 0x33) & 0xFF


ENGINE_PAGE = ENGINE_VA & -0x1000
ENGINE_PAGE_OFF = ENGINE_VA - ENGINE_PAGE


def engine_page_byte(off):
    return (off * 7 + 0x55) & 0xFF


def engine_byte(off):
    return engine_page_byte(ENGINE_PAGE_OFF + off)


def engine_word(off):
    return int.from_bytes(bytes(engine_byte(off + i) for i in range(4)),
                          'little')


def shim_sc(x0=CTX_VA, x1=X1_MAGIC, x2=OUT_VA, mode=PHOTO_MODE, w10=None,
            ctx='pattern', chain='ok', rets='live'):
    return dict(x0=x0, x1=x1, x2=x2, mode=mode, w10=w10, ctx=ctx,
                chain=chain, rets=rets)


W10_PTR_VALUE = 0x0B0C0D0E
FAILURE_SCENARIOS = [
    ('x0_below_the_window', shim_sc(x0=CTX_VA - 8), MARK_X0, 0xA037D68B8),
    ('x0_at_the_window_end', shim_sc(x0=CTX_END), MARK_X0, 0xA037D9420),
    ('x1_not_the_magic', shim_sc(x1=X1_MAGIC + 4), MARK_X1, X1_MAGIC),
    ('x2_below_the_low_window', shim_sc(x2=0x9FFFF000), MARK_X2, 0xA0000000),
    ('x2_at_the_low_window_end', shim_sc(x2=0xA0600000), MARK_X2, 0xA0600000),
    ('x2_above_the_low_window', shim_sc(x2=0xA1000000), MARK_X2, 0xA0600000),
    ('x2_at_the_high_window_end', shim_sc(x2=0x1000000000), MARK_X2, 0x1000000000),
    ('x2_low_unaligned', shim_sc(x2=OUT_VA + 4), MARK_X2, 0xA0600000),
    ('x2_high_unaligned', shim_sc(x2=OUT_HIGH_VA + 4), MARK_X2, 0x1000000000),
    ('chain_root_null', shim_sc(chain='root_null'), MARK_CHAIN, 0),
    ('chain_root_out_of_window', shim_sc(chain='root_huge'), MARK_CHAIN, 0x1000000000),
    ('chain_mid_null', shim_sc(chain='mid_null'), MARK_CHAIN, 0),
    ('chain_mid_out_of_window', shim_sc(chain='mid_huge'), MARK_CHAIN, 0x1000000000),
    ('chain_mode_word_rejected', shim_sc(chain='mode_wrong'), MARK_CHAIN, P2_VA),
]
SUCCESS_SCENARIOS = [
    ('photo_mode_pattern_context', shim_sc()),
    ('video_mode_pattern_context', shim_sc(mode=VIDEO_MODE)),
    ('w10_pointer_chain', shim_sc(w10=W10_PTR_VALUE)),
    ('zero_context', shim_sc(ctx='zero')),
    ('high_window_output', shim_sc(x2=OUT_HIGH_VA)),
    ('zero_mock_returns', shim_sc(rets='zero')),
]


@skip_without_lab
class ShimTests(unittest.TestCase):
    """The relocated producer shim with the relocated Z9 slice."""

    @classmethod
    def setUpClass(cls):
        cls.code = unit('spaf-arena')
        cls.shim = entry('spaf-arena', 'spaf_shim')
        cls.base = int(UNITS['spaf-arena']['base'], 16)
        # The native image: the unit at +0, zero padding up to the
        # slice's VA, then the relocated slice at that VA (one blob, so
        # the unit's pages and the slice's pages stay disjoint).
        pad = SLICE_VA - (0x401E4000 + len(cls.code))
        assert pad >= 0, 'unit overruns the 0x500 window the slice needs'
        cls.blob = cls.code + bytes(pad) + relocated_slice()

    def mount_state(self, lab, sc):
        ctx = (bytes(CTX_END - CTX_VA) if sc['ctx'] == 'zero'
               else bytes(ctx_byte(i) for i in range(CTX_END - CTX_VA)))
        lab.map(CTX_VA, ctx)
        lab.map(ENGINE_PAGE, bytes(engine_page_byte(i) for i in range(0x1000)))
        magic = bytearray(0x1000)
        if sc['w10'] is not None:
            struct.pack_into('<Q', magic, W10_SRC - (W10_SRC & -0x1000), W10_REC)
        lab.map(W10_SRC & -0x1000, bytes(magic))
        if sc['w10'] is not None:
            rec = bytearray(0x2000)
            struct.pack_into('<I', rec, 0x1214, sc['w10'])
            lab.map(W10_REC, bytes(rec))
        root = bytearray(0x1000)
        p1 = bytearray(0x1000)
        p2 = bytearray(0x1000)
        if sc['chain'] == 'ok':
            struct.pack_into('<Q', root, CHAIN_ROOT - (CHAIN_ROOT & -0x1000), P1_VA)
            struct.pack_into('<Q', p1, 0x9E0, P2_VA)
            struct.pack_into('<I', p2, 0x58, sc['mode'])
        elif sc['chain'] == 'root_huge':
            struct.pack_into('<Q', root, CHAIN_ROOT - (CHAIN_ROOT & -0x1000),
                             0x1000000000)
        elif sc['chain'] == 'mid_null':
            struct.pack_into('<Q', root, CHAIN_ROOT - (CHAIN_ROOT & -0x1000), P1_VA)
        elif sc['chain'] == 'mid_huge':
            struct.pack_into('<Q', root, CHAIN_ROOT - (CHAIN_ROOT & -0x1000), P1_VA)
            struct.pack_into('<Q', p1, 0x9E0, 0x1000000000)
        elif sc['chain'] == 'mode_wrong':
            struct.pack_into('<Q', root, CHAIN_ROOT - (CHAIN_ROOT & -0x1000), P1_VA)
            struct.pack_into('<Q', p1, 0x9E0, P2_VA)
            struct.pack_into('<I', p2, 0x58, 2)
        lab.map(CHAIN_ROOT & -0x1000, bytes(root))
        lab.map(P1_VA, bytes(p1))
        lab.map(P2_VA, bytes(p2))
        lab.map(sc['x2'], bytes(0x2000))
        lab.map(FLAG_PAGE, bytes(0x1000))

    def mount_mocks(self, lab, sc):
        for va, name in SLICE_CALLEES:
            ret = 0 if sc['rets'] == 'zero' else LIVE_RET + (va & 0xFFF)
            lab.mock(va, name, ret)

    def make_lab(self, sc, native):
        lab = Lab()
        if native:
            lab.map(self.base, self.blob)
        else:
            lab.map(ARENA_VA, ARENA.read_bytes())
        self.mount_state(lab, sc)
        self.mount_mocks(lab, sc)
        lab.map(STACK_PLANT, bytes(0x3000))
        return lab

    def run_pair(self, sc):
        labs = [self.make_lab(sc, native) for native in (False, True)]
        regs = dict(x0=sc['x0'], x1=sc['x1'], x2=sc['x2'], sp=ENTRY_SP,
                    **SHIM_FRAME_CANARIES)
        return (labs[0].call(ARENA_VA, **regs), labs[1].call(self.shim, **regs))

    def test_unit_sits_at_the_window_base(self):
        # The arena entry word (0x40DFF688, bl 0x40A32000) names the
        # shim: it must sit at the unit base, and the unit must fit the
        # 0x500 window the carried slice starts at.
        self.assertEqual(self.shim, self.base)
        self.assertLessEqual(self.base + len(self.code), self.base + 0x500)
        self.assertEqual(len(self.code), SHIM_LEN)

    def test_shim_failure_fallback(self):
        for name, sc, marker, x9 in FAILURE_SCENARIOS:
            with self.subTest(name):
                oracle, native = self.run_pair(sc)
                for result in (oracle, native):
                    self.assertEqual(result.exit, 'branch')
                    self.assertEqual(result.branch_target, FALLBACK_VA)
                    self.assertEqual(result.calls, [])
                    self.assertEqual(result.stores, [])
                    self.assertEqual(result.regs['x10'], marker)
                    self.assertEqual(result.regs['x9'], x9)
                    self.assertEqual(result.regs['x15'], ENGINE_VA)
                    self.assertEqual(result.regs['x0'], sc['x0'])
                    self.assertEqual(result.regs['x1'], sc['x1'])
                    self.assertEqual(result.regs['x2'], sc['x2'])
                    self.assertEqual(result.regs['x30'], SENTINEL_VA)
                    self.assertEqual(result.regs['sp'], ENTRY_SP)
                assert_same_relocated(oracle, native, 'block')

    # -- the success path ------------------------------------------------

    def expected_frame_stores(self):
        return [(SPILL_BASE + 8 * i, 8, canary) for i, canary in enumerate(
            (SHIM_X19_CANARY, SHIM_X20_CANARY, SHIM_X21_CANARY, SHIM_X22_CANARY, SHIM_X23_CANARY,
             SHIM_X24_CANARY, SHIM_X25_CANARY, SHIM_X26_CANARY, SENTINEL_VA))]

    def expected_request_build(self, sc, slot, src):
        zero = sc['ctx'] == 'zero'
        return [(REQ_VA + slot + i, 1, 0 if zero else ctx_byte(src + i))
                for i in range(0x100)]

    def expected_record_build(self, sc):
        base = CTX_END - RECORD_LEN - CTX_VA
        return [(REQ_VA + RECORD_SLOT + i, 1,
                 ctx_byte(base + i) if sc['ctx'] == 'pattern' else 0)
                for i in range(RECORD_LEN)]

    def expected_record_writeback(self, sc):
        base = CTX_END - RECORD_LEN - CTX_VA
        return [(CTX_RECORD_VA + i, 1,
                 ctx_byte(base + i) if sc['ctx'] == 'pattern' else 0)
                for i in range(RECORD_LEN)]

    def expected_box_writeback(self, sc):
        stores = []
        for src in BOX_SOURCES:
            stores += [(CTX_VA + src + i, 1,
                        ctx_byte(src + i) if sc['ctx'] == 'pattern' else 0)
                       for i in range(0x100)]
        return stores

    def expected_scratch_save(self, sc):
        w10 = 0 if sc['w10'] is None else sc['w10']
        stores = [(SCRATCH_VA + 0x24, 4, w10)]
        stores += [(SCRATCH_VA + i, 1, engine_byte(i)) for i in range(0x24)]
        stores += [(SCRATCH_VA + 0x28 + 4 * k, 4, engine_word(0x24 + 4 * k))
                   for k in range(4)]
        stores += [(SCRATCH_VA + 0x38 + i, 1, engine_byte(0x38 + i))
                   for i in range(0x20)]
        return stores

    def expected_engine_restore(self):
        stores = [(ENGINE_VA + i, 1, engine_byte(i)) for i in range(0x24)]
        stores += [(ENGINE_VA + 0x24, 4, engine_word(0x24)),
                   (ENGINE_VA + 0x28, 4, None),
                   (ENGINE_VA + 0x2C, 4, None),
                   (ENGINE_VA + 0x30, 4, engine_word(0x30))]
        stores += [(ENGINE_VA + 0x38 + i, 1, engine_byte(0x38 + i))
                   for i in range(0x20)]
        return stores

    def assert_store_records(self, got, expected, what):
        self.assertEqual(len(got), len(expected),
                         f'{what}: store record count differs')
        for record, want in zip(got, expected):
            self.assertEqual(record[0], want[0], f'{what}: store address differs')
            self.assertEqual(record[1], want[1], f'{what}: store width differs')
            if want[2] is not None:
                self.assertEqual(record[2], want[2], f'{what}: store value differs')

    def stores_between(self, result, lo, hi):
        return [s for s in result.stores if lo <= s[0] < hi]

    def assert_success_contract(self, result, sc):
        self.assertEqual(result.exit, 'return')
        self.assertEqual(result.regs['x30'], SENTINEL_VA)
        self.assertEqual(result.regs['sp'], ENTRY_SP)
        self.assertEqual(result.regs['x15'], ENGINE_VA)
        # The slice ran for real: it called two of the ten mocks.
        self.assertEqual([name for name, _ in result.calls],
                         ['fn_40e116e8', 'fn_40dfe988'])
        self.assertEqual(result.regs['x0'], ENGINE_VA + 0x58)
        self.assertEqual(result.regs['x1'], SCRATCH_VA + 0x58)
        self.assertEqual(result.regs['x2'], 0)
        self.assertEqual(
            self.stores_between(result, SPILL_BASE, SPILL_BASE + 0x48),
            self.expected_frame_stores())
        for slot, src in zip(BOX_SLOTS, BOX_SOURCES):
            self.assertEqual(
                self.stores_between(result, REQ_VA + slot, REQ_VA + slot + 0x100),
                self.expected_request_build(sc, slot, src))
        self.assertEqual(
            self.stores_between(result, REQ_VA + RECORD_SLOT,
                                REQ_VA + RECORD_SLOT + RECORD_LEN),
            self.expected_record_build(sc))
        self.assertEqual(
            self.stores_between(result, CTX_RECORD_VA, CTX_RECORD_VA + RECORD_LEN),
            self.expected_record_writeback(sc))
        self.assertEqual(
            self.stores_between(result, CTX_VA, CTX_VA + 0x710),
            self.expected_box_writeback(sc))
        save = self.stores_between(result, SCRATCH_VA, SCRATCH_VA + 0x58)
        self.assertGreaterEqual(len(save), 73)
        self.assert_store_records(save[:73], self.expected_scratch_save(sc),
                                  'the scratch save')
        self.assert_store_records(
            self.stores_between(result, ENGINE_VA, ENGINE_VA + 0x58),
            self.expected_engine_restore(), 'the engine restore')
        for reg, canary in SHIM_FRAME_CANARIES.items():
            self.assertEqual(result.regs[reg], canary)

    def test_shim_success_path(self):
        # The relocated slice runs for real on both sides: its 30
        # external BL words (re-encoded for the new address) reach the
        # same ten stock callees, its own frame spills name the slice
        # at its own address (compared as offsets), and the writeback
        # replays the build.
        for name, sc in SUCCESS_SCENARIOS:
            with self.subTest(name):
                oracle, native = self.run_pair(sc)
                for result in (oracle, native):
                    self.assert_success_contract(result, sc)
                assert_same_relocated(oracle, native, 'block')

    # -- the negative controls on the relocation's own words --------------

    def run_native(self, blob, sc):
        lab = Lab()
        lab.map(self.base, blob)
        self.mount_state(lab, sc)
        self.mount_mocks(lab, sc)
        lab.map(STACK_PLANT, bytes(0x3000))
        return lab.call(self.shim, x0=sc['x0'], x1=sc['x1'], x2=sc['x2'],
                        sp=ENTRY_SP, **SHIM_FRAME_CANARIES)

    def test_negative_a_fallback_tail_in_fork_encoding_fails(self):
        # The relocation re-encoded the shim's four tail branches to the
        # original producer (their site moved, the target stayed).  A
        # fork-encoded word read at the new address branches 0x84E000
        # past the producer: for each of the four words one of the
        # fourteen fallback scenarios ends as a branch to the wrong
        # address, and the clean unit never does.
        fork = (FORK_UNITS / 'spaf-arena.bin').read_bytes()
        tails = [off for off in range(0, len(fork), 4)
                 if fork[off:off + 4] != self.code[off:off + 4]]
        self.assertEqual(tails, [0x35C, 0x368, 0x374, 0x380])
        wrong = FALLBACK_VA + (self.base - ARENA_VA)
        self.assertEqual(wrong, 0x416716B0)
        for off in tails:
            with self.subTest(offset=hex(off)):
                doctored = bytearray(self.blob)
                doctored[off:off + 4] = fork[off:off + 4]
                seen = False
                for _name, sc, _marker, _x9 in FAILURE_SCENARIOS:
                    clean = self.run_native(self.blob, sc)
                    self.assertEqual(clean.branch_target, FALLBACK_VA)
                    result = self.run_native(bytes(doctored), sc)
                    seen |= (result.exit == 'branch'
                             and result.branch_target == wrong)
                self.assertTrue(seen, f'tail at +{off:#x} never executed')

    def test_negative_one_slice_call_word_in_fork_encoding_fails(self):
        # The relocated slice differs from the carried bytes in exactly
        # its 30 external BL words.  Each word that the success path
        # executes, put back to its fork encoding, sends the call to an
        # address 0x84E000 off: the run leaves the Lab instead of
        # returning.  A word off the path changes nothing.
        from unicorn import UC_HOOK_CODE
        carried = SLICE_FILE.read_bytes()
        moved = relocated_slice()
        changed = [off for off in range(0, len(carried), 4)
                   if carried[off:off + 4] != moved[off:off + 4]]
        self.assertEqual(len(changed), 30)
        sc = shim_sc()

        def traced(blob):
            lab = Lab()
            lab.map(self.base, blob)
            self.mount_state(lab, sc)
            self.mount_mocks(lab, sc)
            lab.map(STACK_PLANT, bytes(0x3000))
            executed = set()
            sites = {self.base + 0x500 + off for off in changed}
            lab._uc.hook_add(
                UC_HOOK_CODE, lambda u, a, s, d: executed.add(a)
                if a in sites else None)
            result = lab.call(self.shim, x0=sc['x0'], x1=sc['x1'],
                              x2=sc['x2'], sp=ENTRY_SP, **SHIM_FRAME_CANARIES)
            return result, executed

        clean, executed = traced(self.blob)
        self.assertEqual(clean.exit, 'return')
        self.assertGreaterEqual(len(executed), 2)
        for off in changed:
            with self.subTest(offset=hex(off)):
                doctored = bytearray(self.blob)
                doctored[0x500 + off:0x504 + off] = carried[off:off + 4]
                result, _ = traced(bytes(doctored))
                if self.base + 0x500 + off in executed:
                    self.assertNotEqual(result.exit, 'return',
                                        f'pc stopped at {result.regs["pc"]:#x}')
                else:
                    self.assertEqual(result.exit, 'return')
                    self.assertEqual(result.stores, clean.stores)
                    self.assertEqual(result.calls, clean.calls)


# ------------------------------------------------------------ spaf-menu
#
# tests/test_spaf_diff_menu_page.py and tests/test_spaf_diff_menu_toggle.py.

ENTRY_PHOTO_VA = 0x40F41338
ENTRY_VIDEO_VA = 0x40F41360
CB_RET_VA = 0x40F41388
CB_ONE_VA = 0x40F4138C
FILL_VA = 0x40F41394
WRAP_VA = 0x40F41520
TOGGLE_VA = 0x40F4143C
SAVE_VA = 0x401E43E0             # arena + 0x3E0
REFRESH_VA = 0x40F41210
DISPATCH_VA = 0x403B0048
ROW_BUILD_VA = 0x40511CE8
WRAP_FIRST_VA = 0x40518D90
LOOKUP_VA = 0x4050A6F0
TEXT_VA = 0x403F645C
SET_VA = 0x403F6254
CLEAR_VA = 0x403F17F0
ROW_REFRESH_VA = 0x4050A5F8
ACQUIRE_VA = 0x41014524
RECORD_VA = 0x4101438C
PUSH_VA = 0x41014200
EFFTYPE_CALL_VA = 0x40EC4E08
PHOTO_PAGE_ID = 0x350E
VIDEO_PAGE_ID = 0x3510
CHECKBOX_VA = 0xA032F9C04
CHECKBOX_PAGE = CHECKBOX_VA & -0x1000
TABLES_PAGE = 0x4327A000
PHOTO_CMP_VA = 0x4327A500
PHOTO_BITS_VA = 0x4327A528
VIDEO_CMP_VA = 0x4327A910
VIDEO_BITS_VA = 0x4327A92C
PHOTO_BITS = [1 << i for i in range(10)]
PHOTO_CMP = [0x3250 + i for i in range(10)]
VIDEO_BITS = [1 << (16 + i) for i in range(7)]
VIDEO_CMP = [0x3260 + i for i in range(7)]
PHOTO_COUNT, VIDEO_COUNT = 10, 7
PHOTO_KIND = 0x1AB
VIDEO_KIND = 0x1B1
WRAP_PAGE_KIND = 0x17E
FILL_MSG_ID = 0x25
LOOKUP_MSG_FIRST = 0x33A5
LOOKUP_MSG_SECOND = 0x31F3
TEXT_ROW_ARG = 0x4BAA
CLEAR_ROW_ARG = 0x4BA7
TEXT_MSG_FIRST = 0xD8B
TEXT_MSG_SECOND = 0xD97
SET_STATE_WORD = 0x4000
SET_ARG_FIRST = 0x45
SET_ARG_SECOND = 0x4B
PAGECTX_VA = 0x50001000
PAGE_X0_CANARY = 0x9999ABCD
PAGE_X1_CANARY = 0x11112222
PAGE_X2_CANARY = 0x22224444
PAGE_X3_CANARY = 0x33336666
PAGE_X19_CANARY = 0x44448888
PAGE_X20_CANARY = 0x55559999
PAGE_X21_CANARY = 0x66667777
DISPATCH_RET = 0xD15E0001
ROW_BUILD_RET = 0x5EEC0001
FIRST_RET = 0x5EED0002
LOOKUP_HIT = 0xAAAA0002
TEXT_RET = 0x7E770001
SET_RET = 0x7E770002
CLEAR_RET = 0x7E770003
# The toggle flow.
PHOTO_CARRIER = 0x02001D76
VIDEO_CARRIER = 0x0200054B
CARRIER_PROBE = 0xA03D49D08
TOG_X0_PAGE = 0x50000000
ROWCTX_VA = 0x50001000
PHOTO_ROWSRC = 0x50002000
VIDEO_ROWSRC = 0x50004000
ROW_SIZE = 44
TOG_X1_CANARY = 0x11112222
TOG_X2_CANARY = 0x22224444
CHAIN_EFFTYPE_ARG = STACK_TOP - 0x30 - 0x20 + 0x10
DIRECT_EFFTYPE_ARG = STACK_TOP - 0x20 + 0x10
REFRESH_FRAME_WORD_VA = STACK_TOP
HANDLE = 0xAAAA0001
EFFTYPE_RET = 0x5EED0001


def page_sc(kind, photo=0x5F0, video=0x6F0, x0=PAGECTX_VA, hit=False):
    return dict(kind=kind, photo=photo, video=video, x0=x0, hit=hit)


def fill_taken(sc):
    if sc['x0'] == 0:
        return False
    return sc['kind'] in (PHOTO_KIND, VIDEO_KIND)


def tables_of(sc):
    if sc['kind'] == PHOTO_KIND:
        return PHOTO_COUNT, PHOTO_BITS, PHOTO_CMP, PHOTO_CMP_VA
    return VIDEO_COUNT, VIDEO_BITS, VIDEO_CMP, VIDEO_CMP_VA


ENTRY_PHOTO_SCENARIOS = [
    ('photo_default_masks', page_sc(PHOTO_KIND)),
    ('photo_all_on', page_sc(PHOTO_KIND, photo=0x3FF)),
    ('photo_all_off', page_sc(PHOTO_KIND, photo=0)),
    ('photo_unknown_kind_skips_fill', page_sc(0x199)),
]
ENTRY_VIDEO_SCENARIOS = [
    ('video_partial', page_sc(VIDEO_KIND, video=0x30000)),
    ('video_all_on', page_sc(VIDEO_KIND, video=0x1F0000)),
    ('video_all_off', page_sc(VIDEO_KIND, video=0)),
]
FILL_SCENARIOS = [
    ('photo_default_masks', page_sc(PHOTO_KIND)),
    ('photo_all_on', page_sc(PHOTO_KIND, photo=0x3FF)),
    ('photo_mixed', page_sc(PHOTO_KIND, photo=0x55A)),
    ('photo_all_off', page_sc(PHOTO_KIND, photo=0)),
    ('video_partial', page_sc(VIDEO_KIND, video=0x30000)),
    ('video_all_on', page_sc(VIDEO_KIND, video=0x1F0000)),
    ('photo_off_by_one_kind_1ac', page_sc(0x1AC)),
    ('null_context_skips', page_sc(VIDEO_KIND, x0=0)),
]
WRAP_SCENARIOS = [
    ('page_17e_all_hits', page_sc(WRAP_PAGE_KIND, hit=True)),
    ('page_17e_all_misses', page_sc(WRAP_PAGE_KIND, hit=False)),
    ('wrong_page_1ab_skips_lookups', page_sc(PHOTO_KIND, hit=True)),
    ('off_by_one_page_17f_skips_lookups', page_sc(0x17F, hit=True)),
    ('null_context_skips_all', page_sc(WRAP_PAGE_KIND, x0=0, hit=True)),
]
WRAP_FRAME_SC = page_sc(WRAP_PAGE_KIND, hit=True)


def tog_sc(kind, row, sub=0, photo=0x5F0, video=0x6F0, handle=HANDLE,
           bad_record=False, null_rowctx=False, x0=TOG_X0_PAGE):
    return dict(kind=kind, row=row, sub=sub, photo=photo, video=video,
                handle=handle, bad_record=bad_record,
                null_rowctx=null_rowctx, x0=x0)


def chain_taken(sc):
    if sc['x0'] == 0 or sc['null_rowctx']:
        return False
    if sc['kind'] not in (PHOTO_KIND, VIDEO_KIND):
        return False
    index = sc['row'] + sc['sub']
    if sc['kind'] == PHOTO_KIND and index >= PHOTO_COUNT:
        return False
    if sc['kind'] == VIDEO_KIND and index >= VIDEO_COUNT:
        return False
    return not sc['bad_record']


def new_mask(sc):
    count, bits, _, _ = tables_of(sc)
    old = sc['photo'] if sc['kind'] == PHOTO_KIND else sc['video']
    return old ^ bits[sc['row'] + sc['sub']]


FLIP_SCENARIOS = [
    ('photo_row3_off_to_on', tog_sc(PHOTO_KIND, 3, photo=0x10)),
    ('photo_row3_on_to_off', tog_sc(PHOTO_KIND, 3, photo=0x18)),
    ('photo_row0_first', tog_sc(PHOTO_KIND, 0, photo=0)),
    ('photo_row9_last', tog_sc(PHOTO_KIND, 9, photo=0x7FF)),
    ('photo_sub5_row1_sum6', tog_sc(PHOTO_KIND, 1, sub=5, photo=0x40)),
    ('video_row2_off_to_on', tog_sc(VIDEO_KIND, 2, video=0x30000)),
    ('video_row6_on_to_off', tog_sc(VIDEO_KIND, 6, video=0x7F0000)),
]
CHAIN_SCENARIOS = FLIP_SCENARIOS + [
    ('photo_acquire_zero', tog_sc(PHOTO_KIND, 3, photo=0x10, handle=0)),
    ('video_acquire_zero', tog_sc(VIDEO_KIND, 2, video=0x30000, handle=0)),
    ('skip_null_x0', tog_sc(PHOTO_KIND, 3, x0=0)),
    ('skip_null_row_context', tog_sc(PHOTO_KIND, 3, null_rowctx=True)),
    ('skip_unknown_kind', tog_sc(0x199, 3, sub=2)),
    ('skip_photo_index_10', tog_sc(PHOTO_KIND, 10)),
    ('skip_video_index_7', tog_sc(VIDEO_KIND, 7)),
    ('skip_record_mismatch', tog_sc(PHOTO_KIND, 3, bad_record=True)),
]
SAVE_SCENARIOS = [
    ('photo_state_on', tog_sc(PHOTO_KIND, 3, photo=0x18)),
    ('photo_state_off', tog_sc(PHOTO_KIND, 3, photo=0x10)),
    ('video_state_on', tog_sc(VIDEO_KIND, 2, video=0x70000)),
    ('acquire_zero_skips_record', tog_sc(PHOTO_KIND, 3, photo=0x18, handle=0)),
]


@skip_without_lab
class MenuPageTests(unittest.TestCase):
    """The page machinery of the relocated spaf-menu unit."""

    @classmethod
    def setUpClass(cls):
        cls.native = unit('spaf-menu')
        cls.base = int(UNITS['spaf-menu']['base'], 16)

    def native_entry(self, symbol):
        return entry('spaf-menu', symbol)

    def map_page_state(self, lab, sc):
        ctx = bytearray(0x1000)
        struct.pack_into('<H', ctx, 0x02, sc['kind'])
        lab.map(PAGECTX_VA, bytes(ctx))
        self.map_tables_mask(lab, sc)

    def map_tables_mask(self, lab, sc, marker=False):
        tables = bytearray(0x1000)
        for va, values in ((PHOTO_CMP_VA, PHOTO_CMP),
                           (PHOTO_BITS_VA, PHOTO_BITS),
                           (VIDEO_CMP_VA, VIDEO_CMP),
                           (VIDEO_BITS_VA, VIDEO_BITS)):
            for i, value in enumerate(values):
                struct.pack_into('<I', tables, va - TABLES_PAGE + 4 * i, value)
        lab.map(TABLES_PAGE, bytes(tables))
        mask = bytearray(0x1000)
        if marker:
            struct.pack_into('<I', mask, MASK_OFF, MAGIC)
        struct.pack_into('<I', mask, MASK_OFF + 4, sc['photo'])
        struct.pack_into('<I', mask, MASK_OFF + 8, sc['video'])
        lab.map(MASK_PAGE, bytes(mask))
        lab.map(CHECKBOX_PAGE, bytes(0x1000))

    def mount_wrap_mocks(self, lab, hit):
        for va, name, ret in ((WRAP_FIRST_VA, 'first', FIRST_RET),
                              (LOOKUP_VA, 'lookup', LOOKUP_HIT if hit else 0),
                              (TEXT_VA, 'text', TEXT_RET),
                              (SET_VA, 'set', SET_RET),
                              (CLEAR_VA, 'clear', CLEAR_RET)):
            lab.mock(va, name, ret)

    def make_lab(self, sc, native):
        lab = Lab()
        if native:
            lab.map(self.base, self.native)
        else:
            lab.map(TAIL_VA, TAIL.read_bytes())
        self.map_page_state(lab, sc)
        return lab

    def test_entries_fit_the_window_and_are_the_hooked_ones(self):
        # The page-data pointer fields and the span-31 page-record slot
        # name these six entries: each inside the window, and the
        # refresh wrapper is what the image's 0x44D53A80 slot names.
        import contract_runner as runner
        self.assertLessEqual(self.base + len(self.native),
                             int(UNITS['spaf-menu']['limit'], 16))
        seen = set()
        for symbol in ('spaf_page_entry_photo', 'spaf_page_entry_video',
                       'spaf_cb_ret', 'spaf_cb_one', 'spaf_fill',
                       'spaf_refresh_wrapper', 'spaf_toggle', 'spaf_save',
                       'spaf_efftype_refresh'):
            va = self.native_entry(symbol)
            self.assertEqual(va % 4, 0)
            self.assertTrue(self.base <= va < self.base + len(self.native))
            self.assertNotIn(va, seen)
            seen.add(va)
        self.assertEqual(self.native_entry('spaf_refresh_wrapper'),
                         runner.relocated(0x401AA254))

    # -- the page entries -----------------------------------------------

    def run_entry_pair(self, sc, oracle_va, native_va):
        labs = []
        for native in (False, True):
            lab = self.make_lab(sc, native)
            lab.mock(DISPATCH_VA, 'dispatch', DISPATCH_RET)
            lab.mock(ROW_BUILD_VA, 'row_build', ROW_BUILD_RET)
            lab.map(STACK_TOP, bytes(0x1000))
            labs.append(lab)
        regs = dict(x0=sc['x0'], sp=STACK_TOP + 0x10, x19=PAGE_X19_CANARY,
                    x1=PAGE_X1_CANARY, x2=PAGE_X2_CANARY, x3=PAGE_X3_CANARY)
        return (labs[0].call(oracle_va, **regs),
                labs[1].call(native_va, **regs))

    def expected_entry_calls(self, sc, page_id):
        calls = [('dispatch', [sc['x0'], page_id, PAGE_X2_CANARY, PAGE_X3_CANARY,
                               0, 0, 0, 0])]
        if fill_taken(sc):
            count, _, _, cmp_va = tables_of(sc)
            calls.append(('row_build', [sc['x0'], FILL_MSG_ID, count,
                                        cmp_va, 0, 0, 0, 0]))
        return calls

    def expected_entry_stores(self, sc):
        stores = [(STACK_TOP, 8, PAGE_X19_CANARY),
                  (STACK_TOP + 8, 8, SENTINEL_VA)]
        if fill_taken(sc):
            count, bits, _, _ = tables_of(sc)
            mask = sc['photo'] if sc['kind'] == PHOTO_KIND else sc['video']
            for i in range(count):
                stores.append((CHECKBOX_VA + 4 * i, 4,
                               1 if mask & bits[i] else 0))
        return stores

    def assert_entry_contract(self, result, sc, page_id):
        self.assertEqual(result.calls, self.expected_entry_calls(sc, page_id))
        self.assertEqual(result.stores, self.expected_entry_stores(sc))
        self.assertEqual(result.exit, 'return')
        self.assertEqual(result.regs['x30'], SENTINEL_VA)
        self.assertEqual(result.regs['sp'], STACK_TOP + 0x10)
        self.assertEqual(result.regs['x19'], PAGE_X19_CANARY)
        self.assertEqual(result.regs['x8'], sc['kind'])
        self.assertEqual(result.regs['x16'],
                         ROW_BUILD_VA if fill_taken(sc) else DISPATCH_VA)
        if fill_taken(sc):
            count, _, _, cmp_va = tables_of(sc)
            self.assertEqual(result.regs['x0'], ROW_BUILD_RET)
            self.assertEqual(result.regs['x1'], FILL_MSG_ID)
            self.assertEqual(result.regs['x2'], count)
            self.assertEqual(result.regs['x3'], cmp_va)
            self.assertEqual(result.regs['x9'], CHECKBOX_VA + 4 * count)
        else:
            self.assertEqual(result.regs['x0'], sc['x0'])
            self.assertEqual(result.regs['x1'], page_id)
            self.assertEqual(result.regs['x2'], PAGE_X2_CANARY)
            self.assertEqual(result.regs['x3'], PAGE_X3_CANARY)
            self.assertEqual(result.regs['x9'], MASK_BASE)

    def test_page_entry_photo(self):
        for name, sc in ENTRY_PHOTO_SCENARIOS:
            with self.subTest(name):
                oracle, native = self.run_entry_pair(
                    sc, ENTRY_PHOTO_VA, self.native_entry('spaf_page_entry_photo'))
                for result in (oracle, native):
                    self.assert_entry_contract(result, sc, PHOTO_PAGE_ID)
                assert_same_relocated(oracle, native, 'menu')

    def test_page_entry_video(self):
        for name, sc in ENTRY_VIDEO_SCENARIOS:
            with self.subTest(name):
                oracle, native = self.run_entry_pair(
                    sc, ENTRY_VIDEO_VA, self.native_entry('spaf_page_entry_video'))
                for result in (oracle, native):
                    self.assert_entry_contract(result, sc, VIDEO_PAGE_ID)
                assert_same_relocated(oracle, native, 'menu')

    # -- the fill, called directly --------------------------------------

    def run_fill_pair(self, sc):
        labs = []
        for native in (False, True):
            lab = self.make_lab(sc, native)
            lab.mock(ROW_BUILD_VA, 'row_build', ROW_BUILD_RET)
            labs.append(lab)
        regs = dict(x0=sc['x0'], x1=PAGE_X1_CANARY, x2=PAGE_X2_CANARY)
        return (labs[0].call(FILL_VA, **regs),
                labs[1].call(self.native_entry('spaf_fill'), **regs))

    def assert_fill_contract(self, result, sc):
        self.assertEqual(result.exit, 'return')
        self.assertEqual(result.regs['x30'], SENTINEL_VA)
        self.assertEqual(result.regs['sp'], STACK_TOP)
        if fill_taken(sc):
            count, bits, _, cmp_va = tables_of(sc)
            mask = sc['photo'] if sc['kind'] == PHOTO_KIND else sc['video']
            self.assertEqual(result.calls,
                             [('row_build', [sc['x0'], FILL_MSG_ID, count,
                                             cmp_va, 0, 0, 0, 0])])
            self.assertEqual(result.stores, [
                (CHECKBOX_VA + 4 * i, 4, 1 if mask & bits[i] else 0)
                for i in range(count)])
            self.assertEqual(result.regs['x0'], ROW_BUILD_RET)
            self.assertEqual(result.regs['x1'], FILL_MSG_ID)
            self.assertEqual(result.regs['x2'], count)
            self.assertEqual(result.regs['x3'], cmp_va)
            self.assertEqual(result.regs['x8'], sc['kind'])
            self.assertEqual(result.regs['x9'], CHECKBOX_VA + 4 * count)
            self.assertEqual(result.regs['x16'], ROW_BUILD_VA)
        else:
            self.assertEqual(result.calls, [])
            self.assertEqual(result.stores, [])
            self.assertEqual(result.regs['x1'], PAGE_X1_CANARY)
            self.assertEqual(result.regs['x2'], PAGE_X2_CANARY)
            self.assertEqual(result.regs['x16'], 0)
            if sc['x0'] == 0:
                self.assertEqual(result.regs['x8'], 0)
                self.assertEqual(result.regs['x9'], 0)
            else:
                self.assertEqual(result.regs['x8'], sc['kind'])
                self.assertEqual(result.regs['x9'], MASK_BASE)

    def test_fill_states(self):
        for name, sc in FILL_SCENARIOS:
            with self.subTest(name):
                oracle, native = self.run_fill_pair(sc)
                for result in (oracle, native):
                    self.assert_fill_contract(result, sc)
                assert_same_relocated(oracle, native, 'menu')

    # -- the empty callbacks ---------------------------------------------

    def test_empty_callbacks(self):
        for symbol, oracle_va, x0_after in (('spaf_cb_ret', CB_RET_VA, PAGE_X0_CANARY),
                                            ('spaf_cb_one', CB_ONE_VA, 1)):
            with self.subTest(symbol):
                labs = []
                for native in (False, True):
                    lab = self.make_lab(page_sc(PHOTO_KIND), native)
                    labs.append(lab)
                regs = dict(x0=PAGE_X0_CANARY, x1=PAGE_X1_CANARY,
                            x2=PAGE_X2_CANARY)
                oracle = labs[0].call(oracle_va, **regs)
                native = labs[1].call(self.native_entry(symbol), **regs)
                for result in (oracle, native):
                    self.assertEqual(result.calls, [])
                    self.assertEqual(result.stores, [])
                    self.assertEqual(result.exit, 'return')
                    self.assertEqual(result.regs['x0'], x0_after)
                    self.assertEqual(result.regs['x1'], PAGE_X1_CANARY)
                    self.assertEqual(result.regs['x2'], PAGE_X2_CANARY)
                    self.assertEqual(result.regs['x30'], SENTINEL_VA)
                    self.assertEqual(result.regs['sp'], STACK_TOP)
                assert_same_relocated(oracle, native, 'menu')

    # -- the refresh wrapper ---------------------------------------------

    def run_wrap_pair(self, sc):
        labs = []
        for native in (False, True):
            lab = Lab()
            if native:
                lab.map(self.base, self.native)
            else:
                lab.map(TAIL_VA, TAIL.read_bytes())
            ctx = bytearray(0x1000)
            struct.pack_into('<H', ctx, 0x02, sc['kind'])
            lab.map(PAGECTX_VA, bytes(ctx))
            self.mount_wrap_mocks(lab, sc['hit'])
            labs.append(lab)
        regs = dict(x0=sc['x0'], x1=PAGE_X1_CANARY, x2=PAGE_X2_CANARY,
                    x3=PAGE_X3_CANARY)
        return (labs[0].call(WRAP_VA, **regs),
                labs[1].call(self.native_entry('spaf_refresh_wrapper'), **regs))

    def expected_wrap_calls(self, sc):
        calls = [('first', [sc['x0'], PAGE_X1_CANARY, PAGE_X2_CANARY,
                            PAGE_X3_CANARY, 0, 0, 0, 0])]
        if sc['x0'] == 0 or sc['kind'] != WRAP_PAGE_KIND:
            return calls
        ctx = sc['x0']
        if not sc['hit']:
            return calls + [
                ('lookup', [ctx, LOOKUP_MSG_FIRST, TEXT_ROW_ARG, PAGE_X3_CANARY, 0, 0, 0, 0]),
                ('lookup', [ctx, LOOKUP_MSG_FIRST, CLEAR_ROW_ARG, PAGE_X3_CANARY, 0, 0, 0, 0]),
                ('lookup', [ctx, LOOKUP_MSG_SECOND, TEXT_ROW_ARG, PAGE_X3_CANARY, 0, 0, 0, 0]),
                ('lookup', [ctx, LOOKUP_MSG_SECOND, CLEAR_ROW_ARG, PAGE_X3_CANARY, 0, 0, 0, 0]),
            ]
        return calls + [
            ('lookup', [ctx, LOOKUP_MSG_FIRST, TEXT_ROW_ARG, PAGE_X3_CANARY, 0, 0, 0, 0]),
            ('text', [LOOKUP_HIT, TEXT_MSG_FIRST, TEXT_ROW_ARG, PAGE_X3_CANARY, 0, 0, 0, 0]),
            ('set', [LOOKUP_HIT, SET_STATE_WORD, SET_ARG_FIRST, PAGE_X3_CANARY, 0, 0, 0, 0]),
            ('lookup', [ctx, LOOKUP_MSG_FIRST, CLEAR_ROW_ARG, PAGE_X3_CANARY, 0, 0, 0, 0]),
            ('clear', [LOOKUP_HIT, 0, 0, PAGE_X3_CANARY, 0, 0, 0, 0]),
            ('lookup', [ctx, LOOKUP_MSG_SECOND, TEXT_ROW_ARG, PAGE_X3_CANARY, 0, 0, 0, 0]),
            ('text', [LOOKUP_HIT, TEXT_MSG_SECOND, TEXT_ROW_ARG, PAGE_X3_CANARY, 0, 0, 0, 0]),
            ('set', [LOOKUP_HIT, SET_STATE_WORD, SET_ARG_SECOND, PAGE_X3_CANARY, 0, 0, 0, 0]),
            ('lookup', [ctx, LOOKUP_MSG_SECOND, CLEAR_ROW_ARG, PAGE_X3_CANARY, 0, 0, 0, 0]),
            ('clear', [LOOKUP_HIT, 0, 0, PAGE_X3_CANARY, 0, 0, 0, 0]),
        ]

    def assert_wrap_contract(self, result, sc):
        self.assertEqual(result.calls, self.expected_wrap_calls(sc))
        self.assertEqual(result.stores, [])
        self.assertEqual(result.exit, 'return')
        self.assertEqual(result.regs['x0'], FIRST_RET)
        self.assertEqual(result.regs['x30'], SENTINEL_VA)
        self.assertEqual(result.regs['sp'], STACK_TOP)
        if sc['x0'] == 0 or sc['kind'] != WRAP_PAGE_KIND:
            self.assertEqual(result.regs['x1'], PAGE_X1_CANARY)
            self.assertEqual(result.regs['x2'], PAGE_X2_CANARY)
            self.assertEqual(result.regs['x16'], WRAP_FIRST_VA)
            self.assertEqual(result.regs['x8'], sc['kind'] if sc['x0'] else 0)
            return
        self.assertEqual(result.regs['x8'], WRAP_PAGE_KIND)
        if sc['hit']:
            self.assertEqual(result.regs['x1'], 0)
            self.assertEqual(result.regs['x2'], 0)
            self.assertEqual(result.regs['x16'], CLEAR_VA)
        else:
            self.assertEqual(result.regs['x1'], LOOKUP_MSG_SECOND)
            self.assertEqual(result.regs['x2'], CLEAR_ROW_ARG)
            self.assertEqual(result.regs['x16'], LOOKUP_VA)

    def test_refresh_wrapper(self):
        for name, sc in WRAP_SCENARIOS:
            with self.subTest(name):
                oracle, native = self.run_wrap_pair(sc)
                for result in (oracle, native):
                    self.assert_wrap_contract(result, sc)
                assert_same_relocated(oracle, native, 'menu')

    def test_refresh_wrapper_frame_stores(self):
        labs = []
        for native in (False, True):
            lab = Lab()
            if native:
                lab.map(self.base, self.native)
            else:
                lab.map(TAIL_VA, TAIL.read_bytes())
            ctx = bytearray(0x1000)
            struct.pack_into('<H', ctx, 0x02, WRAP_PAGE_KIND)
            lab.map(PAGECTX_VA, bytes(ctx))
            self.mount_wrap_mocks(lab, True)
            lab.map(STACK_TOP, bytes(0x1000))
            labs.append(lab)
        regs = dict(x0=PAGECTX_VA, sp=STACK_TOP + 0x20, x19=PAGE_X19_CANARY,
                    x20=PAGE_X20_CANARY, x21=PAGE_X21_CANARY,
                    x1=PAGE_X1_CANARY, x2=PAGE_X2_CANARY, x3=PAGE_X3_CANARY)
        oracle = labs[0].call(WRAP_VA, **regs)
        native = labs[1].call(self.native_entry('spaf_refresh_wrapper'), **regs)
        expected_stores = [
            (STACK_TOP, 8, PAGE_X19_CANARY),
            (STACK_TOP + 8, 8, PAGE_X20_CANARY),
            (STACK_TOP + 0x10, 8, PAGE_X21_CANARY),
            (STACK_TOP + 0x18, 8, SENTINEL_VA),
        ]
        for result in (oracle, native):
            self.assertEqual(result.calls, self.expected_wrap_calls(WRAP_FRAME_SC))
            self.assertEqual(result.stores, expected_stores)
            self.assertEqual(result.exit, 'return')
            self.assertEqual(result.regs['x0'], FIRST_RET)
            self.assertEqual(result.regs['x30'], SENTINEL_VA)
            self.assertEqual(result.regs['sp'], STACK_TOP + 0x20)
            self.assertEqual(result.regs['x19'], PAGE_X19_CANARY)
            self.assertEqual(result.regs['x20'], PAGE_X20_CANARY)
            self.assertEqual(result.regs['x21'], PAGE_X21_CANARY)
        assert_same_relocated(oracle, native, 'menu')


@skip_without_lab
class MenuToggleTests(unittest.TestCase):
    """The checkbox toggle flow of the relocated spaf-menu unit: the
    toggle island, the save stub of the arena block and the
    effective-type refresh."""

    @classmethod
    def setUpClass(cls):
        cls.native = unit('spaf-menu')
        cls.base = int(UNITS['spaf-menu']['base'], 16)

    def native_entry(self, symbol):
        return entry('spaf-menu', symbol)

    def map_tables(self, lab):
        tables = bytearray(0x1000)
        for va, values in ((PHOTO_CMP_VA, PHOTO_CMP),
                           (PHOTO_BITS_VA, PHOTO_BITS),
                           (VIDEO_CMP_VA, VIDEO_CMP),
                           (VIDEO_BITS_VA, VIDEO_BITS)):
            for i, value in enumerate(values):
                struct.pack_into('<I', tables, va - TABLES_PAGE + 4 * i, value)
        lab.map(TABLES_PAGE, bytes(tables))

    def map_state(self, lab, sc):
        self.map_tables(lab)
        mask = bytearray(0x1000)
        struct.pack_into('<I', mask, MASK_OFF, MAGIC)
        struct.pack_into('<I', mask, MASK_OFF + 4, sc['photo'])
        struct.pack_into('<I', mask, MASK_OFF + 8, sc['video'])
        lab.map(MASK_PAGE, bytes(mask))
        lab.map(CHECKBOX_PAGE, bytes(0x1000))
        x0page = bytearray(0x1000)
        if not sc['null_rowctx']:
            struct.pack_into('<Q', x0page, 0, ROWCTX_VA)
        lab.map(TOG_X0_PAGE, bytes(x0page))
        rowctx = bytearray(0x1000)
        if not sc['null_rowctx']:
            src = PHOTO_ROWSRC if sc['kind'] == PHOTO_KIND else VIDEO_ROWSRC
            struct.pack_into('<H', rowctx, 0x02, sc['kind'])
            struct.pack_into('<H', rowctx, 0x32, sc['row'])
            struct.pack_into('<H', rowctx, 0x58, sc['sub'])
            struct.pack_into('<Q', rowctx, 0x50, src)
        lab.map(ROWCTX_VA, bytes(rowctx))
        for base, compare, is_kind in (
                (PHOTO_ROWSRC, PHOTO_CMP, sc['kind'] == PHOTO_KIND),
                (VIDEO_ROWSRC, VIDEO_CMP, sc['kind'] == VIDEO_KIND)):
            rows = bytearray(0x1000)
            struct.pack_into('<Q', rows, 0x10, base + 0x100)
            for i, value in enumerate(compare):
                word = value
                if is_kind and sc['bad_record'] and i == sc['row'] + sc['sub']:
                    word = value ^ 0x55
                struct.pack_into('<I', rows, 0x100 + ROW_SIZE * i + 0x18, word)
            lab.map(base, bytes(rows))

    def mount_mocks(self, lab, sc):
        for va, name, ret in ((ROW_BUILD_VA, 'row_build', 0),
                              (ROW_REFRESH_VA, 'row_refresh', 0),
                              (ACQUIRE_VA, 'acquire', sc['handle']),
                              (RECORD_VA, 'record', 0),
                              (PUSH_VA, 'push', 0),
                              (EFFTYPE_CALL_VA, 'efftype', EFFTYPE_RET)):
            lab.mock(va, name, ret)

    def map_twin_code(self, lab, native):
        if native:
            # The save stub of the arena block joined the menu unit at
            # the compose (spaf_save); the menu unit alone carries the
            # whole flow.
            lab.map(self.base, self.native)
        else:
            lab.map(TAIL_VA, TAIL.read_bytes())
            lab.map(ARENA_VA, ARENA.read_bytes())

    def make_lab(self, sc, native):
        lab = Lab()
        self.map_twin_code(lab, native)
        self.map_state(lab, sc)
        self.mount_mocks(lab, sc)
        return lab

    def call_regs(self, sc):
        return dict(x0=sc['x0'], x1=TOG_X1_CANARY, x2=TOG_X2_CANARY)

    def run_pair(self, sc):
        oracle = self.make_lab(sc, native=False)
        native = self.make_lab(sc, native=True)
        regs = self.call_regs(sc)
        return (oracle.call(TOGGLE_VA, **regs),
                native.call(self.native_entry('spaf_toggle'), **regs))

    def expected_calls(self, sc):
        if not chain_taken(sc):
            return []
        count, bits, compare, cmp_va = tables_of(sc)
        index = sc['row'] + sc['sub']
        new = new_mask(sc)
        carrier = PHOTO_CARRIER if sc['kind'] == PHOTO_KIND else VIDEO_CARRIER
        state = 1 if new & bits[index] else 0
        calls = [
            ('row_build', [ROWCTX_VA, FILL_MSG_ID, count, cmp_va, 0, 0, 0, 0]),
            ('row_refresh', [compare[index], state, count, cmp_va, 0, 0, 0, 0]),
            ('acquire', [0, carrier, count, cmp_va, 0, 0, 0, 0]),
        ]
        if sc['handle']:
            calls.append(('record', [sc['handle'], carrier, new, cmp_va, 0, 0, 0, 0]))
            calls.append(('push', [sc['handle'], carrier, new, cmp_va, 0, 0, 0, 0]))
        calls.append(('efftype', [1, CHAIN_EFFTYPE_ARG, 0, cmp_va, 0, 0, 0, 0]))
        return calls

    def expected_stores(self, sc):
        if not chain_taken(sc):
            return []
        count, bits, _, _ = tables_of(sc)
        new = new_mask(sc)
        target = MASK_BASE + (4 if sc['kind'] == PHOTO_KIND else 8)
        stores = [(target, 4, new)]
        for i in range(count):
            stores.append((CHECKBOX_VA + 4 * i, 4, 1 if new & bits[i] else 0))
        return stores

    def assert_chain_contract(self, result, sc):
        self.assertEqual(result.calls, self.expected_calls(sc))
        self.assertEqual(result.stores, self.expected_stores(sc))
        self.assertEqual(result.exit, 'return')
        self.assertEqual(result.regs['x30'], SENTINEL_VA)
        self.assertEqual(result.regs['sp'], STACK_TOP)
        self.assertEqual(result.regs['x0'], EFFTYPE_RET)
        self.assertEqual(result.regs['x1'], CHAIN_EFFTYPE_ARG)
        self.assertEqual(result.regs['x2'], 0)
        self.assertEqual(result.regs['x3'], tables_of(sc)[3])
        self.assertEqual(result.regs['x8'], 0x040021F6)
        self.assertEqual(result.regs['x9'], CARRIER_PROBE)
        self.assertEqual(result.regs['x10'], new_mask(sc))
        self.assertEqual(result.regs['x16'], ROW_BUILD_VA)

    def assert_skip_contract(self, result, sc):
        self.assertEqual(result.calls, [])
        self.assertEqual(result.stores, [])
        self.assertEqual(result.exit, 'return')
        self.assertEqual(result.regs['x30'], SENTINEL_VA)
        self.assertEqual(result.regs['sp'], STACK_TOP)
        self.assertEqual(result.regs['x1'], TOG_X1_CANARY)
        self.assertEqual(result.regs['x2'], TOG_X2_CANARY)

    def test_entries_fit_the_window(self):
        self.assertLessEqual(self.base + len(self.native),
                             int(UNITS['spaf-menu']['limit'], 16))
        seen = set()
        for symbol in ('spaf_toggle', 'spaf_save', 'spaf_efftype_refresh'):
            va = self.native_entry(symbol)
            self.assertEqual(va % 4, 0)
            self.assertTrue(self.base <= va < self.base + len(self.native))
            self.assertNotIn(va, seen)
            seen.add(va)

    def test_toggle_flips_bit(self):
        for name, sc in FLIP_SCENARIOS:
            with self.subTest(name):
                oracle, native = self.run_pair(sc)
                _, bits, _, _ = tables_of(sc)
                index = sc['row'] + sc['sub']
                old = sc['photo'] if sc['kind'] == PHOTO_KIND else sc['video']
                target = MASK_BASE + (4 if sc['kind'] == PHOTO_KIND else 8)
                for result in (oracle, native):
                    self.assertEqual(result.exit, 'return')
                    self.assertEqual(result.stores[0],
                                     (target, 4, old ^ bits[index]))
                    self.assertEqual(result.regs['x10'], old ^ bits[index])
                assert_same_relocated(oracle, native, 'menu')

    def test_chain_order(self):
        for name, sc in CHAIN_SCENARIOS:
            with self.subTest(name):
                oracle, native = self.run_pair(sc)
                check = (self.assert_chain_contract if chain_taken(sc)
                         else self.assert_skip_contract)
                for result in (oracle, native):
                    check(result, sc)
                assert_same_relocated(oracle, native, 'menu')

    def direct_save_pair(self, sc):
        labs = []
        for native in (False, True):
            lab = Lab()
            self.map_twin_code(lab, native)
            self.map_tables(lab)
            mask = bytearray(0x1000)
            struct.pack_into('<I', mask, MASK_OFF + 4, sc['photo'])
            struct.pack_into('<I', mask, MASK_OFF + 8, sc['video'])
            lab.map(MASK_PAGE, bytes(mask))
            self.mount_mocks(lab, sc)
            frame = bytearray(0x1000)
            struct.pack_into('<Q', frame, 0x28, SENTINEL_VA)
            lab.map(STACK_TOP, bytes(frame))
            labs.append(lab)
        photo = sc['kind'] == PHOTO_KIND
        regs = dict(x20=sc['row'] + sc['sub'],
                    x21=MASK_BASE + (4 if photo else 8),
                    x22=PHOTO_BITS_VA if photo else VIDEO_BITS_VA,
                    x23=PHOTO_CMP_VA if photo else VIDEO_CMP_VA,
                    x1=TOG_X1_CANARY, x2=TOG_X2_CANARY,
                    x3=PHOTO_CMP_VA if photo else VIDEO_CMP_VA)
        return (labs[0].call(SAVE_VA, **regs),
                labs[1].call(self.native_entry('spaf_save'), **regs))

    def test_save_transaction_sequence(self):
        for name, sc in SAVE_SCENARIOS:
            with self.subTest(name):
                oracle, native = self.direct_save_pair(sc)
                count, bits, compare, cmp_va = tables_of(sc)
                index = sc['row'] + sc['sub']
                mask_word = sc['photo'] if sc['kind'] == PHOTO_KIND else sc['video']
                carrier = PHOTO_CARRIER if sc['kind'] == PHOTO_KIND else VIDEO_CARRIER
                state = 1 if mask_word & bits[index] else 0
                expected = [
                    ('row_refresh', [compare[index], state, TOG_X2_CANARY,
                                     cmp_va, 0, 0, 0, 0]),
                    ('acquire', [0, carrier, TOG_X2_CANARY, cmp_va, 0, 0, 0, 0]),
                ]
                if sc['handle']:
                    expected.append(('record', [sc['handle'], carrier,
                                                mask_word, cmp_va, 0, 0, 0, 0]))
                    expected.append(('push', [sc['handle'], carrier,
                                              mask_word, cmp_va, 0, 0, 0, 0]))
                expected.append(('efftype', [1, DIRECT_EFFTYPE_ARG, 0,
                                             cmp_va, 0, 0, 0, 0]))
                for result in (oracle, native):
                    self.assertEqual(result.calls, expected)
                    self.assertEqual(result.stores, [])
                    self.assertEqual(result.exit, 'return')
                    self.assertEqual(result.regs['x30'], SENTINEL_VA)
                    self.assertEqual(result.regs['sp'], STACK_TOP + 0x30)
                    self.assertEqual(result.regs['x0'], EFFTYPE_RET)
                    self.assertEqual(result.regs['x1'], DIRECT_EFFTYPE_ARG)
                    self.assertEqual(result.regs['x2'], 0)
                    self.assertEqual(result.regs['x9'], CARRIER_PROBE)
                    self.assertEqual(result.regs['x10'], mask_word)
                assert_same_relocated(oracle, native, 'menu')

    def direct_refresh_pair(self):
        labs = []
        for native in (False, True):
            lab = Lab()
            if native:
                lab.map(self.base, self.native)
            else:
                lab.map(TAIL_VA, TAIL.read_bytes())
            lab.mock(EFFTYPE_CALL_VA, 'efftype', EFFTYPE_RET)
            lab.map(STACK_TOP, bytes(0x1000))
            labs.append(lab)
        regs = dict(sp=STACK_TOP + 0x10, x1=TOG_X1_CANARY, x2=TOG_X2_CANARY)
        return (labs[0].call(REFRESH_VA, **regs),
                labs[1].call(self.native_entry('spaf_efftype_refresh'), **regs))

    def test_efftype_refresh(self):
        oracle, native = self.direct_refresh_pair()
        for result in (oracle, native):
            self.assertEqual(result.calls,
                             [('efftype', [1, REFRESH_FRAME_WORD_VA, 0,
                                           0, 0, 0, 0, 0])])
            self.assertEqual(result.stores,
                             [(REFRESH_FRAME_WORD_VA, 4, 0x040021F6)])
            self.assertEqual(result.exit, 'return')
            self.assertEqual(result.regs['x30'], SENTINEL_VA)
            self.assertEqual(result.regs['sp'], STACK_TOP + 0x10)
            self.assertEqual(result.regs['x0'], EFFTYPE_RET)
            self.assertEqual(result.regs['x1'], REFRESH_FRAME_WORD_VA)
            self.assertEqual(result.regs['x2'], 0)
            self.assertEqual(result.regs['x8'], 0x040021F6)
        assert_same_relocated(oracle, native, 'menu')


# ------------------------------------------- the toggle under the real core
#
# tests/test_spaf_toggle_unmocked.py: the relocated spaf_toggle with the
# genuine, unmocked stock settings core behind it.

STOCK_BASE = 0x40160000
CORE_LO, CORE_HI = 0x41013000, 0x41017000
LIBC_LO, LIBC_HI = 0x4127A000, 0x4127B000
DESC_LO, DESC_HI = 0x4400A000, 0x44025000
INIT = 0x41014418
REGISTER = 0x41013DF0
PROCESS, DISPATCH2 = 0x41014198, 0x41014218
HANDLER_ARG0 = 0x4370000
SET_API = 0x410130E0
LOCK, UNLOCK, SLEEP = 0x40D2C674, 0x40D2C660, 0x40D2D654
KICK_A, KICK_B = 0x41012B7C, 0x41012B94
RAM_LO, RAM_HI = 0xA03BDD000, 0xA03D41000
HANDLER_MSG = 0xA03C3CB34
JUMP_LO = 0xA02A97E50
MIRROR_FILE, MIRROR_RAM = 0x4B13000, 0xA02808000
HANDLER_VA = 0x40390000
IDS_VA = 0x50030000
BANK_CLASS = 0x4320000
PHOTO_STORAGE, VIDEO_STORAGE = 0xA03D702F4, 0xA03D481C8
TOGGLE_SCENARIOS = [
    ('photo_row3', PHOTO_KIND, 3, 0x10, 0x6F0),
    ('video_row2', VIDEO_KIND, 2, 0x5F0, 0x30000),
]


def _stock_package():
    import apply as apply_mod
    return apply_mod._resolve_stock_package()


def read_words(lab, va, count):
    return struct.unpack('<%dI' % count, lab._uc.mem_read(va, 4 * count))


@skip_without_lab
@unittest.skipUnless(_stock_package() is not None, 'stock package fixture missing')
class UnmockedToggleTests(unittest.TestCase):
    """The relocated spaf_toggle under the genuine stock settings core."""

    @classmethod
    def setUpClass(cls):
        eg = bundle.extract_eg(_stock_package().read_bytes())
        cls.stock_main = eg[:bundle.MAIN_BYTES]

    def stock(self, lo, hi):
        return self.stock_main[lo - STOCK_BASE:hi - STOCK_BASE]

    def core_lab(self):
        """A Lab with the genuine stock settings core, initialised and
        with one bank registered (the fork's core_lab)."""
        lab = Lab()
        lab.map(CORE_LO, self.stock(CORE_LO, CORE_HI))
        lab.map(LIBC_LO, self.stock(LIBC_LO, LIBC_HI))
        lab.map(DESC_LO, self.stock(DESC_LO, DESC_HI))
        lab.map(0x4402E000, self.stock(0x4402E000, 0x44030000))
        lab.map(0x44039000, self.stock(0x44039000, 0x4403A000))
        jumps = bytearray(0x1000)
        mirror = MIRROR_FILE + JUMP_LO - MIRROR_RAM
        off = JUMP_LO - (JUMP_LO & -0x1000)
        jumps[off:off + 5 * 80] = self.stock_main[mirror:mirror + 5 * 80]
        lab.map(JUMP_LO & -0x1000, bytes(jumps))
        lab.map(RAM_LO, bytes(RAM_HI - RAM_LO))
        lab.map(PHOTO_STORAGE & -0x1000, bytes(0x1000))
        lab.map(VIDEO_STORAGE & -0x1000, bytes(0x1000))
        lab.map(IDS_VA, struct.pack('<II', PHOTO_CARRIER, VIDEO_CARRIER))
        for va, name, ret in ((LOCK, 'mutex_lock', 1), (UNLOCK, 'mutex_unlock', 0),
                              (SLEEP, 'sleep', 0), (KICK_A, 'kick_ring', 0),
                              (KICK_B, 'kick_pending', 0),
                              (HANDLER_VA, 'bank_handler', 0)):
            lab.mock(va, name, ret=ret)
        assert lab.call(INIT).exit == 'return'
        registered = lab.call(REGISTER, w0=BANK_CLASS, x1=HANDLER_VA,
                              x2=IDS_VA, w3=2)
        assert registered.exit == 'return' \
            and registered.regs['x0'] == 0x100, registered
        return lab

    def toggle_lab(self, kind, row, photo, video):
        """The fork's toggle_lab with the relocated unit: the stock
        core, the SP state and the unit mounted."""
        lab = self.core_lab()
        mask = bytearray(0x1000)
        struct.pack_into('<III', mask, MASK_OFF, MAGIC, photo, video)
        lab.map(MASK_PAGE, bytes(mask))
        lab.map(CHECKBOX_PAGE, bytes(0x1000))
        tables = bytearray(0x1000)
        for va, values in ((PHOTO_CMP_VA, PHOTO_CMP), (PHOTO_BITS_VA, PHOTO_BITS),
                           (VIDEO_CMP_VA, VIDEO_CMP), (VIDEO_BITS_VA, VIDEO_BITS)):
            for i, value in enumerate(values):
                struct.pack_into('<I', tables, va - TABLES_PAGE + 4 * i, value)
        lab.map(TABLES_PAGE, bytes(tables))
        x0page = bytearray(0x1000)
        struct.pack_into('<Q', x0page, 0, ROWCTX_VA)
        lab.map(TOG_X0_PAGE, bytes(x0page))
        rowctx = bytearray(0x1000)
        src = PHOTO_ROWSRC if kind == PHOTO_KIND else VIDEO_ROWSRC
        struct.pack_into('<H', rowctx, 0x02, kind)
        struct.pack_into('<H', rowctx, 0x32, row)
        struct.pack_into('<Q', rowctx, 0x50, src)
        lab.map(ROWCTX_VA, bytes(rowctx))
        for base, compare in ((PHOTO_ROWSRC, PHOTO_CMP), (VIDEO_ROWSRC, VIDEO_CMP)):
            rows = bytearray(0x1000)
            struct.pack_into('<Q', rows, 0x10, base + 0x100)
            for i, value in enumerate(compare):
                struct.pack_into('<I', rows, 0x100 + ROW_SIZE * i + 0x18, value)
            lab.map(base, bytes(rows))
        for va, name in ((ROW_BUILD_VA, 'row_build'), (ROW_REFRESH_VA, 'row_refresh')):
            lab.mock(va, name, ret=0)
        lab.mock(EFFTYPE_CALL_VA, 'efftype', ret=EFFTYPE_RET)
        lab.map(int(UNITS['spaf-menu']['base'], 16), unit('spaf-menu'))
        return lab

    def test_toggle_leaves_the_carrier_settings_untouched(self):
        # The full unmocked pipeline (toggle, acquire, record, push,
        # stage, dispatch, the bank-handler boundary) writes the SP
        # mask word with the new value, delivers the (carrier id, new
        # mask) pair to the bank handler's message, and writes nothing
        # on either carrier storage word.
        toggle = entry('spaf-menu', 'spaf_toggle')
        for name, kind, row, photo, video in TOGGLE_SCENARIOS:
            with self.subTest(name):
                is_photo = kind == PHOTO_KIND
                bits = PHOTO_BITS if is_photo else VIDEO_BITS
                old = photo if is_photo else video
                new = old ^ bits[row]
                carrier = PHOTO_CARRIER if is_photo else VIDEO_CARRIER
                target = MASK_BASE + (4 if is_photo else 8)
                lab = self.toggle_lab(kind, row, photo, video)
                phases = [lab.call(toggle, x0=TOG_X0_PAGE),
                          lab.call(PROCESS),
                          lab.call(DISPATCH2)]
                for phase in phases:
                    self.assertEqual(phase.exit, 'return')
                self.assertIn((target, 4, new), phases[0].stores)
                self.assertEqual(read_words(lab, target, 1), (new,))
                handlers = [args for callee, args in phases[2].calls
                            if callee == 'bank_handler']
                self.assertEqual(len(handlers), 1)
                self.assertEqual(handlers[0][0], HANDLER_ARG0)
                self.assertEqual(handlers[0][1], HANDLER_MSG)
                self.assertEqual(read_words(lab, HANDLER_MSG, 4),
                                 (BANK_CLASS, 1, carrier, new))
                hit = [store for phase in phases for store in phase.stores
                       if store[0] in (PHOTO_STORAGE, VIDEO_STORAGE)]
                self.assertEqual(hit, [])
                for storage in (PHOTO_STORAGE, VIDEO_STORAGE):
                    self.assertEqual(read_words(lab, storage, 1), (0,))

    def test_stock_set_is_visible(self):
        # The control for the zero-write assertion: the genuine set API
        # under the stock descriptor words writes the video carrier's
        # storage word.
        lab = self.core_lab()
        result = lab.call(SET_API, w0=VIDEO_CARRIER, w1=1, w2=0)
        self.assertEqual(result.exit, 'return')
        self.assertEqual(result.regs['x0'], 0)
        self.assertIn((VIDEO_STORAGE, 4, 1), result.stores)
        self.assertEqual(read_words(lab, VIDEO_STORAGE, 1), (1,))


if __name__ == '__main__':
    unittest.main()
