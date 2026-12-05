#!/usr/bin/env python3
"""Snapshot the fork's six-group compose closure into assets/nfp_aio/vendor/.

The closure is the fork tree the vendored features.compose() walks at build
time: features.py, patch.py, every z8* package, and resources/ (the frozen
compiled.json recipes plus the 28 prebuilt unit blobs).  firmware/, tests/,
tools/ and the release files stay out.

Two git facts shape this script (checked against both repositories):

* The 28 resources/*.bin prebuilt units are gitignored in the fork, so they
  never ride a commit.  The fork instead pins them inside the frozen
  recipes (resources/compiled.json records each blob's size and sha256).
* This repository's .gitignore carries the same *.bin rule (plus build/),
  so the Python and JSON halves of the vendor tree are committed here
  while the 35 .bin blobs (28 resources plus the 7 carried z8spaf/data
  bytes) exist only on disk.

vendor.lock.json closes that gap the way the sp-af vendor precedent did:
the lock is committed and records the source commit plus the sha256 and
size of every copied file, so a re-vendor regenerates it and any drift --
in the fork source or in the on-disk vendor tree -- fails verification.

Subcommands:

  run      Copy the closure from a fork worktree into the vendor directory
           and (re)write vendor.lock.json.  The source worktree must be
           clean; this is the re-vendor path and the lock is its output.
  prepare  Copy the closure from a fork worktree into the vendor directory,
           then verify it against the committed lock.  This is the
           fresh-clone path: it restores the gitignored .bin blobs and
           refuses any byte that drifted from the locked snapshot.
  verify   Verify the on-disk vendor directory against the lock (presence,
           size, sha256; extra files fail).  No source worktree needed.

Examples (from research/z8-live/from-stock-v71r7/):

  python assets/nfp_aio/vendor_snapshot.py run \
      --src /home/gjk/git-repos/Nikon_Z8_RE/refs/NikonFirmwarePatch/.worktrees/aio-six \
      --out assets/nfp_aio/vendor

  python assets/nfp_aio/vendor_snapshot.py prepare --src <fork worktree>
  python assets/nfp_aio/vendor_snapshot.py verify
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

SCHEMA = 'fenestra.nfp-aio-vendor/v1'
REPOSITORY = 'https://github.com/GoldJohnKing/NikonFirmwarePatch.git'
UPSTREAM = 'https://github.com/XinmiaoZhao/NikonFirmwarePatch.git'
LICENSE = 'GPL-3.0-only'
SOURCE_BRANCH = 'feature/aio-six'

# The compose closure, verbatim from the integration plan.  Order is the
# lock's "closure" listing; directories are walked by git ls-files.
CLOSURE = (
    'features.py',
    'patch.py',
    'z8patch',
    'z8opengate',
    'z8anamorphic',
    'z8prores',
    'z8h265',
    'z8quality',
    'z8log',
    'z8precapture',
    'z8pixelshift',
    'z8heif',
    'z8area',
    'z8shuttersound',
    'z8spaf',
    'z8videoorientation',
    'resources',
)

# Guards for the wipe-and-copy: the closure must always contain the frozen
# recipe metadata and one prebuilt blob per compiled unit.
REQUIRED_FILES = ('features.py', 'patch.py', 'resources/compiled.json',
                  'resources/combinations.json')


def die(message: str) -> None:
    raise SystemExit(f'vendor_snapshot.py: {message}')


def git(src: Path, *args: str) -> str:
    result = subprocess.run(['git', '-C', str(src), *args],
                            capture_output=True, text=True)
    if result.returncode != 0:
        die(f'git {" ".join(args)} failed in {src}: {result.stderr.strip()}')
    return result.stdout


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def closure_files(src: Path) -> list[str]:
    """Relative paths of every closure file: git-tracked files under the
    closure paths plus the gitignored resources/*.bin prebuilt blobs."""
    tracked = git(src, 'ls-files', '-z', '--', *CLOSURE).split('\0')
    tracked = [p for p in tracked if p]
    blobs = sorted(p.relative_to(src).as_posix()
                   for p in (src / 'resources').glob('*.bin'))
    files = sorted(set(tracked) | set(blobs))
    for required in REQUIRED_FILES:
        if required not in files:
            die(f'closure from {src} is missing {required}')
    units = json.loads((src / 'resources/compiled.json').read_text())['units']
    missing = [f'resources/{name}.bin' for name in units
               if f'resources/{name}.bin' not in files]
    if missing:
        die(f'closure from {src} lacks prebuilt blobs for units: {missing}')
    return files


def check_clean(src: Path) -> None:
    dirty = git(src, 'status', '--porcelain')
    if dirty:
        die(f'source worktree {src} is not clean:\n{dirty}')


def copy_closure(src: Path, out: Path, files: list[str]) -> None:
    """Wipe and rebuild the vendor directory (stale files must not linger)."""
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for rel in files:
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src / rel, target)


def hash_tree(out: Path, files: list[str]) -> dict[str, dict]:
    return {rel: {'sha256': sha256_bytes((out / rel).read_bytes()),
                  'bytes': (out / rel).stat().st_size}
            for rel in files}


def lock_path(args: argparse.Namespace) -> Path:
    if args.lock:
        return Path(args.lock)
    out = Path(args.out)
    return out.parent / f'{out.name}.lock.json'


def write_lock(src: Path, out: Path, files: list[str], lock: Path) -> None:
    payload = {
        'schema': SCHEMA,
        'repository': REPOSITORY,
        'upstream': UPSTREAM,
        'source_commit': git(src, 'rev-parse', 'HEAD').strip(),
        'source_branch': SOURCE_BRANCH,
        'license': LICENSE,
        'closure': list(CLOSURE),
        'file_count': len(files),
        'files': hash_tree(out, files),
    }
    lock.write_text(json.dumps(payload, indent=2, sort_keys=True) + '\n',
                    encoding='utf-8')


def verify_tree(out: Path, lock: Path) -> list[str]:
    """Return a list of human-readable problems; empty means verified."""
    if not lock.is_file():
        return [f'lock file missing: {lock}']
    payload = json.loads(lock.read_text())
    if payload.get('schema') != SCHEMA:
        return [f'unexpected lock schema: {payload.get("schema")!r}']
    problems = []
    locked = payload['files']
    for rel, pin in sorted(locked.items()):
        path = out / rel
        if not path.is_file():
            problems.append(f'missing: {rel}')
            continue
        data = path.read_bytes()
        if len(data) != pin['bytes']:
            problems.append(f'size differs: {rel} ({len(data)} != {pin["bytes"]})')
        elif sha256_bytes(data) != pin['sha256']:
            problems.append(f'sha256 differs: {rel}')
    expected = set(locked)
    actual = {p.relative_to(out).as_posix() for p in out.rglob('*')
              if p.is_file() and '__pycache__' not in p.parts}
    for rel in sorted(actual - expected):
        problems.append(f'unexpected extra file: {rel}')
    return problems


def report_verification(problems: list[str]) -> None:
    if problems:
        print(f'{len(problems)} problem(s):', file=sys.stderr)
        for problem in problems:
            print(f'  - {problem}', file=sys.stderr)
        raise SystemExit(1)
    print('vendor tree verified against the lock')


def cmd_run(args: argparse.Namespace) -> None:
    src = Path(args.src).resolve()
    out = Path(args.out).resolve()
    check_clean(src)
    files = closure_files(src)
    copy_closure(src, out, files)
    lock = lock_path(args).resolve()
    write_lock(src, out, files, lock)
    print(f'vendored {len(files)} files from {src} ({git(src, "rev-parse", "HEAD").strip()})')
    print(f'vendor tree: {out}')
    print(f'lock file:  {lock}')


def cmd_prepare(args: argparse.Namespace) -> None:
    src = Path(args.src).resolve()
    out = Path(args.out).resolve()
    lock = lock_path(args).resolve()
    if not lock.is_file():
        die(f'lock file missing: {lock}; run "run" once on the snapshot source')
    check_clean(src)
    files = closure_files(src)
    copy_closure(src, out, files)
    report_verification(verify_tree(out, lock))


def cmd_verify(args: argparse.Namespace) -> None:
    out = Path(args.out).resolve()
    lock = lock_path(args).resolve()
    report_verification(verify_tree(out, lock))


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Snapshot / prepare / verify the nfp_aio vendor tree')
    sub = parser.add_subparsers(dest='command', required=True)

    def add_common(p: argparse.ArgumentParser) -> None:
        p.add_argument('--out', default=str(HERE / 'vendor'),
                       help='vendor directory (default: %(default)s)')
        p.add_argument('--lock', default=None,
                       help='lock file (default: <out>.lock.json)')

    p_run = sub.add_parser('run', help='copy the closure and write the lock')
    p_run.add_argument('--src', required=True,
                       help='fork worktree to snapshot (must be clean)')
    add_common(p_run)
    p_run.set_defaults(func=cmd_run)

    p_prepare = sub.add_parser(
        'prepare', help='re-extract the closure from a fork worktree and verify the lock')
    p_prepare.add_argument('--src', required=True, help='fork worktree to extract from')
    add_common(p_prepare)
    p_prepare.set_defaults(func=cmd_prepare)

    p_verify = sub.add_parser(
        'verify', help='verify the on-disk vendor tree against the lock')
    add_common(p_verify)
    p_verify.set_defaults(func=cmd_verify)

    args = parser.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()
