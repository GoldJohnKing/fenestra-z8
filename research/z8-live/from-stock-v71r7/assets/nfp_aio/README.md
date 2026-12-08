# nfp_aio: the NFP all-in-one layer of the from-stock-v71r7 pipeline

`build.py` in `research/z8-live/from-stock-v71r7/` builds the firmware from the official `Z_8_0311.bin`. On this branch its default output (`--variant nofenestra`) is the integrated line: the fenestra V71.7-r31 No-Fenestra Pure EL1 functions plus the NikonFirmwarePatch all-in-one six-group functions. The identity stays `04.16.p0`. The integrated firmware is for personal use. Do not publish its bytes.

The fork is the GitHub repository `GoldJohnKing/NikonFirmwarePatch`, a fork of `XinmiaoZhao/NikonFirmwarePatch`. The six-group mode is the seven fork feature groups minus `video-orientation`: video-recording, log-colour, still-photo-tools, raw-precapture, custom-shutter-sound and sp-af. The portrait video function stays with fenestra.

## Terms

- Base: the Stage 0 image at the point where the NFP step starts.
- Stock: the MAIN image decoded from `Z_8_0311.bin`.
- D: the set of bytes where the base differs from stock.
- RULES: the table in `apply.py` that reconciles each fork edit with D.
- Edit: one byte range that the fork compose writes, with its stock pre-image.
- Window: a fixed address range that holds a unit or a data region.
- Relocated unit: a fork unit recompiled for a new window.
- Final sites: `0x4032E130` and `0x403DB694`. The pipeline writes them after its audit.
- Pin: a hash or an address that `integration.json` freezes.
- Re-freeze: the update of all pins after a change.

## Files

| Path | Content |
|---|---|
| `vendor/` | The fork compose closure at commit `06fa01a8e7122a6b950453830a8df15747960732` (`feature/aio-six`). GPL-3.0-only. |
| `vendor.lock.json` | Path, size and SHA-256 of every file of `vendor/`. |
| `vendor_snapshot.py` | Copies the closure from a fork worktree, writes and verifies the lock. |
| `bundle.py` | Runs the vendored compose, computes D, and holds `CHAIN` and `apply_final()`. |
| `relocation.py` | Recompiles the relocated units and rewrites the edits for the new windows. |
| `apply.py` | Holds RULES and `apply()`, the Stage 0 step, with the RAM alias census and the Q3 stash fact. |
| `windows.json` | The frozen window map: new addresses, limits, hashes and entries of the 17 moved units. |
| `units_relocated/` | The frozen bytes of the 17 moved units. `apply()` places 14 of them from this directory. |
| `revert_manifest.json` | The 451 windows that restore the base from NFP v0.4.0-rc.2 to stock. |
| `gen_revert.py` | Cross-checks the revert manifest against the rc2 toolkit. |
| `reference/` | `extract.py` and `facts.json`: the pinned facts of the fenestra reference image. Also the Task 10 verification records: `ds-record-scan.md` (the DS record family writer table), `qemu-smoke.md` (the z8-qemu boot smoke), the three plans `plan-qemu-button-sequences.md`, `plan-manual-checklist.md`, `plan-device-stages.md`, and the records of the two sp-af id fixes, `fix-spafid.md` and `fix-rows96.md`. |
| `reference/scripts/` | The tools behind the records: `ds_scan.py`, `run_unit_tests.py`, `update_integration_pins.py`, `cut_main_payload.py`, `make_smoke_wav.py`, `make_smoke_card.py` and `smoke_monitor.py`. Each docstring gives the usage. |
| `contract_runner.py` | Re-runs the vendored fork contract on the integrated image. `--derive` prints the contract pins of a build. |
| `diff_audit.py` | Compares the integrated image with the vanilla r31 image. Every differing byte is attributed to the writer that put it there. |
| `integration.json` | The pins of the integrated line: five hashes, Build ID, contract pins and the verification record. It is the only file that holds these values. |
| `tests/` | 197 unit tests. |

## How the pipeline uses this directory

`build.py` changes at two call points only. The fenestra Stage 1 to Stage 3 code and the audit function do not change.

