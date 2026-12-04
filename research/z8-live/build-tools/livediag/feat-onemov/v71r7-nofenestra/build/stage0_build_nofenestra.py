#!/usr/bin/env python3
"""Stage 0 (Zero-Fenestra) — Strip 100% of Fenestra Core & all 37 Fenestra ROM hooks,
rebuild pure-EL1 pb-fix37 (0x40196000) + minimal pure-EL1 z8_display_lib (0x401A0000),
install updated cardslot_v71r4 (0x401FE300, with manual drive override), and assert
100% Fenestra-free & 0-FP/NEON / 0-writable-section / 0-Split-LLSC invariants.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import subprocess
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
V71 = HERE.parent
WORK = V71 / 'work'
FINAL = V71 / 'final'
REMOTE_ROOT = '/home/ycx/fxfix/onemov/v71r7-nofenestra/stage0'


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def pack_stage0_sources() -> tuple[bytes, dict[str, str]]:
    files: dict[str, str] = {}
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w:gz') as tf:
        for sub in ('pb-fix37', 'z8_display_lib', 'include'):
            root = WORK / sub
            for p in sorted(root.rglob('*')):
                if p.is_file() and '__pycache__' not in p.parts and not p.name.startswith('._'):
                    rel = f'{sub}/' + str(p.relative_to(root))
                    files[rel] = sha(p.read_bytes())
                    tf.add(p, arcname=rel, recursive=False)
        for rel_name in ('cave.bin', 'manifest.json'):
            p = HERE / 'cardslot_v71r4' / rel_name
            arc = 'cardslot_v71r4/' + rel_name
            files[arc] = sha(p.read_bytes())
            tf.add(p, arcname=arc, recursive=False)
        p_xm6 = HERE / 'patch_xm6_elf0_stage0.py'
        files['patch_xm6_elf0_stage0.py'] = sha(p_xm6.read_bytes())
        tf.add(p_xm6, arcname='patch_xm6_elf0_stage0.py', recursive=False)
        for rel_name in (
            'coexist_manifest.json',
            'text_z8fx_0x418c4580.bin',
            'text_z8fx_0x418c4580_raw_le.bin',
            'rodata_idm_0x0003bc40.bin',
        ):
            p = HERE / 'xm6_elf0/coexist_nikondma' / rel_name
            arc = 'xm6_elf0/coexist_nikondma/' + rel_name
            files[arc] = sha(p.read_bytes())
            tf.add(p, arcname=arc, recursive=False)
    return buf.getvalue(), files


def main() -> None:
    raw_tar, files = pack_stage0_sources()
    b64_tar = base64.b64encode(raw_tar).decode('ascii')

    remote_script = f'''set -euo pipefail
ROOT={REMOTE_ROOT!r}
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
print(f"Verified {{len(expected)}} uploaded Stage 0 Zero-Fenestra files", flush=True)
PY

/home/ycx/.local/share/nikon-z8-qemu/venv/bin/python -B - <<'PY'
import hashlib, json, re, shutil, struct, subprocess
from pathlib import Path

ROOT = Path({REMOTE_ROOT!r})
SRC = ROOT / 'source'
OUT = ROOT / 'out'
BASE = 0x40160000
BUILD_ID_VA = 0x401FE060
sha = lambda b: hashlib.sha256(b).hexdigest()

# 1. Load stock C3.11, Fenestra Core build.json (37 ROM hooks), and r18 Stage 0 base
stock = Path('/home/ycx/v37build/v36/stock.main').read_bytes()
r18_s0 = Path('/home/ycx/fxfix/onemov/v71r7-lut-preview/stage0/out/stage0-base.main').read_bytes()
core_build = json.loads(Path('/home/ycx/v37build/v36/work/core/build/core/build.json').read_text())
assert len(stock) == len(r18_s0) == 81807709

image = bytearray(r18_s0)

def zero_range(lo: int, hi: int) -> None:
    assert BASE <= lo < hi <= BASE + len(image)
    image[lo - BASE:hi - BASE] = bytes(hi - lo)

# 2. Wipe 100% of Fenestra Core + Fenestra-only caves + old pb-fix37 + old cardslot
zero_range(0x40196000, 0x4019F020)  # old pb-fix37 (rebuilt clean below)
zero_range(0x401A0000, 0x401E2000)  # ALL 264 KiB of Fenestra Core!
zero_range(0x401FE000, 0x401FE264)  # bootguard + portrait_gate svc stub (preserves 0x401FE264..0x401FE2A8 tkhd/policy!)
zero_range(0x401FE2A8, 0x401FE300)  # c64gate stub
zero_range(0x401FE300, 0x401FEF00)  # old cardslot (reinstalled below)
zero_range(0x401FFF80, 0x40200000)  # usb_default_on stub

# 3. Restore ALL 37 Fenestra Core ROM hooks to exact stock.main bytes!
#    Also check for any other ROM patches from build.json (e.g. hooks list).
fenestra_hooks = core_build['changes']
assert len(fenestra_hooks) == 37, f"Expected 37 Fenestra hooks, got {{len(fenestra_hooks)}}"
restored_hooks = []
for h in fenestra_hooks:
    va = int(h['address'], 16)
    before_b = bytes.fromhex(h['before'])
    sz = len(before_b)
    off = va - BASE
    stock_b = stock[off:off + sz]
    assert stock_b == before_b, f"Stock mismatch for Fenestra hook {{h['symbol']}} @ {{va:#x}}"
    image[off:off + sz] = stock_b
    restored_hooks.append(dict(symbol=h['symbol'], address=hex(va), size=sz, stock_hex=stock_b.hex()))

# Verify ZERO branches anywhere in ROM point into wiped Fenestra/FE-only ranges!
for off in range(0, len(image) - 4, 4):
    if image[off:off + 4] == stock[off:off + 4]:
        continue
    va = BASE + off
    w = struct.unpack_from('<I', image, off)[0]
    op = w >> 26
    if op in (5, 37):
        imm = ((w & 0x3FFFFFF) ^ 0x2000000) - 0x2000000
        tgt = va + imm * 4
        for rlo, rhi, rname in [
            (0x401A0000, 0x401E2000, 'FenestraCore'),
            (0x401FE000, 0x401FE264, 'Bootguard/PortraitSvc'),
            (0x401FE2A8, 0x401FE300, 'C64Gate'),
            (0x401FFF80, 0x40200000, 'UsbDefaultOn'),
        ]:
            assert not (rlo <= tgt < rhi), f"Dangling branch into {{rname}}: {{va:#x}} -> {{tgt:#x}}"

# Verify portrait_gate tkhd/policy stubs (0x401FE264..0x401FE2A8) are intact!
assert struct.unpack_from('<I', image, 0x401FE264 - BASE)[0] == 0xB9400109  # ldr w9, [x8]
assert struct.unpack_from('<I', image, 0x401FE284 - BASE)[0] == 0xF81F0FEA  # str x10, [sp, #-0x10]!
print(f"Wiped 100% Fenestra Core (264 KiB) and restored all {{len(restored_hooks)}} Fenestra ROM hooks to stock!", flush=True)

# 4. Compile & link pb-fix37 (0x40196000..0x4019F020) + z8_display_lib (0x401A0000..0x401B0000)
clang = str(Path(shutil.which('clang-21')).resolve())
ver = subprocess.check_output([clang, '--version'], text=True).splitlines()[0]
assert 'clang version 21.' in ver, ver

common_cflags = [
    '--target=aarch64-none-elf', '-Oz', '-ffreestanding', '-fno-builtin',
    '-fno-stack-protector', '-fno-unwind-tables', '-fno-asynchronous-unwind-tables',
    '-mgeneral-regs-only', '-mstrict-align', '-mno-outline', '-mno-outline-atomics',
    '-ffunction-sections', '-fdata-sections', '-Wall', '-Wextra', '-Werror',
]

pb_dir = SRC / 'pb-fix37'
disp_dir = SRC / 'z8_display_lib'
inc_dir = SRC / 'include'

pb_srcs = [
    'hooks.S', 'runtime.c', 'preview.c', 'preview_writer.c', 'sync.c',
    'native_sync.c', 'ui.c', 'native_ui.c', 'native_profile.c', 'settings.c',
]
disp_srcs = [
    'memory.c', 'scene.c', 'native_vg_call.S', 'native_display.c',
    'display_profile.c', 'fx_glyph_export.c', 'slots_shutdown.c',
]

pb_objs = []
for name in pb_srcs:
    o = OUT / 'objects' / ('pb_' + name + '.o')
    pb_objs.append(o)
    cmd = [clang, *common_cflags, '-DPB_SETTINGS_DISABLED',
           '-I', str(pb_dir / 'core-include'), '-I', str(pb_dir), '-I', str(inc_dir),
           '-c', str(pb_dir / name), '-o', str(o)]
    subprocess.run(cmd, check=True)

disp_objs = []
for name in disp_srcs:
    o = OUT / 'objects' / ('disp_' + name + '.o')
    disp_objs.append(o)
    extra_flags = ['-DFX_FREESTANDING'] if name == 'memory.c' else []
    if name.endswith('.S'):
        cmd = [clang, '--target=aarch64-none-elf', '-c', str(disp_dir / name), '-o', str(o)]
    else:
        cmd = [clang, *common_cflags, *extra_flags,
               '-I', str(disp_dir / 'include'), '-I', str(inc_dir),
               '-c', str(disp_dir / name), '-o', str(o)]
    subprocess.run(cmd, check=True)

# Verify stock BL targets for PB UI wait (0x40618b84) & poll (0x40618be0)!
def decode_bl(buf: bytes, va: int) -> int:
    w = struct.unpack_from('<I', buf, va - BASE)[0]
    assert w >> 26 == 37, f"Not BL at {{va:#x}}: {{w:#x}}"
    imm = ((w & 0x3FFFFFF) ^ 0x2000000) - 0x2000000
    return va + imm * 4

stock_ui_wait = decode_bl(stock, 0x40618b84)
stock_ui_poll = decode_bl(stock, 0x40618be0)
assert stock_ui_wait == 0x403d7350, hex(stock_ui_wait)
assert stock_ui_poll == 0x403d71d4, hex(stock_ui_poll)

defs = dict(
    pb_key_resume=0x41020848,
    pb_system_resume=0x40d60ed0,
    pb_delete_resume=0x4085c428,
    pb_protect_resume=0x4085bcb4,
    pb_leave_resume=0x4061a728,
    pb_state_resume=0x40619de8,
    pb_ui_old_wait=stock_ui_wait,
    pb_ui_old_poll=stock_ui_poll,
)

ld_path = OUT / 'stage0_pb_disp.ld'
ld_path.write_text(
    '\\n'.join(f'{{k}} = {{v:#x}};' for k, v in defs.items()) + """
