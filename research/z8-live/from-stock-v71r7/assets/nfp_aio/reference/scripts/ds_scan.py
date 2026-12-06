#!/usr/bin/env python3
"""DS record family static full-image scan (Task 10 Step 5; reference/scripts).

Scans the integrated main.main (and the vanilla, stock and fork six-group
references) for every materialization of a DS record family address:
  * 8-byte little-endian literal-pool constants (ldr xN, =value)
  * movz/movk immediate chains (movz #low16 ; movk #0x03d4/0x03d5, lsl #16 ;
    movk #0xa, lsl #32)
  * the 12 Stage 1 RAM init patch payloads

Families:
  DS_5B  [0xA03D5B000, 0xA03D5C000)  prores MOVIE_BLOCK (DS group 12h)
  DS_5C  [0xA03D5C000, 0xA03D5D000)  the DS record family under test
  DS_5D  [0xA03D5D000, 0xA03D5E000)  upper guard band (report only)
  MASK   [0xA03D49D00, 0xA03D49D10)  spaf settings-block mask words

The record of a run is reference/ds-record-scan.md.  The script first ran
from a session directory (/tmp/opencode); fix wave 1 moved it here with
the paths as arguments (finding M-3).  The scan logic is unchanged.

Usage (from the worktree root, the Python environment of README.md):

  python3 -B research/z8-live/from-stock-v71r7/assets/nfp_aio/reference/scripts/ds_scan.py \
      [--build out-aio-f1] [--vanilla out-p0-b] [--fork-package <Z_8_0447.bin>] \
      [--out out-aio-ds-scan]

--fork-package defaults to the fork worktree's six-group package in the
primary checkout (refs/NikonFirmwarePatch/.worktrees/aio-six/build/six/);
without it the fork six-group column is skipped.  The outputs (scan.json
and the printed summary) are session products and stay out of git.
"""
import argparse
import json
import struct
import subprocess
import sys
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN

SCRIPT = Path(__file__).resolve().parent
AIO = SCRIPT.parents[1]                      # assets/nfp_aio
WT = AIO.parents[4]                          # the worktree root


