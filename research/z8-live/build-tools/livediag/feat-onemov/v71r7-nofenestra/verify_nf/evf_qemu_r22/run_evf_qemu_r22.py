#!/usr/bin/env python3
"""Whole-Guest QEMU EVF (output=4) End-to-End Verification Driver for r22 Zero-Fenestra.

Runs r22 final/main.main (8329d22f..., Build ID 0x71b547ed) under
model4/qemu-system-aarch64-eye (nikon-z8-full-lab, EX03.00 native MCU,
eye-peer-model=on, authentic eye-gpio-input LCD -> EVF -> LCD transitions,
SPI ch8 + ch9 9/16-bit EVF OLED clocking, Z8_TOLERATE=15431000:15432000)
with a sparse copy of r22 Phase 1's active exFAT card (Live Photo ON,
FilmSim HDF Weak, 3D LUT WarmFilm.cube + Layer 0, Portrait ON, ZERO .wlm).
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

EXPECTED_MAIN_SHA = "8329d22f30266881eef5589301c46d6c3607d0beea83d3763d946d7c0d889eaa"
EXPECTED_MCU_SHA = "8ce129fa3689d1d619f25ba1c44a3a9f1964c76fe77b95adeb4ea912463c8c63"

TOOLS_DIR = Path("/home/ycx/Nikon/rdwing-z8-qemu/tools")
DRIVER8_DIR = Path("/home/ycx/fxfix/v53-evf/driver8")
QEMU_EYE = Path("/home/ycx/fxfix/v53-evf/model4/qemu-system-aarch64-eye")
RAW_IN = Path("/home/ycx/Nikon/z8-qemu/.local/input.raw")
MCU_BIN = Path("/home/ycx/fxfix/exmcu/EX.bi")
MAIN_BIN = Path("/home/ycx/fxfix/onemov/v71r7-nofenestra/verify_qemu/main.main")
CARD_SRC = Path("/home/ycx/fxfix/onemov/v71r7-nofenestra/verify_qemu/runs_r22/p1_saved_card.img")
WORK_DIR = Path("/home/ycx/fxfix/onemov/v71r7-nofenestra/verify_qemu/evf_r22")


def main() -> None:
    os.environ["Z8_TOLERATE"] = "15431000:15432000"
    sys.path.insert(0, str(TOOLS_DIR))
    sys.path.insert(0, str(DRIVER8_DIR))
    sys.path.insert(0, str(Path(__file__).resolve().parent))

    actual_sha = hashlib.sha256(MAIN_BIN.read_bytes()).hexdigest()
    assert actual_sha == EXPECTED_MAIN_SHA, f"main SHA mismatch: {actual_sha}"
    mcu_sha = hashlib.sha256(MCU_BIN.read_bytes()).hexdigest()
    assert mcu_sha == EXPECTED_MCU_SHA, f"MCU SHA mismatch: {mcu_sha}"

    out_dir = WORK_DIR / "run_r22_evf"
    if out_dir.exists():
        shutil.rmtree(out_dir)
    card_copy = WORK_DIR / "evf_card_r22.raw"
    if card_copy.exists():
        card_copy.unlink()
    subprocess.run(
        ["cp", "--reflink=auto", "--sparse=always", str(CARD_SRC), str(card_copy)],
        check=True,
    )

    import runtime
    import full_guest
    from rom_inputs import attach
    from service_serial8 import WritePeer
    from z8_global1_boundary_input import Peer as BoundaryPeer
    from control import png_from_ppm
    import movie_inputs
    import virtual_card
    import evf_observer_r22 as observer

    full_guest.MAIN_SHA = EXPECTED_MAIN_SHA
    source_manifest = json.loads((runtime.ROOT / "source-manifest.json").read_text())

    def _verify(p):
        p = Path(p).resolve()
        assert p == MAIN_BIN.resolve() and hashlib.sha256(p.read_bytes()).hexdigest() == EXPECTED_MAIN_SHA
        return p, source_manifest

    runtime.verify = _verify

    g = full_guest.Guest(MAIN_BIN, QEMU_EYE, RAW_IN, out_dir)
    idx = g.command.index("-M") + 1
    g.command[idx] += ",eye-peer-model=on"
    g.command[idx] = (
        g.command[idx].replace("nikon-z8-lab,", "nikon-z8-full-lab,zr-sd-empty-fixture=on,")
        + f",mcu-image={MCU_BIN},mcu-pins=G1=1:G13=1:G14=1:G15=1"
    )
    profile = json.loads((TOOLS_DIR / "experimental-shared221-profile.json").read_text())
    props = dict(profile["properties"])
    props["ccomp-gpio-model"] = "off"
    g.command[idx] += "," + ",".join(f"{k}={v}" for k, v in props.items())
    g.command[g.command.index("-smp") + 1] = "4,maxcpus=5"
    for ch in range(1, 7):
        g.command += ["-chardev", f"file,id=z8-ex-usart{ch},path={g.out / f'ex-usart{ch}-tx.log'}"]
    g.command += ["-device", f"loader,file={MAIN_BIN},addr=0x40160000,force-raw=on,cpu-num=0"]

    attach(g)
    # Match launch-eye8.sh movie_inputs flags
    class _Args:
        experimental_boundary_inputs = True
        experimental_sensor_source_clock = True
        experimental_yuv_channels = True
        experimental_movie_selector16 = True

    movie_inputs.attach(g, _Args())
    virtual_card.attach(g, card_copy, playback=True, native_mcu=True)

    wall_limit = 900.0
    virtual_limit = 30.0
    t_wall_start = time.monotonic()

    try:
        with g:
            g.rsp("z1,40160000,4")
            spi8 = WritePeer(g)
            spi9 = WritePeer(g, channel=9, wire_bits=9, allow_dummy_rx=True)
            boundary = BoundaryPeer(
                g, 33, auxiliary_masked=True, auxiliary1_masked=True, global0_bit26=True
            )
            g.qmp.command("cont")
            next_sample = time.monotonic()
            while time.monotonic() - t_wall_start < wall_limit:
                if "Z8_UNKNOWN" in g.log():
                    break
                if not g.qmp.command("query-status")["running"]:
                    g.data["unexpected_native_stop"] = True
                    break
                boundary.tick()
                channels = json.loads(g.qmp.command("qom-get", path="/machine", property="serial-state"))
                spi8.clock_if_ready(channels[8])
                spi9.clock_if_ready(channels[9])
                now = time.monotonic()
                if now >= next_sample:
                    rc_state = json.loads(g.qmp.command("qom-get", path="/machine", property="runtime-clock-state"))
                    vt = rc_state["virtual_ns"] / 1e9
                    observer.sample(g, rc_state["virtual_ns"])
                    next_sample = now + 0.5
                    if vt >= virtual_limit:
                        break
                time.sleep(0.002)

            g.qmp.command("stop")
            g.qmp.command("screendump", filename=str(g.out / "final.ppm"))
            if (g.out / "final.ppm").stat().st_size > 100:
                (g.out / "final.png").write_bytes(png_from_ppm(g.out / "final.ppm"))
            g.data["final_scanout"] = json.loads(
                g.qmp.command("qom-get", path="/machine", property="engine1548-scanout-state")
            )
            g.data["final_eye"] = json.loads(
                g.qmp.command("qom-get", path="/machine", property="eye-gpio-state")
            )
            g.data["final_raw_pipeline"] = json.loads(
                g.qmp.command("qom-get", path="/machine", property="raw-pipeline-state")
            )
    finally:
        (out_dir / "result.json").write_text(json.dumps(g.data, indent=2) + "\n")

    # =========================================================================
    # Analyze eye-ui.jsonl + stderr.log and generate pass/fail report
    # =========================================================================
    stderr_txt = (out_dir / "stderr.log").read_text(errors="replace") if (out_dir / "stderr.log").exists() else ""
    z8_unknown = stderr_txt.count("Z8_UNKNOWN")
    z9_unknown = stderr_txt.count("Z9_UNKNOWN")
    panics = sum(1 for ln in stderr_txt.splitlines() if "PANIC" in ln.upper() or "ABORT" in ln.upper())
    tolerated_lines = [ln for ln in stderr_txt.splitlines() if "Z8_TOLERATED" in ln]
    eye_peer_lines = [ln for ln in stderr_txt.splitlines() if "Z8_EYE_PEER" in ln]
    eye_input_lines = [ln for ln in stderr_txt.splitlines() if "Z8_EYE_INPUT" in ln]

    rows = [json.loads(ln) for ln in (out_dir / "eye-ui.jsonl").read_text().splitlines() if ln.strip()]
    lcd_pre = [r for r in rows if r.get("vt", 0) < 12.0 and r.get("output") == 1 and (r.get("ui") or {}).get("attached") == 1]
    evf_rows = [r for r in rows if 12.0 <= r.get("vt", 0) < 22.5 and r.get("output") == 4]
    evf_attached = [r for r in evf_rows if (r.get("ui") or {}).get("attached") == 1 and (r.get("ui") or {}).get("target") == [1, 4, 4]]
    lcd_post = [r for r in rows if r.get("vt", 0) >= 22.0 and r.get("output") == 1 and (r.get("ui") or {}).get("attached") == 1 and (r.get("ui") or {}).get("target") == [1, 1, 4]]

    stock_err_any = any(bool(r.get("stock_error_nz")) for r in rows)
    last_row = rows[-1] if rows else {}
    last_ui = last_row.get("ui") or {}
    last_diag = last_ui.get("evf_diag") or {}

    lcd_pre_pres = [r["ui"]["presents"] for r in lcd_pre]
    evf_pres = [r["ui"]["presents"] for r in evf_attached]
    lcd_post_pres = [r["ui"]["presents"] for r in lcd_post]
    lcd_pre_pf_end = lcd_pre[-1]["ui"]["present_fail"] if lcd_pre else None
    evf_pf_end = evf_attached[-1]["ui"]["present_fail"] if evf_attached else None
    lcd_post_pf_end = lcd_post[-1]["ui"]["present_fail"] if lcd_post else None

    evf_diag_samples = last_diag.get("samples") or []
    evf_diag_has_o4 = any(s.get("output") == 4 and s.get("result") == 1 and s.get("draws", 0) > 0 for s in evf_diag_samples)
    evf_diag_has_o1_ret = any(s.get("output") == 1 for s in evf_diag_samples) and bool(last_diag.get("published_final"))

    plane_o4_t4 = []
    plane_o4_t2 = []
    plane_o1_t4 = []
    for r in rows:
        for pl in r.get("planes") or []:
            if pl.get("output") == 4 and pl.get("target") == 4 and pl.get("nonzero_alpha_px", 0) > 0:
                plane_o4_t4.append(pl)
            if pl.get("output") == 4 and pl.get("target") == 2 and pl.get("nonzero_alpha_px", 0) > 0:
                plane_o4_t2.append(pl)
            if pl.get("output") == 1 and pl.get("target") == 4 and pl.get("nonzero_alpha_px", 0) > 0:
                plane_o1_t4.append(pl)

    checks = {
        "r22_identity_and_zero_fenestra_active": {
            "ok": bool(rows and last_row.get("build_id") == "0x71b547ed"
                       and (last_row.get("nf_ctrl") or {}).get("magic_ok")
                       and (last_row.get("nf_ctrl") or {}).get("boot_phase") == 2
                       and (last_row.get("nf_ctrl") or {}).get("safe_bypass") == 0),
            "build_id": last_row.get("build_id"),
            "nf_ctrl": last_row.get("nf_ctrl"),
        },
        "lcd_pre_live_badge_attached_and_presenting": {
            "ok": bool(len(lcd_pre) >= 2 and lcd_pre[-1]["ui"]["target"] == [1, 1, 4]
                       and lcd_pre[-1]["ui"]["error"] == 0
                       and lcd_pre[-1]["ui"]["display_status"] != 0xFFFFFFFF
                       and lcd_pre_pres[-1] > lcd_pre_pres[0]),
            "samples": len(lcd_pre),
            "presents_range": [lcd_pre_pres[0], lcd_pre_pres[-1]] if lcd_pre_pres else [],
            "last_status": lcd_pre[-1]["ui"]["display_status"] if lcd_pre else None,
        },
        "authentic_eye_gpio_edges_and_acks": {
            "ok": bool((g.data.get("final_eye") or {}).get("edges", 0) >= 2
                       and (g.data.get("final_eye") or {}).get("acks", 0) >= 2),
            "final_eye": g.data.get("final_eye"),
            "eye_inputs": g.data.get("eye_inputs"),
            "eye_peer_writes": len(eye_peer_lines),
        },
        "evf_switch_0xa03229eb0_and_root_rebind_1_4_4": {
            "ok": bool(len(evf_attached) >= 2
                       and all(r.get("evf_flag_0xa03229eb0") == 1 for r in evf_attached)
                       and all(r["root"]["tuple"] == [1, 4, 4] for r in evf_attached)),
            "evf_rows": len(evf_rows),
            "evf_attached_rows": len(evf_attached),
            "sample_evf_root": evf_attached[-1]["root"] if evf_attached else None,
            "sample_evf_desc": evf_attached[-1].get("descriptor") if evf_attached else None,
        },
        "evf_live_badge_attached_presenting_zero_errors": {
            "ok": bool(len(evf_attached) >= 2
                       and all(r["ui"]["error"] == 0 for r in evf_attached)
                       and all(r["ui"]["display_status"] != 0xFFFFFFFF for r in evf_attached)
                       and evf_pres[-1] > evf_pres[0]
                       and evf_pf_end == lcd_pre_pf_end),
            "presents_range": [evf_pres[0], evf_pres[-1]] if evf_pres else [],
            "present_fail_lcd_pre_vs_evf": [lcd_pre_pf_end, evf_pf_end],
            "evf_icon_backing": evf_attached[-1]["ui"]["icon_backing"] if evf_attached else None,
            "evf_desc_backing": (evf_attached[-1].get("descriptor") or {}).get("backing") if evf_attached else None,
        },
        "evf_diag_draws_result_submits_and_samples": {
            "ok": bool(last_diag.get("draws", 0) > 0
                       and last_diag.get("result") == 1
                       and last_diag.get("submits", 0) > 0
                       and evf_diag_has_o4
                       and evf_diag_has_o1_ret),
            "evf_diag": last_diag,
        },
        "evf_backing_rgba_pixels_present": {
            "ok": bool(len(plane_o4_t4) >= 1 and len(plane_o4_t2) >= 1),
            "o4_t4_dumps": plane_o4_t4,
            "o4_t2_dumps": plane_o4_t2,
            "o1_t4_dumps": plane_o1_t4,
        },
        "return_evf_to_lcd_clean_rebind_and_present": {
            "ok": bool(len(lcd_post) >= 2
                       and all(r.get("evf_flag_0xa03229eb0") == 0 for r in lcd_post)
                       and all(r["root"]["tuple"] == [1, 1, 4] for r in lcd_post)
                       and all(r["ui"]["error"] == 0 for r in lcd_post)
                       and lcd_post_pres[-1] > lcd_post_pres[0]
                       and lcd_post_pf_end == evf_pf_end),
            "samples": len(lcd_post),
            "presents_range": [lcd_post_pres[0], lcd_post_pres[-1]] if lcd_post_pres else [],
            "present_fail_after_return": lcd_post_pf_end,
            "not_current_final": last_ui.get("not_current"),
            "target_lost_final": last_ui.get("target_lost"),
        },
        "zero_unknown_zero_panics_zero_stock_errors": {
            "ok": z8_unknown == 0 and z9_unknown == 0 and panics == 0 and not stock_err_any,
            "z8_unknown": z8_unknown,
            "z9_unknown": z9_unknown,
            "panics": panics,
            "stock_error_nz": stock_err_any,
            "tolerated_15431000_count": len(tolerated_lines),
        },
    }

    # Layer 0 EVF telemetry summary (informational + sanity check)
    l0_lcd = [r.get("layer0") for r in lcd_pre if r.get("layer0")]
    l0_evf = [r.get("layer0") for r in evf_rows if r.get("layer0")]
    l0_post = [r.get("layer0") for r in lcd_post if r.get("layer0")]

    passed_cnt = sum(1 for c in checks.values() if c["ok"])
    total_cnt = len(checks)
    report = {
        "schema": "v71r7r22-nofenestra.evf-qemu-e2e/v1",
        "main_sha256": actual_sha,
        "build_id": last_row.get("build_id"),
        "qemu_binary": str(QEMU_EYE),
        "wall_seconds": round(time.monotonic() - t_wall_start, 2),
        "virtual_seconds_final": last_row.get("vt"),
        "passed": passed_cnt == total_cnt,
        "checks_passed": passed_cnt,
        "checks_total": total_cnt,
        "checks": checks,
        "layer0_summary": {
            "lcd_pre_last": l0_lcd[-1] if l0_lcd else None,
            "evf_last": l0_evf[-1] if l0_evf else None,
            "lcd_post_last": l0_post[-1] if l0_post else None,
            "evf_panel_banks_seen": sorted({r.get("panel_bank_0xa02810470") for r in evf_rows}),
            "evf_gui_lv_seen": [r.get("gui_lv") for r in evf_rows[:3]],
        },
        "spi9_summary": {
            "total_words": (g.data.get("serial9_write_peer") or {}).get("total_words"),
            "native16_rx_discard_site": (g.data.get("serial9_write_peer") or {}).get("native16_rx_discard_site"),
        },
        "pngs": sorted(p.name for p in out_dir.glob("*.png")),
        "tolerated_samples": tolerated_lines[:10],
        "eye_input_logs": eye_input_lines,
        "timeline": [
            {
                "vt": r.get("vt"),
                "output": r.get("output"),
                "output_active": r.get("output_active"),
                "panel_bank": r.get("panel_bank_0xa02810470"),
                "eye_lvl": (r.get("eye") or {}).get("level"),
                "edges": (r.get("eye") or {}).get("edges"),
                "acks": (r.get("eye") or {}).get("acks"),
                "root_tuple": (r.get("root") or {}).get("tuple"),
                "ui_attached": (r.get("ui") or {}).get("attached"),
                "ui_target": (r.get("ui") or {}).get("target"),
                "presents": (r.get("ui") or {}).get("presents"),
                "present_fail": (r.get("ui") or {}).get("present_fail"),
                "not_current": (r.get("ui") or {}).get("not_current"),
                "target_lost": (r.get("ui") or {}).get("target_lost"),
                "error": (r.get("ui") or {}).get("error"),
                "diag_draws": ((r.get("ui") or {}).get("evf_diag") or {}).get("draws"),
                "diag_result": ((r.get("ui") or {}).get("evf_diag") or {}).get("result"),
                "diag_submits": ((r.get("ui") or {}).get("evf_diag") or {}).get("submits"),
                "l0_grades": (r.get("layer0") or {}).get("grades"),
                "l0_lcd_sub": (r.get("layer0") or {}).get("lcd_substituted"),
                "l0_evf_sub": (r.get("layer0") or {}).get("evf_substituted"),
                "l0_evf_vsync": (r.get("layer0") or {}).get("evf_vsync_seq"),
            }
            for r in rows
        ],
        "physical_camera_verified": False,
    }
    rep_path = WORK_DIR / "evf_qemu_r22_report.json"
    rep_path.write_text(json.dumps(report, indent=2) + "\n")
    print(f"=== EVF QEMU r22 DONE: {passed_cnt}/{total_cnt} PASS (passed={report['passed']}) ===", flush=True)
    for k, v in checks.items():
        print(f"  [{'PASS' if v['ok'] else 'FAIL'}] {k}", flush=True)
    if not report["passed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
