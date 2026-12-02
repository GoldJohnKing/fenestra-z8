#!/usr/bin/env python3
"""ARM64 Unicorn binary verification of Zero-Fenestra Read-Only USB PTP (r23)
executed directly out of final/main.main AND exercised end-to-end by the real
Python host client stack (ptp_client.py, ptp_identity.py, ptp_rtos.py, z8_nf_probe.py)!
"""
from __future__ import annotations

import hashlib
import json
import struct
import sys
from pathlib import Path

from unicorn import UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM, UC_PROT_ALL, Uc
from unicorn.arm64_const import (
    UC_ARM64_REG_LR,
    UC_ARM64_REG_PC,
    UC_ARM64_REG_SP,
    UC_ARM64_REG_X0,
    UC_ARM64_REG_X1,
    UC_ARM64_REG_X2,
    UC_ARM64_REG_X3,
    UC_ARM64_REG_X4,
    UC_ARM64_REG_X8,
    UC_ARM64_REG_X9,
)

HERE = Path(__file__).resolve().parent
V71 = HERE.parent
TOOLS = V71 / "tools"
sys.path.insert(0, str(TOOLS))

from ptp_client import Client, PtpError  # noqa: E402
from ptp_rtos import RtosDebug  # noqa: E402
import z8_nf_probe  # noqa: E402

BASE = 0x40160000
STOP_ADDR = 0x47FF0000

# Stock Z8 C3.11 ROM hook & callback addresses
VA_HOOK_LOOKUP     = 0x407DEA74
VA_RESUME_LOOKUP   = 0x407DEA84
VA_HOOK_SESSION    = 0x407DD4A0
VA_RESUME_SESSION  = 0x407DD4B0
VA_HOOK_OPS        = 0x40356A74
VA_RESUME_OPS      = 0x40356A84

VA_HEAP_ALLOC      = 0x40D2C408
VA_HEAP_FREE       = 0x40D2C448
VA_PTP_PAYLOAD     = 0x407DEFE4
VA_PTP_CAPACITY    = 0x407DF020
VA_PTP_INCOMING    = 0x407DF0C8
VA_PTP_RESPONSE    = 0x407DF0D4
VA_PTP_SEND        = 0x407DF3C4

VA_PTP_SESSION_VAR = 0xA047CE474
VA_PTP_OPS_VAR     = 0xA047CECD8

VA_CSL1            = 0xA1171B000
VA_QUIESCE         = 0xA1171B050
VA_REGISTRY_ROOT   = 0xA1171B080
VA_NF_CTRL         = 0xA1171B090
VA_ANCHOR          = 0xA11640000

HEAP_BASE          = 0xA10000000
STACK_TOP          = 0xA101FF000
USB_BUF_BASE       = 0xA10200000
USB_PAYLOAD_VA     = USB_BUF_BASE + 0x0000
USB_INCOMING_VA    = USB_BUF_BASE + 0x1000
USB_REQ_VA         = USB_BUF_BASE + 0x2000
USB_OPS_OUT_VA     = USB_BUF_BASE + 0x3000
FAKE_FXREG_VA      = 0xA10300000


