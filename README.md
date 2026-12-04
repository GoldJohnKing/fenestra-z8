# Fenestra for Nikon Z8 (`C3.11`)

**English** | [简体中文](README.zh-CN.md) · [Complete Feature & Menu Reference (EN)](docs/features-and-usage.md) | [详细使用教程与全菜单选项/文本详解 (中文)](docs/features-and-usage.zh-CN.md) · [Copy-Paste AI Build Prompt](docs/ai-build-prompt.md)

`fenestra-z8` is the **Nikon Z8 (firmware C 3.11)** open-source firmware extension and SDK repository (default branch: `z8-c311`, built on [WonderLantern/Fenestra](https://github.com/WonderLantern/Fenestra) and [XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch) `v0.5.1`).

It spans three clearly organized tracks — centered on our latest **`V71.7-r31` No-Fenestra Pure EL1 (`C 4.16`)** flagship firmware (built directly on our physically camera-verified `V71.7-r25` `C 4.10` and `V71.7-r29` `C 4.14` baselines):

1. **[Latest Flagship · Pure EL1] `V71.7-r31` No-Fenestra Pure EL1 (`Z_8_0416.bin`, displays `C 4.16`, internal `04.16.p0`, Build ID `0xb99c5ff2`, MAIN `34ab1a4d`)**
   - **100% Zero-Fenestra / Zero `.wlm` / Zero `STARTUP-Z8.0` / Zero `BOOT-Z8.FLAG`**: Everything runs natively in EL1 behind **Setup Menu Row 0 (`Z8 Extensions`, Page `0x5D5`)**, native **Photo Shooting Menu Row 47 (`Select LUT`, Page `0x5D6`)**, and **`r31` Native Nikon S&Q UI** (**Video Shooting Menu Row 45 → Page `0x551`**, **`g2` Custom Controls Row 94**, and **`g1` Video `i`-Menu Row 39**) with full 4-language UI (EN / 简体中文 / 繁體中文 / JA) and instant `0 B` Safe Bypass.
   - **What's New Across `r26`–`r31` (`C 4.11` → `C 4.16`)**:
     - **`r26` (`C 4.11`)**: Dynamic twisted-torus Nikon Zf Film Grain, unlocked Live Photo Medium/Large grain sizes (`3/5/9`), `12 Mbps` HEVC Live Photo, updated CEVA-XM6 DSP ELF (`69/69` `dcli.exe` 0-diff).
     - **`r27` (`C 4.12`)**: **3-Style Optical HDF** (**Standard / Black Mist / White Mist**) accelerated on EXPEED 7 CEVA-XM6 Core 0 Slot 41 and ARM NEON.
     - **`r28` (`C 4.13`)**: 6 real-Z8 live-USB forensic fixes — AF-C 100% shutter sound & Live pairing, `START+1` preemption protection, burst 3D LUT zero-flash, EVF 30 fps yield, smooth 16 fps `◎ LIVE` animation, and `cl==0` 500 ms ticket fallback.
     - **`r29` (`C 4.14`, physically verified on Nikon Z8)**: **AF-S unconfirmed (`a2: Focus priority` white-box) `EV_C0` real-exposure HUD busy gate** + 500 ms lone unconfirmed press silent drop — completely eliminates phantom `◎ LIVE` spinning when Nikon blocks focus-unconfirmed AF-S shots.
     - **`r30` (`C 4.15`)**: **Full Dual-Pipeline S&Q (Slow & Quick Motion)** across **both Pipeline B** (Apple ProRes 422 HQ / ProRes RAW HQ / N-RAW + Pipe B auto-mute + dual-stream lockstep decimation + REC orientation lock) **and Pipeline A** (H.265 / H.264 / Proxy MP4), with dual VPS + SPS VUI FPS rewrite (`0x402F72F8`) and Nikon `NCTG` Tag `0x0016` playback FPS override (`0x406D2900`) so camera playback and NLEs honor slow/fast playback natively.
     - **`r31` (`C 4.16`)**: **Native Nikon S&Q UX Integration** — native **Video Shooting Menu Row 45 → Page `0x551`** (14 rows: Off + 5 Slow + 6 Fast + Auto Mute), **`g2` Custom Controls Row 94** (bind S&Q to any of 16 dial-capable buttons across Banks A–D with Press+Dial & `f6` latch + yellow `[S&Q]` hold pill / calm white HUD OSD), **`g1` Video `i`-Menu Row 39** (native `0x810C` filmstrip icon, OK & Command Dial live switching, strict Photo `f1` isolation), and updated `C 4.16 Pure EL1 +USB` DIAG readout.
   - **All-in-One Features Out of the Box**: Continuous Live Photo (**default `DCIM/100LIVE_` direct Apple iOS/macOS Live Photo import** + pre-encoded NCDT + crash-safe `LIVEDATA/PAIRQ.BIN/.BAK` power-loss resume), **3-Style Optical HDF & Dynamic Zf 18-level Film Grain (EXPEED 7 CEVA-XM6 DSP)**, native **Photo Menu Row 47 3D LUT**, **Dual-Card C64 Picture Control Slots (`[FC]C-10..C-64`)**, persistent **Portrait Video**, **Dual-Pipeline Native S&Q**, **Read-Only WinLab USB PTP diagnostics**, plus **all 4 relocated upstream NFP `v0.5.1` feature groups** (Open-Gate 8.3K/4.1K 120p N-RAW 3:2, S-Log3/Log3G10, 10-bit SDR HEIF, 4:3/2.39:1/65:24 still crops, in-camera pixel-shift merge, C15/C30 RAW pre-capture).
2. **Fenestra 5-Plugin SDK Edition (`V71.7-r17`, `Z_8_0406.bin`, displays `C 4.06`, Build ID `0x03492697`, MAIN `9be010ef`)**
   - Clean 7-row **Fenestra** Home + **Plugin Manager** with 5 open-source trilingual `.wlm` plugins (`filmsim.wlm`, `livephoto.wlm`, `lut.wlm`, `slotcard.wlm`, `portrait.wlm`), for users who want dynamic `.wlm` loading or in-camera `filmsim.wlm` per-NP3 recipe binding buttons.
3. **Core Extension Runtime & `.wlm` Module SDK (`src/`, `host/`, `examples/`, `modules/`)**
   - Developer toolkit for compiling standalone AArch64 C `.wlm` modules and [`z8-qemu`](https://github.com/YCX81/z8-qemu) emulation images.

> [!IMPORTANT]
> **Read Before Building, Flashing, or Testing**
> - **No proprietary files are distributed**: This repository contains **zero** prebuilt firmware binaries (`.bin` / `.main`), Nikon keys, `ZF_GRAIN.BIN` tables, or user `.cube` LUT files. You must supply your own official unmodified Nikon Z8 `C 3.11` update container `Z_8_0311.bin` (`99,051,117` bytes, SHA-256 `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`).
> - **Never flash raw `.main` images**: Raw `.main` outputs from `host/build_z8_core.py` or `--main-only` are strictly for [`z8-qemu`](https://github.com/YCX81/z8-qemu) emulation. Only fully wrapped, `verify.py`-checked `Z_8_NNNN.bin` containers are flashable camera packages.
> - **Honest Verification Status**:
>   - **`V71.7-r31` (`Z_8_0416.bin`, `C 4.16`, `0xb99c5ff2`)** and **`V71.7-r30` (`Z_8_0415.bin`, `C 4.15`, `0x834b413a`)** are currently marked **`physical_camera_verified = false`** pending final physical Nikon Z8 flash sign-off. `r31` passes full 81.8 MB static hard-audit (82 Stage 1 hooks / 0 Fenestra sigs / 0 Q-spills), CEVA-XM6 `dcli.exe` `69/69`, Host ASan+UBSan `118/118`, ARM64 Unicorn `44/44`, and Unified QEMU `11.1.1` 6-flow Native S&Q E2E (`z8_unk=0, z9_unk=0, panics=0`), while `r30` additionally passed all 5 WinLab whole-guest QEMU suites + Mac Lab 2/2 E2E.
>   - Prior Pure EL1 milestones **`V71.7-r25` (`C 4.10`, `0xd5be0a7a`)** and **`V71.7-r29` (`C 4.14`, `0xb9fb8205`)** were flashed and verified on the author's physical Nikon Z8 (**`physical_camera_verified = true`**). Fenestra 5-plugin `V71.7-r17` remains `physical_camera_verified = false`.

---

## `V71.7-r31` (`C 4.16`) Native S&Q, 3-Style HDF & Pure EL1 Gallery

### New in `r27`–`r31`: Native S&Q (`Video Menu` / `g2` / `g1` / Live Dial) & 3-Style Optical HDF

| Video Shooting Menu Row 45: `Slow & Quick (S&Q)` | Native S&Q Submenu (`Page 0x551`, `Slow -> 24p`) |
| :---: | :---: |
| ![Video Menu Row 45 S&Q](docs/images/v717r31-video-menu-row45-sq.png) | ![Page 0x551 S&Q Menu](docs/images/v717r31-page551-sq-menu.png) |
| **`g2` Custom Controls: `Fn2` Bound to S&Q** | **`g1` Video `i`-Menu: Native `S&Q` Tile (`0x810C`)** |
| ![g2 Fn2 Bound to S&Q](docs/images/v717r31-g2-fn2-bound-sq.png) | ![g1 Video i-Menu S&Q Tile](docs/images/v717r31-g1-imenu-bound-sq.png) |
| **Video LiveView: `Fn2` Hold + Dial Yellow `[S&Q]` Pill** | **Video `i`-Menu Live Dial Switching (`Slow 30p`)** |
| ![LiveView Fn2 Hold S&Q Pill](docs/images/v717r31-liveview-sq-hold-dial.png) | ![Video i-Menu S&Q Live](docs/images/v717r31-video-imenu-sq-live.png) |
| **Native Firmware Version Confirming `C 4.16`** | **`Z8 Extensions → Diagnostics` (`C 4.16 Pure EL1 +USB`)** |
| ![Firmware Version C 4.16](docs/images/v717r31-firmware-c416.png) | ![Diagnostics C 4.16](docs/images/v717r31-ext-diag-c416.png) |

| 3-Style Optical HDF: `Standard` | 3-Style Optical HDF: `Black Mist` | 3-Style Optical HDF: `White Mist` |
| :---: | :---: | :---: |
| ![HDF Standard](docs/images/v717r30-hdf-standard.png) | ![HDF Black Mist](docs/images/v717r30-hdf-blackmist.png) | ![HDF White Mist](docs/images/v717r30-hdf-whitemist.png) |

### Core Pure EL1 Menus, Live Photo, 3D LUT, EVF & Safe Bypass

| Setup Menu Row 0: `Z8 Extensions` | `Z8 Extensions` Root (`Pure EL1 (A:)`) |
| :---: | :---: |
| ![Setup Menu Row 0 Z8 Extensions](docs/images/v717r25-setup-menu-zh.png) | ![Z8 Extensions Root Menu](docs/images/v717r25-ext-root-zh.png) |
| **Subview 1: `Live Photo` (`Primary 100LIVE_` + Stats)** | **Subview 2: `Film Sim / HDF` (Zf Grain + 3-Style HDF)** |
| ![Live Photo Subview](docs/images/v717r25-ext-livephoto-zh.png) | ![FilmSim and HDF Subview](docs/images/v717r25-ext-filmsim-zh.png) |
| **Photo Shooting Menu Row 47: `Select LUT` (`Ready`)** | **Live View with Real-Time 3D LUT Active** |
| ![Photo Menu Select LUT](docs/images/v717r25-photo-lut-selected-zh.png) | ![Live View LUT Active](docs/images/v717r25-liveview-lut-active.png) |
| **Live View `◎ LIVE` 12/12 Bright White Ready** | **Single Playback Top-Left `◎ LIVE` Badge** |
| ![Live View Ready](docs/images/v717r25-liveview-ready.png) | ![Playback LIVE Badge](docs/images/v717r25-playback-live-badge.png) |
| **Playback `REC` Native Movie Bridge Handoff** | **Native EX MCU Driven EVF Composite** |
| ![Playback REC Bridge](docs/images/v717r25-playback-rec-bridge.png) | ![EVF Composite](docs/images/v717r25-evf-composite.png) |
| **Safe Bypass (`No Card` / No `FENESTRA/`, `0 B`)** | **Safe Bypass (`SAFE.FLAG` Detected, `0 B`)** |
| ![Safe Bypass No Card](docs/images/v717r25-safe-bypass-nocard-zh.png) | ![Safe Bypass SAFE.FLAG](docs/images/v717r25-safe-bypass-flag-zh.png) |

---

## ⚠️ Frame-Rate & Performance Matrix (Read Before Shooting)

> [!WARNING]
> **IMPORTANT: Enabling 3D LUT Causes Unstable Viewfinder & AF Frame Rates!**
> Measured directly on a physical Nikon Z8 via WinLab USB telemetry (`r11_evf_fast` 112 samples + `C 4.09` 20.2 s / 81-sample capture):
> - The **3D LUT stage alone** adds **`~5.71 ms` median** (spiking up to **`~11.73 ms`** under AF-C / CPU2 contention).
> - On the EVF (`1280×852`, +56% more pixels than the `1024×682` rear LCD) with **3D LUT + Zf Grain + HDF** enabled, stationary live view already sits at **`16.59 ms` median** (right on the `16.67 ms` 60 Hz cliff); continuous half-press AF-C or panning pushes `frame_us` to **`22.5–24.0 ms`**, causing noticeable frame-rate instability (60 ↔ 30 fps oscillation and dropped frames).
> - Even with async 2-bank XM6 overlap, VSync-locked `hold_60hz`, 16-row SMP stripes, and `r28` burst 3D LUT zero-flash / EVF yield improvements, **enabling 3D LUT still causes unstable frame rates under heavy EVF / AF-C load**.
> - **Recommendation**: Whenever smooth, consistent frame rate matters, **turn off 3D LUT** or disable **`Z8 Extensions → 3D LUT Grading → Viewfinder Preview`** (leaving Still JPEG grading or disabling LUT altogether).

### HDF + Film Grain + Live Photo Combination Performance Matrix

> **Honest Telemetry Note**: The timings below cite verified real-Z8 `C 4.08` / `C 4.09` / `r11` WinLab USB captures (XM6 avg `8.43 ms`, plane copy `~2.55 ms`, 3D LUT median `~5.71 ms`) combined with our physically verified `C 4.10` / `C 4.14` baselines and `C 4.16` pipeline architecture — zero unmeasured numbers are fabricated.

| Feature Combination | Rear LCD (`1024×682`) | Viewfinder EVF (`1280×852`) | Live `.MOV` / 45MP Behavior & Telemetry Basis | Verdict |
| :--- | :--- | :--- | :--- | :---: |
| **HDF (any of 3 styles)** / **Film Grain** / **HDF + Film Grain** *(no 3D LUT, no Live)* | **Smooth (~60 fps)** | **Smooth (~60 fps)** | Real Z8 `C 4.08` WinLab USB telemetry: XM6 hardware average **`8.43 ms`** + plane copy **`~2.55 ms`** ≈ **`~11 ms`** total (`<< 16.67 ms` 60 Hz budget). 120 Hz ISP hysteresis + `hold_60hz` prevent panning/AF-C drops. | **★★★★★ Best Daily Setup** |
| **HDF + Film Grain + Live Photo** *(no 3D LUT)* | **Smooth (up to ~60 fps)** | **Smooth up to ~60 fps; steady hold during sustained AF-C / 45MP capture** | Reverse single-pass `Layer 0 → Live` feeds graded+HDF NV12 directly to Wave5 (`29.97 fps`, `1280×852`, `12 Mbps` HEVC since `r26`) with zero duplicate XM6 pass. `r28`/`r29` fix AF-C shutter sound, `START+1` preemption, and AF-S unconfirmed `EV_C0` white-box gating (`LIVE_BUSY ~1.7–2.0 s`). | **★★★★☆ Recommended** |
| **Live Photo only** *(no 3D LUT / HDF / Grain)* | **Stock-smooth (~60 fps)** | **Stock-smooth (60/120 Hz)** | Zero Layer 0 overhead; Wave5 background ring records at **`29.97 fps`** (`12 Mbps` HEVC); fast post-shutter save into Apple-scannable `DCIM/100LIVE_`. | **★★★★★ Best Daily Setup** |
| **3D LUT Enabled** *(alone or stacked with HDF / Grain / Live)* | Usable when static, **fluctuates under AF-C / panning / Live** | **Unstable frame rate (60 ↔ 30 fps oscillation & AF-C drops)** | Real Z8 `r11`/`C 4.09` telemetry: 3D LUT adds **`~5.71–11.73 ms`**; stacked with XM6 exceeds `16.67 ms` (`22.5–24.0 ms` under continuous AF-C). Disable 3D LUT or its Viewfinder Preview for smooth shooting. | **⚠️ Unstable FPS** |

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
2. Select **`live-filmsim-nofenestra`** (**Latest `V71.7-r31` No-Fenestra Pure EL1**, default `04.16` / `p0`, automatically includes all 4 relocated NFP `v0.5.1` groups), or toggle `live-filmsim` for the Fenestra 5-plugin edition (`live-filmsim-nofenestra` and `live-filmsim` are mutually exclusive).
3. Click **Build Firmware…**. The app runs `patch.py --check` → builds `.bin` → runs independent `verify.py` → reads back and verifies output SHA-256. Pure EL1 outputs ONLY `Z_8_0416.bin`, `manifest.json`, and `SHA256SUMS.txt` (zero `.wlm` files needed).

```bash
# Build toolkit ZIP & macOS DMG from source (requires Apple clang 21.0.0 + Swift 6.3+):
cd research/z8-live/nfp-builder
python3 -B tools/build_release.py --tag v71.7-r31 --output /tmp/z8-toolkit
python3 -B macos/scripts/build_app.py \
  --toolkit-zip /tmp/z8-toolkit/NikonFirmwarePatch-v71.7-r31-toolkit.zip \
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

# 2A. [Latest Pure EL1] Build V71.7-r31 No-Fenestra Pure EL1 (Z_8_0416.bin, includes all 4 NFP v0.5.1 groups)
python patch.py /path/to/Z_8_0311.bin \
  --features live-filmsim-nofenestra \
  --version 04.16 --tag p0 \
  --output build/v71r31-nofenestra

# Independent verification (golden 04.16.p0 SHA-256: f3805d446033e5410eb499588ac8458c433aa52f6d2c2101512173ede89ac3f5)
python verify.py /path/to/Z_8_0311.bin build/v71r31-nofenestra/Z_8_0416.bin \
  --features live-filmsim-nofenestra --version 04.16 --tag p0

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

Reconstruct **`V71.7-r31` No-Fenestra Pure EL1** (`Z_8_0416.bin`, MAIN `34ab1a4d`) — or `V71.7-r17` Fenestra (`--variant fenestra`) — completely from open-source C/ASM + stock `Z_8_0311.bin` + [`z8-qemu`](https://github.com/YCX81/z8-qemu):

```bash
python3 research/z8-live/from-stock-v71r7/build.py \
  --variant nofenestra \
  --stock /path/to/Z_8_0311.bin \
  --qemu-root /path/to/z8-qemu \
  --output-dir /path/to/out_v71r31
```

---

### 🤖 Copy-Paste AI Packaging Prompt

Want an AI coding assistant (**Claude Code / Codex / Cursor / Antigravity**) to handle the entire offline build and verification for you? Paste this prompt (full bilingual version in **[docs/ai-build-prompt.md](docs/ai-build-prompt.md)**):

```text
Act as my local offline Nikon Z8 firmware build & verification assistant (local files only — never touch cameras or memory cards):
1. Check my OS (macOS/Linux/WSL2), Python 3.10+, and git; ask for my official Z_8_0311.bin path and verify exact size 99051117 B and SHA-256 = d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96.
2. Clone https://github.com/YCX81/fenestra-z8.git (branch z8-c311), enter research/z8-live/nfp-builder/, and ask me to confirm variant (default latest: live-filmsim-nofenestra Pure EL1 V71.7-r31 C 4.16; or mutually exclusive live-filmsim 5-plugin; or NFP v0.5.1 only), version/tag, and (on Apple Silicon macOS) whether to also build Z8 Patch Builder.app.
3. Create .venv, install requirements.txt, run patch.py --check -> patch.py build -> independent verify.py, and report exact output paths and SHA-256 (04.16.p0 Pure EL1 must match f3805d446033e5410eb499588ac8458c433aa52f6d2c2101512173ede89ac3f5; note r31 is physical_camera_verified=false).
4. Print the exact card setup (Pure EL1 needs only Z_8_0416.bin + empty FENESTRA/ folder; ZF_GRAIN.BIN optional for grain), flashing steps, 3D LUT FPS warning, and stock rollback checklist (reset Image Area to FX first).
```

---

### Step 3: Memory Card Setup & Flashing (`Pure EL1` vs `Fenestra`)

#### Track A: `V71.7-r31` No-Fenestra Pure EL1 (`Z_8_0416.bin`, Latest Flagship)

```text
<Card Root>/
├── Z_8_0416.bin                       # [Update only] Delete from card root after flashing
├── FENESTRA/                          # [Empty folder activates all Pure EL1 features! Zero .wlm / Zero STARTUP-Z8.0]
│   ├── ZF_GRAIN.BIN                   # [Optional · 27,588 B, required ONLY for Zf Film Grain; user-supplied]
│   ├── *.cube / LUTS/<cat>/*.cube     # [Optional] 3D/1D .cube LUTs (<= 2 MiB, ASCII filenames)
│   ├── live-z8.0 / live-z8.1          # [Auto] Dual-slot CRC32 Live Photo config (Primary 100LIVE_ / Legacy)
│   ├── FLMSIM0.CFG / FLMSIM1.CFG      # [Auto] Dual-slot CRC32 FilmSim / 3-Style HDF / XM6 / Preview config
│   ├── FXLUT0/1.CFG & FXPHOTO0/1.CFG  # [Auto] Dual-slot CRC32 3D LUT switches & active path
│   ├── SLTCARD0/1.CFG, SCSEL0/1.CFG, SC*.REC  # [Auto] C64 preferred card & C10..C64 generational store
│   ├── PORTRAIT0/1.CFG & SQ0/1.CFG    # [Auto] Persistent Portrait Video & Native S&Q (mode/auto-mute/g1/g2 bindings)
│   └── SAFE.FLAG                      # [Optional manual override] Any file named SAFE.FLAG forces 0 B Safe Bypass
├── DCIM/
│   ├── 100NCZ_8/DSC_xxxx.NEF / .JPG   # Native still photos (14-bit .NEF strictly 0-diff untouched)
│   └── 100LIVE_/DSC_xxxx.JPG + .MOV   # [Default] Apple iOS/macOS direct-import Live Photo folder (hidden in-camera by DCF filter)
└── LIVEDATA/
    ├── 100NCZ_8/DSC_xxxx.MAN / .LVP   # In-camera Live Photo manifest & playback index
    ├── PAIRQ.BIN / PAIRQ.BAK          # [Transient auto-cleaned] Crash-safe dual-buffer CRC32 power-loss resume journal
    └── LIVELOG.BIN                    # [On-demand] Exported via Live Photo → Export Live Log
```

1. **Direct 1-Step Flash**: From stock `C 3.11`, Fenestra `C 4.06`, or any earlier Pure EL1 `C 4.07`–`C 4.15`, copy `Z_8_0416.bin` to card root on a full battery, run **`Setup Menu → Firmware version → Update`**, and **delete `Z_8_0416.bin` afterward**.
2. **Zero-Plugin Activation**: Create an empty **`FENESTRA/`** folder at card root — or, on a freshly formatted card, open **`Setup Menu → Z8 Extensions → Create FENESTRA/ on Card`** directly in-camera to activate immediately!
3. **Confirm**: Verify **`C 4.16`** in `Setup Menu → Firmware version`, and confirm **`Pure EL1 (A:)` / `(B:)`** + **`C 4.16 Pure EL1 +USB`** + `Config Saves: OK` + `USB:ON` in `Z8 Extensions → Diagnostics & Reset`.

#### Track B: Fenestra 5-Plugin SDK Edition (`V71.7-r17`, `Z_8_0406.bin`)

Copy both `Z_8_0406.bin` (delete after flashing) and the exported `FENESTRA/` directory (`STARTUP-Z8.0` + 5 `.wlm` plugins; plus optional user-supplied `ZF_GRAIN.BIN`). See **[docs/features-and-usage.md — Part B](docs/features-and-usage.md#part-b-fenestra-5-plugin-sdk-edition-v717-r17-reference)**.

---

### Step 4: Daily Workflows & Utilities

> For **every single row, option value, status code, HUD symbol, and 4-language string** across `Page 0x5D5` (`Z8 Extensions`), `Page 0x5D6` (`Select LUT`), and `Page 0x551` / `g2` / `g1` (Native S&Q), see **[docs/features-and-usage.md](docs/features-and-usage.md)**!

- **Live Photo + Direct Apple iOS / macOS Import**:
  1. Set Photo Image Quality to **`JPEG` or `RAW + JPEG`** (RAW-only `.NEF` or `.HIF`-only cannot pair Live clips).
  2. Open **`Setup Menu → Z8 Extensions → Live Photo`**, turn **`Live Capture: On`**, and keep **`Live Folder: Primary 100LIVE_`**.
  3. Wait ~1.5 s in Live View for the 12-segment `◎ LIVE` ring to turn bright white before shooting; wait ~1.7–2.0 s after shutter release for `◎ LIVE` to stop flashing. In AF-S (`a2: Focus priority`), if Nikon blocks an unconfirmed white-box press, `r29+` keeps `◎ LIVE` calm via the `EV_C0` real-exposure gate and silently drops the press after 500 ms. In Playback, press **`REC`** on any `◎ LIVE` photo to play audio+video via Nikon's native player.
  4. **Direct Apple Live Photo Import**: Connect via USB-C or card reader to iPhone / iPad / Mac Photos and import **`DCIM/100LIVE_`** (`DSC_xxxx.JPG` + `DSC_xxxx.MOV` share a matching Apple Content Identifier UUID and import natively as **Apple Live Photos**!). If power is lost mid-copy, `LIVEDATA/PAIRQ.BIN/.BAK` automatically finishes the background `.JPG` pairing 2.5 s after the next boot.
- **FilmSim (Dynamic Zf Grain) & 3-Style Optical HDF**:
  - Open **`Z8 Extensions → Film Sim / HDF`** to set `Optical HDF` (`Off/Weak/Medium/Strong` — works without `ZF_GRAIN.BIN`), choose **`HDF Style`** (**`Standard` / `Black Mist` / `White Mist`**), or enable `Film Grain` (18 levels with dynamic twisted-torus phase & `Sharp` default preserving 45.4MP acutance; requires user-supplied `FENESTRA/ZF_GRAIN.BIN`). Keep `XM6 Engine: Auto`; run `XM6 Self-Test` to verify `PASS 4/4`.
- **Native Dual-Pipeline Slow & Quick Motion (`S&Q`)**:
  - **Video Shooting Menu Row 45 (`Slow & Quick (S&Q)` → Page `0x551`)**: Select **Off**, **5 Overcrank Slow modes (`-> 24p/25p/30p/50p/60p`)**, **6 Undercrank Fast modes (`2x/4x/8x/12x/24x/30x`)**, and **Auto Mute Audio**. Works natively on **both Pipeline A (H.265 / H.264 / Proxy MP4)** and **Pipeline B (ProRes 422 HQ / ProRes RAW HQ / N-RAW)** with dual VPS+SPS VUI FPS rewrite and `NCTG` Tag `0x0016` playback FPS override.
  - **`g2` Custom Controls (Row 94)**: Bind S&Q to any of **16 dial-capable buttons** (`Fn1`, `Fn2`, `Fn3`, `DISP`, `ISO`, `EV`, `AF-ON`, `SUB-OK`, `L-Fn`, etc.) across Banks A–D; hold the button and spin the Main/Sub Command Dial (or enable Nikon `f6` latch) to switch S&Q live with the yellow **`[S&Q]`** hold pill and calm white HUD badge.
  - **`g1` Video `i`-Menu (Row 39)**: Place the native `S&Q` filmstrip tile (`0x810C`) on any Video `i`-Menu slot to open Page `0x551` via `OK` or spin Command Dials directly inside the Video `i`-Menu (strictly isolated from Photo `f1`).
  - **`Z8 Extensions → Slow & Quick (S&Q)`**: Master enable/disable switch, one-click mode reset, live `g2`/`g1` binding summary, and `R/D/K/i` diagnostics.
- **3D LUT Grading, C64 Slots & Portrait Video**:
  - **3D LUT**: Put `.cube` files (`<= 2 MiB`, ASCII names) in `FENESTRA/LUTS/<category>/` or `FENESTRA/`, select in **Photo Shooting Menu Row 47 `Select LUT`**, and gate preview/still/live independently in **`Z8 Extensions → 3D LUT Grading`**. Turn off `Viewfinder Preview` or 3D LUT when stable FPS is required.
  - **C64**: Switch `64 / 32 / 9` slots live in `Z8 Extensions → C64 Slots`; cycle `[FC]C-10..C-64` with `Fn` + Command Dial.
  - **Portrait Video**: Inline toggle on Root Row 4, persisted across reboots in `PORTRAIT0/1.CFG`.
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

### `V71.7-r31` (`C 4.16`) & `V71.7-r30` (`C 4.15`) No-Fenestra Pure EL1 Receipts

| Verification Suite | Result | Verified Scope |
| :--- | :---: | :--- |
| **Physical Nikon Z8 Hardware** | **`r31`/`r30`: `physical_camera_verified = false`**<br>**`r25`/`r29` baseline: `true`** | `V71.7-r25` (`C 4.10`) and `V71.7-r29` (`C 4.14`, AF-S `EV_C0` gate + 3-style HDF + dynamic Zf grain + AF-C shutter fixes) were flashed and verified on the author's physical Nikon Z8. `V71.7-r30` (`C 4.15`) & `V71.7-r31` (`C 4.16`) remain `physical_camera_verified = false` until final camera sign-off. |
| **81.8 MB Static Hard-Audit (`r31`)** | **PASS** | **82 Stage 1 hooks** (incl. 18 S&Q hooks + 12 RAM-init patches), **65 compiled EL1 units**, `0` Fenestra signatures, `0` `tlbi/at/ttbr/eret`, `0` FP, `0` non-kernel SIMD, `0` Q-spills, `0` Split LL/SC, `0` writable ROM sections, `0` missing CJK glyphs; 3-way 99 MB container round-trip (`Z_8_0416.bin`, `f3805d44...`) verified. |
| **CEVA-XM6 Cycle-Accurate Sim (`r26`–`r31`)** | **PASS (`69/69`)** | `dcli.exe` `69/69` 0-diff (dynamic twisted-torus Zf Grain + 3-style HDF Standard / Black Mist / White Mist), `0` `rcheck` violations. |
| **Host ASan + UBSan Suites (`r31`)** | **PASS (`118/118`)** | `test_sq_r31_host` `9/9` (native Video Menu/g1/g2/f6/Bank A–D/dual-slot `SQ0/1.CFG`) + Layer0 `24/24` + LutCore `11/11` + XM6 Bridge `32/32` + Model 2A `16/16` + `nf_ptp` `9/9` + PhotoMenu `6/6` + r30 S&Q `11/11`. |
| **ARM64 Unicorn Machine-Code (`r31`)** | **PASS (`44/44`)** | `sq_r31_unicorn` `9/9` + `nf_ptp_unicorn_r31` `4/4` (6 read-only rejection checks) + `r31_fixes_unicorn` `4/4` + `evf_full_unicorn_r31` `27/27`. |
| **Unified QEMU `11.1.1` Lab E2E (`r31`)** | **PASS (`6/6` flows, `0` panics)** | Native Video Shooting Menu Row 45 → Page `0x551` → `g2` Row 94 bind → `g1` Row 39 bind → `Z8 Extensions` DIAG (`C 4.16 Pure EL1 +USB`) → Video LiveView `Fn2` Hold+Dial yellow `[S&Q]` pill & live Video `i`-Menu dial switching (`z8_unk=0`, `z9_unk=0`, `panics=0`). |
| **Whole-Guest 5-Suite QEMU + Mac Lab (`r30`)** | **PASS (`5/5` + `2/2`, `0` panics)** | Predecessor `r30` (`C 4.15`, `e2ba197f`): Suite 1 Menu/Persistence/Standby/Safe-Bypass `28/28`; Suite 2A Live `100LIVE_` UUID; Suite 2B Cold-boot FilmSim+Live; Suite 3 EVF `9/9`; Suite 4 `PAIRQ.BIN/.BAK` resume `9/9`; Mac Lab 2/2 E2E (incl. 3-Style HDF `>25 RMS` pixel diffs). |
| **Offline Builder (`nfp-builder` CLI + macOS App)** | **PASS** | Byte-exact `Z_8_0416.bin` (`f3805d44...`), independent `verify.py` composition contract PASS, `gui-catalog` + `Localizable.xcstrings` + `test_compiled_paths` `8/8` + Swift `UnitTests` `11/11` + `check_repository --all` `0` issues. |

> *Note: Fenestra 5-Plugin **`V71.7-r17` (`9be010ef` / `0x03492697`)** also passes CEVA-XM6 `57/57`, 0-Q-Spill `1,549` funcs, Host ASan+UBSan `72/72`, ARM64 Unicorn `11/11`, and Whole-Guest QEMU `#19/#20/#21-r17` `72/72` (`physical_camera_verified = false`).*

### Known Limits & Usage Precautions

| Area / Feature | Trigger Condition | Observed Consequence & Mitigation |
| :--- | :--- | :--- |
| **3D LUT Frame-Rate Instability** | Enabling 3D LUT (especially on EVF, continuous AF-C, or with HDF/Grain/Live) | 3D LUT pushes frame time past the 60 Hz budget, causing unstable FPS / drops. Disable 3D LUT or turn off `3D LUT Grading → Viewfinder Preview` for smooth shooting. |
| **Interrupting `◎ LIVE` Post-Roll / Save** | Switching to Movie, repeatedly pressing Playback, powering off, or ejecting card while `◎ LIVE` is flashing `BUSY` | Aborts Wave5 `.MOV` write and risks hang/freeze. Wait ~1.7–2.0 s until `◎ LIVE` returns steady ready (`PAIRQ.BIN/.BAK` automatically resumes interrupted background `100LIVE_` `.JPG` copies on next boot). |
| **Live Photo Image Quality** | RAW-only (`.NEF`) or `SDR/HLG HEIF` (`.HIF`) without `.JPG` | Pairing requires `.JPG` — always select **`JPEG` or `RAW + JPEG`** for Live Photo. |
| **Enabling 3D LUT Before HDF** | Allocating LUT preview workspace before enabling HDF if pool straddles a 512 MiB boundary | XM6 safely falls back to ARM NEON (lower FPS). Run `3D LUT Grading → Reset Preview Pool` or reboot. |
| **Missing `ZF_GRAIN.BIN` or `FENESTRA/`** | Omitting user-supplied `FENESTRA/ZF_GRAIN.BIN` or using a card without `FENESTRA/` | Without `ZF_GRAIN.BIN`, only Grain is inactive (3-Style HDF, Live, LUT, C64, Portrait, S&Q all work). Without `FENESTRA/`, Safe Bypass activates (`0 B` dormant); create `FENESTRA/` directly in-camera. |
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