1. Stage 0, after the C64 i-menu patch, at the former `nfp_v050` call point:

   ```python
   nfp_aio = load_mod('nfp_aio', ASSETS / 'nfp_aio' / 'bundle.py')
   nfp_aio.host_handoff()
   nfp_aio.apply(img)
   ```

   `host_handoff()` is necessary. Earlier in the same process, `build_nfp_rc2_4group()` imported the rc2 toolkit modules `features`, `z8patch` and `z8prores`. Their names are the names of the vendored tree. The hand-off puts the vendored tree and this directory on `sys.path` and removes the rc2 modules from `sys.modules`.

   `apply(img)` then runs its steps. It restores the 451 revert windows to stock. It computes D. It sends every fork edit through RULES. A skip rule keeps the fenestra word. A window rule places a moved edit. An edit on a base difference without a rule stops the build and names the site. `apply()` places the 14 relocated units and the 3 compose-placed units. It scans the written values for addresses outside the valid domains. `apply()` never writes the final sites.

   Three checks of the fix wave follow the value scan. Each one stops the build and names the site.

   - Redirect completeness: every site of a redirect rule must be rewritten at least once. The first freeze redirected only the opengate unit's Q3 stash literal. The three MOVZ/MOVK chains of the Q3 code kept the address `0xA0FF50000`. That address is the RAM alias of `0x40950000`, which lies inside the fenestra `cjk_ext_1` font window on this line. The rule now carries all four sites (review finding C-1).
   - The RAM alias census: the fork writes zero holes of the image as RAM through the alias offset `Q3_ALIAS` of the vendored `z8opengate/patcher.py`. Every 64-bit RAM constant in the fork's write ranges (a MOVZ/MOVK chain or an 8-byte literal) minus that offset must stay outside the 16 custom banks of `build.py` and the two font windows (finding I-3).
   - The Q3 stash fact: the whole image must hold exactly four materializations of the stash page `0xA0FF5xxxx`, three chains and one literal. Each one must read `0xA0FF52000`, the value of vanilla r31 (finding C-1).

   `apply()` also records the ranges it wrote (`ApplyReport.write_ranges` and the per-writer lists). The ranges equal `write_plan()`, or `apply()` stops. `diff_audit.py` attributes bytes with the same plan.

2. After `audit_nofenestra_final`, before the final hash and Stage 4:

   ```python
   nfp_aio = load_mod('nfp_aio', ASSETS / 'nfp_aio' / 'bundle.py')
   img_final = bytearray(final_main.read_bytes())
   nfp_aio.apply_final(img_final)
   final_main.write_bytes(img_final)
   ```

   `apply_final(img)` first asserts the Build ID pre-image. The Build ID in the incoming image must equal the fenestra formula on that image. The `ID_OFF` of `build.py` (read from the source) must be the one of `bundle.py`. The function then asserts the two site pre-images. At `0x4032E130` it finds the Stage 1 branch `b 0x401EC470`. It writes the branch to the relocated shutter-sound entry `0x40A0C710`. At `0x403DB694` it finds the stock word `0x7100181F`. It writes the branch to the relocated sp-af `spaf_menu_page` entry `0x40A31168`. It then recomputes the Build ID with the fenestra formula and reads it back.

   `apply_final(img)` returns a small record and prints one line, `[NFP-AIO] apply_final pins`. The line compares the `main.main` SHA-256 and the pre-final Build ID of the run with the fields `hashes.main` and `pre_final_build_id` of `integration.json`. A re-freeze builds before it updates the pins, so the first build of a re-freeze prints `differs from`. The comparison never stops the build.

The audit must run before `apply_final()`. The audit reads the 82 Stage 1 hooks and expects the Stage 1 word at `0x4032E130` and the stock word at `0x403DB694`.

## Build the integrated firmware

You need the same tools as the vanilla r31 build: `clang-21` with the LLVM 21 binutils, `clang-18` for the movie hook, `capstone` and `fonttools` in Python, and a CJK TrueType font. You also need the official `Z_8_0311.bin` (99,051,117 bytes).

The relocated units are frozen in `units_relocated/`. A normal build does not compile them and does not need LLVM 19.1.7.

1. If `apply()` cannot find the stock file, set the environment variable `NFP_AIO_STOCK_FW` to its path. `apply()` looks at `<worktree>/refs/NikonFirmwarePatch/firmware/Z_8_0311.bin`, then in the primary checkout behind a linked worktree. The pre-image checks of `apply()` tie the build to the same file.

2. If this is a fresh clone, restore the 35 `.bin` files of `vendor/`. They are not in git.

   ```bash
   python3 research/z8-live/from-stock-v71r7/assets/nfp_aio/vendor_snapshot.py prepare --src <fork worktree>
   ```

3. Activate the Python environment and run the pipeline into a new directory.

   ```bash
   python3 -B research/z8-live/from-stock-v71r7/build.py \
     --stock <path>/Z_8_0311.bin \
     --qemu-root <path>/z8-qemu-ycx81 \
     --core-clang <path>/clang-18 \
     --output-dir out-aio-1
   ```

