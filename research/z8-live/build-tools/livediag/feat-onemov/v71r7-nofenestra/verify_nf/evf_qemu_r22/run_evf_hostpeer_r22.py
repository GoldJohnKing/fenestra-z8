#!/usr/bin/env python3
"""Whole-Guest Host-Peer (`nikon-z8-lab`) EVF + Layer 0 WYSIWYG Verification on r22.

Runs on win-lab WSL with:
  - r22 Zero-Fenestra main.main (SHA-256 8329d22f..., Build ID 0x71b547ed)
  - Card image: runs_r22/p1_saved_card.img (PURE Zero-Fenestra: LIVE-Z8.1, FLMSIM1.CFG,
    WarmFilm.cube, ZF_GRAIN.BIN, SCSEL1.CFG, PORTRAIT1.CFG — ZERO .wlm!)
  - model4/qemu-system-aarch64-eye (`nikon-z8-lab` host-peer mode + `eye-peer-model=on`)
  - driver8/service_serial8.py (SPI ch9 9-bit + 16-bit EVF OLED peer)
  - Z8_TOLERATE=15431000:15432000
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

BASE = Path.home() / ".local/share/nikon-z8-qemu"
SNAP = BASE / "live-regress/snap"
ROOT = SNAP / "project"
V71_QEMU_ROOT = Path("/home/ycx/fxfix/onemov/v71r7-lut-preview/verify_qemu")
R17_SCRIPTS = Path("/home/ycx/fxfix/onemov/v71r7-lut-preview/verify_r17/qemu/scripts")
DRV = V71_QEMU_ROOT / "r5-driver"
DRIVER_DIR = DRV / "retry-driver"
DRIVER8_DIR = Path("/home/ycx/fxfix/v53-evf/driver8")
EYE_QEMU = Path("/home/ycx/fxfix/v53-evf/model4/qemu-system-aarch64-eye")
STOCK = Path.home() / "Nikon/z8-qemu/.local/firmware/z8-c311-main.bin"
RAW_INPUT = BASE / "runs/raw-precapture-20261012/input14.raw"

R22_MAIN = Path("/home/ycx/fxfix/onemov/v71r7-nofenestra/verify_qemu/main.main")
R22_CARD = Path("/home/ycx/fxfix/onemov/v71r7-nofenestra/verify_qemu/runs_r22/p1_saved_card.img")
WORK_DIR = Path("/home/ycx/fxfix/onemov/v71r7-nofenestra/verify_qemu/evf_r22")
OUT_DIR = WORK_DIR / "run_r22_evf_hostpeer"
REPORT_JSON = WORK_DIR / "evf_hostpeer_r22_report.json"

PHOTO_WORKSPACE_BYTES = 0xE8C000
Z8_NF_REGISTRY_VA = 0xA1171B080
Z8_NF_CTRL_VA = 0xA1171B090
Z8_NF_CTRL_MAGIC = 0x31464E5A
V71R7_ANCHOR_VA = 0xA11640000
V71R7_ANCHOR_MAGIC = 0x56373137
V71R7_LAYER0_MAGIC = 0x4C305637
UI_MAGIC = 0x4C50554B
UI_SIZE = 0x9630
DS = 0x2F28
EVF_UV_OFFSET = 0x12C000


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        while c := f.read(1 << 20):
            h.update(c)
    return h.hexdigest()


def dma_to_cpu_va(addr: int) -> int:
    return addr - 0x400000000 if (addr >> 34) == 3 else addr


def valid_ram(addr: int, size: int = 8) -> bool:
    return (addr & 3) == 0 and 0xA00000000 <= addr <= 0xA40000000 - size


def snapshot_r22(g, obs) -> dict:
    rd = lambda a, n: int.from_bytes(g.read_bytes(a, n), "little")

    def fields(a: int, n: int):
        q = g.read_bytes(a, n)
        return q, (lambda o, w=4: int.from_bytes(q[o : o + w], "little"))

    out: dict[str, object] = {
        "build_id": hex(rd(0x401FE060, 4)),
        "stock_error_nz": any(b != 0 for b in g.read_bytes(0xA03E04F44, 0xA0)),
    }
    evf_flag = rd(0xA03229EB0, 1)
    out["evf_flag"] = evf_flag
    out["output"] = 4 if evf_flag else 1
    out["output_active"] = rd(0xA032C55FC, 4)
    out["panel_bank"] = rd(0xA02810470, 4)
    glv = g.read_bytes(0xA03229BC8, 16)
    canvas = struct.unpack_from("<I", glv, 4)[0]
    out["gui_lv"] = {
        "canvas_w": canvas & 0xFFFF,
        "canvas_h": canvas >> 16,
        "bounds": list(struct.unpack_from("<4H", glv, 8)),
    }
    out["disp"] = {
        "status": rd(0xA02E70C98, 4),
        "state": rd(0xA02E70C98 + 0xC60, 4),
        "layer0_enabled": rd(0xA02E70C98 + 0x248, 4),
        "update_enabled": rd(0xA02E70C98 + 0x2EF, 1),
    }

    root_va = 0xA03229EE0 + 4 * 0x118
    q, r = fields(root_va, 0x118)
    out["root"] = {
        "address": hex(root_va),
        "id": r(0),
        "bounds": list(struct.unpack_from("<4h", q, 0x10)),
        "tuple": [r(0x108), r(0x10C), r(0x110)],
        "children": r(0xD8),
    }

    cb = g.read_bytes(Z8_NF_CTRL_VA, 112)
    cv = struct.unpack_from("<20IQQI", cb, 0)
    out["nf_ctrl"] = {
        "magic_ok": cv[0] == Z8_NF_CTRL_MAGIC,
        "boot_phase": cv[1],
        "safe_bypass": cv[2],
        "bypass_reason": cv[3],
        "enabled_mask": cv[4],
        "active_drive": cv[5],
        "c64_limit": cv[7],
        "portrait_on": cv[12],
        "boot_cfg_loaded": cv[19],
    }

    fxreg = rd(Z8_NF_REGISTRY_VA, 8)
    if valid_ram(fxreg, 64) and rd(fxreg, 4) == 0x47525846:
        ui_va = rd(fxreg + 8, 8)
        if valid_ram(ui_va, UI_SIZE):
            raw, u = fields(ui_va, UI_SIZE)
            if u(0) == UI_MAGIC:
                out["ui"] = {
                    "address": hex(ui_va),
                    "loaded": u(0x20),
                    "display_status": u(0x28),
                    "surface": hex(u(DS + 0xC8, 8)),
                    "attached": u(DS + 0xE0),
                    "frames": u(DS + 0xE4),
                    "callbacks": u(DS + 0xE8),
                    "error": u(DS + 0xF0),
                    "global_overlay": u(DS + 0x1788),
                    "viewport": list(struct.unpack_from("<4H", raw, DS + 0x1790)),
                    "target": [u(DS + 0x17A8 + i * 4) for i in range(3)],
                    "presents": u(0x4818),
                    "refreshes": u(0x481C),
                    "present_fail": u(0x4820),
                    "not_current": u(0x4824),
                    "icon_backing": hex(u(0x9418, 8)),
                    "target_lost": u(0x9440),
                    "evf_diag": obs._decode_evf_diag(raw),
                }

    anc_b = g.read_bytes(V71R7_ANCHOR_VA, 64)
    magic, flags, lut_ptr, l0_ptr, _, _, _ = struct.unpack_from("<IIQQQII", anc_b, 0)
    if magic == V71R7_ANCHOR_MAGIC:
        l0: dict[str, object] = {"anchor_flags": hex(flags), "lut_active": bool(flags & 4)}
        if valid_ram(l0_ptr, 11512):
            l0_head = g.read_bytes(l0_ptr, 432)
            if struct.unpack_from("<I", l0_head, 0)[0] == V71R7_LAYER0_MAGIC:
                m = 8
                l0_tail = g.read_bytes(l0_ptr + 11424, 88)
                ema_us, slow_s, fast_s, pace30, pace_pad, pace_tkt, pace_res = struct.unpack_from("<IBBBBII", l0_tail, 0)
                pace_skips, pace_sw = struct.unpack_from("<II", l0_tail, 48)
                live_indep, indep_skips = struct.unpack_from("<BH", l0_tail, 81)
                l0.update({
                    "hw_current": struct.unpack_from("<i", l0_head, m + 8)[0],
                    "active_banks_mask": struct.unpack_from("<I", l0_head, m + 12)[0],
                    "disp_calls": struct.unpack_from("<I", l0_head, m + 16)[0],
                    "disp_substituted": struct.unpack_from("<I", l0_head, m + 20)[0],
                    "disp_kept_current": struct.unpack_from("<I", l0_head, m + 24)[0],
                    "disp_stock_pass": struct.unpack_from("<I", l0_head, m + 28)[0],
                    "disp_rejects": struct.unpack_from("<I", l0_head, m + 32)[0],
                    "vsync_ticks": struct.unpack_from("<I", l0_head, m + 36)[0],
                    "banks_retired": struct.unpack_from("<I", l0_head, m + 40)[0],
                    "enqueue_seen": struct.unpack_from("<I", l0_head, m + 44)[0],
                    "enqueue_copied": struct.unpack_from("<I", l0_head, m + 48)[0],
                    "enqueue_skipped_busy": struct.unpack_from("<I", l0_head, m + 52)[0],
                    "enqueue_rejected_fmt": struct.unpack_from("<I", l0_head, m + 56)[0],
                    "enqueue_content_changed": struct.unpack_from("<I", l0_head, m + 60)[0],
                    "grades": struct.unpack_from("<I", l0_head, m + 72)[0],
                    "grade_us": struct.unpack_from("<I", l0_head, m + 76)[0],
                    "distinct_sources": struct.unpack_from("<I", l0_head, m + 112)[0],
                    "repeated_sources": struct.unpack_from("<I", l0_head, m + 116)[0],
                    "errors": struct.unpack_from("<I", l0_head, m + 120)[0],
                    "last_result": struct.unpack_from("<i", l0_head, m + 124)[0],
                    "online": struct.unpack_from("<I", l0_head, m + 132)[0],
                    "enabled": struct.unpack_from("<I", l0_head, m + 136)[0],
                    "display_ready": struct.unpack_from("<I", l0_head, m + 140)[0],
                    "mode_ok": struct.unpack_from("<I", l0_head, m + 144)[0],
                    "quarantined": struct.unpack_from("<I", l0_head, m + 152)[0],
                    "surface_bytes": struct.unpack_from("<I", l0_head, m + 164)[0],
                    "disp_shadow_flag": struct.unpack_from("<I", l0_head, m + 168)[0],
                    "stock_baseline_confirmed": struct.unpack_from("<I", l0_head, m + 172)[0],
                    "source_lag": struct.unpack_from("<I", l0_head, m + 176)[0],
                    "mismatch_y": struct.unpack_from("<I", l0_head, m + 180)[0],
                    "mismatch_uv": struct.unpack_from("<I", l0_head, m + 184)[0],
                    "mismatch_meta": struct.unpack_from("<I", l0_head, m + 188)[0],
                    "last_sub_raw_y": hex(struct.unpack_from("<Q", l0_head, m + 224)[0]),
                    "last_stock_y": hex(struct.unpack_from("<Q", l0_head, m + 232)[0]),
                    "vsync_seq": struct.unpack_from("<Q", l0_head, m + 240)[0],
                    "active_route": struct.unpack_from("<I", l0_head, m + 272)[0],
                    "lcd_substituted": struct.unpack_from("<I", l0_head, m + 276)[0],
                    "evf_substituted": struct.unpack_from("<I", l0_head, m + 280)[0],
                    "fps_milli": struct.unpack_from("<I", l0_head, m + 288)[0],
                    "lcd_hw_current": struct.unpack_from("<i", l0_head, m + 296)[0],
                    "evf_hw_current": struct.unpack_from("<i", l0_head, m + 300)[0],
                    "evf_vsync_seq": struct.unpack_from("<Q", l0_head, m + 304)[0],
                    "wait_no_source": struct.unpack_from("<I", l0_head, m + 328)[0],
                    "wait_no_bank": struct.unpack_from("<I", l0_head, m + 332)[0],
                    "cross_route_retires": struct.unpack_from("<I", l0_head, m + 340)[0],
                    "frame_us": struct.unpack_from("<I", l0_head, m + 352)[0],
                    "last_copy_us": struct.unpack_from("<I", l0_head, m + 376)[0],
                    "last_lut_us": struct.unpack_from("<I", l0_head, m + 380)[0],
                    "last_hdf_us": struct.unpack_from("<I", l0_head, m + 384)[0],
                    "last_grain_us": struct.unpack_from("<I", l0_head, m + 388)[0],
                    "live_reuse_hits": struct.unpack_from("<I", l0_head, m + 396)[0],
                    "force_retires": struct.unpack_from("<I", l0_head, m + 408)[0],
                    "evf_ema_frame_us": ema_us,
                    "evf_pace_30": pace30,
                    "evf_is_120hz": bool(pace_pad & 0x80),
                    "evf_pace_pad": pace_pad,
                    "evf_pace_skips": pace_skips,
                    "evf_pace_switches": pace_sw,
                    "evf_live_indep": live_indep,
                    "evf_indep_skips": indep_skips,
                })
        out["layer0"] = l0
    return out


def dump_planes_for_tag(g, obs, out_dir: Path, tag: str) -> tuple[list[dict], bytes | None, bytes | None]:
    """Dump (o1,g1,t4), (o4,g1,t4), (o4,g1,t2) backing surfaces; return raw bytes of o4_t2 & o4_t4."""
    infos = []
    evf_hud_raw = None
    evf_badge_raw = None
    for out_id, grp, tgt in ((1, 1, 4), (4, 1, 4), (4, 1, 2)):
        slot = 0 if out_id == 1 else (1 if out_id == 2 else 2)
        desc_va = 0xA02F35F98 + slot * 0x1938 + 0xB0 + tgt * 0x208
        z = g.read_bytes(desc_va, 0x208)
        w, h = struct.unpack_from("<HH", z, 8)
        backing = struct.unpack_from("<Q", z, 0x28)[0]
        fmt = struct.unpack_from("<I", z, 0x3C)[0]
        en = z[0x4C]
        info = {
            "tag": tag, "output": out_id, "group": grp, "target": tgt,
            "width": w, "height": h, "backing": hex(backing), "format": fmt, "enabled": en,
        }
        if fmt == 0 and w > 0 and h > 0 and valid_ram(backing, w * h * 4):
            raw = g.read_bytes(backing, w * h * 4)
            png_p = out_dir / f"plane_{tag}_o{out_id}_g{grp}_t{tgt}.png"
            info.update(obs._rgba_to_png(raw, w, h, png_p))
            if (out_id, tgt) == (4, 2) and (w, h) == (1280, 960):
                evf_hud_raw = (raw, w, h)
            elif (out_id, tgt) == (4, 4) and w > 0 and h > 0:
                evf_badge_raw = (raw, w, h)
        infos.append(info)
    if evf_hud_raw and evf_badge_raw:
        from PIL import Image
        hud_b, hw, hh = evf_hud_raw
        bdg_b, bw, bh = evf_badge_raw
        hud = Image.frombytes("RGBA", (hw, hh), hud_b)
        bdg = Image.frombytes("RGBA", (bw, bh), bdg_b).resize((1280, 852), Image.BILINEAR)
        canvas = Image.new("RGBA", (1280, 960), (16, 18, 22, 255))
        canvas = Image.alpha_composite(canvas, hud)
        canvas.alpha_composite(bdg, dest=(0, 54))
        canvas.convert("RGB").save(out_dir / f"evf_composite_{tag}.png")
    return infos, evf_hud_raw, evf_badge_raw


def nv12_to_rgb_image(y_bytes: bytes, uv_bytes: bytes, w: int, h: int):
    """BT.601 full-range NV12 -> PIL RGB image."""
    from PIL import Image
    rgb = bytearray(w * h * 3)
    for row in range(h):
        y_row = row * w
        uv_row = (row >> 1) * w
        out_row = y_row * 3
        for col in range(0, w, 2):
            cb = uv_bytes[uv_row + col] - 128
            cr = uv_bytes[uv_row + col + 1] - 128
            dr = (359 * cr) >> 8
            dg = (-88 * cb - 183 * cr) >> 8
            db = (454 * cb) >> 8

            y0 = y_bytes[y_row + col]
            r0 = y0 + dr
            g0 = y0 + dg
            b0 = y0 + db
            idx0 = out_row + col * 3
            rgb[idx0] = 0 if r0 < 0 else (255 if r0 > 255 else r0)
            rgb[idx0 + 1] = 0 if g0 < 0 else (255 if g0 > 255 else g0)
            rgb[idx0 + 2] = 0 if b0 < 0 else (255 if b0 > 255 else b0)

            y1 = y_bytes[y_row + col + 1]
            r1 = y1 + dr
            g1 = y1 + dg
            b1 = y1 + db
            idx1 = idx0 + 3
            rgb[idx1] = 0 if r1 < 0 else (255 if r1 > 255 else r1)
            rgb[idx1 + 1] = 0 if g1 < 0 else (255 if g1 > 255 else g1)
            rgb[idx1 + 2] = 0 if b1 < 0 else (255 if b1 > 255 else b1)
    return Image.frombytes("RGB", (w, h), bytes(rgb))


def dump_evf_nv12_and_composite(g, raw_y_hex: str, stock_y_hex: str, out_dir: Path, tag: str) -> dict:
    from PIL import Image
    res: dict[str, object] = {"tag": tag, "graded_y": raw_y_hex, "stock_y": stock_y_hex}
    w, h = 1280, 852
    graded_img = None
    for label, addr_hex in (("graded", raw_y_hex), ("stock", stock_y_hex)):
        if not addr_hex or addr_hex == "0x0":
            continue
        va = dma_to_cpu_va(int(addr_hex, 16))
        if not valid_ram(va, EVF_UV_OFFSET + w * (h // 2)):
            res[f"{label}_err"] = f"invalid_va={hex(va)}"
            continue
        yb = g.read_bytes(va, w * h)
        uvb = g.read_bytes(va + EVF_UV_OFFSET, w * (h // 2))
        img = nv12_to_rgb_image(yb, uvb, w, h)
        out_p = out_dir / f"evf_l0_{label}_{tag}.png"
        img.save(out_p)
        px = img.tobytes()
        step = 16
        cnt = len(range(0, len(px), 3 * step))
        r_sum = sum(px[i] for i in range(0, len(px), 3 * step))
        g_sum = sum(px[i + 1] for i in range(0, len(px), 3 * step))
        b_sum = sum(px[i + 2] for i in range(0, len(px), 3 * step))
        res[label] = {
            "cpu_va": hex(va),
            "png": out_p.name,
            "mean_rgb": [round(r_sum / cnt, 2), round(g_sum / cnt, 2), round(b_sum / cnt, 2)],
        }
        if label == "graded":
            graded_img = img
    if graded_img is not None:
        canvas = Image.new("RGBA", (1280, 960), (0, 0, 0, 255))
        canvas.paste(graded_img.convert("RGBA"), (0, 54))
        t2_p = out_dir / f"plane_{tag}_o4_g1_t2.png"
        t4_p = out_dir / f"plane_{tag}_o4_g1_t4.png"
        if t2_p.exists():
            t2 = Image.open(t2_p).convert("RGBA")
            if t2.size == (1280, 960):
                canvas = Image.alpha_composite(canvas, t2)
        if t4_p.exists():
            t4 = Image.open(t4_p).convert("RGBA")
            t4_scaled = t4.resize((1280, 852), Image.BILINEAR)
            canvas.alpha_composite(t4_scaled, dest=(0, 54))
        comp_p = out_dir / f"evf_wysiwyg_full_{tag}.png"
        canvas.convert("RGB").save(comp_p)
        res["wysiwyg_composite_png"] = comp_p.name
    return res


def get_supported_props(qemu_bin: Path, machine: str = "nikon-z8-lab") -> set[str]:
    out = subprocess.check_output([str(qemu_bin), "-M", f"{machine},help"], text=True, stderr=subprocess.STDOUT)
    return {l.strip().split("=")[0] for l in out.splitlines() if "=" in l}


def main() -> int:
    assert R22_MAIN.exists(), f"Missing {R22_MAIN}"
    assert R22_CARD.exists(), f"Missing {R22_CARD}"
    assert EYE_QEMU.exists(), f"Missing {EYE_QEMU}"

    os.environ["Z8_TOLERATE"] = "15431000:15432000"
    os.environ["FX_ICOUNT_SLEEP"] = "off"
    sys.dont_write_bytecode = True

    for p in (str(ROOT / "tools"), str(DRIVER_DIR), str(R17_SCRIPTS), str(WORK_DIR), str(DRIVER8_DIR)):
        if p in sys.path:
            sys.path.remove(p)
        sys.path.insert(0, p)

    import service_serial8
    print(f"[HP-EVF] service_serial8 loaded from: {service_serial8.__file__}", flush=True)
    assert str(DRIVER8_DIR) in service_serial8.__file__, "Wrong service_serial8!"

    import evf_observer_r22 as obs
    import z8_capture_probe as probe
    import z8_run
    import native_audio_resources
    import pipe_transport
    import virtual_recording_card as vrc
    from PIL import Image

    _orig_pipe_init = pipe_transport.PipeIO.__init__
    pipe_transport.PipeIO.__init__ = lambda self, base, timeout=15: _orig_pipe_init(self, base, timeout=timeout)
    pipe_transport.install()
    native_audio_resources.install(z8_run, DRV / "native-resources", R22_MAIN, STOCK)

    WORK_DIR.mkdir(parents=True, exist_ok=True)
    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    os.environ["TMPDIR"] = str(WORK_DIR)

    supported = get_supported_props(EYE_QEMU, "nikon-z8-lab")
    print(f"[HP-EVF] model4/qemu-system-aarch64-eye supported props: {len(supported)}, eye-peer-model={'eye-peer-model' in supported}", flush=True)

    _orig_load_profile = probe.load_model_profile
    def filtered_load_profile():
        prof = dict(_orig_load_profile())
        prof["properties"] = [p for p in prof["properties"] if p.split("=")[0] in supported]
        return prof
    probe.load_model_profile = filtered_load_profile

    recipe = json.loads((SNAP / "bundle.json").read_text())["recipe"]
    base_names = {s.split("=")[0] for s in filtered_load_profile()["properties"]}
    base_names |= {
        "pcie-link-diagnostic-mask", "pcie-dbi-model", "pcie-ram-dma-input",
        "pcie-image-ram-dma-input", "pcie-intx-model", "sensor-frame-tag-model",
    }
    extra = [
        s for s in recipe["properties"]
        if s.split("=")[0] not in base_names
        and ":" not in s
        and s.split("=")[0] in supported
        and not s.startswith("video-")
        and not s.startswith("wave5-")
    ]
    for opt in ("serial5-audio-config-model=on", "lpcm-host-conversion-model=on",
                "lpcm-ram-aperture-fixture=on", "engine153-alternate-bank-model=on",
                "z8-jpeg-decode=on"):
        if opt.split("=")[0] in supported and opt not in extra and opt.split("=")[0] not in base_names:
            extra.append(opt)
    prof_path = WORK_DIR / "evf_hostpeer_props.json"
    prof_path.write_text(json.dumps({"model": "Nikon Z8", "main_sha256": sha256_file(STOCK), "properties": extra}, indent=2) + "\n")

    def card_create(path, fs="blank"):
        subprocess.run(["cp", "--reflink=auto", "--sparse=always", str(R22_CARD), str(path)], check=True)
        return {"path": str(path), "template": str(R22_CARD), "bytes": Path(path).stat().st_size, "filesystem": "exfat"}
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

    ST = {
        "phase": "wait_lcd_l0",
        "eye_init_done": False,
        "lcd_ready_ticks": 0,
        "menu_wait": 0,
        "evf_ticks": 0,
        "evf_active_ticks": 0,
        "evf_dumped": False,
        "lcd_post_ticks": 0,
        "lcd_post_active_ticks": 0,
        "eye_inputs": [],
        "timeline": [],
        "planes": [],
        "nv12_dumps": [],
        "done": False,
        "stop_reason": None,
    }
    LIVE_CONTACTS: list[dict] = []
    raw_qmp_ref = {"orig": None}

    def schedule_key(stem: str, key_name: str):
        m = re.match(r"step-(\d+)-", stem)
        if not m or not LIVE_CONTACTS:
            return
        idx = int(m.group(1))
        if idx + 1 < len(LIVE_CONTACTS):
            b, e = probe.navigation_contact(key_name)
            LIVE_CONTACTS[idx + 1]["body"] = b
            LIVE_CONTACTS[idx + 1]["expected"] = e
            LIVE_CONTACTS[idx + 1]["gap"] = 300_000_000
            if idx + 2 < len(LIVE_CONTACTS):
                LIVE_CONTACTS[idx + 2]["body"] = probe.key_body()
                LIVE_CONTACTS[idx + 2]["expected"] = probe.expected_keys()
                LIVE_CONTACTS[idx + 2]["gap"] = 800_000_000
            print(f"[HP-EVF] scheduled key='{key_name}' at contact {idx+1}", flush=True)

    def qmp_call(g, name, **kw):
        fn = raw_qmp_ref["orig"] or g.qmp.command
        return fn(name, **kw)

    def set_eye(g, level: int, tag: str, vt: float):
        qmp_call(g, "qom-set", path="/machine", property="eye-gpio-input", value=str(level))
        ST["eye_inputs"].append({"vt": round(vt, 4), "level": level, "tag": tag})
        print(f"[HP-EVF] vt={vt:.2f}s SET eye-gpio-input={level} ({tag})", flush=True)

    def dump_tag(g, ppm_path: Path, tag: str, l0: dict):
        if ppm_path.exists():
            Image.open(ppm_path).save(OUT_DIR / f"scanout_{tag}.png")
        infos, _, _ = dump_planes_for_tag(g, obs, OUT_DIR, tag)
        ST["planes"].extend(infos)
        if tag.startswith("hp_evf") and (l0.get("evf_substituted") or 0) > 0:
            nv = dump_evf_nv12_and_composite(
                g, str(l0.get("last_sub_raw_y", "")), str(l0.get("last_stock_y", "")), OUT_DIR, tag
            )
            ST["nv12_dumps"].append(nv)

    def on_screendump(g, stem: str, ppm_path: Path):
        if ST["done"]:
            return
        clk = json.loads(qmp_call(g, "qom-get", path="/machine", property="runtime-clock-state"))
        vt = clk["virtual_ns"] / 1e9
        eye = json.loads(qmp_call(g, "qom-get", path="/machine", property="eye-gpio-state"))
        e1548 = json.loads(qmp_call(g, "qom-get", path="/machine", property="engine1548-scanout-state"))
        rawp = json.loads(qmp_call(g, "qom-get", path="/machine", property="raw-pipeline-state"))

        snap = snapshot_r22(g, obs)
        snap["vt"] = round(vt, 4)
        snap["stem"] = stem
        snap["phase"] = ST["phase"]
        snap["eye"] = eye
        snap["engine1548"] = {
            "active": e1548.get("active"), "frames": e1548.get("frames"),
            "video_frames": e1548.get("video_frames"), "last_frame_has_video": e1548.get("last_frame_has_video"),
            "unit": e1548.get("unit"), "width": e1548.get("width"), "height": e1548.get("height"),
        }
        snap["raw_frames"] = rawp.get("frames", 0)
        ST["timeline"].append(snap)

        ui = snap.get("ui") or {}
        l0 = snap.get("layer0") or {}
        nc = snap.get("nf_ctrl") or {}

        print(
            f"[HP-EVF] vt={vt:5.2f}s ph={ST['phase']:11s} out={snap['output']}(act={snap['output_active']}) "
            f"pb={snap['panel_bank']} eye={eye.get('level')}(e={eye.get('edges')},a={eye.get('acks')}) "
            f"root={snap['root']['tuple']} ui_att={ui.get('attached')} ui_t={ui.get('target')} "
            f"pres={ui.get('presents')}(f={ui.get('present_fail')},nc={ui.get('not_current')}) "
            f"L0[gr={l0.get('grades')} rt={l0.get('active_route')} lcd={l0.get('lcd_substituted')} "
            f"evf={l0.get('evf_substituted')} evs={l0.get('evf_vsync_seq')} ret={l0.get('cross_route_retires')} "
            f"seen={l0.get('enqueue_seen')}/cp={l0.get('enqueue_copied')}/rej={l0.get('enqueue_rejected_fmt')} "
            f"p30={l0.get('evf_pace_30')} pad={l0.get('evf_pace_pad')} err={l0.get('errors')} raw={rawp.get('frames', 0)}]",
            flush=True,
        )

        if not ST["eye_init_done"] and nc.get("boot_phase") == 2:
            set_eye(g, 1, "baseline_lcd", vt)
            ST["eye_init_done"] = True

        ph = ST["phase"]
        if ph == "wait_lcd_l0":
            base_ready = (
                nc.get("magic_ok") and nc.get("boot_phase") == 2
                and snap["output"] == 1 and snap["panel_bank"] == 0
                and ui.get("attached") == 1 and ui.get("target") == [1, 1, 4]
                and (ui.get("presents") or 0) >= 3
                and l0.get("lut_active")
                and l0.get("surface_bytes") == PHOTO_WORKSPACE_BYTES
                and rawp.get("frames", 0) >= 60
            )
            if base_ready:
                ST["lcd_ready_ticks"] += 1
            if base_ready and ST["lcd_ready_ticks"] >= 2:
                dump_tag(g, ppm_path, "hp_lcd_pre", l0)
                # Open MENU -> switch to EVF -> close MENU to restart Live View stream on EVF at 30fps!
                schedule_key(stem, "menu")
                ST["phase"] = "menu_open_for_evf"
                ST["menu_wait"] = 0
        elif ph == "menu_open_for_evf":
            ST["menu_wait"] += 1
            if ST["menu_wait"] == 3:
                # Switch eye sensor to EVF while menu is open
                set_eye(g, 0, "switch_to_evf", vt)
            elif ST["menu_wait"] >= 5:
                # Close MENU directly into EVF Live View (restarts 30fps RAW->Layer0 burst on EVF!)
                schedule_key(stem, "menu")
                ST["phase"] = "in_evf"
        elif ph == "in_evf":
            ST["evf_ticks"] += 1
            if snap["output"] == 4:
                ST["evf_active_ticks"] += 1
                if ST["evf_active_ticks"] >= 4 and not ST["evf_dumped"] and ((l0.get("evf_substituted") or 0) >= 1 or ST["evf_active_ticks"] >= 5):
                    dump_tag(g, ppm_path, "hp_evf_mid", l0)
                    ST["evf_dumped"] = True
            enough_evf = (
                (ST["evf_active_ticks"] >= 6 and (l0.get("evf_substituted") or 0) >= 2)
                or ST["evf_active_ticks"] >= 10
                or ST["evf_ticks"] >= 16
            )
            if enough_evf:
                dump_tag(g, ppm_path, "hp_evf_late", l0)
                # Open MENU -> return to LCD -> close MENU to restart LCD Live View cleanly
                schedule_key(stem, "menu")
                ST["phase"] = "menu_open_for_lcd"
                ST["menu_wait"] = 0
        elif ph == "menu_open_for_lcd":
            ST["menu_wait"] += 1
            if ST["menu_wait"] == 3:
                set_eye(g, 1, "return_to_lcd", vt)
            elif ST["menu_wait"] >= 5:
                schedule_key(stem, "menu")
                ST["phase"] = "return_lcd"
        elif ph == "return_lcd":
            ST["lcd_post_ticks"] += 1
            if snap["output"] == 1 and snap["panel_bank"] == 0 and ui.get("target") == [1, 1, 4]:
                ST["lcd_post_active_ticks"] += 1
            if ST["lcd_post_active_ticks"] >= 6 or ST["lcd_post_ticks"] >= 14:
                dump_tag(g, ppm_path, "hp_lcd_post", l0)
                ST["done"] = True
                ST["stop_reason"] = "completed"
                (OUT_DIR / "stop.request").write_text("done\n")

    _orig_guest = probe.PreparedGuest
    class EvfHpGuest(_orig_guest):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            at = self.command.index("-icount") + 1
            self.command[at] = self.command[at].replace("sleep=on", "sleep=off")

        def __enter__(self):
            self.command[self.command.index("-kernel") + 1] = str(R22_MAIN.resolve())
            mi = self.command.index("-M") + 1
            parts = self.command[mi].split(",")
            machine = "nikon-z8-lab" if parts[0] == "nikon-z8-bringup" else parts[0]
            kept = [machine]
            dropped = []
            for kv in parts[1:]:
                k = kv.split("=", 1)[0]
                if k in supported:
                    kept.append(kv)
                else:
                    dropped.append(kv)
            if "eye-peer-model=on" not in kept:
                kept.append("eye-peer-model=on")
            self.command[mi] = ",".join(kept)
            print(f"[HP-EVF] launching {machine} with {len(kept)-1} props (dropped {len(dropped)}: {dropped})", flush=True)
            g = super().__enter__()
            orig = g.qmp.command
            raw_qmp_ref["orig"] = orig

            def watchdog():
                dl = time.monotonic() + 360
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

    probe.PreparedGuest = EvfHpGuest
    _orig_peer = probe.CapturePeer
    class _FastPeer(_orig_peer):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            self.trace_points = {}
    probe.CapturePeer = _FastPeer

    def contacts(_args=None):
        nonlocal LIVE_CONTACTS
        rows = [
            dict(label="wake-half", body=probe.shutter_body(True, False),
                 expected=probe.expected_keys(True, False), gap=800_000_000, half=True, full=False),
            dict(label="wake-release", body=probe.shutter_body(False, False),
                 expected=probe.expected_keys(False, False), gap=1_000_000_000, half=False, full=False),
        ]
        for i in range(65):
            rows.append(dict(
                label=f"tick-{i:03d}",
                body=probe.key_body(),
                expected=probe.expected_keys(),
                gap=800_000_000,
                half=False,
                full=False,
            ))
        LIVE_CONTACTS = rows
        return rows, len(rows)

    probe.contact_sequence = contacts
    probe.audio_contact_ready = lambda peer, label: (True, peer.now())

    run_args = SimpleNamespace(
        firmware=STOCK, qemu=EYE_QEMU, raw=RAW_INPUT,
        output=OUT_DIR, seconds=330, settle=1, half_seconds=2,
        capture_properties=prof_path,
        card=True, nvme_trace=False, gpio=True, rtc_status=True, tagged_input=True,
        capture_selector=True, capture_timing_input=True, hsfc_processing_input=False,
        menu_actions="", menu_only=True, wait_liveview=False,
        navigation_press_ms=280, navigation_release_ms=400,
        capture_pixels=False, wait_capture_work=False,
        skip_cseq_repeat=True, native_writer_observer=False,
    )

    t0 = time.monotonic()
    run_err = None
    try:
        probe.run(run_args)
    except Exception as exc:
        if not ST["done"]:
            run_err = repr(exc)
            print(f"[HP-EVF] probe.run exception: {run_err}", flush=True)
    wall_s = time.monotonic() - t0

    stderr_p = OUT_DIR / "stderr.log"
    if not stderr_p.exists():
        stderr_p = OUT_DIR / "qemu.stderr"
    stderr_txt = stderr_p.read_text(errors="replace") if stderr_p.exists() else ""
    z8_unk = len(re.findall(r"Z8_UNKNOWN", stderr_txt))
    z9_unk = len(re.findall(r"Z9_UNKNOWN", stderr_txt))
    panics = len(re.findall(r"PANIC|FATAL|Assertion failed|Segmentation fault", stderr_txt))
    tolerated = [l for l in stderr_txt.splitlines() if "Z8_TOLERATED" in l]
    eye_peer_logs = [l for l in stderr_txt.splitlines() if "Z8_EYE_PEER" in l]
    eye_input_logs = [l for l in stderr_txt.splitlines() if "Z8_EYE_INPUT" in l]

    tl = ST["timeline"]
    lcd_pre = [r for r in tl if r["phase"] == "wait_lcd_l0" and r["output"] == 1 and (r.get("ui") or {}).get("attached") == 1]
    evf_rows = [r for r in tl if r["output"] == 4]
    evf_att = [r for r in evf_rows if (r.get("ui") or {}).get("attached") == 1 and (r.get("ui") or {}).get("target") == [1, 4, 4]]
    lcd_post = [r for r in tl if r["phase"] == "return_lcd" and r["output"] == 1 and (r.get("ui") or {}).get("target") == [1, 1, 4]]

    last_row = tl[-1] if tl else {}
    last_l0 = last_row.get("layer0") or {}
    last_ui = last_row.get("ui") or {}
    last_ed = last_ui.get("evf_diag") or {}
    last_eye = last_row.get("eye") or {}

    l0_lcd_pre_sub = max(((r.get("layer0") or {}).get("lcd_substituted") or 0) for r in lcd_pre) if lcd_pre else 0
    l0_evf_sub_max = max(((r.get("layer0") or {}).get("evf_substituted") or 0) for r in evf_rows) if evf_rows else 0
    l0_evf_vsync_max = max(((r.get("layer0") or {}).get("evf_vsync_seq") or 0) for r in evf_rows) if evf_rows else 0
    l0_lcd_post_sub = max(((r.get("layer0") or {}).get("lcd_substituted") or 0) for r in lcd_post) if lcd_post else 0
    l0_cross_retires = last_l0.get("cross_route_retires") or 0

    pf_pre = max(((r.get("ui") or {}).get("present_fail") or 0) for r in lcd_pre) if lcd_pre else 0
    pf_evf = max(((r.get("ui") or {}).get("present_fail") or 0) for r in evf_att) if evf_att else pf_pre
    pf_post = max(((r.get("ui") or {}).get("present_fail") or 0) for r in lcd_post) if lcd_post else pf_evf
    stock_err_any = any(r.get("stock_error_nz") for r in tl)

    checks = {
        "r22_hostpeer_liveview_l0_lcd_pre": {
            "ok": bool(lcd_pre and l0_lcd_pre_sub >= 2 and (lcd_pre[-1].get("layer0") or {}).get("grades", 0) >= 4),
            "samples": len(lcd_pre),
            "l0_lcd_substituted_pre": l0_lcd_pre_sub,
            "l0_grades_pre": (lcd_pre[-1].get("layer0") or {}).get("grades") if lcd_pre else 0,
        },
        "hostpeer_eye_gpio_switch_to_evf": {
            "ok": bool(len(evf_rows) >= 4 and (last_eye.get("edges") or 0) >= 1 and (last_eye.get("acks") or 0) >= 1),
            "evf_rows": len(evf_rows),
            "final_eye": last_eye,
            "eye_peer_writes": len([l for l in eye_peer_logs if "Z8_EYE_PEER " in l]),
        },
        "hostpeer_evf_live_badge_rebind_1_4_4": {
            "ok": bool(evf_att and pf_evf == pf_pre and all((r["ui"]["error"] == 0) for r in evf_att)),
            "evf_attached_rows": len(evf_att),
            "presents_range": [evf_att[0]["ui"]["presents"], evf_att[-1]["ui"]["presents"]] if evf_att else [],
            "present_fail_pre_vs_evf": [pf_pre, pf_evf],
            "evf_diag_draws": last_ed.get("draws"),
            "evf_diag_result": last_ed.get("result"),
            "evf_diag_submits": last_ed.get("submits"),
        },
        "hostpeer_evf_layer0_wysiwyg_active": {
            "ok": bool(l0_evf_sub_max >= 1 and l0_evf_vsync_max >= 1 and (last_l0.get("errors") or 0) == 0),
            "evf_substituted_max": l0_evf_sub_max,
            "evf_vsync_seq_max": l0_evf_vsync_max,
            "evf_active_routes_seen": sorted({(r.get("layer0") or {}).get("active_route") for r in evf_rows}),
            "evf_panel_banks_seen": sorted({r.get("panel_bank") for r in evf_rows}),
            "evf_gui_lv_sample": evf_rows[-1].get("gui_lv") if evf_rows else None,
            "evf_pace_30_seen": sorted({(r.get("layer0") or {}).get("evf_pace_30") for r in evf_rows}),
            "evf_is_120hz_seen": sorted({(r.get("layer0") or {}).get("evf_is_120hz") for r in evf_rows}),
            "evf_pace_pad_seen": sorted({(r.get("layer0") or {}).get("evf_pace_pad") for r in evf_rows}),
            "evf_ema_frame_us_last": (evf_rows[-1].get("layer0") or {}).get("evf_ema_frame_us") if evf_rows else None,
            "l0_errors": last_l0.get("errors"),
            "nv12_dumps": ST["nv12_dumps"],
        },
        "hostpeer_return_evf_to_lcd_clean": {
            "ok": bool(lcd_post and l0_lcd_post_sub > l0_lcd_pre_sub and pf_post == pf_pre),
            "lcd_post_rows": len(lcd_post),
            "l0_lcd_substituted_pre_vs_post": [l0_lcd_pre_sub, l0_lcd_post_sub],
            "cross_route_retires": l0_cross_retires,
            "present_fail_post": pf_post,
            "not_current_final": last_ui.get("not_current"),
            "target_lost_final": last_ui.get("target_lost"),
        },
        "zero_unknown_zero_panics_zero_stock_errors": {
            "ok": bool(z8_unk == 0 and z9_unk == 0 and panics == 0 and not stock_err_any and run_err is None),
            "z8_unknown": z8_unk,
            "z9_unknown": z9_unk,
            "panics": panics,
            "stock_error_nz": stock_err_any,
            "tolerated_count": len(tolerated),
            "run_err": run_err,
        },
    }

    report = {
        "schema": "v71r7r22-nofenestra.evf-hostpeer-layer0-e2e/v1",
        "main_sha256": sha256_file(R22_MAIN),
        "build_id": last_row.get("build_id"),
        "qemu_binary": str(EYE_QEMU),
        "machine_mode": "nikon-z8-lab (host-peer)",
        "physical_camera_verified": False,
        "wall_seconds": round(wall_s, 2),
        "virtual_seconds_final": last_row.get("vt"),
        "passed": all(v["ok"] for v in checks.values()),
        "checks_passed": sum(1 for v in checks.values() if v["ok"]),
        "checks_total": len(checks),
        "checks": checks,
        "eye_inputs": ST["eye_inputs"],
        "planes": ST["planes"],
        "nv12_dumps": ST["nv12_dumps"],
        "last_layer0": last_l0,
        "last_evf_diag": last_ed,
        "pngs": sorted(p.name for p in OUT_DIR.glob("*.png")),
        "tolerated_samples": tolerated[:10],
        "eye_input_logs": eye_input_logs,
        "timeline_compact": [
            {
                "vt": r["vt"], "phase": r["phase"], "out": r["output"], "pb": r["panel_bank"],
                "eye": [r["eye"].get("level"), r["eye"].get("edges"), r["eye"].get("acks")],
                "root": r["root"]["tuple"],
                "ui_t": (r.get("ui") or {}).get("target"),
                "pres": (r.get("ui") or {}).get("presents"),
                "pf": (r.get("ui") or {}).get("present_fail"),
                "l0_gr": (r.get("layer0") or {}).get("grades"),
                "l0_rt": (r.get("layer0") or {}).get("active_route"),
                "l0_lcd": (r.get("layer0") or {}).get("lcd_substituted"),
                "l0_evf": (r.get("layer0") or {}).get("evf_substituted"),
                "l0_evs": (r.get("layer0") or {}).get("evf_vsync_seq"),
                "l0_ret": (r.get("layer0") or {}).get("cross_route_retires"),
                "l0_p30": (r.get("layer0") or {}).get("evf_pace_30"),
                "l0_pad": (r.get("layer0") or {}).get("evf_pace_pad"),
                "gui_lv": r.get("gui_lv"),
                "raw": r.get("raw_frames"),
            }
            for r in tl
        ],
    }
    REPORT_JSON.write_text(json.dumps(report, indent=2) + "\n")
    print(f"[HP-EVF] DONE wall={wall_s:.1f}s passed={report['passed']} ({report['checks_passed']}/{report['checks_total']})", flush=True)
    for k, v in checks.items():
        print(f"  [{'PASS' if v['ok'] else 'FAIL'}] {k}", flush=True)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
