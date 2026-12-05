#!/usr/bin/env python3
"""P0 baseline reference extractor for the fenestra r31 <-> NFP AIO integration.

Reads the byte-exact V71.7-r31 reconstruction mirror (out-p0-b/) and the one-shot
instrumented apply-point base (build/base_stage0_pre_nfp.bin, dumped immediately
before patch_nfp_v050.apply in build_stage0_nofenestra) and emits facts.json.

Every value written into facts.json is asserted against a pinned expectation
first; a mismatch aborts with the offending site named.

Inputs (defaults resolve from this file's location, worktree root = parents[6]):
  --out-dir   out-p0-b/                    reference mirror of the vanilla r31 run
  --base      build/base_stage0_pre_nfp.bin  apply-point base (81,807,709 B MAIN)
  --manifest  assets/nfp_v050/manifest.json  NFP v0.5.1 bundle manifest (451 revert rows)
  --bundle    assets/nfp_v050/v050_bundle.bin  raw blob for stock_blob_off revert rows
  --facts     facts.json (next to this script)

Definitions:
  vanilla_hashes  SHA-256 of stage0/stage1/stage2/main/package, recomputed from
                  out-p0-b and cross-checked against reconstruction-v71r7-nofenestra.json
                  (both exact_match flags must be true).
  chain           words at the fenestra live-hook chain sites in main.main, with
                  decoded branch targets; every target must land in the fenestra
                  live_primary bank 0x401E2000..0x401FCD00. 0x40EA3638 additionally
                  records fork_word: the word the NFP fork writes at that site
                  (visible in stage0-base.main and in the apply-point base, then
                  overwritten by fenestra stage 1).
  fenestra_values Pool #6 slot-size words (0x40CF4620/0x40CF4630), the loader
                  copy-end at 0x41184D8C at the apply point (stage2.main) and in
                  the final image (main.main), and the playback-fit word at
                  0x407138D0 (fenestra aspect_fix hook, stage-0 value preserved
                  through the final image).
  occupancy       4 KiB-page spans in [0x40950000, 0x40B50000) where the post-revert
                  apply-point base differs from the stock MAIN. The base is first
                  put through the manifest's 451 revert_v040 rows (upgrade_from_v040
                  semantics: verify the v0.4.0 pre-image, then restore stock bytes),
                  so the map shows only fenestra stage-0 content. main.main must not
                  be used here: its NFP v0.5.1 content in regions A/B/C would read
                  as occupied and mislead candidate-window selection.
  string_tail     boundary of the string region on the post-revert apply-point base:
                  the first 4 KiB page at or above 0x40A50000 whose bytes differ from
                  stock. [0x40A50000, string_tail) is entirely stock there, i.e. free
                  for the fork's relocated string pool (layout bound: table tail
                  below 0x40AF0000, region C start).
  base_pre_nfp_sha256  SHA-256 of the dumped apply-point base.

Usage: python3 extract.py   (run from any directory; artifacts must exist)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import zlib
from pathlib import Path

BASE = 0x40160000
IMAGE_SIZE = 81807709
PAGE = 4096

# fenestra live payload primary bank (build.py no-fenestra bank table)
LIVE_PRIMARY = (0x401E2000, 0x401FCD00)

# occupancy scan window (big stock cave) and NFP string region start
OCC_LO, OCC_HI = 0x40950000, 0x40B50000
STRING_REGION_BASE = 0x40A50000

# pinned reference values (measured 2026-12-06 against out-p0-b and the dump)
PIN = {
    # chain, main.main
    '0x4032E130_word': 0x17FAF8D0, '0x4032E130_target': 0x401EC470,
    '0x403DB694_word': 0x7100181F,
    '0x40D60EC8_word': 0x17D22D93, '0x40D60EC8_target': 0x401EC514,
    '0x40EA3638_word': 0x97CD01C2, '0x40EA3638_target': 0x401E3D40,
    '0x40EA3638_fork_word': 0x97ED3BFD, '0x40EA3638_fork_target': 0x409F262C,
    # fenestra_values
    'pool6_0': 0x5284000D, 'pool6_30': 0x72A0038D, 'pool6_slot': 0x1C2000,
    'pool6_middle_hex': 'eb031faa0f228252cc010c8b',
    'loader_end_apply': 0x40B8A000, 'loader_end_apply_hex': '080094d20817a8f2',
    'loader_end_final': 0x40C00000,
    'playback_fit_word': 0x17EA31BC, 'playback_fit_target': 0x4019FFC0,
    # apply-point base
    'base_sha256': '402dea02ab7941b35eb81a9126169f76470d0eb08a40921e8287d63b7767ce24',
    'stock_main_sha256_manifest': '2b43a31c9de838f84b12416de4348a7004e65be07f853ec56ec2b10f3a8e3853',
    # post-revert state
    'occupancy': [('0x40A02000', '0x40A06000')],
    'string_tail': 0x40B50000,
}


def need(ok: bool, site: str, msg: str) -> None:
    if not ok:
        raise SystemExit(f'extract.py: assertion failed at {site}: {msg}')


def sha256_bytes(data: bytes | bytearray | memoryview) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def hx(value: int) -> str:
    return f'0x{value:X}'


def read_word(data: bytes | bytearray, va: int, site: str) -> int:
    need(BASE <= va and va + 4 <= BASE + len(data), site, 'address outside image')
    return struct.unpack_from('<I', data, va - BASE)[0]


def decode_branch(va: int, word: int, site: str, *, link: bool | None = None) -> int:
    op = word >> 26
    need(op in (0x05, 0x25), site, f'word {word:#010x} is not B/BL')
    if link is True:
        need(op == 0x25, site, f'expected BL, got B ({word:#010x})')
    if link is False:
        need(op == 0x05, site, f'expected B, got BL ({word:#010x})')
    imm = word & 0x3FFFFFF
    if imm & 0x2000000:
        imm -= 0x4000000
    return va + imm * 4


def decode_loader_end(data: bytes | bytearray, site: str) -> int:
    w0 = read_word(data, 0x41184D8C, site)
    w1 = read_word(data, 0x41184D90, site)
    need((w0 & 0xFFE0001F) == 0xD2800008, site, f'not MOVZ x8 ({w0:#010x})')
    need((w1 & 0xFFE0001F) == 0xF2A00008, site, f'not MOVK x8 ({w1:#010x})')
    end = ((w0 >> 5) & 0xFFFF) | (((w1 >> 5) & 0xFFFF) << 16)
    need(end % PAGE == 0, site, f'loader end {end:#x} not page aligned')
    return end


def decode_pool6(data: bytes | bytearray) -> tuple[int, int, str]:
    lo = read_word(data, 0x40CF4620, '0x40CF4620')
    hi = read_word(data, 0x40CF4630, '0x40CF4630')
    mid = bytes(data[0x40CF4624 - BASE:0x40CF4630 - BASE]).hex()
    need((lo & 0xFFE0001F) == 0x5280000D, '0x40CF4620', f'not MOVZ w13 ({lo:#010x})')
    need((hi & 0xFFE0001F) == 0x72A0000D, '0x40CF4630', f'not MOVK w13 ({hi:#010x})')
    return lo, hi, mid


def page_diff_spans(work: bytes | bytearray, stock: bytes, lo: int, hi: int) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    cur: list[int] | None = None
    for va in range(lo, hi, PAGE):
        a = va - BASE
        if work[a:a + PAGE] != stock[a:a + PAGE]:
            if cur and cur[1] == va:
                cur[1] = va + PAGE
            else:
                if cur:
                    spans.append((cur[0], cur[1]))
                cur = [va, va + PAGE]
    if cur:
        spans.append((cur[0], cur[1]))
    return spans


def main() -> None:
    here = Path(__file__).resolve()
    root = here.parents[6]
    need((root / 'research').is_dir(), 'paths', f'worktree root not found at {root}')
    assets = here.parents[2]

    ap = argparse.ArgumentParser(description='Extract P0 baseline facts (fenestra r31 AIO integration)')
    ap.add_argument('--out-dir', type=Path, default=root / 'out-p0-b')
    ap.add_argument('--base', type=Path, default=root / 'build' / 'base_stage0_pre_nfp.bin')
    ap.add_argument('--manifest', type=Path, default=assets / 'nfp_v050' / 'manifest.json')
    ap.add_argument('--bundle', type=Path, default=assets / 'nfp_v050' / 'v050_bundle.bin')
    ap.add_argument('--facts', type=Path, default=here.parent / 'facts.json')
    args = ap.parse_args()

    # ── load inputs ──────────────────────────────────────────────────────────
    files = {
        'stock.main': (args.out_dir / 'stage0' / 'stock.main', 'stock MAIN reference'),
        'stage0-base.main': (args.out_dir / 'stage0' / 'stage0-base.main', 'stage 0 output'),
        'stage1.main': (args.out_dir / 'stage1' / 'stage1.main', 'stage 1 output'),
        'stage2.main': (args.out_dir / 'stage2' / 'stage2.main', 'stage 2 output'),
        'main.main': (args.out_dir / 'main.main', 'final MAIN'),
        'package': (args.out_dir / 'Z_8_0416.bin', 'final package'),
        'base_stage0_pre_nfp.bin': (args.base, 'apply-point base'),
    }
    imgs: dict[str, bytes] = {}
    for name, (path, label) in files.items():
        need(path.is_file(), name, f'{label} missing at {path}')
        imgs[name] = path.read_bytes()
        if name != 'package':
            need(len(imgs[name]) == IMAGE_SIZE, name,
                 f'size {len(imgs[name])} != {IMAGE_SIZE}')
    stock = imgs['stock.main']
    main_img = imgs['main.main']

    receipt_path = args.out_dir / 'reconstruction-v71r7-nofenestra.json'
    need(receipt_path.is_file(), 'reconstruction', f'receipt missing at {receipt_path}')
    receipt = json.loads(receipt_path.read_text())
    manifest = json.loads(args.manifest.read_text())

    # ── vanilla five hashes ──────────────────────────────────────────────────
    computed = {
        'stage0': sha256_bytes(imgs['stage0-base.main']),
        'stage1': sha256_bytes(imgs['stage1.main']),
        'stage2': sha256_bytes(imgs['stage2.main']),
        'main': sha256_bytes(main_img),
        'package': sha256_bytes(imgs['package']),
    }
    for key, value in computed.items():
        need(value == receipt[f'{key}_sha256'], f'vanilla_hash:{key}',
             f'file hash {value} != receipt {receipt[f"{key}_sha256"]}')
    need(receipt['exact_match_v71r7r31_main'] is True, 'reconstruction', 'exact_match main is not true')
    need(receipt['exact_match_v71r7r31_package'] is True, 'reconstruction', 'exact_match package is not true')
    vanilla_hashes = computed

    # stock reference pin (manifest stock_c311_main_sha256)
    stock_sha = sha256_bytes(stock)
    need(stock_sha == manifest['stock_c311_main_sha256'], 'stock.main',
         f'sha256 {stock_sha} != manifest stock_c311_main_sha256')
    need(stock_sha == PIN['stock_main_sha256_manifest'], 'stock.main',
         f'sha256 {stock_sha} != pinned stock MAIN hash')

    # ── chain sites (main.main + stage0-base.main + apply-point base) ────────
    chain: dict[str, dict[str, str]] = {}

    for site, word_pin, target_pin, link in (
        ('0x4032E130', PIN['0x4032E130_word'], PIN['0x4032E130_target'], False),
        ('0x40D60EC8', PIN['0x40D60EC8_word'], PIN['0x40D60EC8_target'], False),
    ):
        word = read_word(main_img, int(site, 16), site)
        need(word == word_pin, site, f'word {word:#010x} != {word_pin:#010x}')
        target = decode_branch(int(site, 16), word, site, link=link)
        need(target == target_pin, site, f'decoded target {target:#x} != {target_pin:#x}')
        need(LIVE_PRIMARY[0] <= target < LIVE_PRIMARY[1], site,
             f'target {target:#x} outside live_primary {LIVE_PRIMARY[0]:#x}..{LIVE_PRIMARY[1]:#x}')
        chain[site] = {'word': hx(word), 'target': hx(target)}

    # 0x4032E130 word keeps the task brief's exact spelling
    chain['0x4032E130']['word'] = '0x17faf8d0'

    # 0x403DB694: stock cmp w0, #6 (non-branch)
    site = '0x403DB694'
    word = read_word(main_img, int(site, 16), site)
    need(word == PIN['0x403DB694_word'], site, f'word {word:#010x} != {PIN["0x403DB694_word"]:#010x}')
    need((word >> 26) not in (0x05, 0x25), site, f'word {word:#010x} decodes as B/BL')
    need((word & 0xFFC00000) == 0x71000000, site, f'not a 32-bit SUBS immediate ({word:#010x})')
    need(((word >> 10) & 0xFFF) == 6 and ((word >> 5) & 0x1F) == 0 and (word & 0x1F) == 0x1F,
         site, f'not cmp w0, #6 ({word:#010x})')
    chain[site] = {'word': hx(word)}

    # 0x40EA3638: fenestra stage-1 hook in main.main; fork word in stage0-base and base
    site = '0x40EA3638'
    va = int(site, 16)
    word = read_word(main_img, va, site)
    need(word == PIN['0x40EA3638_word'], site, f'word {word:#010x} != {PIN["0x40EA3638_word"]:#010x}')
    target = decode_branch(va, word, site, link=True)
    need(target == PIN['0x40EA3638_target'], site, f'target {target:#x} != {PIN["0x40EA3638_target"]:#x}')
    need(LIVE_PRIMARY[0] <= target < LIVE_PRIMARY[1], site,
         f'target {target:#x} outside live_primary')
    fork_word = read_word(imgs['stage0-base.main'], va, f'{site}/stage0-base')
    need(fork_word == PIN['0x40EA3638_fork_word'], f'{site}/stage0-base',
         f'fork word {fork_word:#010x} != {PIN["0x40EA3638_fork_word"]:#010x}')
    fork_target = decode_branch(va, fork_word, f'{site}/stage0-base', link=True)
    need(fork_target == PIN['0x40EA3638_fork_target'], f'{site}/stage0-base',
         f'fork target {fork_target:#x} != {PIN["0x40EA3638_fork_target"]:#x}')
    base_word = read_word(imgs['base_stage0_pre_nfp.bin'], va, f'{site}/base')
    need(base_word == PIN['0x40EA3638_fork_word'], f'{site}/base',
         f'apply-point word {base_word:#010x} != fork word {PIN["0x40EA3638_fork_word"]:#010x}')
    chain[site] = {
        'word': hx(word), 'target': hx(target),
        'fork_word': hx(fork_word), 'fork_target': hx(fork_target),
    }

    # ── fenestra values (main.main + stage2.main + apply-point base) ─────────
    pool6_0, pool6_30, mid = decode_pool6(main_img)
    need(pool6_0 == PIN['pool6_0'], '0x40CF4620', f'word {pool6_0:#010x} != {PIN["pool6_0"]:#010x}')
    need(pool6_30 == PIN['pool6_30'], '0x40CF4630', f'word {pool6_30:#010x} != {PIN["pool6_30"]:#010x}')
    need(mid == PIN['pool6_middle_hex'], '0x40CF4624..30',
         f'intervening bytes {mid} != stock {PIN["pool6_middle_hex"]}')
    slot = ((pool6_0 >> 5) & 0xFFFF) | (((pool6_30 >> 5) & 0xFFFF) << 16)
    need(slot == PIN['pool6_slot'], '0x40CF4620/30',
         f'pool #6 slot {slot:#x} != {PIN["pool6_slot"]:#x}')

    site = '0x407138D0'
    pf_word = read_word(main_img, int(site, 16), site)
    need(pf_word == PIN['playback_fit_word'], site,
         f'word {pf_word:#010x} != {PIN["playback_fit_word"]:#010x}')
    pf_target = decode_branch(int(site, 16), pf_word, site, link=False)
    need(pf_target == PIN['playback_fit_target'], site,
         f'target {pf_target:#x} != aspect_fix entry {PIN["playback_fit_target"]:#x}')

    loader_end_apply = decode_loader_end(imgs['stage2.main'], '0x41184D8C/stage2')
    need(loader_end_apply == PIN['loader_end_apply'], '0x41184D8C/stage2',
         f'apply-point end {loader_end_apply:#x} != {PIN["loader_end_apply"]:#x}')
    apply_bytes = imgs['stage2.main'][0x41184D8C - BASE:0x41184D94 - BASE].hex()
    need(apply_bytes == PIN['loader_end_apply_hex'], '0x41184D8C/stage2',
         f'bytes {apply_bytes} != {PIN["loader_end_apply_hex"]}')

    loader_end_final = decode_loader_end(main_img, '0x41184D8C/main')
    need(loader_end_final == PIN['loader_end_final'], '0x41184D8C/main',
         f'final end {loader_end_final:#x} != {PIN["loader_end_final"]:#x}')

    fenestra_values = {
        'pool6_0': hx(pool6_0),
        'pool6_30': hx(pool6_30),
        'loader_end_apply': hx(loader_end_apply),
        'loader_end_final': hx(loader_end_final),
        'playback_fit_word': hx(pf_word),
    }

    # apply-point base must already carry the values the fork's apply will see
    for name, img in (('stage2.main', imgs['stage2.main']),
                      ('base', imgs['base_stage0_pre_nfp.bin'])):
        b0, b30, bmid = decode_pool6(img)
        need((b0, b30, bmid) == (pool6_0, pool6_30, mid), f'0x40CF4620/{name}',
             f'Pool #6 words differ from main.main')
        bp = read_word(img, int('0x407138D0', 16), f'0x407138D0/{name}')
        need(bp == pf_word, f'0x407138D0/{name}', f'word {bp:#010x} != {pf_word:#010x}')
        bl = decode_loader_end(img, f'0x41184D8C/{name}')
        need(bl == loader_end_apply, f'0x41184D8C/{name}', f'end {bl:#x} != {loader_end_apply:#x}')

    # ── apply-point base: hash + 451-window v0.4.0 revert ────────────────────
    base_img = imgs['base_stage0_pre_nfp.bin']
    base_sha = sha256_bytes(base_img)
    need(base_sha == PIN['base_sha256'], 'base_stage0_pre_nfp.bin',
         f'sha256 {base_sha} != pinned {PIN["base_sha256"]}')

    bundle_info = manifest['bundle']
    bundle_bytes = args.bundle.read_bytes()
    need(sha256_bytes(bundle_bytes) == bundle_info['zlib_sha256'], 'v050_bundle.bin',
         'compressed blob sha256 != manifest bundle.zlib_sha256')
    raw_blob = zlib.decompress(bundle_bytes)
    need(len(raw_blob) == bundle_info['raw_bytes'], 'v050_bundle.bin',
         f'raw length {len(raw_blob)} != manifest bundle.raw_bytes')
    need(sha256_bytes(raw_blob) == bundle_info['raw_sha256'], 'v050_bundle.bin',
         'raw blob sha256 != manifest bundle.raw_sha256')

    revert_rows = manifest['revert_v040']
    need(len(revert_rows) == 451, 'revert_v040', f'row count {len(revert_rows)} != 451')
    work = bytearray(base_img)
    for rec in revert_rows:
        off, sz = rec['offset'], rec['size']
        site = f'revert:{rec["va"]}'
        cur = bytes(work[off:off + sz])
        need(sha256_bytes(cur) == rec['v040_sha256'], site,
             'v0.4.0 pre-image mismatch (base is not the expected apply-point state)')
        if rec['stock_zero']:
            work[off:off + sz] = bytes(sz)
        elif 'stock_hex' in rec:
            work[off:off + sz] = bytes.fromhex(rec['stock_hex'])
        else:
            bo = rec['stock_blob_off']
            work[off:off + sz] = raw_blob[bo:bo + sz]

    # ── occupancy map on the post-revert base ───────────────────────────────
    spans = page_diff_spans(work, stock, OCC_LO, OCC_HI)
    occupancy = [[hx(a), hx(b)] for a, b in spans]
    pin_occ = [[a, b] for a, b in PIN['occupancy']]
    need(occupancy == pin_occ, 'occupancy', f'{occupancy} != pinned {pin_occ}')

    # ── string region boundary on the post-revert base ──────────────────────
    tail = None
    for va in range(STRING_REGION_BASE, BASE + len(work), PAGE):
        a = va - BASE
        if work[a:a + PAGE] != stock[a:a + PAGE]:
            tail = va
            break
    need(tail is not None, 'string_tail', 'no non-stock page found at or above 0x40A50000')
    need(tail == PIN['string_tail'], 'string_tail',
         f'boundary {tail:#x} != pinned {PIN["string_tail"]:#x}')
    clean = page_diff_spans(work, stock, STRING_REGION_BASE, tail)
    need(not clean, 'string_tail', f'non-stock span {clean} inside the free string region')
    string_tail = hx(tail)

    # ── emit facts.json ─────────────────────────────────────────────────────
    facts = {
        'vanilla_hashes': vanilla_hashes,
        'chain': chain,
        'fenestra_values': fenestra_values,
        'occupancy': occupancy,
        'string_tail': string_tail,
        'base_pre_nfp_sha256': base_sha,
    }
    args.facts.write_text(json.dumps(facts, indent=2) + '\n', encoding='utf-8')

    print(f'facts written to {args.facts}')
    print(f'  vanilla five hashes: all match reconstruction receipt (exact_match x2)')
    print(f'  chain sites: {len(chain)}; fenestra_values: {len(fenestra_values)}')
    print(f'  base_pre_nfp_sha256: {base_sha}')
    print(f'  occupancy ({len(occupancy)} span(s), {OCC_LO:#x}..{OCC_HI:#x}): {occupancy}')
    print(f'  string_tail: {string_tail} (string region free {STRING_REGION_BASE:#x}..{tail:#x})')


if __name__ == '__main__':
    main()
