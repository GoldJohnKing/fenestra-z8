# 实况照片与胶片模拟套件（无 Fenestra 纯净 EL1 V71.7-r25 & Fenestra V71.7-r17）

[简体中文](#简体中文) · [English](#english)

## 简体中文

> 本工具包在官方 Nikon Z8 C 3.11 基础上提供两个**互斥**的实况照片与胶片模拟套件选项，二者均自动包含重定位后的 NFP v0.5.1 全部四组功能（视频录制、Log 色彩、照片工具、RAW 预拍摄，`Pool #6 = 0x001C2000`）：
> - **`live-filmsim-nofenestra`（推荐，无 Fenestra 纯净 EL1 版，`V71.7-r25` / C 4.10）**：100% 剥离 Fenestra 内核、零 `.wlm`、零 `STARTUP-Z8.0`、零 `TLBI`/`TTBR`/`ERET`，所有扩展原生集成于尼康「设定菜单 第 0 项 › Z8 扩展设置」（Page `0x5D5`）与「照片拍摄菜单 第 47 项 › 选择 LUT」（Page `0x5D6`），并已完成真机实测（`Z_8_0410.bin`，`04.10.p0`，Build ID `0xd5be0a7a`）。
> - **`live-filmsim`（Fenestra 5 插件版，`V71.7-r17`）**：保留 Fenestra SDK 与 5 个外部 `.wlm` 插件架构，输出目录同步导出 6 个开源 `FENESTRA/` 文件。

### 两版本对比

| 特性 | `live-filmsim-nofenestra`（纯净 EL1，推荐） | `live-filmsim`（Fenestra 5 插件版） |
|---|---|---|
| 参考固件 / 版本 | `V71.7-r25` / `C 4.10`（`04.10.p0`，`0xd5be0a7a`） | `V71.7-r17` / `C 4.06`（`04.06.p0`，`0x03492697`） |
| 所需存储卡文件 | **零 `.wlm` / 零 `STARTUP-Z8.0`**；只需空 `FENESTRA/` 文件夹（可机内一键创建） | 需复制导出的全部 6 个 `FENESTRA/` 文件（`STARTUP-Z8.0` + 5 个 `.wlm`） |
| 机身入口 | 设定菜单 第 0 项 `Z8 扩展设置`（Page `0x5D5`）+ 照片菜单 第 47 项 `选择 LUT`（Page `0x5D6`） | Fenestra 菜单（5 插件）+ 照片菜单 `选择 LUT` |
| 特色功能 | 实况照片（`100LIVE_` + `PAIRQ` 断电续传）、XM6 颗粒/HDF、3D LUT、C64、竖屏录像、**慢与快动作 (S&Q)**、只读 WinLab USB PTP 诊断 | 实况照片、XM6 颗粒/HDF、3D LUT、人像调色、双卡路由、C64 |
| 安全旁路 | 无卡、无 `FENESTRA/` 目录或卡根目录有 `SAFE.FLAG` → `0 B` 休眠 | 异常断电触发 `BOOT-Z8.FLAG` 防变砖旁路 |
| 重定位 NFP v0.5.1 | 自动包含全部 4 组 | 自动包含全部 4 组 |
| 输出文件 | 仅 `Z_8_NNNN.bin`、`manifest.json`、`SHA256SUMS.txt` | `Z_8_NNNN.bin`、`FENESTRA/`（6 文件）、`manifest.json`、`SHA256SUMS.txt` |

### 无 Fenestra 纯净 EL1 版（`live-filmsim-nofenestra`，V71.7-r25 / C 4.10）

#### 核心能力
- **100% 原生纯 EL1 架构**：零 Fenestra 签名、零 `TLBI`/`ERET`、零 `.wlm` 外部插件装载。所有设置集中于「设定菜单 › Z8 扩展设置」（Page `0x5D5`）：实况照片、胶片模拟 / HDF、3D LUT 调色、C64 滤镜槽、竖屏录像、慢与快动作（S&Q，12 档升/降格 + 视频快捷键）以及诊断与恢复默认。
- **高流畅度 XM6 HDF + 胶片颗粒 + 实况照片（不含 3D LUT）**：CEVA-XM6 Core 0 共存部署融合 Zf 胶片颗粒（Slot 39/40）与光学黑柔 HDF v2（Slot 41），硬件 DSP 平均耗时仅约 `8.43 ms`（远低于 60 Hz `16.67 ms` 预算），LCD 与 EVF 均保持约 60 fps 流畅；叠加实况照片采用反向单次遍历 `Layer 0 → Live` 共享、`r25` EVF `hold_60hz` 帧率锁定、预编码 NCDT 与 `PAIRQ.BIN/.BAK` 后台副卡复制（Apple 兼容 `100LIVE_` 路径支持意外断电后开机安全续传），输出约 29.97 fps 实况 `.MOV`。
- **实时 3D LUT 与照片菜单快捷选择**：照片拍摄菜单第 47 项「选择 LUT」（Page `0x5D6`）支持按目录浏览 `FENESTRA/LUTS/<分类>/` 与根目录 `.cube` 文件（单文件上限 `2 MiB`）。14-bit `.NEF` 严格保持 0 改动，切至视频模式自动释放 LUT 预览池至 `0 B`。
- **安全旁路与只读 USB 诊断**：开机未插卡、卡根目录没有 `FENESTRA/` 文件夹或存在 `SAFE.FLAG` 时，扩展立即进入 `0 B` 休眠安全旁路；内置只读 WinLab USB PTP 诊断接口，仅暴露只读遥测，禁止任意内存写入。

#### 存储卡部署（纯净 EL1 版）
1. 使用 `--features live-filmsim-nofenestra --version 04.10 --tag p0` 构建，输出目录**仅含** `Z_8_0410.bin`、`manifest.json` 与 `SHA256SUMS.txt`（无 `FENESTRA/` 目录）。
   - 参考 `04.10.p0` 包 SHA-256：`ba27c84407c6a924e570aee7e95064380f338d3d5a528b8a527d8e975486bf91`（Build ID `0xd5be0a7a`）。
2. 仅复制 `Z_8_0410.bin` 到存储卡根目录，在机身「设定菜单 › 固件版本」完成升级，升级后删除根目录 `Z_8_0410.bin`。
3. 激活扩展：在存储卡根目录建立一个空的 `FENESTRA/` 文件夹，或直接在机身进入「设定菜单 › Z8 扩展设置 › 在存储卡创建 FENESTRA 目录」一键创建并重启。
4. 可选素材：如需启用 Zf 胶片颗粒，请自行准备 `ZF_GRAIN.BIN` 放入 `FENESTRA/`；如需 3D LUT，请将 `.cube`（≤ `2 MiB`）放入 `FENESTRA/LUTS/<分类>/` 或 `FENESTRA/`。本公开仓库与工具包不分发专有素材。

### Fenestra 5 插件版（`live-filmsim`，V71.7-r17）

构建 `--features live-filmsim` 时，输出目录会同时生成 `Z_8_NNNN.bin` 与配套的 `FENESTRA/` 目录（共 6 个开源运行时文件：`STARTUP-Z8.0`、`filmsim.wlm`、`livephoto.wlm`、`lut.wlm`、`portrait.wlm`、`slotcard.wlm`）。请将 `Z_8_NNNN.bin` 与整个 `FENESTRA/` 文件夹一并复制到存储卡根目录后升级；如需 Zf 银盐颗粒请自备 `ZF_GRAIN.BIN` 放入 `FENESTRA/`。

### 重要限制与注意事项

- **开启 3D LUT 会导致取景帧率不稳定（两版通用）**：真机遥测显示 3D LUT 会额外增加约 `5.7 ms`（中位数）至 `11.7 ms`（AF-C 抢占高负载）耗时，将 `EVF + HDF + 颗粒` 单帧时间从约 `16.6 ms` 推高至 `22.5–24.0 ms`，造成明显掉帧与帧率波动。追求流畅取景时请关闭 3D LUT 或关闭「实时取景预览」。
- **HDF + 胶片颗粒 + 实况照片（不含 3D LUT）**：在 C 4.10 纯净版上关闭 3D LUT 后，XM6 硬件加速（约 `8.43 ms`）与 `hold_60hz` + 预编码 NCDT + `PAIRQ` 协同运行，可保持流畅 LCD/EVF 取景与约 29.97 fps 实况短片。
- **拍摄实况必须含 JPEG 并等待 `◎LIVE` 保存结束**：画质须设为 `JPEG` 或 `RAW + JPEG`（纯 `.NEF` / `HEIF` 无法配对）；拍完请等约 1.5 秒后录与保存结束再切视频、回放或关机（C 4.10 的 `PAIRQ.BIN/.BAK` 可在 `100LIVE_` 副卡拷贝中断后于下次开机安全续传）。
- **诊断页 `C 4.09 Pure EL1 +USB` 外观标签**：在 C 4.10（`Z_8_0410.bin` / `0xd5be0a7a`）上，「诊断与恢复默认」页面仍显示 `C 4.09 Pure EL1 +USB`，权威版本请以「设定菜单 › 固件版本」显示 `C 4.10` 及 Build ID `0xd5be0a7a` 为准。
- **互斥与回退注意**：`live-filmsim` 与 `live-filmsim-nofenestra` 互斥，不可同选；两版均已自动包含全部四组重定位 NFP v0.5.1 功能；刷回原厂或不含照片工具的固件前，务必先把「选择图像区域」改回 `FX`。`V71.7-r25`（C 4.10）虽已完成真机测试，但仍属非官方实验固件，请勿用于不可替代的工作。完整条款见[已知问题](known-issues.md)。

---

## English

> This toolkit provides two **mutually exclusive** Live Photo & FilmSim suites built on official Nikon Z8 C 3.11. Both automatically include all four relocated NFP v0.5.1 feature groups (Video Recording, Log Colour, Photo Tools, RAW Pre-capture; `Pool #6 = 0x001C2000`):
> - **`live-filmsim-nofenestra` (Recommended — No-Fenestra Pure EL1, `V71.7-r25` / C 4.10)**: 100% Fenestra-free, zero `.wlm`, zero `STARTUP-Z8.0`, zero `TLBI`/`TTBR`/`ERET`. All controls live natively in `Setup Menu Row 0 → Z8 Extensions` (Page `0x5D5`) and `Photo Shooting Menu Row 47 → Select LUT` (Page `0x5D6`), physical-camera tested (`Z_8_0410.bin`, `04.10.p0`, Build ID `0xd5be0a7a`).
> - **`live-filmsim` (Fenestra 5-Plugin Edition, `V71.7-r17`)**: Retains the Fenestra SDK with 5 external `.wlm` plugins and exports the 6 open-source `FENESTRA/` files alongside the firmware.

### Edition Comparison

| Aspect | `live-filmsim-nofenestra` (Pure EL1, Recommended) | `live-filmsim` (Fenestra 5-Plugin) |
|---|---|---|
| Reference build | `V71.7-r25` / `C 4.10` (`04.10.p0`, `0xd5be0a7a`) | `V71.7-r17` / `C 4.06` (`04.06.p0`, `0x03492697`) |
| Card files needed | **Zero `.wlm` / zero `STARTUP-Z8.0`**; empty `FENESTRA/` folder only (creatable in-camera) | Copy all 6 exported `FENESTRA/` files (`STARTUP-Z8.0` + 5 `.wlm`) |
| Camera menus | Setup Menu Row 0 `Z8 Extensions` (Page `0x5D5`) + Photo Menu Row 47 `Select LUT` (Page `0x5D6`) | Fenestra menu (5 plugins) + Photo Menu `Select LUT` |
| Highlights | Live Photo (`100LIVE_` + `PAIRQ` power-loss resume), XM6 Grain/HDF, 3D LUT, C64, Portrait Video, **Slow & Quick (S&Q)**, read-only WinLab USB PTP diagnostics | Live Photo, XM6 Grain/HDF, 3D LUT, Portrait toning, Dual-Slot routing, C64 |
| Safe Bypass | No card, no `FENESTRA/` folder, or `SAFE.FLAG` on card root → `0 B` dormant | Abnormal shutdown triggers `BOOT-Z8.FLAG` safe bypass |
| Relocated NFP v0.5.1 | All 4 groups included automatically | All 4 groups included automatically |
| Build outputs | `Z_8_NNNN.bin`, `manifest.json`, `SHA256SUMS.txt` only | `Z_8_NNNN.bin`, `FENESTRA/` (6 files), `manifest.json`, `SHA256SUMS.txt` |

### No-Fenestra Pure EL1 Deployment (`live-filmsim-nofenestra`)

1. Build with `--features live-filmsim-nofenestra --version 04.10 --tag p0`. The output folder contains **only** `Z_8_0410.bin`, `manifest.json`, and `SHA256SUMS.txt` (no `FENESTRA/` directory).
   - Reference `04.10.p0` package SHA-256: `ba27c84407c6a924e570aee7e95064380f338d3d5a528b8a527d8e975486bf91` (Build ID `0xd5be0a7a`).
2. Copy `Z_8_0410.bin` to the root of your memory card, update via `Setup Menu → Firmware Version`, and delete `Z_8_0410.bin` after updating.
3. Activate extensions by creating an empty `FENESTRA/` folder on the card root — or directly on camera via `Setup Menu → Z8 Extensions → Create FENESTRA/ on Card` and rebooting. Without `FENESTRA/`, with no card, or with `SAFE.FLAG` present on the card root, extensions stay `0 B` dormant (Safe Bypass).
4. Optional user assets: place your own `ZF_GRAIN.BIN` in `FENESTRA/` for Zf film grain, and `.cube` LUTs (≤ 2 MiB) in `FENESTRA/LUTS/<category>/` or `FENESTRA/`. Proprietary assets are not distributed.

### Fenestra 5-Plugin Deployment (`live-filmsim`)

Building `--features live-filmsim` exports both `Z_8_NNNN.bin` and the `FENESTRA/` directory containing all 6 open-source runtime files (`STARTUP-Z8.0`, `filmsim.wlm`, `livephoto.wlm`, `lut.wlm`, `portrait.wlm`, `slotcard.wlm`). Copy both `Z_8_NNNN.bin` and the entire `FENESTRA/` folder to the card root before updating.

### Key Precautions

- **3D LUT causes unstable frame rates (both editions)**: Real Z8 telemetry shows 3D LUT adds ~5.7 ms median (up to ~11.7 ms under AF-C contention), pushing EVF + HDF + Grain from ~16.6 ms to 22.5–24.0 ms. Disable 3D LUT or LUT Live View Preview for smooth framing. 14-bit `.NEF` is untouched and Movie mode suspends the LUT pool to `0 B`.
- **HDF + Film Grain + Live Photo without 3D LUT**: On C 4.10 Pure EL1 without 3D LUT, CEVA-XM6 hardware DSP averages ~8.43 ms (comfortably under the 16.67 ms 60 Hz budget) for smooth ~60 fps LCD/EVF framing, and reverse single-pass `Layer 0 → Live` sharing + `r25` `hold_60hz` + pre-encoded NCDT + `PAIRQ` background copy deliver ~29.97 fps Live `.MOV` clips.
- **Live Photo requires JPEG and waiting for `◎LIVE`**: Use `JPEG` or `RAW + JPEG` (RAW-only `.NEF` and `.HIF` cannot pair) and wait for `◎LIVE` post-roll/saving to finish before switching modes or powering off (`PAIRQ.BIN/.BAK` safely resumes interrupted `100LIVE_` secondary-card copies on the next boot).
- **Cosmetic diagnostic label & read-only USB boundary**: Diagnostics still displays `C 4.09 Pure EL1 +USB` on C 4.10; authoritative version is `Setup Menu → Firmware Version` (`C 4.10`) and Build ID `0xd5be0a7a`. WinLab USB PTP diagnostics are strictly read-only.
- **Mutual exclusion & rollback**: `live-filmsim` and `live-filmsim-nofenestra` cannot be selected together. Return Image Area to `FX` before flashing stock or non-photo-tools firmware. Although `V71.7-r25` (C 4.10) has been physical-camera tested, it remains unofficial experimental firmware — do not use for irreplaceable work. See [Known issues](known-issues.md#english).
