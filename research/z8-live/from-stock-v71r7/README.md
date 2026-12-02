# Reconstructing `V71.7-r25` (No-Fenestra Pure EL1) & `V71.7-r17` (Fenestra) Directly from Official Nikon Z8 `C3.11` (`Z_8_0311.bin`)

`build.py` in this directory is a **single-machine, clean-room reconstruction entry point** supporting both verified Nikon Z8 `V71.7` firmware tracks:

- **`--variant nofenestra` (default, recommended)**: **`V71.7-r25` No-Fenestra Pure EL1** (`v71r7-nofenestra`, internal `04.10.p0`, `Z_8_0410.bin`, Build ID `0xd5be0a7a`). Zero Fenestra Core, zero `.wlm` plugins, native Setup Menu Row 0 (`Page 0x5D5`), read-only WinLab USB PTP diagnostics, Slow & Quick Motion (S&Q), r24+r25 EVF 120Hz/60Hz `hold_60hz` + async XM6 overlap, pre-encoded NCDT + `PAIRQ.BIN/.BAK` power-loss resume.
- **`--variant fenestra`**: **`V71.7-r17` Fenestra 5-plugin SDK edition** (`v71r7-lut-preview`, internal `04.06.p0`, `Z_8_0406.bin`, Build ID `0x03492697`).

Starting **only** from the user's own official Nikon Z8 `C3.11` update file (`Z_8_0311.bin`, SHA-256 `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`) plus the public `fenestra-z8` and `z8-qemu` repositories, `build.py` executes Stages 0 through 4 locally with **zero private intermediate `.main` images** and **zero remote SSH hosts**.

## Prerequisites (Linux or Windows WSL2)

