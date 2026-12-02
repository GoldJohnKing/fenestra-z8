"""Read-only Zero-Fenestra r22 EVF Observer + Authentic Eye-Sensor GPIO Input Schedule.

No guest RAM writes or CPU-register redirection. All display transitions occur
strictly through authentic QMP `eye-gpio-input` (GPIO44 / bank3 bit13 / GIC INTID 68)
and `eye-peer-model=on` (I2C ch3 addr 0x38).
"""
from __future__ import annotations

import json
import struct
from pathlib import Path

from PIL import Image

Z8_NF_REGISTRY_VA = 0xA1171B080
Z8_NF_CTRL_VA = 0xA1171B090
Z8_NF_CTRL_MAGIC = 0x31464E5A
V71R7_ANCHOR_VA = 0xA11640000
V71R7_ANCHOR_MAGIC = 0x56373137
V71R7_LAYER0_MAGIC = 0x4C305637
V71R7_LUT_MAGIC = 0x4C555437

# Verified r22 UiState offsets (live_ui_metadata / icon32_metadata / payload.elf)
UI_MAGIC = 0x4C50554B
UI_SIZE = 0x9630
DS = 0x2F28
EVF_DIAG_OFF = 0x9458
EVF_SAMPLES_OFF = 0x9478
EVF_SAMPLE_STRIDE = 0x68

INPUT_AT = [
    (2.0, "1", "boot_lcd"),
    (12.0, "0", "switch_to_evf"),
    (22.0, "1", "return_to_lcd"),
]
PLANE_DUMP_WINDOWS = [
    ("lcd_pre", 9.5, 11.5),
    ("evf_mid", 16.5, 18.5),
    ("evf_late", 19.5, 21.5),
    ("lcd_post", 26.5, 29.0),
]

_last_vt = -10.0
_inputs_sent = 0
_dumped_tags: set[str] = set()


def _valid(a: int, n: int = 1) -> bool:
    return (a & 7) == 0 and 0xA00000000 <= a <= 0xA40000000 - n


def _rgba_to_png(raw: bytes, width: int, height: int, out_png: Path) -> dict:
    img = Image.frombytes("RGBA", (width, height), raw)
    img.save(out_png)
    # Compute nonzero-alpha pixel count & bounding box
    alpha = img.getchannel("A")
    bbox = alpha.getbbox()
    nz = sum(1 for v in alpha.getdata() if v != 0)
    return {"png": out_png.name, "width": width, "height": height, "nonzero_alpha_px": nz, "alpha_bbox": list(bbox) if bbox else None}


def _composite_evf_png(hud_raw: bytes, badge_raw: bytes, out_png: Path) -> str:
    """Composite EVF 1280x960 HUD (o4-g1-t2) + 720x480 LIVE badge (o4-g1-t4)
    using Nikon C3.11 native compositor transform (destination [0, 54, 1280, 906])."""
    base = Image.new("RGBA", (1280, 960), (16, 18, 22, 255))
    hud = Image.frombytes("RGBA", (1280, 960), hud_raw)
    badge = Image.frombytes("RGBA", (720, 480), badge_raw)
    badge_scaled = badge.resize((1280, 852), Image.Resampling.BILINEAR)
    base.alpha_composite(hud, (0, 0))
    base.alpha_composite(badge_scaled, (0, 54))
    base.convert("RGB").save(out_png)
    return out_png.name


def _decode_evf_diag(raw: bytes) -> dict:
    nxt, draws, res_w, submits, published, used, drained = struct.unpack_from("<Q6I", raw, EVF_DIAG_OFF)
    samples = []
    n_dec = min(used, 4)
    for i in range(n_dec):
        off = EVF_SAMPLES_OFF + i * EVF_SAMPLE_STRIDE
        ts_us = struct.unpack_from("<Q", raw, off)[0]
        w = list(struct.unpack_from("<24I", raw, off + 8))
        samples.append(
            {
                "index": i,
                "timestamp_us": ts_us,
                "output": w[0],
                "live_status": w[1],
                "flags": w[2],
                "attached": w[2] & 1,
                "global_overlay": (w[2] >> 1) & 1,
                "desc_enabled": (w[2] >> 8) & 0xFF,
                "view_id": w[5] & 0xFFFF,
                "view_state": w[5] >> 16,
                "surface": hex(w[6] | (w[7] << 32)),
                "root_id": w[8],
                "root_tuple": [w[9], w[10], w[11]],
                "desc_backing": hex(w[12] | (w[13] << 32)),
                "desc_wh": [w[14] & 0xFFFF, w[14] >> 16],
                "draws": w[15],
                "result": w[16],
                "submits": w[17],
                "callbacks": w[18],
                "error": w[19],
                "display_status": w[20],
                "presents": w[21],
                "present_fail": w[22],
                "not_current": w[23] & 0xFFFF,
                "target_lost": w[23] >> 16,
            }
        )
    return {
        "next_tick": nxt,
        "draws": draws,
        "result": res_w,
        "submits": submits,
        "published": published,
        "published_final": bool(published & 0x80000000),
        "published_count": published & 7,
        "used": used,
        "drained": drained,
        "samples": samples,
    }


