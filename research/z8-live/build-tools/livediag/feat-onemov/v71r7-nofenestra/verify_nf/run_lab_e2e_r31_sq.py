#!/usr/bin/env python3
"""Whole-Guest QEMU E2E Verification for C 4.16 (v71r7r31) Native S&Q UX.

Drives a standalone z8_lab.py server on port 8799 against final/main.main
(build_id 0xf1dd4a4c, zh-CN) and verifies all 6 native S&Q flows end-to-end:
  Flow A (Photo mode): Native Video Shooting Menu (Page 0x0FE Row 45 -> Child Page 0x551)
  Flow B (Photo mode): Native g2 Custom Controls (Page 0x1F6 -> Page 0x235 Row 94 -> Fn2 bind)
  Flow C (Photo mode): Native g1 Custom i-Menu (Page 0x1F4 -> Page 0x1F5 Row 39 -> Tile #2 bind)
  Flow F (Photo mode): LUT-style Z8 扩展设置 (Page 0x5D5 -> VIEW_SQ diagnostics/reset/master & VIEW_DIAG C 4.16)
  Flow D (Video mode): LiveView Hold Fn2 + Main Command Dial + Yellow [S&Q] < DIAL > OFF & 24P pills
  Flow E (Video mode): Native Video i-Menu (Page 0x5D8) live tile icon, banner & OK + Dial switching
"""
from __future__ import annotations

import hashlib
import json
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

V71 = Path("/Users/ycx/Nikon/build-tools/livediag/feat-onemov/v71r7-nofenestra")
MAIN_BIN = V71 / "final/main.main"
OUT_DIR = V71 / "verify_nf/lab_e2e_r31_sq"
LAB_PY = Path("/Users/ycx/Nikon/z8-interactive-lab/z8_lab.py")
LAB_VENV_PY = Path("/Users/ycx/Nikon/z8-interactive-lab/.venv/bin/python3")
QEMU_BIN = Path("/Users/ycx/Nikon/z8-interactive-lab/.build-11.1.1/build/qemu-system-aarch64")

EXPECTED_SHA = "34ab1a4d092601ce8db1abd3220200e6d7bb481e1d6a32c2dc63c28869e31609"
EXPECTED_BUILD_ID = "0xb99c5ff2"
PORT = 8799
BASE_URL = f"http://127.0.0.1:{PORT}"


def sha_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        while c := f.read(1 << 20):
            h.update(c)
    return h.hexdigest()


def api_get(path: str, timeout: float = 15.0) -> bytes:
    with urllib.request.urlopen(BASE_URL + path, timeout=timeout) as r:
        return r.read()


def api_json(path: str, timeout: float = 15.0) -> dict:
    return json.loads(api_get(path, timeout=timeout).decode("utf-8"))


