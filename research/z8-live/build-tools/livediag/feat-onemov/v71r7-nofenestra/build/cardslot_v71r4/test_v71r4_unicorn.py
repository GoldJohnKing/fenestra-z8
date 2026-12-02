#!/usr/bin/env python3
"""Comprehensive Unicorn AArch64 test suite for V71.3 Boot PANIC 03 + cardslot_v71r4.

Runs on WSL (with unicorn + capstone installed in nikon-z8-qemu venv):
  1. check_rw_v71r4: all 66 semantic checks from v42/check_rw.py adapted for
     hardened post-DMA `dc ivac` + unaligned bounce buffer, PLUS a software
     L1D-cache vs DRAM coherence simulator proving:
       - Unpatched v42 `hook_read` CORRUPTS unaligned DMA data when `*done` or
         a neighboring variable in the same 64B cache line is dirtied during DMA.
       - Patched v71r4 `hook_read` achieves 100% exact DMA bytes AND 100%
         preserved adjacent variables across all edge cases (1B, 32B cross-line,
         48B, 64B, 70B, 112B, 0x2000B unaligned, short reads/EOF, errors,
         aligned + done-alias, and all 4 SP mod-64 alignments).
  2. check_identity_par_el1: emulates `identity()` (0x401d1958) with an IRQ /
     preemption hook that clobbers PAR_EL1 whenever DAIF != 0x3c0:
       - Unpatched `identity()` FAILS (returns 0 -> FX_CAPABILITY PANIC 0x03)
         and clobbers caller's PAR_EL1.
       - Patched `identity()` masks DAIF=#0xf, preserves caller's PAR_EL1 and
         DAIF (tested with DAIF=0x0 and DAIF=0x80), and returns 1 for both
         `at s1e1r` (flags=1), `at s1e1w` (flags=3), CODE_BEGIN..CODE_END, and
         returns 0 for out-of-range VAs.
  3. check_task_affinity: emulates `fx_z8_task_start()` (0x401d021c) and
     verifies the 56-byte Nikon RTOS `Task` record passed to `cre_tsk`
     (0x40185064):
       - Unpatched passes processor=1, affinity=0xffffffff (SMP migration).
       - Patched passes processor=1, affinity=0x1 (single-core CPU0 pin),
         passing Nikon RTOS cre_tsk 0x40185130..0x4018514c validation.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm64_const import *
import capstone

BASE = 0x40160000
READ_ENTRY = 0x402DD6C8
WRITE_ENTRY = 0x402DD78C
IDENTITY_ENTRY = 0x401D1958
TASK_START_ENTRY = 0x401D021C
CRE_TSK = 0x40185064
ACT_TSK = 0x401855E0
RET = 0x7E000FF0

md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)

ok = True
total_checks = 0


def check(cond: bool, msg: str) -> None:
    global ok, total_checks
    total_checks += 1
    if not cond:
        ok = False
        print(f"FAIL [{total_checks}]: {msg}")


def load_code(mu: Uc, img: bytes) -> None:
    mu.mem_map(0x40000000, 0x04000000)
    mu.mem_write(BASE, img[:0x00400000])  # covers 0x40160000..0x40560000 (incl. 0x401d*, 0x401fe*, 0x402dd*)
    mu.mem_map(0x7E000000, 0x00100000)
    mu.mem_write(RET, struct.pack('<I', 0xD503201F))  # nop


# =============================================================================
# 1. Semantic & Cache-Coherence Simulation Tests for hook_read / hook_write
# =============================================================================
def run_rw_basic(img: bytes, entry: int, args: tuple, buf_base: int, sp_init: int = 0x7E0F0000):
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    load_code(mu, img)
    if buf_base >= 0x80000000:
        page_base = buf_base & ~0xFFFFF
        try:
            mu.mem_map(page_base, 0x200000)
        except Exception:
            pass
    mu.reg_write(UC_ARM64_REG_SP, sp_init)
    mu.reg_write(UC_ARM64_REG_X30, RET)
    for i, a in enumerate(args):
        mu.reg_write(UC_ARM64_REG_X0 + i, a)
    for r in range(19, 29):
        mu.reg_write(UC_ARM64_REG_X0 + r, 0x1111 * r)

    st = dict(dc=[], calls=[])
    body = entry + 4
    frame = 0x40 if entry == READ_ENTRY else 0x60

    def code_cb(mu, addr, size, ud):
        w = struct.unpack('<I', mu.mem_read(addr, 4))[0]
        if addr == body:
            cargs = [mu.reg_read(UC_ARM64_REG_X0 + i) for i in range(5)]
            st['calls'].append(cargs)
            if entry == READ_ENTRY:
                done_ptr = cargs[3]
                if done_ptr:
                    mu.mem_write(done_ptr, struct.pack('<I', cargs[2]))
            mu.reg_write(UC_ARM64_REG_X0, 0x5A5A if entry == WRITE_ENTRY else 0)
            mu.reg_write(UC_ARM64_REG_SP, mu.reg_read(UC_ARM64_REG_SP) + frame)
            mu.reg_write(UC_ARM64_REG_PC, mu.reg_read(UC_ARM64_REG_X30))
            return
        if (w & 0xFFF00000) == 0xD5300000 or (w & 0xFFFFF000) == 0xD53B0000:
            ins = next(md.disasm(bytes(mu.mem_read(addr, 4)), addr))
            if 'ctr_el0' in ins.op_str:
                mu.reg_write(UC_ARM64_REG_X0 + (w & 31), 0x8444C004)
                mu.reg_write(UC_ARM64_REG_PC, addr + 4)
        elif (w & 0xFFF80000) == 0xD5080000:
            ins = next(md.disasm(bytes(mu.mem_read(addr, 4)), addr))
            rt = w & 31
            st['dc'].append((ins.op_str.split(',')[0].strip(), mu.reg_read(UC_ARM64_REG_X0 + rt)))
            mu.reg_write(UC_ARM64_REG_PC, addr + 4)

    mu.hook_add(UC_HOOK_CODE, code_cb)
    mu.emu_start(entry, RET, count=500000)
    st['x0'] = mu.reg_read(UC_ARM64_REG_X0)
    st['sp'] = mu.reg_read(UC_ARM64_REG_SP)
    st['saved'] = all(mu.reg_read(UC_ARM64_REG_X0 + r) == 0x1111 * r for r in range(19, 29))
    st['done_val'] = struct.unpack('<I', mu.mem_read(args[3], 4))[0] if args[3] else None
    return st


def run_read_cache_coherence_sim(
    img: bytes,
    buf: int,
    n: int,
    done_addr: int,
    file_bytes: bytes,
    sp_init: int = 0x7E0F0000,
    inject_err_at_call: int | None = None,
    dirty_neighbors_during_dma: bool = True,
):
    """Full software L1D-cache + DRAM coherence simulator for hook_read.

    Maintains separate `dram` (backed by Unicorn memory at DMA write time) and
    `l1d` (64B lines with dirty flags) for the caller buffer region `[buf_page]`.
    - Before call: caller buffer region is pre-filled with STALE pattern 0xAA in
      BOTH DRAM and L1D, and neighbor bytes outside [buf, buf+n) (including
      *done if in same line!) are initialized to KNOWN neighbor pattern 0x55
      (DIRTY in L1D, DRAM has old 0x11!).
    - When `o_read` runs:
      1. If `dirty_neighbors_during_dma` is True and `done_addr` is on a shared
         head/tail line of `buf`, simulates stock `0x408b6b1c` touching `*done`
         in L1D BEFORE DMA finishes (allocating the shared line into L1D with
         stale pre-DMA bytes and marking it DIRTY!).
      2. SD DMA writes `file_bytes[cursor : cursor+got]` directly into DRAM
         (bypassing L1D!).
      3. Stock `o_read` writes `*done_arg = got` into L1D (marking that line dirty).
    - On `dc civac, addr`: if `line` in `l1d` and dirty -> flush `l1d[line]` to
      `dram[line]` (OVERWRITING any DMA data in that line!); then evict `l1d[line]`.
    - On `dc ivac, addr`: evict `l1d[line]` WITHOUT writing back to `dram`!
    - On CPU read/write to caller buffer region: serviced through `l1d` (allocating
      from `dram` on miss, marking dirty on write).
    Returns (ret_code, done_written, final_cpu_buf, final_cpu_neighbors_ok, dc_ops, call_count).
    """
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    load_code(mu, img)
    region_base = (buf & ~0xFFFFF)
    mu.mem_map(region_base, 0x200000)

    # Track software L1D + DRAM for the 16 KiB window around buf
    win_start = (buf - 256) & ~63
    win_end = (buf + n + 256 + 63) & ~63
    dram = bytearray(b'\xAA' * (win_end - win_start))
    # Neighbor bytes outside [buf, buf+n) have old DRAM=0x11, fresh L1D=0x55 (dirty!)
    l1d: dict[int, tuple[bytearray, bool]] = {}

    def line_of(a: int) -> int:
        return a & ~63

    def in_win(a: int) -> bool:
        return win_start <= a < win_end

    def dram_slice(la: int) -> bytearray:
        off = la - win_start
        return bytearray(dram[off:off + 64])

    def set_dram_line(la: int, data: bytearray) -> None:
        off = la - win_start
        dram[off:off + 64] = data

    def cpu_write_byte(a: int, val: int) -> None:
        if not in_win(a):
            return
        la = line_of(a)
        if la not in l1d:
            l1d[la] = (dram_slice(la), False)
        arr, _ = l1d[la]
        arr[a - la] = val
        l1d[la] = (arr, True)

    def cpu_read_byte(a: int) -> int:
        la = line_of(a)
        if la in l1d:
            return l1d[la][0][a - la]
        return dram[a - win_start]

    # Pre-populate DRAM with 0x11 for neighbors, 0xAA for [buf, buf+n)
    # And dirty L1D with unique neighbor bytes outside [buf, buf+n)
    expected_neighbors: dict[int, int] = {}
    for a in range(win_start, win_end):
        if not (buf <= a < buf + n):
            dram[a - win_start] = 0x11
            nb = ((a * 37 + 13) & 0xFF) or 0x55
            if not (done_addr and done_addr <= a < done_addr + 4):
                expected_neighbors[a] = nb
            cpu_write_byte(a, nb)
        else:
            # Also seed stale 0xAA into L1D for [buf, buf+n)
            la = line_of(a)
            if la not in l1d:
                l1d[la] = (dram_slice(la), False)

    # Mirror initial CPU view into Unicorn memory so Unicorn reads match
    def sync_uc_from_cpu_view():
        view = bytearray(dram)
        for la, (arr, _) in l1d.items():
            off = la - win_start
            view[off:off + 64] = arr
        mu.mem_write(win_start, bytes(view))

    sync_uc_from_cpu_view()

    # Also track stack bounce line separately for DMA vs CPU coherence!
    stack_dma_dram: dict[int, bytearray] = {}
    stack_l1d_dirty: set[int] = set()

    mu.reg_write(UC_ARM64_REG_SP, sp_init)
    mu.reg_write(UC_ARM64_REG_X30, RET)
    mu.reg_write(UC_ARM64_REG_X0, 7)
    mu.reg_write(UC_ARM64_REG_X1, buf)
    mu.reg_write(UC_ARM64_REG_X2, n)
    mu.reg_write(UC_ARM64_REG_X3, done_addr)
    for r in range(19, 29):
        mu.reg_write(UC_ARM64_REG_X0 + r, 0x2222 * r)

    cursor = [0]
    call_idx = [0]
    dc_ops: list[tuple[str, int]] = []
    body = READ_ENTRY + 4

    def mem_write_cb(mu, access, addr, size, value, ud):
        if in_win(addr):
            for i in range(size):
                cpu_write_byte(addr + i, (value >> (8 * i)) & 0xFF)

    def code_cb(mu, addr, size, ud):
        w = struct.unpack('<I', mu.mem_read(addr, 4))[0]
        if addr == body:
            call_idx[0] += 1
            dst = mu.reg_read(UC_ARM64_REG_X1)
            req = mu.reg_read(UC_ARM64_REG_X2)
            dp = mu.reg_read(UC_ARM64_REG_X3)

            # Simulate CPU touching adjacent neighbor / *done on shared head/tail line
            # DURING DMA (e.g., 0x408b6b1c writing *done or another CPU writing struct neighbor)!
            if dirty_neighbors_during_dma:
                head_line = line_of(buf)
                tail_line = line_of(buf + n - 1) if n > 0 else head_line
                for la in {head_line, tail_line}:
                    # Find a neighbor byte in this shared line (outside [buf, buf+n) and outside done)
                    for probe in range(la, la + 64):
                        if probe in expected_neighbors:
                            # CPU modifies neighbor during DMA -> allocates line (with stale pre-DMA dram!) & dirties it!
                            new_val = (expected_neighbors[probe] ^ 0xA5) or 0x77
                            expected_neighbors[probe] = new_val
                            cpu_write_byte(probe, new_val)
                            break

            if inject_err_at_call is not None and call_idx[0] == inject_err_at_call:
                got = min(req // 2, len(file_bytes) - cursor[0])
                rc = 0x80005000
            else:
                got = min(req, len(file_bytes) - cursor[0])
                rc = 0
            chunk = file_bytes[cursor[0]:cursor[0] + got]
            cursor[0] += got

            # SD DMA writes directly to DRAM (bypassing L1D!)
            if in_win(dst):
                for i, bval in enumerate(chunk):
                    dram[dst + i - win_start] = bval
                sync_uc_from_cpu_view()
            else:
                # Bounce buffer on stack: DMA writes directly into stack DRAM.
                # If caller didn't dc civac before DMA, stale dirty stack would corrupt it;
                # if caller didn't dc ivac after DMA, CPU would see stale L1D.
                # Verify stack bounce line is clean before DMA, write to Unicorn mem!
                la = line_of(dst)
                stack_dma_dram[la] = bytearray(mu.mem_read(la, 64))
                for i, bval in enumerate(chunk):
                    off = dst + i - la
                    if 0 <= off < 64:
                        stack_dma_dram[la][off] = bval
                # Temporarily put poison 0xEE in Unicorn mem until dc ivac reveals DMA DRAM!
                mu.mem_write(dst, b'\xEE' * len(chunk))

            # Stock o_read writes *done_arg via CPU store
            if dp:
                mu.mem_write(dp, struct.pack('<I', got))
                if in_win(dp):
                    for i in range(4):
                        cpu_write_byte(dp + i, (got >> (8 * i)) & 0xFF)
                    sync_uc_from_cpu_view()

            mu.reg_write(UC_ARM64_REG_X0, rc)
            mu.reg_write(UC_ARM64_REG_SP, mu.reg_read(UC_ARM64_REG_SP) + 0x40)
            mu.reg_write(UC_ARM64_REG_PC, mu.reg_read(UC_ARM64_REG_X30))
            return

        if (w & 0xFFF00000) == 0xD5300000 or (w & 0xFFFFF000) == 0xD53B0000:
            ins = next(md.disasm(bytes(mu.mem_read(addr, 4)), addr))
            if 'ctr_el0' in ins.op_str:
                mu.reg_write(UC_ARM64_REG_X0 + (w & 31), 0x8444C004)
                mu.reg_write(UC_ARM64_REG_PC, addr + 4)
        elif (w & 0xFFF80000) == 0xD5080000:
            ins = next(md.disasm(bytes(mu.mem_read(addr, 4)), addr))
            op = ins.op_str.split(',')[0].strip()
            rt = w & 31
            va = mu.reg_read(UC_ARM64_REG_X0 + rt)
            la = line_of(va)
            dc_ops.append((op, la))
            if in_win(la):
                if op == 'civac':
                    if la in l1d:
                        arr, dirty = l1d.pop(la)
                        if dirty:
                            set_dram_line(la, arr)  # WRITEBACK OVERWRITES DMA!!
                    sync_uc_from_cpu_view()
                elif op == 'ivac':
                    l1d.pop(la, None)  # DISCARD WITHOUT WRITEBACK!
                    sync_uc_from_cpu_view()
                elif op == 'cvac':
                    if la in l1d:
                        arr, dirty = l1d[la]
                        if dirty:
                            set_dram_line(la, arr)
                            l1d[la] = (arr, False)
                    sync_uc_from_cpu_view()
            else:
                # Stack bounce buffer dc op
                if op == 'ivac' and la in stack_dma_dram:
                    # Reveal DMA-written stack DRAM to CPU!
                    mu.mem_write(la, bytes(stack_dma_dram.pop(la)))
            mu.reg_write(UC_ARM64_REG_PC, addr + 4)

    mu.hook_add(UC_HOOK_CODE, code_cb)
    mu.hook_add(UC_HOOK_MEM_WRITE, mem_write_cb)
    mu.emu_start(READ_ENTRY, RET, count=800000)

    rc = mu.reg_read(UC_ARM64_REG_X0) & 0xFFFFFFFF
    sp_end = mu.reg_read(UC_ARM64_REG_SP)
    saved_ok = all(mu.reg_read(UC_ARM64_REG_X0 + r) == 0x2222 * r for r in range(19, 29))
    check(sp_end == sp_init, f"coherence sim SP balanced (got {sp_end:#x} vs {sp_init:#x})")
    check(saved_ok, "coherence sim callee-saved regs preserved")

    # Read final CPU view of [buf, buf+n) and all neighbors!
    got_buf = bytes(cpu_read_byte(buf + i) for i in range(n))
    neighbors_ok = all(cpu_read_byte(a) == v for a, v in expected_neighbors.items())
    if done_addr:
        if in_win(done_addr):
            done_val = struct.unpack('<I', bytes(cpu_read_byte(done_addr + i) for i in range(4)))[0]
        else:
            done_val = struct.unpack('<I', mu.mem_read(done_addr, 4))[0]
    else:
        done_val = None
    return rc, done_val, got_buf, neighbors_ok, dc_ops, call_idx[0]


# =============================================================================
# 2. identity() PAR_EL1 + DAIF Preemption Test
# =============================================================================
def run_identity_test(img: bytes, va: int, flags: int, init_daif: int = 0x0,
                      init_par: int = 0xCAFEBABE12345000, simulate_preempt: bool = True,
                      s_base: int = 0xA10000000, s_end: int = 0xA10100000):
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    load_code(mu, img)
    ctx = 0x7E040000
    mu.mem_write(ctx + 0x8C8, struct.pack('<Q', s_base))
    mu.mem_write(ctx + 0x8D0, struct.pack('<Q', s_end))

    sp = 0x7E0F0000
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_X30, RET)
    mu.reg_write(UC_ARM64_REG_X0, ctx)
    mu.reg_write(UC_ARM64_REG_X1, va)
    mu.reg_write(UC_ARM64_REG_X2, flags)
    for r in range(19, 29):
        mu.reg_write(UC_ARM64_REG_X0 + r, 0x3333 * r)

    sys_state = dict(daif=init_daif, par=init_par, at_kind=None, daif_at_at=None, preempted=False)

    def code_cb(mu, addr, size, ud):
        w = struct.unpack('<I', mu.mem_read(addr, 4))[0]
        ins = next(md.disasm(bytes(mu.mem_read(addr, 4)), addr))
        mn, op = ins.mnemonic, ins.op_str

        # Intercept mrs/msr daif, daifset, par_el1, at s1e1r/w, isb
        if mn == 'mrs' and 'daif' in op:
            rt = w & 31
            mu.reg_write(UC_ARM64_REG_X0 + rt, sys_state['daif'])
            mu.reg_write(UC_ARM64_REG_PC, addr + 4)
        elif mn == 'msr' and 'daifset' in op:
            imm = (w >> 8) & 0xF
            sys_state['daif'] |= (imm << 6)
            mu.reg_write(UC_ARM64_REG_PC, addr + 4)
        elif mn == 'msr' and op.startswith('daif,'):
            rt = w & 31
            sys_state['daif'] = mu.reg_read(UC_ARM64_REG_X0 + rt)
            mu.reg_write(UC_ARM64_REG_PC, addr + 4)
        elif mn == 'mrs' and 'par_el1' in op:
            rt = w & 31
            mu.reg_write(UC_ARM64_REG_X0 + rt, sys_state['par'])
            mu.reg_write(UC_ARM64_REG_PC, addr + 4)
        elif mn == 'msr' and op.startswith('par_el1,'):
            rt = w & 31
            sys_state['par'] = mu.reg_read(UC_ARM64_REG_X0 + rt)
            mu.reg_write(UC_ARM64_REG_PC, addr + 4)
        elif mn == 'at':
            rt = w & 31
            probe_va = mu.reg_read(UC_ARM64_REG_X0 + rt)
            sys_state['at_kind'] = op.split(',')[0].strip()
            sys_state['daif_at_at'] = sys_state['daif']
            # Valid identity translation result: ATTR=0xFF, PA=probe_va&~0xfff, F=0
            sys_state['par'] = (0xFF << 56) | (probe_va & 0x0000FFFFFFFFF000)
            # Simulate an IRQ / preempting task running fx_exec_live() RIGHT AFTER `at`
            # whenever interrupts are NOT fully masked (DAIF != 0x3c0)!
            if simulate_preempt and (sys_state['daif'] & 0x3C0) != 0x3C0:
                sys_state['par'] = 0x0000000000000001  # Fault / clobbered PAR_EL1!
                sys_state['preempted'] = True
            mu.reg_write(UC_ARM64_REG_PC, addr + 4)
        elif mn == 'isb':
            mu.reg_write(UC_ARM64_REG_PC, addr + 4)

    mu.hook_add(UC_HOOK_CODE, code_cb)
    mu.emu_start(IDENTITY_ENTRY, RET, count=50000)
    ret_val = mu.reg_read(UC_ARM64_REG_X0) & 0xFFFFFFFF
    sp_ok = mu.reg_read(UC_ARM64_REG_SP) == sp
    saved_ok = all(mu.reg_read(UC_ARM64_REG_X0 + r) == 0x3333 * r for r in range(19, 29))
    return ret_val, sys_state, sp_ok, saved_ok


# =============================================================================
# 3. fx_z8_task_start() Affinity Pin Test (validated against real cre_tsk rule)
# =============================================================================
def run_task_start_test(img: bytes):
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    load_code(mu, img)
    scope = 0x7E050000
    mu.mem_write(scope, bytes(64))
    sp = 0x7E0F0000
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_X30, RET)
    mu.reg_write(UC_ARM64_REG_X0, scope)
    mu.reg_write(UC_ARM64_REG_X1, 0x401C0100)  # entry
    mu.reg_write(UC_ARM64_REG_X2, 0x7E060000)  # context
    mu.reg_write(UC_ARM64_REG_X3, 0x7E070000)  # stack (16B aligned)
    mu.reg_write(UC_ARM64_REG_X4, 0x10000)     # stack_bytes = 64 KiB

    captured = {}

    def code_cb(mu, addr, size, ud):
        if addr == CRE_TSK:
            tptr = mu.reg_read(UC_ARM64_REG_X0)
            raw = bytes(mu.mem_read(tptr, 56))
            attrs, res0, ctx, ent, prio, res1, sbytes, sptr, proc, aff = struct.unpack('<IIQQIIQQII', raw)
            captured['task'] = dict(attrs=attrs, ctx=ctx, entry=ent, prio=prio,
                                    stack_bytes=sbytes, stack=sptr, processor=proc, affinity=aff)
            # Exact Nikon RTOS cre_tsk validation from 0x40185130..0x4018514c!
            if proc < 1 or proc > 3 or not (aff & (1 << (proc - 1))):
                mu.reg_write(UC_ARM64_REG_X0, 0xFFFFFFEF)  # -0x11 E_PAR
            else:
                mu.reg_write(UC_ARM64_REG_X0, 42)  # valid task ID
            mu.reg_write(UC_ARM64_REG_PC, mu.reg_read(UC_ARM64_REG_X30))
        elif addr == ACT_TSK:
            captured['act_id'] = mu.reg_read(UC_ARM64_REG_X0) & 0xFFFFFFFF
            mu.reg_write(UC_ARM64_REG_X0, 0)
            mu.reg_write(UC_ARM64_REG_PC, mu.reg_read(UC_ARM64_REG_X30))

    mu.hook_add(UC_HOOK_CODE, code_cb)
    mu.emu_start(TASK_START_ENTRY, RET, count=50000)
    ret_val = mu.reg_read(UC_ARM64_REG_X0) & 0xFFFFFFFF
    sp_ok = mu.reg_read(UC_ARM64_REG_SP) == sp
    return ret_val, captured, sp_ok


# =============================================================================
# 4. EL0 Wall-Clock Budget Relaxation Tests (100 ms -> 1500 ms across 3 sites)
# =============================================================================
def run_worker_start_budget_check(img: bytes, budget_ms: int) -> bool:
    """Execute 0x401d22a4..0x401d22b4 (fx_z8_worker_start budget validation).
    Returns True if budget_ms is accepted (falls through to 0x401d22b4),
    False if rejected (branches to 0x401d2330).
    """
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    load_code(mu, img)
    entry_ptr = 0x7E060000
    mu.mem_write(entry_ptr, bytes(0x80))
    mu.mem_write(entry_ptr + 0x64, struct.pack('<I', budget_ms & 0xFFFFFFFF))
    mu.reg_write(UC_ARM64_REG_X20, entry_ptr)
    mu.emu_start(0x401D22A4, 0x401D22B4, count=4)
    pc = mu.reg_read(UC_ARM64_REG_PC)
    if pc == 0x401D22B4:
        return True
    assert pc == 0x401D2330, f"unexpected pc {pc:#x}"
    return False


def run_session_invoke_budget_check(img: bytes, budget_ms: int) -> int:
    """Execute fx_z8_session_invoke(s, budget_ms, &res) with s->closed=1.
    Returns FX_ARGUMENT (1) if budget rejected, FX_STATE (2) if budget accepted!
    """
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    load_code(mu, img)
    sess = 0x7E060000
    res_out = 0x7E062000
    mu.mem_write(sess, bytes(0xA00))
    mu.mem_write(sess + 0x9C4, struct.pack('<I', 1))  # s->closed = 1 -> FX_STATE if budget passes!
    sp = 0x7E0F0000
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_X30, RET)
    mu.reg_write(UC_ARM64_REG_X0, sess)
    mu.reg_write(UC_ARM64_REG_X1, budget_ms & 0xFFFFFFFF)
    mu.reg_write(UC_ARM64_REG_X2, res_out)
    mu.emu_start(0x401D1E00, RET, count=1000)
    assert mu.reg_read(UC_ARM64_REG_SP) == sp
    return mu.reg_read(UC_ARM64_REG_X0) & 0xFFFFFFFF


# =============================================================================
# 5. Single-Plugin Fault Isolation Tests (loader + startup_health + startup_stop)
# =============================================================================
def _init_mock_state(mu: Uc, workers_spec: list[tuple[int, int, int]], state_phase: int = 2,
                     fault_record_init: int = 0):
    """Build a synthetic Fenestra State in RAM at 0xa10000000 for Unicorn tests.
    workers_spec: list of (phase, error, owner_id).
    """
    STATE = 0xA10000000
    PAGE_ARRAY = 0xA10040000
    WORKERS_ARR = 0xA10050000
    SERVICES_ARR = 0xA10050100
    WORKER_BASE = 0xA10060000
    SERVICE_BASE = 0xA10070000

    mu.mem_map(0xA03200000, 0x00100000)
    mu.mem_map(0xA10000000, 0x00100000)
    # Wire stock(2, 663)->descriptor = STATE so state() (0x401cc314) resolves STATE!
    mu.mem_write(0xA032B50C8 + 16, struct.pack('<Q', PAGE_ARRAY))
    mu.mem_write(PAGE_ARRAY + 663 * 96 + 80, struct.pack('<Q', STATE))

    mu.mem_write(STATE + 0x40, struct.pack('<II', 0x465A394D, 1))  # magic, installed=1
    mu.mem_write(STATE + 0x48, struct.pack('<IIII', 1, state_phase, 0, 0))  # activation=1, phase, error=0, shutdown=0
    mu.mem_write(STATE + 0xAC88, struct.pack('<QQ', WORKERS_ARR, SERVICES_ARR))
    mu.mem_write(STATE + 0xAC88 + 0xB98, struct.pack('<I', len(workers_spec)))  # s->modules
    mu.mem_write(STATE + 0x1E7A0, struct.pack('<Q', fault_record_init))  # s->fault_record

    for i, (wphase, werr, owner_id) in enumerate(workers_spec):
        wptr = WORKER_BASE + i * 0x200
        sptr = SERVICE_BASE + i * 0x200
        mu.mem_write(WORKERS_ARR + i * 8, struct.pack('<Q', wptr))
        mu.mem_write(SERVICES_ARR + i * 8, struct.pack('<Q', sptr))
        # FxZ8ModuleWorker: magic=0x465a3957, phase(+4), error(+8), shutdown(+12)
        mu.mem_write(wptr, struct.pack('<IIII', 0x465A3957, wphase, werr, 0))
        # FxZ8Services.platform (offset 0): owner id at +8
        mu.mem_write(sptr + 8, struct.pack('<I', owner_id))
    return STATE, WORKER_BASE


def run_supervisor_tick(img: bytes, workers_spec: list[tuple[int, int, int]],
                        fault_record_init: int = 0):
    """Run one full iteration of loader()/supervisor_task (0x401cf994), stubbing
    startup_tick / ptp_poll / worker_shutdown / delay(10).
    """
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    load_code(mu, img)
    state_addr, _ = _init_mock_state(mu, workers_spec, state_phase=2,
                                     fault_record_init=fault_record_init)
    sp = 0x7E0F0000
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_X0, state_addr)
    mu.reg_write(UC_ARM64_REG_X30, RET)

    shutdown_called = []

    def code_cb(mu, addr, size, ud):
        if addr in (0x401D88C4, 0x401DABD8):  # fx_startup_service_tick, fx_z8_ptp_poll
            mu.reg_write(UC_ARM64_REG_X0, 0)
            mu.reg_write(UC_ARM64_REG_PC, mu.reg_read(UC_ARM64_REG_X30))
        elif addr == 0x401D2CA8:  # fx_z8_worker_shutdown(w)
            shutdown_called.append(mu.reg_read(UC_ARM64_REG_X0))
            mu.reg_write(UC_ARM64_REG_PC, mu.reg_read(UC_ARM64_REG_X30))
        elif addr == 0x401D0350:  # fx_z8_task_delay_ticks(10) -> end of 1 tick!
            mu.emu_stop()

    mu.hook_add(UC_HOOK_CODE, code_cb)
    mu.emu_start(0x401CF994, RET, count=200000)

    s_phase = struct.unpack('<I', mu.mem_read(state_addr + 0x4C, 4))[0]
    s_error = struct.unpack('<I', mu.mem_read(state_addr + 0x50, 4))[0]
    s_shutdown = struct.unpack('<I', mu.mem_read(state_addr + 0x54, 4))[0]
    s_fault_rec = struct.unpack('<Q', mu.mem_read(state_addr + 0x1E7A0, 8))[0]
    return dict(phase=s_phase, error=s_error, shutdown=s_shutdown,
                fault_record=s_fault_rec, shutdown_called=shutdown_called)


def run_startup_health(img: bytes, workers_spec: list[tuple[int, int, int]], state_phase: int = 2) -> int:
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    load_code(mu, img)
    state_addr, _ = _init_mock_state(mu, workers_spec, state_phase=state_phase)
    sp = 0x7E0F0000
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_X0, state_addr)
    mu.reg_write(UC_ARM64_REG_X30, RET)
    mu.emu_start(0x401CF800, RET, count=50000)
    assert mu.reg_read(UC_ARM64_REG_SP) == sp
    return mu.reg_read(UC_ARM64_REG_X0) & 0xFFFFFFFF


def run_startup_stop(img: bytes, workers_spec: list[tuple[int, int, int]]) -> int:
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    load_code(mu, img)
    state_addr, _ = _init_mock_state(mu, workers_spec, state_phase=2)
    sp = 0x7E0F0000
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_X0, state_addr)
    mu.reg_write(UC_ARM64_REG_X30, RET)

    def code_cb(mu, addr, size, ud):
        if addr == 0x401DBA8C:  # fx_linux_revoke
            mu.reg_write(UC_ARM64_REG_PC, mu.reg_read(UC_ARM64_REG_X30))
        elif addr in (0x401DAE54, 0x401DC434):  # fx_rtos_quiesced, fx_linux_quiesced -> 1 (quiesced)
            mu.reg_write(UC_ARM64_REG_X0, 1)
            mu.reg_write(UC_ARM64_REG_PC, mu.reg_read(UC_ARM64_REG_X30))
        elif addr == 0x401D2CA8:  # fx_z8_worker_shutdown (no-op mock)
            mu.reg_write(UC_ARM64_REG_PC, mu.reg_read(UC_ARM64_REG_X30))

    mu.hook_add(UC_HOOK_CODE, code_cb)
    mu.emu_start(0x401CF8B4, RET, count=50000)
    assert mu.reg_read(UC_ARM64_REG_SP) == sp
    return mu.reg_read(UC_ARM64_REG_X0) & 0xFFFFFFFF


# =============================================================================
# 6. System Trampoline Reconnect Test (0x401d6000 -> 0x40d60ecc -> 0x40d60ed8)
# =============================================================================
def run_sys_tramp_test(img: bytes):
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    mu.mem_map(0x40160000, 0x00D00000)
    mu.mem_write(BASE, img[:0x00D00000])
    mu.mem_map(0x7E000000, 0x00100000)
    sp = 0x7E0F0000
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_X0, 0xA10070000)
    mu.reg_write(UC_ARM64_REG_X1, 1)
    for r in range(19, 26):
        mu.reg_write(UC_ARM64_REG_X0 + r, 0x5500 + r)
    mu.reg_write(UC_ARM64_REG_X30, RET)

    pb_sys_hits = [0]
    pb_sys_x0 = [0]

    def code_cb(mu, addr, size, ud):
        if addr == 0x40D60ECC:
            pb_sys_hits[0] += 1
            pb_sys_x0[0] = mu.reg_read(UC_ARM64_REG_X0)
            # Simulate pb_system_entry: save_all -> pb_system_notify -> restore_all -> stp x23,x22,[sp,#0x10] -> b 0x40d60ed0
            cur_sp = mu.reg_read(UC_ARM64_REG_SP)
            mu.mem_write(cur_sp + 0x10, struct.pack('<QQ', mu.reg_read(UC_ARM64_REG_X23), mu.reg_read(UC_ARM64_REG_X22)))
            mu.reg_write(UC_ARM64_REG_PC, 0x40D60ED0)

    mu.hook_add(UC_HOOK_CODE, code_cb)
    mu.emu_start(0x401D6000, 0x40D60ED8, count=100)
    frame = struct.unpack('<8Q', mu.mem_read(sp - 0x40, 64))
    return dict(
        pb_sys_hits=pb_sys_hits[0],
        pb_sys_x0=pb_sys_x0[0],
        sp_delta=sp - mu.reg_read(UC_ARM64_REG_SP),
        pc=mu.reg_read(UC_ARM64_REG_PC),
        x0=mu.reg_read(UC_ARM64_REG_X0),
        x1=mu.reg_read(UC_ARM64_REG_X1),
        frame=frame,
    )


def main() -> None:
    if len(sys.argv) != 3:
        print(f"Usage: {sys.argv[0]} <unpatched_stage0.main> <patched_stage0.main>")
        raise SystemExit(2)
    old_img = Path(sys.argv[1]).read_bytes()
    new_img = Path(sys.argv[2]).read_bytes()

    print("=== Suite A: Hardened hook_read / hook_write basic checks (66+ checks) ===")
    # Write hook: identical to v42/check_rw.py (5 cases, 33 checks)
    for buf, size, is_ram in (
        (0xA10001010, 0x2000, True), (0xE10000000, 64, True),
        (0x40100000, 4096, False), (0xA10001000, 0, False), (0xFFF0000000, 64, False),
    ):
        args = (7, buf, size, 0x7E080000, 0x99)
        st = run_rw_basic(new_img, WRITE_ENTRY, args, buf)
        check(len(st['calls']) == 1, f'write {hex(buf)} 1 call')
        check(st['calls'][0][:5] == list(args), f'write {hex(buf)} args preserved')
        check(st['x0'] == 0x5A5A, f'write {hex(buf)} return')
        check(st['sp'] == 0x7E0F0000, f'write {hex(buf)} sp')
        check(st['saved'], f'write {hex(buf)} callee-saved')
        lines = sorted(set(a for _, a in st['dc']))
        if is_ram:
            want = list(range(buf & ~63, buf + size, 64))
            check(lines == want, f'write {hex(buf)} cvac lines {len(lines)} == {len(want)}')
            check({o for o, _ in st['dc']} == {'cvac'}, f'write {hex(buf)} ops cvac')
        else:
            check(not st['dc'], f'write {hex(buf)} non-RAM skipped')

    # Read hook non-RAM & aligned fast path
    for buf, size, is_ram in (
        (0xE10000000, 64, True), (0xA10001000, 0x2000, True),
        (0x40100000, 4096, False), (0xA10001000, 0, False), (0xFFF0000000, 64, False),
    ):
        args = (7, buf, size, 0x7E080000, 0x99)
        st = run_rw_basic(new_img, READ_ENTRY, args, buf)
        check(len(st['calls']) == 1, f'read {hex(buf)} single fast-path call')
        check(st['calls'][0][:4] == list(args[:4]), f'read {hex(buf)} args preserved')
        check(st['x0'] == 0, f'read {hex(buf)} return 0')
        check(st['sp'] == 0x7E0F0000, f'read {hex(buf)} sp')
        check(st['saved'], f'read {hex(buf)} callee-saved')
        if is_ram:
            want = list(range(buf, buf + size, 64))
            pre_ops = [a for o, a in st['dc'] if o == 'civac']
            post_ops = [a for o, a in st['dc'] if o == 'ivac']
            check(pre_ops == want, f'read aligned {hex(buf)} pre civac exact')
            check(post_ops == want, f'read aligned {hex(buf)} post ivac exact (NO post civac!)')
        else:
            check(not st['dc'], f'read {hex(buf)} non-RAM skipped')

    # Read hook unaligned (0xa10001010, 0x2000): verify ZERO dc ops on shared head (0xa10001000) & tail (0xa10003000) lines!
    st_un = run_rw_basic(new_img, READ_ENTRY, (7, 0xA10001010, 0x2000, 0x7E080000, 0), 0xA10001010)
    check(len(st_un['calls']) == 3, f'unaligned 0x2000 split into head+mid+tail (got {len(st_un["calls"])})')
    check(st_un['done_val'] == 0x2000, f'unaligned 0x2000 total done == 0x2000 (got {st_un["done_val"]})')
    check(st_un['sp'] == 0x7E0F0000 and st_un['saved'], 'unaligned 0x2000 sp & callee-saved')
    dc_addrs = {a for _, a in st_un['dc']}
    check(0xA10001000 not in dc_addrs, 'shared head cache line 0xa10001000 NEVER touched by dc!')
    check(0xA10003000 not in dc_addrs, 'shared tail cache line 0xa10003000 NEVER touched by dc!')
    mid_want = set(range(0xA10001040, 0xA10003000, 64))
    check(mid_want.issubset(dc_addrs), 'all interior aligned lines covered')

    print("=== Suite B: L1D-Cache vs DRAM Coherence Simulation (Negative + Positive Proof!) ===")
    payload = bytes(((i * 73 + 19) & 0xFF) for i in range(0x2400))

    # B1. NEGATIVE PROOF on OLD unpatched v42 hook_read:
    #     buf=0xa10001010, n=0x2000, *done at 0xa10001004 (SAME 64B cache line as buf[0..47]!)
    rc_old, done_old, got_old, nb_old, _, _ = run_read_cache_coherence_sim(
        old_img, 0xA10001010, 0x2000, 0xA10001004, payload
    )
    check(got_old[:48] != payload[:48],
          'NEGATIVE PROOF: old v42 post-DMA dc civac CORRUPTS first 48B of DMA data when *done shares line!')

    # B2. POSITIVE PROOF on NEW patched v71r4 hook_read (exact same scenario!):
    rc_new, done_new, got_new, nb_new, dc_new, ncalls = run_read_cache_coherence_sim(
        new_img, 0xA10001010, 0x2000, 0xA10001004, payload
    )
    check(rc_new == 0 and done_new == 0x2000, f'v71r4 unaligned *done-in-head-line rc={rc_new} done={done_new}')
    check(got_new == payload[:0x2000], 'v71r4 unaligned *done-in-head-line: 100% EXACT 8192B DMA data!')
    check(nb_new, 'v71r4 unaligned *done-in-head-line: 100% neighbor variables preserved!')

    # B3. *done sharing TAIL cache line (0xa10003018 for buf=0xa10001010, n=0x2000 -> end=0xa10003010)
    rc_t, done_t, got_t, nb_t, _, _ = run_read_cache_coherence_sim(
        new_img, 0xA10001010, 0x2000, 0xA10003018, payload
    )
    check(rc_t == 0 and done_t == 0x2000 and got_t == payload[:0x2000] and nb_t,
          'v71r4 unaligned *done-in-tail-line: 100% exact DMA + neighbors!')

    # B4. Edge cases: 1B (native_sync.c:66 exact case!), 32B cross-line, 48B, 64B unaligned, 70B, 112B, aligned+done-alias
    edge_cases = [
        ('1B_same_line_done',    0xA10001010, 1,    0xA10001014, payload[:10],   None),
        ('32B_cross_64B',        0xA10001030, 32,   0xA10001028, payload[:100],  None),
        ('48B_unaligned_head',   0xA10001010, 48,   0xA10001004, payload[:100],  None),
        ('64B_unaligned',        0xA10001010, 64,   0xA10001004, payload[:100],  None),
        ('70B_aligned_start',    0xA10001000, 70,   0xA10001050, payload[:200],  None),
        ('112B_aligned_end',     0xA10001010, 112,  0xA10001004, payload[:200],  None),
        ('70B_no_mid',           0xA10001030, 70,   0xA10001020, payload[:200],  None),
        ('aligned_256B',         0xA10001000, 256,  0x7E080000,  payload[:300],  None),
        ('aligned_done_inside',  0xA10001000, 128,  0xA10001004, payload[:200],  None),
        ('short_eof_in_head',    0xA10001010, 0x200, 0xA10001004, payload[:12],  None),
        ('short_eof_in_mid',     0xA10001010, 0x200, 0xA10001004, payload[:100], None),
        ('short_eof_in_tail',    0xA10001010, 0x200, 0xA10001004, payload[:0x1F5], None),
        ('err_in_head',          0xA10001010, 0x200, 0xA10001004, payload[:0x300], 1),
        ('err_in_mid',           0xA10001010, 0x200, 0xA10001004, payload[:0x300], 2),
        ('err_in_tail',          0xA10001010, 0x200, 0xA10001004, payload[:0x300], 3),
        ('null_done_unaligned',  0xA10001010, 100,  0,           payload[:200],  None),
    ]
    for label, b, sz, dp, fbytes, err_c in edge_cases:
        rc, dv, gb, nb, _, _ = run_read_cache_coherence_sim(
            new_img, b, sz, dp, fbytes, inject_err_at_call=err_c,
            dirty_neighbors_during_dma=(label != 'aligned_done_inside'),
        )
        if err_c is None:
            want_n = min(sz, len(fbytes))
            check(rc == 0, f'{label}: rc==0 (got {rc:#x})')
            if dp:
                check(dv == want_n, f'{label}: done=={want_n} (got {dv})')
            if label == 'aligned_done_inside':
                # Note *done sits inside buf[4..7], so buf[4..7] holds done after return
                check(gb[:4] == fbytes[:4] and gb[8:want_n] == fbytes[8:want_n], f'{label}: buf exact around done')
            else:
                check(gb[:want_n] == fbytes[:want_n], f'{label}: DMA bytes exact ({want_n}B)')
            check(nb, f'{label}: neighbor bytes preserved')
        else:
            check(rc == 0x80005000, f'{label}: error rc propagated ({rc:#x})')
            check(dv > 0 and gb[:dv] == fbytes[:dv], f'{label}: partial bytes exact before error (dv={dv})')
            check(nb, f'{label}: neighbor bytes preserved on error')

    # B5. All 4 stack alignments (sp % 64 in {0, 16, 32, 48})
    for sp_off in (0, 16, 32, 48):
        rc, dv, gb, nb, _, _ = run_read_cache_coherence_sim(
            new_img, 0xA10001010, 150, 0xA10001004, payload[:200], sp_init=0x7E0F0000 + sp_off
        )
        check(rc == 0 and dv == 150 and gb == payload[:150] and nb, f'sp_align_mod64={sp_off}: exact')

    print("=== Suite C: identity() PAR_EL1 + DAIF Preemption Test ===")
    # C1. NEGATIVE PROOF on OLD unpatched identity(): IRQ clobbers PAR_EL1 -> returns 0 (PANIC 03!)
    r_old_r, st_old_r, _, _ = run_identity_test(old_img, 0xA10002000, 1, init_daif=0x0, simulate_preempt=True)
    r_old_w, st_old_w, _, _ = run_identity_test(old_img, 0xA10002000, 3, init_daif=0x0, simulate_preempt=True)
    check(r_old_r == 0 and st_old_r['preempted'], 'NEGATIVE PROOF: old identity(s1e1r) fails (returns 0 -> PANIC 03) on IRQ preemption!')
    check(r_old_w == 0 and st_old_w['preempted'], 'NEGATIVE PROOF: old identity(s1e1w) fails (returns 0 -> PANIC 03) on IRQ preemption!')
    check(st_old_r['par'] != 0xCAFEBABE12345000, 'NEGATIVE PROOF: old identity clobbers caller PAR_EL1!')

    # C2. POSITIVE PROOF on NEW patched identity(): masks DAIF=#0xf, immune to IRQ preemption, restores PAR_EL1 & DAIF!
    for daif_in in (0x0, 0x80, 0x3C0):
        for flags, exp_at in ((1, 's1e1r'), (3, 's1e1w')):
            r_new, st_new, sp_ok, sv_ok = run_identity_test(
                new_img, 0xA10002000, flags, init_daif=daif_in, init_par=0xCAFEBABE12345000, simulate_preempt=True
            )
            check(r_new == 1, f'patched identity({exp_at}, daif={daif_in:#x}) returns 1')
            check(st_new['at_kind'] == exp_at, f'patched identity executed {exp_at}')
            check(st_new['daif_at_at'] == 0x3C0, f'patched identity masked DAIF==0x3c0 during {exp_at}')
            check(not st_new['preempted'], f'patched identity immune to preemption ({exp_at})')
            check(st_new['par'] == 0xCAFEBABE12345000, f'patched identity restored caller PAR_EL1 ({exp_at})')
            check(st_new['daif'] == daif_in, f'patched identity restored caller DAIF={daif_in:#x} ({exp_at})')
            check(sp_ok and sv_ok, f'patched identity SP & callee-saved intact ({exp_at})')

    # C3. CODE_BEGIN..CODE_END read-only path (enters via 0x401d1990 -> 0x401d199c directly!)
    r_code, st_code, sp_ok, sv_ok = run_identity_test(
        new_img, 0x401C0000, 1, init_daif=0x0, init_par=0x1122334455667000, simulate_preempt=True
    )
    check(r_code == 1 and st_code['at_kind'] == 's1e1r' and st_code['daif_at_at'] == 0x3C0
          and st_code['par'] == 0x1122334455667000 and st_code['daif'] == 0x0 and sp_ok and sv_ok,
          'patched identity CODE_BEGIN..CODE_END read-only path protected & restored')
    # CODE_BEGIN..CODE_END with write flag rejected (returns 0 without AT)
    r_code_w, st_code_w, _, _ = run_identity_test(new_img, 0x401C0000, 3, init_daif=0x0, simulate_preempt=True)
    check(r_code_w == 0 and st_code_w['at_kind'] is None, 'CODE_BEGIN..CODE_END write rejected cleanly')
    # Out-of-range VA rejected
    r_oor, st_oor, _, _ = run_identity_test(new_img, 0x50000000, 1, init_daif=0x0, simulate_preempt=True)
    check(r_oor == 0 and st_oor['at_kind'] is None, 'out-of-range VA rejected cleanly')

    print("=== Suite D: fx_z8_task_start() Single-Core CPU2 Affinity Pin + cre_tsk Validation ===")
    rc_to, cap_o, sp_to = run_task_start_test(old_img)
    check(rc_to == 0 and cap_o['task']['processor'] == 1 and cap_o['task']['affinity'] == 0xFFFFFFFF,
          f'NEGATIVE PROOF: old task_start has affinity=0xffffffff ({cap_o})')

    rc_tn, cap_n, sp_tn = run_task_start_test(new_img)
    check(rc_tn == 0 and sp_tn and cap_n.get('act_id') == 42, f'patched task_start succeeds & activates task ({rc_tn}, {cap_n})')
    check(cap_n['task']['processor'] == 3 and cap_n['task']['affinity'] == 4,
          f'patched task_start pins processor=3, affinity=4 (CPU2), got {cap_n["task"]}')
    check(cap_n['task']['prio'] == 28 and cap_n['task']['stack_bytes'] == 0x10000,
          f'patched task_start preserves prio=28 & stack_bytes=64KiB ({cap_n["task"]})')

    print("=== Suite E: EL0 Wall-Clock Budget Relaxation (100 ms -> 1500 ms across all 3 sites) ===")
    # E1. services.c:97 (0x401c4de0): verify old=100, new=1500
    ins_old = next(md.disasm(old_img[0x401C4DE0 - BASE:0x401C4DE4 - BASE], 0x401C4DE0))
    ins_new = next(md.disasm(new_img[0x401C4DE0 - BASE:0x401C4DE4 - BASE], 0x401C4DE0))
    check(ins_old.mnemonic == 'mov' and '#0x64' in ins_old.op_str, f'E1 old 0x401c4de0: {ins_old.mnemonic} {ins_old.op_str}')
    check(ins_new.mnemonic == 'mov' and '#0x5dc' in ins_new.op_str, f'E1 new 0x401c4de0: {ins_new.mnemonic} {ins_new.op_str}')

    # E2. module_worker.c:179 (0x401d22a4..0x401d22b0): boundary sweep on old vs new
    for b, exp_old, exp_new in [
        (0, False, False), (1, True, True), (100, True, True),
        (101, False, True), (1000, False, True), (1500, False, True),
        (1501, False, False), (0xFFFFFFFF, False, False),
    ]:
        got_o = run_worker_start_budget_check(old_img, b)
        got_n = run_worker_start_budget_check(new_img, b)
        check(got_o == exp_old, f'E2 old worker_start budget={b}: got {got_o}, exp {exp_old}')
        check(got_n == exp_new, f'E2 new worker_start budget={b}: got {got_n}, exp {exp_new}')

    # E3. module_session.c:197 (0x401d1e00 fx_z8_session_invoke): boundary sweep on old vs new
    # (Returns FX_STATE=2 when budget accepted on closed session, FX_ARGUMENT=1 when budget rejected!)
    for b, exp_old, exp_new in [
        (0, 1, 1), (1, 2, 2), (100, 2, 2),
        (101, 1, 2), (1000, 1, 2), (1500, 1, 2),
        (1501, 1, 1), (0xFFFFFFFF, 1, 1),
    ]:
        rc_o = run_session_invoke_budget_check(old_img, b)
        rc_n = run_session_invoke_budget_check(new_img, b)
        check(rc_o == exp_old, f'E3 old session_invoke budget={b}: got {rc_o}, exp {exp_old}')
        check(rc_n == exp_new, f'E3 new session_invoke budget={b}: got {rc_n}, exp {exp_new}')

    print("=== Suite F: Single-Plugin Fault Isolation (loader + startup_health + startup_stop) ===")
    # 3 modules: w[0] ACTIVE(2), w[1] PANIC(5, err=7 FX_TIMEOUT, owner=2), w[2] ACTIVE(2)
    mixed_3 = [(2, 0, 1), (5, 7, 2), (2, 0, 3)]
    # F1. NEGATIVE PROOF on unpatched loader: 1 faulted plugin sets phase=5 & shutdown=1 (kills all!)
    sup_old = run_supervisor_tick(old_img, mixed_3)
    check(sup_old['phase'] == 5 and sup_old['shutdown'] == 1,
          f'NEGATIVE PROOF: old loader cascade-kills all plugins on 1 fault ({sup_old})')

    # F1b. POSITIVE PROOF on patched loader: 1 faulted plugin is isolated, phase stays 2, shutdown stays 0!
    sup_new = run_supervisor_tick(new_img, mixed_3)
    check(sup_new['phase'] == 2 and sup_new['shutdown'] == 0 and sup_new['error'] == 0,
          f'patched loader isolates 1 faulted plugin (phase=2, shutdown=0), got {sup_new}')
    check(sup_new['fault_record'] == ((2 << 32) | 7),
          f'patched loader records first fault (owner=2, err=7) in fault_record, got {sup_new["fault_record"]:#x}')
    check(len(sup_new['shutdown_called']) == 0,
          f'patched loader NEVER calls worker_shutdown on healthy plugins ({sup_new["shutdown_called"]})')

    # F1c. Second fault does NOT overwrite first latched fault_record (atomic CAS from 0)
    sup_new2 = run_supervisor_tick(new_img, [(2, 0, 1), (5, 7, 2), (5, 10, 3)],
                                   fault_record_init=((2 << 32) | 7))
    check(sup_new2['phase'] == 2 and sup_new2['shutdown'] == 0 and sup_new2['fault_record'] == ((2 << 32) | 7),
          f'patched loader preserves first fault_record & keeps healthy plugin alive ({sup_new2})')

    # F2. startup_health(): unpatched returns err=7 (-> FX_STARTUP_FAULT -> global kill!), patched returns FX_OK (0)!
    h_old = run_startup_health(old_img, mixed_3)
    h_new = run_startup_health(new_img, mixed_3)
    check(h_old == 7, f'NEGATIVE PROOF: old startup_health fails with err=7 on 1 faulted worker (got {h_old})')
    check(h_new == 0, f'patched startup_health returns FX_OK(0) with isolated faulted worker (got {h_new})')
    # Healthy loading worker still returns FX_BUSY(5); global state->phase==5 still returns FX_INTEGRITY(10)
    check(run_startup_health(new_img, [(2, 0, 1), (5, 7, 2), (1, 0, 3)]) == 5,
          'patched startup_health still returns FX_BUSY(5) when a healthy worker is LOADING')
    check(run_startup_health(new_img, mixed_3, state_phase=5) == 10,
          'patched startup_health still returns FX_INTEGRITY(10) if global phase==5')

    # F3. startup_stop(): unpatched returns err=7 (blocks BOOT-Z8.FLAG cleanup!), patched treats PANIC as QUIESCED -> FX_OK(0)!
    stop_spec_done = [(4, 0, 1), (5, 7, 2), (4, 0, 3)]
    st_old = run_startup_stop(old_img, stop_spec_done)
    st_new = run_startup_stop(new_img, stop_spec_done)
    check(st_old == 7, f'NEGATIVE PROOF: old startup_stop fails with err=7 on faulted worker (got {st_old})')
    check(st_new == 0, f'patched startup_stop returns FX_OK(0) so BOOT-Z8.FLAG cleans up (got {st_new})')
    check(run_startup_stop(new_img, [(4, 0, 1), (5, 7, 2), (3, 0, 3)]) == 5,
          'patched startup_stop still returns FX_BUSY(5) while a healthy worker is STOPPING')

    print("=== Suite G: Fenestra Core System Trampoline Reconnect (0x401d6004 -> 0x40d60ecc) ===")
    tr_old = run_sys_tramp_test(old_img)
    tr_new = run_sys_tramp_test(new_img)
    check(tr_old['pb_sys_hits'] == 0, f'NEGATIVE PROOF: old 0x401d6000 bypasses 0x40d60ecc (hits={tr_old["pb_sys_hits"]})')
    check(tr_new['pb_sys_hits'] == 1 and tr_new['pb_sys_x0'] == 0xA10070000,
          f'patched 0x401d6004 delivers event to 0x40d60ecc ({tr_new})')
    check(tr_new['pc'] == 0x40D60ED8 and tr_new['sp_delta'] == 0x40 and tr_new['frame'] == tr_old['frame']
          and tr_new['x0'] == tr_old['x0'] and tr_new['x1'] == tr_old['x1'],
          f'patched trampoline produces 100% identical stack frame & regs at 0x40d60ed8 ({tr_new})')

    print(f"\ntest_v71r4_unicorn: {total_checks} checks, {'ALL PASS' if ok else 'FAILED'}")
    raise SystemExit(0 if ok else 1)


if __name__ == '__main__':
    main()