class UnicornZ8PtpHarness:
    def __init__(self, main_path: Path, ranges_path: Path):
        self.main_bytes = main_path.read_bytes()
        self.main_sha = hashlib.sha256(self.main_bytes).hexdigest()
        ranges = json.loads(ranges_path.read_text())
        self.syms = {k: int(v) for k, v in ranges["symbols"].items()}
        self.build_id = struct.unpack_from("<I", self.main_bytes, 0x401FE060 - BASE)[0]

        self.mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        # Map full MAIN image (aligned to 4 KiB) + stop page
        rom_map_sz = ((len(self.main_bytes) + 0xFFFF) & ~0xFFFF)
        self.mu.mem_map(BASE, rom_map_sz, UC_PROT_ALL)
        self.mu.mem_write(BASE, self.main_bytes)
        self.mu.mem_map(STOP_ADDR, 0x10000, UC_PROT_ALL)

        # Map required DRAM slices
        for va, sz in (
            (0xA02810000, 0x10000),  # PANEL_BANK_L0
            (0xA02E7E000, 0x10000),  # XM6 state
            (0xA0306C000, 0x10000),  # PANEL_BANK_R5
            (0xA047CE000, 0x10000),  # stock PTP session/ops table
            (0xA10000000, 0x400000), # heap, stack, USB buffers, FxRegistry
            (0xA11640000, 0x10000),  # V71R7 anchor + flight ring
            (0xA1171B000, 0x10000),  # CSL1, quiesce, FxRegistry root, Z8NfControlState
        ):
            self.mu.mem_map(va, sz, UC_PROT_ALL)

        self.heap_next = HEAP_BASE
        self.allocs: list[tuple[int, int]] = []
        self.last_resp_code = 0
        self.last_resp_mode = 0
        self.last_sent = b""
        self.orig_lookup_hit = None
        self.orig_session_hit = None
        self.orig_ops_hit = False

        # Initialize FxRegistry @ FAKE_FXREG_VA and link at 0xA1171B080
        self.mu.mem_write(FAKE_FXREG_VA, struct.pack("<II", 0x47525846, 64))
        self.mu.mem_write(VA_REGISTRY_ROOT, struct.pack("<Q", FAKE_FXREG_VA))

        # Populate CSL1 ('CSL1', drive=1 'A') & Anchor ('V717')
        self.mu.mem_write(VA_CSL1, struct.pack("<II", 0x314C5343, 1))
        self.mu.mem_write(VA_ANCHOR, struct.pack("<II", 0x56373137, 0x05))

        # Populate stock PTP session=1 and stock operations table [0x1001, 0x1002, 0x1003]
        self.mu.mem_write(VA_PTP_SESSION_VAR, struct.pack("<I", 1))
        self.mu.mem_write(VA_PTP_OPS_VAR, struct.pack("<I3H", 3, 0x1001, 0x1002, 0x1003))

        self.mu.hook_add(UC_HOOK_CODE, self._on_code)

    def set_ctrl(self, boot_phase: int, safe_bypass: int, active_drive: int = 1, c64_limit: int = 64):
        raw = bytearray(112)
        struct.pack_into("<I", raw, 0x00, 0x31464E5A)  # 'ZNF1'
        struct.pack_into("<I", raw, 0x04, boot_phase)
        struct.pack_into("<I", raw, 0x08, safe_bypass)
        struct.pack_into("<I", raw, 0x0C, 1 if safe_bypass else 0)
        struct.pack_into("<I", raw, 0x10, 0 if safe_bypass else 0x1F)
        struct.pack_into("<I", raw, 0x14, active_drive)
        struct.pack_into("<I", raw, 0x1C, c64_limit)
        struct.pack_into("<I", raw, 0x38, 7)  # cfg_saves_ok
        self.mu.mem_write(VA_NF_CTRL, bytes(raw))

    def _ret(self, val: int | None = None):
        if val is not None:
            self.mu.reg_write(UC_ARM64_REG_X0, val & 0xFFFFFFFFFFFFFFFF)
        self.mu.reg_write(UC_ARM64_REG_PC, self.mu.reg_read(UC_ARM64_REG_LR))

    def _on_code(self, uc: Uc, addr: int, size: int, user_data):
        if addr == VA_HEAP_ALLOC:
            sz = uc.reg_read(UC_ARM64_REG_X0)
            p = (self.heap_next + 63) & ~63
            self.heap_next = p + max(64, sz)
            self.allocs.append((p, sz))
            self._ret(p)
        elif addr == VA_HEAP_FREE:
            self._ret(0)
        elif addr == VA_PTP_PAYLOAD:
            self._ret(USB_PAYLOAD_VA)
        elif addr == VA_PTP_CAPACITY:
            self._ret(2048)
        elif addr == VA_PTP_INCOMING:
            self._ret(USB_INCOMING_VA)
        elif addr == VA_PTP_RESPONSE:
            self.last_resp_code = uc.reg_read(UC_ARM64_REG_X1) & 0xFFFFFFFF
            self.last_resp_mode = uc.reg_read(UC_ARM64_REG_X4) & 0xFFFFFFFF
            self._ret(0)
        elif addr == VA_PTP_SEND:
            buf_va = uc.reg_read(UC_ARM64_REG_X1)
            n = uc.reg_read(UC_ARM64_REG_X2) & 0xFFFFFFFF
            self.last_sent = bytes(uc.mem_read(buf_va, n))
            self._ret(1)
        elif addr == VA_RESUME_LOOKUP:
            self.orig_lookup_hit = (uc.reg_read(UC_ARM64_REG_X0) & 0xFFFFFFFF, uc.reg_read(UC_ARM64_REG_X9))
            self._ret(0xDEAD1001)
        elif addr == VA_RESUME_SESSION:
            self.orig_session_hit = (uc.reg_read(UC_ARM64_REG_X0) & 0xFFFFFFFF, uc.reg_read(UC_ARM64_REG_X8))
            uc.mem_write(VA_PTP_SESSION_VAR, struct.pack("<I", uc.reg_read(UC_ARM64_REG_X0) & 0xFFFFFFFF))
            self._ret(0)
        elif addr == VA_RESUME_OPS:
            self.orig_ops_hit = True
            # Undo prologue (str x22, [sp,#-0x30]!; stp x21,x20; stp x19,x30) cleanly before returning
            sp = uc.reg_read(UC_ARM64_REG_SP)
            lr = struct.unpack("<Q", uc.mem_read(sp + 0x28, 8))[0]
            uc.reg_write(UC_ARM64_REG_SP, sp + 0x30)
            uc.reg_write(UC_ARM64_REG_LR, lr)
            self._ret(10)  # stock 4 + 3*2 bytes

    def call(self, fn_va: int, *args: int) -> int:
        self.mu.reg_write(UC_ARM64_REG_SP, STACK_TOP)
        self.mu.reg_write(UC_ARM64_REG_LR, STOP_ADDR)
        regs = (UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2, UC_ARM64_REG_X3, UC_ARM64_REG_X4)
        for r, v in zip(regs, args):
            self.mu.reg_write(r, v & 0xFFFFFFFFFFFFFFFF)
        self.mu.emu_start(fn_va, STOP_ADDR, count=500000)
        return self.mu.reg_read(UC_ARM64_REG_X0)

    def usb_exchange(self, opcode: int, params: tuple[int, ...], payload: bytes | None, auto_poll: bool = True) -> bytes:
        desc_va = self.call(VA_HOOK_LOOKUP, opcode)
        assert 0x401B0000 <= desc_va < 0x401E2000, f"Unexpected descriptor VA {desc_va:#x}"
        desc = self.mu.mem_read(desc_va, 64)
        d_op, d_dir, _, _, _, fn_buf, fn_pre, fn_exe, _ = struct.unpack("<IIQQQQQQQ", desc)
        assert d_op == opcode

        req = struct.pack("<IHHI", 12 + 4 * len(params), 1, opcode, 77) + struct.pack(f"<{len(params)}I", *params)
        self.mu.mem_write(USB_REQ_VA, req)
        self.last_resp_code = 0
        self.last_sent = b""

        if payload is not None:
            assert d_dir == 2 and fn_buf != 0
            # Call buffer(desc, req, &out_ptr, &out_bytes)
            out_ptr_va = USB_BUF_BASE + 0x3800
            out_len_va = USB_BUF_BASE + 0x3808
            ok_b = self.call(fn_buf, desc_va, USB_REQ_VA, out_ptr_va, out_len_va)
            assert ok_b == 1
            buf_dst = struct.unpack("<Q", self.mu.mem_read(out_ptr_va, 8))[0]
            assert buf_dst == USB_PAYLOAD_VA
            self.mu.mem_write(USB_PAYLOAD_VA, payload)
            inc = struct.pack("<IHHI", 12 + len(payload), 2, opcode, 77)
            self.mu.mem_write(USB_INCOMING_VA, inc)

        ok_p = self.call(fn_pre, desc_va, USB_REQ_VA)
        assert ok_p == 1
        self.call(fn_exe, desc_va, USB_REQ_VA)
        if self.last_resp_code != 0x2001:
            raise PtpError(self.last_resp_code)
        if auto_poll and opcode == 0x95E1:
            self.call(self.syms["z8_nf_ptp_poll"])
        return self.last_sent


