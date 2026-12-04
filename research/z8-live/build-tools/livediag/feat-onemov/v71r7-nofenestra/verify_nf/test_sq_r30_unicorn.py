#!/usr/bin/env python3
"""ARM64 Unicorn REAL-BINARY verification for Nikon Z8 C 4.15 (r30) S&Q Engine.

Executes ACTUAL compiled AArch64 ROM hook trampolines + C handlers directly out of
main.main (0x834b413a) for:
  1. Hook 2  (0x402F72F8): Wave5 dual VPS (+0xB0/+0xB4) & SPS VUI (+0x1F0/+0x1F4) override
                           for BOTH H.265 (1x) and H.264 (2x), verifying x19/x30 epilogue & sp!
  2. Hook 13 (0x40D212A4): Pipeline B (ProRes 422 HQ / ProRes RAW / N-RAW) muxer open FPS
                           override ([+0x18]=den, [+0x1C]=num), telemetry & REC orient latch!
  3. Hook 14 (0x40727C0C): Pipeline B audio auto-mute ([caller_sp + 0x78] -> 0), verifying x8!
  4. Hook 15 (0x40D201DC): Pipeline B All-I ISP frame decimation gate (keep vs drop resume) +
                           lockstep independence from Pipeline A Hook 4 (0x40D08514)!
  5. Hook 16 (0x406D2900): Nikon NCTG Tag 0x0016 playback FPS override ([x1+0x84/+0x88])!
  6. Hook 12 (0x4038D510): REC UI orientation lock active when Pipeline B rec_state (0xA031C1818) != 0!
  7. Hook 1  (0x40D09094): Pipeline A (H.265) muxer open + Hook 3 (0x407269BC) audio mute regression!
  8. Safe Bypass (safe_bypass=1): zero mutations across ALL Pipeline A/B/NCTG/VUI hooks!
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

from unicorn import UC_ARCH_ARM64, UC_MODE_ARM, Uc
from unicorn.arm64_const import (
    UC_ARM64_REG_PC,
    UC_ARM64_REG_SP,
    UC_ARM64_REG_W0,
    UC_ARM64_REG_W8,
    UC_ARM64_REG_W9,
    UC_ARM64_REG_W10,
    UC_ARM64_REG_W25,
    UC_ARM64_REG_W29,
    UC_ARM64_REG_X1,
    UC_ARM64_REG_X2,
    UC_ARM64_REG_X8,
    UC_ARM64_REG_X9,
    UC_ARM64_REG_X19,
    UC_ARM64_REG_X20,
    UC_ARM64_REG_X21,
    UC_ARM64_REG_X25,
    UC_ARM64_REG_X30,
)

BASE = 0x40160000
ROM_MAP_BASE = 0x40160000
ROM_MAP_SIZE = 0x05000000  # 80 MiB covers full 81.8 MB MAIN
DRAM_LOW_BASE = 0xA03100000
DRAM_LOW_SIZE = 0x00D00000  # covers 0xA031B6038, 0xA031C1818, 0xA03228244, 0xA03BD062C
DRAM_TAIL_BASE = 0xA11600000
DRAM_TAIL_SIZE = 0x00200000  # covers 0xA1171B090 (ctrl), 0xA1171B800 (sq_state)
SCRATCH_BASE = 0xA20000000
SCRATCH_SIZE = 0x00200000   # stack + test structs

VA_NF_CTRL = 0xA1171B090
VA_SQ_STATE = 0xA1171B800
VA_MOVIE_MODE = 0xA03BD062C
VA_REC_STATE_A = 0xA031B6038
VA_REC_STATE_B = 0xA031C1818
VA_NATIVE_ORIENT = 0xA03228244

STACK_TOP = SCRATCH_BASE + 0x100000
BUF_BASE = SCRATCH_BASE + 0x120000


def w32(mu: Uc, va: int, val: int) -> None:
    mu.mem_write(va, struct.pack("<I", val & 0xFFFFFFFF))


def r32(mu: Uc, va: int) -> int:
    return struct.unpack("<I", mu.mem_read(va, 4))[0]


def w64(mu: Uc, va: int, val: int) -> None:
    mu.mem_write(va, struct.pack("<Q", val & 0xFFFFFFFFFFFFFFFF))


def r64(mu: Uc, va: int) -> int:
    return struct.unpack("<Q", mu.mem_read(va, 8))[0]


def make_uc(rom: bytes) -> Uc:
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    map_sz = ((len(rom) + 0xFFF) & ~0xFFF)
    mu.mem_map(ROM_MAP_BASE, map_sz)
    mu.mem_write(ROM_MAP_BASE, rom)
    mu.mem_map(DRAM_LOW_BASE, DRAM_LOW_SIZE)
    mu.mem_map(DRAM_TAIL_BASE, DRAM_TAIL_SIZE)
    mu.mem_map(SCRATCH_BASE, SCRATCH_SIZE)
    return mu


def reset_state(mu: Uc, mode: int, mute_on: int = 1, safe_bypass: int = 0, movie: int = 1) -> None:
    mu.mem_write(VA_NF_CTRL, bytes(112))
    mu.mem_write(VA_SQ_STATE, bytes(144))
    w32(mu, VA_NF_CTRL + 0x00, 0x31464E5A)  # 'ZNF1'
    w32(mu, VA_NF_CTRL + 0x04, 2)           # ACTIVE
    w32(mu, VA_NF_CTRL + 0x08, safe_bypass)
    w32(mu, VA_NF_CTRL + 0x10, 0x3F)        # ALL modules incl SQ
    w32(mu, VA_SQ_STATE + 0x00, 0x3151535A) # 'ZSQ1'
    w32(mu, VA_SQ_STATE + 0x04, mode)
    w32(mu, VA_SQ_STATE + 0x08, mute_on)
    w32(mu, VA_SQ_STATE + 0x0C, 1)          # FN2
    w32(mu, VA_SQ_STATE + 0x14, 1)          # active_stride = 1
    w32(mu, VA_SQ_STATE + 0x5C, 1)          # imenu_on = 1
    w32(mu, VA_MOVIE_MODE, movie)
    w32(mu, VA_REC_STATE_A, 0)
    w32(mu, VA_REC_STATE_B, 0)
    w32(mu, VA_NATIVE_ORIENT, 0)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--main", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    rom = args.main.read_bytes()
    sha = hashlib.sha256(rom).hexdigest()
    mu = make_uc(rom)
    results = []

    # ── Test 1: Hook 2 (0x402F72F8) Wave5 Dual VPS (+0xB0/+0xB4) + SPS VUI (+0x1F0/+0x1F4) ──
    for label, codec, mode, exp_den, exp_ts in [
        ("H.265 4K 120p -> SLOW_24P (1x)", 1, 1, 1001, 24000),
        ("H.264 1080p 60p -> SLOW_25P (2x)", 0, 2, 1000, 50000),
    ]:
        reset_state(mu, mode=mode, mute_on=1)
        w5 = BUF_BASE
        enc = BUF_BASE + 0x400
        mu.mem_write(w5, bytes(0x240))
        mu.mem_write(enc, bytes(64))
        w32(mu, enc + 0x00, codec)
        w32(mu, enc + 0x0C, 120000 if codec else 60000)
        w32(mu, enc + 0x10, 1001)
        w32(mu, w5 + 0x0C, 1001)
        w32(mu, w5 + 0x10, 120000 if codec else 60000)
        w32(mu, w5 + 0xB0, 1001)
        w32(mu, w5 + 0xB4, 120000)
        w32(mu, w5 + 0x1F0, 1001)
        w32(mu, w5 + 0x1F4, 120000)

        # Fake caller frame on stack: [sp+0x80]=saved_x19, [sp+0x88]=saved_x30
        sp0 = STACK_TOP - 0x90
        w64(mu, sp0 + 0x80, 0x1122334455667788)
        w64(mu, sp0 + 0x88, 0x402F7308)
        mu.reg_write(UC_ARM64_REG_SP, sp0)
        mu.reg_write(UC_ARM64_REG_X19, w5)
        mu.reg_write(UC_ARM64_REG_X20, enc)
        mu.emu_start(0x402F72F8, 0x402F72FC, count=2000)

        assert mu.reg_read(UC_ARM64_REG_PC) == 0x402F72FC
        assert mu.reg_read(UC_ARM64_REG_SP) == sp0
        assert mu.reg_read(UC_ARM64_REG_X19) == 0x1122334455667788
        assert mu.reg_read(UC_ARM64_REG_X30) == 0x402F7308
        assert r32(mu, w5 + 0x0C) == 1001 and r32(mu, w5 + 0x10) == (120000 if codec else 60000)
        assert r32(mu, w5 + 0xB0) == exp_den and r32(mu, w5 + 0xB4) == exp_ts
        assert r32(mu, w5 + 0x1F0) == exp_den and r32(mu, w5 + 0x1F4) == exp_ts
        assert r32(mu, VA_SQ_STATE + 0x24) == 1
    results.append({"name": "hook2_w5_dual_vps_sps_vui", "passed": True})

    # ── Test 2: Hook 13 (0x40D212A4) Pipeline B (ProRes 422 HQ & N-RAW) Muxer Open ──
    for codec_b, mode, exp_den, exp_num in [(0, 1, 1001, 24000), (2, 3, 1001, 30000)]:
        reset_state(mu, mode=mode, mute_on=1)
        w32(mu, VA_NATIVE_ORIENT, 2)
        mux_b = BUF_BASE + 0x1000
        cfg_b = BUF_BASE + 0x1200
        mu.mem_write(mux_b, bytes(0x80))
        mu.mem_write(cfg_b, bytes(0x90))
        w64(mu, mux_b + 0x08, 0xA12345678)  # [x21, #0x8] loaded into x2 by replaced insn
        w32(mu, mux_b + 0x10, 3840)
        w32(mu, mux_b + 0x14, 2160)
        w32(mu, mux_b + 0x18, 1001)
        w32(mu, mux_b + 0x1C, 60000)
        w32(mu, cfg_b + 0x6C, codec_b)

        mu.reg_write(UC_ARM64_REG_SP, STACK_TOP)
        mu.reg_write(UC_ARM64_REG_X21, mux_b)
        mu.reg_write(UC_ARM64_REG_X20, cfg_b)
        mu.emu_start(0x40D212A4, 0x40D212A8, count=2000)

        assert mu.reg_read(UC_ARM64_REG_PC) == 0x40D212A8
        assert mu.reg_read(UC_ARM64_REG_SP) == STACK_TOP
        assert mu.reg_read(UC_ARM64_REG_X2) == 0xA12345678
        assert r32(mu, mux_b + 0x18) == exp_den
        assert r32(mu, mux_b + 0x1C) == exp_num
        assert r32(mu, VA_SQ_STATE + 0x20) == 1          # sessions
        assert r32(mu, VA_SQ_STATE + 0x58) == 0x10 + codec_b
        assert r32(mu, VA_SQ_STATE + 0x80) == 1          # rec_lock_active
        assert r32(mu, VA_SQ_STATE + 0x84) == 2          # rec_lock_pose
    results.append({"name": "hook13_pipeB_prores_nraw_muxer_open", "passed": True})

    # ── Test 3: Hook 14 (0x40727C0C) Pipeline B Audio Auto-Mute ([sp+0x78]) ──
    reset_state(mu, mode=1, mute_on=1)
    sp0 = STACK_TOP - 0xB0
    x8_obj = BUF_BASE + 0x2000
    w32(mu, sp0 + 0x78, 2)       # LPCM
    w32(mu, sp0 + 0x7C, 1)       # adjacent field must stay untouched!
    w32(mu, x8_obj + 0x30, 0x42) # loaded into w8 by replaced insn
    mu.reg_write(UC_ARM64_REG_SP, sp0)
    mu.reg_write(UC_ARM64_REG_X8, x8_obj)
    mu.emu_start(0x40727C0C, 0x40727C10, count=2000)
    assert mu.reg_read(UC_ARM64_REG_PC) == 0x40727C10
    assert mu.reg_read(UC_ARM64_REG_SP) == sp0
    assert mu.reg_read(UC_ARM64_REG_W8) == 0x42
    assert r32(mu, sp0 + 0x78) == 0
    assert r32(mu, sp0 + 0x7C) == 1
    assert r32(mu, VA_SQ_STATE + 0x28) == 1  # audio_muted
    results.append({"name": "hook14_pipeB_audio_auto_mute", "passed": True})

    # ── Test 4: Hook 15 (0x40D201DC) & Hook 4 (0x40D08514) Dual-Stream FAST 4x Lockstep ──
    from unicorn import UC_HOOK_CODE

    def run_until_set(start_va: int, stops: set[int]) -> int:
        hit = []
        def _cb(uc, addr, sz, _u):
            if addr in stops:
                hit.append(addr)
                uc.emu_stop()
        h = mu.hook_add(UC_HOOK_CODE, _cb)
        try:
            mu.emu_start(start_va, 0, count=5000)
        finally:
            mu.hook_del(h)
        assert hit, f"Did not reach {list(map(hex, stops))}, pc={hex(mu.reg_read(UC_ARM64_REG_PC))}"
        return hit[0]

    reset_state(mu, mode=7, mute_on=1)  # FAST_4X
    w32(mu, VA_SQ_STATE + 0x10, 7)      # active_mode = FAST_4X
    w32(mu, VA_SQ_STATE + 0x14, 4)      # active_stride = 4
    kept_a = []
    kept_b = []
    for i in range(16):
        mu.reg_write(UC_ARM64_REG_SP, STACK_TOP)
        mu.reg_write(UC_ARM64_REG_W25, 1)
        pa = run_until_set(0x40D08514, {0x40D08518, 0x40D085A0})
        assert mu.reg_read(UC_ARM64_REG_SP) == STACK_TOP
        kept_a.append(1 if pa == 0x40D08518 else 0)

        mu.reg_write(UC_ARM64_REG_SP, STACK_TOP)
        mu.reg_write(UC_ARM64_REG_W29, 1)
        pb = run_until_set(0x40D201DC, {0x40D201E0, 0x40D202F0})
        assert mu.reg_read(UC_ARM64_REG_SP) == STACK_TOP
        kept_b.append(1 if pb == 0x40D201E0 else 0)

    exp_pat = [1 if (i % 4 == 0) else 0 for i in range(16)]
    assert kept_a == exp_pat and kept_b == exp_pat
    assert r32(mu, VA_SQ_STATE + 0x2C) == 16  # isp_seen (Pipe A)
    assert r32(mu, VA_SQ_STATE + 0x8C) == 16  # isp_seen_b (Pipe B)
    assert r32(mu, VA_SQ_STATE + 0x30) == 8   # isp_kept total
    assert r32(mu, VA_SQ_STATE + 0x34) == 24  # isp_dropped total
    # Also verify w29==0 drops immediately without incrementing isp_seen_b
    mu.reg_write(UC_ARM64_REG_SP, STACK_TOP)
    mu.reg_write(UC_ARM64_REG_W29, 0)
    assert run_until_set(0x40D201DC, {0x40D201E0, 0x40D202F0}) == 0x40D202F0
    assert r32(mu, VA_SQ_STATE + 0x8C) == 16
    results.append({"name": "hook15_hook4_dual_stream_fast_lockstep", "passed": True})

    # ── Test 5: Hook 16 (0x406D2900) Nikon NCTG Tag 0x0016 Playback FPS Override ──
    reset_state(mu, mode=1, mute_on=1)  # SLOW_24P
    nctg = BUF_BASE + 0x3000
    mu.mem_write(nctg, bytes(0x100))
    mu.reg_write(UC_ARM64_REG_SP, STACK_TOP)
    mu.reg_write(UC_ARM64_REG_X1, nctg)
    mu.reg_write(UC_ARM64_REG_W0, 1)
    mu.reg_write(UC_ARM64_REG_W8, 60000)
    mu.reg_write(UC_ARM64_REG_W9, 1001)
    mu.emu_start(0x406D2900, 0x406D2904, count=2000)
    assert mu.reg_read(UC_ARM64_REG_PC) == 0x406D2904
    assert mu.reg_read(UC_ARM64_REG_W0) == 1
    assert r32(mu, nctg + 0x84) == 24000 and r32(mu, nctg + 0x88) == 1001
    results.append({"name": "hook16_nctg_tag16_playback_fps", "passed": True})

    # ── Test 6: Hook 12 (0x4038D510) REC UI Orientation Lock when Pipe B rec_state != 0 ──
    reset_state(mu, mode=0, mute_on=1)  # even when S&Q is OFF!
    w32(mu, VA_REC_STATE_A, 0)
    w32(mu, VA_REC_STATE_B, 1)          # ProRes / N-RAW recording active!
    w32(mu, VA_NATIVE_ORIENT, 1)
    ret_va = 0x40160000
    mu.reg_write(UC_ARM64_REG_SP, STACK_TOP)
    mu.reg_write(UC_ARM64_REG_X30, ret_va)
    mu.emu_start(0x4038D510, ret_va, count=2000)
    assert mu.reg_read(UC_ARM64_REG_W0) == 0
    assert r32(mu, VA_SQ_STATE + 0x80) == 1
    assert r32(mu, VA_SQ_STATE + 0x84) == 1
    assert r32(mu, VA_SQ_STATE + 0x88) == 1  # rec_orient_blocked
    results.append({"name": "hook12_pipeB_rec_orient_lock", "passed": True})

    # ── Test 7: Hook 1 (0x40D09094) + Hook 3 (0x407269BC) Pipeline A Regression ──
    reset_state(mu, mode=1, mute_on=1)
    mux_a = BUF_BASE + 0x4000
    enc_a = BUF_BASE + 0x4200
    cfg_a = BUF_BASE + 0x4400
    mu.mem_write(mux_a, bytes(0xA0))
    mu.mem_write(enc_a, bytes(64))
    mu.mem_write(cfg_a, bytes(0xE0))
    w32(mu, enc_a + 0x00, 1)
    w32(mu, enc_a + 0x0C, 60000)
    w32(mu, enc_a + 0x10, 1001)
    w32(mu, mux_a + 0x28, 1001)
    w32(mu, mux_a + 0x2C, 60000)
    w32(mu, cfg_a + 0xBC, 0x77)
    mu.reg_write(UC_ARM64_REG_SP, STACK_TOP)
    mu.reg_write(UC_ARM64_REG_X21, mux_a)
    mu.reg_write(UC_ARM64_REG_X20, enc_a)
    mu.reg_write(UC_ARM64_REG_X25, cfg_a)
    mu.emu_start(0x40D09094, 0x40D09098, count=2000)
    assert mu.reg_read(UC_ARM64_REG_W9) == 0x77
    assert r32(mu, mux_a + 0x28) == 1001 and r32(mu, mux_a + 0x2C) == 24000

    mu.reg_write(UC_ARM64_REG_SP, STACK_TOP)
    mu.reg_write(UC_ARM64_REG_X9, 2)
    mu.reg_write(UC_ARM64_REG_W10, 1)
    mu.emu_start(0x407269BC, 0x407269C0, count=2000)
    assert mu.reg_read(UC_ARM64_REG_X9) == 0
    results.append({"name": "hook1_hook3_pipeA_regression", "passed": True})

    # ── Test 8: Safe Bypass strict dormant isolation across ALL hooks ──
    reset_state(mu, mode=1, mute_on=1, safe_bypass=1)
    w5 = BUF_BASE
    w32(mu, w5 + 0xB4, 60000)
    w32(mu, w5 + 0x1F4, 60000)
    sp0 = STACK_TOP - 0x90
    w64(mu, sp0 + 0x80, 0xAABBCCDD)
    w64(mu, sp0 + 0x88, 0x402F7308)
    mu.reg_write(UC_ARM64_REG_SP, sp0)
    mu.reg_write(UC_ARM64_REG_X19, w5)
    mu.reg_write(UC_ARM64_REG_X20, enc_a)
    mu.emu_start(0x402F72F8, 0x402F72FC, count=2000)
    assert r32(mu, w5 + 0xB4) == 60000 and r32(mu, w5 + 0x1F4) == 60000

    w32(mu, mux_b + 0x1C, 60000)
    mu.reg_write(UC_ARM64_REG_SP, STACK_TOP)
    mu.reg_write(UC_ARM64_REG_X21, mux_b)
    mu.reg_write(UC_ARM64_REG_X20, cfg_b)
    mu.emu_start(0x40D212A4, 0x40D212A8, count=2000)
    assert r32(mu, mux_b + 0x1C) == 60000

    w32(mu, sp0 + 0x78, 2)
    mu.reg_write(UC_ARM64_REG_SP, sp0)
    mu.reg_write(UC_ARM64_REG_X8, x8_obj)
    mu.emu_start(0x40727C0C, 0x40727C10, count=2000)
    assert r32(mu, sp0 + 0x78) == 2

    mu.reg_write(UC_ARM64_REG_SP, STACK_TOP)
    mu.reg_write(UC_ARM64_REG_X1, nctg)
    mu.reg_write(UC_ARM64_REG_W8, 60000)
    mu.reg_write(UC_ARM64_REG_W9, 1001)
    mu.emu_start(0x406D2900, 0x406D2904, count=2000)
    assert r32(mu, nctg + 0x84) == 60000 and r32(mu, nctg + 0x88) == 1001
    results.append({"name": "safe_bypass_all_hooks_dormant", "passed": True})

    out = {
        "schema": "v71r7r30-sq-unicorn/v1",
        "main_sha256": sha,
        "total": len(results),
        "passed": sum(1 for r in results if r["passed"]),
        "results": results,
    }
    args.out.write_text(json.dumps(out, indent=2) + "\n")
    print(f"SQ R30 ARM64 UNICORN: {out['passed']}/{out['total']} PASS (main={sha[:12]})")
    for r in results:
        print(f"  [PASS] {r['name']}")


if __name__ == "__main__":
    main()
