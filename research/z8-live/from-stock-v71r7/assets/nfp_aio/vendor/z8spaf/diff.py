"""The unicorn lab that runs SP AF code and records what it did.

The native SP AF port proves itself by differential runs: the oracle bytes
of z8spaf/data/oracle and the native compose under test execute under the
same initial state, and assert_same checks that both runs ended the same
way with the same visible effects.  A Lab is one such machine: map loads
code and data at their firmware addresses, mock stands in for a stock
helper the mapped code calls, and call runs one entry with a register set.

Each call resets the general registers to zero, points sp at the top of
the Lab's own 4 KiB stack and x30 at the sentinel page, clears NZCV,
then applies the keyword registers.  Memory stays mapped between calls,
so one Lab can replay a stateful call sequence while every call still
starts from a clean register and flag state.  A run ends in exactly one
of three ways:

* 'return' — control reached the sentinel.  call plants the sentinel
  address in x30, so a function that returns lands there; the sentinel
  page is mapped but never executed.
* 'branch' — control left every page the Lab mapped (the fetch at the
  target faults), and branch_target is that target.  This is how a stub
  that branches back into unmapped stock code ends a run, e.g. the
  dual-box stub's final branch to 0x403852C8.
* 'fault' — anything else that stopped the run: a data access outside
  mapped memory, an invalid instruction inside mapped memory, or the
  runaway guard (instruction count or wall-clock timeout) firing.  A
  fault keeps branch_target None; regs['pc'] carries where it stopped.

The stack and sentinel pages sit at 0x7E000000/0x7E100000, in the gap
between the firmware code regions around 0x40xxxxxx and the RAM regions
around 0xA0xxxxxxx, so they never collide with mapped firmware data.
Mapping a page twice, or mocking into a page map already owns, raises
ValueError rather than silently clobbering loaded bytes.

The store hook records every write that lands in Lab-mapped memory as
(va, width, value), except writes to the Lab's own stack page: spill
addresses and the spilled x30 are build details the way x19..x29 are.
Writes outside mapped memory are faults, not stores.  The mock hook
records (name, [x0..x7]) at the mock entry, writes the mock return value
into x0 and lets the real `ret` word planted at the mock address return
to the caller, so BL/BLR calling conventions stay intact.

Runs against unicorn (requirements-test.txt pins unicorn==2.1.4).
"""
from unicorn import (UC_ARCH_ARM64, UC_HOOK_CODE, UC_HOOK_MEM_WRITE,
                     UC_MODE_ARM, Uc, UcError)
from unicorn import arm64_const

PAGE = 0x1000

# Lab-private pages: a 4 KiB stack whose 16-aligned top is the default sp,
# and the never-executed sentinel page a returning function lands on.
_STACK_VA = 0x7E000000
_SENTINEL_VA = 0x7E100000

# Runaway guards: lab runs are menu-stub sized, so ten seconds or five
# million instructions means the run left the intended path.
_TIMEOUT_US = 10_000_000
_INSN_LIMIT = 5_000_000

# The `ret` word mock plants at the mocked function address.
_RET_WORD = 0xD65F03C0

# Register names RunResult.regs carries; call accepts the same names minus
# pc (the run starts at the call address, so pc is not settable).
_REG_CONSTS = {'x%d' % n: getattr(arm64_const, 'UC_ARM64_REG_X%d' % n)
               for n in range(31)}
_REG_CONSTS['sp'] = arm64_const.UC_ARM64_REG_SP
_REG_CONSTS['pc'] = arm64_const.UC_ARM64_REG_PC

# assert_same compares the caller-visible state: exit, branch target, the
# argument/scratch registers x0..x18, the return address x30, sp, the mock
# calls and the stores.  pc is excluded because the two builds place code
# at different addresses, and x19..x29 are callee-saved internals the two
# compose versions may allocate differently.
_COMPARED_REGS = tuple('x%d' % n for n in range(19)) + ('x30', 'sp')

_U64_MAX = 0xFFFFFFFFFFFFFFFF
_U32_MAX = 0xFFFFFFFF


# Canonical w0..w30 aliases call also accepts (zero-extending, like a Wn
# write); 'w05' and friends stay unknown names rather than alias x5.
_W_NAMES = frozenset('w%d' % n for n in range(31))


def _hex(value):
    """Format a register-or-address value, or None, for a failure message."""
    return 'None' if value is None else '%#x' % value


class RunResult:
    """What one Lab.call did.

    regs maps 'x0'..'x30', 'sp' and 'pc' to their final values.  exit is
    'branch', 'return' or 'fault' as classified by call.  branch_target is
    the unmapped target of the leaving branch, else None.  calls lists
    (mock name, [x0..x7 at entry]) in call order.  stores lists (va, width,
    value) for every write that landed in Lab-mapped memory outside the
    Lab's own stack page, in order.
    """

    def __init__(self, regs, exit, branch_target, calls, stores):
        self.regs = regs
        self.exit = exit
        self.branch_target = branch_target
        self.calls = calls
        self.stores = stores

    def __repr__(self):
        return ('RunResult(exit=%r, branch_target=%s, calls=%r, stores=%r)'
                % (self.exit, _hex(self.branch_target),
                   self.calls, self.stores))