ENTRY(pb_key_entry)
SECTIONS {{
  . = 0x40196000;
  .pb : {{
    *pb_*.o(.text* .rodata*)
  }}
  ASSERT(. <= 0x4019f020, "pb-fix37 overflow")

  . = 0x401a0000;
  .disp : {{
    KEEP(*disp_display_profile.c.o(.rodata*))
    *disp_*.o(.text* .rodata*)
  }}
  ASSERT(. <= 0x401b0000, "z8_display_lib overflow")

  .data : {{ *(.data*) }}
  .bss  : {{ *(.bss*) *(COMMON) }}
  ASSERT(SIZEOF(.data) == 0 && SIZEOF(.bss) == 0, "no writable RX state")
  /DISCARD/ : {{ *(.comment) *(.note*) *(.eh_frame*) }}
}}
"""
)

elf_path = OUT / 'stage0_pb_disp.elf'
subprocess.run([
    'ld.lld', '--gc-sections',
    '--undefined=pb_key_entry', '--undefined=pb_system_entry', '--undefined=pb_delete_wrap',
    '--undefined=pb_protect_wrap', '--undefined=pb_leave_entry', '--undefined=pb_state_entry',
    '--undefined=pb_ui_poll_wrap', '--undefined=pb_ui_wait_wrap', '--undefined=pb_native_return',
    '--undefined=pb_open_wrap', '--undefined=pb_stat_wrap', '--undefined=pb_info_record',
    '--undefined=pb_output_target_enabled', '--undefined=pb_output_target_enable',
    '--undefined=pb_output_backing_rectangle',
    '--undefined=pb_output_initialize_global', '--undefined=pb_output_valid',
    '--undefined=fx_memset', '--undefined=fx_memcpy', '--undefined=fx_memmove', '--undefined=fx_memcmp',
    '--undefined=memcpy', '--undefined=memset', '--undefined=memmove', '--undefined=memcmp',
    '--undefined=fx_ram_copy', '--undefined=fx_ram_zero', '--undefined=fx_ram_equal',
    '--undefined=fx_scene_validate', '--undefined=fx_glyph', '--undefined=fx_native_vg_create_path',
    '--undefined=fx_native_display_profile', '--undefined=fx_native_display_is_current_locked',
    '--undefined=fx_native_display_is_current', '--undefined=fx_native_display_global_ready',
    '--undefined=fx_native_display_attach_global', '--undefined=fx_native_display_detach',
    '--undefined=fx_native_display_present', '--undefined=fx_native_display_capabilities',
    '--undefined=fx_native_current_view', '--undefined=fx_slots_shutdown',
    '-T', str(ld_path), *map(str, pb_objs), *map(str, disp_objs), '-o', str(elf_path)
], check=True)

# 5. Strict static audits on stage0_pb_disp.elf:
#    - 0 undefined symbols
#    - 0 writable sections
#    - 0 FP/NEON everywhere except the 2 ABI fmov s0/s1 in fx_native_vg_create_path
#    - 0 Q-spills
#    - 0 Split LL/SC
und = subprocess.check_output(['llvm-nm', '-u', str(elf_path)], text=True).strip()
assert not und, f"Undefined symbols in stage0_pb_disp.elf: {{und}}"

shdr = subprocess.check_output(['llvm-readelf', '-SW', str(elf_path)], text=True)
for line in shdr.splitlines():
    m = re.match(r'^\\s*\\[\\s*\\d+\\]\\s+(\\S+)\\s+(\\S+)\\s+[0-9a-f]+\\s+[0-9a-f]+\\s+([0-9a-f]+)\\s+[0-9a-f]+\\s+(\\S+)', line)
    if m and 'A' in m.group(4) and 'W' in m.group(4):
        assert int(m.group(3), 16) == 0, f"Writable section: {{line}}"

dis = subprocess.check_output(['llvm-objdump', '-d', str(elf_path)], text=True)
simd_re = re.compile(r'\\b(?:v\\d+\\.|[bhsdq]\\d+\\b|fmov|fadd|fsub|fmul|fdiv|scvtf|ucvtf|fcvtz|fcvt|fcmp|fmadd|fmadd|fmsub)\\b')
cur_fn = ''
bad_simd = []
q_spills = []
for l in dis.splitlines():
    mfn = re.match(r'^[0-9a-f]+\\s+<([^>]+)>:', l)
    if mfn:
        cur_fn = mfn.group(1)
        continue
    m_ins = re.match(r'^\\s*[0-9a-f]+:\\s+[0-9a-f]{{8}}\\s+(.*)$', l)
    if not m_ins:
        continue
    op = m_ins.group(1)
    if re.search(r'\\b(?:str|stp|ldr|ldp)\\b.*\\bq\\d+\\b', op):
        q_spills.append((cur_fn, l.strip()))
    if simd_re.search(op):
        if cur_fn == 'fx_native_vg_create_path' and ('fmov' in op):
            continue
        bad_simd.append((cur_fn, l.strip()))
assert not q_spills, f"Q-spills in Stage 0: {{q_spills[:5]}}"
assert not bad_simd, f"Unexpected FP/NEON in Stage 0: {{bad_simd[:5]}}"

# Extract .pb and .disp binaries and place into image
pb_bin_path = OUT / 'pb.bin'
disp_bin_path = OUT / 'disp.bin'
subprocess.run(['llvm-objcopy', '-O', 'binary', '--only-section=.pb', str(elf_path), str(pb_bin_path)], check=True)
subprocess.run(['llvm-objcopy', '-O', 'binary', '--only-section=.disp', str(elf_path), str(disp_bin_path)], check=True)
pb_bin = pb_bin_path.read_bytes()
disp_bin = disp_bin_path.read_bytes()
assert 0 < len(pb_bin) <= (0x4019F020 - 0x40196000)
assert 0 < len(disp_bin) <= (0x401B0000 - 0x401A0000)

image[0x40196000 - BASE:0x40196000 - BASE + len(pb_bin)] = pb_bin
image[0x401A0000 - BASE:0x401A0000 - BASE + len(disp_bin)] = disp_bin

nm = subprocess.check_output(['llvm-nm', '--defined-only', str(elf_path)], text=True)
syms = {{p[2]: int(p[0], 16) for l in nm.splitlines() if len(p := l.split()) == 3}}

# 6. Install the 12 pure-stock PB hooks (ZERO Fenestra hooks!)
def encode_branch(at: int, target: int, is_call: bool) -> bytes:
    d = target - at
    assert d % 4 == 0 and -(1 << 27) <= d < (1 << 27), (hex(at), hex(target))
    return struct.pack('<I', (0x94000000 if is_call else 0x14000000) | ((d // 4) & 0x3FFFFFF))

pb_sites = [
    (0x41020844, 'pb_key_entry', False),
    (0x40d60ecc, 'pb_system_entry', False),
    (0x4085c424, 'pb_delete_wrap', False),
    (0x4085bcb0, 'pb_protect_wrap', False),
    (0x4061a724, 'pb_leave_entry', False),
    (0x40619de4, 'pb_state_entry', False),
    (0x40618be0, 'pb_ui_poll_wrap', True),
    (0x4063b958, 'pb_native_return', True),
    (0x402d9ba0, 'pb_open_wrap', True),
    (0x4085fcc0, 'pb_stat_wrap', True),
    (0x40711334, 'pb_info_record', True),
    (0x40618b84, 'pb_ui_wait_wrap', True),
]
pb_hooks_meta = []
for va, sname, is_call in pb_sites:
    w = encode_branch(va, syms[sname], is_call)
    image[va - BASE:va - BASE + 4] = w
    pb_hooks_meta.append(dict(address=hex(va), instruction='BL' if is_call else 'B',
                              symbol=sname, target=hex(syms[sname])))

# 7. Install updated cardslot_v71r4 (0x401FE300..0x401FEF00)
cs_cave = (SRC / 'cardslot_v71r4/cave.bin').read_bytes()
cs_man = json.loads((SRC / 'cardslot_v71r4/manifest.json').read_text())
assert sha(cs_cave) == cs_man['cave_sha256']
assert 0x401FE300 + len(cs_cave) <= 0x401FEF00
image[0x401FE300 - BASE:0x401FE300 - BASE + len(cs_cave)] = cs_cave
for hname, hinfo in cs_man['hooks'].items():
    va = int(hinfo['entry'], 16)
    image[va - BASE:va - BASE + 4] = bytes.fromhex(hinfo['branch'])

# 8. Assert ALL Stage 1 / Stage 2 / Stage 3 banks are 100% zero!
zero_banks = [
    ('ext_menu_bank',      0x401B0000, 0x401E2000),
    ('live_primary_bank',  0x401E2000, 0x401FCD00),
    ('portrait_pb_cave',   0x401FCD00, 0x401FD000),
    ('live_extra_bank',    0x401FD218, 0x401FE000),
    ('font_overlay',       0x401FEF00, 0x401FFF80),
    ('cjk_ext_1',          0x408C6000, 0x40951000),
    ('v71r7_lut_menu',     0x40981000, 0x40990000),
    ('filmsim_bank',       0x409B0000, 0x409D8000),
    ('v71r7_lut_core',     0x409DB000, 0x409EC000),
    ('cjk_ext_2',          0x40B8A000, 0x40C00000),
]
for bname, lo, hi in zero_banks:
    assert not any(image[lo - BASE:hi - BASE]), f"Bank {{bname}} ({{lo:#x}}..{{hi:#x}}) is NOT zero!"

# 9. Zero-Fenestra fingerprint audit!
for sig in (b'FXBOOT1', b'FXCONF1', b'WonderLantern', b'STARTUP-Z8.0', b'BOOT-Z8.FLAG'):
    pos = image.find(sig)
    assert pos < 0, f"Fenestra signature {{sig!r}} still present at {{BASE+pos:#x}}!"

# Verify ZERO tlbi vmalle1 (0xd508871f) / at s1e1r (0xd5087800..1f) / at s1e1w (0xd5087820..3f) in our code 0x40196000..0x40200000!
for off in range(0x40196000 - BASE, 0x40200000 - BASE, 4):
    w = struct.unpack_from('<I', image, off)[0]
    assert w != 0xD508871F, f"tlbi vmalle1 found at {{BASE+off:#x}}!"
    assert (w & 0xFFFFFFC0) != 0xD5087800, f"at s1e1r/w found at {{BASE+off:#x}}!"

# Verify Split LL/SC == 0 across Stage 0 code (0x40196000..0x401B0000 and 0x401FE300..0x401FEF00)
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
def audit_split_llsc(buf: bytes, base_va: int) -> list:
    hits = []
    insns = list(md.disasm(buf, base_va))
    for i, ins in enumerate(insns):
        if ins.mnemonic in ('ldaxr', 'ldxr', 'ldaxrb', 'ldxrb', 'ldaxrh', 'ldxrh'):
            for j in range(i + 1, min(i + 12, len(insns))):
                m2 = insns[j].mnemonic
                if m2 in ('stlxr', 'stxr', 'stlxrb', 'stxrb', 'stlxrh', 'stxrh', 'clrex', 'ret'):
                    break
                if m2.startswith(('ldr', 'str', 'ldp', 'stp', 'bl', 'blr')):
                    hits.append((hex(ins.address), hex(insns[j].address), f"{{m2}} {{insns[j].op_str}}"))
                    break
    return hits

llsc_pb = audit_split_llsc(pb_bin, 0x40196000)
llsc_disp = audit_split_llsc(disp_bin, 0x401A0000)
llsc_cs = audit_split_llsc(cs_cave, 0x401FE300)
assert not llsc_pb and not llsc_disp and not llsc_cs, (llsc_pb, llsc_disp, llsc_cs)

# 9b. Inject & verify fresh CEVA-XM6 Core 0 coexist_nikondma ELF0 over stock ELF0!
import sys as _sys
_sys.path.insert(0, str(SRC))
import patch_xm6_elf0_stage0
_e0_lo = patch_xm6_elf0_stage0.ELF0_MAIN_OFFSET
_e0_hi = patch_xm6_elf0_stage0.ELF0_MAIN_END
image[_e0_lo:_e0_hi] = stock[_e0_lo:_e0_hi]
xm6_elf0_meta = patch_xm6_elf0_stage0.apply(image, payload_dir=SRC / 'xm6_elf0/coexist_nikondma')
patch_xm6_elf0_stage0.verify(image, xm6_elf0_meta)
_xm6_segs = {{s['name']: s['size_bytes'] for s in xm6_elf0_meta['added_segments']}}
print(f"Injected & verified fresh CEVA-XM6 ELF0 (segs={{_xm6_segs}}, sha={{xm6_elf0_meta['elf0_patched_sha256'][:16]}})!", flush=True)

# 10. Stamp build_id at 0x401FE060
struct.pack_into('<I', image, BUILD_ID_VA - BASE, 0)
bid = struct.unpack('<I', hashlib.sha256(image).digest()[:4])[0] | 0x01000000
struct.pack_into('<I', image, BUILD_ID_VA - BASE, bid)

out_main = OUT / 'stage0-base.main'
out_main.write_bytes(image)

exported_syms = {{
    k: hex(v) for k, v in sorted(syms.items())
    if k.startswith(('pb_', 'fx_')) or k in ('memcpy', 'memset', 'memmove', 'memcmp')
}}
meta = dict(
    schema='v71r7-nofenestra.stage0/v1',
    compiler=ver,
    fenestra_core_removed=True,
    fenestra_hooks_restored_count=len(restored_hooks),
    fenestra_hooks_restored=restored_hooks,
    sha256=sha(image),
    bytes=len(image),
    build_id=hex(bid),
    pb_bytes=len(pb_bin),
    pb_free=(0x4019F020 - 0x40196000) - len(pb_bin),
    pb_sha256=sha(pb_bin),
    disp_bytes=len(disp_bin),
    disp_free=(0x401B0000 - 0x401A0000) - len(disp_bin),
    disp_sha256=sha(disp_bin),
    pb_hooks=pb_hooks_meta,
    cardslot_v71r4=cs_man,
    xm6_elf0=xm6_elf0_meta,
    exported_symbols=exported_syms,
    audits=dict(
        zero_fenestra_signatures=True,
        zero_tlbi_vmalle1_and_at_s1e1=True,
        zero_dangling_branches=True,
        zero_fp_neon_outside_vg_bridge=True,
        zero_q_spills=True,
        zero_writable_sections=True,
        zero_split_llsc=True,
        all_stage123_banks_zero=True,
    ),
)
(OUT / 'stage0-base.json').write_text(json.dumps(meta, indent=2) + '\\n')
print(json.dumps({{
    'stage0_sha256': meta['sha256'],
    'build_id': meta['build_id'],
    'pb_bytes': meta['pb_bytes'],
    'pb_free': meta['pb_free'],
    'disp_bytes': meta['disp_bytes'],
    'disp_free': meta['disp_free'],
    'restored_fenestra_hooks': len(restored_hooks),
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

    # Fetch stage0-base.json, pb.bin, disp.bin (keep 81MB stage0-base.main on WSL + also copy locally if needed for gen_*_tables.py!)
    FINAL.mkdir(parents=True, exist_ok=True)
    fetch_script = f'''python3 - <<'PY'
import base64, io, sys, tarfile
from pathlib import Path
out = Path({REMOTE_ROOT!r}) / 'out'
buf = io.BytesIO()
with tarfile.open(fileobj=buf, mode='w:gz') as tf:
    for fn in ('stage0-base.json', 'pb.bin', 'disp.bin'):
        tf.add(out / fn, arcname=fn, recursive=False)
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
        tf.extractall(FINAL)
    # Stream stage0-base.main cleanly via scp/ssh gzip so local table generators work too
    with open(FINAL / 'stage0-base.main', 'wb') as f:
        p = subprocess.Popen(
            ['ssh', '-o', 'BatchMode=yes', 'win-lab',
             f"wsl -e gzip -1 -c {REMOTE_ROOT}/out/stage0-base.main"],
            stdout=subprocess.PIPE,
        )
        import gzip
        assert p.stdout is not None
        with gzip.GzipFile(fileobj=p.stdout) as gz:
            while chunk := gz.read(1 << 20):
                f.write(chunk)
        assert p.wait() == 0
    meta = json.loads((FINAL / 'stage0-base.json').read_text())
    assert sha((FINAL / 'stage0-base.main').read_bytes()) == meta['sha256']
    print(f"Verified local final/stage0-base.main SHA-256 == {meta['sha256']}")


if __name__ == '__main__':
    main()