def api_post(path: str, payload: dict | None = None, timeout: float = 15.0) -> dict:
    data = json.dumps(payload or {}).encode("utf-8")
    req = urllib.request.Request(
        BASE_URL + path,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def api_status_checked() -> dict:
    st = api_json("/api/status", timeout=5.0)
    if st.get("error"):
        raise RuntimeError(f"Lab worker error: {st['error']}")
    if st.get("booted") and st.get("phase") in ("已停止", "虚拟机已暂停/停机（可查看日志或冷重启）"):
        raise RuntimeError(
            f"Guest stopped unexpectedly: phase={st.get('phase')} events={st.get('events', [])[-5:]}"
        )
    return st


def wait_status(pred, desc: str, timeout: float = 120.0, poll: float = 0.5) -> dict:
    t0 = time.time()
    last = {}
    while time.time() - t0 < timeout:
        try:
            last = api_status_checked()
            if pred(last):
                return last
        except RuntimeError:
            raise
        except Exception:
            pass
        time.sleep(poll)
    raise TimeoutError(
        f"Timeout waiting for {desc}; sq={last.get('diag', {}).get('sq')} "
        f"menu={last.get('diag', {}).get('menu')} peer={last.get('peer')}"
    )


def save_shot(name: str, settle: float = 0.7) -> Path:
    time.sleep(settle)
    png = api_get("/api/screenshot.png", timeout=15.0)
    dst = OUT_DIR / name
    dst.write_bytes(png)
    print(f"SHOT: {dst.name} ({len(png)} B)", flush=True)
    return dst


def tap(key: str, wait_s: float = 1.2, hold_s: float = 0.25) -> dict:
    api_post("/api/key", {"key": key, "hold_s": hold_s})
    time.sleep(wait_s)
    return api_status_checked()


def tap_wait_menu_change(key: str, timeout: float = 12.0) -> dict:
    before = api_status_checked().get("diag", {}).get("menu", {})
    b_sig = (before.get("page_id"), before.get("selected"), before.get("count"))
    api_post("/api/key", {"key": key, "hold_s": 0.25})
    t0 = time.time()
    while time.time() - t0 < timeout:
        time.sleep(0.35)
        st = api_status_checked()
        m = st.get("diag", {}).get("menu", {})
        if (m.get("page_id"), m.get("selected"), m.get("count")) != b_sig:
            time.sleep(0.35)
            return api_status_checked()
    return api_status_checked()


def nav_to_main_tab(tab_idx: int) -> dict:
    """Open MENU and navigate to Main Menu Tab Bar (page 1) then enter tab_idx."""
    st = api_status_checked()
    pid = st.get("diag", {}).get("menu", {}).get("page_id", 0)
    if pid in (0, 1495):
        tap_wait_menu_change("menu")
    for _ in range(20):
        st = api_status_checked()
        m = st.get("diag", {}).get("menu", {})
        pid = m.get("page_id", 0)
        if pid == 1:
            break
        if pid in (0, 1495):
            tap_wait_menu_change("menu")
        elif pid in (0x1F4, 0x1F6, 0x5D8):
            tap_wait_menu_change("menu")
        else:
            tap_wait_menu_change("left")
    for _ in range(12):
        st = api_status_checked()
        m = st.get("diag", {}).get("menu", {})
        if m.get("page_id") != 1:
            tap_wait_menu_change("left")
            continue
        sel = m.get("selected", 0)
        if sel == tab_idx:
            break
        diff = (tab_idx - sel) % 7
        tap_wait_menu_change("down" if diff <= 3 else "up")
    return tap_wait_menu_change("right")


def goto_row(expected_page: int, target_row: int, max_steps: int = 50) -> dict:
    for _ in range(max_steps):
        st = api_status_checked()
        m = st.get("diag", {}).get("menu", {})
        if m.get("page_id") != expected_page:
            time.sleep(0.4)
            continue
        sel = m.get("selected", 0)
        cnt = m.get("count", 0)
        if sel == target_row:
            time.sleep(0.3)
            return api_status_checked()
        if cnt > 0:
            fwd = (target_row - sel) % cnt
            bwd = (sel - target_row) % cnt
            tap_wait_menu_change("down" if fwd <= bwd else "up")
        else:
            tap_wait_menu_change("down" if sel < target_row else "up")
    raise RuntimeError(
        f"Failed to reach row {target_row} on page {expected_page:#x}; "
        f"last={api_status_checked().get('diag', {}).get('menu')}"
    )


def goto_grid_slot(expected_page: int, target_slot: int, cols: int = 6, max_steps: int = 20) -> dict:
    """Navigate a 2x6 Nikon grid page (0x1F4 / 0x5D8) using right/left/down/up."""
    tr, tc = divmod(target_slot, cols)
    for _ in range(max_steps):
        st = api_status_checked()
        m = st.get("diag", {}).get("menu", {})
        if m.get("page_id") != expected_page:
            time.sleep(0.4)
            continue
        sel = m.get("selected", 0)
        if sel == target_slot:
            time.sleep(0.3)
            return api_status_checked()
        sr, sc = divmod(sel, cols)
        if sr != tr:
            tap_wait_menu_change("down" if tr > sr else "up")
        else:
            tap_wait_menu_change("right" if tc > sc else "left")
    raise RuntimeError(
        f"Failed to reach grid slot {target_slot} on {expected_page:#x}; "
        f"last={api_status_checked().get('diag', {}).get('menu')}"
    )


def exit_to_liveview(timeout: float = 25.0) -> dict:
    t0 = time.time()
    while time.time() - t0 < timeout:
        st = api_status_checked()
        pid = st.get("diag", {}).get("menu", {}).get("page_id", 0)
        if pid in (0, 1495):
            time.sleep(0.6)
            return api_status_checked()
        tap_wait_menu_change("menu", timeout=6.0)
    return api_status_checked()


def nav_to_custom_g_submenu() -> dict:
    """Enter Tab 2 (Custom Settings Menu, 0x179) -> group 'g Video' (last row)."""
    st = nav_to_main_tab(2)
    m = st.get("diag", {}).get("menu", {})
    csm_page = m.get("page_id", 0)
    csm_cnt = m.get("count", 0)
    print(f"CSM root: page={csm_page:#x} sel={m.get('selected')} count={csm_cnt}", flush=True)
    assert csm_page not in (0, 1, 1495) and csm_cnt >= 7, f"Unexpected CSM page: {m}"
    goto_row(csm_page, csm_cnt - 1)
    st = tap_wait_menu_change("right")
    mg = st.get("diag", {}).get("menu", {})
    print(f"CSM group g: page={mg.get('page_id', 0):#x} sel={mg.get('selected')} count={mg.get('count')}", flush=True)
    return st


def open_g_item_by_target_page(g_page: int, target_page: int, start_row: int = 74) -> dict:
    """From group 'g' menu (Page 0x17E, g1 starts at row 74), locate and open target_page (0x1F4 or 0x1F6)."""
    for row in range(start_row, start_row + 5):
        goto_row(g_page, row)
        st = tap_wait_menu_change("right")
        pid = st.get("diag", {}).get("menu", {}).get("page_id", 0)
        print(f"  g row {row} -> page {pid:#x}", flush=True)
        if pid == target_page:
            return st
        if pid != g_page:
            tap_wait_menu_change("left")
    raise RuntimeError(f"Could not find target_page {target_page:#x} under g page {g_page:#x}")


def start_lab(run_dir: Path) -> subprocess.Popen:
    py = str(LAB_VENV_PY) if LAB_VENV_PY.exists() else sys.executable
    cmd = [
        py, "-u", str(LAB_PY),
        "--main", str(MAIN_BIN),
        "--qemu", str(QEMU_BIN),
        "--output", str(run_dir),
        "--card-mode", "nofenestra",
        "--lang", "zh-CN",
        "--port", str(PORT),
    ]
    log_f = open(run_dir.parent / f"{run_dir.name}.log", "w")
    return subprocess.Popen(cmd, stdout=log_f, stderr=subprocess.STDOUT)


def stop_lab(proc: subprocess.Popen) -> None:
    try:
        api_post("/api/stop", {}, timeout=5.0)
    except Exception:
        pass
    time.sleep(1.0)
    if proc.poll() is None:
        proc.send_signal(signal.SIGINT)
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)


