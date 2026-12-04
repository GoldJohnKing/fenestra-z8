# 实况照片与胶片模拟套件（无 Fenestra 纯净 EL1 V71.7-r31 & Fenestra V71.7-r17）

[简体中文](#简体中文) · [English](#english)

## 简体中文

> 本工具包在官方 Nikon Z8 C 3.11 基础上提供两个**互斥**的实况照片与胶片模拟套件选项，二者均自动包含重定位后的 NFP v0.5.1 全部四组功能（视频录制、Log 色彩、照片工具、RAW 预拍摄，`Pool #6 = 0x001C2000`）：
> - **`live-filmsim-nofenestra`（推荐，无 Fenestra 纯净 EL1 版，`V71.7-r31` / C 4.16）**：100% 剥离 Fenestra 内核、零 `.wlm`、零 `STARTUP-Z8.0`、零 `TLBI`/`TTBR`/`ERET`，原生集成「设定菜单 第 0 项 › Z8 扩展设置」（Page `0x5D5`）、「照片拍摄菜单 第 47 项 › 选择 LUT」（Page `0x5D6`）以及**原生视频 S&Q 体系**（视频菜单第 45 项 Page `0x551`、`g2` 自定义控制第 94 项、`g1` 视频 `i` 菜单第 39 项），含三风格 HDF、动态 Zf 颗粒、12 Mbps HEVC 实况、AF-S `EV_C0` 曝光门控与全编码管线 S&Q（`Z_8_0416.bin`，`04.16.p0`，Build ID `0xb99c5ff2`；前序 `r25`/`r29` 已真机验证，`r31` 待真机实测签收）。
> - **`live-filmsim`（Fenestra 5 插件版，`V71.7-r17`）**：保留 Fenestra SDK 与 5 个外部 `.wlm` 插件架构，输出目录同步导出 6 个开源 `FENESTRA/` 文件。

### 两版本对比

| 特性 | `live-filmsim-nofenestra`（纯净 EL1，推荐） | `live-filmsim`（Fenestra 5 插件版） |
|---|---|---|
| 参考固件 / 版本 | `V71.7-r31` / `C 4.16`（`04.16.p0`，`0xb99c5ff2`） | `V71.7-r17` / `C 4.06`（`04.06.p0`，`0x03492697`） |
| 所需存储卡文件 | **零 `.wlm` / 零 `STARTUP-Z8.0`**；只需空 `FENESTRA/` 文件夹（可机内一键创建） | 需复制导出的全部 6 个 `FENESTRA/` 文件（`STARTUP-Z8.0` + 5 个 `.wlm`） |
| 机身入口 | 设定菜单 第 0 项 `Z8 扩展设置`（Page `0x5D5`）+ 照片菜单 第 47 项 `选择 LUT`（Page `0x5D6`）+ 视频菜单 第 45 项 `慢与快动作`（Page `0x551`）+ `g2`/`g1` | Fenestra 菜单（5 插件）+ 照片菜单 `选择 LUT` |
| 特色功能 | 实况照片（12 Mbps HEVC + `100LIVE_` + `PAIRQ` 断电续传 + AF-S `EV_C0` 门控）、XM6 动态颗粒 / 三风格 HDF（标准/黑柔/白柔）、3D LUT、C64、竖屏录像、**全编码管线原生 S&Q（ProRes/N-RAW/H.265/H.264）**、只读 WinLab USB PTP 诊断 | 实况照片、XM6 颗粒/HDF、3D LUT、人像调色、双卡路由、C64 |
| 安全旁路 | 无卡、无 `FENESTRA/` 目录或卡根目录有 `SAFE.FLAG` → `0 B` 休眠 | 异常断电触发 `BOOT-Z8.FLAG` 防变砖旁路 |
| 重定位 NFP v0.5.1 | 自动包含全部 4 组 | 自动包含全部 4 组 |
| 输出文件 | 仅 `Z_8_NNNN.bin`、`manifest.json`、`SHA256SUMS.txt` | `Z_8_NNNN.bin`、`FENESTRA/`（6 文件）、`manifest.json`、`SHA256SUMS.txt` |

### 无 Fenestra 纯净 EL1 版（`live-filmsim-nofenestra`，V71.7-r31 / C 4.16）

#### 核心能力
- **100% 原生纯 EL1 架构**：零 Fenestra 签名、零 `TLBI`/`ERET`、零 `.wlm` 外部插件装载。扩展设置集中于「设定菜单 › Z8 扩展设置」（Page `0x5D5`），慢与快动作同时原生集成于视频拍摄菜单第 45 项（Page `0x551`）、`g2` 自定义控制（16 键按住+拨盘 & `f6` 单手锁定）与 `g1` 视频 `i` 菜单。
- **高流畅度 XM6 三风格 HDF + 动态胶片颗粒 + 12 Mbps 实况照片（不含 3D LUT）**：CEVA-XM6 Core 0 共存部署融合动态 Zf 胶片颗粒（Slot 39/40，含 Live 中/大尺寸）与三风格光学柔焦 HDF（标准 / 黑柔 / 白柔，Slot 41），硬件 DSP 平均耗时约 `8.43 ms`；叠加实况照片采用反向单次遍历 `Layer 0 → Live` 共享、EVF `hold_60hz` 锁帧、AF-S `EV_C0` 真实曝光门控、预编码 NCDT 与 `PAIRQ.BIN/.BAK` 后台副卡复制，输出 12 Mbps / 29.97 fps 实况 `.MOV`。
- **全编码管线 S&Q 慢与快动作**：同时接管 Pipeline A（H.265 / H.264 / Proxy MP4）与 Pipeline B（Apple ProRes 422 HQ / ProRes RAW HQ / N-RAW），同步改写容器、HEVC/AVC 双层 VPS + SPS VUI 与尼康 `NCTG` Tag `0x0016` 播放帧率，自动静音并支持 RAW+Proxy 双流同相抽帧。
- **实时 3D LUT 与照片菜单快捷选择**：照片拍摄菜单第 47 项「选择 LUT」（Page `0x5D6`）支持按目录浏览 `FENESTRA/LUTS/<分类>/` 与根目录 `.cube` 文件（单文件上限 `2 MiB`）。14-bit `.NEF` 严格保持 0 改动，切至视频模式自动释放 LUT 预览池至 `0 B`。
- **安全旁路与只读 USB 诊断**：开机未插卡、卡根目录没有 `FENESTRA/` 文件夹或存在 `SAFE.FLAG` 时，扩展立即进入 `0 B` 休眠安全旁路；内置只读 WinLab USB PTP 诊断接口，仅暴露只读遥测，禁止任意内存写入。

#### 存储卡部署（纯净 EL1 版）
1. 使用 `--features live-filmsim-nofenestra --version 04.16 --tag p0` 构建，输出目录**仅含** `Z_8_0416.bin`、`manifest.json` 与 `SHA256SUMS.txt`（无 `FENESTRA/` 目录）。
   - 参考 `04.16.p0` 包 SHA-256：`f3805d446033e5410eb499588ac8458c433aa52f6d2c2101512173ede89ac3f5`（Build ID `0xb99c5ff2`）。
2. 仅复制 `Z_8_0416.bin` 到存储卡根目录，在机身「设定菜单 › 固件版本」完成升级，升级后删除根目录 `Z_8_0416.bin`。
3. 激活扩展：在存储卡根目录建立一个空的 `FENESTRA/` 文件夹，或直接在机身进入「设定菜单 › Z8 扩展设置 › 在存储卡创建 FENESTRA 目录」一键创建并重启。
4. 可选素材：如需启用 Zf 胶片颗粒，请自行准备 `ZF_GRAIN.BIN` 放入 `FENESTRA/`；如需 3D LUT，请将 `.cube`（≤ `2 MiB`）放入 `FENESTRA/LUTS/<分类>/` 或 `FENESTRA/`。本公开仓库与工具包不分发专有素材。

### Fenestra 5 插件版（`live-filmsim`，V71.7-r17）

构建 `--features live-filmsim` 时，输出目录会同时生成 `Z_8_NNNN.bin` 与配套的 `FENESTRA/` 目录（共 6 个开源运行时文件：`STARTUP-Z8.0`、`filmsim.wlm`、`livephoto.wlm`、`lut.wlm`、`portrait.wlm`、`slotcard.wlm`）。请将 `Z_8_NNNN.bin` 与整个 `FENESTRA/` 文件夹一并复制到存储卡根目录后升级；如需 Zf 银盐颗粒请自备 `ZF_GRAIN.BIN` 放入 `FENESTRA/`。

### 重要限制与注意事项

- **开启 3D LUT 会导致取景帧率不稳定（两版通用）**：真机遥测显示 3D LUT 会额外增加约 `5.7 ms`（中位数）至 `11.7 ms`（AF-C 抢占高负载）耗时，将 `EVF + HDF + 颗粒` 单帧时间从约 `16.6 ms` 推高至 `22.5–24.0 ms`，造成明显掉帧与帧率波动。追求流畅取景时请关闭 3D LUT 或关闭「实时取景预览」。
- **HDF + 胶片颗粒 + 实况照片（不含 3D LUT）**：在 C 4.16 纯净版上关闭 3D LUT 后，XM6 硬件加速（约 `8.43 ms`）与 `hold_60hz` + AF-S `EV_C0` 门控 + 预编码 NCDT + `PAIRQ` 协同运行，可保持流畅 LCD/EVF 取景与 12 Mbps / 29.97 fps 实况短片。
- **拍摄实况必须含 JPEG 并等待 `◎LIVE` 保存结束**：画质须设为 `JPEG` 或 `RAW + JPEG`（纯 `.NEF` / `HEIF` 无法配对）；拍完请等约 1.5 秒后录与保存结束再切视频、回放或关机（`PAIRQ.BIN/.BAK` 可在 `100LIVE_` 副卡拷贝中断后于下次开机安全续传）。
- **S&Q 慢动作帧率搭配与只读 USB 诊断**：拍摄明显慢动作（如 `慢 24p`）请将视频帧率设为 60p（2.5×）或 120p（5.0×）；「诊断与恢复默认」正确显示 `C 4.16 Pure EL1 +USB`，WinLab USB PTP 严格只读。
- **互斥与回退注意**：`live-filmsim` 与 `live-filmsim-nofenestra` 互斥，不可同选；两版均已自动包含全部四组重定位 NFP v0.5.1 功能；刷回原厂或不含照片工具的固件前，务必先把「选择图像区域」改回 `FX`。前序 `r25`/`r29` 已完成真机验证，当前 `V71.7-r31`（C 4.16）尚待最终真机实测签收（`physical_camera_verified = false`），请勿用于不可替代的工作。完整条款见[已知问题](known-issues.md)。

---

## English

> This toolkit provides two **mutually exclusive** Live Photo & FilmSim suites built on official Nikon Z8 C 3.11. Both automatically include all four relocated NFP v0.5.1 feature groups (Video Recording, Log Colour, Photo Tools, RAW Pre-capture; `Pool #6 = 0x001C2000`):
> - **`live-filmsim-nofenestra` (Recommended — No-Fenestra Pure EL1, `V71.7-r31` / C 4.16)**: 100% Fenestra-free, zero `.wlm`, zero `STARTUP-Z8.0`, zero `TLBI`/`TTBR`/`ERET`. Integrates `Setup Menu Row 0 → Z8 Extensions` (Page `0x5D5`), `Photo Shooting Menu Row 47 → Select LUT` (Page `0x5D6`), and **native Video S&Q UI** (Video Shooting Menu Row 45 → Page `0x551`, `g2` Custom Controls Row 94, `g1` Video `i`-Menu Row 39), plus 3-style Optical HDF, dynamic Zf grain, 12 Mbps HEVC Live Photo, AF-S `EV_C0` gate, and full dual-pipeline S&Q (`Z_8_0416.bin`, `04.16.p0`, Build ID `0xb99c5ff2`; prior `r25`/`r29` physically verified, `r31` awaits physical-camera sign-off).
> - **`live-filmsim` (Fenestra 5-Plugin Edition, `V71.7-r17`)**: Retains the Fenestra SDK with 5 external `.wlm` plugins and exports the 6 open-source `FENESTRA/` files alongside the firmware.

### Edition Comparison

| Aspect | `live-filmsim-nofenestra` (Pure EL1, Recommended) | `live-filmsim` (Fenestra 5-Plugin) |
|---|---|---|
| Reference build | `V71.7-r31` / `C 4.16` (`04.16.p0`, `0xb99c5ff2`) | `V71.7-r17` / `C 4.06` (`04.06.p0`, `0x03492697`) |
| Card files needed | **Zero `.wlm` / zero `STARTUP-Z8.0`**; empty `FENESTRA/` folder only (creatable in-camera) | Copy all 6 exported `FENESTRA/` files (`STARTUP-Z8.0` + 5 `.wlm`) |
| Camera menus | Setup Menu Row 0 `Z8 Extensions` (`0x5D5`) + Photo Row 47 `Select LUT` (`0x5D6`) + Video Row 45 `Slow & Quick` (`0x551`) + `g2`/`g1` | Fenestra menu (5 plugins) + Photo Menu `Select LUT` |
| Highlights | Live Photo (12 Mbps + `100LIVE_` + `PAIRQ` + AF-S `EV_C0`), XM6 Dynamic Grain / 3-Style HDF, 3D LUT, C64, Portrait Video, **Dual-Pipeline Native S&Q (ProRes/N-RAW/H.265/H.264)**, read-only USB PTP | Live Photo, XM6 Grain/HDF, 3D LUT, Portrait toning, Dual-Slot routing, C64 |
| Safe Bypass | No card, no `FENESTRA/` folder, or `SAFE.FLAG` on card root → `0 B` dormant | Abnormal shutdown triggers `BOOT-Z8.FLAG` safe bypass |
| Relocated NFP v0.5.1 | All 4 groups included automatically | All 4 groups included automatically |
| Build outputs | `Z_8_NNNN.bin`, `manifest.json`, `SHA256SUMS.txt` only | `Z_8_NNNN.bin`, `FENESTRA/` (6 files), `manifest.json`, `SHA256SUMS.txt` |

### No-Fenestra Pure EL1 Deployment (`live-filmsim-nofenestra`)

1. Build with `--features live-filmsim-nofenestra --version 04.16 --tag p0`. The output folder contains **only** `Z_8_0416.bin`, `manifest.json`, and `SHA256SUMS.txt` (no `FENESTRA/` directory).
   - Reference `04.16.p0` package SHA-256: `f3805d446033e5410eb499588ac8458c433aa52f6d2c2101512173ede89ac3f5` (Build ID `0xb99c5ff2`).
2. Copy `Z_8_0416.bin` to the root of your memory card, update via `Setup Menu → Firmware Version`, and delete `Z_8_0416.bin` after updating.
3. Activate extensions by creating an empty `FENESTRA/` folder on the card root — or directly on camera via `Setup Menu → Z8 Extensions → Create FENESTRA/ on Card` and rebooting. Without `FENESTRA/`, with no card, or with `SAFE.FLAG` present on the card root, extensions stay `0 B` dormant (Safe Bypass).
4. Optional user assets: place your own `ZF_GRAIN.BIN` in `FENESTRA/` for Zf film grain, and `.cube` LUTs (≤ 2 MiB) in `FENESTRA/LUTS/<category>/` or `FENESTRA/`. Proprietary assets are not distributed.

### Fenestra 5-Plugin Deployment (`live-filmsim`)

Building `--features live-filmsim` exports both `Z_8_NNNN.bin` and the `FENESTRA/` directory containing all 6 open-source runtime files (`STARTUP-Z8.0`, `filmsim.wlm`, `livephoto.wlm`, `lut.wlm`, `portrait.wlm`, `slotcard.wlm`). Copy both `Z_8_NNNN.bin` and the entire `FENESTRA/` folder to the card root before updating.

### Key Precautions

- **3D LUT causes unstable frame rates (both editions)**: Real Z8 telemetry shows 3D LUT adds ~5.7 ms median (up to ~11.7 ms under AF-C contention), pushing EVF + HDF + Grain from ~16.6 ms to 22.5–24.0 ms. Disable 3D LUT or LUT Live View Preview for smooth framing. 14-bit `.NEF` is untouched and Movie mode suspends the LUT pool to `0 B`.
- **3-Style HDF + Dynamic Film Grain + Live Photo without 3D LUT**: On C 4.16 Pure EL1 without 3D LUT, CEVA-XM6 hardware DSP averages ~8.43 ms for smooth ~60 fps LCD/EVF framing, and reverse single-pass `Layer 0 → Live` sharing + `hold_60hz` + AF-S `EV_C0` gate + pre-encoded NCDT + `PAIRQ` background copy deliver 12 Mbps / ~29.97 fps Live `.MOV` clips.
- **Live Photo requires JPEG and waiting for `◎LIVE`**: Use `JPEG` or `RAW + JPEG` (RAW-only `.NEF` and `.HIF` cannot pair) and wait for `◎LIVE` post-roll/saving to finish before switching modes or powering off (`PAIRQ.BIN/.BAK` safely resumes interrupted `100LIVE_` secondary-card copies on the next boot).
- **S&Q slow-motion frame rates & read-only USB boundary**: For obvious slow motion (`Slow 24p`), set camera video frame rate to 60p (2.5×) or 120p (5.0×). Diagnostics shows `C 4.16 Pure EL1 +USB`, and WinLab USB PTP diagnostics are strictly read-only.
- **Mutual exclusion & rollback**: `live-filmsim` and `live-filmsim-nofenestra` cannot be selected together. Return Image Area to `FX` before flashing stock or non-photo-tools firmware. Prior `r25`/`r29` milestones were physical-camera tested; `V71.7-r31` (C 4.16) awaits physical-camera sign-off (`physical_camera_verified = false`) — do not use for irreplaceable work. See [Known issues](known-issues.md#english).
