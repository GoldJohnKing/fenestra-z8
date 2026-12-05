#!/usr/bin/env python3
"""Build the seven experimental Nikon Z8 feature groups, as one product, from a user-supplied update package.

The build carries all seven groups; --without-video-orientation builds the six-group
generation mode, all seven minus that one group."""
import argparse
import json
import os
from pathlib import Path
import sys
import subprocess

sys.dont_write_bytecode = True
from z8prores.package import Package, PACKAGE_BYTES, RESOURCES, require, require_official_input, sha
from features import build, compatibility, FEATURES


def keep_inputs(folder, payload, code_source, compiler):
    """Write the three inputs of the shutter-sound emulation Lab into the new directory `folder`.

    z8shuttersound/verify_integration.py reads them. payload.bin is module 2 of
    the built firmware without its CRC16. symbols.txt is the symbol table of
    the shutter-sound unit as nm -n lines: address, type, name. The type is `?`
    because z8patch.compiled reports none. record-layouts.txt is the record
    layout dump of the unit. The symbol table and the prebuilt dump come from
    the reviewed recipe, resources/shuttersound.json. Source mode keeps the
    dump of the compiler that builds the unit.
    """
    from z8shuttersound import builder
    from z8shuttersound.patcher import RECIPE
    recipe = json.loads(RECIPE.read_text(encoding='utf-8'))
    layouts = builder.record_layouts(compiler) if code_source == 'source' else recipe['record_layouts']
    # Exclusive creation, as for the output directory: an earlier directory is never replaced.
    folder.mkdir(parents=True, exist_ok=False)
    with (folder / 'payload.bin').open('xb') as f:
        f.write(payload)
    with (folder / 'symbols.txt').open('x', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(recipe['symbols']) + '\n')
    with (folder / 'record-layouts.txt').open('x', encoding='utf-8', newline='\n') as f:
        f.write(layouts)