4. Compare the output with the pins in `integration.json`. That file is the only place that holds the values. Do not copy them into other documents.

   | Item | Field of `integration.json` |
   |---|---|
   | `stage0/stage0-base.main` | `hashes.stage0` |
   | `stage1/stage1.main` | `hashes.stage1` |
   | `stage2/stage2.main` | `hashes.stage2` |
   | `main.main` | `hashes.main` |
   | `Z_8_0416.bin` | `hashes.package` |
   | Build ID | `build_id` |
   | EG length | `eg_bytes` |

   The `[NFP-AIO] apply_final pins` line of the build log makes the comparison for `main.main`. For the other files, run `contract_runner.py` on the output directory. The tool stops when a hash differs from the pin.

   The log line `[NFP-AIO] Applied the six-group bundle` shows the counts of the Stage 0 step: 451 reverted windows, 1417 edits and 14 relocated units. The line `[EXACT MATCH]` does not appear on this line. The five `EXPECTED_NF_*` constants of `build.py` hold the vanilla r31 hashes. Therefore the receipt shows `false` for both `exact_match` fields.

## Verify a build

The vanilla reference is the output of the unmodified r31 builder (commit `a2bd99b`), built with the same inputs into `out-p0-b`.

1. Run the fork contract on the integrated image. The tool checks the five hashes and the Build ID against `integration.json` first.

   ```bash
   python3 -B research/z8-live/from-stock-v71r7/assets/nfp_aio/contract_runner.py \
     --build-dir out-aio-1 --vanilla-dir out-p0-b
   ```

   Without `--vanilla-dir`, the tool skips its comparisons with the vanilla image.

2. Run the differential audit.

   ```bash
   python3 -B research/z8-live/from-stock-v71r7/assets/nfp_aio/diff_audit.py \
     --build-dir out-aio-1 --vanilla-dir out-p0-b
   ```

   The audit computes where the two images differ. It attributes every differing byte to the writer that put it there: the two words of `apply_final`, the Build ID, the relocated units, or the fork edits. A byte inside a revert row that no `apply()` write covers goes on the list `revert_residual`. The differences inside revert rows that fork writes do explain go on the list `revert_window_differences`. Both lists are in the report. A byte outside every class stops the audit. The fenestra banks and the single-writer sites must be identical.

   When `build/base_stage0_pre_nfp.bin` is present, the audit replays `apply()` on it. The fork writes of the replay must reach the final image unchanged. The one permitted change is the Stage 1 word at `0x40EA3638` (list `later_stage_overwrites`).

   The lists of the current build are in `integration.json`, field `verification.diff_audit`.

3. Run the tests.

   ```bash
   python3 -B research/z8-live/from-stock-v71r7/assets/nfp_aio/reference/scripts/run_unit_tests.py
   ```

   The script runs the tests of `tests/` and prints a JSON record (collected, run, skipped, failed) as its last line. `integration.json` keeps that record in `verification.unit_tests`.

   The tests need the stock package and the build directory (`NFP_AIO_BUILD_DIR`, default `out-aio-f1`). The audit tests need the vanilla directory (`NFP_AIO_VANILLA_DIR`, default `out-p0-b`). The chain execution tests and the sp-af differential suite (`tests/test_spaf_relocated_exec.py`) need `unicorn` 2.1.4. The real-base tests also need `build/base_stage0_pre_nfp.bin`. A missing fixture skips its test, and the record then shows a count under `skipped`.

`test_string_id_3137_reaches_the_fork_tables` in `tests/test_chain_exec.py` is the regression case of the sp-af title id move. It needs the build directory. It runs string id 3137 through the `0x4032E130` chain with the fork string tables of the integrated image and requires the text of the fork table, not the sp-af page title.

## What the contract runner does

The vendored `z8patch/contract.py` holds its facts as literals. The runner does not edit that file. It reads the source of `verify_contract()` and applies 33 pinned text substitutions in memory. Each substitution must find its exact text the pinned number of times, or the tool stops. The relocated values come from `windows.json`.

Two module globals change with the layout. `SPAF_HOOK_SITES` loses the three sites that fenestra owns, and its entries move with the sp-af window. `SPAF_Z9_SLICE_SHA256` becomes the hash of the Z9 slice at its new address. The slice is carried code with 30 `BL` words that call ten stock functions. The moved slice needs those words re-encoded.

The runner adds the facts that the vendored contract cannot state:

