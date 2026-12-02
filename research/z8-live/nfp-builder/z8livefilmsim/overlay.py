"""Deterministic V71.7 compressed delta overlays (Fenestra r17 & No-Fenestra Pure EL1 r25).

Uses only Python stdlib modules included in macos/runtime.json.
"""
import binascii
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import zlib

HERE = Path(__file__).resolve().parent
FEATURE_ID = 'live-filmsim'
PROFILE_ID = 'z8-c311-v71r7-live-filmsim'
NOFENESTRA_FEATURE_ID = 'live-filmsim-nofenestra'
NOFENESTRA_PROFILE_ID = 'z8-c311-v71r7-nofenestra'
LIVE_VARIANTS = (FEATURE_ID, NOFENESTRA_FEATURE_ID)
EG_BYTES = 81807711
MAGIC = b'Z8LF0001'

VERSION_STR_AT = 0x0009C5A6     # 5 B: NN.NN (pb-fix37 Z 8 Ver.NN.NN; Fenestra r17 only)
BUILD_ID_AT = 0x0009E060        # 4 B: Bootguard build_id (LE u32)
CODE_VERSION_AT = 0x00EB29FC    # 12 B: public_words(version)
RUNTIME_ID_AT = 0x014EAA90      # 8 B: NN.NN.tag
TRAILER_ID_AT = EG_BYTES - 11   # 8 B: NN.NN.tag
CRC16_AT = EG_BYTES - 2         # 2 B: big-endian CRC-16/CCITT-XMODEM

DYNAMIC_SITES = (
    (VERSION_STR_AT, VERSION_STR_AT + 5),
    (BUILD_ID_AT, BUILD_ID_AT + 4),
    (CODE_VERSION_AT, CODE_VERSION_AT + 12),
    (RUNTIME_ID_AT, RUNTIME_ID_AT + 8),
    (TRAILER_ID_AT, TRAILER_ID_AT + 8),
    (CRC16_AT, EG_BYTES),
)

NOFENESTRA_DYNAMIC_SITES = (
    (BUILD_ID_AT, BUILD_ID_AT + 4),
    (CODE_VERSION_AT, CODE_VERSION_AT + 12),
    (RUNTIME_ID_AT, RUNTIME_ID_AT + 8),
    (TRAILER_ID_AT, TRAILER_ID_AT + 8),
    (CRC16_AT, EG_BYTES),
)

VARIANTS = {
    FEATURE_ID: {
        'profile_id': PROFILE_ID,
        'meta_file': 'overlay.json',
        'dynamic_sites': DYNAMIC_SITES,
        'stamp_version_str': True,
        'has_fenestra': True,
        'label': 'V71.7-r17',
    },
    NOFENESTRA_FEATURE_ID: {
        'profile_id': NOFENESTRA_PROFILE_ID,
        'meta_file': 'nofenestra_overlay.json',
        'dynamic_sites': NOFENESTRA_DYNAMIC_SITES,
        'stamp_version_str': False,
        'has_fenestra': False,
        'label': 'V71.7-r25',
    },
}


def _need(ok, message):
    if not ok:
        raise ValueError(message)


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def variant_spec(variant=FEATURE_ID):
    _need(variant in VARIANTS, f'Unsupported z8livefilmsim variant: {variant}')
    return VARIANTS[variant]


def dynamic_sites_for(variant=FEATURE_ID):
    return variant_spec(variant)['dynamic_sites']


def public_words(version):
    _need(bool(re.fullmatch(r'[0-9]{2}\.[0-9]{2}', version)),
          'Version must be two digits, a dot and two digits, e.g. 04.10')
    raw = version.encode('ascii')
    return struct.pack(
        '<3I',
        0x52800008 | (int.from_bytes(raw[:2], 'little') << 5),
        0x72A00008 | (int.from_bytes(raw[2:4], 'little') << 5),
        0x52800009 | (raw[4] << 5),
    )


def load_meta(variant=FEATURE_ID):
    spec = variant_spec(variant)
    meta = json.loads((HERE / spec['meta_file']).read_text(encoding='utf-8'))
    _need(meta.get('schema') == 1 and meta.get('id') == spec['profile_id'],
          f'Unsupported z8livefilmsim overlay metadata for {variant}')
    declared = tuple((int(lo, 16), int(hi, 16)) for lo, hi in meta.get('dynamic_sites', ()))
    _need(declared == spec['dynamic_sites'],
          f'Dynamic sites mismatch in {spec["meta_file"]}')
    return meta


def load_spans(meta=None, variant=FEATURE_ID):
    meta = load_meta(variant) if meta is None else meta
    comp_path = HERE / meta['overlay_file']
    comp = comp_path.read_bytes()
    _need(len(comp) == meta['overlay_bytes'] and _sha(comp) == meta['overlay_sha256'],
          f'z8livefilmsim {meta["overlay_file"]} digest mismatch')
    raw = zlib.decompress(comp)
    _need(len(raw) == meta['raw_bytes'] and _sha(raw) == meta['raw_sha256'],
          f'z8livefilmsim decompressed {meta["overlay_file"]} digest mismatch')
    _need(raw[:8] == MAGIC, 'Invalid z8livefilmsim overlay magic')
    (count,) = struct.unpack_from('<I', raw, 8)
    _need(count == meta['span_count'], 'z8livefilmsim span count mismatch')
    pos = 12
    spans = []
    prev_end = 0
    for _ in range(count):
        off, length = struct.unpack_from('<II', raw, pos)
        pos += 8
        chunk = raw[pos:pos + length]
        pos += length
        _need(len(chunk) == length and prev_end <= off and off + length <= EG_BYTES,
              'Invalid z8livefilmsim overlay span bounds')
        spans.append((off, chunk))
        prev_end = off + length
    _need(pos == len(raw), 'Trailing bytes in z8livefilmsim overlay')
    return spans


