#!/usr/bin/env python3
"""Cut the MAIN payload of an integrated package for z8-qemu.

The z8-qemu runners take the MAIN module as a bare file (`.bi`).  This
script derives it from a packed `Z_8_0416.bin` the way
docs/z8-qemu/firmware.md section 4 does for the stock package:

  1. decrypt the package with nikon-fw-key-tool/decrypt_firmware.py
     (it checks the five module CRCs and the package CRC);
  2. read the module directory of the decrypted body: body 0x20 holds
     [BE32 count][BE32 directory size], then count times
     [16-byte name][BE32 body-relative offset][BE32 length];
  3. cut the `eg2070_*` module (the MAIN) at body + offset, without its
     two trailing CRC bytes;
  4. check the module CRC over the bytes with the CRC, the payload
     length (81,807,709 B) and the payload SHA-256 against the
     `main.main` of the build directory;
  5. write the payload under the name z8-qemu loads.

Usage (from the worktree root, the Python environment of README.md):

  python3 research/z8-live/from-stock-v71r7/assets/nfp_aio/reference/scripts/cut_main_payload.py \\
      --package <out dir>/Z_8_0416.bin --main <out dir>/main.main \\
      --dec z8-qemu/.local/firmware/Z_8_0416.dec \\
      --out z8-qemu/.local/firmware/MAIN_0416p0.bi \\
      --python z8-qemu/.local/venv/bin/python

--python is the interpreter that has NumPy for decrypt_firmware.py
(the z8-qemu .local venv).  Existing outputs need --force.  The keys
stay where firmware.md puts them (z8-qemu/.local/keys/key.json); this
script reads that file only through decrypt_firmware.py.
"""
from __future__ import annotations

import argparse
import binascii
import hashlib
import struct
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent
# <worktree>/research/z8-live/from-stock-v71r7/assets/nfp_aio/reference/scripts
WORKTREE = SCRIPT.parents[6]
MAIN_BYTES = 81807709
BODY = 0x20          # bytes of plaintext header before the body
TABLE = 0x20         # module directory offset within the body


def primary_checkout() -> Path | None:
    """The main repository above this worktree: the directory that
    holds z8-qemu/ and nikon-fw-key-tool/.  The fenestra sources are a
    submodule, so the lookup walks up from the common git directory
    until a directory has both (the same walk apply.py and ds_scan.py
    use for the stock package and the fork worktree)."""
    try:
        common = subprocess.run(
            ['git', '-C', str(WORKTREE), 'rev-parse',
             '--path-format=absolute', '--git-common-dir'],
            capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    # The test is on files, not on directory names: the git module
    # directory of a submodule can carry the same name (modules/
    # nikon-fw-key-tool).
    for parent in Path(common).resolve().parents:
        if (parent / 'nikon-fw-key-tool/decrypt_firmware.py').is_file() \
                and (parent / 'z8-qemu/tools').is_dir():
            return parent
    return None


def modules(plain: bytes) -> list[tuple[str, int, int]]:
    """(name, body-relative offset, length with CRC) per directory row."""
    count, dirsize = struct.unpack_from('>II', plain, BODY + TABLE)
    if dirsize != 48 + 32 * count:
        raise SystemExit(f'cut_main_payload: directory size {dirsize} does '
                         f'not match the module count {count}')
    rows = []
    for index in range(count):
        at = BODY + TABLE + 16 + index * 32
        name = plain[at:at + 16].rstrip(b'\0').decode('ascii')
        start, length = struct.unpack_from('>II', plain, at + 16)
        rows.append((name, start, length))
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--package', type=Path, required=True)
    parser.add_argument('--main', type=Path, required=True,
                        help='the build directory\'s main.main')
    parser.add_argument('--dec', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--python', default=sys.executable,
                        help='interpreter with NumPy for decrypt_firmware.py')
    parser.add_argument('--repo', type=Path, default=primary_checkout(),
                        help='the checkout that holds z8-qemu/ and '
                             'nikon-fw-key-tool/ (default: the primary '
                             'checkout behind this worktree)')
    parser.add_argument('--key', type=Path, default=None,
                        help='default <repo>/z8-qemu/.local/keys/key.json')
    parser.add_argument('--force', action='store_true')
    args = parser.parse_args()
    if (args.dec.exists() or args.out.exists()) and not args.force:
        raise SystemExit('cut_main_payload: --dec or --out exists; pass '
                         '--force to replace it')
    if args.repo is None or not (args.repo / 'nikon-fw-key-tool').is_dir():
        raise SystemExit('cut_main_payload: --repo must name the checkout '
                         'that holds nikon-fw-key-tool/ and z8-qemu/')
    if args.key is None:
        args.key = args.repo / 'z8-qemu/.local/keys/key.json'
    tool = args.repo / 'nikon-fw-key-tool/decrypt_firmware.py'
    subprocess.run([args.python, str(tool), '--key', str(args.key),
                    '--firmware', str(args.package), '--out', str(args.dec),
                    *(['--force'] if args.force else [])], check=True)
    plain = args.dec.read_bytes()
    rows = modules(plain)
    main_rows = [row for row in rows if row[0].startswith('eg2070_')]
    if len(main_rows) != 1:
        raise SystemExit(f'cut_main_payload: expected one eg2070_* module, '
                         f'found {rows}')
    name, start, length = main_rows[0]
    with_crc = plain[BODY + start:BODY + start + length]
    if len(with_crc) != length or binascii.crc_hqx(with_crc, 0) != 0:
        raise SystemExit(f'cut_main_payload: the {name} module CRC fails')
    payload = with_crc[:-2]
    if len(payload) != MAIN_BYTES:
        raise SystemExit(f'cut_main_payload: the {name} payload is '
                         f'{len(payload)} B, expected {MAIN_BYTES}')
    digest = hashlib.sha256(payload).hexdigest()
    want = hashlib.sha256(args.main.read_bytes()).hexdigest()
    if digest != want:
        raise SystemExit(f'cut_main_payload: the {name} payload hashes '
                         f'{digest}, the build directory\'s main.main hashes '
                         f'{want}')
    args.out.write_bytes(payload)
    print(f'{name} -> {args.out}: {len(payload)} bytes at body+{start:#x}, '
          f'length {length:#x}, CRC and SHA-256 match main.main ({digest})')
    return 0


if __name__ == '__main__':
    sys.exit(main())