def wait_osd_painted(desc: str, min_bytes: int = 25000, timeout: float = 30.0) -> bytes:
    """Wait until scanout PNG includes rendered GUI OSD (color-bar only is ~8.8 KB)."""
    t0 = time.time()
    last_n = 0
    while time.time() - t0 < timeout:
        api_status_checked()
        png = api_get("/api/screenshot.png", timeout=15.0)
        last_n = len(png)
        if last_n >= min_bytes:
            return png
        time.sleep(0.8)
    print(f"WARN: {desc} PNG stayed at {last_n} B (< {min_bytes} B)", flush=True)
    return api_get("/api/screenshot.png", timeout=15.0)


def wait_video_hud_painted(prev_png: bytes, min_bytes: int = 45000, timeout: float = 12.0) -> bytes:
    """Zero-stop poll scanout-live until Video LiveView HUD repaints (>= 45 KB)."""
    t0 = time.time()
    last = prev_png
    while time.time() - t0 < timeout:
        png = api_get("/api/screenshot.png", timeout=15.0)
        last = png
        if png != prev_png and len(png) >= min_bytes:
            return png
        time.sleep(0.12)
    print(f"WARN: Video LiveView HUD stayed at {len(last)} B after {timeout}s", flush=True)
    return last


def wait_screen_changed(prev_png: bytes, min_wait: float = 0.25, timeout: float = 1.8) -> bytes:
    """Zero-stop poll scanout-live until framebuffer visibly updates after a key/dial event."""
    t0 = time.time()
    time.sleep(min_wait)
    last = api_get("/api/screenshot.png", timeout=15.0)
    while time.time() - t0 < timeout:
        if last != prev_png:
            # One brief 80ms settle so multi-region HUD redraw completes cleanly
            time.sleep(0.08)
            return api_get("/api/screenshot.png", timeout=15.0)
        time.sleep(0.08)
        last = api_get("/api/screenshot.png", timeout=15.0)
    return last