def compute_build_id(main_bytes):
    """Compute Bootguard build_id: u32_le(sha256(main_with_zeroed_build_id)[:4]) | 0x01000000."""
    _need(len(main_bytes) == EG_BYTES - 2, 'Invalid main payload length for build_id')
    h = hashlib.sha256()
    h.update(memoryview(main_bytes)[:BUILD_ID_AT])
    h.update(b'\x00\x00\x00\x00')
    h.update(memoryview(main_bytes)[BUILD_ID_AT + 4:])
    return struct.unpack_from('<I', h.digest(), 0)[0] | 0x01000000


def verify_fenestra_assets(meta=None):
    """Verify all 6 packaged open-source FENESTRA files match overlay.json sizes and SHA-256 digests."""
    meta = load_meta(FEATURE_ID) if meta is None else meta
    src_dir = HERE / 'FENESTRA'
    _need(src_dir.is_dir(), 'Missing z8livefilmsim/FENESTRA asset directory')
    expected = meta['fenestra']
    _need(len(expected) == 6, 'Expected 6 FENESTRA assets in overlay.json')
    verified = {}
    for name in sorted(expected):
        spec = expected[name]
        path = src_dir / name
        _need(path.is_file(), f'Missing FENESTRA asset: {name}')
        data = path.read_bytes()
        _need(len(data) == spec['bytes'] and _sha(data) == spec['sha256'],
              f'FENESTRA asset digest mismatch: {name}')
        verified[name] = dict(bytes=len(data), sha256=spec['sha256'])
    return verified


def export_fenestra(output_dir):
    """Copy all 6 verified open-source FENESTRA files into <output_dir>/FENESTRA and verify readback."""
    meta = load_meta(FEATURE_ID)
    verified = verify_fenestra_assets(meta)
    src_dir = HERE / 'FENESTRA'
    dst_dir = Path(output_dir) / 'FENESTRA'
    dst_dir.mkdir(parents=False, exist_ok=False)
    exported = []
    for name in sorted(verified):
        spec = verified[name]
        dst = dst_dir / name
        with (src_dir / name).open('rb') as src, dst.open('xb') as f:
            shutil.copyfileobj(src, f)
            f.flush()
            os.fsync(f.fileno())
        readback = dst.read_bytes()
        _need(len(readback) == spec['bytes'] and _sha(readback) == spec['sha256'],
              f'FENESTRA output readback mismatch: {name}')
        exported.append(dict(name=name, bytes=spec['bytes'], sha256=spec['sha256']))
    return exported


def apply_overlay(eg, version, tag, variant=FEATURE_ID):
    """Apply the selected V71.7 overlay onto stock C3.11 EG and stamp identity/build_id/CRC."""
    spec = variant_spec(variant)
    meta = load_meta(variant)
    _need(len(eg) == EG_BYTES and _sha(eg) == meta['stock_eg_sha256'],
          'Incompatible input: exact original C3.11 EG required')
    ver_words = public_words(version)
    _need(bool(re.fullmatch(r'[a-z][0-9]', tag)), 'Tag must be a lowercase letter and digit')
    fenestra = verify_fenestra_assets(meta) if spec['has_fenestra'] else {}
    spans = load_spans(meta, variant=variant)

    out = bytearray(eg)
    for off, chunk in spans:
        out[off:off + len(chunk)] = chunk

    ident = f'{version}.{tag}'.encode('ascii')
    out[CODE_VERSION_AT:CODE_VERSION_AT + 12] = ver_words
    out[RUNTIME_ID_AT:RUNTIME_ID_AT + 8] = ident
    out[TRAILER_ID_AT:TRAILER_ID_AT + 8] = ident
    if spec['stamp_version_str']:
        out[VERSION_STR_AT:VERSION_STR_AT + 5] = version.encode('ascii')

    # Restamp Bootguard build_id over main (eg[:-2]) with build_id field zeroed.
    out[BUILD_ID_AT:BUILD_ID_AT + 4] = b'\x00\x00\x00\x00'
    build_id = compute_build_id(memoryview(out)[:-2])
    out[BUILD_ID_AT:BUILD_ID_AT + 4] = struct.pack('<I', build_id)

    # Recompute EG CRC-16/CCITT-XMODEM trailer.
    out[CRC16_AT:EG_BYTES] = binascii.crc_hqx(memoryview(out)[:-2], 0).to_bytes(2, 'big')
    result = bytes(out)
    _need(binascii.crc_hqx(result, 0) == 0, f'Invalid final {spec["label"]} payload CRC')

    # Verify all bytes outside declared spans + dynamic sites are untouched.
    all_windows = [(off, off + len(chunk)) for off, chunk in spans] + list(spec['dynamic_sites'])
    end = 0
    for lo, hi in sorted(all_windows):
        _need(end <= lo and result[end:lo] == eg[end:lo],
              f'Change outside declared {spec["label"]} windows')
        end = hi
    _need(result[end:] == eg[end:], f'Unlisted final change in {spec["label"]} overlay')

    info = dict(
        profile_id=spec['profile_id'],
        feature_id=variant,
        version=meta['version'],
        includes_relocated_nfp_v051=True,
        fenestra_free=not spec['has_fenestra'],
        build_id=f'0x{build_id:08x}',
        overlay_file=meta['overlay_file'],
        overlay_sha256=meta['overlay_sha256'],
        span_count=len(spans),
        total_patch_bytes=meta['total_patch_bytes'],
        fenestra_files=fenestra,
    )
    return result, info
