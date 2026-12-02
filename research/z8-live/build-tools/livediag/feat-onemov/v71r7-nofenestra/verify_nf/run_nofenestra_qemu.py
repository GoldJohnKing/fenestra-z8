#!/usr/bin/env python3
"""Whole-Guest Nikon Z8 QEMU Verification Suite for Zero-Fenestra 04.07.p0 (v71r7r18-nofenestra).

Runs 4 full whole-guest QEMU phases on final/main.main (ZERO .wlm, ZERO STARTUP-Z8.0!):
  - Phase 1: Full Card Cold Boot (only ZF_GRAIN.BIN + WarmFilm.cube)
             -> Setup Menu Row 0 (Z8 扩展设置, Page 0x5D5): Root, Live Photo ON,
                FilmSim HDF Weak, Portrait Video ON (0xA116D3480==1), Diagnostics
             -> Firmware Version screen (verifies C 4.07)
             -> Photo Shooting Menu Row 47 (选择 LUT, Page 0x5D6) -> WarmFilm.cube -> Layer 0 WYSIWYG
             -> Standby/Wake (ev=7/8/15): fx_slots_shutdown, quiesce 1->0, ZERO BOOT-Z8.FLAG
             -> Dual-slot .CFG persistence audit on virtual card
  - Phase 2: Cold Reboot Persistence (reusing Phase 1 card, ZERO .wlm!)
             -> Auto-restores Live Photo, FilmSim HDF, Portrait Video, C64 limit=64, 3D LUT + Layer 0
  - Phase 3: Blank Card (No FENESTRA/) Safe Bypass
             -> safe_bypass=1, bypass_reason=1 (NO_CARD), enabled_mask=0, C64=9, Portrait=0, 0 B alloc
             -> Captures Page 0x5D5 Safe Bypass UI PNG
  - Phase 4: SAFE.FLAG Safe Bypass
             -> safe_bypass=1, bypass_reason=2 (SAFE_FLAG), enabled_mask=0, C64=9, Portrait=0, 0 B alloc
             -> Captures Page 0x5D5 Safe Bypass (SAFE.FLAG) UI PNG
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import threading
import time
import zlib
from pathlib import Path
from types import SimpleNamespace

BASE = Path.home() / ".local/share/nikon-z8-qemu"
SNAP = BASE / "live-regress/snap"
ROOT = SNAP / "project"
V71_QEMU_ROOT = Path("/home/ycx/fxfix/onemov/v71r7-lut-preview/verify_qemu")
R17_SCRIPTS = Path("/home/ycx/fxfix/onemov/v71r7-lut-preview/verify_r17/qemu/scripts")
R17_FENESTRA = Path("/home/ycx/fxfix/onemov/v71r7-lut-preview/verify_r17/qemu/fenestra")
DRV = V71_QEMU_ROOT / "r5-driver"
DRIVER_DIR = DRV / "retry-driver"
STOCK = Path.home() / "Nikon/z8-qemu/.local/firmware/z8-c311-main.bin"
DEFAULT_QEMU_FS = Path("/home/ycx/fxfix/filmsim-qemu-r1/build/qemu-system-aarch64")

NF_MAIN_DEFAULT = Path("/home/ycx/fxfix/onemov/v71r7-nofenestra/verify_qemu/main.main")
NF_S1_RANGES = Path("/home/ycx/fxfix/onemov/v71r7-nofenestra/stage1/out/stage1-ranges.json")
NF_OUT_ROOT = Path("/home/ycx/fxfix/onemov/v71r7-nofenestra/verify_qemu")

Z8_NF_CARDSLOT_VA = 0xA1171B000
Z8_NF_QUIESCE_VA  = 0xA1171B050
Z8_NF_REGISTRY_VA = 0xA1171B080
Z8_NF_CTRL_VA     = 0xA1171B090
Z8_NF_CTRL_MAGIC  = 0x31464E5A
Z8_NF_SLOTS_LIMIT = 0xA116D3400
Z8_NF_SLOTS_PROXY = 0xA116D3410
Z8_NF_PORTRAIT_VA = 0xA116D3480

V71R7_DRAM_ANCHOR_VA = 0xA11640000
V71R7_ANCHOR_MAGIC   = 0x56373137
V71R7_LAYER0_MAGIC   = 0x4C305637
V71R7_LUT_MAGIC      = 0x4C555437
PHOTO_WORKSPACE_BYTES = 0xE8C000


def sha_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        while c := f.read(1 << 20):
            h.update(c)
    return h.hexdigest()


def clamp01(x: float) -> float:
    return 0.0 if x < 0.0 else (1.0 if x > 1.0 else x)


def make_warmfilm_3d_cube(grid: int = 9) -> bytes:
    lines = [
        'TITLE "WarmFilm 3D Test"',
        f"LUT_3D_SIZE {grid}",
        "DOMAIN_MIN 0.0 0.0 0.0",
        "DOMAIN_MAX 1.0 1.0 1.0",
    ]
    denom = float(grid - 1)
    for bi in range(grid):
        b = bi / denom
        for gi in range(grid):
            g = gi / denom
            for ri in range(grid):
                r = ri / denom
                ro = clamp01(r * 1.12 + g * 0.10 + 0.06)
                go = clamp01(g * 0.96 + r * 0.05 + 0.02)
                bo = clamp01(b * 0.72 - r * 0.06)
                lines.append(f"{ro:.6f} {go:.6f} {bo:.6f}")
    return ("\n".join(lines) + "\n").encode("ascii")


def _exfat_name_hash(name: str) -> int:
    h = 0
    for b in name.upper().encode("utf-16le"):
        h = ((h << 15) | (h >> 1)) & 0xFFFF
        h = (h + b) & 0xFFFF
    return h


def _exfat_entry_set(name: str, attr: int, cluster: int, size: int) -> bytes:
    chunks = [name[i : i + 15] for i in range(0, len(name), 15)]
    e0 = bytearray(32)
    e0[0] = 0x85
    e0[1] = 1 + len(chunks)
    struct.pack_into("<H", e0, 4, attr)
    ts = struct.pack("<I", (46 << 25) | (11 << 21) | (24 << 16) | (12 << 11))
    e0[8:12] = ts
    e0[12:16] = ts
    e0[16:20] = ts
    e1 = bytearray(32)
    e1[0] = 0xC0
    e1[1] = 0x03
    e1[3] = len(name)
    struct.pack_into("<H", e1, 4, _exfat_name_hash(name))
    struct.pack_into("<QIIQ", e1, 8, size, 0, cluster, size)
    rows = [e0, e1]
    for ch in chunks:
        r = bytearray(32)
        r[0] = 0xC1
        enc = ch.encode("utf-16le")
        r[2 : 2 + len(enc)] = enc
        rows.append(r)
    blob = bytearray(b"".join(bytes(r) for r in rows))
    chk = 0
    for idx, b in enumerate(blob):
        if idx in (2, 3):
            continue
        chk = ((chk << 15) | (chk >> 1)) & 0xFFFF
        chk = (chk + b) & 0xFFFF
    struct.pack_into("<H", blob, 2, chk)
    return bytes(blob)


def exfat_put_tree(card_path: Path, top_dirname: str, tree: dict) -> dict:
    with open(card_path, "r+b") as f:
        f.seek(0)
        mbr = f.read(512)
        part = struct.unpack_from("<I", mbr, 0x1C6)[0] * 512
        f.seek(part)
        vbr = f.read(512)
        assert vbr[3:11] == b"EXFAT   ", "not exFAT"
        _, _, heap, _, root = struct.unpack_from("<IIIII", vbr, 80)
        ss = 1 << vbr[108]
        sc = ss << vbr[109]
        co = lambda c: part + heap * ss + (c - 2) * sc

        f.seek(co(root))
        rd_buf = bytearray(f.read(sc))
        bm = None
        i = 0
        while rd_buf[i]:
            if rd_buf[i] == 0x81:
                bm = struct.unpack_from("<IQ", rd_buf, i + 20)
            i += 32
        assert bm is not None, "no exFAT allocation bitmap"
        fc, blen = bm
        f.seek(co(fc))
        bitmap = bytearray(f.read(blen))
        nxt = 2

        def alloc(n: int) -> int:
            nonlocal nxt
            while True:
                if all(not (bitmap[(nxt + k - 2) // 8] & (1 << ((nxt + k - 2) % 8))) for k in range(n)):
                    start = nxt
                    for k in range(n):
                        bitmap[(start + k - 2) // 8] |= 1 << ((start + k - 2) % 8)
                    nxt = start + n
                    return start
                nxt += 1

        summary: dict[str, object] = {}

        def write_dir(entries: dict, prefix: str) -> int:
            dc = alloc(1)
            db = bytearray(sc)
            pos = 0
            for name, val in entries.items():
                if isinstance(val, dict):
                    sub_dc = write_dir(val, f"{prefix}/{name}")
                    es = _exfat_entry_set(name, 0x10, sub_dc, sc)
                else:
                    assert isinstance(val, (bytes, bytearray))
                    ncl = max(1, (len(val) + sc - 1) // sc)
                    c = alloc(ncl)
                    if len(val) > 0:
                        f.seek(co(c))
                        f.write(val)
                    es = _exfat_entry_set(name, 0x20, c, len(val))
                    summary[f"{prefix}/{name}"] = len(val)
                assert pos + len(es) <= sc, f"directory cluster full in {prefix}"
                db[pos : pos + len(es)] = es
                pos += len(es)
            f.seek(co(dc))
            f.write(db)
            return dc

        top_dc = write_dir(tree, top_dirname)
        es_top = _exfat_entry_set(top_dirname, 0x10, top_dc, sc)
        rd_buf[i : i + len(es_top)] = es_top
        f.seek(co(root))
        f.write(rd_buf)
        f.seek(co(fc))
        f.write(bitmap)
    return {"directory": top_dirname, "first_cluster": top_dc, "files": summary}


def valid_ram(a: int, n: int = 8) -> bool:
    return (a & 3) == 0 and 0xA00000000 <= a <= 0xA40000000 - n


def valid_any(a: int, n: int = 8) -> bool:
    return (a & 3) == 0 and (
        (0xA00000000 <= a <= 0xA40000000 - n) or (0x40160000 <= a <= 0x45000000 - n)
    )


def rd(g, a: int, n: int) -> int:
    return int.from_bytes(g.read_bytes(a, n), "little")


def audit_stderr(stderr_path: Path) -> dict:
    txt = stderr_path.read_text(errors="replace") if stderr_path.exists() else ""
    z8_unk = txt.count("Z8_UNKNOWN")
    z9_unk = txt.count("Z9_UNKNOWN")
    panic_cnt = sum(1 for ln in txt.splitlines() if "PANIC" in ln.upper() or "ABORT" in ln.upper())
    return {"z8_unknown_count": z8_unk, "z9_unknown_count": z9_unk, "panic_count": panic_cnt}


def menu_state(g) -> dict:
    try:
        stack = rd(g, 0xA032B5160, 8)
        if not valid_ram(stack, 24):
            return {"page_id": 0, "raw_selected": 0, "count": 0}
        stride, count, data = rd(g, stack, 4), rd(g, stack + 8, 4), rd(g, stack + 16, 8)
        if not (8 <= stride <= 256 and 1 <= count <= 64 and valid_ram(data, count * stride)):
            return {"page_id": 0, "raw_selected": 0, "count": 0}
        page = rd(g, data + (count - 1) * stride, 8)
        if not valid_ram(page, 96):
            return {"page_id": 0, "raw_selected": 0, "count": 0}
        identity = rd(g, page, 4)
        desc = rd(g, page + 80, 8)
        raw_sel = rd(g, page + 50, 2) + rd(g, page + 88, 2)
        res: dict[str, object] = {
            "page": hex(page), "desc": hex(desc), "page_id": identity >> 16,
            "raw_selected": raw_sel, "count": 0, "rows": [],
        }
        if valid_any(desc, 64):
            rows_va = rd(g, desc + 16, 8)
            size = rd(g, desc + 32, 2)
            res["count"] = size
            if 0 < size <= 256 and valid_any(rows_va, size * 44):
                raw_rows = g.read_bytes(rows_va, size * 44)
                res["rows"] = [
                    {
                        "index": i,
                        "text_id": int.from_bytes(raw_rows[i * 44 : i * 44 + 4], "little"),
                        "row_id": int.from_bytes(raw_rows[i * 44 + 24 : i * 44 + 28], "little"),
                    }
                    for i in range(size)
                ]
        return res
    except Exception:
        return {"page_id": 0, "raw_selected": 0, "count": 0, "rows": []}


def direction_from(sel: int, cnt: int, target: int) -> str:
    if sel == target:
        return "ok"
    if cnt <= 0:
        return "down" if target > sel else "up"
    return "down" if (target - sel) % cnt <= (sel - target) % cnt else "up"


def read_nf_snapshot(g, filmsim_snapshot) -> dict:
    snap: dict[str, object] = {"lang": rd(g, 0xA02F2AB70, 4), "err_nz": False}
    try:
        err_hist = g.read_bytes(0xA03E04F44, 0xA0)
        snap["err_nz"] = any(b != 0 for b in err_hist)
        if snap["err_nz"]:
            snap["err_hex"] = err_hist.hex()
    except Exception:
        pass

    # 1. Z8NfControlState @ 0xA1171B090 (112 B, strictly < LIVE_TWIN @ 0xA1171B100)
    try:
        cb = g.read_bytes(Z8_NF_CTRL_VA, 112)
        vals = struct.unpack_from("<20IQQI", cb, 0)
        snap["nf_ctrl"] = {
            "magic": hex(vals[0]), "magic_ok": (vals[0] == Z8_NF_CTRL_MAGIC),
            "boot_phase": vals[1], "safe_bypass": vals[2], "bypass_reason": vals[3],
            "enabled_mask": vals[4], "active_drive": vals[5], "preferred_drive": vals[6],
            "c64_limit": vals[7], "c64_used_slots": vals[8], "c64_head_gen": vals[9],
            "c64_commits": vals[10], "c64_status": vals[11], "portrait_on": vals[12],
            "save_dirty_mask": vals[13], "cfg_saves_ok": vals[14], "cfg_saves_err": vals[15],
            "xm6_diag_state": vals[16], "xm6_diag_mask": vals[17],
            "card_change_seen": vals[18], "boot_cfg_loaded": vals[19],
            "ext_cfg_ctx": hex(vals[20]), "ext_ui_ctx": hex(vals[21]), "init_dir_err": vals[22],
        }
        snap["hw_gates"] = {
            "c64_limit_word": rd(g, Z8_NF_SLOTS_LIMIT, 4),
            "slots_shutdown_cnt": rd(g, Z8_NF_SLOTS_PROXY + 8, 4),
            "slots_shutdown_res": rd(g, Z8_NF_SLOTS_PROXY + 12, 4),
            "portrait_gate": rd(g, Z8_NF_PORTRAIT_VA, 4),
            "standby_quiesce": rd(g, Z8_NF_QUIESCE_VA, 4),
        }
    except Exception as exc:
        snap["nf_ctrl_err"] = repr(exc)

    # 2. V71.7 Anchor & Layer 0
    try:
        anc_b = g.read_bytes(V71R7_DRAM_ANCHOR_VA, 64)
        magic, flags, lut_ptr, l0_ptr, menu_ptr, permit, gen = struct.unpack_from("<IIQQQII", anc_b, 0)
        lut_master, lut_mask, xm6_m, lut_set, lut_epoch = struct.unpack_from("<BBBBI", anc_b, 48)
        v7 = {
            "anchor_ok": (magic == V71R7_ANCHOR_MAGIC),
            "flags": hex(flags),
            "lut_active": bool(flags & 4),
            "pool_suspended": bool(flags & 2),
            "lut_cfg_set": lut_set,
        }
        if valid_ram(l0_ptr, 448):
            l0_b = g.read_bytes(l0_ptr, 448)
            lm, lv, lb = struct.unpack_from("<III", l0_b, 0)
            if lm == V71R7_LAYER0_MAGIC:
                v7["layer0"] = {
                    "surface_bytes": struct.unpack_from("<I", l0_b, 172)[0],
                    "grades": struct.unpack_from("<I", l0_b, 80)[0],
                    "disp_substituted": struct.unpack_from("<I", l0_b, 28)[0],
                }
        if valid_ram(lut_ptr, 64):
            lc_b = g.read_bytes(lut_ptr, 64)
            lcm, _, active, lgen = struct.unpack_from("<IIII", lc_b, 0)
            if lcm == V71R7_LUT_MAGIC:
                v7["lut_core"] = {"active": active, "generation": lgen}
        snap["v71r7"] = v7
    except Exception as exc:
        snap["v71r7_err"] = repr(exc)

    # 3. Zero-Fenestra FxRegistry @ 0xA1171B080 -> UiState -> live_runtime & filmsim
    try:
        fxreg = rd(g, Z8_NF_REGISTRY_VA, 8)
        if valid_ram(fxreg, 64) and rd(g, fxreg, 4) == 0x47525846:
            ui = rd(g, fxreg + 8, 8)
            if valid_ram(ui, 0x9630):
                snap["filmsim"] = filmsim_snapshot(g, ui)
                st_d = {
                    "ui_standby_kept": rd(g, ui + 0x4830, 4),
                    "ui_standby_pause": rd(g, ui + 0x9620, 4),
                }
                rt = rd(g, ui + 8, 8)
                if valid_ram(rt, 23904) and rd(g, rt, 4) == 0x4C415231:
                    st_d["rt_requested"] = rd(g, rt + 0x6C0, 4) & 1
                    st_d["rt_standby_pause"] = rd(g, rt + 0x5510, 4)
                    st_d["rt_flag_parks"] = rd(g, rt + 0x4B38, 4)
                    st_d["rt_flag_restores"] = rd(g, rt + 0x4B3C, 4)
                    st_d["rt_flag_err"] = rd(g, rt + 0x4B40, 4)
                snap["live_ui"] = st_d
    except Exception as exc:
        snap["live_ui_err"] = repr(exc)

    return snap


def make_profile(out_parent: Path, name: str, recipe_path: Path, probe_mod) -> Path:
    recipe = json.loads(recipe_path.read_text())["recipe"]
    names = {s.split("=")[0] for s in probe_mod.load_model_profile()["properties"]}
    names |= {
        "pcie-link-diagnostic-mask", "pcie-dbi-model", "pcie-ram-dma-input",
        "pcie-image-ram-dma-input", "pcie-intx-model", "sensor-frame-tag-model",
    }
    extra = [s for s in recipe["properties"] if s.split("=")[0] not in names and ":" not in s]
    extra += [
        "codec-spi-register-peer=on", "serial5-audio-config-model=on",
        "lpcm-host-conversion-model=on", "lpcm-ram-aperture-fixture=on",
        "z8-serial5-config-model=on", "engine153-alternate-bank-model=on",
        "z8-jpeg-decode=on", "wave5-upstream-model=on",
    ]
    prof = out_parent / f"{name}-properties.json"
    prof.write_text(json.dumps({"model": "Nikon Z8", "main_sha256": sha_file(STOCK), "properties": extra}, indent=2) + "\n")
    return prof


def run_phase(
    *,
    phase_num: int,
    out_dir: Path,
    main_path: Path,
    qemu_path: Path,
    syms: dict[str, int],
    fenestra_tree: dict | None,
    card_template: Path | None,
    seconds: int,
    png_out_dir: Path,
) -> dict:
    import z8_capture_probe as probe
    import virtual_recording_card as vrc
    import vrc_extents_helper
    import card_export
    from PIL import Image
    from filmsim_guest_diag_v71 import snapshot as filmsim_snapshot

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    png_out_dir.mkdir(parents=True, exist_ok=True)

    _orig_create = vrc.create

    def card_create(path, fs="blank"):
        if card_template is not None:
            subprocess.run(["cp", "--reflink=auto", "--sparse=always", str(card_template.resolve()), str(path)], check=True)
            return {"path": str(path), "template": str(card_template.resolve()), "bytes": Path(path).stat().st_size, "filesystem": "exfat"}
        r = _orig_create(path, fs)
        if fs == "exfat":
            r["recopied_extents"] = vrc_extents_helper.recopy(path, r)
        if fenestra_tree is not None:
            r["fenestra_card"] = exfat_put_tree(Path(path), "FENESTRA", fenestra_tree)
            cat = card_export.catalog(Path(path))
            paths = sorted(f["path"] for f in cat["files"] if not f.get("directory"))
            print(f"CARD_SEEDED[P{phase_num}]: {paths}", flush=True)
        else:
            print(f"CARD_BLANK[P{phase_num}]: no FENESTRA dir", flush=True)
        return r

    vrc.create = card_create

    def _extents_separate_fd(stream, length):
        fd = os.open(f"/proc/self/fd/{stream.fileno()}", os.O_RDONLY)
        pos = 0
        try:
            while pos < length:
                try:
                    st = os.lseek(fd, pos, os.SEEK_DATA)
                except OSError:
                    return
                en = min(length, os.lseek(fd, st, os.SEEK_HOLE))
                yield st, en
                pos = en
        finally:
            os.close(fd)

    vrc.extents = _extents_separate_fd

    init_phase = {1: "p1_wait_boot", 2: "p2_wait_restore", 3: "p3_wait_bypass", 4: "p4_wait_bypass"}[phase_num]
    ST: dict[str, object] = {
        "phase": init_phase,
        "lang_set": False,
        "build_id": None,
        "setup_count": 0,
        "setup_row0_id": None,
        "setup_row0_text": None,
        "shots": [],
        "waits": {},
        "snaps": {},
    }
    LIVE_CONTACTS: list[dict] = []

    def bump(k: str) -> int:
        w = ST["waits"]
        w[k] = w.get(k, 0) + 1
        return w[k]

    def save_shot(ppm_path: Path, tag: str, g) -> dict:
        dst = png_out_dir / f"{tag}.png"
        Image.open(ppm_path).save(dst)
        sn = read_nf_snapshot(g, filmsim_snapshot)
        ST["snaps"][tag] = sn
        ST["shots"].append(dst.name)
        nc = sn.get("nf_ctrl") or {}
        hw = sn.get("hw_gates") or {}
        print(
            f"SHOT[P{phase_num}] {dst.name}: ph={ST['phase']} bp={nc.get('safe_bypass')}/{nc.get('bypass_reason')} "
            f"mask={nc.get('enabled_mask')} c64={hw.get('c64_limit_word')} pt={hw.get('portrait_gate')} "
            f"saves={nc.get('cfg_saves_ok')}/{nc.get('cfg_saves_err')}",
            flush=True,
        )
        return sn

    def set_next_op(op_idx: int, key: str | None = None, hold_ms: int = 450):
        p_lbl = f"op-{op_idx:03d}"
        r_lbl = p_lbl + "-release"
        p_row = next((x for x in LIVE_CONTACTS if x["label"] == p_lbl), None)
        r_row = next((x for x in LIVE_CONTACTS if x["label"] == r_lbl), None)
        if not p_row or not r_row:
            return
        if key == "half":
            p_row["body"] = probe.shutter_body(True, False)
            p_row["expected"] = probe.expected_keys(True, False)
            p_row["half"], p_row["full"] = True, False
            p_row["gap"] = 600_000_000
        elif key:
            b, e = probe.navigation_contact(key)
            p_row["body"] = b
            p_row["expected"] = e
            p_row["half"], p_row["full"] = False, False
            p_row["gap"] = 280_000_000
        else:
            p_row["body"] = probe.key_body()
            p_row["expected"] = probe.expected_keys()
            p_row["half"], p_row["full"] = False, False
            p_row["gap"] = 100_000_000
        r_row["body"] = probe.key_body()
        r_row["expected"] = probe.expected_keys()
        r_row["half"], r_row["full"] = False, False
        r_row["gap"] = int(hold_ms * 1_000_000)

    def on_screendump(g, stem: str, ppm_path: Path):
        if stem.endswith("-wake-release"):
            ST["build_id"] = hex(rd(g, 0x401FE060, 4))
            g.qt_command("write 0xa02f2ab70 0x4 0x08000000")
            ST["lang_set"] = True
            print(f"[P{phase_num}] Build ID={ST['build_id']} lang=zh-CN(8)", flush=True)
            return
        if not ("-op-" in stem and stem.endswith("-release")):
            return
        op_idx = int(stem.split("-op-")[1].split("-")[0])
        next_idx = op_idx + 1
        if next_idx >= 240:
            (out_dir / "stop.request").write_text("ops_exhausted\n")
            return

        menu = menu_state(g)
        page = menu.get("page_id", 0)
        raw_sel = menu.get("raw_selected", 0)
        cnt = menu.get("count", 0)
        rows = menu.get("rows", [])
        sn = read_nf_snapshot(g, filmsim_snapshot)
        nc = sn.get("nf_ctrl") or {}
        hw = sn.get("hw_gates") or {}
        v7 = sn.get("v71r7") or {}
        l0 = v7.get("layer0") or {}
        fs = sn.get("filmsim") or {}
        lu = sn.get("live_ui") or {}
        ph = ST["phase"]

        print(
            f"[P{phase_num}:{stem}] ph={ph} p={page:#x} sel={raw_sel}/{cnt} "
            f"nf_bp={nc.get('boot_phase')}/{nc.get('safe_bypass')}/{nc.get('bypass_reason')} "
            f"mask={nc.get('enabled_mask')} c64={hw.get('c64_limit_word')} pt={hw.get('portrait_gate')} "
            f"ws={l0.get('surface_bytes')} gr={l0.get('grades')} saves={nc.get('cfg_saves_ok')} err={sn.get('err_nz')}",
            flush=True,
        )

        key = None
        hold_ms = 500

        # ── PHASE 1: Full Active Card (ZERO .wlm) ─────────────────────────────
        if phase_num == 1:
            if ph == "p1_wait_boot":
                if nc.get("magic_ok") and nc.get("boot_phase") == 2 and nc.get("safe_bypass") == 0 and bump("p1_b") >= 2:
                    ST["snaps"]["p1_boot"] = sn
                    key = "menu"
                    hold_ms = 800
                    ST["phase"] = "p1_goto_setup"
                elif bump("p1_b_tot") >= 18:
                    ST["snaps"]["p1_boot"] = sn
                    key = "menu"
                    hold_ms = 800
                    ST["phase"] = "p1_goto_setup"
                else:
                    hold_ms = 700
            elif ph == "p1_goto_setup":
                if page in (0, 1495):
                    key = "menu"
                    hold_ms = 800
                elif page == 1:
                    key = direction_from(raw_sel, cnt, 4)
                    if key == "ok":
                        key = "right"
                elif page == 0x297:
                    if cnt >= 45 and len(rows) >= 1:
                        ST["setup_count"] = cnt
                        ST["setup_row0_id"] = hex(rows[0]["row_id"])
                        ST["setup_row0_text"] = hex(rows[0]["text_id"])
                    if raw_sel == 0:
                        if bump("p1_r0_settle") < 2:
                            hold_ms = 600
                        else:
                            save_shot(ppm_path, "nf_01_setup_menu_row0_zh", g)
                            key = "ok"
                            hold_ms = 900
                            ST["phase"] = "p1_ext_root"
                    else:
                        key = direction_from(raw_sel, cnt, 0)
                else:
                    key = "left"
            elif ph == "p1_ext_root":
                if page == 0x5D5:
                    if bump("p1_root_settle") >= 2:
                        save_shot(ppm_path, "nf_02_ext_root_zh", g)
                        # Row 0 = Live Photo -> enter
                        key = "ok"
                        hold_ms = 800
                        ST["phase"] = "p1_ext_live"
                    else:
                        hold_ms = 700
                elif page == 0x297:
                    key = "ok"
                    hold_ms = 900
                else:
                    key = "left"
            elif ph == "p1_ext_live":
                # In Live Photo sub-view: Row 0 = Back, Row 1 = Live Photo On/Off
                if raw_sel == 0:
                    key = "down"
                elif raw_sel == 1:
                    if bump("p1_lp_shot") == 1:
                        save_shot(ppm_path, "nf_03_ext_livephoto_zh", g)
                        key = "ok"  # Toggle Live Photo ON!
                        hold_ms = 800
                    else:
                        ST["snaps"]["p1_after_lp_toggle"] = sn
                        key = "left"  # Back to Root
                        hold_ms = 700
                        ST["phase"] = "p1_goto_filmsim"
                else:
                    key = "up"
            elif ph == "p1_goto_filmsim":
                # Back at Root: Row 1 = Film Sim / HDF
                if raw_sel < 1:
                    key = "down"
                elif raw_sel > 1:
                    key = "up"
                else:
                    key = "ok"
                    hold_ms = 800
                    ST["phase"] = "p1_ext_filmsim"
            elif ph == "p1_ext_filmsim":
                # FilmSim sub-view: Row 0 = Back, Row 1 = HDF (Off -> Weak)
                if raw_sel == 0:
                    key = "down"
                elif raw_sel == 1:
                    if bump("p1_fs_shot") == 1:
                        save_shot(ppm_path, "nf_04_ext_filmsim_zh", g)
                        key = "ok"  # Toggle HDF Weak!
                        hold_ms = 800
                    else:
                        ST["snaps"]["p1_after_fs_toggle"] = sn
                        key = "left"
                        hold_ms = 700
                        ST["phase"] = "p1_goto_portrait"
                else:
                    key = "up"
            elif ph == "p1_goto_portrait":
                # Root Row 4 = Portrait Video (inline toggle!)
                if raw_sel < 4:
                    key = "down"
                elif raw_sel > 4:
                    key = "up"
                else:
                    if bump("p1_pt_tog") == 1:
                        key = "ok"  # Toggle Portrait ON (0xA116D3480 -> 1)!
                        hold_ms = 800
                    else:
                        ST["snaps"]["p1_after_pt_toggle"] = sn
                        key = "down"  # Row 5 = S&Q, Row 6 = Diagnostics & Reset
                        hold_ms = 600
                        ST["phase"] = "p1_goto_diag"
            elif ph == "p1_goto_diag":
                if raw_sel < 6:
                    key = "down"
                elif raw_sel > 6:
                    key = "up"
                else:
                    key = "ok"
                    hold_ms = 800
                    ST["phase"] = "p1_ext_diag"
            elif ph == "p1_ext_diag":
                if bump("p1_diag_settle") >= 2:
                    save_shot(ppm_path, "nf_05_ext_diag_zh", g)
                    key = "left"
                    hold_ms = 700
                    ST["phase"] = "p1_exit_ext_to_fwver"
                else:
                    hold_ms = 600
            elif ph == "p1_exit_ext_to_fwver":
                if page == 0x5D5:
                    key = "left"
                    hold_ms = 700
                elif page == 0x297:
                    # One UP from Row 0 wraps directly onto the bottom visible row (Firmware version)!
                    if raw_sel == 0:
                        key = "up"
                    else:
                        key = "ok"
                        hold_ms = 900
                        ST["phase"] = "p1_fwver_shot"
                else:
                    key = "left"
            elif ph == "p1_fwver_shot":
                if page != 0x297 and bump("p1_fw_settle") >= 2:
                    save_shot(ppm_path, "nf_06_firmware_version_c407", g)
                    key = "left"
                    hold_ms = 700
                    ST["phase"] = "p1_goto_photo_lut"
                elif page == 0x297:
                    key = "ok"
                    hold_ms = 800
                else:
                    hold_ms = 600
            elif ph == "p1_goto_photo_lut":
                if page == 0x297:
                    key = "left"
                elif page == 1:
                    key = direction_from(raw_sel, cnt, 0)
                    if key == "ok":
                        key = "right"
                elif page == 25:
                    adj_sel = raw_sel - 1 if raw_sel > 0 else 0
                    if raw_sel == 47 or adj_sel == 47:
                        key = "ok"
                        hold_ms = 900
                        ST["phase"] = "p1_lut_select"
                    else:
                        key = direction_from(adj_sel, cnt, 47)
                        if key == "ok":
                            key = "down"
                elif page in (0, 1495):
                    key = "menu"
                else:
                    key = "left"
            elif ph == "p1_lut_select":
                if page == 0x5D6:
                    # Categories: 0=Off, 1=Root LUTs (or if WarmFilm directly in root list)
                    if bump("p1_lut_open") < 2:
                        hold_ms = 700
                    elif not ST.get("lut_entered_root"):
                        # Row 1 = root LUTs category (no subfolders on card!)
                        if raw_sel < 1:
                            key = "down"
                        elif raw_sel > 1:
                            key = "up"
                        else:
                            ST["lut_entered_root"] = True
                            key = "ok"
                            hold_ms = 800
                    elif not ST.get("lut_picked"):
                        # Inside Root LUTs: Row 0=Back, Row 1=WarmFilm.cube
                        if raw_sel < 1:
                            key = "down"
                        elif raw_sel > 1:
                            key = "up"
                        else:
                            ST["lut_picked"] = True
                            key = "ok"
                            hold_ms = 1200
                    else:
                        if v7.get("lut_active") or bump("p1_lut_wait") >= 10:
                            save_shot(ppm_path, "nf_07_photo_lut_selected_zh", g)
                            key = "menu"
                            hold_ms = 1000
                            ST["phase"] = "p1_wait_lv"
                        else:
                            hold_ms = 900
                elif page == 25:
                    if bump("p1_r47_retry") == 1:
                        key = "down"
                    else:
                        key = "ok"
                        hold_ms = 900
                else:
                    key = "left"
            elif ph == "p1_wait_lv":
                if page not in (0, 1495):
                    key = "menu"
                    hold_ms = 1000
                else:
                    ws = l0.get("surface_bytes") or 0
                    gr = l0.get("grades") or 0
                    if (ws == PHOTO_WORKSPACE_BYTES and gr >= 2 and (nc.get("cfg_saves_ok") or 0) >= 3 and bump("p1_lv_ok") >= 2) or bump("p1_lv_tot") >= 16:
                        save_shot(ppm_path, "nf_08_liveview_lut_active", g)
                        ST["p1_grades_before_sb"] = gr
                        # Trigger authentic Standby (ev=7) -> Cancel (ev=8) -> Wake (ev=15)
                        import z8_native_call
                        was_run = bool(g.qmp.command("query-status").get("running"))
                        if was_run:
                            g.qmp.command("stop")
                        try:
                            z8_native_call.invoke(g, syms["v71r7_power_sync_hook_c"], [10, 0], cpu=0, stack_top=0xA116F7000, isolated=True, timeout=15.0)
                            z8_native_call.invoke(g, 0x40D60E94, [7, 0], cpu=0, stack_top=0xA116F7000, isolated=True, timeout=15.0)
                        finally:
                            if was_run:
                                g.qmp.command("cont")
                        hold_ms = 1000
                        ST["phase"] = "p1_in_standby"
                    else:
                        hold_ms = 900
            elif ph == "p1_in_standby":
                if bump("p1_sb_settle") >= 2:
                    ST["snaps"]["p1_in_standby"] = sn
                    import z8_native_call
                    was_run = bool(g.qmp.command("query-status").get("running"))
                    if was_run:
                        g.qmp.command("stop")
                    try:
                        z8_native_call.invoke(g, syms["v71r7_power_sync_hook_c"], [11, 0], cpu=0, stack_top=0xA116F7000, isolated=True, timeout=15.0)
                        z8_native_call.invoke(g, 0x40D60E94, [8, 0], cpu=0, stack_top=0xA116F7000, isolated=True, timeout=15.0)
                    finally:
                        if was_run:
                            g.qmp.command("cont")
                    hold_ms = 900
                    ST["phase"] = "p1_after_ev8"
                else:
                    hold_ms = 800
            elif ph == "p1_after_ev8":
                if bump("p1_ev8_settle") >= 2:
                    import z8_native_call
                    was_run = bool(g.qmp.command("query-status").get("running"))
                    if was_run:
                        g.qmp.command("stop")
                    try:
                        z8_native_call.invoke(g, 0x40D60E94, [15, 0], cpu=0, stack_top=0xA116F7000, isolated=True, timeout=15.0)
                    finally:
                        if was_run:
                            g.qmp.command("cont")
                    hold_ms = 1200
                    ST["phase"] = "p1_wait_wake"
                else:
                    hold_ms = 800
            elif ph == "p1_wait_wake":
                gr = l0.get("grades") or 0
                gr_pre = ST.get("p1_grades_before_sb", 0)
                if (hw.get("standby_quiesce") == 0 and gr > gr_pre and bump("p1_wk_ok") >= 2) or bump("p1_wk_tot") >= 14:
                    ST["snaps"]["p1_after_wake"] = sn
                    ST["phase"] = "done"
                    (out_dir / "stop.request").write_text("done\n")
                    return
                else:
                    hold_ms = 900

        # ── PHASE 2: Cold Reboot Persistence Check (ZERO .wlm!) ───────────────
        elif phase_num == 2:
            ws = l0.get("surface_bytes") or 0
            gr = l0.get("grades") or 0
            if (
                nc.get("magic_ok")
                and nc.get("boot_phase") == 2
                and nc.get("safe_bypass") == 0
                and hw.get("portrait_gate") == 1
                and hw.get("c64_limit_word") == 64
                and v7.get("lut_active")
                and ws == PHOTO_WORKSPACE_BYTES
                and gr >= 2
                and bump("p2_ok") >= 2
            ) or bump("p2_tot") >= 24:
                ST["snaps"]["p2_restored"] = sn
                ST["phase"] = "done"
                (out_dir / "stop.request").write_text("done\n")
                return
            else:
                hold_ms = 900

        # ── PHASES 3 & 4: Safe Bypass (No-Card / SAFE.FLAG) ──────────────────
        elif phase_num in (3, 4):
            exp_reason = 1 if phase_num == 3 else 2
            tag = "nf_09_safe_bypass_nocard_zh" if phase_num == 3 else "nf_10_safe_bypass_flag_zh"
            if ph.endswith("_wait_bypass"):
                if (nc.get("magic_ok") and nc.get("safe_bypass") == 1 and nc.get("bypass_reason") == exp_reason and bump("bp_ok") >= 2) or bump("bp_tot") >= 18:
                    ST["snaps"]["bypass_boot"] = sn
                    key = "menu"
                    hold_ms = 800
                    ST["phase"] = "bp_goto_ext"
                else:
                    hold_ms = 700
            elif ph == "bp_goto_ext":
                if page in (0, 1495):
                    key = "menu"
                    hold_ms = 800
                elif page == 1:
                    key = direction_from(raw_sel, cnt, 4)
                    if key == "ok":
                        key = "right"
                elif page == 0x297:
                    if raw_sel == 0:
                        key = "ok"
                        hold_ms = 900
                        ST["phase"] = "bp_shot"
                    else:
                        key = direction_from(raw_sel, cnt, 0)
                else:
                    key = "left"
            elif ph == "bp_shot":
                if page == 0x5D5 and bump("bp_s") >= 2:
                    save_shot(ppm_path, tag, g)
                    ST["phase"] = "done"
                    (out_dir / "stop.request").write_text("done\n")
                    return
                elif page == 0x297:
                    key = "ok"
                    hold_ms = 900
                else:
                    hold_ms = 700

        set_next_op(next_idx, key=key, hold_ms=hold_ms)

    _orig_guest = probe.PreparedGuest

    class NfGuest(_orig_guest):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            self.command[self.command.index("-kernel") + 1] = str(main_path.resolve())
            mi = self.command.index("-M") + 1
            self.command[mi] += (
                ",z8-heif-secondary-stop-model=on,"
                "serial5-tx-drain-model=on,serial5-tx16-ring-model=on,"
                "serial5-tx16-sfx-model=on,serial5-tx-counter-clock=on,"
                "engine15e2-cpu-ram-source-model=on"
            )
            at = self.command.index("-icount") + 1
            self.command[at] = self.command[at].replace("sleep=on", "sleep=off")
            self.hook_symbols = syms

        def __enter__(self):
            g = super().__enter__()
            orig = g.qmp.command

            def watchdog():
                dl = time.monotonic() + seconds + 30
                while g.proc.poll() is None:
                    if (g.out / "stop.request").exists() or time.monotonic() > dl:
                        g.proc.terminate()
                        return
                    time.sleep(0.5)

            threading.Thread(target=watchdog, daemon=True).start()

            def command(name, **kw):
                res = orig(name, **kw)
                if name == "screendump":
                    fn = Path(kw["filename"])
                    if fn.exists():
                        on_screendump(g, fn.stem, fn)
                return res

            g.qmp.command = command
            return g

    probe.PreparedGuest = NfGuest
    _orig_peer = probe.CapturePeer

    class _FastPeer(_orig_peer):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            self.trace_points = {}

    probe.CapturePeer = _FastPeer
    probe.MENU_CONTACTS["ok"] = (0x2A, 0x8000, 0)

    def contacts(_args=None):
        nonlocal LIVE_CONTACTS
        rows = []

        def shutter(label, half=False, full=False, gap=0.4):
            rows.append(dict(label=label, body=probe.shutter_body(half, full),
                             expected=probe.expected_keys(half, full), gap=int(gap * 1e9), half=half, full=full))

        def key(label, k, gap=0.45):
            b, e = probe.navigation_contact(k)
            rows.append(dict(label=label, body=b, expected=e, gap=280_000_000, half=False, full=False))
            rows.append(dict(label=label + "-release", body=probe.key_body(),
                             expected=probe.expected_keys(), gap=int(gap * 1e9), half=False, full=False))

        shutter("wake-half", True, gap=0.8)
        shutter("wake-release", gap=1.0)
        for i in range(240):
            key(f"op-{i:03d}", "right", 0.45)
        LIVE_CONTACTS = rows
        return rows, len(rows)

    probe.contact_sequence = contacts
    probe.audio_contact_ready = lambda peer, label: (True, peer.now())

    prof = make_profile(out_dir.parent, out_dir.name, SNAP / "bundle.json", probe)
    run_args = SimpleNamespace(
        firmware=STOCK, qemu=qemu_path, raw=BASE / "runs/raw-precapture-20261012/input14.raw",
        output=out_dir, seconds=seconds, settle=1, half_seconds=2, capture_properties=prof,
        card=True, nvme_trace=False, gpio=True, rtc_status=True, tagged_input=True,
        capture_selector=True, capture_timing_input=True, hsfc_processing_input=False,
        menu_actions="", menu_only=True, wait_liveview=False, navigation_press_ms=280,
        navigation_release_ms=400, capture_pixels=False, wait_capture_work=False,
        skip_cseq_repeat=True, native_writer_observer=False,
    )

    run_err = None
    try:
        probe.run(run_args)
    except Exception as exc:
        if ST["phase"] != "done":
            run_err = repr(exc)
    finally:
        vrc.create = _orig_create
        probe.PreparedGuest = _orig_guest
        probe.CapturePeer = _orig_peer

    stderr_audit = audit_stderr(out_dir / "qemu.stderr")
    card_path = out_dir / "capture-card.raw"
    card_files = []
    if card_path.exists():
        try:
            cat = card_export.catalog(card_path)
            card_files = sorted(f["path"] for f in cat["files"] if not f.get("directory"))
        except Exception:
            pass
    return {
        "phase_num": phase_num,
        "final_phase": ST["phase"],
        "build_id": ST["build_id"],
        "setup_count": ST["setup_count"],
        "setup_row0_id": ST["setup_row0_id"],
        "setup_row0_text": ST["setup_row0_text"],
        "shots": ST["shots"],
        "snaps": ST["snaps"],
        "stderr_audit": stderr_audit,
        "card_path": str(card_path),
        "card_files": card_files,
        "run_err": run_err,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--main", type=Path, default=NF_MAIN_DEFAULT)
    ap.add_argument("--ranges", type=Path, default=NF_S1_RANGES)
    ap.add_argument("--out-dir", type=Path, default=NF_OUT_ROOT / "runs")
    ap.add_argument("--out-json", type=Path, default=NF_OUT_ROOT / "results/nofenestra_qemu_report.json")
    ap.add_argument("--qemu", type=Path, default=DEFAULT_QEMU_FS)
    ap.add_argument("--seconds", type=int, default=420)
    args = ap.parse_args()

    sys.dont_write_bytecode = True
    for p in (ROOT / "tools", DRIVER_DIR, R17_SCRIPTS):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))

    import z8_run
    import native_audio_resources
    import pipe_transport
    _init = pipe_transport.PipeIO.__init__
    pipe_transport.PipeIO.__init__ = lambda self, base, timeout=15: _init(self, base, timeout=timeout)
    pipe_transport.install()
    native_audio_resources.install(z8_run, DRV / "native-resources", args.main, STOCK)

    s1 = json.loads(args.ranges.read_text())
    syms = {k: int(v, 16) if isinstance(v, str) else int(v) for k, v in s1["symbols"].items()}
    zf_grain = (R17_FENESTRA / "ZF_GRAIN.BIN").read_bytes()
    warm_cube = make_warmfilm_3d_cube(9)
    png_dir = args.out_json.parent / "png"
    png_dir.mkdir(parents=True, exist_ok=True)

    # Phase 1: Full card with ZERO .wlm & ZERO STARTUP-Z8.0!
    print("=== PHASE 1: Full Card (ZERO .wlm) + Setup Menu 0x5D5 + C 4.07 + Photo LUT + Standby/Wake ===", flush=True)
    p1 = run_phase(
        phase_num=1, out_dir=args.out_dir / "p1_active", main_path=args.main, qemu_path=args.qemu,
        syms=syms, fenestra_tree={"ZF_GRAIN.BIN": zf_grain, "WarmFilm.cube": warm_cube},
        card_template=None, seconds=args.seconds, png_out_dir=png_dir,
    )
    p1_card = Path(p1["card_path"])
    saved_card = args.out_dir / "p1_saved_card.img"
    if p1_card.exists():
        shutil.copyfile(p1_card, saved_card)

    # Phase 2: Cold reboot persistence reusing Phase 1's card (STILL ZERO .wlm!)
    print("=== PHASE 2: Cold Reboot Persistence (ZERO .wlm) ===", flush=True)
    p2 = run_phase(
        phase_num=2, out_dir=args.out_dir / "p2_reboot", main_path=args.main, qemu_path=args.qemu,
        syms=syms, fenestra_tree=None, card_template=saved_card if saved_card.exists() else None,
        seconds=240, png_out_dir=png_dir,
    )

    # Phase 3: Blank Card (No FENESTRA/) Safe Bypass
    print("=== PHASE 3: Blank Card (No FENESTRA/) Safe Bypass ===", flush=True)
    p3 = run_phase(
        phase_num=3, out_dir=args.out_dir / "p3_nocard_bypass", main_path=args.main, qemu_path=args.qemu,
        syms=syms, fenestra_tree=None, card_template=None, seconds=240, png_out_dir=png_dir,
    )

    # Phase 4: SAFE.FLAG Physical Safe Bypass
    print("=== PHASE 4: SAFE.FLAG Safe Bypass ===", flush=True)
    p4 = run_phase(
        phase_num=4, out_dir=args.out_dir / "p4_safeflag_bypass", main_path=args.main, qemu_path=args.qemu,
        syms=syms, fenestra_tree={"ZF_GRAIN.BIN": zf_grain, "SAFE.FLAG": b"SAFE\n"},
        card_template=None, seconds=240, png_out_dir=png_dir,
    )

    # Evaluate strict checks across all 4 phases
    p1_files_u = {f.upper() for f in p1["card_files"]}
    p1_boot_nc = ((p1["snaps"].get("p1_boot") or {}).get("nf_ctrl") or {})
    p1_boot_hw = ((p1["snaps"].get("p1_boot") or {}).get("hw_gates") or {})
    p1_pt_hw   = ((p1["snaps"].get("p1_after_pt_toggle") or {}).get("hw_gates") or {})
    p1_lv_v7   = ((p1["snaps"].get("nf_08_liveview_lut_active") or {}).get("v71r7") or {})
    p1_sb_hw   = ((p1["snaps"].get("p1_in_standby") or {}).get("hw_gates") or {})
    p1_wk_hw   = ((p1["snaps"].get("p1_after_wake") or {}).get("hw_gates") or {})
    p1_wk_nc   = ((p1["snaps"].get("p1_after_wake") or {}).get("nf_ctrl") or {})

    p2_res = p2["snaps"].get("p2_restored") or {}
    p2_nc  = p2_res.get("nf_ctrl") or {}
    p2_hw  = p2_res.get("hw_gates") or {}
    p2_v7  = p2_res.get("v71r7") or {}
    p2_lu  = p2_res.get("live_ui") or {}
    p2_fs  = p2_res.get("filmsim") or {}

    p3_boot = p3["snaps"].get("bypass_boot") or {}
    p3_nc   = p3_boot.get("nf_ctrl") or {}
    p3_hw   = p3_boot.get("hw_gates") or {}

    p4_boot = p4["snaps"].get("bypass_boot") or {}
    p4_nc   = p4_boot.get("nf_ctrl") or {}
    p4_hw   = p4_boot.get("hw_gates") or {}

    z8_unk = sum(x["stderr_audit"]["z8_unknown_count"] for x in (p1, p2, p3, p4))
    z9_unk = sum(x["stderr_audit"]["z9_unknown_count"] for x in (p1, p2, p3, p4))
    panics = sum(x["stderr_audit"]["panic_count"] for x in (p1, p2, p3, p4))
    any_err_nz = any(
        bool(s.get("err_nz"))
        for ph in (p1, p2, p3, p4)
        for s in (ph["snaps"] or {}).values()
        if isinstance(s, dict)
    )

    checks = {
        "zero_z8_unknown": (z8_unk == 0),
        "zero_z9_unknown": (z9_unk == 0),
        "zero_panics": (panics == 0),
        "zero_err_nz": (not any_err_nz),
        "p1_done": (p1["final_phase"] == "done"),
        "p1_active_no_wlm": (p1_boot_nc.get("boot_phase") == 2 and p1_boot_nc.get("safe_bypass") == 0 and p1_boot_nc.get("enabled_mask") in (0x1F, 0x3F)),
        "p1_c64_limit_64": (p1_boot_hw.get("c64_limit_word") == 64),
        "p1_setup_row0_injected": (p1["setup_count"] == 45 and p1["setup_row0_id"] == "0x2de8" and p1["setup_row0_text"] == "0x1f50"),
        "p1_portrait_toggled_on": (p1_pt_hw.get("portrait_gate") == 1),
        "p1_photo_lut_layer0_active": (bool(p1_lv_v7.get("lut_active")) and ((p1_lv_v7.get("layer0") or {}).get("surface_bytes") == PHOTO_WORKSPACE_BYTES)),
        "p1_standby_slots_shutdown_ran": ((p1_sb_hw.get("slots_shutdown_cnt") or 0) >= 1),
        "p1_wake_quiesce_cleared": (p1_wk_hw.get("standby_quiesce") == 0),
        "p1_cfg_saves_ok_and_zero_err": ((p1_wk_nc.get("cfg_saves_ok") or 0) >= 3 and (p1_wk_nc.get("cfg_saves_err") or 0) == 0),
        "p1_zero_boot_flag_written": ("FENESTRA/BOOT-Z8.FLAG" not in p1_files_u),
        "p1_zero_fxcrash_log": ("FENESTRA/FXCRASH.LOG" not in p1_files_u),
        "p1_cfgs_persisted_on_card": (
            any(f in p1_files_u for f in ("FENESTRA/LIVE-Z8.0", "FENESTRA/LIVE-Z8.1"))
            and any(f in p1_files_u for f in ("FENESTRA/FLMSIM0.CFG", "FENESTRA/FLMSIM1.CFG"))
            and any(f in p1_files_u for f in ("FENESTRA/PORTRAIT0.CFG", "FENESTRA/PORTRAIT1.CFG"))
            and any(f in p1_files_u for f in ("FENESTRA/FXPHOTO0.CFG", "FENESTRA/FXPHOTO1.CFG"))
        ),
        "p2_done": (p2["final_phase"] == "done"),
        "p2_reboot_restored_portrait": (p2_hw.get("portrait_gate") == 1),
        "p2_reboot_restored_c64": (p2_hw.get("c64_limit_word") == 64),
        "p2_reboot_restored_livephoto": (p2_lu.get("rt_requested") == 1),
        "p2_reboot_restored_filmsim": (((p2_fs.get("cfg") or {}).get("film_style")) == 1),
        "p2_reboot_restored_lut_layer0": (bool(p2_v7.get("lut_active")) and ((p2_v7.get("layer0") or {}).get("surface_bytes") == PHOTO_WORKSPACE_BYTES)),
        "p3_done": (p3["final_phase"] == "done"),
        "p3_nocard_bypass_latched": (p3_nc.get("boot_phase") == 3 and p3_nc.get("safe_bypass") == 1 and p3_nc.get("bypass_reason") == 1 and p3_nc.get("enabled_mask") == 0),
        "p3_nocard_stock_gates": (p3_hw.get("c64_limit_word") == 9 and p3_hw.get("portrait_gate") == 0),
        "p4_done": (p4["final_phase"] == "done"),
        "p4_safeflag_bypass_latched": (p4_nc.get("boot_phase") == 3 and p4_nc.get("safe_bypass") == 1 and p4_nc.get("bypass_reason") == 2 and p4_nc.get("enabled_mask") == 0),
        "p4_safeflag_stock_gates": (p4_hw.get("c64_limit_word") == 9 and p4_hw.get("portrait_gate") == 0),
    }

    report = {
        "schema": "v71r7r18-nofenestra.qemu-suite/v1",
        "main_sha256": sha_file(args.main),
        "passed": all(checks.values()),
        "checks_passed": sum(1 for v in checks.values() if v),
        "checks_total": len(checks),
        "checks": checks,
        "z8_unknown": z8_unk,
        "z9_unknown": z9_unk,
        "panics": panics,
        "pngs": sorted(p.name for p in png_dir.glob("*.png")),
        "phases": {"p1": p1, "p2": p2, "p3": p3, "p4": p4},
    }
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(report, indent=2) + "\n")
    print(f"\nNOFENESTRA_QEMU_RESULT: passed={report['passed']} checks={report['checks_passed']}/{report['checks_total']} z8_unk={z8_unk} panics={panics}", flush=True)
    for k, v in checks.items():
        if not v:
            print(f"  FAIL: {k}", flush=True)
    sys.exit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