def _primary_checkout() -> Path | None:
    """The primary checkout behind this linked worktree (refs/ lives
    there), the same lookup apply.py uses for the stock package."""
    try:
        common = subprocess.run(
            ['git', '-C', str(WT), 'rev-parse', '--path-format=absolute',
             '--git-common-dir'], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    for parent in Path(common).parents:
        if (parent / 'refs/NikonFirmwarePatch').is_dir():
            return parent
    return None


_ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
_ap.add_argument('--build', type=Path, default=WT / 'out-aio-f1',
                 help='integrated pipeline output (default <worktree>/out-aio-f1)')
_ap.add_argument('--vanilla', type=Path, default=WT / 'out-p0-b',
                 help='vanilla r31 pipeline output (default <worktree>/out-p0-b)')
_ap.add_argument('--fork-package', type=Path,
                 default=None, help='the fork six-group Z_8_0447.bin')
_ap.add_argument('--out', type=Path, default=WT / 'out-aio-ds-scan',
                 help='output directory for scan.json (session product)')
_args = _ap.parse_args()
sys.path.insert(0, str(AIO))
import bundle          # noqa: E402
import contract_runner as runner   # noqa: E402
import relocation      # noqa: E402

BASE = 0x40160000
BUILD = _args.build
VANILLA = _args.vanilla
_primary = _primary_checkout()
FORK_PKG = _args.fork_package or (
    _primary / 'refs/NikonFirmwarePatch/.worktrees/aio-six/build/six/Z_8_0447.bin'
    if _primary else None)
OUT = _args.out
OUT.mkdir(parents=True, exist_ok=True)

MEANING = {
    0xA03D5BFFC: 'prores MOVIE_BLOCK base (DS group 12h, 0x2D0 bytes)',
    0xA03D5C014: 'opengate/quality FILE_TYPE_RAM (DS item 1206)',
    0xA03D5C028: 'prores VALUE_ITEM (WbMovieSameStill, DS type 0)',
    0xA03D5C029: 'prores VALUE_RAM / quality GRADE_RAM (the stored choice)',
    0xA03D5C02A: 'prores STASH_RAM (VALUE_ITEM +2, ProRes clip grade)',
    0xA03D5C02B: 'opengate OG_FLAG (not a DS item, open-gate flag)',
    0xA03D5C0AD: 'anamorphic AP1 setting byte',
    0xA03D5C0AE: 'opengate OG_MEM (DS item 122C +2/+3, N-RAW mode bits)',
    0xA03D5C0DD: 'log LOG_TYPE byte',
    0xA03D5C269: 'H.265 tier byte (DS item 0x1257 +1, z8h265/z8quality TIER)',
    0xA03D5C26A: 'DS item 0x1257 active record +2 (video-orientation only)',
    0xA03D5C274: 'opengate SIZE_RAM (DS item 125A)',
    0xA03D5C27C: 'opengate RATE_RAM (DS item 125C)',
    0xA03D5C53A: 'DS 0x1257 bank A storage +2 (video-orientation only)',
    0xA03D5C80A: 'DS 0x1257 bank B storage +2 (video-orientation only)',
    0xA03D5CADA: 'DS 0x1257 bank C storage +2 (video-orientation only)',
    0xA03D5CDAA: 'DS 0x1257 bank D storage +2 (video-orientation only)',
    0xA03D49D04: 'spaf settings-block mask base',
    0xA03D49D08: 'spaf mask photo word',
    0xA03D49D0C: 'spaf mask video word',
}

FAMILY = [
    ('DS_5B', 0xA03D5B000, 0xA03D5C000),
    ('DS_5C', 0xA03D5C000, 0xA03D5D000),
    ('DS_5D', 0xA03D5D000, 0xA03D5E000),
    ('MASK', 0xA03D49D00, 0xA03D49D10),
]


def family_of(value):
    for name, lo, hi in FAMILY:
        if lo <= value < hi:
            return name
    return None


def scan_literals(data):
    """8-byte LE literal constants in the four families.

    Every family member has the form 0x0000_000A_03Dn_xxxx with n in
    {4, 5}: fixed trailing bytes D4/03/0A/00/00/00 (MASK) or D5/03/0A/
    00/00/00 (5B/5C/5D).  Scan the 6-byte fixed tail, then read back the
    full 8-byte value.
    """
    hits = []
    for tail in (b'\xd5\x03\x0a\x00\x00\x00', b'\xd4\x03\x0a\x00\x00\x00'):
        start = 0
        while True:
            at = data.find(tail, start)
            if at < 0:
                break
            start = at + 1
            if at < 2:
                continue
            value = struct.unpack_from('<Q', data, at - 2)[0]
            fam = family_of(value)
            if fam:
                hits.append((at - 2, value, fam))
    return sorted(hits)


MOVK_03D_TAIL = b'\x7a\xa0\xf2'      # movk xN, #0x03d0..0x03df, lsl #16 (64-bit)
MOVK_03D_TAIL_W = b'\x7a\xa0\x72'    # movk wN, #0x03d0..0x03df, lsl #16 (32-bit)
MOVZ_03D_TAIL = b'\x7a\xa0\xd2'      # movz xN, #0x03d0..0x03df, lsl #16

cs = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)


def decode_chains(data, base_off=0):
    """movz/movk chains that materialize a family address.

    Finds every 4-byte-aligned movk/movz whose imm16 is 0x03d4 or 0x03d5
    with hw=1 (lsl #16), then simulates the destination register over a
    window around it (16 instructions back, 8 forward) to recover the
    materialized constant.  MOVZ opc=10, MOVN opc=01, MOVK opc=11.
    """
    cand = []
    for tail in (MOVK_03D_TAIL, MOVZ_03D_TAIL):
        start = 0
        while True:
            at = data.find(tail, start)
            if at < 0:
                break
            start = at + 1
            off = at - 1              # word start (byte0 was matched -1)
            if off % 4 or off < 0:
                continue
            word = struct.unpack_from('<I', data, off)[0]
            imm16 = (word >> 5) & 0xFFFF
            if imm16 in (0x03D4, 0x03D5) and ((word >> 21) & 3) == 1:
                cand.append(off)
    hits = []
    for off in sorted(set(cand)):
        reg = struct.unpack_from('<I', data, off)[0] & 0x1F
        lo = max(0, off - 64)
        hi = min(len(data), off + 36)
        val, seeded = None, False
        for woff in range(lo, hi, 4):
            word = struct.unpack_from('<I', data, woff)[0]
            if (word & 0x1F) != reg:
                continue
            sf = word >> 31
            op = (word >> 29) & 3
            hw = (word >> 21) & 3
            imm16 = (word >> 5) & 0xFFFF
            if op == 2:                                   # MOVZ
                val = imm16 << (16 * hw)
                seeded = True
            elif op == 1:                                 # MOVN
                val = (~(imm16 << (16 * hw))) & ((1 << 64) - 1 if sf else 0xFFFFFFFF)
                seeded = True
            elif op == 3:                                 # MOVK
                val = (val or 0) | (imm16 << (16 * hw))
            else:
                val, seeded = None, False                 # clobbered
            if val is not None and not sf:
                val &= 0xFFFFFFFF
            fam = family_of(val) if val is not None else None
            if fam and woff >= off and seeded:
                hits.append((woff, val, fam))
    return sorted(set(hits))


