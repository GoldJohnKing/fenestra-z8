#!/usr/bin/env python3
"""Prepare the z8-qemu smoke card: FENESTRA/ plus CUSTOM_SOUND/<wav>.

Direct exFAT metadata write on a sparse copy of the z8-qemu blank 8 GiB
MBR/exFAT template (no mount, no root).  Layout and checksum logic follow
refs/Fenestra-Z8-C311-source/scripts/inject_exfat.py (same repository
family), extended to two directories:

  root dir (cluster 4)  : volume label, bitmap, upcase, then FENESTRA and
                          CUSTOM_SOUND entry sets
  cluster 5            : FENESTRA/ directory, empty, FAT chain
  cluster 6            : CUSTOM_SOUND/ directory, one 96-byte entry set
  cluster 7..          : file data, one contiguous run, NoFatChain
  FAT                  : 0xFFFFFFFF for every allocated cluster
  bitmap               : one bit per allocated cluster

Usage:

  python3 make_smoke_card.py --z8-qemu <z8-qemu> --card <card.raw> \
      --wav <wav> --receipt <receipt.json> [--template <blank.raw>]

--template defaults to <z8-qemu>/.local/blank-card.raw, the shared blank
template tools/make_card.py writes.  The script needs the z8-qemu tools
directory (copy_card, virtual_card, virtual_recording_card,
inspect_card_volume, virtual_exfat_file) and fsck.exfat.

The script first ran from a session directory as make_task10_card.py
with the worktree path and the template hard-coded; fix wave 1 moved it
here with them as arguments, the card logic unchanged (finding M-3).
"""
import argparse
import hashlib
import json
import struct
import subprocess
import sys
import time
from pathlib import Path

END_OF_CHAIN = 0xFFFFFFFF
parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
parser.add_argument('--z8-qemu', type=Path, required=True,
                    help='the z8-qemu repository (its tools/ and .local/)')
parser.add_argument('--card', type=Path, required=True)
parser.add_argument('--wav', type=Path, required=True)
parser.add_argument('--receipt', type=Path, required=True)
parser.add_argument('--template', type=Path, default=None,
                    help='blank card template (default '
                         '<z8-qemu>/.local/blank-card.raw)')
args = parser.parse_args()
Z8Q = args.z8_qemu.resolve()

sys.path.insert(0, str((Z8Q / 'tools').resolve()))
from copy_card import copy_card                     # noqa: E402
from virtual_card import validate as validate_card  # noqa: E402
from virtual_recording_card import extents           # noqa: E402
from inspect_card_volume import catalog             # noqa: E402
from virtual_exfat_file import VirtualExfatFile     # noqa: E402

UPCASE = []


def name_hash(name):
    """exFAT NameHash (spec 7.4.3), as verified in inject_exfat.py."""
    value = 0
    for char in name.upper():
        code = ord(char)
        code = UPCASE[code] if code < len(UPCASE) else code
        for byte in (code & 0xFF, code >> 8):
            value = ((((value << 15) | (value >> 1)) & 0xFFFF) + byte) & 0xFFFF
    return value


def set_checksum(group):
    value = 0
    for index, byte in enumerate(group):
        if index in (2, 3):
            continue
        value = (((value >> 1) | ((value & 1) << 15)) + byte) & 0xFFFF
    return value


def entry_set(name, attributes, flags, first_cluster, length):
    utf16 = name.encode('utf-16le')
    names = [utf16[i:i + 30] for i in range(0, len(utf16), 30)]
    stream = bytearray(32)
    stream[0] = 0xC0
    stream[1] = flags
    stream[3] = len(name)
    struct.pack_into('<H', stream, 4, name_hash(name))
    struct.pack_into('<Q', stream, 8, length)
    struct.pack_into('<I', stream, 20, first_cluster)
    struct.pack_into('<Q', stream, 24, length)
    group = bytearray(32)
    group[0] = 0x85
    group[1] = 1 + len(names)
    struct.pack_into('<H', group, 4, attributes)
    group += stream
    for piece in names:
        entry = bytearray(32)
        entry[0] = 0xC1
        entry[2:2 + len(piece)] = piece
        group += entry
    struct.pack_into('<H', group, 2, set_checksum(group))
    if set_checksum(group) != struct.unpack_from('<H', group, 2)[0]:
        raise AssertionError('entry checksum did not verify')
    return bytes(group)


# 1. Geometry from the blank template.
template = args.template if args.template is not None \
    else Z8Q / '.local/blank-card.raw'
with template.open('rb') as reader:
    mbr = reader.read(512)
    if mbr[510:] != b'\x55\xaa' or mbr[450] != 7:
        raise SystemExit('template card: expected one MBR exFAT partition')
    partition = struct.unpack_from('<I', mbr, 454)[0] * 512
    partition_bytes = struct.unpack_from('<I', mbr, 458)[0] * 512
    reader.seek(partition)
    boot = reader.read(512)
    fat_offset, fat_length, heap, cluster_count, root = struct.unpack_from('<IIIII', boot, 80)
    cluster = 1 << (boot[108] + boot[109])
    reader.seek(partition + heap * 512)
    heap_head = reader.read(2 * cluster)
    reader.seek(partition + fat_offset * 512)
    fat = bytearray(reader.read(cluster_count * 4 + 8))
    reader.seek(partition + heap * 512 + (root - 2) * cluster)
    root_dir = bytearray(reader.read(cluster))
    upcase_cluster = struct.unpack_from('<I', root_dir, 96 + 20)[0]
    upcase_length = struct.unpack_from('<Q', root_dir, 96 + 24)[0]
    reader.seek(partition + heap * 512 + (upcase_cluster - 2) * cluster)
    upcase_bytes = reader.read(upcase_length)