class Lab:
    """One ARM64 unicorn machine prepared for differential runs."""

    def __init__(self):
        self._uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self._pages = set()       # every mapped page base
        self._mock_pages = set()  # pages mock itself mapped (mock-only pages)
        self._mocks = {}          # fn_va -> (name, ret)
        self._calls = []
        self._stores = []
        self._map_fresh(_STACK_VA)
        self._map_fresh(_SENTINEL_VA)
        self._uc.hook_add(UC_HOOK_MEM_WRITE, self._on_store)

    def map(self, va, data):
        """Map data at va, growing to whole 4 KiB pages as needed.

        va may be unaligned (the tail region starts at 0x40F41028): the
        page holding va and every page the bytes cross becomes Lab memory.
        Every page is validated before any page maps, so a mid-way
        collision raises ValueError with the region left completely
        unmapped -- a second map can never silently replace loaded
        bytes, and a failed one never leaves a half-mapped region
        behind.
        """
        if not isinstance(data, (bytes, bytearray)):
            raise TypeError('map data must be bytes, not %s'
                            % type(data).__name__)
        if not data:
            raise ValueError('cannot map an empty region')
        if not isinstance(va, int) or va < 0:
            raise TypeError('map va must be a non-negative int')
        first = va & -PAGE
        last = (va + len(data) - 1) & -PAGE
        pages = list(range(first, last + PAGE, PAGE))
        clash = [page for page in pages if page in self._pages]
        if clash:
            raise ValueError('page %#x is already mapped' % clash[0])
        for page in pages:
            self._map_fresh(page)
        self._uc.mem_write(va, bytes(data))

    def mock(self, fn_va, name, ret=0):
        """Stand in for the stock function at fn_va.

        Plants a `ret` word at fn_va and hooks that address: when the
        mapped code calls it, the hook records (name, [x0..x7]) and writes
        ret into x0, and the planted `ret` returns to the caller.  The
        page holding fn_va is mapped on demand; mocking into a page map
        already owns raises ValueError instead of clobbering loaded bytes.
        """
        if not isinstance(fn_va, int) or fn_va < 0:
            raise TypeError('mock fn_va must be a non-negative int')
        if fn_va % 4:
            raise ValueError('mock address %#x is not 4-byte aligned' % fn_va)
        if not name:
            raise ValueError('mock name must be a non-empty string')
        if not isinstance(ret, int):
            raise TypeError('mock ret must be an int, not %s'
                            % type(ret).__name__)
        if not 0 <= ret <= _U64_MAX:
            raise ValueError('mock ret %#x does not fit an x register' % ret)
        if fn_va in self._mocks:
            raise ValueError('mock address %#x is already mocked' % fn_va)
        page = fn_va & -PAGE
        if page not in self._pages:
            self._map_fresh(page)
            self._mock_pages.add(page)
        elif page not in self._mock_pages:
            raise ValueError('mock page %#x already carries mapped data'
                             % page)
        self._mocks[fn_va] = (name, ret)
        self._uc.mem_write(fn_va, _RET_WORD.to_bytes(4, 'little'))
        # unicorn bounds a hook with a closed [begin, end] address
        # interval, so the range must stop at the last byte of the
        # planted word: an end of fn_va + 4 would also fire this mock
        # on an instruction placed at fn_va + 4, e.g. a mock whose
        # entry sits four bytes away.
        self._uc.hook_add(UC_HOOK_CODE, self._mock_handler(name, ret),
                          begin=fn_va, end=fn_va + 3)

    def call(self, va, **regs):
        """Run the mapped code at va and return what the run did.

        Keyword registers name x0..x30 and sp (full 64-bit values) plus
        w0..w30 aliases that zero-extend like a Wn write; naming both forms
        of one register raises ValueError.  Every call resets x0..x30 to
        zero, sp to the stack top, x30 to the sentinel and NZCV to 0
        before applying the keywords, so repeated calls with the same
        input replay the same run: a previous run's closing compare
        cannot leak its flags into the next call's conditional
        branches.  Memory mapped by map/mock persists between calls.
        """
        uc = self._uc
        if not isinstance(va, int) or va < 0:
            raise TypeError('call va must be a non-negative int')
        if va % 4:
            raise ValueError('call address %#x is not 4-byte aligned' % va)
        if (va & -PAGE) not in self._pages:
            raise ValueError('call address %#x is not mapped' % va)
        for reg, value in regs.items():
            self._check_reg(reg, value, regs)
        for n in range(31):
            uc.reg_write(_REG_CONSTS['x%d' % n], 0)
        uc.reg_write(_REG_CONSTS['sp'], _STACK_VA + PAGE)
        uc.reg_write(_REG_CONSTS['x30'], _SENTINEL_VA)
        uc.reg_write(arm64_const.UC_ARM64_REG_NZCV, 0)
        for reg, value in regs.items():
            const = (_REG_CONSTS[reg] if reg in _REG_CONSTS
                     else _REG_CONSTS['x' + reg[1:]])
            uc.reg_write(const, value)
        self._calls = []
        self._stores = []
        try:
            uc.emu_start(va, _SENTINEL_VA,
                         timeout=_TIMEOUT_US, count=_INSN_LIMIT)
            pc = uc.reg_read(_REG_CONSTS['pc'])
            exit_kind = 'return' if pc == _SENTINEL_VA else 'fault'
            target = None
        except UcError:
            # A fetch fault leaves pc on the unmapped target: control left
            # the Lab's pages, i.e. a branch out.  Any other error (data
            # access, invalid instruction) leaves pc on the faulting
            # instruction inside a mapped page.
            pc = uc.reg_read(_REG_CONSTS['pc'])
            if (pc & -PAGE) in self._pages:
                exit_kind, target = 'fault', None
            else:
                exit_kind, target = 'branch', pc
        result_regs = {'x%d' % n: uc.reg_read(_REG_CONSTS['x%d' % n])
                       for n in range(31)}
        result_regs['sp'] = uc.reg_read(_REG_CONSTS['sp'])
        result_regs['pc'] = pc
        return RunResult(result_regs, exit_kind, target,
                         list(self._calls), list(self._stores))

    def _map_fresh(self, page):
        if page in self._pages:
            raise ValueError('page %#x is already mapped' % page)
        self._uc.mem_map(page, PAGE)
        self._pages.add(page)

    def _on_store(self, uc, access, address, size, value, user_data):
        # The Lab's own stack page is not a mapped data region: spill
        # addresses depend on frame layout, and the spilled x30 is a
        # code address, so two builds differ there the way they differ
        # in x19..x29.  Keep such writes out of the compared stores.
        if (address & -PAGE) == _STACK_VA:
            return
        self._stores.append((address, size, value))

    def _mock_handler(self, name, ret):
        def on_mock(uc, address, size, user_data):
            # Capture the argument registers at entry, then return ret in
            # x0; the planted `ret` word performs the actual return.
            args = [uc.reg_read(_REG_CONSTS['x%d' % n]) for n in range(8)]
            self._calls.append((name, args))
            uc.reg_write(_REG_CONSTS['x0'], ret)

        return on_mock

    @staticmethod
    def _check_reg(reg, value, all_regs):
        if not isinstance(value, int) or value < 0:
            raise ValueError('register %s value %r is not a non-negative int'
                             % (reg, value))
        if reg == 'pc':
            raise ValueError('pc is not settable: call starts at its va')
        if reg in _REG_CONSTS:
            if value > _U64_MAX:
                raise ValueError('register %s value %#x does not fit 64 bits'
                                 % (reg, value))
        elif reg in _W_NAMES:
            if value > _U32_MAX:
                raise ValueError('register %s value %#x does not fit 32 bits'
                                 % (reg, value))
            if 'x' + reg[1:] in all_regs:
                raise ValueError('%s and %s name the same register'
                                 % (reg, 'x' + reg[1:]))
        else:
            raise ValueError('unknown register %r: call takes x0..x30 and sp'
                             ' (w0..w30 as zero-extending aliases)' % reg)


