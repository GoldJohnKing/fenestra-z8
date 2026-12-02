# Fenestra for Nikon Z8 (`C3.11`)

**English** | [简体中文](README.zh-CN.md) · [Complete Feature & Menu Reference (EN)](docs/features-and-usage.md) | [详细使用教程与全菜单选项/文本详解 (中文)](docs/features-and-usage.zh-CN.md) · [Copy-Paste AI Build Prompt](docs/ai-build-prompt.md)

`fenestra-z8` is the **Nikon Z8 (firmware C 3.11)** open-source firmware extension and SDK repository (default branch: `z8-c311`, built on [WonderLantern/Fenestra](https://github.com/WonderLantern/Fenestra) and [XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch) `v0.5.1`).

It spans three clearly organized tracks — with the **physically camera-verified `V71.7-r25` No-Fenestra Pure EL1 (`C 4.10`)** release recommended for daily camera use:

1. **[Recommended Daily Firmware · Physically Camera-Verified] `V71.7-r25` No-Fenestra Pure EL1 (`Z_8_0410.bin`, displays `C 4.10`, internal `04.10.p0`, Build ID `0xd5be0a7a`, MAIN `6bf348f2`)**
   - **100% Zero-Fenestra / Zero `.wlm` / Zero `STARTUP-Z8.0` / Zero `BOOT-Z8.FLAG`**: No Fenestra Core and no EL0 card plugins. Everything runs natively in EL1 behind **Setup Menu Row 0 (`Z8 Extensions`, Page `0x5D5`)** with full 4-language UI (EN / 简体中文 / 繁體中文 / JA) and instant `0 B` Safe Bypass.
   - **All-in-One Features Out of the Box**: Continuous Live Photo (**default `DCIM/100LIVE_` direct Apple iOS/macOS Live Photo import** + pre-encoded NCDT + crash-safe `LIVEDATA/PAIRQ.BIN/.BAK` power-loss resume), **Nikon Zf 18-level Film Grain & Ricoh Optical HDF (EXPEED 7 CEVA-XM6 hardware DSP)**, native **Photo Shooting Menu Row 47 3D LUT (`Page 0x5D6`)**, **Dual-Card C64 Picture Control Slots (`[FC]C-10..C-64` native Cloud icons)**, persistent **Portrait Video**, **Slow & Quick Motion (`S&Q`, 12 Overcrank/Undercrank presets + `Fn2` live shortcut & native OSD badge)**, **standalone Read-Only WinLab USB PTP diagnostics**, plus **all 4 relocated upstream NFP `v0.5.1` feature groups** (Open-Gate 8.3K/4.1K 120p N-RAW 3:2, S-Log3/Log3G10, 10-bit SDR HEIF, 4:3/2.39:1/65:24 still crops, in-camera pixel-shift merge, C15/C30 RAW pre-capture).
   - **`r24` + `r25` Fluency & Stability Upgrades**: VSync-anchored 60 Hz cadence lock (`hold_60hz`) for 120 Hz ISP on 60 Hz EVF, 2-bank async XM6 overlap pipeline, 16-row fine-grained SMP stripes, 45MP still XM6 avoidance, lock-free `.MOV` write yields, and fast Live Photo completion (`~4.0 s → ~1.7–2.0 s`).
2. **Fenestra 5-Plugin SDK Edition (`V71.7-r17`, `Z_8_0406.bin`, displays `C 4.06`, Build ID `0x03492697`, MAIN `9be010ef`)**
   - Clean 7-row **Fenestra** Home + **Plugin Manager** with 5 open-source trilingual `.wlm` plugins (`filmsim.wlm`, `livephoto.wlm`, `lut.wlm`, `slotcard.wlm`, `portrait.wlm`), for users who want dynamic `.wlm` loading or in-camera `filmsim.wlm` per-NP3 recipe binding buttons.
3. **Core Extension Runtime & `.wlm` Module SDK (`src/`, `host/`, `examples/`, `modules/`)**
   - Developer toolkit for compiling standalone AArch64 C `.wlm` modules and [`z8-qemu`](https://github.com/YCX81/z8-qemu) emulation images.

> [!IMPORTANT]
> **Read Before Building, Flashing, or Testing**
> - **No proprietary files are distributed**: This repository contains **zero** prebuilt firmware binaries (`.bin` / `.main`), Nikon keys, `ZF_GRAIN.BIN` tables, or `.cube` LUT files. You must supply your own official unmodified Nikon Z8 `C 3.11` update container `Z_8_0311.bin` (`99,051,117` bytes, SHA-256 `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`).
> - **Never flash raw `.main` images**: Raw `.main` outputs from `host/build_z8_core.py` or `--main-only` are strictly for [`z8-qemu`](https://github.com/YCX81/z8-qemu) emulation. Only fully wrapped, `verify.py`-checked `Z_8_NNNN.bin` containers are flashable camera packages.
> - **Honest Verification Status**: **`V71.7-r25` No-Fenestra Pure EL1 (`Z_8_0410.bin`, `C 4.10`, `0xd5be0a7a`) has been flashed and verified on the author's physical Nikon Z8 (`physical_camera_verified = true`)**, in addition to passing full 81.8 MB static hard-audits, Host ASan/UBSan, CEVA-XM6 DSP sim, ARM64 Unicorn 31/31, and 5 whole-guest QEMU suites. The Fenestra 5-plugin edition `V71.7-r17` remains marked `physical_camera_verified = false`.

---

## `V71.7-r25` Pure EL1 Interface & Feature Gallery (`C 4.10`)

| Setup Menu Row 0: `Z8 Extensions` | `Z8 Extensions` Root (`Pure EL1 (A:)`) |
| :---: | :---: |
| ![Setup Menu Row 0 Z8 Extensions](docs/images/v717r25-setup-menu-zh.png) | ![Z8 Extensions Root Menu](docs/images/v717r25-ext-root-zh.png) |
| **Subview 1: `Live Photo` (`Primary 100LIVE_` + Stats)** | **Subview 2: `Film Sim / HDF` (Zf Grain + Optical HDF)** |
| ![Live Photo Subview](docs/images/v717r25-ext-livephoto-zh.png) | ![FilmSim and HDF Subview](docs/images/v717r25-ext-filmsim-zh.png) |
| **Subview 7: `Diagnostics & Reset` (Read-Only `USB:ON`)** | **Native Firmware Version Page Confirming `C 4.10`** |
| ![Diagnostics Subview](docs/images/v717r25-ext-diag-zh.png) | ![Firmware Version C 4.10](docs/images/v717r25-firmware-c410.png) |
| **Photo Shooting Menu Row 47: `Select LUT` (`Ready`)** | **Live View with Real-Time 3D LUT Active** |
| ![Photo Menu Select LUT](docs/images/v717r25-photo-lut-selected-zh.png) | ![Live View LUT Active](docs/images/v717r25-liveview-lut-active.png) |
| **Live View `◎ LIVE` 12/12 Bright White Ready** | **Single Playback Top-Left `◎ LIVE` Badge** |
| ![Live View Ready](docs/images/v717r25-liveview-ready.png) | ![Playback LIVE Badge](docs/images/v717r25-playback-live-badge.png) |
| **Playback `REC` Native Movie Bridge Handoff** | **Native EX MCU Driven EVF Composite** |
| ![Playback REC Bridge](docs/images/v717r25-playback-rec-bridge.png) | ![EVF Composite](docs/images/v717r25-evf-composite.png) |
| **Safe Bypass (`No Card` / No `FENESTRA/`, `0 B`)** | **Safe Bypass (`SAFE.FLAG` Detected, `0 B`)** |
| ![Safe Bypass No Card](docs/images/v717r25-safe-bypass-nocard-zh.png) | ![Safe Bypass SAFE.FLAG](docs/images/v717r25-safe-bypass-flag-zh.png) |

> **Cosmetic Label Note**: Inside `Z8 Extensions → Diagnostics & Reset` on `V71.7-r25` (`Z_8_0410.bin`), Row 1 still displays the static text `C 4.09 Pure EL1 +USB`. This is purely cosmetic — the authoritative firmware identity is **`C 4.10`** in native `Setup Menu → Firmware version` and Build ID `0xd5be0a7a`.

---

## ⚠️ Frame-Rate & Performance Matrix (Read Before Shooting)

> [!WARNING]
> **IMPORTANT: Enabling 3D LUT Causes Unstable Viewfinder & AF Frame Rates!**
> Measured directly on a physical Nikon Z8 via WinLab USB telemetry (`r11_evf_fast` 112 samples + `C 4.09` 20.2 s / 81-sample capture):
> - The **3D LUT stage alone** adds **`~5.71 ms` median** (spiking up to **`~11.73 ms`** under AF-C / CPU2 contention).
> - On the EVF (`1280×852`, +56% more pixels than the `1024×682` rear LCD) with **3D LUT + Zf Grain + HDF** enabled, stationary live view already sits at **`16.59 ms` median** (right on the `16.67 ms` 60 Hz cliff); continuous half-press AF-C or panning pushes `frame_us` to **`22.5–24.0 ms`**, causing noticeable frame-rate instability (60 ↔ 30 fps oscillation and dropped frames).
> - Even with **`C 4.10` (`V71.7-r25`)** async 2-bank XM6 overlap, VSync-locked `hold_60hz`, and 16-row SMP stripes, **enabling 3D LUT still causes unstable frame rates under heavy EVF / AF-C load**.
> - **Recommendation**: Whenever smooth, consistent frame rate matters, **turn off 3D LUT** or disable **`Z8 Extensions → 3D LUT Grading → Viewfinder Preview`** (leaving Still JPEG grading or disabling LUT altogether).

### HDF + Film Grain + Live Photo Combination Performance Matrix

> **Honest Telemetry Note**: `Z_8_0410.bin` (`V71.7-r25`, `C 4.10`) has been flashed and verified on the author's physical Nikon Z8 (`physical_camera_verified = true`), while standalone per-combination `C 4.10` WinLab USB FPS logs are not yet archived in this repo. The timings below cite verified real-Z8 `C 4.08` / `C 4.09` / `r11` WinLab USB captures (XM6 avg `8.43 ms`, plane copy `~2.55 ms`, 3D LUT median `~5.71 ms`) combined with `C 4.10`'s verified pipeline behavior — zero unmeasured numbers are fabricated.

| Feature Combination | Rear LCD (`1024×682`) | Viewfinder EVF (`1280×852`) | Live `.MOV` / 45MP Behavior & Telemetry Basis | Verdict |
| :--- | :--- | :--- | :--- | :---: |
| **HDF only** / **Film Grain only** / **HDF + Film Grain** *(no 3D LUT, no Live)* | **Smooth (~60 fps)** | **Smooth (~60 fps)** | Real Z8 `C 4.08` WinLab USB telemetry: XM6 hardware average **`8.43 ms`** + plane copy **`~2.55 ms`** ≈ **`~11 ms`** total (`<< 16.67 ms` 60 Hz budget). `r24`/`r25` 120 Hz ISP hysteresis + `hold_60hz` prevent panning/AF-C drops. | **★★★★★ Best Daily Setup** |
| **HDF + Film Grain + Live Photo** *(no 3D LUT)* | **Smooth (up to ~60 fps; no longer capped at 30 fps)** | **Smooth up to ~60 fps normally; steady hold during sustained heavy AF-C / 45MP capture without 8 ms double-flip stutter** | Reverse single-pass `Layer 0 → Live` feeds the already-graded+HDF NV12 directly to Wave5 (**`29.97 fps`**, `1280×852`) with zero duplicate XM6 pass. `r24`/`r25` pre-encoded NCDT + `PAIRQ` background copy + still-XM6 avoidance cut `LIVE_BUSY` from `~4.0 s` to **`~1.7–2.0 s`**. | **★★★★☆ Recommended** |
| **Live Photo only** *(no 3D LUT / HDF / Grain)* | **Stock-smooth (~60 fps)** | **Stock-smooth (60/120 Hz)** | Zero Layer 0 overhead; Wave5 background ring records at **`29.97 fps`**; fast post-shutter save into Apple-scannable `DCIM/100LIVE_`. | **★★★★★ Best Daily Setup** |
| **3D LUT Enabled** *(alone or stacked with HDF / Grain / Live)* | Usable when static, **fluctuates under AF-C / panning / Live** | **Unstable frame rate (60 ↔ 30 fps oscillation & AF-C drops)** | Real Z8 `r11`/`C 4.09` telemetry: 3D LUT adds **`~5.71–11.73 ms`**; stacked with XM6 exceeds `16.67 ms` (`22.5–24.0 ms` under continuous AF-C) and can induce `.MOV` jitter. Disable 3D LUT or its Viewfinder Preview for smooth shooting. | **⚠️ Unstable FPS** |

---

## Quick-Start & Detailed Usage Tutorial

### Step 1: Obtain Official Stock `Z_8_0311.bin`

Every build method requires your own unmodified official Nikon Z8 **`C 3.11`** firmware file (`C 3.12` and pre-patched `.bin` files are rejected):

- **Filename**: `Z_8_0311.bin`
- **Exact Size**: `99,051,117` bytes
- **Exact SHA-256**: `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`
- **Where to obtain**: Nikon withdrew the C 3.11 download page after C 3.12; under Nikon's license terms, use your own archive or the Internet Archive (Wayback Machine) preservation: [`Z_8_0311.bin` (Wayback)](https://web.archive.org/web/20260921081340id_/https://download.nikonimglib.com/archive8/wP5Vr003qbpC07ibhJ666rmRfF47/Z_8_0311.bin) ([original instructions snapshot](https://web.archive.org/web/20260920232234/https://downloadcenter.nikonimglib.com/en/download/fw/606.html)).

### Step 2: Build Offline Using Any of 3 Methods

#### Method 1: Apple Silicon macOS App (`Z8 Patch Builder`, macOS 14+ — Easiest)

Open **`Z8 Patch Builder`** (from GitHub Releases or built from `research/z8-live/nfp-builder/macos/`):
1. Drop your stock `Z_8_0311.bin` into the window (exact size & SHA-256 are verified automatically).
2. Select **`live-filmsim-nofenestra`** (**Recommended `V71.7-r25` No-Fenestra Pure EL1**, default `04.10` / `p0`, automatically includes all 4 relocated NFP `v0.5.1` groups), or toggle `live-filmsim` for the Fenestra 5-plugin edition (`live-filmsim-nofenestra` and `live-filmsim` are mutually exclusive).
3. Click **Build Firmware…**. The app runs `patch.py --check` → builds `.bin` → runs independent `verify.py` → reads back and verifies output SHA-256. Pure EL1 outputs ONLY `Z_8_0410.bin`, `manifest.json`, and `SHA256SUMS.txt` (zero `.wlm` files needed).

```bash
# Build toolkit ZIP & macOS DMG from source (requires Apple clang 21.0.0 + Swift 6.3+):
cd research/z8-live/nfp-builder
python3 -B tools/build_release.py --tag v71.7-r25 --output /tmp/z8-toolkit
python3 -B macos/scripts/build_app.py \
  --toolkit-zip /tmp/z8-toolkit/NikonFirmwarePatch-v71.7-r25-toolkit.zip \
  --output /tmp/z8-app
```

#### Method 2: Cross-Platform Offline CLI (`research/z8-live/nfp-builder/`, macOS / Linux / Windows — No WSL/QEMU Needed)

```bash
git clone --branch z8-c311 https://github.com/YCX81/fenestra-z8.git
cd fenestra-z8/research/z8-live/nfp-builder

python3 -m venv .venv && source .venv/bin/activate   # Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

# 1. Verify stock input
python patch.py /path/to/Z_8_0311.bin --check

# 2A. [Recommended] Build V71.7-r25 No-Fenestra Pure EL1 (Z_8_0410.bin, includes all 4 NFP v0.5.1 groups)
python patch.py /path/to/Z_8_0311.bin \
  --features live-filmsim-nofenestra \
  --version 04.10 --tag p0 \
  --output build/v71r25-nofenestra

# Independent verification (golden 04.10.p0 SHA-256: ba27c84407c6a924e570aee7e95064380f338d3d5a528b8a527d8e975486bf91)
python verify.py /path/to/Z_8_0311.bin build/v71r25-nofenestra/Z_8_0410.bin \
  --features live-filmsim-nofenestra --version 04.10 --tag p0

# 2B. [Optional] Build Fenestra 5-Plugin SDK Edition (V71.7-r17, also exports FENESTRA/ with 6 open-source files)
python patch.py /path/to/Z_8_0311.bin \
  --features live-filmsim \
  --version 04.06 --tag p0 \
  --output build/v71r17-fenestra

# 2C. [Optional] Upstream NFP v0.5.1 only (byte-identical to official v0.5.1; add --code-source source --compiler clang from raw Git clone)
python patch.py /path/to/Z_8_0311.bin \
  --features video-recording log-colour still-photo-tools raw-precapture \
  --version 04.08 --tag p0 \
  --output build/nfp-only
```

#### Method 3: Linux / WSL2 Clean-Room From-Stock Source Build (`from-stock-v71r7/build.py`)

Reconstruct **`V71.7-r25` No-Fenestra Pure EL1** (`Z_8_0410.bin`, MAIN `6bf348f2`) — or `V71.7-r17` Fenestra (`--variant fenestra`) — completely from open-source C/ASM + stock `Z_8_0311.bin` + [`z8-qemu`](https://github.com/YCX81/z8-qemu):

```bash
python3 research/z8-live/from-stock-v71r7/build.py \
  --variant nofenestra \
  --stock /path/to/Z_8_0311.bin \
  --qemu-root /path/to/z8-qemu \
  --output-dir /path/to/out_v71r25
```

---

### 🤖 Copy-Paste AI Packaging Prompt

Want an AI coding assistant (**Claude Code / Codex / Cursor / Antigravity**) to handle the entire offline build and verification for you? Paste this prompt (full bilingual version in **[docs/ai-build-prompt.md](docs/ai-build-prompt.md)**):

```text
Act as my local offline Nikon Z8 firmware build & verification assistant (local files only — never touch cameras or memory cards):
1. Check my OS (macOS/Linux/WSL2), Python 3.10+, and git; ask for my official Z_8_0311.bin path and verify exact size 99051117 B and SHA-256 = d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96.
2. Clone https://github.com/YCX81/fenestra-z8.git (branch z8-c311), enter research/z8-live/nfp-builder/, and ask me to confirm variant (default recommended: live-filmsim-nofenestra Pure EL1 C 4.10; or mutually exclusive live-filmsim 5-plugin; or NFP v0.5.1 only), version/tag, and (on Apple Silicon macOS) whether to also build Z8 Patch Builder.app.
3. Create .venv, install requirements.txt, run patch.py --check -> patch.py build -> independent verify.py, and report exact output paths and SHA-256 (04.10.p0 Pure EL1 must match ba27c84407c6a924e570aee7e95064380f338d3d5a528b8a527d8e975486bf91).
4. Print the exact card setup (Pure EL1 needs only Z_8_0410.bin + empty FENESTRA/ folder; ZF_GRAIN.BIN optional for grain), flashing steps, 3D LUT FPS warning, and stock rollback checklist (reset Image Area to FX first).
```

---

### Step 3: Memory Card Setup & Flashing (`Pure EL1` vs `Fenestra`)

#### Track A: `V71.7-r25` No-Fenestra Pure EL1 (`Z_8_0410.bin`, Recommended)

```text
<Card Root>/
├── Z_8_0410.bin                       # [Update only] Delete from card root after flashing
├── FENESTRA/                          # [Empty folder activates all Pure EL1 features! Zero .wlm / Zero STARTUP-Z8.0]
│   ├── ZF_GRAIN.BIN                   # [Optional · 27,588 B, required ONLY for Zf Film Grain; user-supplied]
│   ├── *.cube / LUTS/<cat>/*.cube     # [Optional] 3D/1D .cube LUTs (<= 2 MiB, ASCII filenames)
│   ├── live-z8.0 / live-z8.1          # [Auto] Dual-slot CRC32 Live Photo config (Primary 100LIVE_ / Legacy)
│   ├── FLMSIM0.CFG / FLMSIM1.CFG      # [Auto] Dual-slot CRC32 FilmSim / HDF / XM6 / Preview config
│   ├── FXLUT0/1.CFG & FXPHOTO0/1.CFG  # [Auto] Dual-slot CRC32 3D LUT switches & active path
│   ├── SLTCARD0/1.CFG, SCSEL0/1.CFG, SC*.REC  # [Auto] C64 preferred card & C10..C64 generational store
│   ├── PORTRAIT0/1.CFG & SQ0/1.CFG    # [Auto] Persistent Portrait Video & S&Q settings
│   └── SAFE.FLAG                      # [Optional manual override] Any file named SAFE.FLAG forces 0 B Safe Bypass
├── DCIM/
│   ├── 100NCZ_8/DSC_xxxx.NEF / .JPG   # Native still photos (14-bit .NEF strictly 0-diff untouched)
│   └── 100LIVE_/DSC_xxxx.JPG + .MOV   # [Default] Apple iOS/macOS direct-import Live Photo folder (hidden in-camera by DCF filter)
└── LIVEDATA/
    ├── 100NCZ_8/DSC_xxxx.MAN / .LVP   # In-camera Live Photo manifest & playback index
    ├── PAIRQ.BIN / PAIRQ.BAK          # [Transient auto-cleaned] Crash-safe dual-buffer CRC32 power-loss resume journal
    └── LIVELOG.BIN                    # [On-demand] Exported via Live Photo → Export Live Log
```

1. **Direct 1-Step Flash**: From stock `C 3.11`, Fenestra `C 4.06`, or any earlier Pure EL1 `C 4.07/4.08/4.09`, copy `Z_8_0410.bin` to card root on a full battery, run **`Setup Menu → Firmware version → Update`**, and **delete `Z_8_0410.bin` afterward**.
2. **Zero-Plugin Activation**: Create an empty **`FENESTRA/`** folder at card root — or, on a freshly formatted card, open **`Setup Menu → Z8 Extensions → Create FENESTRA/ on Card`** directly in-camera to activate immediately!
3. **Confirm**: Verify **`C 4.10`** in `Setup Menu → Firmware version`, and confirm **`Pure EL1 (A:)` / `(B:)`** + `Config Saves: OK` + `USB:ON` in `Z8 Extensions → Diagnostics & Reset`.

#### Track B: Fenestra 5-Plugin SDK Edition (`V71.7-r17`, `Z_8_0406.bin`)

Copy both `Z_8_0406.bin` (delete after flashing) and the exported `FENESTRA/` directory (`STARTUP-Z8.0` + 5 `.wlm` plugins; plus optional user-supplied `ZF_GRAIN.BIN`). See **[docs/features-and-usage.md — Part B](docs/features-and-usage.md#part-b-fenestra-5-plugin-sdk-edition-v717-r17-reference)**.

---

### Step 4: Daily Workflows & Utilities

> For **every single row, option value, status code, HUD symbol, and 4-language string** across `Page 0x5D5` (`Z8 Extensions`) and `Page 0x5D6` (`Select LUT`), see **[docs/features-and-usage.md](docs/features-and-usage.md)**!

- **Live Photo + Direct Apple iOS / macOS Import**:
  1. Set Photo Image Quality to **`JPEG` or `RAW + JPEG`** (RAW-only `.NEF` or `.HIF`-only cannot pair Live clips).
  2. Open **`Setup Menu → Z8 Extensions → Live Photo`**, turn **`Live Capture: On`**, and keep **`Live Folder: Primary 100LIVE_`**.
  3. Wait ~1.5 s in Live View for the 12-segment `◎ LIVE` ring to turn bright white before shooting; wait ~1.7–2.0 s after shutter release for `◎ LIVE` to stop flashing. In Playback, press **`REC`** on any `◎ LIVE` photo to play audio+video via Nikon's native player.
  4. **Direct Apple Live Photo Import**: Connect via USB-C or card reader to iPhone / iPad / Mac Photos and import **`DCIM/100LIVE_`** (`DSC_xxxx.JPG` + `DSC_xxxx.MOV` share a matching Apple Content Identifier UUID and import natively as **Apple Live Photos**!). If power is lost mid-copy, `LIVEDATA/PAIRQ.BIN/.BAK` automatically finishes the background `.JPG` pairing 2.5 s after the next boot.
- **FilmSim (Zf Grain) & Ricoh Optical HDF**:
  - Open **`Z8 Extensions → Film Sim / HDF`** to set `Optical HDF` (`Off/Weak/Medium/Strong` — works without `ZF_GRAIN.BIN`) or `Film Grain` (18 levels, `Sharp` default preserves 45.4MP acutance, requires user-supplied `FENESTRA/ZF_GRAIN.BIN`). Keep `XM6 Engine: Auto`; run `XM6 Self-Test` to verify `PASS 4/4`.
- **3D LUT Grading**:
  - Put `.cube` files (`<= 2 MiB`, ASCII names) in `FENESTRA/LUTS/<category>/` or `FENESTRA/`, select in **Photo Shooting Menu Row 47 `Select LUT`**, and gate preview/still/live independently in **`Z8 Extensions → 3D LUT Grading`**. Remember to turn off `Viewfinder Preview` or 3D LUT when stable FPS is required.
- **C64 Slots, Portrait Video & Slow & Quick Motion (`S&Q`)**:
  - **C64**: Switch `64 / 32 / 9` slots live in `Z8 Extensions → C64 Slots`; cycle `[FC]C-10..C-64` with `Fn` + Command Dial.
  - **Portrait Video**: Inline toggle on Root Row 4, persisted across reboots in `PORTRAIT0/1.CFG`.
  - **Slow & Quick (`S&Q`)**: Choose from **5 Overcrank Slow modes (`-> 24p/25p/30p/50p/60p`)** and **6 Undercrank Fast modes (`2x/4x/8x/12x/24x/30x`)**; press **`Fn2`** (default shortcut) in Video LiveView standby to cycle presets live with a gold (Slow) or cyan (Fast) OSD badge and automatic audio mute.
- **Read-Only WinLab USB Diagnostic Probe (`TOOLS/z8_nf_probe.py`)**:
  - Located in [`research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/tools/`](research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/tools/). Works driver-free via Windows WPD (`pip install comtypes`) or macOS/Linux PyUSB (`pip install pyusb` + `libusb`; run `killall ptpcamerad` on macOS if busy):
    ```bash
    python z8_nf_probe.py info
    python z8_nf_probe.py selftest-ro
    python z8_nf_probe.py snap --count 5 --interval 1.0 --out z8_diag.json
    ```
- **Safe Bypass & Reverting to Official Stock Firmware**:
  - **0 B Safe Bypass**: Boot without a card, without `FENESTRA/`, or place an empty **`SAFE.FLAG`** at card root or `FENESTRA/SAFE.FLAG`.
  - **Reverting to Stock (`Z_8_0311.bin`)**: **ALWAYS reset `Photo Shooting Menu → Image area` back to `FX` before flashing official stock firmware** (prevents black live view from custom crop ratios), then flash `Z_8_0311.bin` normally (the Z8 allows downgrades and same-version flashes).

---

## Verification Matrix & Precautions

### `V71.7-r25` No-Fenestra Pure EL1 (`Z_8_0410.bin` / `6bf348f2` / `0xd5be0a7a`) Receipts

| Verification Suite | Result | Verified Scope |
| :--- | :---: | :--- |
| **Physical Nikon Z8 Hardware** | **PASS (`physical_camera_verified = true`)** | Flashed and verified on the author's physical Nikon Z8 (`Z_8_0410.bin`, `C 4.10`); root-fixes driven by real Z8 `C 4.08`/`C 4.09` WinLab USB telemetry. |
| **81.8 MB Static Hard-Audit** | **PASS** | `37/37` Fenestra hooks accounted for (`30` exact stock restored + `2` PB + `2` Stage1 + `3` read-only USB PTP); `0` Fenestra signatures, `0` `tlbi/at/ttbr/eret`, `0` FP, `0` non-kernel SIMD, `0` Q-spills, `0` Split LL/SC, `0` writable ROM sections, `0` missing CJK glyphs; 3-way 99 MB container round-trip verified. |
| **CEVA-XM6 Cycle-Accurate Sim** | **PASS (`72/72` + 15 fused)** | Fused Slice `15/15` + `dcli` Grain `25/25` + HDF `32/32`, `0` `rcheck` violations. |
| **Host ASan + UBSan Suites** | **PASS (`98/98`)** | Layer0 `24/24` (incl. Suite 24 continuous half-press AF + `hold_60hz` + `0` 8 ms double-flips + still XM6 avoidance) + LutCore `11/11` + XM6 Bridge `32/32` + Model 2A `16/16` (pre-encoded NCDT + `PAIRQ.BIN/.BAK`) + `nf_ptp` `9/9` + PhotoMenu `6/6`. |
| **ARM64 Unicorn Machine-Code** | **PASS (`31/31`)** | `test_nf_ptp_unicorn` `4/4` (6 read-only rejection checks) + EVF full chain `27/27`. |
| **Whole-Guest `z8-qemu` (5 Suites + Lab E2E)** | **PASS (`0` panics)** | Suite 1 Menu/Persistence/Standby/Safe-Bypass `28/28`; Suite 2A Live toggle `DCIM/100LIVE_` UUID match; Suite 2B Cold-boot FilmSim+Live (`photos_completed=1`, `live_applied=479`); Suite 3 Native EX MCU EVF `9/9`; Suite 4 Power-loss corrupt `PAIRQ.BIN` `.BAK` resume `9/9`; Local single-session Live → PLAY → REC E2E PASS (`z8_unk=0`, `z9_unk=0`, `panics=0`). |

> *Note: Fenestra 5-Plugin **`V71.7-r17` (`9be010ef` / `0x03492697`)** also passes CEVA-XM6 `57/57`, 0-Q-Spill `1,549` funcs, Host ASan+UBSan `72/72`, ARM64 Unicorn `11/11`, and Whole-Guest QEMU `#19/#20/#21-r17` `72/72` (`physical_camera_verified = false`).*

### Known Limits & Usage Precautions

| Area / Feature | Trigger Condition | Observed Consequence & Mitigation |
| :--- | :--- | :--- |
| **3D LUT Frame-Rate Instability** | Enabling 3D LUT (especially on EVF, continuous AF-C, or with HDF/Grain/Live) | 3D LUT pushes frame time past the 60 Hz budget, causing unstable FPS / drops. Disable 3D LUT or turn off `3D LUT Grading → Viewfinder Preview` for smooth shooting. |
| **Interrupting `◎ LIVE` Post-Roll / Save** | Switching to Movie, repeatedly pressing Playback, powering off, or ejecting card while `◎ LIVE` is flashing `BUSY` | Aborts Wave5 `.MOV` write and risks hang/freeze. Wait ~1.7–2.0 s until `◎ LIVE` returns steady ready (`PAIRQ.BIN/.BAK` automatically resumes interrupted background `100LIVE_` `.JPG` copies on next boot). |
| **Live Photo Image Quality** | RAW-only (`.NEF`) or `SDR/HLG HEIF` (`.HIF`) without `.JPG` | Pairing requires `.JPG` — always select **`JPEG` or `RAW + JPEG`** for Live Photo. |
| **Enabling 3D LUT Before HDF** | Allocating LUT preview workspace before enabling HDF if pool straddles a 512 MiB boundary | XM6 safely falls back to ARM NEON (lower FPS). Run `3D LUT Grading → Reset Preview Pool` or reboot. |
| **Missing `ZF_GRAIN.BIN` or `FENESTRA/`** | Omitting user-supplied `FENESTRA/ZF_GRAIN.BIN` or using a card without `FENESTRA/` | Without `ZF_GRAIN.BIN`, only Grain is inactive (HDF, Live, LUT, C64, Portrait, S&Q all work). Without `FENESTRA/`, Safe Bypass activates (`0 B` dormant); create `FENESTRA/` directly in-camera. |
| **Reverting to Stock Without `FX`** | Flashing stock `C 3.11`/`C 3.12` while still set to `4:3 / 2.39:1 / 65:24` crop | Stock firmware rejects unknown crop IDs (black live view). **Always reset Image Area to `FX` first.** |

---

## Developer Builds (Core SDK & Source Audit)

```bash
# 1. Build standalone .wlm SDK module (Fenestra track; no stock firmware required)
python host/build_sdk_module.py examples/hello/module.c --id hello --target z8-c311 --output-dir build/hello-z8

# 2. Build QEMU-only Z8 Core MAIN (NEVER flash to camera; input 81,807,709 B stock C3.11 MAIN)
python host/build_z8_core.py --firmware /absolute/path/to/z8-c311-main.bin --output-dir build/z8-core-local

# 3. Verify tracked source inventory before committing
python -B verify_source.py
```

---

## Documentation & License

- **Complete User & Menu Reference**: **[Complete Feature & Menu Reference (EN)](docs/features-and-usage.md)** · [详细使用教程与全菜单选项/文本详解 (简体中文)](docs/features-and-usage.zh-CN.md)
- **Copy-Paste AI Packaging Prompt**: **[docs/ai-build-prompt.md](docs/ai-build-prompt.md)** (Claude Code / Codex / Cursor / Antigravity)
- **Builders & Read-Only USB Probe**: [Offline Builder `nfp-builder/`](research/z8-live/nfp-builder/README.md) · [Clean-Room From-Stock `from-stock-v71r7/`](research/z8-live/from-stock-v71r7/README.md) · [Read-Only USB Probe Guide](research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/tools/README-USB-PROBE.txt)
- **Core & SDK Docs**: [Getting Started](docs/getting-started.md) · [Architecture](docs/architecture.md) · [SDK API Reference](docs/api-reference.md) · [Module Development](docs/module-development.md) · [Module Format](docs/module-format.md) · [Debugging & PTP](docs/debugging.md) · [Porting Guide](docs/porting.md)
- **Z8 Live Archive**: [Live Source Map](research/z8-live/README.md) · [Stock-to-v36 Reconstruction](research/z8-live/from-stock/README.md) · [V62 Release Notes](research/z8-live/build-tools/livediag/feat-onemov/RELEASE-v62.md) · [Core Port Notes](port-z8/PORT-STATUS.md)
- **Companion Emulator**: [`YCX81/z8-qemu`](https://github.com/YCX81/z8-qemu)
- **License**: [CC BY-NC-SA 4.0](LICENSE) with the [Commercial Photography Exception](EXCEPTIONS.md) and [Z8 Adaptation Terms](LICENSE-Z8.md). Using the software for paid photography and filmmaking is explicitly permitted; selling covered software, modules, or paid flashing services is **not** permitted. Third-party components retain their respective licenses.
