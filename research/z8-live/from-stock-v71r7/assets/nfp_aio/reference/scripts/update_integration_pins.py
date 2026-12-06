#!/usr/bin/env python3
"""Update the pins and the verification record of integration.json.

integration.json is the single place that holds the values of the
integrated line (fix wave 1, finding I-5: the documents refer to its
field names and copy no value).  This tool writes those fields from the
artifacts themselves, so nothing is copied by hand:

  --build-dir DIR        the five hashes, build_id, pre_final_main_sha256
                         and pre_final_build_id from the pipeline receipt
                         and stage3/main.json, and the contract.pins block
                         from contract_runner.py --derive (the block is
                         replaced; the tool prints how it differed);
  --contract-report F    verification.contract_runner from the --json
                         output of contract_runner.py;
  --diff-audit-report F  verification.diff_audit from the --json output of
                         diff_audit.py;
  --unit-tests F         verification.unit_tests from the last stdout line
                         of run_unit_tests.py;
  --runs A,B             verification.reproducibility.runs;
  --method TEXT          verification.reproducibility.method;
  --apply-report F       pipeline.stage0_apply_report from an ApplyReport
                         saved as JSON (to_dict()).

Every option is optional; the tool rewrites only what it is given and
keeps the key order of the file.  It never touches hashes when
--build-dir is absent.

Usage (from the worktree root, the Python environment of README.md):

  python3 -B research/z8-live/from-stock-v71r7/assets/nfp_aio/reference/scripts/update_integration_pins.py \\
      --build-dir out-aio-f1 --runs out-aio-f1,out-aio-f2 --method "..." \\
      --contract-report contract.json --diff-audit-report audit.json \\
      --unit-tests tests.jsonl

Exit status 0 when the file was written, 1 on a mistake.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent
AIO = SCRIPT.parents[1]                  # assets/nfp_aio
INTEGRATION = AIO / 'integration.json'
if str(AIO) not in sys.path:
    sys.path.insert(0, str(AIO))


def load(path: Path):
    return json.loads(path.read_text())


def digests(build_dir: Path) -> dict:
    files = {'stage0': 'stage0/stage0-base.main', 'stage1': 'stage1/stage1.main',
             'stage2': 'stage2/stage2.main', 'main': 'main.main',
             'package': 'Z_8_0416.bin'}
    import hashlib
    out = {}
    for key, rel in files.items():
        digest = hashlib.sha256()
        with (build_dir / rel).open('rb') as handle:
            for block in iter(lambda: handle.read(1 << 20), b''):
                digest.update(block)
        out[key] = digest.hexdigest()
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--build-dir', type=Path)
    parser.add_argument('--contract-report', type=Path)
    parser.add_argument('--diff-audit-report', type=Path)
    parser.add_argument('--unit-tests', type=Path)
    parser.add_argument('--apply-report', type=Path)
    parser.add_argument('--runs', help='comma-separated output directories')
    parser.add_argument('--method')
    parser.add_argument('--status', help='the verification.status sentence')
    args = parser.parse_args()
    if not any((args.build_dir, args.contract_report, args.diff_audit_report,
                args.unit_tests, args.apply_report, args.runs, args.method,
                args.status)):
        parser.error('nothing to update: give at least one source')
    data = load(INTEGRATION)

    if args.build_dir:
        import bundle
        import contract_runner as runner
        data['hashes'] = digests(args.build_dir)
        main = (args.build_dir / 'main.main').read_bytes()
        import struct
        data['build_id'] = '0x%08x' % struct.unpack_from(
            '<I', main, bundle.BUILD_ID_VA - bundle.BASE)[0]
        stage3 = load(args.build_dir / 'stage3' / 'main.json')
        data['pre_final_main_sha256'] = stage3['main_sha256']
        data['pre_final_build_id'] = stage3['build_id']
        receipt = load(args.build_dir / 'reconstruction-v71r7-nofenestra.json')
        if (receipt['main_sha256'] != data['hashes']['main']
                or receipt['package_sha256'] != data['hashes']['package']):
            raise SystemExit('update_integration_pins: the pipeline receipt '
                             'disagrees with the files in the build directory')
        derived = runner.derive_pins(args.build_dir)
        committed = data['contract']['pins']
        for key in derived:
            if committed.get(key) != derived[key]:
                print(f'contract.pins.{key} changes:\n  was {committed.get(key)}'
                      f'\n  now {derived[key]}')
        data['contract']['pins'] = derived
        print('hashes:', json.dumps(data['hashes'], indent=1))
        print('build_id', data['build_id'], 'pre_final_build_id',
              data['pre_final_build_id'])

    verification = data.setdefault('verification', {})
    if args.apply_report:
        report = load(args.apply_report)
        data['pipeline']['stage0_apply_report'] = {
            key: report[key] for key in (
                'reverted_windows', 'edits', 'edits_applied', 'edits_skipped',
                'units_placed', 'redirect_rewrites', 'value_scan_flagged',
                'ram_alias_chains', 'ram_alias_literals', 'ram_alias_flagged',
                'stash_materializations') if key in report}
    if args.contract_report:
        report = load(args.contract_report)
        if report.get('status') != 'PASS':
            raise SystemExit('update_integration_pins: the contract report '
                             'is not PASS')
        verification['contract_runner'] = {
            'status': report['status'],
            'substitutions': report['substitutions'],
            'vendored_status': report['vendored']['status'],
            'core_hooks_through_the_vendored_loop':
                report['vendored']['sp-af']['core_hooks'],
            'fenestra_kept_sites': len(report['fenestra_kept_sites']),
            'fork_edits_present': report['fork_edits_present']['present'],
            'fork_edits_skipped_by_rule':
                report['fork_edits_present']['skipped_by_rule'],
            'fork_edits_replaced_by_units_relocated':
                report['fork_edits_present']['replaced_by_units_relocated'],
            'fork_edits_overwritten_by_fenestra':
                report['fork_edits_present']['overwritten_by_fenestra'],
            'guard_a_units': report['guard_a']['units'],
            'cross_region_pointer_fork_edits':
                report['cross_region_pointers']['fork_edits'],
            'cross_region_pointer_fork_units':
                report['cross_region_pointers']['fork_units'],
            'cross_region_pointer_fenestra_regions':
                report['cross_region_pointers']['fenestra_regions'],
            'cross_region_pointer_fenestra_qwords_into_fork_units':
                report['cross_region_pointers']['fenestra_qwords_into_fork_units'],
            'ram_alias_chains': report['ram_alias']['chains'],
            'ram_alias_literals': report['ram_alias']['literals'],
            'ram_alias_flagged': report['ram_alias']['flagged'],
            'q3_stash_value': report['q3_stash']['value'],
            'q3_stash_materializations': {
                'chains': report['q3_stash']['chains'],
                'literals': report['q3_stash']['literals']},
            'q3_stash_vanilla_identical': report['q3_stash']['vanilla_identical'],
            'entry_contract_units': report['entry_contract']['units'],
            'z9_slice_reencoded_bl': report['z9_slice']['reencoded_bl'],
            'z9_slice_internal_branches': report['z9_slice']['internal_branches'],
            'z9_slice_relocated_sha256': report['z9_slice']['relocated_sha256'],
            'stage1_hooks': report['fenestra_readback']['stage1_hooks'],
            'ram_init_patches': report['fenestra_readback']['ram_init_patches'],
            'build_id_preimage': report['build_id_preimage']['pre_build_id'],
        }
    if args.diff_audit_report:
        report = load(args.diff_audit_report)
        if report.get('status') != 'PASS':
            raise SystemExit('update_integration_pins: the diff audit report '
                             'is not PASS')
        replay = report.get('apply_replay') or {}
        verification['diff_audit'] = {
            'status': report['status'],
            'diff_spans': report['diff']['spans'],
            'diff_bytes': report['diff']['bytes'],
            'diff_pages': report['diff']['pages'],
            'bytes_by_class': {row['class']: row['bytes']
                               for row in report['tally']},
            'attribution': report['attribution'],
            'must_be_identical': len(report['must_be_identical']),
            'outside': len(report['outside']),
            'revert_residual': report['revert_residual'],
            'revert_window_differences': [
                {key: group[key] for key in ('row', 'purpose', 'writer',
                                             'bytes', 'first',
                                             'integrated_qword',
                                             'vanilla_qword')}
                for group in report['revert_window_differences']],
            'apply_replay': None if replay is None else {
                'base_sha256': replay['base_sha256'],
                'write_ranges_equal_plan': replay['write_ranges_equal_plan'],
                'fork_write_ranges': replay['fork_write_ranges'],
                'later_stage_overwrites': replay['later_stage_overwrites'],
                'ram_alias': replay['ram_alias'],
                'stash_materializations': replay['stash_materializations'],
                'redirect_rewrites': replay['redirect_rewrites']},
            'apply_final_closure': report['apply_final_closure'],
            'sq_clone_source_identical': report['sq_clone_source_identical'],
        }
    if args.unit_tests:
        record = json.loads(args.unit_tests.read_text().strip().splitlines()[-1])
        if record['failed'] or record['load_errors']:
            raise SystemExit('update_integration_pins: the unit test record '
                             'holds failures')
        # The build directory goes in as a worktree-relative name when
        # it lies inside the worktree (out-aio-f1, not an absolute path).
        build_dir = Path(record['build_dir']).resolve()
        try:
            build_dir = build_dir.relative_to(AIO.parents[4].resolve())
        except ValueError:
            pass
        verification['unit_tests'] = {
            'command': record['command'],
            'collected': record['collected'],
            'run': record['run'],
            'skipped': record['skipped'],
            'failed': record['failed'],
            'skipped_names': record['skipped_names'],
            'build_dir': str(build_dir),
        }
    if args.runs:
        verification.setdefault('reproducibility', {})['runs'] = [
            name.strip() for name in args.runs.split(',') if name.strip()]
    if args.method:
        verification.setdefault('reproducibility', {})['method'] = args.method
    if args.status:
        verification['status'] = args.status

    INTEGRATION.write_text(json.dumps(data, indent=2) + '\n')
    print('wrote', INTEGRATION)
    return 0


if __name__ == '__main__':
    sys.exit(main())
