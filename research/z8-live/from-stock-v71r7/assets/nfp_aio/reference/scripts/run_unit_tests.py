#!/usr/bin/env python3
"""Run the unit tests of assets/nfp_aio and print a JSON record.

The record is the `unit_tests` block of integration.json (fix wave 1,
finding M-9): how many tests the loader collected, how many ran, how
many skipped and how many failed.  The tests read two fixtures when
they are present and skip their integrated-image cases otherwise:

  NFP_AIO_BUILD_DIR     the pipeline output directory (default
                        <worktree>/out-aio-f1)
  NFP_AIO_VANILLA_DIR   the vanilla r31 output (default
                        <worktree>/out-p0-b)

Usage (from the worktree root, the Python environment of README.md):

  python3 -B research/z8-live/from-stock-v71r7/assets/nfp_aio/reference/scripts/run_unit_tests.py

The unittest output goes to stderr; the JSON record is the last line
on stdout.  Exit status 0 when no test failed, 1 otherwise.
"""
from __future__ import annotations

import io
import json
import os
import sys
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent
AIO = SCRIPT.parents[1]            # assets/nfp_aio
TESTS = AIO / 'tests'


def main() -> int:
    if str(AIO) not in sys.path:
        sys.path.insert(0, str(AIO))
    loader = unittest.defaultTestLoader
    suite = loader.discover(str(TESTS))
    collected = suite.countTestCases()
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=1).run(suite)
    sys.stderr.write(stream.getvalue())
    skipped = result.skipped
    worktree = AIO.parents[4].resolve()
    build_dir = Path(os.environ.get('NFP_AIO_BUILD_DIR')
                     or worktree / 'out-aio-f1').resolve()
    try:
        build_dir = build_dir.relative_to(worktree)
    except ValueError:
        pass
    record = {
        'command': 'python3 -B research/z8-live/from-stock-v71r7/'
                   'assets/nfp_aio/reference/scripts/run_unit_tests.py',
        'collected': collected,
        'run': result.testsRun - len(skipped),
        'skipped': len(skipped),
        'failed': len(result.failures) + len(result.errors),
        'load_errors': len(loader.errors),
        'skipped_names': sorted(f'{test.id()}: {reason}' for test, reason in skipped),
        'build_dir': str(build_dir),
    }
    print(json.dumps(record))
    return 0 if record['failed'] == 0 and record['load_errors'] == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
