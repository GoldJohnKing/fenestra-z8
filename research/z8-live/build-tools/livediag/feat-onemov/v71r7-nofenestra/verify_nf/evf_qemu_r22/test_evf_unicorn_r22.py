#!/usr/bin/env python3
"""Comprehensive ARM64 Unicorn EVF (output=4) Pipeline Verification for r22 Zero-Fenestra.

Directly executes the real compiled ARM64 instructions in r22 final/main.main
(Build ID 0x71b547ed, SHA-256 8329d22f30266881eef5589301c46d6c3607d0beea83d3763d946d7c0d889eaa):
  - Stock 0x40398570 (real ARM64 instructions reading 0xa03229eb0 -> 1 or 4)
  - Group A: pb_output_valid (0x4019baa8) across LCD/EVF/mismatch/HDMI/ZERO
  - Group B: pb_output_backing_rectangle (0x4019baec), pb_output_target_enabled (0x4019bb68),
             pb_output_target_enable (0x4019bb80) arg-order swap (group,out,tgt)->(out,group,tgt)
  - Group C: pb_output_initialize_global (0x4019bb98) LCD->EVF->LCD rebind, FX_BUSY guard,
             foreign root preservation
  - Group D: Shooting fx_native_display_attach_global (0x401a11dc), is_current (0x401a098c),
             is_current_locked (0x401a08b0), present (0x401a11e8) -> live_ui_evf_submit (0x401fdf40)
             -> compositor submit (3, 7) across LCD -> EVF -> LCD
  - Group E: Shooting icon32_compose (0x401ee83c), icon32_shoot_draw (0x401ee760),
             icon32_paint (0x401edd50) -> icon32_select_locked -> 0x4033d8cc(1,4,4) + 0x4033e748(1,4,4,1),
             icon32_owner (0x401edc1c), overlay_target_off (0x401ee710) on EVF (output=4)
  - Group F: Playback pb_display_attach (0x4019cda8), pb_display_is_current (0x4019cda4),
             pb_display_present (0x4019ce34) -> pb_icon32_scene -> icon32_paint on EVF (1,4,4),
             pb_display_detach (0x4019ce38) across LCD -> EVF -> LCD
  - Group G: Pool #6 EVF 3:2 playback sizer patch (0x40cf4620 / 0x40cf4630 -> 0x001C2000)

Native Nikon GUI/OpenVG endpoints are ABI mocks; real guest firmware code runs on Unicorn ARM64.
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
    UC_ARM64_REG_X0,
    UC_ARM64_REG_X1,
    UC_ARM64_REG_X2,
    UC_ARM64_REG_X3,
    UC_ARM64_REG_X4,
    UC_ARM64_REG_X5,
    UC_ARM64_REG_X6,
    UC_ARM64_REG_X7,
    UC_ARM64_REG_X30,
)

EXPECTED_SHA = "8329d22f30266881eef5589301c46d6c3607d0beea83d3763d946d7c0d889eaa"
BASE = 0x40160000
END_PC = 0x40160000
STACK_TOP = 0xA200FF000

# Verified r22 addresses (final/stage0-base.json & final/payload.elf)
VA_PB_OUTPUT_VALID = 0x4019BAA8
VA_PB_OUTPUT_BACKING_RECT = 0x4019BAEC
VA_PB_OUTPUT_TARGET_ENABLED = 0x4019BB68
VA_PB_OUTPUT_TARGET_ENABLE = 0x4019BB80
VA_PB_OUTPUT_INIT_GLOBAL = 0x4019BB98

VA_PB_SCENE_BADGE_BITMAP = 0x4019AC80
VA_PB_DISPLAY_IS_CURRENT = 0x4019CDA4
VA_PB_DISPLAY_ATTACH = 0x4019CDA8
VA_PB_DISPLAY_PRESENT = 0x4019CE34
VA_PB_DISPLAY_DETACH = 0x4019CE38

VA_FX_IS_CURRENT_LOCKED = 0x401A08B0
VA_FX_IS_CURRENT = 0x401A098C
VA_FX_ATTACH_GLOBAL = 0x401A11DC
VA_FX_PRESENT = 0x401A11E8

VA_ICON32_OWNER = 0x401EDC1C
VA_OVERLAY_TARGET_OFF = 0x401EE710
VA_ICON32_SHOOT_DRAW = 0x401EE760
VA_ICON32_COMPOSE = 0x401EE83C
VA_LIVE_UI_EVF_SUBMIT = 0x401FDF40

# Stock C3.11 addresses
VA_STOCK_OUTPUT_CURRENT = 0x40398570  # Real ARM64 code reads *(uint8*)0xa03229eb0 ? 4 : 1
VA_EVF_FLAG = 0xA03229EB0
VA_CURRENT_VIEW_PTR = 0xA032280C8
VA_GLOBAL_ROOT = 0xA03229EE0 + 4 * 0x118  # 0xA0322A340
VA_CALLBACK_SLOT = 0xA02F35F50
VA_NF_REGISTRY_ROOT = 0xA1171B080

# RAM fixtures
REG_ADDR = 0xA10000000
UI_ADDR = 0xA10010000  # sizeof(UiState) = 0x9630
PB_ADDR = 0xA10040000  # sizeof(PbRuntime) = 9672 (0x25C8)
PB_PIXELS_ADDR = 0xA10050000
VIEW_SHOOT = 0xA0282DAB8
VIEW_PB = 0xA0284A0E0
DESC_LCD_ADDR = 0xA02F36868
DESC_EVF_ADDR = 0xA02F39AE8
BACKING_LCD_ADDR = 0xA1C17DA00
BACKING_EVF_ADDR = 0xA1C47DA00
SCRATCH_ADDR = 0xA10090000

# UiState verified offsets (r22 live_ui_metadata & icon32_metadata)
UI_MAGIC = 0x4C50554B
UI_OFF_DISPLAY = 0x2F28
UI_OFF_GATE = 0x46E0
UI_OFF_SCENE = 0x46E8
UI_OFF_CMDS = 0x4710
UI_OFF_BADGE_DATA = 0x4834
UI_OFF_ICON_BLOCKED = 0x9410
UI_OFF_ICON_BACKING = 0x9418
UI_OFF_EVF_DRAWS = 0x9460
UI_OFF_EVF_RESULT = 0x9464
UI_OFF_EVF_SUBMITS = 0x9468

# FxNativeDisplay offsets
D_OFF_SURFACE = 0xC8
D_OFF_SCENE = 0xD0
D_OFF_WIDTH = 0xD8
D_OFF_HEIGHT = 0xDC
D_OFF_ATTACHED = 0xE0
D_OFF_FRAMES = 0xE4
D_OFF_CALLBACKS = 0xE8
D_OFF_ERROR = 0xF0
D_OFF_APP = 0x1780
D_OFF_GLOBAL = 0x1788
D_OFF_VIEWPORT = 0x1790
D_OFF_GATE = 0x1798
D_OFF_READERS = 0x17A0
D_OFF_TARGET = 0x17A8

# PbRuntime offsets (r22 pb_icon32_scene disassembly & runtime.h)
PB_MAGIC = 0x50425549
PB_SIZE = 9672
PB_OFF_GATE = 32
PB_OFF_DISPLAY = 0x740
PB_OFF_SCENE = 0x1F18
PB_OFF_CMDS = 0x1F40

REGS = [
    UC_ARM64_REG_X0,
    UC_ARM64_REG_X1,
    UC_ARM64_REG_X2,
    UC_ARM64_REG_X3,
    UC_ARM64_REG_X4,
    UC_ARM64_REG_X5,
    UC_ARM64_REG_X6,
    UC_ARM64_REG_X7,
]


def run_suite(main_path: Path) -> dict:
    fw = main_path.read_bytes()
    actual_sha = hashlib.sha256(fw).hexdigest()
    assert actual_sha == EXPECTED_SHA, f"SHA mismatch: {actual_sha} != {EXPECTED_SHA}"

    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    uc.mem_map(BASE, (len(fw) + 0xFFF) & ~0xFFF)
    uc.mem_write(BASE, fw)
    for addr, size in [
        (0xA02000000, 0x2000000),
        (0xA10000000, 0x0400000),
        (0xA11700000, 0x0100000),
        (0xA20000000, 0x0100000),
    ]:
        uc.mem_map(addr, size)

    def w(a: int, v: int, n: int = 4) -> None:
        uc.mem_write(a, int(v).to_bytes(n, "little"))

    def r(a: int, n: int = 4) -> int:
        return int.from_bytes(uc.mem_read(a, n), "little")

    def ret(v: int = 0) -> None:
        uc.reg_write(UC_ARM64_REG_X0, v)
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    state = {
        "view_id": 3,
        "view_state": 1,
        "children": [],
        "target_enabled": {(1, 1, 4): 0, (4, 1, 4): 0},
        "dims": {1: (720, 480), 4: (720, 480)},
        "calls": [],
        "vg_calls": [],
        "submits": [],
        "vg_next_img": 100,
        "vg_err": 0,
        "cursor_idx": 0,
        "pending_cb": None,
    }

    def set_hw_output(out: int) -> None:
        assert out in (1, 4)
        w(VA_EVF_FLAG, 1 if out == 4 else 0, 1)

    def setup_descriptors() -> None:
        # Output 1 target 4 descriptor
        uc.mem_write(DESC_LCD_ADDR, bytes(0x60))
        w(DESC_LCD_ADDR + 8, 720, 2)
        w(DESC_LCD_ADDR + 10, 480, 2)
        w(DESC_LCD_ADDR + 0x28, BACKING_LCD_ADDR, 8)
        w(DESC_LCD_ADDR + 0x3C, 0, 4)
        # Output 4 target 4 descriptor
        uc.mem_write(DESC_EVF_ADDR, bytes(0x60))
        w(DESC_EVF_ADDR + 8, 720, 2)
        w(DESC_EVF_ADDR + 10, 480, 2)
        w(DESC_EVF_ADDR + 0x28, BACKING_EVF_ADDR, 8)
        w(DESC_EVF_ADDR + 0x3C, 0, 4)
        w(VA_CALLBACK_SLOT, 0x40325980, 8)

    def hook(u: Uc, pc: int, size: int, _data: object) -> None:
        if pc == END_PC:
            u.emu_stop()
            return
        # Allow real stock 0x40398570..0x40398590 to execute natively!
        if 0x40398570 <= pc <= 0x40398590:
            return
        # Allow our Stage 0 / Stage 1 code to execute natively!
        if 0x40196000 <= pc < 0x40200000:
            return

        x = [u.reg_read(reg) for reg in REGS]

        # Mutex / graphics lock / bind / base init / visible / current_page
        if pc in (0x40D2BFB4, 0x40D2BF60, 0x4031DEDC, 0x4031DEE0, 0x4031E36C, 0x4031E3A8, 0x403F1790):
            ret(0)
            return
        if pc == 0x403DBDB4:  # native_current_page
            ret(0)
            return
        if pc == 0x40393F6C:  # native_view_id
            ret(state["view_id"])
            return
        if pc == 0x40393F28:  # native_view_state
            ret(state["view_state"])
            return
        if pc == 0x4039A0B4:  # native_global_surface(0, 4)
            assert x[1] == 4
            ret(VA_GLOBAL_ROOT)
            return
        if pc == 0x403F1B18:  # native_graphics_current_device() -> group=1
            ret(1)
            return
        if pc == 0x403F0DB8:  # native_global_target(4) -> target=4
            assert x[0] == 4
            ret(4)
            return
        if pc == 0x40340D64:  # native_graphics_backing_rectangle(output, group, target, rect)
            out_id, grp, tgt, rect_ptr = x[0], x[1], x[2], x[3]
            state["calls"].append(("backing_rect", out_id, grp, tgt))
            if out_id in (1, 4) and grp == 1 and tgt == 4:
                ww, hh = state["dims"][out_id]
                u.mem_write(rect_ptr, struct.pack("<4H", 0, 0, ww, hh))
                ret(1)
            else:
                ret(0)
            return
        if pc == 0x403409D4:  # native_graphics_target_enabled(output, group, target)
            key = (x[0], x[1], x[2])
            state["calls"].append(("target_enabled", *key))
            ret(state["target_enabled"].get(key, 0))
            return
        if pc == 0x403409A4:  # native_graphics_target_enable(output, group, target, en)
            key = (x[0], x[1], x[2])
            state["calls"].append(("target_enable", *key, x[3]))
            state["target_enabled"][key] = x[3] & 1
            ret(0)
            return
        if pc == 0x4033D8CC:  # descriptor lookup(group, output, target)
            grp, out_id, tgt = x[0], x[1], x[2]
            state["calls"].append(("desc_lookup", grp, out_id, tgt))
            if grp == 1 and tgt == 4 and out_id == 1:
                ret(DESC_LCD_ADDR)
            elif grp == 1 and tgt == 4 and out_id == 4:
                ret(DESC_EVF_ADDR)
            else:
                ret(0)
            return
        if pc == 0x4033E748:  # VG target select(group, output, target, locked_flag)
            grp, out_id, tgt, flg = x[0], x[1], x[2], x[3]
            state["calls"].append(("vg_select", grp, out_id, tgt, flg))
            ret(1 if (grp == 1 and out_id in (1, 4) and tgt == 4 and flg == 1) else 0)
            return
        if pc == 0x403EFED8:  # native_menu_compositor_submit(progress, groups, outputs)
            state["submits"].append((hex(x[0]), x[1], x[2]))
            ret(0)
            return
        if pc == 0x4031E3D8:  # gui_target_dimensions()
            out_id = 4 if r(VA_EVF_FLAG, 1) else 1
            ww, hh = state["dims"][out_id]
            ret(ww | (hh << 16))
            return
        if pc == 0x403297E4:  # gui_surface_initialize(surface, descriptor)
            surf, desc_p = x[0], x[1]
            assert surf == VA_GLOBAL_ROOT
            u.mem_write(surf, bytes(u.mem_read(desc_p, 0x18)))
            u.mem_write(surf + 0x108, bytes(u.mem_read(desc_p + 0x70, 12)))
            w(surf + 0x48, 0x40325A80, 8)
            w(surf + 0xB0, 0x4032987C, 8)
            state["calls"].append(("surface_init", r(surf + 0x108), r(surf + 0x10C), r(surf + 0x110)))
            ret(0)
            return
        if pc == 0x40325E0C:  # native bounds setter(surface, bounds)
            surf, bounds_p = x[0], x[1]
            assert surf == VA_GLOBAL_ROOT and len(state["children"]) == 0
            bv = bytes(u.mem_read(bounds_p, 8))
            u.mem_write(surf + 0x10, bv)
            u.mem_write(surf + 0x60, bv)
            state["calls"].append(("set_bounds", list(struct.unpack("<4H", bv))))
            ret(0)
            return
        if pc == 0x40C7A304:  # native_list_count(list)
            ret(len(state["children"]))
            return
        if pc == 0x40C7A6B4:  # native_list_begin(list)
            ret(0)
            return
        if pc == 0x40C7A470:  # native_list_next(list, &cursor)
            idx = r(x[1], 8)
            val = state["children"][idx] if idx < len(state["children"]) else 0
            w(x[1], idx + 1, 8)
            ret(val)
            return
        if pc == 0x403F0B54:  # gui_object_insert(surface, obj)
            assert x[0] == VA_GLOBAL_ROOT
            state["children"].append(x[1])
            ret(1)
            return
        if pc == 0x403F0B5C:  # gui_object_remove(surface, obj)
            if x[1] in state["children"]:
                state["children"].remove(x[1])
            ret(1)
            return
        if pc == 0x403F0B58:  # native_menu_find_row_by_id(id, surface)
            for ch in state["children"]:
                if r(ch, 4) == x[0]:
                    ret(ch)
                    return
            ret(0)
            return
        if pc == 0x403F179C:  # gui_get_visible(obj)
            ret(1)
            return
        if pc == 0x4032987C:  # gui_extended_draw_body(surface, p1, p2) -> invoke first child callback!
            # Execute the child object's draw callback directly in guest context by redirecting!
            assert len(state["children"]) == 1, f"expected 1 child, got {state['children']}"
            child = state["children"][0]
            cb = r(child + 0x48, 8)
            assert cb != 0
            state["calls"].append(("gui_extended_draw_body", hex(child), hex(cb)))
            # Tail-call child's draw(child, 0) preserving X30 so it returns right back to caller!
            u.reg_write(UC_ARM64_REG_X0, child)
            u.reg_write(UC_ARM64_REG_X1, 0)
            u.reg_write(UC_ARM64_REG_PC, cb)
            return
        if pc == 0x40329D10:  # native_constant_paint_rectangle
            state["calls"].append(("const_rect",))
            ret(0)
            return
        if pc == 0x402E8444:  # native_rgba_float_conversion
            u.mem_write(x[1], struct.pack("<4f", 1.0, 1.0, 1.0, 1.0))
            ret(0)
            return
        if pc == 0x4038D59C:  # orientation UI policy
            ret(0)
            return
        # OpenVG mocks
        if pc == 0x402517FC:  # vgGetError
            ret(state["vg_err"])
            return
        if pc == 0x40251A84:  # vgGeti
            ret(0)
            return
        if pc == 0x402518A8:  # vgSeti
            ret(0)
            return
        if pc == 0x40251AE8:  # vgGetfv
            u.mem_write(x[2], bytes(16))
            ret(0)
            return
        if pc == 0x40251908:  # vgSetfv
            ret(0)
            return
        if pc == 0x40252E8C:  # vgClear
            state["vg_calls"].append(("vgClear", x[0], x[1], x[2], x[3]))
            ret(0)
            return
        if pc == 0x40253D10:  # vgCreateImage
            h = state["vg_next_img"]
            state["vg_next_img"] += 1
            state["vg_calls"].append(("vgCreateImage", x[0], x[1], x[2], h))
            ret(h)
            return
        if pc == 0x40253F74:  # vgImageSubData
            state["vg_calls"].append(("vgImageSubData", x[0], x[6], x[7]))
            ret(0)
            return
        if pc == 0x40252AC0:  # vgGetMatrix
            u.mem_write(x[0], struct.pack("<9f", 1, 0, 0, 0, 1, 0, 0, 0, 1))
            ret(0)
            return
        if pc == 0x40252A68:  # vgLoadMatrix
            ret(0)
            return
        if pc == 0x4025449C:  # vgDrawImage
            state["vg_calls"].append(("vgDrawImage", x[0]))
            ret(0)
            return
        if pc == 0x40253E40:  # vgDestroyImage
            state["vg_calls"].append(("vgDestroyImage", x[0]))
            ret(0)
            return

        raise AssertionError(f"Unmocked native call @ {pc:#x} args={[hex(v) for v in x[:4]]}")

    uc.hook_add(UC_HOOK_CODE, hook)

    def call(fn: int, *args: int, max_insns: int = 500000) -> int:
        uc.reg_write(UC_ARM64_REG_SP, STACK_TOP)
        uc.reg_write(UC_ARM64_REG_X30, END_PC)
        for reg, val in zip(REGS, args):
            uc.reg_write(reg, val)
        uc.emu_start(fn, END_PC, count=max_insns)
        assert uc.reg_read(UC_ARM64_REG_PC) == END_PC, f"did not return from {fn:#x}, stopped at {uc.reg_read(UC_ARM64_REG_PC):#x}"
        return uc.reg_read(UC_ARM64_REG_X0)

    # Set up FxRegistry @ 0xA1171B080 -> REG_ADDR
    uc.mem_write(REG_ADDR, bytes(64))
    w(REG_ADDR + 0, 0x47525846, 4)  # FXRG
    w(REG_ADDR + 4, 64, 4)  # sizeof(FxRegistry) == 64
    w(REG_ADDR + 8, UI_ADDR, 8)
    w(REG_ADDR + 16, PB_ADDR, 8)
    w(VA_NF_REGISTRY_ROOT, REG_ADDR, 8)
    setup_descriptors()

    checks: dict[str, object] = {}
    passed_cnt = 0
    total_cnt = 0

    def record(name: str, ok: bool, detail: object = None) -> None:
        nonlocal passed_cnt, total_cnt
        total_cnt += 1
        if ok:
            passed_cnt += 1
        checks[name] = {"ok": bool(ok), "detail": detail}
        if not ok:
            print(f"FAIL: {name} -> {detail}")

    # =========================================================================
    # Group A: Stock 0x40398570 + pb_output_valid (0x4019baa8)
    # =========================================================================
    surf_tmp = SCRATCH_ADDR
    for label, surf_out, hw_out, exp in [
        ("A1_LCD_match", 1, 1, 1),
        ("A2_EVF_match", 4, 4, 1),
        ("A3_EVF_vs_LCD", 4, 1, 0),
        ("A4_LCD_vs_EVF", 1, 4, 0),
        ("A5_HDMI_reject", 2, 1, 0),
        ("A6_ZERO_reject", 0, 4, 0),
    ]:
        set_hw_output(hw_out)
        real_hw = call(VA_STOCK_OUTPUT_CURRENT)
        w(surf_tmp + 0x10C, surf_out, 4)
        got = call(VA_PB_OUTPUT_VALID, surf_tmp)
        record(label, real_hw == hw_out and got == exp, {"hw": real_hw, "surf": surf_out, "valid": got})

    # =========================================================================
    # Group B: pb_output_backing_rectangle / target_enabled / target_enable
    #          Verify exact (group, output, target) -> (output, group, target) swap
    # =========================================================================
    rect_buf = SCRATCH_ADDR + 0x200
    for label, hw_out, arg_out, exp_ret in [
        ("B1_backing_rect_LCD", 1, 1, 1),
        ("B2_backing_rect_EVF", 4, 4, 1),
        ("B3_backing_rect_mismatch_EVF_on_LCD", 1, 4, 0),
        ("B4_backing_rect_mismatch_LCD_on_EVF", 4, 1, 0),
    ]:
        set_hw_output(hw_out)
        state["calls"].clear()
        uc.mem_write(rect_buf, bytes(8))
        rc = call(VA_PB_OUTPUT_BACKING_RECT, 1, arg_out, 4, rect_buf)
        rect = list(struct.unpack("<4H", uc.mem_read(rect_buf, 8)))
        ok = rc == exp_ret and (
            (exp_ret == 1 and rect == [0, 0, 720, 480] and state["calls"] == [("backing_rect", arg_out, 1, 4)])
            or (exp_ret == 0 and state["calls"] == [])
        )
        record(label, ok, {"rc": rc, "rect": rect, "calls": state["calls"][:]})

    state["calls"].clear()
    call(VA_PB_OUTPUT_TARGET_ENABLE, 1, 4, 4, 1)
    en_evf = call(VA_PB_OUTPUT_TARGET_ENABLED, 1, 4, 4)
    call(VA_PB_OUTPUT_TARGET_ENABLE, 1, 4, 4, 0)
    dis_evf = call(VA_PB_OUTPUT_TARGET_ENABLED, 1, 4, 4)
    record(
        "B5_target_enable_disable_EVF_arg_swap",
        en_evf == 1 and dis_evf == 0 and state["calls"] == [
            ("target_enable", 4, 1, 4, 1),
            ("target_enabled", 4, 1, 4),
            ("target_enable", 4, 1, 4, 0),
            ("target_enabled", 4, 1, 4),
        ],
        {"en_evf": en_evf, "dis_evf": dis_evf, "calls": state["calls"][:]},
    )

    # =========================================================================
    # Group C: pb_output_initialize_global LCD -> EVF -> LCD + FX_BUSY + Foreign
    # =========================================================================
    uc.mem_write(VA_GLOBAL_ROOT, bytes(0x118))
    state["children"].clear()
    set_hw_output(1)
    rc_c1 = call(VA_PB_OUTPUT_INIT_GLOBAL, VA_GLOBAL_ROOT)
    tup_c1 = [r(VA_GLOBAL_ROOT + 0x108), r(VA_GLOBAL_ROOT + 0x10C), r(VA_GLOBAL_ROOT + 0x110)]
    record("C1_init_cold_LCD", rc_c1 == 0 and r(VA_GLOBAL_ROOT) == 0x7FDF and tup_c1 == [1, 1, 4], {"rc": rc_c1, "id": hex(r(VA_GLOBAL_ROOT)), "tuple": tup_c1})

    # Rebind LCD -> EVF (empty root)
    set_hw_output(4)
    state["calls"].clear()
    rc_c2 = call(VA_PB_OUTPUT_INIT_GLOBAL, VA_GLOBAL_ROOT)
    tup_c2 = [r(VA_GLOBAL_ROOT + 0x108), r(VA_GLOBAL_ROOT + 0x10C), r(VA_GLOBAL_ROOT + 0x110)]
    record("C2_rebind_LCD_to_EVF", rc_c2 == 0 and tup_c2 == [1, 4, 4] and any(c[0] == "set_bounds" for c in state["calls"]), {"rc": rc_c2, "tuple": tup_c2, "calls": state["calls"][:]})

    # Reject rebind while child linked (FX_BUSY == 5)
    state["children"].append(UI_ADDR + UI_OFF_DISPLAY)
    set_hw_output(1)
    rc_c3 = call(VA_PB_OUTPUT_INIT_GLOBAL, VA_GLOBAL_ROOT)
    tup_c3 = [r(VA_GLOBAL_ROOT + 0x108), r(VA_GLOBAL_ROOT + 0x10C), r(VA_GLOBAL_ROOT + 0x110)]
    record("C3_reject_rebind_when_busy", rc_c3 == 5 and tup_c3 == [1, 4, 4], {"rc": rc_c3, "tuple": tup_c3})

    # Unlink child -> rebind EVF -> LCD succeeds
    state["children"].clear()
    rc_c4 = call(VA_PB_OUTPUT_INIT_GLOBAL, VA_GLOBAL_ROOT)
    tup_c4 = [r(VA_GLOBAL_ROOT + 0x108), r(VA_GLOBAL_ROOT + 0x10C), r(VA_GLOBAL_ROOT + 0x110)]
    record("C4_rebind_EVF_to_LCD", rc_c4 == 0 and tup_c4 == [1, 1, 4], {"rc": rc_c4, "tuple": tup_c4})

    # Foreign root preserved untouched
    w(VA_GLOBAL_ROOT, 0x1234, 4)
    before_foreign = bytes(uc.mem_read(VA_GLOBAL_ROOT, 0x118))
    set_hw_output(4)
    rc_c5 = call(VA_PB_OUTPUT_INIT_GLOBAL, VA_GLOBAL_ROOT)
    after_foreign = bytes(uc.mem_read(VA_GLOBAL_ROOT, 0x118))
    record("C5_foreign_root_preserved", rc_c5 == 0 and before_foreign == after_foreign, {"rc": rc_c5, "unchanged": before_foreign == after_foreign})

    # =========================================================================
    # Group D + E: Full Shooting Live View EVF Path
    #   fx_native_display_attach_global -> icon32_compose -> icon32_shoot_draw
    #   -> fx_native_display_present -> live_ui_evf_submit -> compositor(3,7)
    #   -> icon32_owner -> overlay_target_off -> LCD<->EVF<->LCD transitions
    # =========================================================================
    uc.mem_write(VA_GLOBAL_ROOT, bytes(0x118))
    uc.mem_write(UI_ADDR, bytes(0x9630))
    w(UI_ADDR, UI_MAGIC, 4)
    disp_va = UI_ADDR + UI_OFF_DISPLAY
    scene_va = UI_ADDR + UI_OFF_SCENE
    cmds_va = UI_ADDR + UI_OFF_CMDS
    gate_va = UI_ADDR + UI_OFF_GATE
    w(disp_va + D_OFF_GATE, gate_va, 8)
    w(disp_va + 0x17A4, 1, 4)  # exact_colors = 1 (offsetof(FxNativeDisplay, exact_colors) == 0x17A4)
    # Check exact_colors offset from live_ui.c: install() sets u->display.exact_colors = 1u
    # Initialize scene with KEEP clear command for initial attach
    w(scene_va + 0, 720, 4)
    w(scene_va + 4, 480, 4)
    w(scene_va + 8, 16, 4)
    w(scene_va + 12, 1, 4)
    w(scene_va + 16, cmds_va, 8)
    # cmd[0]: FX_SCENE_CLEAR=0, x=FX_SCENE_KEEP=1
    uc.mem_write(cmds_va, struct.pack("<HHHHII", 0, 1, 0, 0, 0, 0))

    state["view_id"] = 3
    state["view_state"] = 1
    w(VA_CURRENT_VIEW_PTR, VIEW_SHOOT, 8)
    state["children"].clear()

    # Step D1: Attach on LCD (output=1)
    set_hw_output(1)
    rc_d1 = call(VA_FX_ATTACH_GLOBAL, disp_va, scene_va)
    tgt_d1 = [r(disp_va + D_OFF_TARGET + i * 4) for i in range(3)]
    cur_d1 = call(VA_FX_IS_CURRENT, disp_va)
    record("D1_shoot_attach_LCD", rc_d1 == 0 and r(disp_va + D_OFF_ATTACHED) == 1 and tgt_d1 == [1, 1, 4] and cur_d1 == 1, {"rc": rc_d1, "target": tgt_d1, "is_current": cur_d1})

    # Step D2: Switch hardware LCD -> EVF -> is_current detects stale immediately!
    set_hw_output(4)
    cur_stale = call(VA_FX_IS_CURRENT, disp_va)
    cur_locked_stale = call(VA_FX_IS_CURRENT_LOCKED, disp_va)
    owner_stale = call(VA_ICON32_OWNER, disp_va, 0x401A0000)
    record("D2_shoot_detect_LCD_stale_on_EVF", cur_stale == 0 and cur_locked_stale == 0 and owner_stale == 0, {"is_current": cur_stale, "locked": cur_locked_stale, "owner": owner_stale})

    # Unlink stale LCD attachment (as icon32_unlink_stale does) and re-attach on EVF!
    state["children"].clear()
    w(disp_va + D_OFF_ATTACHED, 0, 4)
    w(disp_va + D_OFF_ERROR, 0, 4)
    state["calls"].clear()
    rc_d3 = call(VA_FX_ATTACH_GLOBAL, disp_va, scene_va)
    tgt_d3 = [r(disp_va + D_OFF_TARGET + i * 4) for i in range(3)]
    vp_d3 = list(struct.unpack("<4H", uc.mem_read(disp_va + D_OFF_VIEWPORT, 8)))
    root_tup_d3 = [r(VA_GLOBAL_ROOT + 0x108), r(VA_GLOBAL_ROOT + 0x10C), r(VA_GLOBAL_ROOT + 0x110)]
    cur_d3 = call(VA_FX_IS_CURRENT, disp_va)
    owner_d3 = call(VA_ICON32_OWNER, disp_va, 0x401A0000)
    record(
        "D3_shoot_reattach_EVF",
        rc_d3 == 0 and r(disp_va + D_OFF_ATTACHED) == 1 and tgt_d3 == [1, 4, 4] and root_tup_d3 == [1, 4, 4]
        and vp_d3 == [0, 0, 720, 480] and cur_d3 == 1 and owner_d3 == 1
        and state["target_enabled"][(4, 1, 4)] == 1,
        {"rc": rc_d3, "target": tgt_d3, "root_tuple": root_tup_d3, "viewport": vp_d3, "is_current": cur_d3, "owner": owner_d3, "evf_enabled": state["target_enabled"][(4, 1, 4)]},
    )

    # Step E1: icon32_compose on EVF (LIVE_READY = 3, phase = 0)
    call(VA_ICON32_COMPOSE, UI_ADDR, 3, 0)
    sc_w, sc_h, sc_cap, sc_cnt = struct.unpack("<4I", uc.mem_read(scene_va, 16))
    cmd1 = struct.unpack("<HHHHII", uc.mem_read(cmds_va + 16, 16))
    cmd2 = struct.unpack("<HHHHII", uc.mem_read(cmds_va + 32, 16))
    record(
        "E1_icon32_compose_EVF",
        sc_w == 720 and sc_h == 480 and sc_cnt == 3 and cmd1[0] == 3 and cmd2[0] == 4
        and cmd1[1] == 0 and cmd1[2] == 98 and cmd1[3] == 110 and cmd1[4] == 44,
        {"scene_wh": [sc_w, sc_h], "count": sc_cnt, "rect_cmd": list(cmd1), "img_cmd": list(cmd2)},
    )

    # Step E2: Wire icon32_shoot_draw, open gate, call fx_native_display_present on EVF!
    w(disp_va + 0x48, VA_ICON32_SHOOT_DRAW, 8)
    w(gate_va, 3, 8)  # odd = open
    state["calls"].clear()
    state["vg_calls"].clear()
    state["submits"].clear()
    rc_e2 = call(VA_FX_PRESENT, disp_va, scene_va)
    evf_draws = r(UI_ADDR + UI_OFF_EVF_DRAWS)
    evf_result = r(UI_ADDR + UI_OFF_EVF_RESULT)
    evf_submits = r(UI_ADDR + UI_OFF_EVF_SUBMITS)
    icon_backing = r(UI_ADDR + UI_OFF_ICON_BACKING, 8)
    d_err = r(disp_va + D_OFF_ERROR)
    d_frames = r(disp_va + D_OFF_FRAMES)
    d_cbs = r(disp_va + D_OFF_CALLBACKS)
    vg_selected = [c for c in state["calls"] if c[0] == "vg_select"]
    desc_looked = [c for c in state["calls"] if c[0] == "desc_lookup"]
    record(
        "E2_shoot_present_EVF_full_draw_and_submit",
        rc_e2 == 0 and d_err == 0 and d_frames == 1 and d_cbs == 1
        and evf_draws == 1 and evf_result == 1 and evf_submits == 1
        and icon_backing == BACKING_EVF_ADDR
        and desc_looked == [("desc_lookup", 1, 4, 4)]
        and vg_selected == [("vg_select", 1, 4, 4, 1)]
        and state["submits"] == [("0x403efe74", 3, 7)]
        and any(v[0] == "vgDrawImage" for v in state["vg_calls"]),
        {
            "rc": rc_e2,
            "error": d_err,
            "frames": d_frames,
            "callbacks": d_cbs,
            "evf_draws": evf_draws,
            "evf_result": evf_result,
            "evf_submits": evf_submits,
            "icon_backing": hex(icon_backing),
            "desc_lookup": desc_looked,
            "vg_select": vg_selected,
            "submits": state["submits"],
            "vg_calls": state["vg_calls"],
        },
    )

    # Step E3: overlay_target_off on EVF (enabled -> 0, disabled -> 1)
    state["target_enabled"][(4, 1, 4)] = 1
    off_when_on = call(VA_OVERLAY_TARGET_OFF, UI_ADDR)
    state["target_enabled"][(4, 1, 4)] = 0
    off_when_off = call(VA_OVERLAY_TARGET_OFF, UI_ADDR)
    record("E3_overlay_target_off_EVF", off_when_on == 0 and off_when_off == 1, {"when_on": off_when_on, "when_off": off_when_off})

    # Step D4: Switch EVF -> LCD back and verify clean rebind & present on LCD!
    set_hw_output(1)
    cur_evf_stale = call(VA_FX_IS_CURRENT, disp_va)
    state["children"].clear()
    w(disp_va + D_OFF_ATTACHED, 0, 4)
    rc_d4_att = call(VA_FX_ATTACH_GLOBAL, disp_va, scene_va)
    w(disp_va + 0x48, VA_ICON32_SHOOT_DRAW, 8)
    call(VA_ICON32_COMPOSE, UI_ADDR, 3, 0)
    state["calls"].clear()
    state["submits"].clear()
    rc_d4_pres = call(VA_FX_PRESENT, disp_va, scene_va)
    tgt_d4 = [r(disp_va + D_OFF_TARGET + i * 4) for i in range(3)]
    icon_backing_d4 = r(UI_ADDR + UI_OFF_ICON_BACKING, 8)
    record(
        "D4_shoot_return_EVF_to_LCD",
        cur_evf_stale == 0 and rc_d4_att == 0 and rc_d4_pres == 0 and tgt_d4 == [1, 1, 4]
        and icon_backing_d4 == BACKING_LCD_ADDR and r(UI_ADDR + UI_OFF_EVF_SUBMITS) == 2
        and state["submits"] == [("0x403efe74", 3, 7)],
        {"stale": cur_evf_stale, "att_rc": rc_d4_att, "pres_rc": rc_d4_pres, "target": tgt_d4, "backing": hex(icon_backing_d4), "submits": r(UI_ADDR + UI_OFF_EVF_SUBMITS)},
    )

    # =========================================================================
    # Group F: Playback (view=2) LIVE Badge LCD -> EVF -> LCD
    # =========================================================================
    uc.mem_write(VA_GLOBAL_ROOT, bytes(0x118))
    uc.mem_write(PB_ADDR, bytes(PB_SIZE))
    w(PB_ADDR + 0, PB_MAGIC, 4)
    w(PB_ADDR + 4, PB_SIZE, 4)
    pb_gate = PB_ADDR + PB_OFF_GATE
    pb_disp = PB_ADDR + PB_OFF_DISPLAY
    pb_scene = PB_ADDR + PB_OFF_SCENE
    pb_cmds = PB_ADDR + PB_OFF_CMDS
    w(pb_gate, 3, 8)  # open
    state["view_id"] = 2
    state["view_state"] = 1
    w(VA_CURRENT_VIEW_PTR, VIEW_PB, 8)
    state["children"].clear()

    rc_bm = call(VA_PB_SCENE_BADGE_BITMAP, pb_scene, pb_cmds, PB_PIXELS_ADDR, 32768)
    record("F1_pb_scene_badge_bitmap", rc_bm == 0, {"rc": rc_bm})

    # Attach & present on EVF directly (output=4)
    set_hw_output(4)
    state["calls"].clear()
    state["vg_calls"].clear()
    state["submits"].clear()
    rc_f2_att = call(VA_PB_DISPLAY_ATTACH, pb_disp, pb_scene, pb_gate)
    cur_f2 = call(VA_PB_DISPLAY_IS_CURRENT, pb_disp)
    rc_f2_pres = call(VA_PB_DISPLAY_PRESENT, pb_disp, pb_scene)
    pb_tgt_f2 = [r(pb_disp + D_OFF_TARGET + i * 4) for i in range(3)]
    pb_vg_sel = [c for c in state["calls"] if c[0] == "vg_select"]
    record(
        "F2_pb_attach_and_present_EVF",
        rc_f2_att == 0 and cur_f2 == 1 and rc_f2_pres == 0 and pb_tgt_f2 == [1, 4, 4]
        and pb_vg_sel == [("vg_select", 1, 4, 4, 1)]
        and state["submits"] == [("0x403efe74", 3, 7)]
        and any(v[0] == "vgDrawImage" for v in state["vg_calls"]),
        {"att_rc": rc_f2_att, "is_current": cur_f2, "pres_rc": rc_f2_pres, "target": pb_tgt_f2, "vg_select": pb_vg_sel, "submits": state["submits"], "vg_calls": state["vg_calls"]},
    )

    # Switch Playback EVF -> LCD: is_current becomes 0, detach unlinks cleanly without touching stale EVF, re-attach on LCD succeeds!
    set_hw_output(1)
    cur_f3_stale = call(VA_PB_DISPLAY_IS_CURRENT, pb_disp)
    w(pb_gate, 4, 8)  # closed
    state["vg_calls"].clear()
    call(VA_PB_DISPLAY_DETACH, pb_disp)
    det_att = r(pb_disp + D_OFF_ATTACHED)
    det_children = len(state["children"])
    det_vg_untouched = len(state["vg_calls"]) == 0
    w(pb_gate, 5, 8)  # reopen
    state["calls"].clear()
    state["submits"].clear()
    rc_f3_att = call(VA_PB_DISPLAY_ATTACH, pb_disp, pb_scene, pb_gate)
    rc_f3_pres = call(VA_PB_DISPLAY_PRESENT, pb_disp, pb_scene)
    pb_tgt_f3 = [r(pb_disp + D_OFF_TARGET + i * 4) for i in range(3)]
    record(
        "F3_pb_EVF_to_LCD_detach_reattach",
        cur_f3_stale == 0 and det_att == 0 and det_children == 0 and det_vg_untouched
        and rc_f3_att == 0 and rc_f3_pres == 0 and pb_tgt_f3 == [1, 1, 4]
        and state["submits"] == [("0x403efe74", 3, 7)],
        {"stale": cur_f3_stale, "detached": det_att == 0, "children_after_detach": det_children, "stale_evf_vg_untouched": det_vg_untouched, "reatt_rc": rc_f3_att, "repres_rc": rc_f3_pres, "target": pb_tgt_f3},
    )

    # =========================================================================
    # Group G: Pool #6 EVF 3:2 playback sizer patch (0x40cf4620 / 0x40cf4630)
    # =========================================================================
    insn1 = struct.unpack_from("<I", fw, 0x40CF4620 - BASE)[0]
    insn2 = struct.unpack_from("<I", fw, 0x40CF4630 - BASE)[0]
    record(
        "G1_evf_pool6_sizer_0x1c2000",
        insn1 == 0x5284000D and insn2 == 0x72A0038D,
        {"0x40cf4620": hex(insn1), "0x40cf4630": hex(insn2), "slot_bytes": "0x001c2000 (1280x960x1.5)"},
    )

    return {
        "schema": "v71r7r22-nofenestra.evf-full-unicorn/v1",
        "main_sha256": actual_sha,
        "build_id": hex(struct.unpack_from("<I", fw, 0x401FE060 - BASE)[0]),
        "passed": passed_cnt == total_cnt,
        "cases_passed": passed_cnt,
        "cases_total": total_cnt,
        "checks": checks,
        "scope": "Real ARM64 r22 instructions on Unicorn with native GUI/OpenVG ABI mocks; physical EVF panel timing not proved.",
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--main", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    res = run_suite(args.main)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(res, indent=2) + "\n")
    print(f"EVF Unicorn r22: {res['cases_passed']}/{res['cases_total']} PASS (passed={res['passed']})")
    if not res["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