def load_all():
    ctx = runner.load_context(BUILD, VANILLA)
    integrated = (BUILD / 'main.main').read_bytes()
    if FORK_PKG is not None and FORK_PKG.is_file():
        fork_eg = bundle.extract_eg(FORK_PKG.read_bytes())
        fork_main = fork_eg[:bundle.MAIN_BYTES]
    else:
        print(f'fork six-group package not found ({FORK_PKG}): that column is skipped')
        fork_main = None
    collected, _detail, _rows, placements = bundle.collect(ctx.eg)
    return ctx, integrated, fork_main, collected, placements


def owner_regions_integrated(ctx):
    """(name, lo, hi) MAIN-relative windows for attribution."""
    out = []
    for name, record in ctx.windows['units'].items():
        lo = int(record['base'], 16) - BASE
        out.append((f"unit:{name}/{record.get('placement_source', 'units_relocated')}",
                    lo, lo + record['bytes']))
    for name, lo, hi in ctx.regions:
        out.append((f'fenestra:{name}', lo - BASE, hi - BASE))
    for edit in ctx.edits:
        out.append((f"edit:{edit.get('purpose', '?')}", edit['offset'], edit['end']))
    return out


def owner_regions_fork(placements, unmapped_edits):
    out = []
    for p in placements:
        out.append((f"unit:{p['unit']}", p['base'] - BASE, p['end'] - BASE))
    for edit in unmapped_edits:
        out.append((f"edit:{edit.get('purpose', '?')}", edit['offset'], edit['end']))
    return out


def attribute(offset, regions):
    best = None
    for name, lo, hi in regions:
        if lo <= offset < hi:
            if best is None or (hi - lo) < (best[2] - best[1]):
                best = (name, lo, hi)
    return best[0] if best else 'stock/unattributed'


def scan_image(tag, data, regions):
    lits = scan_literals(data)
    chains = decode_chains(data)
    rows = []
    for off, value, fam in lits:
        rows.append(dict(where=tag, offset=off, va=hex(BASE + off), kind='literal8',
                         family=fam, value=hex(value), owner=attribute(off, regions)))
    for off, value, fam in chains:
        rows.append(dict(where=tag, offset=off, va=hex(BASE + off), kind='movz_movk',
                         family=fam, value=hex(value), owner=attribute(off, regions)))
    return rows