def main():
    ap = argparse.ArgumentParser(
        description=__doc__,
        epilog='Feature groups, all %d: %s; --without-video-orientation drops that one group'
               % (len(FEATURES), ' + '.join(FEATURES)))
    ap.add_argument('firmware', type=Path, help='User-supplied complete Z8 firmware .bin')
    ap.add_argument('--check', action='store_true', help='Read-only input compatibility and integrity check')
    ap.add_argument('--version', help='Output version NN.NN')
    ap.add_argument('--tag', default='p0', help='Internal revision suffix: lowercase letter plus digit; default p0')
    ap.add_argument('--code-source', choices=['prebuilt', 'source'], default='prebuilt',
                    help='Native patch code: reviewed prebuilt Release bytes (default), or explicitly compile from source')
    ap.add_argument('--compiler', help='Clang executable; requires --code-source source; default clang')
    ap.add_argument('--output', type=Path, help='New output directory; must not already exist')
    ap.add_argument('--keep', type=Path,
                    help='Also write the shutter-sound test inputs payload.bin, symbols.txt and '
                         'record-layouts.txt to this new directory, outside the output directory')
    ap.add_argument('--without-video-orientation', action='store_true',
                    help='Build the six-group generation mode: the seven groups minus video-orientation')
    a = ap.parse_args()
    if a.compiler and a.code_source != 'source':
        ap.error('--compiler requires --code-source source')
    if not a.check and (not a.version or not a.output):
        ap.error('Building requires --version and --output; use --check for read-only inspection')
    if a.check and (a.output or a.version or a.tag != 'p0' or a.keep or a.compiler or a.code_source != 'prebuilt'):
        ap.error('--check cannot be combined with output options')
    # The seven groups are the one product; the one command-line choice drops
    # video-orientation, for the six-group generation mode.
    selected = [f for f in FEATURES if f != 'video-orientation'] if a.without_video_orientation else list(FEATURES)
    require(a.firmware.is_file(), 'Input must be a regular firmware file')
    require(a.firmware.stat().st_size == PACKAGE_BYTES, 'Unsupported firmware length')
    if not a.check:
        require(not a.output.exists(), 'Output directory already exists; use a new directory')
        if a.keep:
            require(not a.keep.exists(), 'Keep directory already exists; use a new directory')
            # keep_inputs creates the keep directory first, with its parents. A keep
            # directory inside the output directory would create the output directory
            # that way. The output creation would then fail after a full build, and
            # the payload would stay behind.
            # The paths are resolved, so `..` and links cannot hide the nesting.
            require(not a.keep.resolve().is_relative_to(a.output.resolve()),
                    'Keep directory must not lie inside the output directory (keep %s, output %s)'
                    % (a.keep, a.output))
    data = a.firmware.read_bytes()
    require_official_input(data)
    package = Package(data)
    profiles, identity = compatibility(package.eg, selected)
    if a.check:
        print(json.dumps(dict(status='COMPATIBLE', input_sha256=package.sha256,
                              identity=identity, features=selected,
                              profiles={f:p['id'] for f,p in profiles.items()}, modules=package.modules), indent=2))
        return
    eg, report = build(package.eg, a.version, a.tag, selected, a.compiler or 'clang', a.code_source)
    module_name = 'eg2070_' + a.version.replace('.', '') + a.tag + '.bi'
    packet, checked = package.replace_eg(eg, module_name)
    name = 'Z_8_' + a.version.replace('.', '') + '.bin'
    from verify import verify_pair
    independent = verify_pair(data, packet, selected, expected_version=a.version, expected_tag=a.tag)
    root=Path(__file__).resolve().parent
    release=root/'release-manifest.json'
    provenance={'source_commit':None, 'source_tree_clean':None}
    if release.is_file():
        record=json.loads(release.read_text())
        provenance.update(source_commit=record['source_commit'], release_tag=record['tag'], release_manifest_sha256=sha(release.read_bytes()))
    else:
        try:
            commit=subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],stderr=subprocess.DEVNULL,text=True).strip()
            dirty=subprocess.check_output(['git','-C',str(root),'status','--porcelain'],stderr=subprocess.DEVNULL,text=True)
            top=subprocess.check_output(['git','-C',str(root),'rev-parse','--show-toplevel'],stderr=subprocess.DEVNULL,text=True).strip()
            if Path(top).resolve()==root.resolve():
                provenance.update(source_commit=commit,source_tree_clean=not dirty.strip())
        except (OSError,subprocess.CalledProcessError):
            pass
    report.update(provenance=provenance, status='BUILT_AND_LOCALLY_VERIFIED', input_sha256=package.sha256,
                  input_filename=a.firmware.name, input_bytes=len(data), output_sha256=sha(packet),
                  output_bytes=len(packet), output_filename=name, output_eg_sha256=sha(eg),
                  input_modules=package.modules, output_modules=checked.modules,
                  source_hashes={str(p.relative_to(Path(__file__).resolve().parent)): sha(p.read_bytes())
                                 for p in sorted(Path(__file__).resolve().parent.rglob('*'))
                                 if p.is_file() and p.suffix in ('.py','.c','.h','.inc','.S','.json','.png')
                                 and not any(x in p.relative_to(Path(__file__).resolve().parent).parts for x in ('.git','build','local_data','.venv','venv','__pycache__'))},
                  independent_verification=independent,
                  scope='The seven feature groups plus their declared shared resources, identity and checksums only; this build requires camera testing')
    if 'raw-precapture' in selected:
        report['capture_control'] = dict(control='camera-menu', configuration_required=False,
                                        history_ceiling=30, c15=True, c30=True,
                                        raw_compression=['HE', 'HE-star'], dx=True, lossless_fallback='HE-star',
                                        diagnostic_footer=False, budget_us=1500000, space_refusal_fallback='stock JPEG only', remaining_count='NEF-aware plus ordinary JPEG grade/star estimate for eligible FX/DX/L frames; release admission/overflow still use stock JPEG plan')
    # Create only after validation. Exclusive creation never replaces input or an earlier build.
    # On I/O failure the directory is kept, without a successful manifest, for inspection.
    # The keep inputs go first, so a failure there leaves no output directory.
    if a.keep:
        keep_inputs(a.keep, eg[:-2], a.code_source, a.compiler or 'clang')
    a.output.mkdir(parents=True, exist_ok=False)
    with (a.output / name).open('xb') as f:
        f.write(packet)
        f.flush()
        os.fsync(f.fileno())
    require(sha((a.output / name).read_bytes()) == report['output_sha256'], 'Output readback mismatch')
    require(sha(a.firmware.read_bytes()) == package.sha256, 'Input changed during build')
    with (a.output / 'SHA256SUMS.txt').open('x') as f:
        f.write(report['output_sha256'] + '  ' + name + '\n')
    with (a.output / 'manifest.json').open('x') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print(json.dumps(dict(status=report['status'], output=str(a.output / name), sha256=report['output_sha256'],
                          features=selected, input_identity=identity, output_identity=report['output_identity']), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, ImportError) as e:
        raise SystemExit('ERROR: ' + str(e))