class UnicornTransport:
    def __init__(self, harness: UnicornZ8PtpHarness):
        self.h = harness
        self.identity = {"model": "Z 8", "version": "V4.08"}

    def read(self, opcode, params, maximum):
        return self.h.usb_exchange(opcode, tuple(params), None)

    def write(self, opcode, params, payload):
        self.h.usb_exchange(opcode, tuple(params), bytes(payload))


def main() -> None:
    main_path = V71 / "final/main.main"
    ranges_path = V71 / "final/stage1-ranges.json"
    h = UnicornZ8PtpHarness(main_path, ranges_path)
    results = {}

    # ── Case 1: Safe Bypass (boot_phase=3, safe_bypass=1) ──────────────────────
    h.set_ctrl(boot_phase=3, safe_bypass=1, active_drive=0, c64_limit=9)
    h.call(h.syms["z8_nf_ptp_poll"])
    assert len(h.allocs) == 0, f"Safe bypass allocated {h.allocs}!"
    spare2 = struct.unpack("<Q", h.mu.mem_read(FAKE_FXREG_VA + 48, 8))[0]
    assert spare2 == 0, f"Safe bypass populated spare[2]={spare2:#x}!"
    assert h.call(h.syms["z8_nf_ptp_status_ui"], 0) == 0

    # Stock operations passes straight through unmodified
    h.orig_ops_hit = False
    n_ops = h.call(VA_HOOK_OPS, USB_OPS_OUT_VA, 512, VA_PTP_OPS_VAR)
    assert h.orig_ops_hit and n_ops == 10

    # Stock lookup 0x1001 replays exact preimage (x9 == 0xA047CE4E0)
    h.orig_lookup_hit = None
    ret_l = h.call(VA_HOOK_LOOKUP, 0x1001)
    assert ret_l == 0xDEAD1001 and h.orig_lookup_hit == (0x1001, 0xA047CE4E0), h.orig_lookup_hit

    # HELLO under Safe Bypass cleanly returns 0x2005 (Operation Not Supported)
    try:
        h.usb_exchange(0x95E0, (), None)
        raise AssertionError("HELLO succeeded under Safe Bypass!")
    except PtpError as exc:
        assert exc.code == 0x2005, hex(exc.code)
    results["case1_safe_bypass_zero_alloc_and_stock_passthrough"] = True

    # ── Case 2: Active Pure EL1 Mode (boot_phase=2, safe_bypass=0) ────────────
    h.set_ctrl(boot_phase=2, safe_bypass=0, active_drive=1, c64_limit=64)
    h.call(h.syms["z8_nf_ptp_poll"])
    assert len(h.allocs) == 1 and 5000 <= h.allocs[0][1] <= 6000, h.allocs
    spare2 = struct.unpack("<Q", h.mu.mem_read(FAKE_FXREG_VA + 48, 8))[0]
    assert spare2 == h.allocs[0][0]
    assert h.call(h.syms["z8_nf_ptp_status_ui"], 0) == 1

    # GetDeviceInfo operations table extended with 0x95e0..0x95e3
    h.orig_ops_hit = False
    n_ops = h.call(VA_HOOK_OPS, USB_OPS_OUT_VA, 512, VA_PTP_OPS_VAR)
    assert not h.orig_ops_hit and n_ops == 4 + 7 * 2, (h.orig_ops_hit, n_ops)
    ops_buf = bytes(h.mu.mem_read(USB_OPS_OUT_VA, n_ops))
    cnt = struct.unpack_from("<I", ops_buf, 0)[0]
    ops_list = list(struct.unpack_from(f"<{cnt}H", ops_buf, 4))
    assert ops_list == [0x1001, 0x1002, 0x1003, 0x95E0, 0x95E1, 0x95E2, 0x95E3], ops_list
    results["case2_active_lazy_alloc_and_deviceinfo_ops"] = {
        "ptp_struct_bytes": h.allocs[0][1],
        "extended_ops": [hex(x) for x in ops_list],
    }

    # ── Case 3: Real Python ptp_client + ptp_rtos + z8_nf_probe over ARM64! ───
    tr = UnicornTransport(h)
    client = Client(tr)
    hello = client.hello()
    assert hello["firmware"] == "C 3.11"
    assert hello["model"] == "Nikon Z8"
    assert hello["job_control"] is True
    assert hello["linux_backend"] is False
    assert hello["identity_available"] is True
    assert hello["capabilities"] == 0x143
    assert hello["identity"]["build_identity"][:8] == struct.pack("<I", h.build_id).hex()

    # STATUS (op 1) + ECHO (op 2)
    st_raw = client.query(1)
    st_words = struct.unpack("<8I", st_raw)
    assert st_words[0] == 311 and st_words[1] == 1 and st_words[2] == 0x143
    assert st_words[3] == h.build_id and st_words[7] == 0x31464E5A
    echo_in = b"Z8-NoFenestra-r23-ARM64-OK"
    assert client.query(2, echo_in) == echo_in

    # ReadOnlyReader + z8_nf_probe snapshot + EL1 registers
    rm = z8_nf_probe.ReadOnlyReader(client)
    regs = rm.debug.registers()
    assert "CurrentEL" in regs and "CNTPCT_EL0" in regs
    ptrs = z8_nf_probe.resolve_nf_ptrs(rm)
    assert ptrs["nf_ptp"] == spare2
    snap = z8_nf_probe.take_snapshot(rm, ptrs)
    assert int(snap["build_id"], 16) == h.build_id
    assert snap["nf_ctrl"]["magic_ok"] is True
    assert snap["nf_ctrl"]["boot_phase_name"] == "ACTIVE"
    assert snap["nf_ctrl"]["c64_limit"] == 64
    assert snap["csl1"]["drive"] == "A"

    # Read-only security self-test against REAL ARM64 binary!
    ro_checks = z8_nf_probe.run_selftest_ro(client, rm.debug)
    assert len(ro_checks) == 6
    results["case3_python_client_and_ro_selftest"] = {
        "hello_firmware": hello["firmware"],
        "hello_model": hello["model"],
        "capabilities": hex(hello["capabilities"]),
        "build_id": hex(h.build_id),
        "ro_selftest_checks": ro_checks,
    }

    # ── Case 4: CONTROL + Session Disconnect + Standby Quiesce & Wake ─────────
    ctl = client.job_control(0)
    assert ctl["state"] == 3 and ctl["terminal"] is True
    ctl_rel = client.release()
    assert ctl_rel["state"] == 5

    # USB session change (1 -> 2) disconnects active FXP2 session & replays preimage (x8 == 0xA047CE474)
    h.orig_session_hit = None
    h.call(VA_HOOK_SESSION, 2)
    assert h.orig_session_hit == (2, 0xA047CE474), h.orig_session_hit
    try:
        client.job_control(0)
        raise AssertionError("Stale session accepted after USB session change!")
    except PtpError as exc:
        assert exc.code == 0x201D, hex(exc.code)

    # Standby quiesce -> disables endpoint & restores stock operations pass-through
    h.mu.mem_write(VA_QUIESCE, struct.pack("<I", 1))
    h.call(h.syms["z8_nf_ptp_quiesce"])
    assert h.call(h.syms["z8_nf_ptp_status_ui"], 0) == 0
    h.orig_ops_hit = False
    assert h.call(VA_HOOK_OPS, USB_OPS_OUT_VA, 512, VA_PTP_OPS_VAR) == 10 and h.orig_ops_hit

    # Wake -> clears quiesce -> next poll re-enables cleanly & new HELLO succeeds!
    h.mu.mem_write(VA_QUIESCE, struct.pack("<I", 0))
    h.call(h.syms["z8_nf_ptp_poll"])
    assert h.call(h.syms["z8_nf_ptp_status_ui"], 0) == 1
    client2 = Client(tr)
    hello2 = client2.hello()
    assert hello2["session"] != hello["session"]
    results["case4_control_session_standby_wake"] = True

    report = {
        "schema": "v71r7r23.nf-ptp-arm64-unicorn/v1",
        "main_sha256": h.main_sha,
        "build_id": hex(h.build_id),
        "cases_passed": 4,
        "cases_total": 4,
        "passed": True,
        "results": results,
    }
    out_json = HERE / "nf_ptp_unicorn_r23.json"
    out_json.write_text(json.dumps(report, indent=2) + "\n")
    print("NF_PTP_UNICORN_R23_PASS", json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