- the shutter-sound back-jump at `0x40A0C724` goes to `0x401EC470`.
- the only branch to `0x4032E134` is the fenestra `live_old_menu_text` resume branch at `0x401FDE3C`.
- `0x40EA3638` holds the fenestra `live_writer_wrap` word. One `BL` in `live_writer_wrap` calls the fork `precapture_write_file` entry `0x409F262C`.
- `0x40D60EC8`, `0x40618B84` and `0x40618BE0` hold the fenestra words.
- Pool #6, the loader end, `0x407138D0` and the identity keep the fenestra values.
- the 46-row S&Q table of fenestra clones the 45 fork rows verbatim.
- every applied fork edit is in the image. `0x40EA3638` is the one exception.
- the RAM alias census on the final image: no fork RAM constant aliases a fenestra region (fix wave 1).
- the Q3 stash fact on the final image: four materializations, all `0xA0FF52000`, at the same four sites as the vanilla image (fix wave 1).
- Guard A passes on the 7 relocated sp-af and shutter-sound units.
- no fork pointer names an address inside a fenestra region. No fenestra pointer names an address inside a fork unit.
- the 82 Stage 1 hooks and the 12 RAM init patches read back. The Build ID formula holds. The Build ID pre-image (the two chain words restored and the Build ID restamped) equals `pre_final_build_id`, and the restored image hashes to `pre_final_main_sha256`.

## Re-freeze after a change

Do a re-freeze when the fenestra builder moves, when a fork unit changes, or when a window or a rule changes.

1. Build the vanilla reference with the unmodified builder of the new fenestra commit. Write it to `out-p0-b`.
2. Dump the Stage 0 image at the `nfp_aio.apply(img)` call point to `build/base_stage0_pre_nfp.bin`. Add the dump with a temporary edit of `build.py`. Remove the edit before you commit.
3. Extract the reference facts.

   ```bash
   python3 research/z8-live/from-stock-v71r7/assets/nfp_aio/reference/extract.py
   ```

   `extract.py` compares every value with a pinned expectation. If the fenestra change moved a chain value, read the failure, review the value and update the pin.

4. Recompile the relocated units and freeze the window map. Set `NFP_AIO_CLANG` to the LLVM 19.1.7 `clang` when it is not at `<repo>/tools/llvm-19.1.7/bin/clang`.

   ```bash
   python3 research/z8-live/from-stock-v71r7/assets/nfp_aio/relocation.py
   ```

5. Cross-check the revert manifest against the rc2 toolkit.

   ```bash
   python3 research/z8-live/from-stock-v71r7/assets/nfp_aio/gen_revert.py
   ```

6. Run the tests. `apply()` stops at the first base difference that no rule covers and names the site. Add a rule with its reason to `apply.py`, then run the tests again.
7. Build into a new directory. The `[NFP-AIO] apply_final pins` line of this first build says `differs from`, because the pins are not updated yet.
8. Write the pins of the new build into `integration.json`. The tool reads the build directory and the `--derive` output of `contract_runner.py`. It prints each contract pin that changes.

   ```bash
   python3 -B research/z8-live/from-stock-v71r7/assets/nfp_aio/reference/scripts/update_integration_pins.py \
     --build-dir out-aio-new
   ```

   Do not edit the five hashes, `build_id`, `pre_final_main_sha256` or `pre_final_build_id` by hand.
9. Run `contract_runner.py` and `diff_audit.py` on the new directory, each with `--json`. Run the tests through `run_unit_tests.py`.
10. Write the verification record into `integration.json` from those outputs.

    ```bash
    python3 -B research/z8-live/from-stock-v71r7/assets/nfp_aio/reference/scripts/update_integration_pins.py \
      --contract-report contract.json --diff-audit-report audit.json \
      --unit-tests tests.out --runs out-aio-new,out-aio-new2 --method "<how the runs were made>"
    ```

    Read the two lists of the audit report before you record them. `revert_residual` must be empty. `revert_window_differences` must hold only differences you can explain.
11. Build a second time into a second new directory. Run `contract_runner.py` on it. The tool stops when one of the five hashes or the Build ID differs from the pins.
12. Write the status into `integration.json` (`verification.status`) and into `reference/qemu-smoke.md`. Use the three statements of the section "Verification status" below. Each statement must be true for the build the pins name.

`revert_manifest.json` changes only when the NFP v0.4 layer of the base changes. `gen_revert.py --generate` writes it from the `nfp_v050` manifest. Without `--generate` the tool only cross-checks. `--generate` asserts that the stock bytes of every row it writes hash to the stock SHA-256 of the source row.

## Verification status

The status of the integrated line has three statements. The same three statements stand in `integration.json` (`verification.status`), in this section and in `reference/qemu-smoke.md`. They name the build by the field `hashes.main` of `integration.json`, never by a copied value.

