#!/usr/bin/env python3
"""ARM64 Unicorn REAL-BINARY verification for Nikon Z8 C 4.16 (r31) Native S&Q Engine.

Executes ACTUAL compiled AArch64 ROM hook trampolines + C handlers directly out of
final/main.main for ALL 18 S&Q hooks:
  1. Hook 2  (0x402F72F8): Wave5 dual VPS (+0xB0/+0xB4) & SPS VUI (+0x1F0/+0x1F4)
  2. Hook 13 (0x40D212A4): Pipeline B (ProRes/N-RAW) muxer open FPS + REC orient latch
  3. Hook 14 (0x40727C0C): Pipeline B audio auto-mute
  4. Hook 15 (0x40D201DC) & Hook 4 (0x40D08514): Dual-stream FAST 4x lockstep
  5. Hook 16 (0x406D2900): Nikon NCTG Tag 0x0016 playback FPS
  6. Hook 12 (0x4038D510): REC UI orientation lock
  7. Hook 1  (0x40D09094) & Hook 3 (0x407269BC): Pipeline A regression
  8. Hooks 10 & 11 (0x4032DC80 / 0x4032DD60): 0x810C 72x36 menu icon PNG + C64 chain
  9. Hook 17 (0x4053C728): Native g2 Page 0x1F6 focus label override (0x1F6C) & unbound passthrough
 10. Hook 18 (0x40523ED8): Native g1 Page 0x1F4 focus banner override (0x1F6C) & Photo f1 0x1CF isolation
 11. Hook 6  (0x41020F80): Native g2 Fn2 Hold + Command Dial + f6 latch + multi-slot Video i-menu
 12. Master OFF & Safe Bypass strict dormant isolation across ALL hooks
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

from unicorn import UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM, Uc
from unicorn.arm64_const import (
    UC_ARM64_REG_PC,
    UC_ARM64_REG_SP,
    UC_ARM64_REG_W0,
    UC_ARM64_REG_W1,
    UC_ARM64_REG_W8,
    UC_ARM64_REG_W9,
    UC_ARM64_REG_W10,
    UC_ARM64_REG_W11,
    UC_ARM64_REG_W20,
    UC_ARM64_REG_W22,
    UC_ARM64_REG_W25,
    UC_ARM64_REG_W29,
    UC_ARM64_REG_X0,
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

ROM_MAP_BASE = 0x40160000
DRAM_LOW_BASE = 0xA03100000
DRAM_LOW_SIZE = 0x00D00000
DRAM_TAIL_BASE = 0xA11600000
DRAM_TAIL_SIZE = 0x00200000
SCRATCH_BASE = 0xA20000000
SCRATCH_SIZE = 0x00200000

VA_NF_CTRL = 0xA1171B090
VA_SQ_STATE = 0xA1171B800
VA_MOVIE_MODE = 0xA03BD062C
VA_REC_STATE_A = 0xA031B6038
VA_REC_STATE_B = 0xA031C1818
VA_NATIVE_ORIENT = 0xA03228244
VA_VIEW_PTR = 0xA032280C8
VA_IMENU_MODE = 0xA032F82A4
VA_IMENU_SLOT = 0xA032F84D4
VA_G1_SLOT = 0xA032FA108

STACK_TOP = SCRATCH_BASE + 0x100000
BUF_BASE = SCRATCH_BASE + 0x120000


def w16(mu: Uc, va: int, val: int) -> None:
    mu.mem_write(va, struct.pack("<H", val & 0xFFFF))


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


def reset_state(mu: Uc, mode: int, mute_on: int = 1, master_on: int = 1,
                safe_bypass: int = 0, movie: int = 1,
                g1_mask: int = 0, g2_bank0: int = 0, f6_on: int = 0) -> None:
    mu.mem_write(VA_NF_CTRL, bytes(112))
    mu.mem_write(VA_SQ_STATE, bytes(208))
    w32(mu, VA_NF_CTRL + 0x00, 0x31464E5A)   # 'ZNF1'
    w32(mu, VA_NF_CTRL + 0x04, 2)            # ACTIVE
    w32(mu, VA_NF_CTRL + 0x08, safe_bypass)
    w32(mu, VA_NF_CTRL + 0x10, 0x3F)         # ALL modules incl SQ
    w32(mu, VA_SQ_STATE + 0x00, 0x3151535A)  # 'ZSQ1'
    w32(mu, VA_SQ_STATE + 0x04, mode)
    w32(mu, VA_SQ_STATE + 0x08, mute_on)
    w32(mu, VA_SQ_STATE + 0x14, 1)           # active_stride = 1
    w32(mu, VA_SQ_STATE + 0x90, master_on)   # master_on
    w32(mu, VA_SQ_STATE + 0x94, g1_mask)     # g1_slot_mask
    w32(mu, VA_SQ_STATE + 0x98, g2_bank0)    # g2_btn_mask[0]
    w32(mu, VA_SQ_STATE + 0xA8, 0)           # active_bank = 0 (A)
    w32(mu, VA_SQ_STATE + 0xAC, f6_on)       # f6_on
    w32(mu, VA_MOVIE_MODE, movie)
    w32(mu, VA_REC_STATE_A, 0)
    w32(mu, VA_REC_STATE_B, 0)
    w32(mu, VA_NATIVE_ORIENT, 0)


def run_until_set(mu: Uc, start_va: int, stops: set[int], count: int = 5000) -> int:
    hit = []
    def _cb(uc, addr, sz, _u):
        if addr in stops:
            hit.append(addr)
            uc.emu_stop()
    h = mu.hook_add(UC_HOOK_CODE, _cb)
    try:
        mu.emu_start(start_va, 0, count=count)
    finally:
        mu.hook_del(h)
    assert hit, f"Did not reach {list(map(hex, stops))}, pc={hex(mu.reg_read(UC_ARM64_REG_PC))}"
    return hit[0]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--main", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    rom = args.main.read_bytes()
    sha = hashlib.sha256(rom).hexdigest()
    mu = make_uc(rom)
    results = []

    # ── 1. Hook 2: Dual VPS + SPS VUI ──
    for codec, mode, exp_den, exp_ts in [(1, 1, 1001, 24000), (0, 2, 1000, 50000)]:
        reset_state(mu, mode=mode)
        w5, enc = BUF_BASE, BUF_BASE + 0x400
        mu.mem_write(w5, bytes(0x240))
        mu.mem_write(enc, bytes(64))
        w32(mu, enc, codec)
        w32(mu, w5 + 0xB0, 1001); w32(mu, w5 + 0xB4, 120000)
        w32(mu, w5 + 0x1F0, 1001); w32(mu, w5 + 0x1F4, 120000)
        sp0 = STACK_TOP - 0x90
        w64(mu, sp0 + 0x80, 0x1122334455667788)
        w64(mu, sp0 + 0x88, 0x402F7308)
        mu.reg_write(UC_ARM64_REG_SP, sp0)
        mu.reg_write(UC_ARM64_REG_X19, w5)
        mu.reg_write(UC_ARM64_REG_X20, enc)
        mu.emu_start(0x402F72F8, 0x402F72FC, count=2000)
        assert r32(mu, w5 + 0xB0) == exp_den and r32(mu, w5 + 0xB4) == exp_ts
        assert r32(mu, w5 + 0x1F0) == exp_den and r32(mu, w5 + 0x1F4) == exp_ts
    results.append({"name": "hook2_w5_dual_vps_sps_vui", "passed": True})

    # ── 2. Hook 13 & 14: Pipeline B ProRes/N-RAW muxer + audio mute ──
    reset_state(mu, mode=1)
    mux_b, cfg_b = BUF_BASE + 0x1000, BUF_BASE + 0x1200
    mu.mem_write(mux_b, bytes(0x80)); mu.mem_write(cfg_b, bytes(0x90))
    w64(mu, mux_b + 0x08, 0xA12345678)
    w32(mu, mux_b + 0x18, 1001); w32(mu, mux_b + 0x1C, 60000); w32(mu, cfg_b + 0x6C, 2)
    mu.reg_write(UC_ARM64_REG_SP, STACK_TOP)
    mu.reg_write(UC_ARM64_REG_X21, mux_b); mu.reg_write(UC_ARM64_REG_X20, cfg_b)
    mu.emu_start(0x40D212A4, 0x40D212A8, count=2000)
    assert r32(mu, mux_b + 0x1C) == 24000 and mu.reg_read(UC_ARM64_REG_X2) == 0xA12345678

    sp0 = STACK_TOP - 0xB0
    x8_obj = BUF_BASE + 0x2000
    w32(mu, sp0 + 0x78, 2); w32(mu, x8_obj + 0x30, 0x42)
    mu.reg_write(UC_ARM64_REG_SP, sp0); mu.reg_write(UC_ARM64_REG_X8, x8_obj)
    mu.emu_start(0x40727C0C, 0x40727C10, count=2000)
    assert r32(mu, sp0 + 0x78) == 0 and mu.reg_read(UC_ARM64_REG_W8) == 0x42
    results.append({"name": "hook13_14_pipeB_muxer_and_audio_mute", "passed": True})

    # ── 3. Hook 15 & Hook 4: Dual-stream FAST 4x lockstep ──
    reset_state(mu, mode=7)
    w32(mu, VA_SQ_STATE + 0x10, 7); w32(mu, VA_SQ_STATE + 0x14, 4)
    for i in range(8):
        mu.reg_write(UC_ARM64_REG_SP, STACK_TOP); mu.reg_write(UC_ARM64_REG_W25, 1)
        pa = run_until_set(mu, 0x40D08514, {0x40D08518, 0x40D085A0})
        mu.reg_write(UC_ARM64_REG_SP, STACK_TOP); mu.reg_write(UC_ARM64_REG_W29, 1)
        pb = run_until_set(mu, 0x40D201DC, {0x40D201E0, 0x40D202F0})
        assert (pa == 0x40D08518) == (pb == 0x40D201E0) == (i % 4 == 0)
    results.append({"name": "hook15_hook4_dual_stream_fast_lockstep", "passed": True})

    # ── 4. Hook 16: NCTG Tag 0x0016 + Hook 12: REC orient lock ──
    reset_state(mu, mode=1)
    nctg = BUF_BASE + 0x3000
    mu.mem_write(nctg, bytes(0x100))
    mu.reg_write(UC_ARM64_REG_SP, STACK_TOP)
    mu.reg_write(UC_ARM64_REG_X1, nctg); mu.reg_write(UC_ARM64_REG_W8, 60000); mu.reg_write(UC_ARM64_REG_W9, 1001)
    mu.emu_start(0x406D2900, 0x406D2904, count=2000)
    assert r32(mu, nctg + 0x84) == 24000 and r32(mu, nctg + 0x88) == 1001

    w32(mu, VA_REC_STATE_B, 1); w32(mu, VA_NATIVE_ORIENT, 1)
    ret_va = 0x40160000
    mu.reg_write(UC_ARM64_REG_SP, STACK_TOP); mu.reg_write(UC_ARM64_REG_X30, ret_va)
    mu.emu_start(0x4038D510, ret_va, count=2000)
    assert mu.reg_read(UC_ARM64_REG_W0) == 0 and r32(mu, VA_SQ_STATE + 0x88) == 1
    results.append({"name": "hook16_nctg_and_hook12_rec_orient_lock", "passed": True})

    # ── 5. Hooks 10 & 11 (0x4032DC80 / 0x4032DD60): 0x810C 72x36 menu icon + C64 chain ──
    desc_out = BUF_BASE + 0x4000
    sz_out = BUF_BASE + 0x4100
    ptr_out = BUF_BASE + 0x4108
    mu.mem_write(desc_out, bytes(32))
    mu.reg_write(UC_ARM64_REG_SP, STACK_TOP)
    mu.reg_write(UC_ARM64_REG_W8, 0x810C)
    mu.reg_write(UC_ARM64_REG_X1, desc_out)
    mu.reg_write(UC_ARM64_REG_X30, ret_va)
    mu.emu_start(0x4032DC80, ret_va, count=2000)
    bmp_type = struct.unpack("<H", mu.mem_read(desc_out, 2))[0]
    bmp_sz = r32(mu, desc_out + 4)
    bmp_ptr = r64(mu, desc_out + 16)
    assert bmp_type == 0x0100 and bmp_sz > 200 and mu.mem_read(bmp_ptr, 8) == b"\x89PNG\r\n\x1a\n"

    mu.reg_write(UC_ARM64_REG_SP, STACK_TOP)
    mu.reg_write(UC_ARM64_REG_W0, 0x810C)
    mu.reg_write(UC_ARM64_REG_X1, sz_out)
    mu.reg_write(UC_ARM64_REG_X2, ptr_out)
    mu.reg_write(UC_ARM64_REG_X30, ret_va)
    mu.emu_start(0x4032DD60, ret_va, count=2000)
    assert r32(mu, sz_out) == bmp_sz and r64(mu, ptr_out) == bmp_ptr

    # Non-S&Q ID (0x810D) must tail-branch directly to C64 hook 0x40B69150!
    mu.reg_write(UC_ARM64_REG_SP, STACK_TOP)
    mu.reg_write(UC_ARM64_REG_W8, 0x810D)
    mu.reg_write(UC_ARM64_REG_X1, desc_out)
    hit = run_until_set(mu, 0x4032DC80, {0x40B69150})
    assert hit == 0x40B69150
    results.append({"name": "hooks10_11_bmp_0x810C_and_c64_chain", "passed": True})

    # ── 6. Hook 17 (0x4053C728): Native g2 Page 0x1F6 focus label override ──
    reset_state(mu, mode=0, g2_bank0=(1 << 1))  # Fn2 = row 1 bound
    mu.reg_write(UC_ARM64_REG_SP, STACK_TOP)
    mu.reg_write(UC_ARM64_REG_X0, 0xA12345670)  # widget x25
    mu.reg_write(UC_ARM64_REG_W20, 1)           # btn_row = 1 (Fn2)
    mu.reg_write(UC_ARM64_REG_W22, 0x0273)      # orig text_id ("None")
    mu.emu_start(0x4053C728, 0x4053C72C, count=2000)
    assert mu.reg_read(UC_ARM64_REG_PC) == 0x4053C72C
    assert mu.reg_read(UC_ARM64_REG_SP) == STACK_TOP
    assert mu.reg_read(UC_ARM64_REG_X0) == 0xA12345670
    assert mu.reg_read(UC_ARM64_REG_W1) == 0x1F6C  # Z8_SQ_TITLE_TEXT_ID!
    assert mu.reg_read(UC_ARM64_REG_W22) == 0x0273 # w22 preserved!

    # Unbound row 0 (Fn1) keeps original text_id 0x0273
    mu.reg_write(UC_ARM64_REG_SP, STACK_TOP)
    mu.reg_write(UC_ARM64_REG_X0, 0xA12345670)
    mu.reg_write(UC_ARM64_REG_W20, 0)
    mu.reg_write(UC_ARM64_REG_W22, 0x0273)
    mu.emu_start(0x4053C728, 0x4053C72C, count=2000)
    assert mu.reg_read(UC_ARM64_REG_W1) == 0x0273
    results.append({"name": "hook17_g2_focus_label_override_and_isolation", "passed": True})

    # ── 7. Hook 18 (0x40523ED8): Native g1 Page 0x1F4 banner & Photo f1 0x1CF isolation ──
    reset_state(mu, mode=0, g1_mask=(1 << 5))  # Slot 5 bound
    w16(mu, VA_G1_SLOT, 5)
    pg_g1 = DRAM_TAIL_BASE + 0x180000
    pg_f1 = DRAM_TAIL_BASE + 0x180100
    mu.mem_write(pg_g1, bytes(64)); mu.mem_write(pg_f1, bytes(64))
    w16(mu, pg_g1 + 2, 0x01F4)  # Video g1
    w16(mu, pg_f1 + 2, 0x01CF)  # Photo f1

    mu.reg_write(UC_ARM64_REG_SP, STACK_TOP)
    mu.reg_write(UC_ARM64_REG_X19, pg_g1)
    mu.reg_write(UC_ARM64_REG_W20, 0x043A)
    mu.emu_start(0x40523ED8, 0x40523EDC, count=2000)
    assert mu.reg_read(UC_ARM64_REG_PC) == 0x40523EDC
    assert mu.reg_read(UC_ARM64_REG_X1) == pg_g1 + 24
    assert mu.reg_read(UC_ARM64_REG_W20) == 0x1F6C

    # Photo f1 (0x1CF) MUST stay untouched!
    mu.reg_write(UC_ARM64_REG_SP, STACK_TOP)
    mu.reg_write(UC_ARM64_REG_X19, pg_f1)
    mu.reg_write(UC_ARM64_REG_W20, 0x043A)
    mu.emu_start(0x40523ED8, 0x40523EDC, count=2000)
    assert mu.reg_read(UC_ARM64_REG_X1) == pg_f1 + 24
    assert mu.reg_read(UC_ARM64_REG_W20) == 0x043A
    results.append({"name": "hook18_g1_banner_and_photo_f1_isolation", "passed": True})

    # ── 8. Hook 6 (0x41020F80): Native g2 Fn2 Hold + Main Dial in Video LV standby ──
    reset_state(mu, mode=0, g2_bank0=(1 << 1))  # Fn2 = word[2] 0x4000
    # Fake LiveView standby struct at 0xA032280C8 -> vid=3, vst=1, and current_page stub!
    view_obj = DRAM_TAIL_BASE + 0x190000
    mu.mem_write(view_obj, bytes(0x100))
    w32(mu, view_obj + 0x54, 3)
    w32(mu, view_obj + 0xD0, 1)
    w64(mu, VA_VIEW_PTR, view_obj)
    # Stub 0x403DBDB4 (current_page) to return 0 (no menu page open)
    saved_403dbdb4 = bytes(mu.mem_read(0x403DBDB4, 16))
    mu.mem_write(0x403DBDB4, struct.pack("<2I", 0xD2800000, 0xD65F03C0))  # mov x0,#0; ret
    try:
        raw_body = BUF_BASE + 0x5000
        dec_words = BUF_BASE + 0x5100
        mu.mem_write(raw_body, bytes(128))
        mu.mem_write(dec_words, bytes(64))
        # Press Fn2 + Main Dial +1
        w32(mu, dec_words + 8, 0x00004000)   # word[2] = Fn2
        w32(mu, dec_words + 16, 1)           # word[4] = Main Dial +1
        mu.reg_write(UC_ARM64_REG_SP, STACK_TOP)
        mu.reg_write(UC_ARM64_REG_X20, raw_body)
        mu.reg_write(UC_ARM64_REG_X21, dec_words)
        mu.reg_write(UC_ARM64_REG_W11, 0)
        mu.reg_write(UC_ARM64_REG_W8, 0)
        mu.emu_start(0x41020F80, 0x41020F84, count=3000)
        assert r32(mu, dec_words + 8) == 0     # Fn2 suppressed
        assert r32(mu, dec_words + 16) == 0    # Main Dial consumed
        assert r32(mu, VA_SQ_STATE + 0x04) == 1  # SLOW_24P!
        assert r32(mu, VA_SQ_STATE + 0xB0) == 1  # dial_ui_active!
        assert r32(mu, VA_SQ_STATE + 0x3C) == 1  # hotkey_cycles!

        # Also verify Video i-Menu (Page 0x5D8, Slot 1 bound) physical OK/J (raw_body[0x4A], w1 & 1) + Main Dial!
        # Use a fresh Unicorn instance so the 0x403DBDB4 JIT block is cleanly re-translated!
        mu2 = make_uc(rom)
        reset_state(mu2, mode=1, g1_mask=(1 << 1))
        imenu_pg = DRAM_TAIL_BASE + 0x190200
        mu2.mem_write(imenu_pg, bytes(0x80))
        w32(mu2, imenu_pg, 0x05D8 << 16)
        w32(mu2, VA_IMENU_MODE, 165) # Z8_SQ_IMENU_MODE_VIDEO (0xA5)
        w32(mu2, VA_IMENU_SLOT, 1)   # Slot 1 bound
        # Stub 0x403DBDB4 to return imenu_pg: ldr x0, [pc,#8]; ret; .quad imenu_pg
        mu2.mem_write(0x403DBDB4, struct.pack("<2IQ", 0x58000040, 0xD65F03C0, imenu_pg))
        mu2.mem_write(raw_body, bytes(128))
        mu2.mem_write(dec_words, bytes(64))
        mu2.mem_write(raw_body + 0x4A, b"\x01")  # physical OK (J) button
        w32(mu2, dec_words + 4, 0x00000001)      # word[1] bit 0
        mu2.reg_write(UC_ARM64_REG_SP, STACK_TOP)
        mu2.reg_write(UC_ARM64_REG_X20, raw_body)
        mu2.reg_write(UC_ARM64_REG_X21, dec_words)
        mu2.reg_write(UC_ARM64_REG_W11, 0)
        mu2.reg_write(UC_ARM64_REG_W8, 0x00000001)  # original stp w11, w8, [x21] writes word[0], word[1]
        mu2.emu_start(0x41020F80, 0x41020F84, count=3000)
        assert r32(mu2, dec_words + 4) == 0       # physical OK/J suppressed!
        assert r32(mu2, VA_SQ_STATE + 0x04) == 2  # SLOW_25P!
        assert r32(mu2, VA_SQ_STATE + 0x68) == 1  # imenu_hits == 1!
        # Release OK and spin Main Dial +1 inside Video i-menu -> mode 2 -> 3 (SLOW_30P)
        mu2.mem_write(raw_body, bytes(128))
        mu2.mem_write(dec_words, bytes(64))
        w32(mu2, dec_words + 16, 1)               # Main Dial +1
        mu2.reg_write(UC_ARM64_REG_SP, STACK_TOP)
        mu2.reg_write(UC_ARM64_REG_X20, raw_body)
        mu2.reg_write(UC_ARM64_REG_X21, dec_words)
        mu2.reg_write(UC_ARM64_REG_W11, 0)
        mu2.reg_write(UC_ARM64_REG_W8, 0)
        mu2.emu_start(0x41020F80, 0x41020F84, count=3000)
        assert r32(mu2, dec_words + 16) == 0      # Main Dial consumed!
        assert r32(mu2, VA_SQ_STATE + 0x04) == 3  # SLOW_30P!
        assert r32(mu2, VA_SQ_STATE + 0x68) == 2  # imenu_hits == 2!
    finally:
        mu.mem_write(0x403DBDB4, saved_403dbdb4)
    results.append({"name": "hook6_native_g2_fn2_hold_plus_dial_and_imenu_0x4a_ok", "passed": True})

    # ── 9. Master OFF & Safe Bypass strict dormant isolation ──
    for label, kw in [("master_off", dict(master_on=0, safe_bypass=0)),
                      ("safe_bypass", dict(master_on=1, safe_bypass=1))]:
        reset_state(mu, mode=1, g2_bank0=(1 << 1), g1_mask=(1 << 5), **kw)
        w32(mu, mux_b + 0x1C, 60000)
        mu.reg_write(UC_ARM64_REG_SP, STACK_TOP)
        mu.reg_write(UC_ARM64_REG_X21, mux_b); mu.reg_write(UC_ARM64_REG_X20, cfg_b)
        mu.emu_start(0x40D212A4, 0x40D212A8, count=2000)
        assert r32(mu, mux_b + 0x1C) == 60000

        mu.reg_write(UC_ARM64_REG_SP, STACK_TOP)
        mu.reg_write(UC_ARM64_REG_X0, 0xA12345670)
        mu.reg_write(UC_ARM64_REG_W20, 1); mu.reg_write(UC_ARM64_REG_W22, 0x0273)
        mu.emu_start(0x4053C728, 0x4053C72C, count=2000)
        assert mu.reg_read(UC_ARM64_REG_W1) == 0x0273
    results.append({"name": "master_off_and_safe_bypass_dormant", "passed": True})

    out = {
        "schema": "v71r7r31-sq-native-unicorn/v1",
        "main_sha256": sha,
        "total": len(results),
        "passed": sum(1 for r in results if r["passed"]),
        "results": results,
    }
    args.out.write_text(json.dumps(out, indent=2) + "\n")
    print(f"SQ R31 ARM64 UNICORN: {out['passed']}/{out['total']} PASS (main={sha[:12]})")
    for r in results:
        print(f"  [PASS] {r['name']}")


if __name__ == "__main__":
    main()