- **Official Nikon Z8 `C3.11` firmware**: `Z_8_0311.bin` (`99,051,117 B`, supplied by the user — never distributed in this repository).
- **Companion repository**: [`YCX81/z8-qemu`](https://github.com/YCX81/z8-qemu) (`main` branch).
- **Compilers & LLVM tools**:
  - `clang-21`, `ld.lld`, `llvm-nm`, `llvm-objcopy`, `llvm-objdump`, `llvm-readelf`.
  - `clang-18`: required for `--variant fenestra` (historical Fenestra Core); optional for `--variant nofenestra` (used for legacy `movie_hook.c` when installed to reproduce byte-identical pinned SHA-256 hashes, otherwise gracefully falls back to `clang-21`).
- **Python 3.11+**: `capstone` (for bundled `NikonFirmwarePatch-v0.4.0-rc.2` toolkit), `keystone-engine` (only needed for `--variant fenestra`), and `fonttools` (only required for Stage 3 `FontCJK-ZhUI`; skip with `--skip-fontzh` if building English-only).
- **CJK TrueType font (for Stage 3 `FontCJK-ZhUI`)**: On Windows WSL2, `/mnt/c/Windows/Fonts/msyh.ttc` is auto-detected. On native Linux, pass `--font /path/to/NotoSansCJK-Regular.ttc` (or any quadratic/TrueType CJK font), or use `--skip-fontzh`.

## Quick Start

### 1. Reconstruct `V71.7-r25` No-Fenestra Pure EL1 (`Z_8_0410.bin`, default)

```bash
python3 research/z8-live/from-stock-v71r7/build.py \
  --variant nofenestra \
  --stock /path/to/Z_8_0311.bin \
  --qemu-root /path/to/z8-qemu \
  --output-dir /path/to/out_v71r7_r25
```

### 2. Reconstruct `V71.7-r17` Fenestra 5-Plugin Edition (`Z_8_0406.bin`)

```bash
python3 research/z8-live/from-stock-v71r7/build.py \
  --variant fenestra \
  --stock /path/to/Z_8_0311.bin \
  --qemu-root /path/to/z8-qemu \
  --output-dir /path/to/out_v71r7_r17
```

### Useful Options

| Flag | Description |
| :--- | :--- |
| `--variant {nofenestra,fenestra}` | Select firmware track: `nofenestra` (`V71.7-r25` Pure EL1 `C 4.10`, default) or `fenestra` (`V71.7-r17` 5-plugin SDK `C 4.06`). |
| `--font <path>` | Explicit `.ttc`/`.ttf` font path for Stage 3 `FontCJK-ZhUI` (reproduces exact pinned hashes when using `msyh.ttc`). |
| `--skip-fontzh` | Skip Stage 3 `FontCJK-ZhUI` (no `fonttools` or CJK font required; produces English UI image while still stamping `04.10.p0` identity for `nofenestra`). |
| `--no-xm6` | Skip the EXPEED 7 CEVA-XM6 DSP overlay for a **100% `clang`-only** build (all HDF & Grain paths run cleanly on ARM NEON). |
| `--main-only` | Emit `main.main` only (for `z8-qemu` testing) and skip `Z_8_0410.bin` / `Z_8_0406.bin` update container packing. |
| `--check-paths` | Dry-check that all required public source/asset paths exist for the selected `--variant` and exit. |

## Bundled Open-Source / Third-Party Patch Assets (`assets/`)

Zero Nikon firmware bytes, zero Nikon keys, and zero `ZF_GRAIN.BIN` tables are included:

- `assets/cardslot_v71r4/cardslot.c` — Fenestra `V71.7-r17` cardslot hook compiled live by `clang-21` during Stage 0 (for `--variant nofenestra`, the updated manual-drive-override `cardslot.c` is compiled live from `../build-tools/livediag/feat-onemov/v71r7-nofenestra/work/cardslot_v71r4/cardslot.c`).
- `assets/legacy_steps/*.py` & `assets/portrait_pb/*.py` — pure Python / inline ARM64 assembly overlays applied live during Stage 0 & Stage 2.
- `assets/nfp_v050/` — GPL-3.0-only relocated patch bundle for upstream `NikonFirmwarePatch v0.5.1` (`25fefa1`), accompanied by its reproducible builder `build_nfp_v050_bundle.py`.
- `assets/xm6_elf0/coexist_nikondma/` — 100% self-authored CEVA-XM6 Core 0 DSP kernels for `V71.7-r17` Fenestra (C source in `../build-tools/livediag/feat-onemov/v71r7-lut-preview/work/xm6_coexist_src/`).
- `assets/xm6_elf0/coexist_nikondma_nofenestra/` — 100% self-authored updated CEVA-XM6 Core 0 DSP kernels for `V71.7-r25` No-Fenestra Pure EL1 (C source in `../build-tools/livediag/feat-onemov/v71r7-nofenestra/work/xm6_coexist_src/`). Pre-compiled with CEVA-ToolBox V18.0.3 because no open-source CEVA-XM6 compiler exists; omit anytime via `--no-xm6`.

## Pinned Reference SHA-256 Hashes (Full Build with `msyh.ttc` + XM6 + `clang-18` + `clang-21`)

### `V71.7-r25` No-Fenestra Pure EL1 (`--variant nofenestra`, `04.10.p0` / `Z_8_0410.bin`)

- **Stage 0 (`stage0-base.main`)**: `01607cc9b8fb1afb878964972121248484255f23ff4f3dce2b15db31b1460229` (`build_id 0x83bf0ef8`)
- **Stage 1 (`stage1.main`)**: `719785ac90eaba7661a8781ab95b68de2fb5119242155b673759bd2fa801e9be` (`build_id 0xcf5b5237`)
- **Stage 2 (`stage2.main`)**: `f62c1be4d25553e4389338b2ad18d3554d64bd7bc5c35fe8538eba8bab6c1c7e` (`build_id 0x5d8413a8`)
- **Final `main.main`**: `6bf348f22b6242e208047367c528f5af514c3e9167f04ff3940bba4c800e31b3` (`build_id 0xd5be0a7a`)
- **Final `Z_8_0410.bin`**: `ba27c84407c6a924e570aee7e95064380f338d3d5a528b8a527d8e975486bf91`

### `V71.7-r17` Fenestra 5-Plugin Edition (`--variant fenestra`, `04.06.p0` / `Z_8_0406.bin`)

- **Stage 0 (`stage0-base.main`)**: `1f093eddb1a0a9863ca5282552e997840bace1ad6e64aedd0862405a5322af0e`
- **Stage 1 (`stage1.main`)**: `a5e2fca1ae97cf5a3fbcc127998ef68ec73716b0751b7988c2cac7c3b50e6e92`
- **Stage 2 (`stage2.main`)**: `9ec233aa1c92c4e872aa272ac5453dedc6f8750dfb8a19a9a62b9b105d483fa1`
- **Final `main.main`**: `9be010efd0c1db2026857287717d5586577c23e5809f7c37c53ca949a562678b` (`build_id 0x03492697`)
- **Final `Z_8_0406.bin`**: `e9f84e16b3778e806f2b8f6a376ad0e876cbfce5ca02565a58c6273ca426e27a`
