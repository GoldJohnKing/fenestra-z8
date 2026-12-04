#!/usr/bin/env python3
"""Stage 1 (Zero-Fenestra) — Compile & link unified 58-unit pure-EL1 payload:
  - 21 src-fix37 scalar units (Zero-Fenestra decoupled Live Photo / HangFix / UI)
  - 15 FilmSim EL1 units (13 scalar + 2 selective-NEON kernels, Zero-Fenestra decoupled)
  -  1 NEON scaler unit (filmsim_19-live_scale_neon.c.o)
  - 12 Bank 1 lut_core + lut_preview units (10 scalar + 2 NEON)
  -  5 Bank 2 lut_menu scalar units (Photo Shooting Menu Row 47 -> Page 0x5D6)
  -  4 NEW .ext_menu scalar units (Setup Menu Row 0 -> Page 0x5D5, ext_cfg, slotcard)

Links STRICTLY against Stage 0 exported symbols + stock ROM addresses (ZERO Fenestra
seed-manifest.json, ZERO patch_menu_context, ZERO 0x403db694 hook), verifies 0 FP /
0 non-kernel SIMD / 0 Q-spills / 0 Split LL/SC / 0 writable sections / 0 unexplained
bytes, and patches stage0-base.main -> stage1.main.
"""
from __future__ import annotations

import base64
import gzip
import hashlib
import io
import json
import subprocess
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
V71 = HERE.parent
SRC_FIX37 = V71 / 'work/src-fix37'
NEON_SCALE = V71 / 'work/neon_scale'
FILMSIM = V71 / 'work/filmsim'
LUT_CORE = V71 / 'work/lut_core'
LUT_PREVIEW = V71 / 'work/lut_preview'
LUT_MENU = V71 / 'work/lut_menu'
EXT_MENU = V71 / 'work/ext_menu'
NF_PTP = V71 / 'work/nf_ptp'
NF_INC = V71 / 'work/include'
FENESTRA_INC = Path('/Users/ycx/Nikon/fenestra-z8/include')
FINAL = V71 / 'final'

REMOTE_STAGE0_MAIN = '/home/ycx/fxfix/onemov/v71r7-nofenestra/stage0/out/stage0-base.main'
REMOTE_STAGE0_JSON = '/home/ycx/fxfix/onemov/v71r7-nofenestra/stage0/out/stage0-base.json'
REMOTE_ROOT = '/home/ycx/fxfix/onemov/v71r7-nofenestra/stage1'


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def pack_stage1_inputs() -> tuple[bytes, dict[str, str]]:
    files: dict[str, str] = {}
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w:gz') as tf:
        def add_tree(root: Path, prefix: str):
            for p in sorted(root.rglob('*')):
                if not p.is_file():
                    continue
                if any(part in ('__pycache__', 'build', 'out', 'objects') for part in p.relative_to(root).parts):
                    continue
                if p.name.startswith(('._', 'test_', 'run_')) or p.suffix in ('.o', '.log', '.orig'):
                    continue
                rel = prefix + '/' + str(p.relative_to(root))
                files[rel] = sha(p.read_bytes())
                tf.add(p, arcname=rel, recursive=False)

        add_tree(SRC_FIX37, 'src-fix37')
        add_tree(NEON_SCALE, 'neon_scale')
        add_tree(FILMSIM / 'src', 'filmsim/src')
        add_tree(LUT_CORE, 'lut_core')
        add_tree(LUT_PREVIEW, 'lut_preview')
        add_tree(LUT_MENU, 'lut_menu')
        add_tree(EXT_MENU, 'ext_menu')
        add_tree(NF_PTP, 'nf_ptp')
        add_tree(NF_INC, 'include')
        for fname in ('build_filmsim_objs.sh', 'filmsim_section.ld.inc', 'patch_photo_v69.py'):
            p = FILMSIM / fname
            rel = 'filmsim/' + fname
            files[rel] = sha(p.read_bytes())
            tf.add(p, arcname=rel, recursive=False)
        for p in sorted(FENESTRA_INC.rglob('*.h')):
            rel = 'fenestra-include/' + str(p.relative_to(FENESTRA_INC))
            files[rel] = sha(p.read_bytes())
            tf.add(p, arcname=rel, recursive=False)
        for fname in ('patch_review_call.py', 'patch_shutter_calls.py', 'callsite-guards-r5.json'):
            p = HERE / fname
            rel = 'hooks/' + fname
            files[rel] = sha(p.read_bytes())
            tf.add(p, arcname=rel, recursive=False)
    return buf.getvalue(), files


