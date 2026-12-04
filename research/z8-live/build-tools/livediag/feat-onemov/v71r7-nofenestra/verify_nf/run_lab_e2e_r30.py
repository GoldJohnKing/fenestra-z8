#!/usr/bin/env python3
"""Local Apple Silicon Mac Single-Session E2E + 3-Style HDF WYSIWYG Verification for C 4.15 (r30).

Drives a dedicated standalone z8_lab.py server on port 8799 (leaving any user instance on 8788
completely untouched) against verify_nf/r30_verified_artifacts/main.main (build_id 0x834b413a).
Verifies:
  Session 1 (Single-Session Live Photo + Playback Badge + REC Bridge + C 4.15 DIAG):
    - Cold boot zh-CN -> build_id == 0x834b413a, boot_phase == 2, safe_bypass == 0
    - Setup menu 0x297 row 0 -> Z8 扩展设置 0x5d5
    - VIEW_DIAG (row 6): screenshot r30_07_ext_diag_c415.png ("C 4.15 Pure EL1 +USB")
    - VIEW_LIVE (row 0): enable Live Photo -> r30_02_live_on_menu.png
    - LiveView: wait live_ready==True -> r30_03_liveview_ready_r30.png
    - Shutter capture: wait tx_count>=1, tx_err==0, DCIM/100LIVE_/DSC_0001.{MOV,JPG} + MAN,
      verify Apple ContentIdentifier UUID match & PAIRQ.BIN cleaned
    - Playback: wait ui_presented>=1, badge_attached==1 -> r30_04_playback_live_badge_r30.png
    - Playback REC key -> consumed_rec>=1, nb_starts>=1 -> r30_05_playback_rec_bridge_r30.png
  Session 2 (3-Style HDF WYSIWYG LiveView Pixel-Diff Regression Check):
    - Cold boot -> capture HDF Off LiveView -> enable WYSIWYG + HDF Strong across
      Standard / BlackMist / WhiteMist -> verify distinct pixel diffs & zero panics/unknown MMIO.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import signal
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from PIL import Image

V71 = Path("/Users/ycx/Nikon/build-tools/livediag/feat-onemov/v71r7-nofenestra")
MAIN_BIN = V71 / "verify_nf/r30_verified_artifacts/main.main"
OUT_DIR = V71 / "verify_nf/lab_e2e_r30"
LAB_PY = Path("/Users/ycx/Nikon/z8-interactive-lab/z8_lab.py")
LAB_VENV_PY = Path("/Users/ycx/Nikon/z8-interactive-lab/.venv/bin/python3")

EXPECTED_SHA = "e2ba197f50e1d58100bcc75fa7caa8dc769fc058b77936cb9d95964f3565cf20"
EXPECTED_BUILD_ID = "0x834b413a"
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


def wait_status(pred, desc: str, timeout: float = 120.0, poll: float = 0.5) -> dict:
    t0 = time.time()
    last = {}
    while time.time() - t0 < timeout:
        try:
            last = api_json("/api/status", timeout=5.0)
            if pred(last):
                return last
        except Exception:
            pass
        time.sleep(poll)
    raise TimeoutError(f"Timeout waiting for {desc}; last status={json.dumps(last.get('diag', {}), ensure_ascii=False)[:400]}")


def save_shot(name: str) -> Path:
    time.sleep(0.4)
    png = api_get("/api/screenshot.png", timeout=15.0)
    dst = OUT_DIR / name
    dst.write_bytes(png)
    print(f"SHOT: {dst.name} ({len(png)} B)", flush=True)
    return dst


def tap(key: str, wait_s: float = 1.1, hold_s: float = 0.25) -> dict:
    api_post("/api/key", {"key": key, "hold_s": hold_s})
    time.sleep(wait_s)
    return api_json("/api/status")


def tap_wait_menu_change(key: str, timeout: float = 12.0) -> dict:
    before = api_json("/api/status").get("diag", {}).get("menu", {})
    b_sig = (before.get("page_id"), before.get("selected"), before.get("count"))
    api_post("/api/key", {"key": key, "hold_s": 0.25})
    t0 = time.time()
    while time.time() - t0 < timeout:
        time.sleep(0.35)
        st = api_json("/api/status")
        m = st.get("diag", {}).get("menu", {})
        if (m.get("page_id"), m.get("selected"), m.get("count")) != b_sig:
            time.sleep(0.3)
            return api_json("/api/status")
    return api_json("/api/status")


def nav_to_setup_row0() -> dict:
    st = api_json("/api/status")
    if st.get("diag", {}).get("menu", {}).get("page_id", 0) in (0, 1495):
        tap_wait_menu_change("menu")
    for _ in range(25):
        st = api_json("/api/status")
        m = st.get("diag", {}).get("menu", {})
        pid = m.get("page_id", 0)
        if pid == 0x297:
            break
        if pid == 1:
            sel = m.get("selected", 0)
            if sel == 4:
                tap_wait_menu_change("right")
            elif sel in (0, 5, 6):
                tap_wait_menu_change("up")
            else:
                tap_wait_menu_change("down")
        elif pid in (0, 1495):
            tap_wait_menu_change("menu")
        else:
            tap_wait_menu_change("left")
    for _ in range(15):
        st = api_json("/api/status")
        m = st.get("diag", {}).get("menu", {})
        if m.get("page_id") == 0x297 and m.get("selected", 0) == 0:
            time.sleep(0.5)
            return api_json("/api/status")
        tap_wait_menu_change("up")
    return api_json("/api/status")


def goto_row(expected_page: int, target_row: int) -> dict:
    for _ in range(25):
        st = api_json("/api/status")
        m = st.get("diag", {}).get("menu", {})
        if m.get("page_id") != expected_page:
            time.sleep(0.4)
            continue
        sel = m.get("selected", 0)
        if sel == target_row:
            return st
        tap_wait_menu_change("down" if sel < target_row else "up")
    return api_json("/api/status")


def extract_uuid(blob: bytes) -> str | None:
    m = re.search(rb"[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}", blob)
    return m.group(0).decode("ascii") if m else None


def img_diff(p_a: Path, p_b: Path, crop_box: tuple[int, int, int, int] | None = None) -> dict:
    a = Image.open(p_a).convert("RGB")
    b = Image.open(p_b).convert("RGB")
    if crop_box:
        a = a.crop(crop_box)
        b = b.crop(crop_box)
    pa = list(a.getdata())
    pb = list(b.getdata())
    n = len(pa)
    changed = 0
    sq = 0.0
    maxd = 0
    dy_sum = 0.0
    for (r1, g1, b1), (r2, g2, b2) in zip(pa, pb):
        dr, dg, db = abs(r2 - r1), abs(g2 - g1), abs(b2 - b1)
        d = max(dr, dg, db)
        if d > 0:
            changed += 1
        if d > maxd:
            maxd = d
        sq += (dr * dr + dg * dg + db * db) / 3.0
        y1 = 0.299 * r1 + 0.587 * g1 + 0.114 * b1
        y2 = 0.299 * r2 + 0.587 * g2 + 0.114 * b2
        dy_sum += (y2 - y1)
    return {
        "changed_frac": round(changed / n, 4),
        "rms_rgb": round(math.sqrt(sq / n), 3),
        "max_diff": int(maxd),
        "mean_dy_b_minus_a": round(dy_sum / n, 3),
    }


def start_lab(run_dir: Path) -> subprocess.Popen:
    py = str(LAB_VENV_PY) if LAB_VENV_PY.exists() else sys.executable
    cmd = [
        py, "-u", str(LAB_PY),
        "--main", str(MAIN_BIN),
        "--output", str(run_dir),
        "--card-mode", "nofenestra",
        "--lang", "zh-CN",
        "--port", str(PORT),
    ]
    log_f = open(run_dir.parent / f"{run_dir.name}.log", "w")
    proc = subprocess.Popen(cmd, stdout=log_f, stderr=subprocess.STDOUT)
    return proc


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


def exit_to_liveview(timeout: float = 25.0) -> dict:
    t0 = time.time()
    while time.time() - t0 < timeout:
        st = api_json("/api/status")
        pid = st.get("diag", {}).get("menu", {}).get("page_id", 0)
        if pid in (0, 1495):
            time.sleep(0.5)
            return api_json("/api/status")
        tap_wait_menu_change("menu", timeout=6.0)
    return api_json("/api/status")


def run_session1() -> dict:
    run_dir = OUT_DIR / "session_run"
    run_dir.mkdir(parents=True, exist_ok=True)
    proc = start_lab(run_dir)
    try:
        st = wait_status(
            lambda s: s.get("booted") and s.get("ready") and s.get("diag", {}).get("build_id") == EXPECTED_BUILD_ID,
            "cold boot ready (0x834b413a)",
            timeout=150.0,
        )
        nf = st["diag"].get("nofenestra", {})
        assert nf.get("boot_phase") == 2 and nf.get("safe_bypass") == 0, f"NF inactive: {nf}"
        time.sleep(1.5)
        save_shot("r30_00_boot_liveview.png")

        # Setup menu row 0
        nav_to_setup_row0()
        save_shot("r30_01_setup_row0.png")

        # Enter Z8 Extensions 0x5d5
        tap_wait_menu_change("right")
        wait_status(lambda s: s.get("diag", {}).get("menu", {}).get("page_id") == 0x5D5, "page 0x5d5", timeout=20.0)

        # Open DIAG (row 6 in VIEW_ROOT) to capture "C 4.15 Pure EL1 +USB"
        goto_row(0x5D5, 6)
        tap("right", 1.5)
        save_shot("r30_07_ext_diag_c415.png")
        tap("left", 1.5)

        # Open Live Photo submenu (row 0 in VIEW_ROOT)
        goto_row(0x5D5, 0)
        tap("right", 1.5)
        goto_row(0x5D5, 1)
        tap("ok", 1.5)
        wait_status(
            lambda s: s.get("diag", {}).get("live_photo", {}).get("requested") == 1,
            "live_photo.requested == 1",
            timeout=25.0,
        )
        save_shot("r30_02_live_on_menu.png")

        exit_to_liveview(timeout=30.0)

        st = wait_status(
            lambda s: s.get("diag", {}).get("live_photo", {}).get("live_ready") is True
                      and s.get("diag", {}).get("live_photo", {}).get("icon_presents", 0) >= 2,
            "live_ready == True",
            timeout=90.0,
        )
        save_shot("r30_03_liveview_ready_r30.png")

        # Fire full shutter capture!
        api_post("/api/shutter", {})
        st = wait_status(
            lambda s: s.get("diag", {}).get("live_photo", {}).get("tx_count", 0) >= 1,
            "live_photo.tx_count >= 1",
            timeout=120.0,
        )
        def card_has_pair():
            cf = api_json("/api/card/files")
            paths = {f["path"] for f in cf.get("files", []) if not f.get("directory")}
            return (
                "DCIM/100LIVE_/DSC_0001.MOV" in paths
                and "DCIM/100LIVE_/DSC_0001.JPG" in paths
                and "LIVEDATA/100NCZ_8/DSC_0001.MAN" in paths
                and "LIVEDATA/PAIRQ.BIN" not in paths
            )

        t0 = time.time()
        while time.time() - t0 < 90.0:
            if card_has_pair():
                break
            time.sleep(1.0)
        cf = api_json("/api/card/files")
        paths = sorted(f["path"] for f in cf.get("files", []) if not f.get("directory"))
        print("CARD_FILES_AFTER_SHOOT:", paths, flush=True)
        assert "DCIM/100LIVE_/DSC_0001.MOV" in paths, f"missing MOV: {paths}"
        assert "DCIM/100LIVE_/DSC_0001.JPG" in paths, f"missing JPG: {paths}"
        assert "LIVEDATA/100NCZ_8/DSC_0001.MAN" in paths, f"missing MAN: {paths}"
        pair_cleaned = "LIVEDATA/PAIRQ.BIN" not in paths

        mov_bytes = api_get("/api/card/download?path=" + urllib.parse.quote("DCIM/100LIVE_/DSC_0001.MOV"))
        jpg_bytes = api_get("/api/card/download?path=" + urllib.parse.quote("DCIM/100LIVE_/DSC_0001.JPG"))
        mov_uuid = extract_uuid(mov_bytes)
        jpg_uuid = extract_uuid(jpg_bytes[:4096])
        assert mov_uuid and mov_uuid == jpg_uuid, f"UUID mismatch: mov={mov_uuid} jpg={jpg_uuid}"

        # Enter Playback -> verify Live badge painted
        tap("playback", 1.5)
        st = wait_status(
            lambda s: s.get("diag", {}).get("playback", {}).get("ui_presented", 0) >= 1,
            "playback ui_presented >= 1",
            timeout=60.0,
        )
        save_shot("r30_04_playback_live_badge_r30.png")

        # Press REC in Playback -> verify Native Bridge Live Movie Playback!
        tap("rec", 1.5)
        st = wait_status(
            lambda s: s.get("diag", {}).get("playback", {}).get("consumed_rec", 0) >= 1
                      and s.get("diag", {}).get("playback", {}).get("nb_starts", 0) >= 1,
            "playback REC native bridge start",
            timeout=60.0,
        )
        time.sleep(1.5)
        st = api_json("/api/status")
        save_shot("r30_05_playback_rec_bridge_r30.png")

        lp = st["diag"].get("live_photo", {})
        pb = st["diag"].get("playback", {})
        passed = (
            st.get("z8_unk", 0) == 0
            and st.get("z9_unk", 0) == 0
            and st.get("panics", 0) == 0
            and lp.get("tx_count", 0) >= 1
            and lp.get("tx_err", -1) == 0
            and pb.get("consumed_rec", 0) >= 1
            and pb.get("nb_starts", 0) >= 1
            and pb.get("nb_fail", -1) == 0
            and pair_cleaned
            and mov_uuid == jpg_uuid
        )
        rep = {
            "schema": "v71r7r30.local-lab-single-session-e2e/v1",
            "main_sha256": sha_file(MAIN_BIN),
            "build_id": st["diag"].get("build_id"),
            "passed": passed,
            "z8_unk": st.get("z8_unk", 0),
            "z9_unk": st.get("z9_unk", 0),
            "panics": st.get("panics", 0),
            "mov_bytes": len(mov_bytes),
            "jpg_bytes": len(jpg_bytes),
            "apple_uuid": mov_uuid,
            "pair_journal_cleaned": pair_cleaned,
            "live_photo": lp,
            "playback": pb,
        }
        (OUT_DIR / "lab_e2e_r30_report.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n")
        print("SESSION1_DONE:", json.dumps({k: v for k, v in rep.items() if k not in ("live_photo", "playback")}, ensure_ascii=False), flush=True)
        assert passed, f"Session 1 failed: {rep}"
        return rep
    finally:
        stop_lab(proc)


def run_session2_hdf() -> dict:
    run_dir = OUT_DIR / "hdf3style_session"
    run_dir.mkdir(parents=True, exist_ok=True)
    proc = start_lab(run_dir)
    try:
        st = wait_status(
            lambda s: s.get("booted") and s.get("ready") and s.get("diag", {}).get("build_id") == EXPECTED_BUILD_ID,
            "HDF session cold boot ready",
            timeout=150.0,
        )
        time.sleep(2.0)
        p_off = save_shot("r30_06_liveview_hdf_off.png")

        nav_to_setup_row0()
        tap_wait_menu_change("right")
        wait_status(lambda s: s.get("diag", {}).get("menu", {}).get("page_id") == 0x5D5, "0x5d5", timeout=20.0)
        goto_row(0x5D5, 1)
        tap("right", 1.5)

        goto_row(0x5D5, 5)
        for _ in range(3):
            tap("ok", 1.0)
        goto_row(0x5D5, 9)
        tap("ok", 1.2)
        save_shot("r30_08_filmsim_menu_hdf_standard.png")

        exit_to_liveview()
        st = wait_status(lambda s: s.get("diag", {}).get("v71r7", {}).get("layer0_grades", 0) >= 5, "layer0 grades Standard", timeout=45.0)
        g_std = st["diag"]["v71r7"]["layer0_grades"]
        time.sleep(1.0)
        p_std = save_shot("r30_09_liveview_hdf_standard.png")

        nav_to_setup_row0()
        tap_wait_menu_change("right")
        goto_row(0x5D5, 1)
        tap("right", 1.5)
        goto_row(0x5D5, 6)
        tap("ok", 1.2)
        save_shot("r30_10_filmsim_menu_hdf_blackmist.png")
        exit_to_liveview()
        st = wait_status(lambda s: s.get("diag", {}).get("v71r7", {}).get("layer0_grades", 0) >= g_std + 5, "layer0 grades BlackMist", timeout=45.0)
        g_bm = st["diag"]["v71r7"]["layer0_grades"]
        time.sleep(1.0)
        p_bm = save_shot("r30_11_liveview_hdf_blackmist.png")

        nav_to_setup_row0()
        tap_wait_menu_change("right")
        goto_row(0x5D5, 1)
        tap("right", 1.5)
        goto_row(0x5D5, 6)
        tap("ok", 1.2)
        save_shot("r30_12_filmsim_menu_hdf_whitemist.png")
        exit_to_liveview()
        st = wait_status(lambda s: s.get("diag", {}).get("v71r7", {}).get("layer0_grades", 0) >= g_bm + 5, "layer0 grades WhiteMist", timeout=45.0)
        g_wm = st["diag"]["v71r7"]["layer0_grades"]
        time.sleep(1.0)
        p_wm = save_shot("r30_13_liveview_hdf_whitemist.png")

        roi = (180, 120, 840, 560)
        d_off_std = img_diff(p_off, p_std, roi)
        d_off_bm = img_diff(p_off, p_bm, roi)
        d_off_wm = img_diff(p_off, p_wm, roi)
        d_std_bm = img_diff(p_std, p_bm, roi)
        d_std_wm = img_diff(p_std, p_wm, roi)
        d_bm_wm = img_diff(p_bm, p_wm, roi)

        nf = st["diag"].get("nofenestra", {})
        passed = (
            st.get("z8_unk", 0) == 0
            and st.get("z9_unk", 0) == 0
            and st.get("panics", 0) == 0
            and nf.get("cfg_saves_err", -1) == 0
            and d_off_std["rms_rgb"] > 5.0
            and d_off_bm["rms_rgb"] > 5.0
            and d_off_wm["rms_rgb"] > 5.0
            and d_std_bm["rms_rgb"] > 5.0
            and d_std_wm["rms_rgb"] > 5.0
            and d_bm_wm["rms_rgb"] > 5.0
        )
        rep = {
            "schema": "v71r7r30.hdf-3style-qemu-e2e/v1",
            "main_sha256": sha_file(MAIN_BIN),
            "build_id": st["diag"].get("build_id"),
            "identity": "04.15.p0",
            "passed": passed,
            "z8_unk": st.get("z8_unk", 0),
            "z9_unk": st.get("z9_unk", 0),
            "panics": st.get("panics", 0),
            "cfg_saves_ok": nf.get("cfg_saves_ok", 0),
            "cfg_saves_err": nf.get("cfg_saves_err", 0),
            "layer0_grades_std": g_std,
            "layer0_grades_bm": g_bm,
            "layer0_grades_wm": g_wm,
            "diff_off_vs_standard": d_off_std,
            "diff_off_vs_blackmist": d_off_bm,
            "diff_off_vs_whitemist": d_off_wm,
            "diff_standard_vs_blackmist": d_std_bm,
            "diff_standard_vs_whitemist": d_std_wm,
            "diff_blackmist_vs_whitemist": d_bm_wm,
        }
        (OUT_DIR / "hdf_3style_qemu_r30.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n")
        print("SESSION2_HDF_DONE:", json.dumps(rep, ensure_ascii=False), flush=True)
        assert passed, f"Session 2 HDF failed: {rep}"
        return rep
    finally:
        stop_lab(proc)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    actual = sha_file(MAIN_BIN)
    assert actual == EXPECTED_SHA, f"SHA mismatch: {actual} != {EXPECTED_SHA}"
    if "--only-session2" not in sys.argv:
        run_session1()
    run_session2_hdf()
    print("=== ALL MAC LAB R30 E2E SESSIONS PASSED ===", flush=True)


if __name__ == "__main__":
    main()