def sample(g, ns: int) -> dict:
    global _last_vt, _inputs_sent
    vt = ns / 1e9

    if _inputs_sent < len(INPUT_AT) and vt >= INPUT_AT[_inputs_sent][0]:
        when, level, tag = INPUT_AT[_inputs_sent]
        g.qmp.command("qom-set", path="/machine", property="eye-gpio-input", value=level)
        g.data.setdefault("eye_inputs", []).append(
            {"requested_at": when, "actual_at": vt, "level": int(level), "tag": tag}
        )
        print(f"[EVF_OBS vt={vt:6.2f}] QMP eye-gpio-input={level} ({tag})", flush=True)
        _inputs_sent += 1

    if vt < _last_vt + 1.0:
        return {"skipped": True}
    _last_vt = vt

    rd = lambda a, n: int.from_bytes(g.read_bytes(a, n), "little")

    def fields(a: int, n: int):
        q = g.read_bytes(a, n)
        return q, (lambda o, w=4: int.from_bytes(q[o : o + w], "little"))

    result: dict[str, object] = {
        "vt": round(vt, 4),
        "eye": json.loads(g.qmp.command("qom-get", path="/machine", property="eye-gpio-state")),
    }
    try:
        result["build_id"] = hex(rd(0x401FE060, 4))
        err_hist = g.read_bytes(0xA03E04F44, 0xA0)
        result["stock_error_nz"] = any(b != 0 for b in err_hist)

        # Output / panel / view registers
        evf_flag = rd(0xA03229EB0, 1)
        result["evf_flag_0xa03229eb0"] = evf_flag
        result["output"] = 4 if evf_flag else 1
        result["output_active"] = rd(0xA032C55FC, 4)
        result["panel_bank_0xa02810470"] = rd(0xA02810470, 4)
        glv = g.read_bytes(0xA03229BC8, 16)
        canvas = struct.unpack_from("<I", glv, 4)[0]
        bounds = list(struct.unpack_from("<4H", glv, 8))
        result["gui_lv"] = {"canvas_w": canvas & 0xFFFF, "canvas_h": canvas >> 16, "bounds": bounds}
        result["disp"] = {
            "status": rd(0xA02E70C98, 4),
            "state": rd(0xA02E70C98 + 0xC60, 4),
            "layer0_enabled": rd(0xA02E70C98 + 0x248, 4),
            "update_enabled": rd(0xA02E70C98 + 0x2EF, 1),
        }

        native_view = rd(0xA032280C8, 8)
        result["view"] = hex(native_view)
        if _valid(native_view, 0x118):
            _, v = fields(native_view, 0x118)
            result["view_id_state"] = [v(0x54), v(0xD0)]

        # Reserved foreground root 4 @ 0xA0322A340
        root_va = 0xA03229EE0 + 4 * 0x118
        q, r = fields(root_va, 0x118)
        result["root"] = {
            "address": hex(root_va),
            "id": r(0),
            "bounds": list(struct.unpack_from("<4h", q, 0x10)),
            "tuple": [r(0x108), r(0x10C), r(0x110)],
            "children": r(0xD8),
            "callback": hex(r(0x48, 8)),
            "ext_callback": hex(r(0xB0, 8)),
        }
        group, output, target = result["root"]["tuple"]
        if group == 1 and output in (1, 2, 4) and target <= 4:
            desc_va = 0xA02F35F98 + (0 if output == 1 else 1 if output == 2 else 2) * 0x1938 + 0xB0 + target * 0x208
            z, d = fields(desc_va, 0x208)
            result["descriptor"] = {
                "address": hex(desc_va),
                "width": d(8, 2),
                "height": d(10, 2),
                "backing": hex(d(0x28, 8)),
                "format": d(0x3C),
                "enabled": d(0x4C, 1),
                "rect": list(struct.unpack_from("<4H", z, 0x1F4)),
            }

        # Zero-Fenestra ControlState @ 0xA1171B090
        cb = g.read_bytes(Z8_NF_CTRL_VA, 112)
        cvals = struct.unpack_from("<20IQQI", cb, 0)
        result["nf_ctrl"] = {
            "magic_ok": cvals[0] == Z8_NF_CTRL_MAGIC,
            "boot_phase": cvals[1],
            "safe_bypass": cvals[2],
            "bypass_reason": cvals[3],
            "enabled_mask": cvals[4],
            "active_drive": cvals[5],
            "c64_limit": cvals[7],
            "portrait_on": cvals[12],
            "boot_cfg_loaded": cvals[19],
        }

        # Zero-Fenestra FxRegistry @ 0xA1171B080 -> UiState (r22 exact offsets)
        fxreg = rd(Z8_NF_REGISTRY_VA, 8)
        if _valid(fxreg, 64) and rd(fxreg, 4) == 0x47525846:
            ui_va = rd(fxreg + 8, 8)
            if _valid(ui_va, UI_SIZE):
                raw, u = fields(ui_va, UI_SIZE)
                if u(0) == UI_MAGIC:
                    eng_va = u(8, 8)
                    rt_req = None
                    if _valid(eng_va, 0x700) and rd(eng_va, 4) == 0x4C415231:
                        rt_req = rd(eng_va + 0x6C0, 4) & 1
                    result["ui"] = {
                        "address": hex(ui_va),
                        "magic": hex(u(0)),
                        "loaded": u(0x20),
                        "display_status": u(0x28),
                        "engine": hex(eng_va),
                        "rt_requested": rt_req,
                        "surface": hex(u(DS + 0xC8, 8)),
                        "width": u(DS + 0xD8),
                        "height": u(DS + 0xDC),
                        "attached": u(DS + 0xE0),
                        "frames": u(DS + 0xE4),
                        "callbacks": u(DS + 0xE8),
                        "error": u(DS + 0xF0),
                        "application": hex(u(DS + 0x1780, 8)),
                        "global_overlay": u(DS + 0x1788),
                        "viewport": list(struct.unpack_from("<4H", raw, DS + 0x1790)),
                        "target": [u(DS + 0x17A8 + i * 4) for i in range(3)],
                        "gate": u(0x46E0, 8),
                        "presents": u(0x4818),
                        "refreshes": u(0x481C),
                        "present_fail": u(0x4820),
                        "not_current": u(0x4824),
                        "icon_retry": u(0x93F4),
                        "icon_pose": u(0x93F8),
                        "icon_blocked": u(0x9410),
                        "icon_backing": hex(u(0x9418, 8)),
                        "target_lost": u(0x9440),
                        "evf_diag": _decode_evf_diag(raw),
                    }

        # V71.7 Anchor @ 0xA11640000 -> Layer0Ctx (EVF pacing + substitution metrics)
        anc_b = g.read_bytes(V71R7_ANCHOR_VA, 64)
        magic, flags, lut_ptr, l0_ptr, _, _, _ = struct.unpack_from("<IIQQQII", anc_b, 0)
        if magic == V71R7_ANCHOR_MAGIC:
            l0_info: dict[str, object] = {"anchor_flags": hex(flags), "lut_active": bool(flags & 4)}
            if _valid(l0_ptr, 11512):
                l0_head = g.read_bytes(l0_ptr, 432)
                if struct.unpack_from("<I", l0_head, 0)[0] == V71R7_LAYER0_MAGIC:
                    m_off = 8
                    l0_tail = g.read_bytes(l0_ptr + 11424, 88)
                    ema_us, slow_s, fast_s, pace30, pace_pad, pace_tkt, pace_res = struct.unpack_from("<IBBBBII", l0_tail, 0)
                    pace_skips, pace_sw = struct.unpack_from("<II", l0_tail, 48)
                    live_indep, indep_skips = struct.unpack_from("<BH", l0_tail, 81)
                    l0_info.update(
                        {
                            "disp_calls": struct.unpack_from("<I", l0_head, m_off + 16)[0],
                            "disp_substituted": struct.unpack_from("<I", l0_head, m_off + 20)[0],
                            "vsync_ticks": struct.unpack_from("<I", l0_head, m_off + 36)[0],
                            "grades": struct.unpack_from("<I", l0_head, m_off + 72)[0],
                            "online": struct.unpack_from("<I", l0_head, m_off + 132)[0],
                            "enabled": struct.unpack_from("<I", l0_head, m_off + 136)[0],
                            "mode_ok": struct.unpack_from("<I", l0_head, m_off + 144)[0],
                            "surface_bytes": struct.unpack_from("<I", l0_head, m_off + 164)[0],
                            "vsync_seq": struct.unpack_from("<Q", l0_head, m_off + 240)[0],
                            "active_route": struct.unpack_from("<I", l0_head, m_off + 272)[0],
                            "lcd_substituted": struct.unpack_from("<I", l0_head, m_off + 276)[0],
                            "evf_substituted": struct.unpack_from("<I", l0_head, m_off + 280)[0],
                            "evf_vsync_seq": struct.unpack_from("<Q", l0_head, m_off + 304)[0],
                            "cross_route_retires": struct.unpack_from("<I", l0_head, m_off + 340)[0],
                            "evf_ema_frame_us": ema_us,
                            "evf_pace_30": pace30,
                            "evf_is_120hz": bool(pace_pad & 0x80),
                            "evf_pace_pad": pace_pad,
                            "evf_pace_skips": pace_skips,
                            "evf_pace_switches": pace_sw,
                            "evf_live_indep": live_indep,
                            "evf_indep_skips": indep_skips,
                        }
                    )
            result["layer0"] = l0_info

        # Dump backing surfaces + screendump PNGs at target windows
        planes_out = []
        for tag, lo, hi in PLANE_DUMP_WINDOWS:
            if tag not in _dumped_tags and lo <= vt < hi:
                _dumped_tags.add(tag)
                ppm = g.out / f"scanout_{tag}.ppm"
                g.qmp.command("screendump", filename=str(ppm))
                if ppm.exists() and ppm.stat().st_size > 100:
                    sc_png = g.out / f"scanout_{tag}.png"
                    Image.open(ppm).save(sc_png)
                    result["scanout_png"] = sc_png.name

                hud4_raw = None
                badge4_raw = None
                for out_id, idx in [(1, 0), (4, 2)]:
                    base = 0xA02F35F98 + idx * 0x1938
                    tbl = g.read_bytes(base, 0x1938)
                    for grp, goff in [(1, 0xB0)]:
                        for tgt in (2, 4):
                            off = goff + tgt * 0x208
                            ww, hh = struct.unpack_from("<2H", tbl, off + 8)
                            ptr = int.from_bytes(tbl[off + 0x28 : off + 0x30], "little")
                            fmt = int.from_bytes(tbl[off + 0x3C : off + 0x40], "little")
                            en = tbl[off + 0x4C]
                            row = {
                                "tag": tag,
                                "output": out_id,
                                "group": grp,
                                "target": tgt,
                                "width": ww,
                                "height": hh,
                                "backing": hex(ptr),
                                "format": fmt,
                                "enabled": en,
                            }
                            if fmt == 0 and 0 < ww <= 2048 and 0 < hh <= 1536 and _valid(ptr, ww * hh * 4):
                                rgba = g.read_bytes(ptr, ww * hh * 4)
                                png_path = g.out / f"plane_{tag}_o{out_id}_g{grp}_t{tgt}.png"
                                row.update(_rgba_to_png(rgba, ww, hh, png_path))
                                if out_id == 4 and tgt == 2 and (ww, hh) == (1280, 960):
                                    hud4_raw = rgba
                                if out_id == 4 and tgt == 4 and (ww, hh) == (720, 480):
                                    badge4_raw = rgba
                            planes_out.append(row)
                if hud4_raw and badge4_raw:
                    comp_name = _composite_evf_png(hud4_raw, badge4_raw, g.out / f"evf_composite_{tag}.png")
                    result["evf_composite_png"] = comp_name
                print(
                    f"[EVF_OBS vt={vt:6.2f}] DUMP[{tag}] out={result['output']} root={result['root']['tuple']} "
                    f"planes={len(planes_out)}",
                    flush=True,
                )
        result["planes"] = planes_out

        ui_s = result.get("ui") or {}
        ed_s = (ui_s.get("evf_diag") or {}) if isinstance(ui_s, dict) else {}
        l0_s = result.get("layer0") or {}
        print(
            f"[EVF_OBS vt={vt:6.2f}] out={result['output']} act={result['output_active']} "
            f"pb={result['panel_bank_0xa02810470']} eye={result['eye']['level']}/e{result['eye']['edges']}/a{result['eye']['acks']} "
            f"root={result['root']['tuple']} ui_att={ui_s.get('attached')} ui_t={ui_s.get('target')} "
            f"pres={ui_s.get('presents')} pf={ui_s.get('present_fail')} nc={ui_s.get('not_current')} "
            f"tl={ui_s.get('target_lost')} err={ui_s.get('error')} "
            f"diag(d={ed_s.get('draws')},r={ed_s.get('result')},s={ed_s.get('submits')},u={ed_s.get('used')}) "
            f"l0(gr={l0_s.get('grades')},lcd={l0_s.get('lcd_substituted')},evf={l0_s.get('evf_substituted')},ev_vs={l0_s.get('evf_vsync_seq')})",
            flush=True,
        )
    except Exception as exc:
        result["observation_error"] = repr(exc)
        print(f"[EVF_OBS vt={vt:6.2f}] ERR: {exc!r}", flush=True)

    with (g.out / "eye-ui.jsonl").open("a") as f:
        f.write(json.dumps(result) + "\n")
    return result