def main() -> None:
    stage0_meta = json.loads((FINAL / 'stage0-base.json').read_text())
    stage0_sha = stage0_meta['sha256']
    assert stage0_meta.get('fenestra_core_removed') is True, 'Stage 0 is NOT Zero-Fenestra!'
    assert stage0_meta.get('fenestra_hooks_restored_count') == 37
    assert sha((FINAL / 'stage0-base.main').read_bytes()) == stage0_sha

    raw_tar, files = pack_stage1_inputs()
    b64_tar = base64.b64encode(raw_tar).decode('ascii')

    remote_script = f'''set -euo pipefail
ROOT={REMOTE_ROOT!r}
STAGE0_DST={REMOTE_STAGE0_MAIN!r}
STAGE0_JSON={REMOTE_STAGE0_JSON!r}
test -f "$STAGE0_DST"
test -f "$STAGE0_JSON"
python3 -c "import hashlib, pathlib; s=hashlib.sha256(pathlib.Path('$STAGE0_DST').read_bytes()).hexdigest(); assert s == '{stage0_sha}', (s, '{stage0_sha}'); print('Verified WSL Stage 0 SHA-256:', s)"

rm -rf "$ROOT"
mkdir -p "$ROOT/source" "$ROOT/out/objects"

python3 - <<'PY'
import base64, hashlib, io, json, tarfile
from pathlib import Path
root = Path({REMOTE_ROOT!r})
src = root / 'source'
data = base64.b64decode({b64_tar!r})
with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as tf:
    for m in tf.getmembers():
        assert not m.name.startswith('/') and '..' not in Path(m.name).parts and m.isfile()
    tf.extractall(src)
expected = json.loads({json.dumps(files)!r})
for rel, h in expected.items():
    got = hashlib.sha256((src / rel).read_bytes()).hexdigest()
    assert got == h, f"Upload hash mismatch: {{rel}} {{got}} != {{h}}"
print(f"Verified {{len(expected)}} uploaded Stage 1 Zero-Fenestra files", flush=True)
PY

chmod +x "$ROOT/source/filmsim/build_filmsim_objs.sh"

# 1. Build 15 FilmSim EL1 objects (13 scalar + 2 selective-NEON)
FILMSIM_SRC="$ROOT/source/filmsim/src" \
SRC_FIX37_DIR="$ROOT/source/src-fix37" \
LUT_CORE_DIR="$ROOT/source/lut_core" \
LUT_PREVIEW_DIR="$ROOT/source/lut_preview" \
LUT_MENU_DIR="$ROOT/source/lut_menu" \
NF_INC_DIR="$ROOT/source/include" \
FENESTRA_INC_DIR="$ROOT/source/fenestra-include" \
OUT_DIR="$ROOT/out/objects" \
CC=clang-21 \
  "$ROOT/source/filmsim/build_filmsim_objs.sh"

# 2. Build 19th .filmsim object: NEON Direct NV12 / I420 Scaler
cp -f "$ROOT/source/neon_scale/live_scale_neon.h" "$ROOT/source/src-fix37/capture/live_scale_neon.h"
clang-21 --target=aarch64-none-elf -O2 -std=c11 \
  -ffreestanding -fno-builtin -fno-stack-protector \
  -fno-unwind-tables -fno-asynchronous-unwind-tables \
  -ffunction-sections -fdata-sections -mstrict-align -mno-outline-atomics \
  -Wall -Wextra -Werror \
  -I"$ROOT/source/neon_scale" \
  -I"$ROOT/source/src-fix37/capture" \
  -c "$ROOT/source/neon_scale/live_scale_neon.c" \
  -o "$ROOT/out/objects/filmsim_19-live_scale_neon.c.o"
echo "Built filmsim_19-live_scale_neon.c.o cleanly (selective-NEON -O2)"

# 3. Compile remaining 42 objects, link unified 58-unit Zero-Fenestra ELF, audit & patch
/home/ycx/.local/share/nikon-z8-qemu/venv/bin/python -B - <<'PY'
import hashlib, json, re, shutil, struct, subprocess, sys
from pathlib import Path

ROOT = Path({REMOTE_ROOT!r})
SRC = ROOT / 'source'
OUT = ROOT / 'out'
OBJ = OUT / 'objects'
STAGE0_MAIN = Path({REMOTE_STAGE0_MAIN!r})
STAGE0_JSON = Path({REMOTE_STAGE0_JSON!r})
STAGE0_SHA = {stage0_sha!r}
BASE = 0x40160000
ID = 0x401fe060 - BASE

sha = lambda b: hashlib.sha256(b).hexdigest()

clang = str(Path(shutil.which('clang-21')).resolve())
version = subprocess.check_output([clang, '--version'], text=True).splitlines()[0]
assert 'clang version 21.' in version, version

src_fix37 = SRC / 'src-fix37'
filmsim_src = SRC / 'filmsim/src'
nf_inc = SRC / 'include'

# 3a. 21 src-fix37 scalar units
live_units = [
    'runtime.c', 'hooks.S',
    'capture/live_capture.c', 'capture/native_capture.c', 'capture/live_stream.c',
    'ui/live_ui.c',
    'codec/live_w5enc.c', 'codec/live_h264_idr.c', 'codec/live_mov.c', 'codec/live_jpeg.c',
    'codec/live_transaction.c', 'codec/native_files.c', 'codec/au_ring.c',
    'codec/preview_writer.c', 'codec/preview_reader.c', 'codec/live_hevc.c',
    'audio/live_audio.c', 'audio/live_audio_mov.c', 'audio/live_audio_native.c',
    'audio/live_audio_z8.c', 'audio/live_shutter_z8.c',
]
live_objs = []
for rel in live_units:
    o = OBJ / ('live_' + rel.replace('/', '_') + '.o')
    live_objs.append(o)
    flags = [
        '--target=aarch64-none-elf', '-Os', '-ffreestanding', '-fno-builtin',
        '-fno-stack-protector', '-fno-unwind-tables', '-fno-asynchronous-unwind-tables',
        '-ffunction-sections', '-fdata-sections',
        '-mgeneral-regs-only', '-mstrict-align', '-mno-outline-atomics',
        '-DLA_WIDTH=1024', '-DLA_HEIGHT=680', '-DLA_RING_CAPACITY=96', '-DLA_SAMPLE_INTERVAL_US=25000',
        '-DLIVE_BITRATE=12000000', '-DLIVE_IDR_US=500000', '-DLIVE_ENCODE_SPEED=9',
        '-DLIVE_FILMSIM_POOL_HOOKS=1',
        '-Wall', '-Wextra', '-Werror',
        '-I', str(nf_inc),
        '-I', str(SRC / 'neon_scale'),
        '-I', str(src_fix37),
        '-I', str(src_fix37 / 'ui/core/include'),
        '-I', str(src_fix37 / 'codec/freestanding'),
        '-I', str(filmsim_src / 'runtime'),
        '-I', str(filmsim_src / 'include'),
    ]
    subprocess.run([clang, *flags, '-c', str(src_fix37 / rel), '-o', str(o)], check=True)

filmsim_objs = sorted(OBJ.glob('filmsim_*.o'))
assert len(live_objs) == 21 and len(filmsim_objs) == 16, (len(live_objs), len(filmsim_objs))

# 3b. 12 Bank 1 lut_core + lut_preview units (10 scalar + 2 NEON)
lut_core_src = SRC / 'lut_core'
lut_preview_src = SRC / 'lut_preview'
lut_menu_src = SRC / 'lut_menu'
ext_menu_src = SRC / 'ext_menu'

b1_common = [
    '--target=aarch64-none-elf', '-std=c11', '-ffreestanding', '-fno-builtin',
    '-fno-stack-protector', '-fno-unwind-tables', '-fno-asynchronous-unwind-tables',
    '-ffunction-sections', '-fdata-sections', '-mstrict-align', '-mno-outline-atomics',
    '-Wall', '-Wextra', '-Werror',
    '-I', str(nf_inc),
    '-I', str(lut_core_src),
    '-I', str(lut_preview_src),
    '-I', str(src_fix37 / 'codec/freestanding'),
    '-I', str(filmsim_src / 'include'),
    '-I', str(filmsim_src / 'xm6'),
    '-I', str(filmsim_src / 'photo'),
    '-I', str(filmsim_src / 'pipeline'),
]
b1_objs = []
for rel in ('cube.c', 'cube_frame.c', 'layer0_color.c', 'neon_sentinel.c',
            'photo_flight.c', 'smp.c', 'lut_runtime.c'):
    o = OBJ / f'v71r7_b1_{{rel}}.o'
    b1_objs.append(o)
    subprocess.run([clang, '-Oz', '-mno-outline', '-mgeneral-regs-only', *b1_common, '-c', str(lut_core_src / rel), '-o', str(o)], check=True)
for rel in ('cube_frame_neon.c', 'layer0_color_neon.c'):
    o = OBJ / f'v71r7_b1_{{rel}}.o'
    b1_objs.append(o)
    subprocess.run([clang, '-O2', *b1_common, '-c', str(lut_core_src / rel), '-o', str(o)], check=True)
for rel in ('photo_workspace.c', 'layer0_provider.c'):
    o = OBJ / f'v71r7_b1_{{rel}}.o'
    b1_objs.append(o)
    subprocess.run([clang, '-Oz', '-mgeneral-regs-only', *b1_common, '-c', str(lut_preview_src / rel), '-o', str(o)], check=True)
o_hooks = OBJ / 'v71r7_b1_lut_hooks.S.o'
b1_objs.append(o_hooks)
subprocess.run([clang, '--target=aarch64-none-elf', '-c', str(lut_preview_src / 'lut_hooks.S'), '-o', str(o_hooks)], check=True)

# 3c. 5 Bank 2 lut_menu scalar units
b2_flags = [
    '--target=aarch64-none-elf', '-Oz', '-std=c11', '-ffreestanding', '-fno-builtin',
    '-fno-pic', '-fno-stack-protector', '-fno-unwind-tables', '-fno-asynchronous-unwind-tables',
    '-ffunction-sections', '-fdata-sections', '-mgeneral-regs-only', '-mstrict-align',
    '-mno-outline-atomics', '-Wall', '-Wextra', '-Werror',
    '-I', str(nf_inc), '-I', str(lut_core_src), '-I', str(lut_menu_src),
]
b2_objs = []
for rel in ('photo_catalog.c', 'photo_journal.c', 'photo_ui.c', 'photo_worker.c', 'photo_menu_ro_tables.c'):
    o = OBJ / f'v71r7_b2_{{rel}}.o'
    b2_objs.append(o)
    subprocess.run([clang, *b2_flags, '-c', str(lut_menu_src / rel), '-o', str(o)], check=True)

# 3d. 4 .ext_menu scalar units + 2 Zero-Fenestra Read-Only USB PTP Diagnostic units
ext_flags = [
    '--target=aarch64-none-elf', '-Oz', '-std=c11', '-ffreestanding', '-fno-builtin',
    '-fno-pic', '-fno-stack-protector', '-fno-unwind-tables', '-fno-asynchronous-unwind-tables',
    '-ffunction-sections', '-fdata-sections', '-mgeneral-regs-only', '-mstrict-align',
    '-mno-outline-atomics', '-Wall', '-Wextra', '-Werror',
    '-I', str(ext_menu_src),
    '-I', str(SRC / 'nf_ptp'),
    '-I', str(nf_inc),
    '-I', str(filmsim_src / 'include'),
    '-I', str(lut_core_src),
    '-I', str(src_fix37 / 'ui'),
    '-I', str(src_fix37 / 'ui/core/include'),
    '-I', str(src_fix37 / 'codec'),
    '-I', str(src_fix37 / 'codec/freestanding'),
]
ext_objs = []
for rel in ('ext_cfg.c', 'ext_menu_ui.c', 'ext_menu_ro_tables.c', 'slotcard.c'):
    o = OBJ / f'v71nf_ext_{{rel}}.o'
    ext_objs.append(o)
    subprocess.run([clang, *ext_flags, '-c', str(ext_menu_src / rel), '-o', str(o)], check=True)
o_pj = OBJ / 'v71nf_ext_pair_journal.c.o'
ext_objs.append(o_pj)
subprocess.run([clang, *ext_flags, '-c', str(src_fix37 / 'codec/pair_journal.c'), '-o', str(o_pj)], check=True)
o_ptp_c = OBJ / 'v71nf_ext_z8_nf_ptp.c.o'
ext_objs.append(o_ptp_c)
subprocess.run([clang, '-mno-outline', *ext_flags, '-c', str(SRC / 'nf_ptp/z8_nf_ptp.c'), '-o', str(o_ptp_c)], check=True)
o_ptp_s = OBJ / 'v71nf_ext_z8_nf_ptp_trampoline.S.o'
ext_objs.append(o_ptp_s)
subprocess.run([clang, '--target=aarch64-none-elf', '-c', str(SRC / 'nf_ptp/z8_nf_ptp_trampoline.S'), '-o', str(o_ptp_s)], check=True)
o_sq_c = OBJ / 'v71nf_ext_sq_engine.c.o'
ext_objs.append(o_sq_c)
subprocess.run([clang, '-mno-outline', *ext_flags, '-c', str(ext_menu_src / 'sq_engine.c'), '-o', str(o_sq_c)], check=True)
o_sq_ui = OBJ / 'v71nf_ext_sq_native_ui.c.o'
ext_objs.append(o_sq_ui)
subprocess.run([clang, '-mno-outline', *ext_flags, '-c', str(ext_menu_src / 'sq_native_ui.c'), '-o', str(o_sq_ui)], check=True)
o_sq_ro = OBJ / 'v71nf_ext_sq_native_ro_tables.c.o'
ext_objs.append(o_sq_ro)
subprocess.run([clang, *ext_flags, '-c', str(ext_menu_src / 'sq_native_ro_tables.c'), '-o', str(o_sq_ro)], check=True)
o_sq_s = OBJ / 'v71nf_ext_sq_hooks.S.o'
ext_objs.append(o_sq_s)
subprocess.run([clang, '--target=aarch64-none-elf', '-c', str(ext_menu_src / 'sq_hooks.S'), '-o', str(o_sq_s)], check=True)

assert len(b1_objs) == 12 and len(b2_objs) == 5 and len(ext_objs) == 11
print(f"Compiled 21 src-fix37 + 16 .filmsim + 12 Bank 1 + 5 Bank 2 + 11 .ext_menu(+pair_journal+nf_ptp+sq_native) (65 total) cleanly!", flush=True)

# 4. Build Zero-Fenestra payload.ld strictly from Stage 0 exported symbols + stock ROM addresses
s0_meta = json.loads(STAGE0_JSON.read_text())
s0_syms = {{k: int(v, 16) for k, v in s0_meta['exported_symbols'].items()}}
req_s0 = [
    'fx_memset', 'fx_memcpy', 'fx_memmove', 'fx_memcmp',
    'fx_native_display_attach_global', 'fx_native_display_detach',
    'fx_native_display_is_current', 'fx_native_display_is_current_locked',
    'fx_native_display_present', 'fx_native_display_profile',
    'fx_slots_shutdown',
    'memcpy', 'memmove', 'memset', 'memcmp',
]
defs = {{k: s0_syms[k] for k in req_s0}}
defs.update(
    live_menu_text_resume=0x4032e134,
    live_system_dispatch_resume=0x40d60ecc,
    live_old_movie_press=0x40a020c4,
    live_irq_resume=0x40e9083c,
    live_old_writer=0x409f262c,
    live_closed_resume=0x408b7c20,
    live_start_resume=0x40c26808,
    live_stop_resume=0x40c2681c,
    live_hold_resume=0x40c2682c,
    live_old_pool=0x4104356c,
    live_w5_bringup_resume=0x402f2d5c,
    live_stock_shutter_prepare=0x40f9cccc,
    live_stock_shutter_fire=0x40f9cd54,
    sq_muxer_fps_resume=0x40d09098,
    sq_vui_fps_resume=0x402f72fc,
    sq_audio_mute_resume=0x407269c0,
    sq_isp_keep_resume=0x40d08518,
    sq_isp_drop_resume=0x40d085a0,
    sq_w5_err_resume=0x402f66f8,
    sq_w5_pad_resume=0x402f675c,
    sq_key_hook_resume=0x41020f84,
    sq_imenu_enable_resume=0x404d8cd8,
    sq_imenu_tile0_resume=0x404cc4cc,
    sq_imenu_banner_resume=0x404d312c,
    sq_c64_bmp_desc_chain=0x40b69150,
    sq_c64_bmp_ptr_chain=0x40b691b0,
    sq_rec_orient_lock_resume=0x4038d514,
    sq_muxer_b_fps_resume=0x40d212a8,
    sq_audio_mute_b_resume=0x40727c10,
    sq_isp_b_keep_resume=0x40d201e0,
    sq_isp_b_drop_resume=0x40d202f0,
    sq_nctg_fps_resume=0x406d2904,
    sq_g2_focus_text_resume=0x4053c72c,
    sq_g1_banner_text_resume=0x40523edc,
)

filmsim_inc_body = (SRC / 'filmsim/filmsim_section.ld.inc').read_text()
ld_body = """
ENTRY(live_ui_system_dispatch)
SECTIONS {{
  .live_shutter 0x4019f020 : {{ *(EXCLUDE_FILE(*filmsim_*.o *v71r7_b1_*.o *v71r7_b2_*.o *v71nf_ext_*.o) .live_shutter) }}
  ASSERT(. <= 0x4019ff40, "Live shutter bank exhausted")

  .ext_menu 0x401b0000 : {{
    *v71nf_ext_*.o(.text*)
    *filmsim_20-z8_xm6_bridge.c.o(.text*)
    *(.ext_menu .ext_menu.*)
    *(.filmsim.pw)
    . = ALIGN(16);
    *v71nf_ext_*.o(.rodata*)
    *filmsim_20-z8_xm6_bridge.c.o(.rodata*)
  }}
  ASSERT(. <= 0x401e2000, "Zero-Fenestra .ext_menu bank 0x401B0000..0x401E2000 exhausted")

  . = 0x401e2000;
  .text : {{ *(EXCLUDE_FILE(*filmsim_*.o *v71r7_b1_*.o *v71r7_b2_*.o *v71nf_ext_*.o) .text*) }}
  .rodata : {{ *(EXCLUDE_FILE(*filmsim_*.o *v71r7_b1_*.o *v71r7_b2_*.o *v71nf_ext_*.o) .rodata*) }}
  live_primary_end = .;
  ASSERT(live_primary_end <= 0x401fcd00, "live_primary collides with PortraitPB cave 0x401FCD00")

  .live_extra 0x401fd218 : {{ *(EXCLUDE_FILE(*filmsim_*.o *v71r7_b1_*.o *v71r7_b2_*.o *v71nf_ext_*.o) .live_extra) }}
  ASSERT(. <= 0x401fe000, "Live extra cave exhausted")

  .v71r7_lut_menu 0x40981000 : {{
    *v71r7_b2_*.o(.text*)
    *(.v71r7_lut_menu .v71r7_lut_menu.*)
    . = ALIGN(16);
    *v71r7_b2_*.o(.rodata*)
  }}
  ASSERT(. <= 0x40990000, "Bank 2 v71r7_lut_menu 0x40981000..0x40990000 exhausted")

__FILMSIM__

  .v71r7_lut_core 0x409db000 : {{
    *v71r7_b1_*.o(.text*)
    *(.v71r7_lut_core .v71r7_lut_core.*)
    . = ALIGN(16);
    *v71r7_b1_*.o(.rodata*)
  }}
  ASSERT(. <= 0x409ec000, "Bank 1 v71r7_lut_core 0x409DB000..0x409EC000 exhausted")

  .data : {{ *(.data*) }}
  .bss : {{ *(.bss*) *(COMMON) }}
  /DISCARD/ : {{ *(.comment) *(.note*) *(.eh_frame*) }}
}}
""".replace('__FILMSIM__', filmsim_inc_body)
ld_text = '\\n'.join(f'{{k}} = {{v:#x}};' for k, v in defs.items()) + ld_body
ld_path = OUT / 'payload.ld'
ld_path.write_text(ld_text)

elf_path = OUT / 'payload.elf'
subprocess.run(['ld.lld', '-T', str(ld_path), *map(str, live_objs), *map(str, filmsim_objs),
                *map(str, b1_objs), *map(str, b2_objs), *map(str, ext_objs), '-o', str(elf_path)], check=True)

# 5. Strict ELF section split + per-object FP/SIMD/Q-spill + symbol audit (58 units: 53 scalar + 5 NEON)
undef = [l for l in subprocess.check_output(['llvm-nm', '-u', str(elf_path)], text=True).splitlines() if l.strip()]
assert not undef, f"Undefined symbols in payload.elf: {{undef}}"

fp_re = re.compile(r'\\b(?:fadd|fsub|fmul|fdiv|fmadd|fmsub|fnmadd|fnmsub|fneg|fabs|fsqrt|fcmp|fcmpe|fccmp|fcsel|fcvt[a-z]*|scvtf|ucvtf|frint[a-z]*|fmax[a-z]*|fmin[a-z]*|frecp[a-z]*|frsq[a-z]*)\\b')
simd_re = re.compile(r'\\b(?:v\\d+\\.|[bhsdq]\\d+\\b|fmov|fadd|fsub|fmul|fdiv|scvtf|ucvtf|fcvtz|fcvt|fcmp|fmadd|fmsub|dup\\s|ushll|sshll|uaddw|usubw|uqadd|uqsub|shrn|ld[1-4]\\s*\\{{|st[1-4]\\s*\\{{|movi\\s+v)')
q_spill_re = re.compile(r'\\b(?:str|stp|ldr|ldp)\\b.*\\bq\\d+\\b.*\\[sp\\b')
neon_allowed = {{
    'filmsim_02-z8_hdf_kernels.c.o',
    'filmsim_07-z8_zf_grain_kernels.c.o',
    'filmsim_19-live_scale_neon.c.o',
    'v71r7_b1_cube_frame_neon.c.o',
    'v71r7_b1_layer0_color_neon.c.o',
}}

per_obj = {{}}
total_fp = 0
non_kernel_simd = 0
q_spills = []
all_objs = sorted(OBJ.glob('*.o'))
assert len(all_objs) == 65, len(all_objs)
for o in all_objs:
    dis = subprocess.check_output(['llvm-objdump', '-d', str(o)], text=True)
    fp_cnt = simd_cnt = insns = 0
    for line in dis.splitlines():
        m_ins = re.match(r'^\\s+[0-9a-f]+:\\s+([0-9a-f]{{8}})\\s+(.*)$', line)
        if not m_ins:
            continue
        word_hex, rest = m_ins.groups()
        if o.name == 'filmsim_18-photo_hooks.S.o' and int(word_hex, 16) in (0x40eaafc4, 0x40eab76c, 0x40ea44d4):
            continue
        insns += 1
        if fp_re.search(rest):
            fp_cnt += 1
        if simd_re.search(rest):
            simd_cnt += 1
        if q_spill_re.search(rest):
            q_spills.append((o.name, line.strip()))
    total_fp += fp_cnt
    if o.name not in neon_allowed:
        non_kernel_simd += simd_cnt
    per_obj[o.name] = dict(insns=insns, fp_insns=fp_cnt, simd_insns=simd_cnt, neon_allowed=o.name in neon_allowed)

assert total_fp == 0, f"FP instructions found: {{[k for k, v in per_obj.items() if v['fp_insns']]}}"
assert non_kernel_simd == 0, f"Non-kernel SIMD found: {{[(k, v['simd_insns']) for k, v in per_obj.items() if not v['neon_allowed'] and v['simd_insns']]}}"
assert not q_spills, f"Q-spills found in Stage 1: {{q_spills[:5]}}"

# Parse ELF directly to extract all 7 RX banks strictly without holes
elf_bytes = elf_path.read_bytes()
assert elf_bytes[:6] == b'\\x7fELF\\x02\\x01' and struct.unpack_from('<H', elf_bytes, 18)[0] == 183
shoff = struct.unpack_from('<Q', elf_bytes, 40)[0]
ents, num, shstrndx = struct.unpack_from('<HHH', elf_bytes, 58)
hdrs = [struct.unpack_from('<IIQQQQIIQQ', elf_bytes, shoff + i * 64) for i in range(num)]
strtab_hdr = hdrs[shstrndx]
shstrs = elf_bytes[strtab_hdr[4]:strtab_hdr[4] + strtab_hdr[5]]
sec_names = [shstrs[h[0]:].split(b'\\0', 1)[0].decode() for h in hdrs]

symbols = {{}}
regions = {{'shutter': [], 'ext_menu': [], 'primary': [], 'extra': [], 'lut_menu': [], 'filmsim': [], 'lut_core': []}}
bounds = {{
    'shutter':  (0x4019f020, 0x4019ff40),
    'ext_menu': (0x401b0000, 0x401e2000),
    'primary':  (0x401e2000, 0x401fcd00),
    'extra':    (0x401fd218, 0x401fe000),
    'lut_menu': (0x40981000, 0x40990000),
    'filmsim':  (0x409b0000, 0x409d8000),
    'lut_core': (0x409db000, 0x409ec000),
}}
sorted_banks = sorted(bounds.items(), key=lambda kv: kv[1][0])
for i in range(len(sorted_banks) - 1):
    assert sorted_banks[i][1][1] <= sorted_banks[i + 1][1][0], (sorted_banks[i], sorted_banks[i + 1])

for name, h in zip(sec_names, hdrs):
    typ, flags, addr, off, size = h[1:6]
    if typ == 2:
        st = hdrs[h[6]]
        strings = elf_bytes[st[4]:st[4] + st[5]]
        for at in range(off, off + size, 24):
            nm, info, other, idx, value, sz = struct.unpack_from('<IBBHQQ', elf_bytes, at)
            if idx != 0:
                sname = strings[nm:].split(b'\\0', 1)[0].decode()
                if sname:
                    symbols[sname] = value
    if not (flags & 2) or not size:
        continue
    assert not (flags & 1) and typ != 8, f"Writable/NOBITS alloc section forbidden: {{name}} size={{size}}"
    matched = None
    for rname, (lo, hi) in bounds.items():
        if lo <= addr and addr + size <= hi:
            matched = rname
            break
    assert matched is not None, f"Section {{name}} @ {{addr:#x}}+{{size}} outside allowed RX banks"
    if matched == 'shutter':  assert name == '.live_shutter', name
    if matched == 'ext_menu': assert name == '.ext_menu', name
    if matched == 'extra':    assert name == '.live_extra', name
    if matched == 'lut_menu': assert name == '.v71r7_lut_menu', name
    if matched == 'filmsim':  assert name == '.filmsim', name
    if matched == 'lut_core': assert name == '.v71r7_lut_core', name
    regions[matched].append((addr, name, elf_bytes[off:off + size]))

blobs = {{}}
sections_info = []
for rname, (lo, hi) in bounds.items():
    rs = sorted(regions[rname])
    assert rs and rs[0][0] == lo, (rname, rs)
    data = bytearray()
    cur_end = lo
    for addr, name, payload in rs:
        assert addr >= cur_end, (rname, name, hex(addr), hex(cur_end))
        data.extend(bytes(addr - cur_end))
        data.extend(payload)
        cur_end = addr + len(payload)
        sections_info.append(dict(bank=rname, name=name, address=hex(addr), size=len(payload), sha256=sha(payload)))
    assert cur_end <= hi, (rname, hex(cur_end), hex(hi))
    blobs[rname] = bytes(data)

# Verify critical cross-module calls & bank placements
dis_extra = subprocess.check_output(['llvm-objdump', '-d', '-j', '.live_extra', str(elf_path)], text=True)
dis_text = subprocess.check_output(['llvm-objdump', '-d', '-j', '.text', str(elf_path)], text=True)
dis_ext = subprocess.check_output(['llvm-objdump', '-d', '-j', '.ext_menu', str(elf_path)], text=True)
dis_filmsim = subprocess.check_output(['llvm-objdump', '-d', '-j', '.filmsim', str(elf_path)], text=True)
dis_b1 = subprocess.check_output(['llvm-objdump', '-d', '-j', '.v71r7_lut_core', str(elf_path)], text=True)
dis_b2 = subprocess.check_output(['llvm-objdump', '-d', '-j', '.v71r7_lut_menu', str(elf_path)], text=True)
dis_all = '\\n'.join([dis_text, dis_extra, dis_ext, dis_filmsim, dis_b1, dis_b2])

assert '<filmsim_runtime_pool_suspend>' in dis_extra
assert '<filmsim_runtime_pool_resume>' in dis_extra
assert '<live_encoder_diag_close>' in dis_extra
for req_call in ('filmsim_runtime_ui_poll', 'filmsim_runtime_on_stop', 'filmsim_runtime_on_card_change',
                 'v71r7_photo_menu_boot_once', 'v71r7_photo_menu_lookup_text',
                 'v71nf_ext_menu_lookup_text', 'v71nf_ext_cfg_on_card_change',
                 'z8_nf_ptp_poll', 'z8_nf_ptp_quiesce',
                 'z8_sq_osd_status', 'z8_sq_effective_orient', 'z8_sq_osd_pose_rot', 'z8_sq_osd_compose_rotated_rgba', 'z8_sq_imenu_poll_redraw'):
    assert f'<{{req_call}}>' in dis_text, f'Missing call to {{req_call}} in .text!'
assert '<v71nf_ext_cfg_worker_step>' in dis_b2, 'Missing call to v71nf_ext_cfg_worker_step in .v71r7_lut_menu!'
for req_ext in ('v71nf_setup_parent_desc', 'v71nf_ext_child_vector', 'v71nf_ext_child_desc',
                'v71nf_ext_menu_lookup_text', 'v71nf_ext_cfg_worker_step', 'v71nf_ext_cfg_on_card_change',
                'ext_menu_entry', 'ext_menu_exit', 'ext_menu_refresh', 'ext_menu_activate', 'ext_menu_back_action',
                'z8_nf_ptp_lookup', 'z8_nf_ptp_session', 'z8_nf_ptp_operations',
                'z8_nf_ptp_poll', 'z8_nf_ptp_quiesce', 'z8_nf_ptp_status_ui',
                'sq_muxer_fps_entry', 'sq_vui_fps_entry', 'sq_audio_mute_entry',
                'sq_isp_gate_entry', 'sq_w5_tail_pad_entry', 'sq_key_hook_entry',
                'sq_imenu_enable_entry', 'sq_imenu_tile0_entry', 'sq_imenu_banner_entry',
                'sq_bmp_desc_entry', 'sq_bmp_ptr_entry', 'sq_rec_orient_lock_entry',
                'sq_muxer_b_fps_entry', 'sq_audio_mute_b_entry', 'sq_isp_gate_b_entry', 'sq_nctg_fps_entry',
                'sq_g2_focus_text_entry', 'sq_g1_banner_text_entry',
                'v71nf_video_parent_desc', 'v71nf_sq_video_child_vector', 'v71nf_sq_video_child_desc',
                'v71nf_sq_g2_grid_vector', 'v71nf_sq_g2_pick_vector', 'v71nf_sq_g2_pick_desc',
                'v71nf_sq_g1_grid_vector', 'v71nf_sq_g1_pick_vector', 'v71nf_sq_g1_pick_desc',
                'z8_sq_osd_status', 'z8_sq_effective_orient', 'z8_sq_osd_pose_rot', 'z8_sq_osd_compose_rotated_rgba', 'z8_sq_imenu_poll_redraw'):
    assert req_ext in symbols and 0x401b0000 <= symbols[req_ext] < 0x401e2000, (req_ext, hex(symbols.get(req_ext, 0)))

# 6. Patch stage0-base.main -> stage1.main
stage0_bytes = STAGE0_MAIN.read_bytes()
assert sha(stage0_bytes) == STAGE0_SHA
img = bytearray(stage0_bytes)

def enc_branch(at, target, link=False):
    delta = target - at
    assert delta % 4 == 0 and -(1 << 27) <= delta < (1 << 27), (hex(at), hex(target))
    return struct.pack('<I', (0x94000000 if link else 0x14000000) | ((delta // 4) & 0x3ffffff))

hook_records = []

# 6a. Write all 7 unified ELF RX banks (strict zero-guard!)
for rname, (lo, hi) in bounds.items():
    blob = blobs[rname]
    off = lo - BASE
    assert not any(img[off:off + (hi - lo)]), f"Bank {{rname}} ({{lo:#x}}..{{hi:#x}}) not zero in stage0-base.main!"
    img[off:off + len(blob)] = blob

# 6b. 15 Live stock sites (0x403db694 NOT hooked — stays pure stock!)
assert img[0x403db694 - BASE:0x403db694 - BASE + 4].hex() == '1f180071', '0x403db694 must stay stock!'
LIVE_SITES = [
    (0x4032e130, '098995d2', 'live_ui_menu_text',       False),
    (0x40d60ec8, 'f963bca9', 'live_ui_system_dispatch', False),
    (0x40fdc9c8, 'bf95e817', 'live_press_entry',        False),
    (0x40e90838, 'f37bbfa9', 'live_irq_entry',          False),
    (0x40c26804, '080440b9', 'live_start_entry',        False),
    (0x40c26818, '080440b9', 'live_stop_entry',         False),
    (0x40c26828, '080440b9', 'live_hold_entry',         False),
    (0x40e8b328, '91e00694', 'live_pool_wrap',          True),
    (0x408b7c1c, 'bf6b3c78', 'live_closed_entry',       False),
    (0x406cd6a0, '0d380694', 'live_finalize_wrap',      True),
    (0x406cd75c, '7ec0ff97', 'live_event_wrap',         True),
    (0x40ea3638, 'fd3bed97', 'live_writer_wrap',        True),
    (0x406cd468, 'ae370694', 'live_open_wrap',          True),
    (0x402f2d58, 'ff0302d1', 'live_w5_bringup_entry',   False),
    (0x40f9cb64, '08014039', 'live_shutter_entry',      True),
    (0x4086bd9c, '611e0094', 'live_dcf_dir_filter',     True),
]
for at, exp_hex, sname, is_call in LIVE_SITES:
    got_hex = img[at - BASE:at - BASE + 4].hex()
    assert got_hex == exp_hex, f"Live site {{at:#x}} ({{sname}}) expected {{exp_hex}}, got {{got_hex}}"
    rep = enc_branch(at, symbols[sname], link=is_call)
    img[at - BASE:at - BASE + 4] = rep
    hook_records.append(dict(group='live_v37', address=hex(at), size=4, instruction='BL' if is_call else 'B',
                             symbol=sname, target=hex(symbols[sname]), expected=exp_hex, replacement=rep.hex()))

# 6c. 3 compose Live hooks + EVF submit pointer in Stage 0 fx_native_display_profile + 0x100
COMPOSE_LIVE = [
    (0x40f6cff0, '37bf0094', 'live_shutter_prepare_entry', True, 'passive shutter prepare'),
    (0x40f6e174, 'f8ba0094', 'live_shutter_fire_entry', True, 'passive shutter fire'),
    (0x40e30e3c, '3c0f0014', 'live_shutter_dispatch', False, 'SFX owner dispatch'),
]
for at, exp_hex, sname, is_call, purpose in COMPOSE_LIVE:
    got_hex = img[at - BASE:at - BASE + 4].hex()
    assert got_hex == exp_hex, f"Compose site {{at:#x}} ({{sname}}) expected {{exp_hex}}, got {{got_hex}}"
    rep = enc_branch(at, symbols[sname], link=is_call)
    img[at - BASE:at - BASE + 4] = rep
    hook_records.append(dict(group='compose_live', address=hex(at), size=4, instruction='BL' if is_call else 'B',
                             symbol=sname, target=hex(symbols[sname]), expected=exp_hex, replacement=rep.hex(), purpose=purpose))

evf_ptr_at = s0_syms['fx_native_display_profile'] + 0x100
evf_exp = struct.pack('<Q', 0x403efed8)
assert bytes(img[evf_ptr_at - BASE:evf_ptr_at - BASE + 8]) == evf_exp, f"EVF submit ptr @ {{evf_ptr_at:#x}} mismatch"
evf_target = symbols['live_ui_evf_submit']
assert 0x401e2000 <= evf_target < 0x401fcd00 or 0x401fd218 <= evf_target < 0x401fe000
evf_rep = struct.pack('<Q', evf_target)
img[evf_ptr_at - BASE:evf_ptr_at - BASE + 8] = evf_rep
hook_records.append(dict(group='compose_live', address=hex(evf_ptr_at), size=8, instruction='PTR64',
                         symbol='live_ui_evf_submit', target=hex(evf_target),
                         expected=evf_exp.hex(), replacement=evf_rep.hex(), purpose='Passive EVF submit observation'))

# 6d. NO patch_menu_context (Fenestra 0x401CD410 eliminated!)
sys.path.insert(0, str(SRC / 'hooks'))
import patch_review_call, patch_shutter_calls

pre_review_bytes = bytes(img)

# 6e. Image Review slot1c deferral hook (0x40407f84 -> BL live_review_pop)
review_bytes, review_facts = patch_review_call.patch(pre_review_bytes, sha(pre_review_bytes), symbols['live_review_pop'])
hook_records.append(dict(group='review_deferral', address=review_facts['address'], size=4, instruction='BL',
                         symbol='live_review_pop', target=review_facts['target'],
                         expected=review_facts['before'], replacement=review_facts['after']))

# 6f. 11 Full-Duplex Shutter hooks
duplex_guards = json.loads((SRC / 'hooks/callsite-guards-r5.json').read_text())
duplex_bytes, duplex_facts = patch_shutter_calls.patch(review_bytes, sha(review_bytes), symbols, duplex_guards)
for df in duplex_facts:
    hook_records.append(dict(group='duplex_shutter', address=df['site'], size=4, instruction=df['branch'],
                             symbol=df['symbol'], target=df['target'],
                             expected=struct.pack('<I', int(df['before'], 16)).hex(),
                             replacement=struct.pack('<I', int(df['after'], 16)).hex()))

# 6g. HangFix + PB Bounce Guard hooks from hangfix_hooks.json
hangfix_spec = json.loads((src_fix37 / 'hangfix_hooks.json').read_text())
hangfix_img = bytearray(duplex_bytes)
hangfix_facts = []
for h in hangfix_spec['hooks']:
    at = int(h['address'], 16)
    exp_hex = h['original_hex']
    sname = h['target_symbol']
    target = symbols[sname]
    assert (0x401e2000 <= target < 0x401fcd00) or (0x401fd218 <= target < 0x401fe000), (sname, hex(target))
    if h['kind'] == 'PTR64':
        sz = 8
        got_hex = hangfix_img[at - BASE:at - BASE + 8].hex()
        assert got_hex == exp_hex, f"HangFix PTR64 site {{at:#x}} ({{h['name']}}) expected {{exp_hex}}, got {{got_hex}}"
        rep = struct.pack('<Q', target)
        hangfix_img[at - BASE:at - BASE + 8] = rep
    else:
        sz = 4
        got_hex = hangfix_img[at - BASE:at - BASE + 4].hex()
        assert got_hex == exp_hex, f"HangFix site {{at:#x}} ({{h['name']}}) expected {{exp_hex}}, got {{got_hex}}"
        rep = enc_branch(at, target, link=(h['kind'] == 'BL'))
        hangfix_img[at - BASE:at - BASE + 4] = rep
    rec = dict(group='hangfix', name=h['name'], address=hex(at), size=sz, instruction=h['kind'],
               symbol=sname, target=hex(target), expected=exp_hex, replacement=rep.hex(), layer=h['layer'])
    hangfix_facts.append(rec)
    hook_records.append(rec)
hangfix_bytes = bytes(hangfix_img)

# 6h. 14 FilmSim photo hooks via patch_photo_v69.py
sys.path.insert(0, str(SRC / 'filmsim'))
import patch_photo_v69
photo_bytes, photo_patches = patch_photo_v69.apply(
    hangfix_bytes, symbols, expected_base_sha256=sha(hangfix_bytes), require_bank=True
)
assert len(photo_patches) == 14
for pp in photo_patches:
    hook_records.append(dict(group='filmsim_photo', **pp))

# 6h2. 6 V71.7 Layer 0 & Power Sync hooks
v71r7_img = bytearray(photo_bytes)
V71R7_LAYER0_HOOKS = [
    (0x40e9a540, '66f5f897', 'v71r7_layer0_enqueue_hook', True, 'Layer 0 enqueue hook'),
    (0x40cd862c, 'd779d797', 'v71r7_layer0_display_hook', True, 'Layer 0 display swap hook'),
    (0x40cd72a4, 'e7080094', 'v71r7_layer0_vsync_hook',   True, 'Layer 0 LCD VSync hook'),
    (0x40cd72d4, 'db080094', 'v71r7_layer0_vsync_hook',   True, 'Layer 0 EVF VSync hook'),
    (0x40d67328, 'dbe6ff97', 'v71r7_power_sync_hook',     True, 'POWER_CANCEL_SYNC (w0=11) hook'),
    (0x40d67340, 'd5e6ff97', 'v71r7_power_sync_hook',     True, 'POWER_OFF_SYNC (w0=10) hook'),
]
v71r7_layer0_facts = []
for at, exp_hex, sname, is_call, purpose in V71R7_LAYER0_HOOKS:
    got_hex = v71r7_img[at - BASE:at - BASE + 4].hex()
    assert got_hex == exp_hex, f"V71.7 Layer0 site {{at:#x}} ({{sname}}) expected {{exp_hex}}, got {{got_hex}}"
    rep = enc_branch(at, symbols[sname], link=is_call)
    v71r7_img[at - BASE:at - BASE + 4] = rep
    rec = dict(group='v71r7_layer0_power', address=hex(at), size=4, instruction='BL' if is_call else 'B',
               symbol=sname, target=hex(symbols[sname]), expected=exp_hex, replacement=rep.hex(), purpose=purpose)
    v71r7_layer0_facts.append(rec)
    hook_records.append(rec)

# 6h2b. 3 Zero-Fenestra Standalone Read-Only USB PTP Diagnostic hooks (C3.11 stock preimages verified)
NF_PTP_HOOKS = [
    (0x407dea74, '099c9cd2', 'z8_nf_ptp_lookup',     False, 'Zero-Fenestra RO USB PTP lookup'),
    (0x407dd4a0, '888e9cd2', 'z8_nf_ptp_session',    False, 'Zero-Fenestra RO USB PTP session'),
    (0x40356a74, 'f60f1df8', 'z8_nf_ptp_operations', False, 'Zero-Fenestra RO USB PTP DeviceInfo ops'),
]
nf_ptp_facts = []
for at, exp_hex, sname, is_call, purpose in NF_PTP_HOOKS:
    got_hex = v71r7_img[at - BASE:at - BASE + 4].hex()
    assert got_hex == exp_hex, f"NF PTP site {{at:#x}} ({{sname}}) expected {{exp_hex}}, got {{got_hex}}"
    rep = enc_branch(at, symbols[sname], link=is_call)
    v71r7_img[at - BASE:at - BASE + 4] = rep
    rec = dict(group='nf_ptp_ro_diag', address=hex(at), size=4, instruction='BL' if is_call else 'B',
               symbol=sname, target=hex(symbols[sname]), expected=exp_hex, replacement=rep.hex(), purpose=purpose)
    nf_ptp_facts.append(rec)
    hook_records.append(rec)

# 6h2c. 18 Slow & Quick Motion (S&Q) hooks (PipeA + PipeB + VPS/SPS VUI + NCTG + Native g2/g1/i-Menu)
SQ_HOOKS = [
    (0x40d09094, '29bf40b9', 'sq_muxer_fps_entry',       False, 'S&Q Pipeline A (H.264/H.265) muxer fps & session latch'),
    (0x402f72f8, 'f37b48a9', 'sq_vui_fps_entry',         False, 'S&Q Wave5 VPS (+0xB0/+0xB4) & SPS VUI (+0x1F0/+0x1F4) override'),
    (0x407269bc, '5f050071', 'sq_audio_mute_entry',      False, 'S&Q Pipeline A master audio format auto-mute'),
    (0x40d08514, '79040034', 'sq_isp_gate_entry',        False, 'S&Q Pipeline A ISP->Wave5 frame decimation gate'),
    (0x402f66f4, '3d0740f9', 'sq_w5_tail_pad_entry',     False, 'S&Q Wave5 4-frame batch clean tail-pad'),
    (0x41020f80, 'ab220029', 'sq_key_hook_entry',        False, 'S&Q native g2 Press+Dial (16 btns + f6) & multi-slot Video i-menu input'),
    (0x404d8cd4, '09250839', 'sq_imenu_enable_entry',    False, 'S&Q Video i-menu g1-bound slot enable override'),
    (0x404cc4c8, '55d94029', 'sq_imenu_tile0_entry',     False, 'S&Q Video i-menu g1-bound slot native PNG icon'),
    (0x404d3128, '150940b9', 'sq_imenu_banner_entry',    False, 'S&Q Video i-menu g1-bound slot multilingual banner'),
    (0x4032dc80, '34ed2014', 'sq_bmp_desc_entry',        False, 'S&Q 0x8100..0x810C BMP desc chain -> C64'),
    (0x4032dd60, '14ed2014', 'sq_bmp_ptr_entry',         False, 'S&Q 0x8100..0x810C BMP ptr chain -> C64'),
    (0x4038d510, 'f75bbda9', 'sq_rec_orient_lock_entry', False, 'REC-active (PipeA|PipeB != 0) screen UI orientation lock'),
    (0x40d212a4, 'a20640f9', 'sq_muxer_b_fps_entry',     False, 'S&Q Pipeline B (ProRes/N-RAW) muxer fps & session latch'),
    (0x40727c0c, '083140b9', 'sq_audio_mute_b_entry',    False, 'S&Q Pipeline B (ProRes/N-RAW) audio format auto-mute'),
    (0x40d201dc, 'bd080034', 'sq_isp_gate_b_entry',      False, 'S&Q Pipeline B (ProRes/N-RAW) ISP frame decimation gate'),
    (0x406d2900, '28a41029', 'sq_nctg_fps_entry',        False, 'S&Q Nikon NCTG Tag 0x0016 playback fps override'),
    (0x4053c728, 'e103162a', 'sq_g2_focus_text_entry',   False, 'S&Q native g2 Page 0x1F6 focus label override'),
    (0x40523ed8, '61620091', 'sq_g1_banner_text_entry',  False, 'S&Q native g1 Page 0x1F4 focus banner override'),
]
sq_facts = []
for at, exp_hex, sname, is_call, purpose in SQ_HOOKS:
    got_hex = v71r7_img[at - BASE:at - BASE + 4].hex()
    assert got_hex == exp_hex, f"S&Q site {{at:#x}} ({{sname}}) expected {{exp_hex}}, got {{got_hex}}"
    rep = enc_branch(at, symbols[sname], link=is_call)
    v71r7_img[at - BASE:at - BASE + 4] = rep
    rec = dict(group='sq_motion', address=hex(at), size=4, instruction='BL' if is_call else 'B',
               symbol=sname, target=hex(symbols[sname]), expected=exp_hex, replacement=rep.hex(), purpose=purpose)
    sq_facts.append(rec)
    hook_records.append(rec)

# 6h3. 12 RAM init patches: 2 Photo LUT + 2 Setup Ext + 8 Native S&Q (Video Menu 0x0FE/0x551 + g2 + g1)
sys.path.insert(0, str(SRC / 'lut_menu'))
sys.path.insert(0, str(SRC / 'ext_menu'))
import gen_photo_menu_tables, gen_ext_menu_tables, gen_sq_native_tables
ram_init_patches_photo = gen_photo_menu_tables.build_ram_init_patches(
    stage0_bytes,
    parent_desc_va=symbols['v71r7_photo_parent_desc'],
    lut_vector_va=symbols['v71r7_lut_child_vector'],
    lut_desc_va=symbols['v71r7_lut_child_desc'],
)
ram_init_patches_ext = gen_ext_menu_tables.build_ram_init_patches(
    stage0_bytes,
    parent_desc_va=symbols['v71nf_setup_parent_desc'],
    ext_vector_va=symbols['v71nf_ext_child_vector'],
    ext_desc_va=symbols['v71nf_ext_child_desc'],
)
ram_init_patches_sq = gen_sq_native_tables.build_ram_init_patches(stage0_bytes, symbols)
ram_init_patches = ram_init_patches_photo + ram_init_patches_ext + ram_init_patches_sq
assert len(ram_init_patches) == 12
for rp in ram_init_patches:
    foff = int(rp['file_offset'], 16)
    sz = int(rp['bytes'])
    old_b = bytes.fromhex(rp['old_hex'])
    new_b = bytes.fromhex(rp['new_hex'])
    assert len(old_b) == sz and len(new_b) == sz
    assert bytes(v71r7_img[foff:foff + sz]) == old_b, f"RAM init patch {{rp['name']}} preimage mismatch at {{foff:#x}}"
    v71r7_img[foff:foff + sz] = new_b

assert len(hook_records) == 82, f"Expected 82 Stage 1 Zero-Fenestra ROM hooks, got {{len(hook_records)}}"

# 6i. Stamp Stage 1 Build ID at 0x401fe060
final_img = v71r7_img
struct.pack_into('<I', final_img, ID, 0)
build_id = struct.unpack('<I', hashlib.sha256(final_img).digest()[:4])[0] | 0x01000000
struct.pack_into('<I', final_img, ID, build_id)
stage1_bytes = bytes(final_img)

# 7. Exhaustive Stage 1 Self-Audit
# 7a. 0 unexplained bytes vs stage0-base.main
approved = set()
for rname, (lo, hi) in bounds.items():
    approved.update(range(lo - BASE, lo - BASE + len(blobs[rname])))
approved.update(range(0x401fe060 - BASE, 0x401fe064 - BASE))
for hr in hook_records:
    a = int(hr['address'], 16)
    approved.update(range(a - BASE, a - BASE + hr['size']))
for rp in ram_init_patches:
    foff = int(rp['file_offset'], 16)
    approved.update(range(foff, foff + int(rp['bytes'])))

changed = 0
unknown = []
for off in range(0, len(stage0_bytes), 65536):
    end = min(off + 65536, len(stage0_bytes))
    if stage0_bytes[off:end] != stage1_bytes[off:end]:
        for idx in range(off, end):
            if stage0_bytes[idx] != stage1_bytes[idx]:
                changed += 1
                if idx not in approved:
                    unknown.append(BASE + idx)
assert not unknown, f"Unexplained bytes in stage1.main: {{[hex(x) for x in unknown[:20]]}}"

# 7b. Reserved caves for Stage 2 & Stage 3 are 100% ZERO
reserved_zero = [
    ('portrait_pb_cave', 0x401fcd00, 0x401fd000),
    ('font_zh_overlay',  0x401fef00, 0x401fff80),
    ('cjk_ext_1',        0x408c6000, 0x40951000),
    ('cjk_ext_2',        0x40b8a000, 0x40c00000),
]
for zname, zs, ze in reserved_zero:
    assert not any(stage1_bytes[zs - BASE:ze - BASE]), f"Reserved cave {{zname}} ({{zs:#x}}..{{ze:#x}}) NOT ZERO!"

# 7c. Verify Stage 0 PB, portrait_gate, cardslot, NFP, C64, EVF Pool #6 untouched
assert stage1_bytes[0x40196000 - BASE:0x4019f020 - BASE] == stage0_bytes[0x40196000 - BASE:0x4019f020 - BASE]
assert stage1_bytes[0x401fe280 - BASE:0x401fe284 - BASE].hex() == '5cd62b14'
assert stage1_bytes[0x401fe300 - BASE:0x401fef00 - BASE] == stage0_bytes[0x401fe300 - BASE:0x401fef00 - BASE]
assert stage1_bytes[0x40b66000 - BASE:0x40b70000 - BASE] == stage0_bytes[0x40b66000 - BASE:0x40b70000 - BASE]
assert stage1_bytes[0x40af0000 - BASE:0x40afa000 - BASE] == stage0_bytes[0x40af0000 - BASE:0x40afa000 - BASE]
assert stage1_bytes[0x40b12000 - BASE:0x40b1b000 - BASE] == stage0_bytes[0x40b12000 - BASE:0x40b1b000 - BASE]
assert struct.unpack_from('<I', stage1_bytes, 0x40cf4620 - BASE)[0] == 0x5284000d
assert struct.unpack_from('<I', stage1_bytes, 0x40cf4630 - BASE)[0] == 0x72a0038d

# 7d. Hard Silicon Invariant: ZERO Split LL/SC (LDXR/LDAXR -> BL) across ALL 7 banks!
split_llsc_hits = []
for reg_name, reg_blob in blobs.items():
    reg_base = bounds[reg_name][0]
    n_w = len(reg_blob) // 4
    reg_w = struct.unpack(f'<{{n_w}}I', reg_blob[:n_w * 4])
    for idx in range(max(0, n_w - 2)):
        w0 = reg_w[idx]
        if (w0 & 0x3FFF7C00) == 0x085F7C00:
            if (reg_w[idx + 1] >> 26) == 0x25 or (reg_w[idx + 2] >> 26) == 0x25:
                split_llsc_hits.append((reg_name, hex(reg_base + idx * 4)))
assert not split_llsc_hits, f"Split LL/SC detected in Stage 1 payload: {{split_llsc_hits}}"

# 8. Write outputs
(OUT / 'stage1.main').write_bytes(stage1_bytes)

stage1_ranges = dict(
    schema='v71-nofenestra.stage1-ranges/v1',
    stage0_sha256=STAGE0_SHA,
    stage1_sha256=sha(stage1_bytes),
    build_id=hex(build_id),
    sections=sections_info,
    hooks=hook_records,
    ram_init_patches=ram_init_patches,
    symbols={{k: v for k, v in sorted(symbols.items()) if k.startswith(('live_', 'lp_', 'la_', 'pb_', 'z8_', 'filmsim_', 'v71r7_', 'v71nf_', 'ext_', 'photo_', 'sc_', 'sq_'))}},
)
(OUT / 'stage1-ranges.json').write_text(json.dumps(stage1_ranges, indent=2) + '\\n')

stage1_build = dict(
    schema='v71-nofenestra.stage1-build/v1',
    fenestra_free=True,
    compiler=version,
    stage0_sha256=STAGE0_SHA,
    stage1_sha256=sha(stage1_bytes),
    build_id=hex(build_id),
    bytes=len(stage1_bytes),
    changed_bytes_vs_stage0=changed,
    unexplained_bytes=0,
    # Compatibility keys required by patch_portrait_pb.py & audit_portrait_pb.py:
    live_payload_bytes=len(blobs['primary']),
    live_free=0x401fd000 - (0x401e2000 + len(blobs['primary'])),
    live_primary_start='0x401e2000',
    live_primary_end_exclusive=hex(0x401e2000 + len(blobs['primary'])),
    live_free_before_portrait_pb=0x401fcd00 - (0x401e2000 + len(blobs['primary'])),
    ext_menu_bytes=len(blobs['ext_menu']),
    ext_menu_free=(0x401e2000 - 0x401b0000) - len(blobs['ext_menu']),
    ext_menu_start='0x401b0000',
    ext_menu_end_exclusive=hex(0x401b0000 + len(blobs['ext_menu'])),
    shutter_bytes=len(blobs['shutter']),
    shutter_free=(0x4019ff40 - 0x4019f020) - len(blobs['shutter']),
    live_extra_bytes=len(blobs['extra']),
    live_extra_free=(0x401fe000 - 0x401fd218) - len(blobs['extra']),
    filmsim_bytes=len(blobs['filmsim']),
    filmsim_free=(0x409d8000 - 0x409b0000) - len(blobs['filmsim']),
    lut_core_bytes=len(blobs['lut_core']),
    lut_core_free=(0x409ec000 - 0x409db000) - len(blobs['lut_core']),
    lut_menu_bytes=len(blobs['lut_menu']),
    lut_menu_free=(0x40990000 - 0x40981000) - len(blobs['lut_menu']),
    live_ui_menu_text=hex(symbols['live_ui_menu_text']),
    live_review_pop=hex(symbols['live_review_pop']),
    elf_simd_audit=dict(
        units_compiled=len(per_obj),
        scalar_units=len(per_obj) - len(neon_allowed),
        neon_kernel_units=len(neon_allowed),
        total_fp_instructions=total_fp,
        non_kernel_simd_instructions=non_kernel_simd,
        q_spill_instructions=len(q_spills),
        split_llsc_instructions=len(split_llsc_hits),
        neon_kernel_simd_instructions={{k: per_obj[k]['simd_insns'] for k in sorted(neon_allowed)}},
        writable_sections=[],
        undefined_symbols=[],
    ),
    hook_counts={{
        'live_v37': len(LIVE_SITES),
        'compose_live': len(COMPOSE_LIVE) + 1,
        'review_deferral': 1,
        'duplex_shutter': len(duplex_facts),
        'hangfix': len(hangfix_facts),
        'filmsim_photo': len(photo_patches),
        'v71r7_layer0_power': len(v71r7_layer0_facts),
        'nf_ptp_ro_diag': len(nf_ptp_facts),
        'sq_motion': len(sq_facts),
        'ram_init_patches': len(ram_init_patches),
        'total_stage1_hooks': len(hook_records),
    }},
    ram_init_patches=ram_init_patches,
)
(OUT / 'stage1-build.json').write_text(json.dumps(stage1_build, indent=2) + '\\n')
(OUT / 'stage1-simd-audit.json').write_text(json.dumps(dict(per_object=per_obj, summary=stage1_build['elf_simd_audit']), indent=2) + '\\n')

print('STAGE1_NOFENESTRA_OK ' + json.dumps({{
    'stage1_sha256': stage1_build['stage1_sha256'],
    'build_id': stage1_build['build_id'],
    'shutter': f"{{stage1_build['shutter_bytes']}} B (free {{stage1_build['shutter_free']}} B)",
    'ext_menu': f"{{stage1_build['ext_menu_bytes']}} B (free {{stage1_build['ext_menu_free']}} B)",
    'live_primary': f"{{stage1_build['live_payload_bytes']}} B (free before PortraitPB {{stage1_build['live_free_before_portrait_pb']}} B)",
    'live_extra': f"{{stage1_build['live_extra_bytes']}} B (free {{stage1_build['live_extra_free']}} B)",
    'filmsim': f"{{stage1_build['filmsim_bytes']}} B (free {{stage1_build['filmsim_free']}} B)",
    'lut_core': f"{{stage1_build['lut_core_bytes']}} B (free {{stage1_build['lut_core_free']}} B)",
    'lut_menu': f"{{stage1_build['lut_menu_bytes']}} B (free {{stage1_build['lut_menu_free']}} B)",
    'total_stage1_hooks': stage1_build['hook_counts']['total_stage1_hooks'],
    'ram_init_patches': len(ram_init_patches),
    'q_spills': 0,
    'split_llsc': 0,
    'unexplained_bytes': 0,
}}, indent=2))
PY
'''

    res = subprocess.run(
        ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=8', 'win-lab', 'wsl -e bash -s'],
        input=remote_script, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    print(res.stdout, end='')
    if res.returncode != 0:
        raise SystemExit(res.returncode)

    # Fetch Stage 1 JSONs + ELF + stage1.main cleanly
    fetch_script = f'''python3 - <<'PY'
import base64, io, sys, tarfile
from pathlib import Path
out = Path({REMOTE_ROOT!r}) / 'out'
buf = io.BytesIO()
files = {{
    'final/payload.elf': out / 'payload.elf',
    'final/stage1-ranges.json': out / 'stage1-ranges.json',
    'final/stage1-build.json': out / 'stage1-build.json',
    'final/stage1-simd-audit.json': out / 'stage1-simd-audit.json',
    'build/payload.ld': out / 'payload.ld',
}}
with tarfile.open(fileobj=buf, mode='w:gz') as tf:
    for arc, p in files.items():
        tf.add(p, arcname=arc, recursive=False)
sys.stdout.write(base64.b64encode(buf.getvalue()).decode('ascii'))
PY
'''
    encoded = subprocess.check_output(
        ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=8', 'win-lab', 'wsl -e bash -s'],
        input=fetch_script.encode(),
    )
    with tarfile.open(fileobj=io.BytesIO(base64.b64decode(encoded, validate=True)), mode='r:gz') as tf:
        for m in tf.getmembers():
            assert m.isfile() and not m.name.startswith('/') and '..' not in Path(m.name).parts
        tf.extractall(V71)

    with open(FINAL / 'stage1.main', 'wb') as f:
        p = subprocess.Popen(
            ['ssh', '-o', 'BatchMode=yes', 'win-lab',
             f"wsl -e gzip -1 -c {REMOTE_ROOT}/out/stage1.main"],
            stdout=subprocess.PIPE,
        )
        assert p.stdout is not None
        with gzip.GzipFile(fileobj=p.stdout) as gz:
            while chunk := gz.read(1 << 20):
                f.write(chunk)
        assert p.wait() == 0

    meta = json.loads((FINAL / 'stage1-build.json').read_text())
    assert sha((FINAL / 'stage1.main').read_bytes()) == meta['stage1_sha256']
    print("Fetched Stage 1 Zero-Fenestra artifacts cleanly:", FINAL / 'stage1.main', meta['stage1_sha256'])


if __name__ == '__main__':
    main()