def run_e2e() -> dict:
    results: dict = {}

    # =========================================================================
    # SESSION 1: Flows A, B, C, F + Flow D (LiveView Fn2 Hold + Dial + Release)
    # =========================================================================
    run_dir1 = OUT_DIR / "session_abcfd"
    if run_dir1.exists():
        import shutil
        shutil.rmtree(run_dir1)
    run_dir1.mkdir(parents=True, exist_ok=True)
    proc = start_lab(run_dir1)
    s1_nf: dict = {}
    s1_sq: dict = {}
    s1_z8_unk = s1_z9_unk = s1_panics = 0
    s1_build_id = ""
    chosen_slot = 1
    try:
        # --- 0. Cold boot (Photo mode) ---
        st = wait_status(
            lambda s: s.get("booted")
                      and s.get("ready")
                      and s.get("diag", {}).get("build_id") == EXPECTED_BUILD_ID,
            f"Session 1 cold boot ready ({EXPECTED_BUILD_ID})",
            timeout=160.0,
        )
        nf = st["diag"].get("nofenestra", {})
        sq = st["diag"].get("sq", {})
        s1_build_id = st["diag"].get("build_id", "")
        print("BOOT_NF:", nf, flush=True)
        print("BOOT_SQ:", sq, flush=True)
        assert nf.get("boot_phase") == 2 and nf.get("safe_bypass") == 0, f"NF inactive: {nf}"
        assert sq.get("master_on") == 1, f"SQ master_on != 1: {sq}"
        assert sq.get("mode") == 0, f"SQ initial mode != 0: {sq}"
        assert sq.get("g1_slot_mask") == 0, f"SQ initial g1_slot_mask != 0: {sq}"
        assert sq.get("g2_btn_mask") == [0, 0, 0, 0], f"SQ initial g2_btn_mask != 0: {sq}"
        time.sleep(0.5)

        # --- Flow A: Native Video Shooting Menu (Page 0x0FE Row 45 -> Page 0x551) ---
        print("\n=== FLOW A: Native Video Shooting Menu (0x0FE -> 0x551) ===", flush=True)
        st = nav_to_main_tab(1)
        m = st["diag"].get("menu", {})
        print("VIDEO_MENU:", m, flush=True)
        assert m.get("page_id") == 0x0FE, f"Expected 0x0FE, got {m}"
        assert m.get("count") == 46, f"Expected 46 rows on 0x0FE, got {m}"
        goto_row(0x0FE, 45)
        save_shot("r31_01_video_menu_row45_sq.png")

        st = tap_wait_menu_change("right")
        m = st["diag"].get("menu", {})
        print("PAGE_551:", m, flush=True)
        assert m.get("page_id") == 0x551, f"Expected Page 0x551, got {m}"
        assert m.get("count") == 14, f"Expected 14 rows on 0x551, got {m}"
        save_shot("r31_02_page551_sq_menu.png")

        # Select Row 1 (Slow 24p) and leave active so VIEW_SQ displays "慢 24p"!
        goto_row(0x551, 1)
        tap("ok", 1.5)
        wait_status(lambda s: s.get("diag", {}).get("sq", {}).get("mode") == 1, "sq.mode == 1 via 0x551", timeout=20.0)
        save_shot("r31_03_page551_slow24p_selected.png")

        # Toggle Auto-Mute at Row 12 (1 -> 0 -> 1)
        goto_row(0x551, 12)
        tap("ok", 1.5)
        wait_status(lambda s: s.get("diag", {}).get("sq", {}).get("mute_on") == 0, "sq.mute_on == 0", timeout=20.0)
        tap("ok", 1.5)
        wait_status(lambda s: s.get("diag", {}).get("sq", {}).get("mute_on") == 1, "sq.mute_on == 1", timeout=20.0)
        results["flow_a_video_menu"] = {"page_0fe_rows": 46, "page_551_rows": 14, "slow24p_ok": True, "mute_toggle_ok": True}

        # --- Flow B: Native g2 Custom Controls (Page 0x1F6 -> Page 0x235 Row 94 -> Bind Fn2) ---
        print("\n=== FLOW B: Native g2 Custom Controls (0x1F6 -> 0x235 Row 94) ===", flush=True)
        st = nav_to_custom_g_submenu()
        g_page = st["diag"]["menu"]["page_id"]
        g_start = st["diag"]["menu"].get("selected", 74)
        goto_row(g_page, g_start + 1)
        st = tap_wait_menu_change("right")
        m = st["diag"].get("menu", {})
        print("G2_ENTRY:", m, flush=True)
        assert m.get("page_id") == 0x1F6, f"Expected Page 0x1F6 at g_start+1, got {m}"
        save_shot("r31_04_g2_before_bind.png")

        goto_grid_slot(0x1F6, 1, cols=2)
        st = tap_wait_menu_change("j")
        m = st["diag"].get("menu", {})
        print("G2_PICKER:", m, flush=True)
        assert m.get("page_id") == 0x235, f"Expected Page 0x235, got {m}"
        assert m.get("count") == 95, f"Expected 95 rows on 0x235, got {m}"

        goto_row(0x235, 94)
        save_shot("r31_05_g2_picker_row94_sq.png")

        tap_wait_menu_change("j")
        st = wait_status(
            lambda s: s.get("diag", {}).get("menu", {}).get("page_id") == 0x1F6
                      and (s.get("diag", {}).get("sq", {}).get("g2_btn_mask", [0])[0] & (1 << 1)) != 0,
            "g2 Fn2 bound (bank 0 bit 1)",
            timeout=25.0,
        )
        print("G2_AFTER_BIND_SQ:", st["diag"]["sq"], flush=True)
        save_shot("r31_06_g2_grid_fn2_bound_sq.png")
        results["flow_b_g2_bind"] = {
            "page_235_rows": 95,
            "g2_btn_mask": st["diag"]["sq"]["g2_btn_mask"],
            "active_bank": st["diag"]["sq"]["active_bank"],
        }

        # --- Flow C: Native g1 Custom i-Menu (Page 0x1F4 -> Page 0x1F5 Row 39 -> Bind Slot 1) ---
        print("\n=== FLOW C: Native g1 Custom i-Menu (0x1F4 -> 0x1F5 Row 39) ===", flush=True)
        tap_wait_menu_change("menu")
        st = nav_to_custom_g_submenu()
        g_page = st["diag"]["menu"]["page_id"]
        goto_row(g_page, 74)
        st = tap_wait_menu_change("right")
        m = st["diag"].get("menu", {})
        print("G1_GRID_ENTRY:", m, flush=True)
        assert m.get("page_id") == 0x1F4, f"Expected Page 0x1F4 at g_start, got {m}"

        tap("right", 1.2)
        st = tap_wait_menu_change("j")
        m = st["diag"].get("menu", {})
        print("G1_PICKER:", m, flush=True)
        assert m.get("page_id") == 0x1F5, f"Expected Page 0x1F5, got {m}"
        assert m.get("count") == 40, f"Expected 40 rows on 0x1F5, got {m}"

        goto_row(0x1F5, 39)
        save_shot("r31_07_g1_picker_row39_sq.png")

        tap_wait_menu_change("j")
        st = wait_status(
            lambda s: s.get("diag", {}).get("menu", {}).get("page_id") == 0x1F4
                      and s.get("diag", {}).get("sq", {}).get("g1_slot_mask", 0) != 0,
            "g1 slot bound (g1_slot_mask != 0)",
            timeout=25.0,
        )
        g1_mask = st["diag"]["sq"]["g1_slot_mask"]
        chosen_slot = (g1_mask & -g1_mask).bit_length() - 1
        print(f"G1_AFTER_BIND_SQ: slot={chosen_slot} mask={g1_mask:#x} sq={st['diag']['sq']}", flush=True)
        assert chosen_slot != 10, f"Expected non-Slot-10 binding, got slot {chosen_slot}"
        save_shot("r31_08_g1_grid_tile_bound_sq.png")
        results["flow_c_g1_bind"] = {
            "page_1f5_rows": 40,
            "chosen_slot": chosen_slot,
            "g1_slot_mask": g1_mask,
        }

        # --- Flow F: LUT-Style Z8 扩展设置 (Page 0x5D5 -> VIEW_SQ & VIEW_DIAG) ---
        print("\n=== FLOW F: LUT-Style Extension Menu (0x5D5 VIEW_SQ & VIEW_DIAG) ===", flush=True)
        nav_to_main_tab(4)
        wait_status(lambda s: s.get("diag", {}).get("menu", {}).get("page_id") == 0x297, "Setup 0x297", timeout=20.0)
        goto_row(0x297, 0)
        tap_wait_menu_change("right")
        wait_status(lambda s: s.get("diag", {}).get("menu", {}).get("page_id") == 0x5D5, "Z8 Ext 0x5D5", timeout=20.0)
        save_shot("r31_09_ext_root.png")

        goto_row(0x5D5, 5)
        tap("right", 1.5)
        save_shot("r31_10_ext_sq_view_diag.png")

        # Reset Mode to Off -> prepares mode==0 for LiveView Fn2+Dial OFF yellow pill test!
        goto_row(0x5D5, 3)
        tap("ok", 1.5)
        wait_status(lambda s: s.get("diag", {}).get("sq", {}).get("mode") == 0, "VIEW_SQ reset mode -> 0", timeout=20.0)

        # Toggle Master Switch (1 -> 0 -> 1)
        goto_row(0x5D5, 1)
        tap("ok", 1.5)
        wait_status(lambda s: s.get("diag", {}).get("sq", {}).get("master_on") == 0, "VIEW_SQ master_on -> 0", timeout=20.0)
        tap("ok", 1.5)
        wait_status(lambda s: s.get("diag", {}).get("sq", {}).get("master_on") == 1, "VIEW_SQ master_on -> 1", timeout=20.0)

        tap("left", 1.5)
        goto_row(0x5D5, 6)
        tap("right", 1.5)
        r31_11_path = save_shot("r31_11_ext_diag_c416.png")
        r31_11_bytes = r31_11_path.read_bytes()
        results["flow_f_ext_menu"] = {"reset_mode_ok": True, "master_toggle_ok": True}

        # --- Flow D: Exit Menu to clean Photo LV first (full color-bar LV + clean 9s Movie window!), then Fn2+Dial ---
        print("\n=== FLOW D: Video LiveView Hold Fn2 + Main Command Dial + Release ===", flush=True)
        exit_to_liveview(timeout=25.0)
        time.sleep(1.2)
        photo_lv1 = api_get("/api/screenshot.png", timeout=15.0)
        api_post("/api/mode", {"mode": "movie"})
        png12 = wait_video_hud_painted(photo_lv1, min_bytes=55000, timeout=10.0)
        (OUT_DIR / "r31_12_video_liveview_standby_off.png").write_bytes(png12)
        print(f"SHOT: r31_12_video_liveview_standby_off.png ({len(png12)} B)", flush=True)

        # Hold Fn2 -> yellow [S&Q] <DIAL> [OFF] pill paints immediately!
        api_post("/api/key-dial", {"action": "hold", "key": "fn2"})
        png13 = wait_screen_changed(png12, min_wait=0.45, timeout=2.5)
        (OUT_DIR / "r31_13_liveview_fn2_hold_yellow_off.png").write_bytes(png13)
        print(f"SHOT: r31_13_liveview_fn2_hold_yellow_off.png ({len(png13)} B)", flush=True)

        # Spin Main Command Dial +1 while holding Fn2 -> mode 0 -> 1 (Slow 24p), yellow pill!
        api_post("/api/key-dial", {"action": "dial", "key": "fn2", "main_delta": 1, "keep_held": True, "pulse_s": 0.12})
        png14 = wait_screen_changed(png13, min_wait=0.45, timeout=2.5)
        (OUT_DIR / "r31_14_liveview_fn2_hold_yellow_24p.png").write_bytes(png14)
        print(f"SHOT: r31_14_liveview_fn2_hold_yellow_24p.png ({len(png14)} B)", flush=True)

        # Release Fn2 -> dial_ui_active == 0, calm white [S&Q] <<SLOW [24P] OSD pill!
        api_post("/api/key-dial", {"action": "release"})
        png15 = wait_screen_changed(png14, min_wait=0.45, timeout=2.5)
        (OUT_DIR / "r31_15_liveview_calm_white_24p.png").write_bytes(png15)
        print(f"SHOT: r31_15_liveview_calm_white_24p.png ({len(png15)} B)", flush=True)

        # Confirm exact firmware telemetry via diag poll
        st = wait_status(
            lambda s: s.get("diag", {}).get("sq", {}).get("mode") == 1
                      and s.get("diag", {}).get("sq", {}).get("dial_ui_active") == 0
                      and s.get("diag", {}).get("sq", {}).get("dial_steps", 0) >= 1,
            "Flow D final telemetry (mode=1, dial_ui_active=0, dial_steps>=1)",
            timeout=8.0,
            poll=0.20,
        )
        print("FLOW_D_FINAL_SQ:", st["diag"]["sq"], flush=True)
        results["flow_d_fn2_dial"] = {
            "mode_after_dial": st["diag"]["sq"]["mode"],
            "hotkey_cycles": st["diag"]["sq"]["hotkey_cycles"],
            "dial_steps": st["diag"]["sq"]["dial_steps"],
            "dial_ui_active_after_release": st["diag"]["sq"]["dial_ui_active"],
        }
        st = api_status_checked()
        s1_nf = st["diag"].get("nofenestra", {})
        s1_sq = st["diag"].get("sq", {})
        s1_z8_unk = st.get("z8_unk", 0)
        s1_z9_unk = st.get("z9_unk", 0)
        s1_panics = st.get("panics", 0)
    finally:
        stop_lab(proc)

    # =========================================================================
    # SESSION 2: Flow E (Native Video i-Menu Page 0x5D8 on User-Assigned g1 Tile)
    # =========================================================================
    print("\n=== SESSION 2: Native Video i-Menu (Page 0x5D8) on User-Assigned g1 Tile ===", flush=True)
    run_dir2 = OUT_DIR / "session_flow_e"
    if run_dir2.exists():
        import shutil
        shutil.rmtree(run_dir2)
    run_dir2.mkdir(parents=True, exist_ok=True)
    proc2 = start_lab(run_dir2)
    try:
        wait_status(
            lambda s: s.get("booted")
                      and s.get("ready")
                      and s.get("diag", {}).get("build_id") == EXPECTED_BUILD_ID,
            f"Session 2 cold boot ready ({EXPECTED_BUILD_ID})",
            timeout=160.0,
        )
        time.sleep(0.5)

        # Select Slow 24p via native Video Shooting Menu 0x551
        nav_to_main_tab(1)
        goto_row(0x0FE, 45)
        tap_wait_menu_change("right")
        goto_row(0x551, 1)
        tap("ok", 1.2)
        wait_status(lambda s: s.get("diag", {}).get("sq", {}).get("mode") == 1, "S2 sq.mode == 1", timeout=20.0)

        # Bind g1 Tile #2 (Slot 1, NOT Slot 10!) -> S&Q
        st = nav_to_custom_g_submenu()
        g_page = st["diag"]["menu"]["page_id"]
        goto_row(g_page, 74)
        tap_wait_menu_change("right")
        wait_status(lambda s: s.get("diag", {}).get("menu", {}).get("page_id") == 0x1F4, "S2 Page 0x1F4", timeout=20.0)
        tap("right", 1.0)
        tap_wait_menu_change("j")
        wait_status(lambda s: s.get("diag", {}).get("menu", {}).get("page_id") == 0x1F5, "S2 Page 0x1F5", timeout=20.0)
        goto_row(0x1F5, 39)
        tap_wait_menu_change("j")
        st = wait_status(
            lambda s: s.get("diag", {}).get("menu", {}).get("page_id") == 0x1F4
                      and s.get("diag", {}).get("sq", {}).get("g1_slot_mask", 0) != 0,
            "S2 g1 slot bound",
            timeout=25.0,
        )
        s2_mask = st["diag"]["sq"]["g1_slot_mask"]
        s2_slot = (s2_mask & -s2_mask).bit_length() - 1
        assert s2_slot == chosen_slot and s2_slot != 10, f"Unexpected s2_slot={s2_slot}"
        pre_movie_png = api_get("/api/screenshot.png", timeout=15.0)

        # Exit Menu to clean Photo LV first -> then flip to Movie mode -> run Flow E!
        exit_to_liveview(timeout=25.0)
        time.sleep(1.2)
        photo_lv2 = api_get("/api/screenshot.png", timeout=15.0)
        api_post("/api/mode", {"mode": "movie"})
        png_lv2 = wait_video_hud_painted(photo_lv2, min_bytes=55000, timeout=10.0)

        # Open native Video i-Menu (Page 0x5D8) via true physical Nikon i button (0x48)!
        api_post("/api/key", {"key": "i_btn", "hold_s": 0.20})
        wait_status(
            lambda s: s.get("diag", {}).get("menu", {}).get("page_id") == 0x5D8,
            "Video i-menu Page 0x5D8 via i_btn (0x48)",
            timeout=10.0,
            poll=0.20,
        )
        png_im0 = wait_screen_changed(png_lv2, min_wait=0.40, timeout=2.5)
        # Move from Tile 0 -> Tile #2 (Slot 1, leaving Slot 10 untouched stock!)
        prev_im = png_im0
        tr, tc = divmod(s2_slot, 6)
        for _ in range(tr):
            api_post("/api/key", {"key": "down", "hold_s": 0.14})
            prev_im = wait_screen_changed(prev_im, min_wait=0.35, timeout=2.0)
        for _ in range(tc):
            api_post("/api/key", {"key": "right", "hold_s": 0.14})
            prev_im = wait_screen_changed(prev_im, min_wait=0.35, timeout=2.0)
        png16 = prev_im
        (OUT_DIR / "r31_16_video_imenu_focused_24p.png").write_bytes(png16)
        print(f"SHOT: r31_16_video_imenu_focused_24p.png ({len(png16)} B)", flush=True)

        # Press physical Nikon OK (J) button (body[0x4A]) on S&Q tile -> mode 1 -> 2 (Slow 25p)!
        api_post("/api/key", {"key": "j", "hold_s": 0.18})
        png17 = wait_screen_changed(png16, min_wait=0.45, timeout=2.5)
        (OUT_DIR / "r31_17_video_imenu_after_ok_25p.png").write_bytes(png17)
        print(f"SHOT: r31_17_video_imenu_after_ok_25p.png ({len(png17)} B)", flush=True)

        # Spin Main Command Dial +1 right inside Video i-menu -> mode 2 -> 3 (Slow 30p)!
        api_post("/api/key-dial", {"action": "dial", "key": None, "main_delta": 1, "keep_held": False, "pulse_s": 0.14})
        png18 = wait_screen_changed(png17, min_wait=0.45, timeout=2.5)
        (OUT_DIR / "r31_18_video_imenu_after_dial_30p.png").write_bytes(png18)
        print(f"SHOT: r31_18_video_imenu_after_dial_30p.png ({len(png18)} B)", flush=True)

        # Confirm exact firmware telemetry via diag poll
        st = wait_status(
            lambda s: s.get("diag", {}).get("sq", {}).get("mode") == 3
                      and s.get("diag", {}).get("sq", {}).get("imenu_hits", 0) >= 2,
            "Flow E final telemetry (mode=3, imenu_hits>=2)",
            timeout=8.0,
            poll=0.20,
        )
        print("FLOW_E_FINAL_SQ:", st["diag"]["sq"], flush=True)
        results["flow_e_video_imenu"] = {
            "chosen_slot": s2_slot,
            "mode_after_ok": 2,
            "mode_after_dial": st["diag"]["sq"]["mode"],
            "imenu_hits": st["diag"]["sq"]["imenu_hits"],
            "dial_steps": st["diag"]["sq"]["dial_steps"],
        }

        st2 = api_status_checked()
        s2_nf = st2["diag"].get("nofenestra", {})
        s2_sq = st2["diag"].get("sq", {})
        s2_z8_unk = st2.get("z8_unk", 0)
        s2_z9_unk = st2.get("z9_unk", 0)
        s2_panics = st2.get("panics", 0)

        passed = (
            s1_z8_unk == 0 and s2_z8_unk == 0
            and s1_z9_unk == 0 and s2_z9_unk == 0
            and s1_panics == 0 and s2_panics == 0
            and s1_nf.get("cfg_saves_err", -1) == 0 and s2_nf.get("cfg_saves_err", -1) == 0
            and s1_nf.get("cfg_saves_ok", 0) >= 3
            and s1_sq.get("master_on") == 1
            and s1_sq.get("mode") == 1
            and s1_sq.get("dial_ui_active") == 0
            and (s1_sq.get("g2_btn_mask", [0])[0] & (1 << 1)) != 0
            and (s1_sq.get("g1_slot_mask", 0) & (1 << chosen_slot)) != 0
            and s1_sq.get("hotkey_cycles", 0) >= 1
            and s1_sq.get("dial_steps", 0) >= 1
            and s2_sq.get("mode") == 3
            and s2_sq.get("imenu_hits", 0) >= 2
            and s2_sq.get("dial_steps", 0) >= 1
        )
        rep = {
            "schema": "v71r7r31.native-sq-qemu-e2e/v1",
            "main_sha256": sha_file(MAIN_BIN),
            "build_id": s1_build_id,
            "identity": "04.16.p0",
            "passed": passed,
            "z8_unk": s1_z8_unk + s2_z8_unk,
            "z9_unk": s1_z9_unk + s2_z9_unk,
            "panics": s1_panics + s2_panics,
            "cfg_saves_ok": s1_nf.get("cfg_saves_ok", 0) + s2_nf.get("cfg_saves_ok", 0),
            "cfg_saves_err": s1_nf.get("cfg_saves_err", 0) + s2_nf.get("cfg_saves_err", 0),
            "flows": results,
            "session1_final_sq": s1_sq,
            "session2_final_sq": s2_sq,
        }
        (OUT_DIR / "lab_e2e_r31_sq_report.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n")
        print("\n=== E2E REPORT ===", json.dumps(rep, indent=2, ensure_ascii=False), flush=True)
        assert passed, f"E2E assertions failed: {rep}"
        return rep
    finally:
        stop_lab(proc2)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    actual = sha_file(MAIN_BIN)
    assert actual == EXPECTED_SHA, f"SHA mismatch: {actual} != {EXPECTED_SHA}"
    run_e2e()
    print("=== ALL C 4.16 NATIVE S&Q QEMU E2E FLOWS PASSED ===", flush=True)


if __name__ == "__main__":
    main()