def assert_same(a, b, ignore=()):
    """Assert that two Lab runs of the same contract behaved identically.

    Compares exit, branch_target, x0..x18, x30, sp, calls and stores; pc is
    excluded because the two builds place their code at different
    addresses.  ignore names compared registers to leave out: the paired
    title scenarios feed the oracle and the unit different message ids
    (the islands' 0xC41 against the native 0xCB3), so the register that
    echoes that input legitimately differs there while every downstream
    effect must still match.  Every compared register key must be present
    on both sides: a key missing from both would otherwise compare None
    against None and pass silently.  Raises AssertionError naming the
    first differing field.
    """
    if a.exit != b.exit:
        raise AssertionError('exit differs: %r vs %r' % (a.exit, b.exit))
    if a.branch_target != b.branch_target:
        raise AssertionError('branch target differs: %s vs %s'
                             % (_hex(a.branch_target), _hex(b.branch_target)))
    skip = frozenset(ignore)
    for reg in _COMPARED_REGS:
        if reg in skip:
            continue
        if reg not in a.regs or reg not in b.regs:
            raise AssertionError('compared register %s is missing from one '
                                 'of the runs' % reg)
        if a.regs[reg] != b.regs[reg]:
            raise AssertionError('%s differs: %s vs %s'
                                 % (reg, _hex(a.regs[reg]),
                                    _hex(b.regs[reg])))
    if a.calls != b.calls:
        raise AssertionError('calls differ: %r vs %r' % (a.calls, b.calls))
    if a.stores != b.stores:
        raise AssertionError('stores differ: %r vs %r' % (a.stores, b.stores))