UPCASE = list(struct.unpack('<%dH' % (len(upcase_bytes) // 2), upcase_bytes)) \
    + list(range(0x10000))

bitmap = bytearray(heap_head[:cluster_count // 8])
if bitmap[:4] != b'\x07\x00\x00\x00' or any(bitmap[4:]):
    raise SystemExit('template card is not blank: allocation bitmap has unexpected bits')
if any(fat[5 * 4:]) or struct.unpack_from('<3I', fat, 8) != (END_OF_CHAIN,) * 3:
    raise SystemExit('template card FAT is not blank')
if any(root_dir[128:]):
    raise SystemExit('template card root directory has entries after the system entries')

# 2. Layout: FENESTRA (empty) at root+1, CUSTOM_SOUND at root+2, file at root+3.
wav_bytes = args.wav.read_bytes()
if len(wav_bytes) > cluster:
    raise SystemExit('wav needs more than one cluster')
fen_dir, cus_dir, file_cluster = root + 1, root + 2, root + 3
last_cluster = file_cluster
if last_cluster >= cluster_count + 2:
    raise SystemExit('files do not fit the volume')

root_dir[128:128 + 96] = entry_set('FENESTRA', 0x0010, 0x01, fen_dir, cluster)
root_dir[224:224 + 96] = entry_set('CUSTOM_SOUND', 0x0010, 0x01, cus_dir, cluster)
cus_entries = entry_set('test.wav', 0x0020, 0x03, file_cluster, len(wav_bytes))
if len(cus_entries) > cluster:
    raise SystemExit('CUSTOM_SOUND entries need more than one cluster')

for c in range(2, last_cluster + 1):
    struct.pack_into('<I', fat, c * 4, END_OF_CHAIN)
    bitmap[(c - 2) // 8] |= 1 << ((c - 2) % 8)

# 3. Sparse copy of the template, then write metadata and file bytes.
if args.card.exists() or args.receipt.exists():
    raise SystemExit('refusing to overwrite ' + str(args.card) + ' or ' + str(args.receipt))
args.card.parent.mkdir(parents=True, exist_ok=True)
copy_card(template, args.card)
with args.card.open('r+b') as card:
    def write(offset, data):
        card.seek(partition + offset)
        card.write(data)
    write(fat_offset * 512, fat[:last_cluster * 4 + 4])
    write(heap * 512, bitmap[:last_cluster // 8 + 1])
    write(heap * 512 + (root - 2) * cluster + 128, root_dir[128:320])
    write(heap * 512 + (cus_dir - 2) * cluster, cus_entries)
    write(heap * 512 + (file_cluster - 2) * cluster, wav_bytes)
    card.flush()

# 4. Validate: run_native's card check, catalog, fsck, readback hash.
receipt = dict(schema='aio-smoke-card/v1',
               method='direct exFAT metadata write on the blank template',
               template=str(template), card=str(args.card.resolve()),
               wav=dict(path=str(args.wav), bytes=len(wav_bytes),
                        sha256=hashlib.sha256(wav_bytes).hexdigest()),
               partition_offset=partition, cluster_bytes=cluster,
               root_cluster=root, fenestra_cluster=fen_dir,
               custom_sound_cluster=cus_dir, wav_first_cluster=file_cluster,
               allocated_clusters=last_cluster - 1)
validate_card(args.card)
listing = catalog(args.card, base=partition)
receipt['catalog'] = listing['files']
listed = sorted(r['path'] for r in listing['files'])
expected = sorted(['FENESTRA', 'CUSTOM_SOUND', 'CUSTOM_SOUND/test.wav'])
if listed != expected:
    raise SystemExit('catalog lists ' + repr(listed))
reader = VirtualExfatFile(args.card, 'CUSTOM_SOUND/test.wav')
try:
    data = reader.read_at(0, reader.size)
finally:
    reader.close()
digest = hashlib.sha256(data).hexdigest()
receipt['readback'] = dict(path='CUSTOM_SOUND/test.wav', bytes=len(data),
                           sha256=digest, matches_source=digest == receipt['wav']['sha256'])
print(f'card test.wav readback {len(data)} B {digest} '
      f"match={receipt['readback']['matches_source']}")
view = args.card.with_name(args.card.stem + '-fsck-volume.raw')
with args.card.open('rb', buffering=0) as source, view.open('xb') as target:
    target.truncate(partition_bytes)
    for start, end in extents(source, args.card.stat().st_size):
        first, last = max(start, partition), min(end, partition + partition_bytes)
        while first < last:
            source.seek(first)
            data = source.read(min(last - first, 1024 * 1024))
            target.seek(first - partition)
            target.write(data)
            first += len(data)
checked = subprocess.run(['fsck.exfat', '-n', str(view)], text=True, capture_output=True)
view.unlink()
receipt['fsck'] = dict(exit=checked.returncode, output=(checked.stdout + checked.stderr).strip())
print('fsck.exfat -n:', receipt['fsck']['output'].replace('\n', ' | '))
receipt['built_at'] = time.strftime('%Y-%m-%dT%H:%M:%S%z')
args.receipt.write_text(json.dumps(receipt, indent=2) + '\n')
print('card', args.card, 'allocated', args.card.stat().st_blocks * 512,
      'bytes; clusters 2..%d allocated' % last_cluster)
if checked.returncode != 0 or not receipt['readback']['matches_source']:
    raise SystemExit('card verification failed')
