# Fenestra for Nikon Z8 (`C3.11`) — Complete Usage Tutorial & Exhaustive Menu Reference

**English** | [简体中文](features-and-usage.zh-CN.md) | [Back to README](../README.md) · [Copy-Paste AI Build Prompt](ai-build-prompt.md)

This manual is the authoritative user, menu-by-menu setting, status-token, card-deployment, and diagnostic reference for **Nikon Z8 (`C 3.11`, branch `z8-c311`)**, covering both release tracks:

- **[Part A: `V71.7-r31` No-Fenestra Pure EL1 (`Z_8_0416.bin` / `C 4.16`, Latest Flagship)](#part-a-v717-r31-pure-el1-no-fenestra-complete-tutorial--exhaustive-menu-reference)** — Every screen, row, option value, HUD indicator, status code, diagnostic text token, frame-rate matrix, Native S&Q integration (`Video Shooting Menu Row 45 → Page 0x551`, `g2 Row 94`, `g1 Row 39`), and read-only WinLab USB probe command across Setup Menu Row 0 (`Z8 Extensions`, Page `0x5D5`) and Photo Shooting Menu Row 47 (`Select LUT`, Page `0x5D6`).
- **[Part B: Fenestra 5-Plugin SDK Edition (`V71.7-r17` / `Z_8_0406.bin` / `C 4.06`) Reference](#part-b-fenestra-5-plugin-sdk-edition-v717-r17-reference)** — Complete 7-row `Fenestra` home, `Plugin Manager`, all 5 open-source `.wlm` plugin tables, and Core SDK developer builds.

---

# Part A: `V71.7-r31` Pure EL1 (No-Fenestra) Complete Tutorial & Exhaustive Menu Reference

## A.1 Release Identity, `r18`–`r31` Architecture & Frame-Rate Matrix

### A.1.1 Firmware Identity (`V71.7-r31`)

| Field | Exact Value |
| :--- | :--- |
| **Release Package** | **`Z8-v71r7r31-NoFenestra-WinLab-34ab1a4d`** (`V71.7-r31`) |
| **Base Official Firmware** | Nikon Z8 **`C 3.11`** (`Z_8_0311.bin`, `99,051,117 B`, SHA-256 `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`) |
| **Update Container File** | **`Z_8_0416.bin`** (`99,051,117 B`) |
| **Package SHA-256 (`04.16.p0`)** | `f3805d446033e5410eb499588ac8458c433aa52f6d2c2101512173ede89ac3f5` |
| **MAIN (`eg2070`) SHA-256** | `34ab1a4d092601ce8db1abd3220200e6d7bb481e1d6a32c2dc63c28869e31609` (`81,807,709 B`) |
| **Displayed Version / Internal ID** | **`C 4.16`** (`04.16.p0` / `eg2070_0416p0.bi`) |
| **Build ID** | **`0xb99c5ff2`** (at `0x401FE060`) |
| **Physical Camera Status** | **`physical_camera_verified = false`** *(pending final Z8 sign-off; built directly on physically verified `V71.7-r25` `C 4.10` & `V71.7-r29` `C 4.14` baselines)* |
| **Fenestra / `.wlm` Footprint** | **Zero Fenestra Core, zero `.wlm`, zero `STARTUP-Z8.0`, zero `BOOT-Z8.FLAG`** |
| **Relocated Upstream NFP `v0.5.1`** | All 4 NFP `v0.5.1` groups built in (`video-recording`, `log-colour`, `still-photo-tools`, `raw-precapture`) |

### A.1.2 `r18`–`r31` Upgrade Highlights

1. **Zero-Fenestra Pure EL1 Architecture (`r18`–`r22`)**: Removes Fenestra Core & EL0 `.wlm` loader, placing native **Setup Menu Row 0 `Z8 Extensions` (`Page 0x5D5`)** in the freed 200 KiB static RX bank (`0x401B0000..0x401E2000`), restoring 30 stock hooks, restoring `FX_SCENE_KEEP` transparent `◎ LIVE` overlays on LCD/EVF & Playback, adding native DCF filtering (`0x4086bd9c`), and defaulting Live Photo to Apple-scannable `DCIM/100LIVE_`.
2. **Standalone Read-Only WinLab USB PTP Diagnostics (`r23`)**: Hooks only 3 native PTP sites (`0x407dea74` / `0x407dd4a0` / `0x40356a74`). Firmware hard-rejects RAM writes, AT translation, RTOS shell, Linux bridge, and MMIO reads; works driver-free via Windows WPD and stays `0 B` dormant under Safe Bypass.
3. **120 Hz/60 Hz EVF Fix + Fast Live Completion & Power-Loss Resume (`r24`)**: Adds 120 Hz ISP hysteresis (`evf_src_is_120hz`), disables 42 ms `hold_3t`, enforces 1-frame/VSync pacing, pre-encodes 4 `udta/NCDT` preview JPEGs during the 1.5 s post-roll window, and defers 25 MB `DCIM/100LIVE_` `.JPG` pairing into background `LIVE_PAIR_Q` backed by crash-safe **`LIVEDATA/PAIRQ.BIN` + `PAIRQ.BAK`** — cutting `LIVE_BUSY` from **`~4.0 s` to `~1.7–2.0 s`**.
4. **AF-C EVF Optimization & Initial S&Q (`r25`, physically verified `C 4.10`)**: Adds VSync-anchored `hold_60hz`, 2-bank async XM6 overlap, 16-row fine-grained SMP stripes, `filmsim_runtime_xm6_still_in_flight()`, lock-free `.MOV` writes, and initial 12-preset S&Q.
5. **Dynamic Twisted-Torus Zf Grain & `12 Mbps` Live Photo (`r26`)**: Upgrades Nikon Zf film grain to dynamic twisted-torus phase (`69/69` XM6 `dcli.exe` 0-diff), unlocks Live Photo Medium/Large grain sizes (`3/5/9`), and increases HEVC Live Photo bitrate to `12 Mbps`.
6. **3-Style Optical HDF (`r27`)**: Adds **`Standard` / `Black Mist` / `White Mist`** optical highlight diffusion styles on both CEVA-XM6 Core 0 Slot 41 and ARM NEON.
7. **Real-Z8 USB Forensic Fixes & AF-S `EV_C0` Real-Exposure Gate (`r28`–`r29`, physically verified `C 4.14`)**: Restores 100% AF-C shutter sound & Live pairing, fixes `START+1` preemption, removes burst 3D LUT flashes, adds EVF 30 fps yield & smooth 16 fps `◎ LIVE` animation, adds `cl==0` 500 ms ticket fallback, and gates `◎ LIVE` spinning on sensor `EV_C0` real-exposure confirmation (silently dropping lone focus-unconfirmed AF-S `a2: Focus priority` white-box presses after 500 ms).
8. **Full Dual-Pipeline S&Q (`r30`, `C 4.15`)**: Extends Slow & Quick Motion across **both Pipeline B** (Apple ProRes 422 HQ / ProRes RAW HQ / N-RAW + Pipe B auto-mute + dual-stream lockstep decimation `isp_seen_b` + Pipe B REC orientation lock) **and Pipeline A** (H.265 / H.264 / Proxy MP4), with dual VPS + SPS VUI FPS override (`0x402F72F8`) and Nikon `NCTG` Tag `0x0016` playback FPS override (`0x406D2900`).
9. **Native Nikon S&Q UI Integration (`r31`, `C 4.16`)**: Adds native **Video Shooting Menu Row 45 → Page `0x551`**, **`g2` Custom Controls Row 94** (16 dial-capable buttons across Banks A–D with Press+Dial & `f6` latch + yellow `[S&Q]` hold pill / calm white HUD OSD), **`g1` Video `i`-Menu Row 39** (native `0x810C` icon + live Command Dial switching, strict Photo `f1` isolation), and `C 4.16 Pure EL1 +USB` DIAG readout.

### A.1.3 Frame-Rate & Performance Matrix (Read Before Enabling 3D LUT)

> [!WARNING]
> **Enabling 3D LUT Causes Unstable Viewfinder & AF Frame Rates!**
> Measured on a physical Nikon Z8 via WinLab USB (`r11_evf_fast` 112 samples + `C 4.09` 20.2 s / 81 samples): the 3D LUT stage alone adds `~5.71 ms` median (up to `~11.73 ms` under AF-C contention). Stacked with XM6 (`~8.43 ms`) + plane copy (`~2.55 ms`) on EVF (`1280×852`), stationary live view already sits at `16.59 ms` (right on the `16.67 ms` 60 Hz cliff) and jumps to `22.5–24.0 ms` under continuous AF-C / panning. Even with `C 4.10` async XM6 overlap and `hold_60hz`, **3D LUT still causes unstable FPS under heavy EVF/AF-C load**. For smooth shooting, disable 3D LUT or disable `3D LUT Grading → Viewfinder Preview`.

| Feature Combination | Rear LCD (`1024×682`) | Viewfinder EVF (`1280×852`) | Telemetry Basis & Guidance |
| :--- | :--- | :--- | :--- |
| **HDF / Film Grain / HDF + Grain** *(no 3D LUT, no Live)* | **Smooth (~60 fps)** | **Smooth (~60 fps)** | Real Z8 `C 4.08` XM6 avg `8.43 ms` + copy `~2.55 ms` ≈ `~11 ms` (`<< 16.67 ms`). Best daily setup. |
| **HDF + Film Grain + Live Photo** *(no 3D LUT)* | **Smooth (up to ~60 fps)** | **Smooth up to ~60 fps; steady pacing under sustained AF-C / 45MP capture** | Reverse single-pass `Layer 0 → Live` avoids duplicate XM6 work; Live `.MOV` records at `29.97 fps`; `LIVE_BUSY` `~1.7–2.0 s`. |
| **3D LUT Enabled** *(alone or stacked)* | Usable static; fluctuates under AF-C / Live | **Unstable FPS (60 ↔ 30 fps oscillation / drops)** | Real Z8 `r11`/`C 4.09` exceeds `16.67 ms` (`22.5–24.0 ms` in AF-C). Disable 3D LUT or Viewfinder Preview. |

---

## A.2 Memory Card Layout, Dual-Slot Persistence & Safe Bypass Rules

Pure EL1 requires zero `.wlm` files and zero `STARTUP-Z8.0`. Every menu change applies instantaneously in EL1 with **zero card I/O on the GUI thread**, and is asynchronously flushed by the CPU2 prio-30 worker (`ext_cfg.c`) using **dual-slot alternating files with IEEE 802.3 CRC32**:

| Path from Card Root | Size / Format | Managed By | Purpose & Behavior |
| :--- | :--- | :--- | :--- |
| `Z_8_0416.bin` | Encrypted container (`99,051,117 B`) | Update only | Delete from card root immediately after flashing. |
| `FENESTRA/` | Empty folder activates extensions | User or in-camera button | On boot, waits up to `3.0 s` for all inserted cards to mount. Any card with `FENESTRA/` activates Pure EL1; otherwise enters `0 B` Safe Bypass. |
| `FENESTRA/ZF_GRAIN.BIN` | `27,588 B` (`ZFG1`+CRC32) | User-supplied (optional) | **Required ONLY for Nikon Zf Film Grain.** HDF, Live Photo, 3D LUT, C64, Portrait, and S&Q work without it. |
| `FENESTRA/LUTS/<cat>/*.cube` | Up to `2 MiB` each | User-supplied (optional) | Categorized 3D/1D `.cube` LUTs (ASCII filenames, 1-level folders). Flat `FENESTRA/*.cube` appears under `Root LUTs`. |
| `FENESTRA/live-z8.0`, `live-z8.1` | `64 B` (`FLP1`+CRC32) | Auto dual-slot | Live Capture, Shutter Mute, Playback Key, Live Folder (`100LIVE_` / `LIVE\`). |
| `FENESTRA/FLMSIM0.CFG`, `FLMSIM1.CFG` | `64 B` (`ZFS1`+CRC32) | Auto dual-slot | Film Grain, Strength, Size, Sharpness, HDF Level, 3-Style HDF (`Standard`/`Black Mist`/`White Mist`), Apply Mode, Live Link, Live View Preview, XM6 Mode. |
| `FENESTRA/FLMREC0.CFG`, `FLMREC1.CFG` | 95 slots (`ZFR1`+CRC32) | Optional reuse | Per-NP3 recipe table read when `Apply Mode = Per-NP3` (compatible with existing Fenestra bindings). |
| `FENESTRA/FXLUT0.CFG`, `FXLUT1.CFG` | `32 B` (`ZLT1`+CRC32) | Auto dual-slot | 3D LUT Master, Viewfinder Preview, Still JPEG, and Live Photo Video gates. |
| `FENESTRA/FXPHOTO0.CFG`, `FXPHOTO1.CFG` | `96 B` (`FXPHOTO`+CRC32) | Auto dual-slot | Active `.cube` path selected in Photo Shooting Menu Row 47. |
| `FENESTRA/SLTCARD0.CFG`, `SLTCARD1.CFG` | `32 B` (`SCD1`+CRC32) | Auto dual-slot | C64 Preferred Card (`Auto` / `CFx (A)` / `SD (B)`). |
| `FENESTRA/SCSEL0.CFG`, `SCSEL1.CFG` | `32 B` (`SCS1`+CRC32) | Auto dual-slot | Active C64 photo/video selector and safe stock shutdown proxy. |
| `FENESTRA/SC<08x>.REC` | Atomic generational archive | Auto / manual sync | `C10..C64` Picture Control store (auto-commits ~5 s after edits or immediately via `Sync C64 to Card`). |
| `FENESTRA/PORTRAIT0.CFG`, `PORTRAIT1.CFG` | `32 B` (`ZPT1`+CRC32) | Auto dual-slot | Persistent Portrait Video toggle (defaults `Off`). |
| `FENESTRA/SQ0.CFG`, `SQ1.CFG` | `32 B` (`ZSQ1`+CRC32) | Auto dual-slot | Slow & Quick Motion (`S&Q`) master switch, mode, Auto-Mute Audio, `g2` per-bank (A–D) custom button masks, and `g1` Video `i`-Menu slot mask. |
| `SAFE.FLAG` or `FENESTRA/SAFE.FLAG` | Any size (empty ok) | Manual override | **Unconditional physical Safe Bypass**: presence on either A: or B: card (root or `FENESTRA/`) forces `0 B` dormant mode (C64 = stock 9, USB PTP = 100% stock). |
| `DCIM/100LIVE_/DSC_xxxx.{JPG,MOV}` | Apple Live Photo pair | Camera-written (default) | Matching Apple Content Identifier UUID for direct iOS/iPadOS/macOS Photos import; hidden inside Z8 playback by native DCF filter (`0x4086bd9c`). |
| `LIVE/100NCZ_8/DSC_xxxx.MOV` | Legacy Live folder | Camera-written (`Legacy`) | Used only when `Live Folder = Legacy LIVE\`. |
| `LIVEDATA/100NCZ_8/DSC_xxxx.{MAN,LVP}` | In-camera manifest | Auto-managed | Drives playback `◎ LIVE` badge and `REC` button native movie bridge. |
| `LIVEDATA/PAIRQ.BIN`, `PAIRQ.BAK` | Dual-buffer CRC32 journal | Transient auto-cleaned | Power-loss resume journal for deferred `DCIM/100LIVE_` `.JPG` pairing copies; deleted automatically once drained. |
| `LIVEDATA/LIVELOG.BIN` | Binary ring log (`LLG2`) | On-demand export | Exported to active card `LIVEDATA/LIVELOG.BIN` via `Live Photo → Export Live Log`. |

---

## A.3 Entry Point, Title Status Badges & Root Menu (Page `0x5D5`)

| Setup Menu Row 0 | `Z8 Extensions` Root | Safe Bypass (`No Card`) | Safe Bypass (`SAFE.FLAG`) |
| :---: | :---: | :---: | :---: |
| ![Setup Menu Row 0](images/v717r25-setup-menu-zh.png) | ![Z8 Extensions Root](images/v717r25-ext-root-zh.png) | ![Safe Bypass No Card](images/v717r25-safe-bypass-nocard-zh.png) | ![Safe Bypass SAFE.FLAG](images/v717r25-safe-bypass-flag-zh.png) |

### A.3.1 Entry Point (Setup Menu Page `0x297`, Row 0)

- **Title**: `Z8 Extensions` (EN) / `Z8 扩展设置` (zh-CN) / `Z8 擴展設定` (zh-TW) / `Z8 拡張設定` (JA), placed right above `Format memory card`.
- **Help text**: `Configure Live Photo, Film Sim, 3D LUT, C64 and Portrait Video.`

### A.3.2 Title Bar Status Badges (4 States)

| English | 简体中文 | 繁體中文 | 日本語 | Meaning |
| :--- | :--- | :--- | :--- | :--- |
| **`Pure EL1 (A:)`** | `纯净模式 (A卡)` | `純淨模式 (A卡)` | `EL1 (A)` | Active in Pure EL1 mode backed by **Card A (CFexpress Type B)** `A:\FENESTRA\`. |
| **`Pure EL1 (B:)`** | `纯净模式 (B卡)` | `純淨模式 (B卡)` | `EL1 (B)` | Active in Pure EL1 mode backed by **Card B (SD)** `B:\FENESTRA\`. |
| **`Safe (No Card)`** | `安全旁路 (无卡)` | `安全旁路 (無卡)` | `セーフ (未検出)` | No card inserted or neither card contains `FENESTRA/`. All extensions dormant (`0 B`), C64 stays stock 9, USB PTP 100% stock. |
| **`Safe (SAFE.FLAG)`** | `安全旁路 (SAFE)` | `安全旁路 (SAFE)` | `セーフ (SAFE)` | `SAFE.FLAG` found at root or `FENESTRA/` on either card. Unconditional `0 B` dormant bypass. |

### A.3.3 Root Menu (8 Rows Normal / 4 Rows Safe Bypass)

**Normal Mode (8 Rows)**:

| Row | English | 简体中文 | 繁體中文 | 日本語 | Dynamic Value | Action on `OK` / Right |
| :-: | :--- | :--- | :--- | :--- | :--- | :--- |
| 0 | `Live Photo` | `实况照片` | `實況照片` | `ライブフォト` | `On` / `Off` | Opens [Subview 1: Live Photo](#a4-subview-1-live-photo-options-status-codes--apple-direct-import) |
| 1 | `Film Sim / HDF` | `胶片模拟 / HDF` | `膠片模擬 / HDF` | `フィルム / HDF` | `On` / `Off` *(On if Grain > 0 or HDF > 0)* | Opens [Subview 2: Film Sim / HDF](#a5-subview-2-film-sim--hdf) |
| 2 | `3D LUT Grading` | `3D LUT 调色` | `3D LUT 調色` | `3D LUT 調整` | `On` / `Off` *(reflects `master_on`)* | Opens [Subview 3: 3D LUT Grading](#a6-subview-3-3d-lut-grading--photo-menu-row-47-page-0x5d6) |
| 3 | `C64 Slots` | `C64 滤镜槽` | `C64 濾鏡槽` | `C64 枠` | `<9\|32\|64> (A:\|B:)` *(e.g. `64 (A:)`)* | Opens [Subview 4: C64 Slots](#a7-subview-4-c64-slots) |
| 4 | `Portrait Video` | `竖屏录像` | `直拍錄影` | `縦動画モード` | `On` / `Off` | **Inline toggle** (applies immediately + persists to `PORTRAIT0/1.CFG`; see [A.8](#a8-root-row-4-portrait-video-inline-toggle)) |
| 5 | `Slow & Quick (S&Q)` | `慢与快动作 (S&Q)` | `慢與快動作 (S&Q)` | `スロー&クイック (S&Q)` | `Off` / `Slow 24p..60p` / `Fast 2x..30x` | Opens [Subview 6: Slow & Quick (S&Q)](#a9-subview-6-slow--quick-sq) |
| 6 | `Diagnostics & Reset` | `诊断与恢复默认` | `系統與恢復預設` | `情報と初期化` | — | Opens [Subview 7: Diagnostics & Reset](#a10-subview-7-diagnostics--reset) |
| 7 | `Back` | `返回` | `返回` | `戻る` | — | Returns to Setup Menu |

**Safe Bypass Mode (4 Rows)**:

| Row | English | 简体中文 | 繁體中文 | 日本語 | Meaning / Action |
| :-: | :--- | :--- | :--- | :--- | :--- |
| 0 | `Extensions dormant (0 B)` | `扩展已休眠 (0 占用)` | `擴展已休眠 (0 佔用)` | `全拡張は停止中 (0 B)` | Read-only notice confirming `0 B` extension pool allocation. |
| 1 (`No Card`) | `Create FENESTRA/ on Card` | `在存储卡创建 FENESTRA 目录` | `在記憶卡建立 FENESTRA 目錄` | `カードに FENESTRA 作成` | Press `OK` to create `A:\FENESTRA` (or `B:\FENESTRA`) directly in-camera and immediately re-probe into Pure EL1 mode. |
| 1 (`SAFE.FLAG`) | `Delete SAFE.FLAG & restart` | `删除卡上 SAFE.FLAG 后重启` | `刪除卡上 SAFE.FLAG 後重啟` | `SAFE.FLAG 削除後に再起動` | Guidance row: remove `SAFE.FLAG` from card and power-cycle to resume. |
| 2 | `Diagnostics & Reset` | `诊断与恢复默认` | `系統與恢復預設` | `情報と初期化` | View-only diagnostics (Reset disabled in Safe Bypass). |
| 3 | `Back` | `返回` | `返回` | `戻る` | Returns to Setup Menu. |

---

## A.4 Subview 1: `Live Photo` (Options, Status Codes & Apple Direct Import)

| `Live Photo` Subview | Live View `◎ LIVE` Ready | Playback `◎ LIVE` Badge | `REC` Native Playback Bridge |
| :---: | :---: | :---: | :---: |
| ![Live Photo Subview](images/v717r25-ext-livephoto-zh.png) | ![Live View Ready](images/v717r25-liveview-ready.png) | ![Playback LIVE Badge](images/v717r25-playback-live-badge.png) | ![Playback REC Bridge](images/v717r25-playback-rec-bridge.png) |

### A.4.1 Row-by-Row Options (7 Rows, Persisted in `live-z8.0` / `live-z8.1`)

| Row | English | 简体中文 | 繁體中文 | 日本語 | Options | Default | Detailed Behavior |
| :-: | :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| 0 | `< Back` | `< 返回上一级` | `< 返回上一層` | `< 戻る` | Action | — | Returns to `Z8 Extensions` root. |
| 1 | `Live Capture` | `实况开关` | `實況開關` | `ライブ撮影` | `Off` / `On` | **`Off`** | Master Live Photo capture switch (`1280×852` HEVC + 48 kHz 24-bit stereo PCM, ~1.5 s pre-roll + ~1.5 s post-roll). **Requires `JPEG` or `RAW + JPEG` image quality.** |
| 2 | `Shutter Mute` | `快门静音` | `快門靜音` | `シャッター静音` | `Off` / `On` | **`Off`** | **Note polarity**: `Off` (default) = camera shutter sound remains audible; **`On`** = mutes camera shutter beep while Live Capture is active in Photo mode so shutter clicks don't enter the audio track (Nikon Silent Mode always takes priority). *(Opposite label polarity from Fenestra `livephoto.wlm`'s `Shutter Sound: On`.)* |
| 3 | `Playback Key` | `回放按键` | `重播按鍵` | `再生ボタン` | `REC` / `Off` | **`REC`** | Pressing `REC` while viewing any `◎ LIVE` photo in Playback launches Nikon's native movie player (Page `0x56c`) with full audio and returns cleanly to the still. |
| 4 | `Live Folder` | `实况存储位置` | `實況儲存位置` | `保存先フォルダ` | `Primary 100LIVE_` / `Legacy LIVE\` | **`Primary 100LIVE_`** | **`Primary 100LIVE_` (default)**: Writes `.MOV` to `DCIM/100LIVE_/` and asynchronously copies the paired `.JPG` with matching Apple Content Identifier UUID via `LIVE_PAIR_Q` + crash-safe `PAIRQ.BIN/.BAK` so iPhone/iPad/macOS Photos import it directly as a native **Apple Live Photo** (while Z8 DCF filtering hides duplicates in-camera).<br>**`Legacy LIVE\`**: Writes `LIVE/<folder>/DSC_xxxx.MOV` (classic layout). |
| 5 | `Export Live Log` | `导出实况诊断日志` | `匯出實況記錄檔` | `ログを出力` | Action | — | Flushes in-RAM `LLG2` diagnostic ring buffer to `<drive>:\LIVEDATA\LIVELOG.BIN`. |
| 6 | `Stats` | `统计` | `統計` | `回数` | Read-only telemetry | — | Format: `<PHASE> TX <ok> [E<err>] ENC <frames> PB <pb>` (decoded below). |

### A.4.2 Decoding Every Token in `Stats`

Example: `Stats: RDY TX 12 ENC 3480 PB 3` or `Stats: BSY TX 12 E1 ENC 3510 PB 3`

| Token | Source Enum / Field | Exact Meaning |
| :--- | :--- | :--- |
| **`OFF`** | `LP_UI_OFF (0)` | Live Photo off / idle. |
| **`PRP`** | `LP_UI_PREPARING (1)` | Initializing Wave5 / filling 12-segment pre-roll ring (`1/12`–`11/12`, ~1.5 s). |
| **`WRM`** | `LP_UI_SHORT_CLIP (2)` | Short warm clip buffered (`display_status & 0x10`, < 1.5 s pre-roll). |
| **`RDY`** | `LP_UI_READY (3)` | **Ready** (`◎ LIVE` 12/12 bright white, `0xC03`) — full ~3 s clip ready. |
| **`BSY`** | `LP_UI_BUSY (4)` | **Busy** (`0xC07`) — capturing 1.5 s post-roll and writing `.MOV + .MAN` (~1.7–2.0 s in r24/r25). |
| **`ERR`** | `LP_UI_UNAVAILABLE (5)` | Live Photo unavailable / runtime fault. |
| **`CRD`** | `LP_UI_CARD_ERR (6)` | Card I/O or close error. |
| **`TX <n>`** | `live_tx` | Completed Live Photo transactions this session. |
| **`E<n>`** | `live_tx_err` | *(Shown only when > 0)* Failed transactions (e.g., RAW-only / `.HIF`-only abort or card write error). |
| **`ENC <n>`** | `live_encoded` | Total HEVC frames encoded by Wave5 in current session. |
| **`PB <n>`** | `live_pb_frames` | Playback bridge starts + frames (`pb->nb_starts + pb->frames`). |

### A.4.3 `◎ LIVE` 12-Segment HUD Ring & `PAIRQ.BIN/.BAK` Power-Loss Resume

- **HUD States & AF-S `EV_C0` Real-Exposure Gate (`r29+`)**: Dim/gray `◎ LIVE` with 12 ring segments lighting clockwise = pre-roll filling (`PRP`); solid bright white `◎ LIVE` = ready (`RDY`); smooth 16 fps spinning/sweeping `◎ LIVE` = post-roll & `.MOV` save (`BSY`). In AF-S (`a2: Focus priority`), when Nikon blocks a focus-unconfirmed white-box shutter press, `◎ LIVE` waits for sensor `EV_C0` real-exposure confirmation before spinning and silently drops a lone unconfirmed press after 500 ms (zero phantom spinners).
- **Crash-Safe Background Pairing (`LIVEDATA/PAIRQ.BIN` + `PAIRQ.BAK`)**: In default `Primary 100LIVE_` mode, `.MOV + .MAN` (`12 Mbps` HEVC since `r26`) finish first so `LIVE_BUSY` clears in `~1.7–2.0 s` and playback works immediately. The 25 MB `.JPG` copy to `DCIM/100LIVE_` runs silently in the background via `LIVE_PAIR_Q`. If you power off, pull the battery, or enter playback/burst mid-copy, the partial file is discarded cleanly without blocking shutdown; 2.5 s after the next boot (using a regular 256 KiB heap buffer, `0 B` Class `0x24`, even if Live Photo is turned Off), any interrupted `.JPG` copy is automatically completed (falling back to `PAIRQ.BAK` if `PAIRQ.BIN` was mid-write) and the journal files are deleted once empty.

---

## A.5 Subview 2: `Film Sim / HDF`

| `Film Sim / HDF` Subview | HDF `Standard` | HDF `Black Mist` | HDF `White Mist` |
| :---: | :---: | :---: | :---: |
| ![FilmSim and HDF Subview](images/v717r25-ext-filmsim-zh.png) | ![HDF Standard](images/v717r30-hdf-standard.png) | ![HDF Black Mist](images/v717r30-hdf-blackmist.png) | ![HDF White Mist](images/v717r30-hdf-whitemist.png) |

> **Optical Pipeline Order**: `14-bit .NEF RAW` is always `0-diff` untouched. JPEG / Live View / Live Video run **`Stage 0: 3D LUT`** → **`Stage 1: 3-Style Optical HDF (linear-light multi-scale diffusion)`** → **`Stage 2: Dynamic Twisted-Torus Nikon Zf 18-Level Silver-Halide Film Grain`**.

| Row | English | 简体中文 | 繁體中文 | 日本語 | Options | Default | Detailed Behavior |
| :-: | :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| 0 | `< Back` | `< 返回上一级` | `< 返回上一層` | `< 戻る` | Action | — | Returns to root. |
| 1 | `Film Grain` | `胶片颗粒` | `膠片顆粒` | `グレイン効果` | `Off` / `Zf Grain` | **`Off`** | Master dynamic twisted-torus Zf grain switch (requires user-supplied `27,588 B` `FENESTRA/ZF_GRAIN.BIN`). Turning On sets strength to `3` if currently `0`. |
| 2 | `Grain Strength` | `颗粒强度` | `顆粒強度` | `グレイン強度` | `0`, `1`, `2`, `3`, `4`, `5`, `6` | **`0`** | 6 grain intensities (6 × 3 sizes = 18 levels); `1..6` enables `Zf Grain`, `0` turns it Off. |
| 3 | `Grain Size` | `颗粒尺寸` | `顆粒尺寸` | `グレインサイズ` | `Small` / `Medium` / `Large` | **`Medium`** | Physical clump size (`Small` ≈ ISO 100–200, `Medium` ≈ ISO 400, `Large` ≈ pushed ISO 1600–3200; Medium/Large unlocked for Live Photo since `r26`). |
| 4 | `Grain Sharpness` | `颗粒锐度` | `顆粒銳度` | `グレインシャープ` | `Sharp` / `Zf Exact` | **`Sharp`** | **`Sharp` (default)**: blurs only the signed grain delta, preserving 100% 45.4MP sharpness. `Zf Exact`: bit-exact Nikon Zf `BlurLineRing`. |
| 5 | `Optical HDF` | `光学黑柔 HDF` | `光學黑柔 HDF` | `HDF 効果` | `Off` / `Weak` / `Medium` / `Strong` | **`Off`** | Linear-light Highlight Diffusion Filter (`1/8`, `1/4`, `1/2`). Independent of grain — **works without `ZF_GRAIN.BIN`**. |
| 6 | `HDF Style` | `光学柔焦风格` | `光學柔焦風格` | `HDF スタイル` | `Standard` / `Black Mist` / `White Mist` | **`Standard`** | *(New in `r27`)* Selects optical diffusion character on CEVA-XM6 Slot 41 & ARM NEON: `Standard` (`标准`, balanced Ricoh HDF halo), `Black Mist` (`黑柔 (通透)`, crisp shadows & tight cinematic bloom), or `White Mist` (`白柔 (柔雾)`, lifted dreamy veil). |
| 7 | `Apply Mode` | `应用模式` | `套用模式` | `適用モード` | `Global` / `Per-NP3` | **`Global`** | `Global` applies to all profiles; `Per-NP3` reads existing 95-slot `FLMREC0/1.CFG` & `SC*.REC +0x39C` recipe bindings (dormant `0 B` on unbound profiles). |
| 8 | `Live Link` | `实况视频联动` | `實況影片聯動` | `ライブ連動` | `Off` / `On` | **`Off`** | Applies active 3-Style HDF & dynamic Grain to `1280×852` `12 Mbps` HEVC Live Photo clips. |
| 9 | `Live View Preview` | `取景实时预览` | `取景即時預覽` | `ライブプレビュー` | `Off` / `On` | **`Off`** | Real-time EVF & LCD Layer 0 WYSIWYG preview of 3-Style HDF & Grain. |
| 10 | `XM6 Engine` | `XM6 加速` | `XM6 加速` | `XM6 エンジン` | `Auto` / `ARM Only` | **`Auto`** | **`Auto` (recommended)**: uses EXPEED 7 CEVA-XM6 Core 0 DSP (Slot 39/40/41) with seamless ARM NEON fallback. `ARM Only` forces CPU NEON. |
| 11 | `XM6 Self-Test` | `XM6 硬件自检` | `XM6 硬體自檢` | `XM6 テスト` | `Run` → `Running...` → `PASS 4/4` / `FAIL` | `Run` | Runs 4-case 0-diff XM6 vs ARM hardware verification (`Grain Exact`, `Grain Sharp`, `HDF Still`, `HDF Live`). Passes `4/4` on real Z8; returns `FAIL` in QEMU (no XM6 silicon, normal fallback). |

---

## A.6 Subview 3: `3D LUT Grading` & Photo Menu Row 47 (`Page 0x5D6`)

| Photo Menu Row 47: `Select LUT` (`Ready`) | Live View with 3D LUT Active |
| :---: | :---: |
| ![Photo Menu Select LUT](images/v717r25-photo-lut-selected-zh.png) | ![Live View LUT Active](images/v717r25-liveview-lut-active.png) |

### A.6.1 `Z8 Extensions → 3D LUT Grading` (8 Rows, Persisted in `FXLUT0/1.CFG`)

| Row | English | 简体中文 | 繁體中文 | 日本語 | Options | Default | Detailed Behavior |
| :-: | :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| 0 | `< Back` | `< 返回上一级` | `< 返回上一層` | `< 戻る` | Action | — | Returns to root. |
| 1 | `3D LUT Master` | `3D LUT 总开关` | `3D LUT 總開關` | `3D LUT 全体` | `On` / `Off` | **`On`** | Master LUT gate; turning `Off` also suspends Photo Shooting Menu Row 47 (`Select LUT (Off)`). |
| 2 | `Viewfinder Preview` | `实时取景预览` | `即時取景預覽` | `ライブ表示` | `On` / `Off` | **`On`** | Layer 0 EVF/LCD live preview gate. **⚠️ Turn this `Off` to eliminate viewfinder/AF FPS instability while optionally keeping Still JPEG LUT active.** |
| 3 | `Still JPEG` | `照片直出应用` | `照片直出套用` | `静止画 JPEG` | `On` / `Off` | **`On`** | Stage 0 LUT gate for 45.4MP JPEG stills (`14-bit .NEF` always untouched). |
| 4 | `Live Photo Video` | `实况视频应用` | `實況影片套用` | `ライブ動画` | `On` / `Off` | **`On`** | Stage 0 LUT gate for `1280×852` HEVC Live Photo clips. |
| 5 | `Clear Active LUT` | `清除当前 LUT` | `清除目前 LUT` | `LUT を解除` | Action | — | Unloads current LUT and clears `FXPHOTO0/1.CFG`. |
| 6 | `Reset Preview Pool` | `重置预览缓冲` | `重設預覽緩衝` | `プレビュー再初期化` | Action | — | Re-initializes Layer 0 preview workspace (fixes XM6 fallback if LUT was enabled before HDF across a 512 MiB boundary). |
| 7 | `Active` | `当前` | `目前` | `現在` | Read-only path / `None` | `None` | Active relative `.cube` path (e.g. `LUTS\01-Fuji-Film\WarmFilm.cube`) or `None`. |

### A.6.2 Photo Shooting Menu Row 47: `Select LUT` (`Page 0x5D6`)

- **23-Row Paginated Browser**: Row 0 = `Off` (`无LUT`) at root or `Back` (`返回上一级`) inside a folder; Rows 1–20 = up to 20 folders or `.cube` files per page; Row 21 = `Prev` (`上一页`); Row 22 = `Next` (`下一页`). Flat `FENESTRA/*.cube` files appear under `Root LUTs` (`根目录 LUT`).
- **Limits** (`photo_catalog.c`): ASCII filenames only, max `2 MiB` (`2,097,152 B`) per `.cube`, relative path `< 64 B`, 1-level subfolders under `FENESTRA/LUTS/<category>/*.cube`. Movie mode automatically suspends the pool to `0 B`.
- **10 Built-In Localized Categories** (plus any custom ASCII folder name): `01-Fuji-Film` (`FUJI 色调`), `02-Kodak-Negative` (`Kodak 负片`), `03-Classic-Negative` (`传统负片`), `04-Color-Slide` (`彩色反转片`), `05-Black-and-White` (`黑白片`), `06-Instant-Polaroid` (`拍立得即显`), `07-Cinema-Print` (`电影色调`), `08-Camera-Style` (`相机直出与机内风格`), `09-Portrait-Daily` (`人像与日常拍摄`), `10-Creative-Vintage` (`创意色调`).
- **All 17 Header Status Messages** (`photo_ui.c`): `No LUT`, `Loading`, `Reading`, `Preparing <0..100%>`, `Ready`, `LUT file missing`, `LUT load failed`, `Invalid LUT file`, `Insufficient memory`, `Card close failed`, `Ready / save failed`, `No LUT / save failed`, `LUT worker failed`, `LUT settings invalid`, `No LUT / closing preview`, `LUT unavailable`, `3D LUT Off`.

---

## A.7 Subview 4: `C64 Slots`

Unlocks Photo & Video Custom Picture Control slots up to `C-1..C-64` with real-time synthesized **`[FC]C-10..C-64`** native Cloud icons across 7+ Nikon UI surfaces and `Fn` + Command Dial switching.

| Row | English | 简体中文 | 繁體中文 | 日本語 | Options / Format | Default | Meaning & Behavior |
| :-: | :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| 0 | `< Back` | `< 返回上一级` | `< 返回上一層` | `< 戻る` | Action | — | Returns to root. |
| 1 | `C64 Slot Limit` | `C64 槽位上限` | `C64 槽位上限` | `C64 上限` | `64` / `32` / `9` | **`64`** | Cycles `64 → 32 → 9 (stock) → 64`; **takes effect immediately** without reboot and syncs to card. |
| 2 | `Preferred Card` | `首选存储卡` | `首選記憶卡` | `優先カード` | `Auto` / `CFx (A)` / `SD (B)` | **`Auto`** | Persisted in `SLTCARD0/1.CFG`; selects preferred `FENESTRA/` card on next boot/re-probe. |
| 3 | `Sync C64 to Card` | `立即同步到存储卡` | `立即同步到記憶卡` | `カードへ同期` | Action | — | Immediately commits dirty `C10..C64` slots to generational `SC*.REC` + `SCSEL0/1.CFG` (otherwise auto-commits ~5 s after edits). |
| 4 | `Slots` | `已载入` | `已載入` | `読込数` | `<used>  Gen <n>  Save <n>` | — | `<used>`: populated extended slots (`0..110`); `Gen <n>`: active `SC<08x>.REC` generation; `Save <n>`: commits this session. |
| 5 | `Active Card` | `活动存储卡` | `活動記憶卡` | `使用カード` | `A: (CFx)` / `B: (SD)` | — | Shows the currently active card slot hosting `FENESTRA/`. |

---

## A.8 Root Row 4: `Portrait Video` (Inline Toggle)

- Located directly on Root Row 4 (`Portrait Video: Off / On` / `竖屏录像`). **Default: `Off`**.
- Pressing `OK` toggles 8-hook `PortraitPB` immediately (`tkhd` + `NCTG 0x0018` upright rotation metadata, 90° vertical video OSD & histogram, upright playback/thumbnails) and **persists across reboots** in dual-slot `FENESTRA/PORTRAIT0.CFG` / `PORTRAIT1.CFG`.

---

## A.9 Subview 6 & Native Nikon UI: `Slow & Quick (S&Q)` (`r30` Dual-Pipeline + `r31` Native UX)

| Video Menu Row 45: `S&Q` | Native Page `0x551` Menu | `g2` Custom Controls (`Fn2`) | `g1` Video `i`-Menu Tile |
| :---: | :---: | :---: | :---: |
| ![Video Menu Row 45](images/v717r31-video-menu-row45-sq.png) | ![Page 0x551 S&Q Menu](images/v717r31-page551-sq-menu.png) | ![g2 Fn2 S&Q](images/v717r31-g2-fn2-bound-sq.png) | ![g1 Video i-Menu S&Q](images/v717r31-g1-imenu-bound-sq.png) |

| Video LiveView `Fn2` Hold + Dial (`[S&Q]` Yellow Pill) | Video `i`-Menu Live Dial Switching (`Slow 30p`) |
| :---: | :---: |
| ![LiveView Fn2 Hold S&Q](images/v717r31-liveview-sq-hold-dial.png) | ![Video i-Menu S&Q Live](images/v717r31-video-imenu-sq-live.png) |

Hardware-level **Dual-Pipeline Overcrank (Slow Motion) & Undercrank (Fast Motion)** engine for Movie mode (18 S&Q EL1 hooks, persisted in dual-slot `FENESTRA/SQ0.CFG` / `SQ1.CFG`):

- **Dual-Pipeline Full-Codec Coverage (`r30`)**:
  - **Pipeline A (H.265 / H.264 / Proxy MP4)**: Rewrites muxer playback fps, Wave5 **dual VPS + SPS VUI timing** (`0x402F72F8`), and Nikon **`NCTG` Tag `0x0016` playback fps** (`0x406D2900`) so both in-camera playback and NLEs honor slow/fast playback natively. Undercrank (`Fast 2x..30x`) decimates ISP→Wave5 frames at `1/N` before queue-0 and cleanly tail-pads Wave5's 4-frame batch flush on stop.
  - **Pipeline B (Apple ProRes 422 HQ / ProRes RAW HQ / N-RAW)**: Full Overcrank & Undercrank support with **dual-stream lockstep decimation (`isp_seen_b`)**, **Pipe B automatic audio mute**, and **Pipe B REC orientation lock**.
- **3 Native Nikon Video Entry Points (`r31`)**:
  1. **Video Shooting Menu Row 45 (`Page 0x0FE` → Child `Page 0x551`, 14 rows)**: Select `Off`, 5 Slow Overcrank presets (`-> 24p/25p/30p/50p/60p`), 6 Fast Undercrank presets (`2x/4x/8x/12x/24x/30x`), or `Auto-Mute Audio` (`On`/`Off`) directly in Nikon's Video Shooting Menu.
  2. **`g2` Custom Controls (`Page 0x1F6` + `Page 0x235` Row 94)**: Bind S&Q to any of **16 dial-capable buttons** (`Fn1`, `Fn2`, `Fn3`, `DISP`, `ISO`, `EV`, `AF-ON`, `SUB-OK`, `L-Fn`, etc.) independently per Custom Bank **A / B / C / D**. Hold the bound button + spin Main/Sub Command Dial (or enable Nikon `f6` Release-button-to-use-dial latch) to switch S&Q live in Video LiveView standby with a **yellow `[S&Q]` hold pill** and calm white HUD badge.
  3. **`g1` Custom `i`-Menu (`Page 0x1F4` + `Page 0x1F5` Row 39)**: Bind the native **`0x810C` S&Q filmstrip tile** (`72×36` PNG) to any of the 12 Video `i`-Menu slots. Press `OK` to jump straight to `Page 0x551`, or spin the Main/Sub Command Dial directly on the tile to switch S&Q live (strictly isolated from Photo `f1`).

### A.9.1 `Z8 Extensions → Slow & Quick (S&Q)` Diagnostics & Master Control (7 Rows)

| Row | English | 简体中文 | 繁體中文 | 日本語 | Options / Format | Default | Meaning & Behavior |
| :-: | :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| 0 | `< Back` | `< 返回上一级` | `< 返回上一層` | `< 戻る` | Action | — | Returns to root. |
| 1 | `S&Q Master` | `S&Q 总开关` | `S&Q 總開關` | `S&Q 全体` | `On` / `Off` | **`On`** | Master enable switch. Turning `Off` hides Video Menu Row 45, `g2` Row 94, and `g1` Row 39 and forces S&Q dormant. |
| 2 | `S&Q Mode` | `S&Q 模式` | `S&Q 模式` | `S&Q モード` | All **12 modes** (below) | **`Off`** | Cycles `Off`, `Slow -> 24p` (`24000/1001`), `Slow -> 25p` (`25000/1000`), `Slow -> 30p` (`30000/1001`), `Slow -> 50p` (`50000/1000`), `Slow -> 60p` (`60000/1001`), `Fast 2x (1/2)`, `Fast 4x (1/4)`, `Fast 8x (1/8)`, `Fast 12x (1/12)`, `Fast 24x (1/24)`, `Fast 30x (1/30)` (mirrors Page `0x551`). |
| 3 | `Reset Mode to Off` | `重置当前模式 (关闭)` | `重設目前模式 (關閉)` | `S&Q を OFF に戻す` | Action | — | Immediately sets S&Q Mode back to `Off` and persists `SQ0/1.CFG`. |
| 4 | `Hotkey (g2)` | `快捷键 (g2)` | `快捷鍵 (g2)` | `ボタン (g2)` | `[A..D] <btns> [(f6)]` / `None` | `[A] None` | Read-only live readout of active bank (`[A]`–`[D]`) custom buttons bound in `g2` Row 94, plus `(f6)` when Nikon `f6` latch is active. |
| 5 | `i-Menu (g1)` | `i 菜单 (g1)` | `i 選單 (g1)` | `i メニュー (g1)` | `#<1..12>...` / `None` | `None` | Read-only live readout of Video `i`-Menu tile slots bound in `g1` Row 39. |
| 6 | `Stats` | `统计` | `統計` | `回数` | `R <n> D <n> K <n> i <n>` | — | **`R`**: S&Q recording sessions started; **`D`**: ISP frames dropped by undercrank gate; **`K`**: `g2` hotkey/dial switches; **`i`**: Video `i`-Menu live switches. |

---

## A.10 Subview 7: `Diagnostics & Reset`

| `Diagnostics & Reset` Subview (`C 4.16`) | Native Firmware Version `C 4.16` |
| :---: | :---: |
| ![Diagnostics Subview C 4.16](images/v717r31-ext-diag-c416.png) | ![Firmware Version C 4.16](images/v717r31-firmware-c416.png) |

| Row | English / Format | 简体中文 | Exact Field Meaning & Action |
| :-: | :--- | :--- | :--- |
| 0 | `< Back` | `< 返回上一级` | Returns to root. |
| 1 | `Firmware: C 4.16 Pure EL1 +USB` | `固件: C 4.16 Pure EL1 +USB` | Confirms Pure EL1 `C 4.16` (`V71.7-r31`, Build ID `0xb99c5ff2`, matches native `Setup Menu → Firmware version`). |
| 2 | `Config Saves: OK <n> ERR <n>` | `配置保存: OK <n> ERR <n>` | Cumulative dual-slot `.CFG` save successes (`OK`) and failures (`ERR`) this boot. |
| 3 | `LP:<tx> FS:<stills> XM6:<xm6_ok>` | `LP:<n> FS:<n> XM6:<n>` | **`LP`**: Live Photo transactions; **`FS`**: 45.4MP FilmSim/HDF stills completed; **`XM6`**: 45.4MP stills accelerated by CEVA-XM6 hardware DSP. |
| 4 | `LUT:<grades> C64:<slots> USB:<ON\|OFF>[(<reqs>)]` | `LUT:<n> C64:<n> USB:ON/OFF(<reqs>)` | **`LUT`**: LUT grading passes; **`C64`**: populated extended slots (`C10..C64`); **`USB:ON/OFF`**: read-only WinLab USB PTP diagnostic responder state, with `(<reqs>)` appearing once ≥ 1 host request is served. |
| 5 | `Reset All Defaults` | `恢复全部默认设置` | **Double-OK confirmation**: 1st press → `Tap OK again to Reset!`; 2nd press → `Defaults Restored` (resets Live, FilmSim/3-Style HDF, LUT + clears active LUT, Portrait, S&Q, Preferred Card, C64=64 and persists all `.CFG` files; disabled in Safe Bypass). |

---

## A.11 Read-Only WinLab USB Diagnostic Probe (`TOOLS/z8_nf_probe.py`)

Located in [`research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/tools/`](../research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/tools/) ([`README-USB-PROBE.txt`](../research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/tools/README-USB-PROBE.txt)):

- **Read-Only Security Guarantee**: Permits bounded read-only reads inside DRAM (`0xA00000000..0xA40000000`) and ROM (`0x40000000..0x50000000`) only. Firmware strictly rejects RAM writes (subop 3), AT translate (subop 1), RTOS shell (subop 4..8), Linux bridge (op 6), and MMIO/OOB addresses. Dormant (`0 B`) in Safe Bypass.
- **Setup**:
  - **Windows 10/11 / WinLab (driver-free native WPD)**: `pip install comtypes`
  - **macOS / Linux (PyUSB + libusb)**: `pip3 install pyusb` + `libusb` (on macOS, run `killall ptpcamerad` if PTP interface is busy)
- **Commands**:
  ```bash
  python z8_nf_probe.py info                                       # Handshake, Build ID, EL1 regs, Z8NfControlState & root pointers
  python z8_nf_probe.py selftest-ro                                # Verify all 6 forbidden write/AT/shell/Linux/MMIO requests are rejected
  python z8_nf_probe.py snap --count 10 --interval 1.0 --out z8.json  # Capture Live/Layer0/EVF/XM6/LUT/FilmSim/Flight Ring telemetry
  python z8_nf_probe.py peek 0xA1171B090 112                       # Bounded read-only DRAM/ROM hex dump
  ```
- **Key Decoded Fields**: `build_id` (`0xb99c5ff2`), `nf_ctrl.active_drive` (`A`/`B`/`NONE`), `ui_state.badge_label` (`DETACHED`/`PREROLL`/`WARM`/`READY (LIVE)`/`BUSY`/`ERR`), `layer0.route_name` (`LCD`/`EVF`), `layer0.fps_milli`, `layer0.frame_us`, `layer0.last_lut_us`/`last_hdf_us`/`last_grain_us`, `layer0.evf_src_120hz`, `layer0.evf_vsync_120hz`, `layer0.wait_no_bank`, `layer0.overlapped_frames`, `xm6_bridge.still_ok`/`live_ok`/`fallback_cnt`, and the 64-entry `flight` ring.

---

## A.12 Built-In Relocated Upstream NFP `v0.5.1` Groups

Both `V71.7-r31` and `V71.7-r17` include all 4 relocated upstream [NikonFirmwarePatch `v0.5.1`](../research/z8-live/nfp-builder/README.md) groups directly inside Nikon's stock menus:
- **`video-recording`**: 12-bit 3:2 Open-Gate N-RAW (`8.3K 30/25/24p`, `4.1K 120p..24p`), 4 N-RAW tiers, anamorphic desqueeze, ProRes HQ/422/LT/Proxy + HQ star, 5 H.265 bitrates.
- **`log-colour`**: `N-Log / BT.2020`, `S-Log3 / S-Gamut3.Cine`, `Log3G10 / REDWideGamutRGB` with icons & view assist.
- **`still-photo-tools`**: 10-bit `SDR HEIF` (`.HIF`), `4:3` / `2.39:1` / `65:24` still crops, in-camera pixel-shift merge (lossless FX NEF sets).
- **`raw-precapture`**: `C15 / C30` RAW pre-capture (FX/DX, HE/HE★).
- **⚠️ Mandatory Rollback Rule**: Always reset `Photo Shooting Menu → Image area` back to **`FX`** before flashing official stock firmware (`C 3.11`/`C 3.12`)!

---
---

# Part B: Fenestra 5-Plugin SDK Edition (`V71.7-r17`) Reference

> For users choosing **`live-filmsim`** (**Fenestra 5-Plugin SDK Edition**, `V71.7-r17`, `Z_8_0406.bin`, internal `04.06.p0`, Bootguard `0x03492697`, MAIN `9be010ef`, `physical_camera_verified = false`), this section preserves the complete card layout, clean 7-row `Fenestra` home, and all 5 `.wlm` plugin reference tables.

## B.1 Card Layout (`V71.7-r17`)

- Copy `Z_8_0406.bin` (delete after flashing) plus the 6 open-source files exported into `FENESTRA/`: `STARTUP-Z8.0` (`64 B`), `filmsim.wlm` (`32,540 B`), `livephoto.wlm` (`15,860 B`), `lut.wlm` (`15,624 B`), `slotcard.wlm` (`56,552 B`), `portrait.wlm` (`7,348 B`), plus optional user-supplied `ZF_GRAIN.BIN` (`27,588 B`) and `.cube` LUTs in `FENESTRA/LUTS/<cat>/`.

## B.2 Clean 7-Row `Fenestra` Home & `Plugin Manager`

| Clean 7-Row `Fenestra` Home | `Plugin Manager` (5 `.wlm` Plugins) | Abnormal Shutdown Guard |
| :---: | :---: | :---: |
| ![Fenestra Home](images/v717-fenestra-home-zh.png) | ![Plugin Manager 5 Plugins](images/v717-plugin-manager-5wlm-zh.png) | ![Abnormal Shutdown Guard](images/abnormal-shutdown.png) |

## B.3 Complete 5-Plugin Menu Tables

### 1. `lut.wlm` (13 Controls)

| # | Level | English | 简体中文 | 繁體中文 | Type / Options | Default | Description |
| :-: | :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| 1 | Root | `3D LUT` | `3D LUT 调色` | `3D LUT 調色` | Root page | — | `Plugin Manager` entry. |
| 2 | Root | `3D LUT Enable` | `3D LUT 开关` | `3D LUT 開關` | `On` / `Off` | **`On`** | Master gate (`FXLUT0/1.CFG`). |
| 3 | Root | `Active LUT` | `当前 LUT` | `目前 LUT` | Read-only | `None` | Active `.cube` basename. |
| 4 | Root | `Live View Preview` | `取景实时预览` | `取景即時預覽` | `On` / `Off` | **`On`** | Layer 0 preview gate. |
| 5 | Root | `Still JPEG LUT` | `照片 LUT` | `照片 LUT` | `On` / `Off` | **`On`** | 45.4MP JPEG gate (`.NEF` untouched). |
| 6 | Root | `Live Photo LUT` | `实况照片 LUT` | `實況照片 LUT` | `On` / `Off` | **`On`** | Live Photo video gate. |
| 7 | Root | `Clear Active LUT` | `清除当前 LUT` | `清除目前 LUT` | Action | — | Unloads LUT & clears `FXPHOTO0/1.CFG`. |
| 8–13 | Debug | `Debug Settings` → `Pipeline & Accel`, `Layer 0 Preview`, `Health & Drive`, `Watchdog`, `Reset Preview Pool` | `调试设置` → `管线与加速` / `图层 0 预览` / `健康与隔离` / `看门狗状态` / `重置预览工作区` | — | Telemetry / Action | — | Layer 0, accel, quarantine, watchdog telemetry & pool reset. |

### 2. `filmsim.wlm` (16 Controls)

| # | Level | English | 简体中文 | 繁體中文 | Type / Options | Default | Description |
| :-: | :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| 1 | Root | `Film Simulation` | `胶片模拟 / HDF` | `膠片模擬 / HDF` | Root page | — | `Plugin Manager` entry. |
| 2 | Root | `Apply Mode` | `生效模式` | `生效模式` | `Global` / `Per-NP3` | **`Global`** | Global or 95-slot per-NP3 recipe binding. |
| 3 | Root | `Grain Intensity` | `颗粒强度` | `顆粒強度` | `Off`, `1..6` | **`Off`** | Zf grain strength (requires `ZF_GRAIN.BIN`). |
| 4 | Root | `Grain Size` | `颗粒大小` | `顆粒大小` | `1 (Small)` / `2 (Medium)` / `3 (Large)` | **`2 (Medium)`** | Grain clump size. |
| 5 | Root | `Grain Texture` | `颗粒质感` | `顆粒質感` | `Soft (Zf)` / `Sharp` | **`Sharp`** | `Sharp` preserves 45.4MP acutance. |
| 6 | Root | `HDF Level` | `高光柔焦 HDF` | `高光柔焦 HDF` | `Off` / `Weak (1/8)` / `Medium (1/4)` / `Strong (1/2)` | **`Off`** | Optical Highlight Diffusion Filter. |
| 7 | Root | `Live Photo Link` | `实况照片联动` | `實況照片聯動` | `Off` / `On` | **`Off`** | Applies recipe to Live Photo clips. |
| 8 | Root | `WYSIWYG Preview` | `取景实时预览` | `取景即時預覽` | `Off` / `On` | **`Off`** | Real-time EVF/LCD preview. |
| 9–10 | Root | `Bind Active NP3` / `Clear Active NP3` | `绑定当前配方` / `清除当前配方` | `關聯目前配方` / `清除目前配方` | Action | — | Binds/clears active Picture Control (`FLMREC0/1.CFG` + `SC*.REC +0x39C`). |
| 11–16 | Debug | `Debug Settings` → `XM6 DSP Mode`, `Run XM6 Self-Test`, `Reset XM6 Breaker`, `Hardware & Runtime`, `Reset Defaults` | `调试设置` → `XM6 DSP 模式` / `运行 XM6 自检` / `重置 XM6 熔断器` / `硬件与运行状态` / `恢复默认设置` | — | Switch / Action / Telemetry | `Auto` | XM6 control, 4-case self-test (`XM6_DIAG.LOG`), breaker reset, status, defaults. |

### 3. `livephoto.wlm` (11 Controls), `slotcard.wlm` (7 Controls) & `portrait.wlm` (5 Controls)

- **`livephoto.wlm`**: `Live Photo` (`Off`/`On`), `Shutter Sound` (`On`/`Off`), `Playback Key` (`REC`/`Off`), `Status` (read-only), `Debug Settings` (`Capture Stats`, `Wave5 & Audio`, `Playback & Drive`, `Flag & Log`, `Export LIVELOG.BIN`).
- **`slotcard.wlm`**: `Slot Limit` (`C64`/`C32`, next boot), `Storage Card` (`Auto`/`CFexpress (A)`/`SD (B)`, next boot), `Debug Settings` (`Slot State`, `Store Journal`, `Boot Card Latch`).
- **`portrait.wlm`**: `Portrait Video` (instant runtime toggle; resets on reboot — disable plugin in `Fenestra → Modules` to turn off permanently), `Debug Settings` (`Runtime Status`, `Note`).

---

## Troubleshooting & Developer Commands

| Symptom | Most Likely Cause | Resolution |
| :--- | :--- | :--- |
| Pure EL1 shows `Safe (No Card)` or `Safe (SAFE.FLAG)` | Card lacks `FENESTRA/` or contains `SAFE.FLAG` | Tap `Create FENESTRA/ on Card` directly in-camera, or remove `SAFE.FLAG` and power-cycle. |
| `Diagnostics` shows `C 4.09 Pure EL1 +USB` on `C 4.10` | Harmless static label string in `r25` | Authoritative version is `C 4.10` in native `Setup Menu → Firmware version` (`0xd5be0a7a`). |
| Viewfinder / AF-C frame-rate instability | **3D LUT** enabled (especially EVF / AF-C / HDF+Grain) | Turn off 3D LUT or disable `3D LUT Grading → Viewfinder Preview`. |
| No `.MOV` / `.JPG` in `DCIM/100LIVE_` | Shot RAW-only or `.HIF`-only, or powered off mid-copy | Use `JPEG` or `RAW + JPEG`; if powered off during background copy, boot and leave idle 2.5 s so `PAIRQ.BIN` auto-resumes. |
| Grain has no effect | Missing `FENESTRA/ZF_GRAIN.BIN` or `Per-NP3` on unbound slot | Supply `27,588 B` `ZF_GRAIN.BIN` (`ZFG1`+CRC32) or switch `Apply Mode` to `Global`. |
| Black live view after reverting to stock firmware | Flashed stock while set to `4:3 / 2.39:1 / 65:24` crop | Re-flash custom firmware, reset `Image area` to **`FX`**, then flash stock firmware. |

```bash
# 1. Build standalone .wlm SDK module (Fenestra track; no stock firmware needed)
python host/build_sdk_module.py examples/hello/module.c --id hello --target z8-c311 --output-dir build/hello-z8-local

# 2. Build QEMU-only Z8 Core MAIN (NEVER flash; input 81,807,709 B stock C3.11 MAIN)
python host/build_z8_core.py --firmware /absolute/path/to/z8-c311-original-main.bin --output-dir build/z8-core-local

# 3. Clean-room Linux/WSL2 from-stock build of V71.7-r25 No-Fenestra (or --variant fenestra)
python3 research/z8-live/from-stock-v71r7/build.py \
  --variant nofenestra --stock /absolute/path/to/Z_8_0311.bin --qemu-root /absolute/path/to/z8-qemu --output-dir /absolute/path/to/out_v71r25

# 4. Verify tracked source inventory
python -B verify_source.py
```

- Further reading: [Copy-Paste AI Build Prompt](ai-build-prompt.md) · [from-stock-v71r7/README.md](../research/z8-live/from-stock-v71r7/README.md) · [nfp-builder/README.md](../research/z8-live/nfp-builder/README.md) · [README-USB-PROBE.txt](../research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/tools/README-USB-PROBE.txt) · [debugging.md](debugging.md).
- **License**: [CC BY-NC-SA 4.0](../LICENSE) with [Commercial Photography Exception](../EXCEPTIONS.md) and [Z8 Adaptation Terms](../LICENSE-Z8.md).