def main():
    ctx, integrated, fork_main, unmapped, placements = load_all()

    regions_int = owner_regions_integrated(ctx)
    regions_fork = owner_regions_fork(placements, unmapped)
    regions_flat = []           # stock/vanilla: no owners

    rows = []
    rows += scan_image('integrated', integrated, regions_int)
    rows += scan_image('vanilla', ctx.vanilla, regions_flat)
    rows += scan_image('stock', ctx.stock, regions_flat)
    if fork_main is not None:
        rows += scan_image('fork-six', fork_main, regions_fork)

    # edit set scan (mapped edits + relocated unit files)
    edit_rows = []
    for edit in ctx.edits:
        data = edit['new']
        for off, value, fam in scan_literals(data):
            edit_rows.append(dict(edit=edit.get('purpose', '?'), offset=edit['offset'] + off,
                                  va=hex(BASE + edit['offset'] + off), family=fam,
                                  value=hex(value), within='mapped-edit'))
        for off, value, fam in decode_chains(data):
            edit_rows.append(dict(edit=edit.get('purpose', '?'), offset=edit['offset'] + off,
                                  va=hex(BASE + edit['offset'] + off), family=fam,
                                  value=hex(value), within='mapped-edit'))
    units_dir = AIO / 'units_relocated'
    for unit_file in sorted(units_dir.glob('*.unit')):
        data = unit_file.read_bytes()
        record = ctx.windows['units'].get(unit_file.stem)
        lo = int(record['base'], 16) - BASE if record else 0
        for off, value, fam in scan_literals(data):
            edit_rows.append(dict(edit=f'unit:{unit_file.stem}', offset=lo + off,
                                  va=hex(BASE + lo + off), family=fam, value=hex(value),
                                  within='relocated-unit'))
        for off, value, fam in decode_chains(data):
            edit_rows.append(dict(edit=f'unit:{unit_file.stem}', offset=lo + off,
                                  va=hex(BASE + lo + off), family=fam, value=hex(value),
                                  within='relocated-unit'))

    # 12 Stage 1 RAM init patches
    ram_rows = []
    ranges = json.loads((BUILD / 'stage1/stage1-ranges.json').read_text())
    for rp in ranges['ram_init_patches']:
        blob = bytes.fromhex(rp['new_hex'])
        for off, value, fam in scan_literals(blob) + decode_chains(blob):
            ram_rows.append(dict(patch=rp['name'], offset=rp['file_offset'], family=fam,
                                 value=hex(value)))

    (OUT / 'scan.json').write_text(json.dumps(
        dict(image_rows=rows, edit_rows=edit_rows, ram_rows=ram_rows), indent=1))

    # ---------- report ----------
    def counts(tag):
        sel = [r for r in rows if r['where'] == tag]
        by = {}
        for r in sel:
            by.setdefault((r['family'], r['value']), []).append(r)
        return by

    integ, van, stock, fork = counts('integrated'), counts('vanilla'), counts('stock'), counts('fork-six')
    print('=== DS record family scan: owner classes (row-level) ===')
    for tag in ('integrated', 'vanilla', 'stock', 'fork-six'):
        sel = [r for r in rows if r['where'] == tag]
        if not sel and tag == 'fork-six':
            continue
        tot = len(sel)
        fork_owned = [r for r in sel
                      if 'unit:' in r['owner'] or r['owner'].startswith('edit:')]
        stock_owned = tot - len(fork_owned)
        kinds = {}
        for r in sel:
            kinds[r['kind']] = kinds.get(r['kind'], 0) + 1
        fk = {}
        for r in fork_owned:
            fk[r['kind']] = fk.get(r['kind'], 0) + 1
        print(f'   {tag}: {tot} hits {kinds}; stock-owned {stock_owned}, '
              f'fork-owned {len(fork_owned)} {fk or ""}')

    print('\n=== fork-owned hits in the integrated image ===')
    for r in rows:
        if r['where'] == 'integrated' and ('unit:' in r['owner'] or r['owner'].startswith('edit:')):
            note = MEANING.get(int(r['value'], 16), '')
            print(f'   {r["family"]} {r["value"]} at {r["va"]} {r["kind"]:9s} '
                  f'{r["owner"]}  {note}')

    print('\n=== hits of the addresses under test (all four images) ===')
    watch = sorted(set(MEANING))
    tags = [t for t in ('integrated', 'vanilla', 'stock', 'fork-six')
            if any(r['where'] == t for r in rows)]
    for addr in watch:
        line = [f'0x{addr:X}']
        for tag in tags:
            n = sum(1 for r in rows if r['where'] == tag and int(r['value'], 16) == addr)
            line.append(f'{tag}={n}')
        n_edit = sum(1 for r in edit_rows if int(r['value'], 16) == addr)
        line.append(f'edit-set={n_edit}')
        print('   ' + ' '.join(line) + '  ' + MEANING[addr])

    print('\n=== fork-six vs integrated: literal-set differences ===')
    fork_set, integ_set = {}, {}
    for r in rows:
        if r['where'] == 'fork-six':
            fork_set.setdefault((r['family'], int(r['value'], 16)), []).append(r)
        elif r['where'] == 'integrated':
            integ_set.setdefault((r['family'], int(r['value'], 16)), []).append(r)
    diffs = 0
    for key in sorted(set(fork_set) | set(integ_set)):
        a, b = len(fork_set.get(key, [])), len(integ_set.get(key, []))
        if a != b:
            diffs += 1
            print(f'   DIFF {key[0]} {hex(key[1])}: fork-six {a} / integrated {b}')
    if not diffs:
        print('   none: every family literal occurs equally often in both images')

    print('\n=== edit-set hits (mapped edits + relocated units) ===')
    for r in edit_rows:
        print(f'   {r["family"]} {r["value"]} at {r["va"]} ({r["within"]}, {r["edit"]})')
    print(f'\nRAM init patch hits: {ram_rows or "none"}')

    # spaf mask family vs DS_5C family overlap
    spaf_5c = [r for r in rows if r['where'] == 'integrated' and r['family'] == 'DS_5C'
               and 'spaf' in r['owner']]
    nonspaf_mask = [r for r in rows if r['where'] == 'integrated' and r['family'] == 'MASK'
                    and 'spaf' not in r['owner'] and r['owner'] != 'stock/unattributed']
    print(f'\nspaf-owned DS_5C literals in integrated: {len(spaf_5c)} (expect 0)')
    print(f'non-spaf, non-stock MASK literals in integrated: {len(nonspaf_mask)}')
    for r in nonspaf_mask:
        print(f'   {r["va"]} {r["value"]} {r["owner"]}')


if __name__ == '__main__':
    main()