- Boot smoke in z8-qemu: PASS on the build that `hashes.main` names. See `reference/qemu-smoke.md` for the run and its checks.
- Interactive smoke in z8-qemu: not done on this build. The button sequences and the manual checks of `reference/plan-qemu-button-sequences.md` and `reference/plan-manual-checklist.md` wait for the confirmation of the user.
- Flashing the camera: not done with this build. The device stages of `reference/plan-device-stages.md` start again at step 0 for it. Do not flash the build before the user confirms step 0.

## Freeze record

`integration.json` holds the values of each wave. This section names the waves and copies no value.

- First freeze (2026-12-06, plan Task 9): the first integrated build. Fields `freeze.previous.previous.previous` of `integration.json`.
- Fix wave 1 (2026-12-06): the re-freeze for review findings C-1, I-2 and I-3. Fix wave 2 changed tools and records only. Its build `out-aio-f3` reproduced the five hashes of fix wave 1. Device stage 1 on this build found the sp-af title id defect. Fields `freeze.previous.previous`.
- Fix spaf title id (2026-12-06): the re-freeze for the sp-af page title riding message id `0xC41`. That number is decimal 3137, the first string id of opengate-nraw, so the spaf segment of the `0x4032E130` chain answered that id first. The fork moved the title id to `0xCB3`. This wave re-vendored the fork at commit `2eba932967c576ab84b1dc5d346626a59c8e2959`, recompiled the relocated `spaf-core` and `spaf-text` units and updated the pins. The image differs from the previous wave in 27 bytes (field `freeze.image_delta`). `reference/fix-spafid.md` holds the record. Fields `freeze.previous`, with the runs of fix wave 1 and the first freeze below it.
- Fix rows96 label ids (2026-12-08): the current pins. Four label words of the carried 96-row table kept the old title id `0xC41` after the title id move, so rows 17 and 95 of the sp-af menu asked for string 3137 and showed the resolution text. The fork moved the four words to `0xCB3` (commits `bed4d86` and `06fa01a`). This wave re-vendored the fork at commit `06fa01a8e7122a6b950453830a8df15747960732`, reran `relocation.py` (the 17 relocated units and `windows.json` stayed byte-identical) and updated the pins. The image differs from the previous wave in 8 bytes (field `freeze.image_delta`). `reference/fix-rows96.md` holds the record. Fields `freeze`, `hashes` and `build_id`.

The runs of the current wave are in `verification.reproducibility`. Each superseded wave keeps its runs in the `reproducibility` field of its `freeze` node.

## Scope note: the nfp-builder contract

Fenestra's `research/z8-live/nfp-builder/z8livefilmsim/contract.py` is the structural contract of the nfp-builder CLI for the vanilla NFP line. It does not apply to the integrated line. The contract requires, for example, that `0x4032E130` lies inside the `live_primary` interval. On the integrated line, `0x4032E130` branches to the relocated shutter-sound window. The contract of the integrated line is `contract_runner.py`. An update of the nfp-builder contract belongs to phase P5 (the optional nfp-builder and macOS App phase, design section 13), together with the overlay span export and the metadata of the fifth group.

## Re-vendor after the fork moves

Do a re-vendor when the fork has a new commit.

1. Update the fork worktree to the new commit. The worktree must be clean.
2. Copy the new closure and write the lock.

   ```bash
   python3 research/z8-live/from-stock-v71r7/assets/nfp_aio/vendor_snapshot.py run --src <fork worktree>
   ```

3. Verify the on-disk tree against the lock.

   ```bash
   python3 research/z8-live/from-stock-v71r7/assets/nfp_aio/vendor_snapshot.py verify
   ```

4. Run the tests of the fork in its worktree.
5. Run the unit tests of this directory. `contract_runner.py` stops when the new fork changed a line of `verify_contract()` that the substitution table pins. Review each changed line, then update `SUBSTITUTIONS`.
6. Do every step of the re-freeze. The D gate, the window rules and the value scan stop the build when the new fork edits hit a fenestra byte.
7. Read the two results about the video menu. The fenestra S&Q clone is the checked-in file `work/ext_menu/sq_native_ro_tables.c`. It holds a copy of the 45 fork rows. The contract runner and the audit stop when the rows of the new fork differ from that copy. A new copy is a change of fenestra source. It also needs a new audit rule for the `ext_menu` bank.

## License

`vendor/` is GPL-3.0-only and is outside the Fenestra license and the additional photography permission. The `z8spaf/data` bytes come from `South-Bridge/z8-single-point-subject-detection` release `v36-lite` (commit `f1f6ac97fc7eff3b04bfbce72c23597a351f88f0`). They include fragments that derive from Nikon firmware. See `vendor/z8spaf/NOTICE`.
