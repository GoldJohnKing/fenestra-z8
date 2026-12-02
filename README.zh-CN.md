# Fenestra for Nikon Z8 (`C3.11`)

[English](README.md) | **简体中文** · [详细使用教程与全菜单选项/文本详解（中文）](docs/features-and-usage.zh-CN.md) | [Complete Feature & Menu Reference (EN)](docs/features-and-usage.md) · [AI 一键打包提示词](docs/ai-build-prompt.md)

`fenestra-z8` 是面向 **Nikon Z8（原厂固件 C3.11）** 移植与扩展的开源固件与开发仓库（默认分支：`z8-c311`，上游基础：[WonderLantern/Fenestra](https://github.com/WonderLantern/Fenestra) 与 [XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch) `v0.5.1`）。

本仓库包含三条清晰区分的路线——**日常装机首选已通过实体真机验证的 `V71.7-r25` 无 Fenestra 纯净 EL1 版（`C 4.10`）**：

1. **【日常推荐 · 已真机验证】`V71.7-r25` 无 Fenestra 纯净 EL1 固件（`Z_8_0410.bin`，显示 `C 4.10`，内部 `04.10.p0`，Build ID `0xd5be0a7a`，MAIN `6bf348f2`）**
   - **100% 零 Fenestra / 零 `.wlm` / 零 `STARTUP-Z8.0` / 零 `BOOT-Z8.FLAG`**：不再加载任何 EL0 插件或 Fenestra Core，所有功能原生常驻 EL1，通过原厂 **「设定菜单第 0 项 → `Z8 扩展设置`（Page `0x5D5`）」** 统一配置，支持简/繁/英/日四语原生排版与 0 字节安全旁路。
   - **全功能开箱即用**：连续实况照片（**默认主卡 `DCIM/100LIVE_` 苹果 iPhone/Mac 直扫识别 Live Photo** + 后录 NCDT 预编码 + `LIVEDATA/PAIRQ.BIN/.BAK` 双缓冲 CRC32 断电续传）、**尼康 Zf 18 档银盐颗粒 + 理光光学黑柔 HDF（EXPEED 7 CEVA-XM6 硬件 DSP 加速）**、原厂照片菜单第 47 项 **3D LUT 调色**、**C64 双卡滤镜槽（`[FC]C-10..C-64` 原生云创图标）**、**竖屏录像**、**慢与快动作（S&Q 12 档升格/降格 + `Fn2` 快捷切换键与原生 OSD 徽标）**、**独立纯 EL1 只读 WinLab USB PTP 诊断**，并完整内置重定位后的 **上游 NFP `v0.5.1` 全部 4 组功能**（N-RAW 3:2 8.3K/4.1K 120p、S-Log3/Log3G10、SDR HEIF、4:3/2.39:1/65:24 裁切、像素位移机内合成、C15/C30 RAW 预拍）。
   - **`r24` + `r25` 真机底层流畅度大升级**：针对实机 120 Hz ISP 驱动 60 Hz EVF VSync 与持续半按对焦（AF-C）场景，实现 **VSync 锚定 60 Hz 节拍锁（`hold_60hz`）**、**2-Bank 异步 XM6 重叠流水线**、**16 行细粒度 SMP 条带**、**45MP 静照 XM6 避让** 与 **无锁 `.MOV` 写盘**，并将实况 `LIVE_BUSY` 耗时从 `~4.0 s` 压缩至 `~1.7–2.0 s`。
2. **Fenestra 5 插件 SDK 版（`V71.7-r17`，`Z_8_0406.bin`，显示 `C 4.06`，Build ID `0x03492697`，MAIN `9be010ef`）**
   - 保留纯净 7 行 **Fenestra** 主菜单、**插件管理** 与 5 款开源三语 `.wlm` 插件（`filmsim.wlm`、`livephoto.wlm`、`lut.wlm`、`slotcard.wlm`、`portrait.wlm`），适合需要热加载自定义 `.wlm` 插件或在 `filmsim.wlm` 中执行单槽 NP3 配方绑定的用户。
3. **基础核心框架与 `.wlm` 插件开发 SDK（根目录 `src/`、`host/`、`examples/`、`modules/`）**
   - 面向开发者编译自定义 AArch64 C `.wlm` 插件模块与 [`z8-qemu`](https://github.com/YCX81/z8-qemu) 仿真镜像。

> [!IMPORTANT]
> **合规与安全红线必读**
> - **不分发专有文件**：本仓库**不分发**任何预编译固件二进制（`.bin` / `.main`）、Nikon 密钥、提取出的 `ZF_GRAIN.BIN` 或 `.cube` 文件。你必须自行准备官方 Nikon Z8 `C 3.11` 原厂固件 `Z_8_0311.bin`（`99,051,117` 字节，SHA-256 `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`）来本地离线打包。
> - **严禁把裸 `.main` 当升级包刷机**：根目录 `host/build_z8_core.py` 或 `--main-only` 输出的裸 `.main` 仅供 [`z8-qemu`](https://github.com/YCX81/z8-qemu) 仿真，只有经完整封装与 `verify.py` 校验的 `Z_8_NNNN.bin` 才能用于机身升级。
> - **真机验证状态**：**`V71.7-r25` 无 Fenestra 纯净版（`Z_8_0410.bin`，`C 4.10`，`0xd5be0a7a`）已在作者实体 Nikon Z8 上完成刷机与实机验证（`physical_camera_verified = true`）**，并同步通过 81.8 MB 静态硬审计、Host ASan/UBSan、CEVA-XM6 仿真、ARM64 Unicorn 31/31 与 5 套全系统 QEMU 回归；Fenestra 5 插件版 `V71.7-r17` 仍标记为 `physical_camera_verified = false`。

---

## `V71.7-r25` 无 Fenestra 纯净版界面与实机功能一览（`C 4.10`）

| 设定菜单第 0 项：`Z8 扩展设置` | `Z8 扩展设置` 根目录（`纯净模式 (A卡)`） |
| :---: | :---: |
| ![设定菜单第 0 项 Z8 扩展设置](docs/images/v717r25-setup-menu-zh.png) | ![Z8 扩展设置根目录](docs/images/v717r25-ext-root-zh.png) |
| **子页 1：`实况照片`（主卡 `100LIVE_` + 实时统计）** | **子页 2：`胶片模拟 / HDF`（Zf 颗粒 + 光学黑柔）** |
| ![实况照片子页](docs/images/v717r25-ext-livephoto-zh.png) | ![胶片模拟与 HDF 子页](docs/images/v717r25-ext-filmsim-zh.png) |
| **子页 7：`诊断与恢复默认`（含只读 `USB:ON`）** | **原厂固件版本页确认 `C 4.10`** |
| ![诊断与恢复默认子页](docs/images/v717r25-ext-diag-zh.png) | ![固件版本 C 4.10](docs/images/v717r25-firmware-c410.png) |
| **照片拍摄菜单第 47 项：`选择 LUT`（`已载入`）** | **实时取景 3D LUT 调色生效画面** |
| ![照片菜单选择 LUT](docs/images/v717r25-photo-lut-selected-zh.png) | ![实时取景 LUT 生效](docs/images/v717r25-liveview-lut-active.png) |
| **实时取景 `◎ LIVE` 12/12 亮白就绪** | **单张回放左上角 `◎ LIVE` 徽标** |
| ![实时取景 LIVE 就绪](docs/images/v717r25-liveview-ready.png) | ![回放 LIVE 徽标](docs/images/v717r25-playback-live-badge.png) |
| **按 `REC` 键调用原厂播放器回放实况衔接** | **原生 EX MCU 驱动的 EVF 取景合成画面** |
| ![REC 键回放桥接](docs/images/v717r25-playback-rec-bridge.png) | ![EVF 取景合成](docs/images/v717r25-evf-composite.png) |
| **安全旁路（无卡 / 无 `FENESTRA` 目录，0 占用）** | **安全旁路（检测到 `SAFE.FLAG`，0 占用）** |
| ![安全旁路无卡](docs/images/v717r25-safe-bypass-nocard-zh.png) | ![安全旁路 SAFE.FLAG](docs/images/v717r25-safe-bypass-flag-zh.png) |

> **小提示（诊断页文案说明）**：在 `V71.7-r25`（`Z_8_0410.bin`）中，`Z8 扩展设置 → 诊断与恢复默认` 第 1 行的静态标签文字仍显示 `C 4.09 Pure EL1 +USB`，属纯界面文案差异、不影响任何功能；机身真实版本以原厂 **「设定菜单 → 固件版本」显示 `C 4.10`** 与 Build ID `0xd5be0a7a` 为准。

---

## ⚠️ 帧数与性能表现矩阵（开启前必读）

> [!WARNING]
> **关键提示：开启 3D LUT 会导致取景与对焦帧数不稳定！**
> 根据实体 Nikon Z8 的 WinLab USB 实测遥测（`r11_evf_fast` 112 帧 + `C 4.09` 20.2 秒 81 帧高频抓包）：
> - 仅 **3D LUT 阶段** 在重负载下就需要约 **`5.71 ms` 中位耗时**（AF-C / CPU2 抢占时峰值可达 **`11.73 ms`**）。
> - 在 EVF（`1280×852`，像素量比背屏多 56%）下同时开启 **3D LUT + 胶片颗粒 + HDF** 时，静止取景单帧已达 **`16.59 ms` 中位**（紧贴 `16.67 ms` 的 60 Hz 悬崖线）；一旦持续半按对焦（AF-C）或摇镜，`frame_us` 会飙升至 **`22.5–24.0 ms`**，导致取景器在 60 fps 与 30 fps 间明显抖动、掉帧或跟焦卡顿。
> - 尽管 **`C 4.10`（`V71.7-r25`）** 已加入 2-Bank 异步 XM6 重叠、VSync 锚定 `hold_60hz` 与 16 行细粒度 SMP 条带大幅收敛尾延迟，**开启 3D LUT 在高负载 / EVF / 持续 AF-C 场景下仍会导致帧数不稳定**。
> - **强烈建议**：追求稳定顺滑的取景与跟焦体验时，请**关闭 3D LUT**，或在 `Z8 扩展设置 → 3D LUT 调色` 中**关闭「实时取景预览」**（仅保留静态 JPEG 直出或完全关闭 LUT）。

### HDF + 胶片颗粒 + 实况照片（Live Photo）组合性能表现表

> **数据诚实声明**：`Z_8_0410.bin`（`V71.7-r25`，`C 4.10`）已在实体 Nikon Z8 上完成刷机与实机验证（`physical_camera_verified = true`），但仓库目前尚未归档 `C 4.10` 各独立组合的逐秒 WinLab USB 原始帧率日志；下表严格基于 **已归档的实机 Z8 `C 4.08` / `C 4.09` / `r11` WinLab USB 实测阶段耗时**（XM6 硬件均值 `8.43 ms`、平面拷贝 `~2.55 ms`、3D LUT 中位 `~5.71 ms`）与 **`C 4.10` 已验证管线架构** 给出准确预期，不杜撰任何未实测数据。

| 功能组合 | 背屏 LCD（`1024×682`）取景 | 取景器 EVF（`1280×852`）取景 | 实况 `.MOV` / 45MP 体验与底层依据 | 推荐度 |
| :--- | :--- | :--- | :--- | :---: |
| **仅 HDF** / **仅胶片颗粒** / **HDF + 胶片颗粒**（关闭 3D LUT，关闭实况） | **丝滑稳定（最高 ~60 fps）** | **丝滑稳定（最高 ~60 fps）** | C 4.08 实机 WinLab USB 实测 XM6 硬件均值 **`8.43 ms`** + 平面拷贝 **`~2.55 ms`** ≈ **`~11 ms`**，远低于 `16.67 ms`（60 Hz）预算；`r24`/`r25` 的 120 Hz ISP 滞回 + `hold_60hz` 避免晃动与 AF-C 掉帧。 | **★★★★★ 日常首选** |
| **HDF + 胶片颗粒 + 实况照片**（关闭 3D LUT） | **顺滑（最高 ~60 fps，已解除旧版 30 fps 封顶）** | **正常取景顺滑（最高 ~60 fps）；持续重 AF-C / 45MP 静照期间平滑节拍保持，无 8 ms 双切卡顿** | 反向单通道 `Layer 0 → Live` 直接把已调色+HDF 的 NV12 送入 Wave5（**`29.97 fps`**，`1280×852`），省去第二遍重复 XM6 计算；`r24`/`r25` 后录预编 NCDT + `PAIRQ` 后台拷图 + 静照 XM6 避让，将 `LIVE_BUSY` 压至 **`~1.7–2.0 s`**。 | **★★★★☆ 推荐组合** |
| **仅实况照片**（关闭 3D LUT / HDF / 颗粒） | **原厂级流畅（~60 fps）** | **原厂级流畅（60/120 Hz）** | 零 Layer 0 额外开销；Wave5 后台循环预录 **`29.97 fps`**；快门后 1.5 s 后录 + 极速落盘，主卡 `DCIM/100LIVE_` 苹果直扫。 | **★★★★★ 日常首选** |
| **开启 3D LUT**（单独或与 HDF / 颗粒 / 实况任意叠加） | 静止较顺，但 AF-C / 摇镜 / 叠加实况时**易波动掉帧** | **帧数不稳定（易在 60↔30 fps 抖动、AF-C 明显掉帧）** | 实机 `r11`/`C 4.09` 遥测：3D LUT 额外增加 **`~5.71–11.73 ms`**；与 XM6 叠加后突破 `16.67 ms`（持续 AF-C 下飙升至 **`22.5–24.0 ms`**），并可能波及实况 `.MOV` 帧间隔。建议关闭 LUT 或关闭「实时取景预览」。 | **⚠️ 慎用（帧数不稳定）** |

---

## 快速上手与完整使用教程

### 第 1 步：准备官方原厂 `Z_8_0311.bin`

所有构建方式都**必须**以你自行获取的官方未修改 Nikon Z8 **`C 3.11`** 原厂固件作为输入（不支持 `C 3.12` 或已打补丁的固件）：

- **文件名**：`Z_8_0311.bin`
- **精确字节数**：`99,051,117` 字节
- **精确 SHA-256**：`d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`
- **获取方式**：尼康官网已下架 `C 3.11` 页面，你可在遵守尼康许可条款的前提下使用此前备份的原厂包，或从 Internet Archive（Wayback Machine）归档获取：[`Z_8_0311.bin`（Wayback）](https://web.archive.org/web/20260921081340id_/https://download.nikonimglib.com/archive8/wP5Vr003qbpC07ibhJ666rmRfF47/Z_8_0311.bin)（[原说明页快照](https://web.archive.org/web/20260920232234/https://downloadcenter.nikonimglib.com/en/download/fw/606.html)）。

### 第 2 步：选择一种方式本地离线打包固件（3 种方式任选）

#### 方式 A：Apple 芯片 macOS 图形化 App（`Z8 Patch Builder`，macOS 14+，最省心）

在 GitHub Release（或本仓库 `research/z8-live/nfp-builder/macos/` 自编译）打开 **`Z8 Patch Builder`** App：
1. 拖入你的原厂 `Z_8_0311.bin`，App 自动校验精确大小与 SHA-256。
2. 勾选功能卡片：**推荐直接勾选 `live-filmsim-nofenestra`（无 Fenestra 纯净 EL1 版，默认版本号 `04.10` / `p0`，自动包含重定位后的全套 4 组 NFP `v0.5.1`）**；如需旧版 Fenestra 5 插件可改选 `live-filmsim`（两者互斥，勾选一项会自动取消另一项）。
3. 点击 **构建固件**，App 会自动顺序执行 `patch.py --check` → 构建 `.bin` → 独立 `verify.py` 校验 → 读回 SHA-256 核对。纯净版仅输出 `Z_8_0410.bin`、`manifest.json`、`SHA256SUMS.txt`（**无需导出 `FENESTRA/` 插件文件**）。

```bash
# 如需从本仓库源码自编译工具包 ZIP 与 macOS DMG（需 Apple clang 21.0.0 + Swift 6.3+）：
cd research/z8-live/nfp-builder
python3 -B tools/build_release.py --tag v71.7-r25 --output /tmp/z8-toolkit
python3 -B macos/scripts/build_app.py \
  --toolkit-zip /tmp/z8-toolkit/NikonFirmwarePatch-v71.7-r25-toolkit.zip \
  --output /tmp/z8-app
```

#### 方式 B：跨平台离线 CLI（`research/z8-live/nfp-builder/`，macOS / Linux / Windows 均可，无需 WSL/QEMU）

```bash
git clone --branch z8-c311 https://github.com/YCX81/fenestra-z8.git
cd fenestra-z8/research/z8-live/nfp-builder

python3 -m venv .venv && source .venv/bin/activate   # Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

# 1. 核对官方原厂输入
python patch.py /path/to/Z_8_0311.bin --check

# 2A. 【推荐】构建 V71.7-r25 无 Fenestra 纯净 EL1 版（Z_8_0410.bin，含全套 NFP v0.5.1）
python patch.py /path/to/Z_8_0311.bin \
  --features live-filmsim-nofenestra \
  --version 04.10 --tag p0 \
  --output build/v71r25-nofenestra

# 独立验证（04.10.p0 黄金 SHA-256: ba27c84407c6a924e570aee7e95064380f338d3d5a528b8a527d8e975486bf91）
python verify.py /path/to/Z_8_0311.bin build/v71r25-nofenestra/Z_8_0410.bin \
  --features live-filmsim-nofenestra --version 04.10 --tag p0

# 2B. 【可选】构建 Fenestra 5 插件 SDK 版（V71.7-r17，同时导出 FENESTRA/ 6 个开源运行时文件）
python patch.py /path/to/Z_8_0311.bin \
  --features live-filmsim \
  --version 04.06 --tag p0 \
  --output build/v71r17-fenestra

# 2C. 【可选】仅构建上游 NFP v0.5.1 组合（与官方逐字节一致；直接从 Git 源码构建时按需加 --code-source source --compiler clang）
python patch.py /path/to/Z_8_0311.bin \
  --features video-recording log-colour still-photo-tools raw-precapture \
  --version 04.08 --tag p0 \
  --output build/nfp-only
```

#### 方式 C：Linux / WSL2 从开源 C/汇编源码从零完整重现（`from-stock-v71r7/build.py`）

如果你想跳过预编译增量包、直接在 Linux / Windows WSL2 上仅凭原厂 `Z_8_0311.bin` + 公开 `fenestra-z8` + `z8-qemu` 源码逐字节从零编译完整 **`V71.7-r25` 无 Fenestra 纯净版**（或 `V71.7-r17` Fenestra 版）：

```bash
# 从零编译 V71.7-r25 无 Fenestra 纯净版（Z_8_0410.bin，MAIN 6bf348f2）
python3 research/z8-live/from-stock-v71r7/build.py \
  --variant nofenestra \
  --stock /path/to/Z_8_0311.bin \
  --qemu-root /path/to/z8-qemu \
  --output-dir /path/to/out_v71r25

# 如需编译 V71.7-r17 Fenestra 5 插件版，改为 --variant fenestra（详阅 research/z8-live/from-stock-v71r7/README.md）
```

---

### 🤖 懒人福利：一键复制 AI 打包提示词

不想自己记命令行？直接复制下方提示词发给 **Claude Code / Codex / Cursor / Antigravity** 等 AI 助手，它会帮你检查环境、核对原厂 `Z_8_0311.bin`、自动打包并运行 `verify.py` 校验，最后给出刷机清单（完整中英双语版见 **[docs/ai-build-prompt.md](docs/ai-build-prompt.md)**）：

```text
请帮我在本地离线打包并独立核验 Nikon Z8 固件（仅操作本地文件，不要连接相机或写卡）：
1. 检查本机系统（macOS/Linux/WSL2）、Python 3.10+ 和 git，向我确认原厂 Z_8_0311.bin 路径并校验精确大小 99051117 B、SHA-256 = d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96。
2. 克隆 https://github.com/YCX81/fenestra-z8.git（分支 z8-c311）进入 research/z8-live/nfp-builder/，让我确认变体（默认推荐 live-filmsim-nofenestra 无 Fenestra 纯净版 C 4.10；或互斥的 live-filmsim 5插件版；或纯 NFP v0.5.1）与版本号/tag，并在 Apple Silicon macOS 下询问是否同时构建 Z8 Patch Builder.app。
3. 创建 .venv 安装 requirements.txt，执行 patch.py --check -> patch.py 构建 -> 独立 verify.py 核验，输出最终文件精确路径与 SHA-256（纯净版 04.10.p0 应匹配 ba27c84407c6a924e570aee7e95064380f338d3d5a528b8a527d8e975486bf91）。
4. 最后打印对应版本的存储卡拷贝步骤（纯净版只需 Z_8_0410.bin + 空 FENESTRA/ 文件夹，颗粒需自备 ZF_GRAIN.BIN）、刷机步骤、3D LUT 帧数提醒及回退原厂前改回 FX 画幅的检查清单。
```

---

### 第 3 步：存储卡准备与刷机步骤（纯净版 vs Fenestra 版对比）

#### 路线 A：`V71.7-r25` 无 Fenestra 纯净 EL1 版（`Z_8_0410.bin`，推荐）

```text
<存储卡根目录>/
├── Z_8_0410.bin                       # [仅升级时放入] 刷机完成后请立即删除
├── FENESTRA/                          # [只需建一个空文件夹即可激活纯净扩展！零 .wlm / 零 STARTUP-Z8.0]
│   ├── ZF_GRAIN.BIN                   # [可选 · 仅开胶片颗粒时需要 27,588 B] 用户自备 Zf C3.01 颗粒图谱
│   ├── *.cube / LUTS/<分类>/*.cube    # [可选] 3D/1D .cube LUT（单文件 <= 2 MiB，ASCII 文件名）
│   ├── live-z8.0 / live-z8.1          # [机内自动维护] 实况照片配置（含主卡 100LIVE_ 选项）
│   ├── FLMSIM0.CFG / FLMSIM1.CFG      # [机内自动维护] 胶片颗粒 / HDF / XM6 / 取景预览配置
│   ├── FXLUT0/1.CFG & FXPHOTO0/1.CFG  # [机内自动维护] 3D LUT 开关与当前选中路径
│   ├── SLTCARD0/1.CFG, SCSEL0/1.CFG, SC*.REC  # [机内自动维护] C64 双卡配置与 C10..C64 存档
│   ├── PORTRAIT0/1.CFG & SQ0/1.CFG    # [机内自动维护] 竖屏录像与 S&Q 慢快动作配置
│   └── SAFE.FLAG                      # [按需手动放置] 放任意同名文件即进入 0 字节安全旁路
├── DCIM/
│   ├── 100NCZ_8/DSC_xxxx.NEF / .JPG   # 原厂静态照（14-bit .NEF 严格 0 改动）
│   └── 100LIVE_/DSC_xxxx.JPG + .MOV   # [默认] 苹果 iOS/macOS 直扫 Live Photo 配对目录（机内自动过滤不重显）
└── LIVEDATA/
    ├── 100NCZ_8/DSC_xxxx.MAN / .LVP   # 机内回放配对清单与索引
    ├── PAIRQ.BIN / PAIRQ.BAK          # [临时自动清理] 断电续传双缓冲 CRC32 队列账本
    └── LIVELOG.BIN                    # [按需导出] 在「实况照片 → 导出实况诊断日志」生成
```

1. **一步直刷**：无论机身当前是官方 `C 3.11`、`C 4.06`（Fenestra 版）还是旧版纯净固件 `C 4.07 / 4.08 / 4.09`，直接将 **`Z_8_0410.bin`** 拷入满电相机的存储卡根目录，在 **「设定菜单 → 固件版本 → 更新」** 一步升级即可；**刷完务必删除根目录 `Z_8_0410.bin`**。
2. **零文件激活**：在存储卡根目录建一个空的 **`FENESTRA/`** 文件夹即可激活全部扩展（如果刚格式化完新卡，也可以直接进机身 **「设定菜单 → `Z8 扩展设置` → 在存储卡创建 FENESTRA 目录」** 一键创建并即时激活）。
3. **验证安装**：
   - 在原厂 **「设定菜单 → 固件版本」** 确认显示 **`C 4.10`**。
   - 在 **「设定菜单 → `Z8 扩展设置`」** 标题栏确认显示 **`纯净模式 (A卡)`** 或 **`纯净模式 (B卡)`**，进入 **「诊断与恢复默认」** 确认 `配置保存: OK` 与 `USB:ON`。

#### 路线 B：Fenestra 5 插件 SDK 版（`V71.7-r17`，`Z_8_0406.bin`）

需要同时拷贝 `Z_8_0406.bin`（刷完删除）与 `nfp-builder` 导出的整个 `FENESTRA/` 目录（含 `STARTUP-Z8.0` 及 `filmsim.wlm`、`livephoto.wlm`、`lut.wlm`、`slotcard.wlm`、`portrait.wlm` 共 6 个开源运行时文件；如需 Zf 颗粒另自备 `ZF_GRAIN.BIN`）。详见 **[详细功能与全菜单手册 — Part B](docs/features-and-usage.zh-CN.md#part-bfenestra-5-插件-sdk-版v717-r17完整参考)**。

---

### 第 4 步：日常核心工作流速查

> `Z8 扩展设置`（Page `0x5D5`）与照片菜单第 47 项（Page `0x5D6`）的**逐行中/繁/英/日菜单项、所有选项值、状态码与文本含义详解**，请参阅 **[docs/features-and-usage.zh-CN.md](docs/features-and-usage.zh-CN.md)**！

- **实况照片 + Apple iOS / macOS 直接导入 Live Photo**：
  1. 照片画质设为 **`JPEG` 或 `RAW + JPEG`**（纯 RAW 或纯 `.HIF` 不会生成实况短片）。
  2. 进入 **「设定菜单 → `Z8 扩展设置` → `实况照片`」** 开启 `实况开关`；`实况存储位置` 保持默认 **`主卡 100LIVE_`**。
  3. 回到取景画面等待约 1.5 秒，左上角 `◎ LIVE` 12 格圆环填满变为**亮白色**即可按快门；快门后等待约 1.7–2.0 秒待 `◎ LIVE` 停止闪烁即可继续回放/切模式。单张回放带 `◎ LIVE` 徽标的照片时，按 **`REC` 键** 调用原厂有声视频播放器预览实况。
  4. **苹果直扫导入**：用 USB-C 线或读卡器连接 iPhone / iPad / Mac「照片」App，直接导入 **`DCIM/100LIVE_`** 目录下的同名 `.JPG` + `.MOV`（两者携带一致的 Apple Content Identifier UUID），系统自动识别为原生 **Apple 实况照片（Live Photo）**；即使中途突然断电/拔卡，`LIVEDATA/PAIRQ.BIN/.BAK` 也会在下次开机空闲 2.5 秒后自动补拷未完成的配对 `.JPG` 并销账。
- **胶片模拟（Zf 颗粒）与理光光学黑柔（HDF）**：
  - 在 **`Z8 扩展设置 → 胶片模拟 / HDF`** 中设置 `光学黑柔 HDF`（`关闭/弱/中/强`，**无需** `ZF_GRAIN.BIN`）或 `胶片颗粒`（18 档强度×尺寸，默认 `清晰` 锐度保留 45.4MP 锐度，需自备 `FENESTRA/ZF_GRAIN.BIN`）。建议保持 `XM6 加速 = 自动`，可点击 `XM6 硬件自检` 验证 `通过 4/4`。
- **3D LUT 调色（注意帧数提醒）**：
  - 将 `<= 2 MiB` 的 ASCII 命名 `.cube` 文件放入 `FENESTRA/LUTS/<分类>/`（支持 10 组内置中文分类或任意自定义分类）或 `FENESTRA/`，在 **照片拍摄菜单第 47 项 `选择 LUT`** 选择；在 **`Z8 扩展设置 → 3D LUT 调色`** 独立控制取景预览、静态 JPEG 与实况视频开关（14-bit `.NEF` RAW 严格 0 改动）。如遇取景/AF-C 帧数波动，请关闭「实时取景预览」或关闭 3D LUT。
- **C64 滤镜槽 / 竖屏录像 / 慢与快动作（S&Q）**：
  - **C64**：`Z8 扩展设置 → C64 滤镜槽` 可即时切换 `64 / 32 / 9` 槽并支持 `Fn` + 拨盘切换 `[FC]C-10..C-64`。
  - **竖屏录像**：根目录第 5 行按 `OK` 直接切换并跨重启持久化（`PORTRAIT0/1.CFG`）。
  - **慢与快动作（S&Q）**：`Z8 扩展设置 → 慢与快动作 (S&Q)` 支持 **5 档升格慢放（`-> 24p/25p/30p/50p/60p`）** 与 **6 档降格快放（`2x/4x/8x/12x/24x/30x`）**；默认视频待机时按 **`Fn2`** 直接免菜单循环切换并在屏幕左上角显示金色（慢）/青色（快）S&Q 徽标，默认自动静音防止音画错拍。
- **独立只读 WinLab USB 诊断探针（`TOOLS/z8_nf_probe.py`）**：
  - 源码位于 [`research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/tools/`](research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/tools/)；Windows 10/11 直接通过系统 WPD（`pip install comtypes`，**免换驱动**），macOS/Linux 通过 PyUSB（`pip install pyusb` + `libusb`，macOS 如遇占用先 `killall ptpcamerad`）：
    ```bash
    python z8_nf_probe.py info                                     # 握手查看 Build ID、EL1 寄存器与控制状态
    python z8_nf_probe.py selftest-ro                              # 验证固件硬拒绝内存写/AT/Shell/Linux桥/MMIO
    python z8_nf_probe.py snap --count 5 --interval 1.0 --out z8.json  # 抓取实时取景/XM6/实况/LUT/Flight 遥测
    ```
- **安全旁路与刷回官方原厂固件**：
  - **0 字节安全旁路**：拔卡开机、卡上无 `FENESTRA/` 目录，或在卡根目录 / `FENESTRA/` 放置空文件 **`SAFE.FLAG`** 即可完全休眠所有扩展（C64 回到原厂 9 槽，USB PTP 恢复 100% 原厂）。
  - **刷回官方原厂固件（如 `Z_8_0311.bin`）**：**刷机前务必先在相机「照片拍摄菜单 → 选择图像区域」改回 `FX`**（避免原厂固件不识别新增裁切比例而黑屏），随后将官方 `Z_8_0311.bin` 拷入卡根目录通过「固件版本 → 更新」直接回退即可（Z8 支持降级与同版本重刷）。

---

## 验证回执与注意事项总览

### `V71.7-r25` 无 Fenestra 纯净版（`Z_8_0410.bin` / `6bf348f2` / `0xd5be0a7a`）验证回执

| 验证套件 | 结果 | 核验内容 |
| :--- | :---: | :--- |
| **实体 Nikon Z8 真机实测** | **PASS（`physical_camera_verified = true`）** | 作者实体 Nikon Z8 刷入 `Z_8_0410.bin` 完成实机开机、菜单、实况、胶片模拟与日常实拍验证；修复基于实机 `C 4.08`/`C 4.09` WinLab USB 抓包与微秒级遥测闭环。 |
| **81.8 MB 静态硬审计** | **PASS** | `37/37` 原 Fenestra 钩子归位（30 原厂还原 + 2 PB + 2 Stage1 + 3 独立只读 USB PTP）；`0` Fenestra 签名、`0` `tlbi/at/ttbr/eret`、`0` FP、`0` 非核 SIMD、`0` Q-Spill、`0` Split LL/SC、`0` 可写段、`0` 缺字；3 路 99 MB 加密包回环校验通过。 |
| **CEVA-XM6 DSP 周期精确仿真** | **PASS（`72/72` + 15 融合）** | Fused Slice `15/15` + `dcli` Grain `25/25` + HDF `32/32`，`rcheck` 违规 `0`。 |
| **Host ASan + UBSan 套件** | **PASS（`98/98`）** | Layer0 `24/24`（含 Suite 24 持续半按 AF + `hold_60hz` + 0 次 8 ms 双切 + 静照 XM6 避让）+ LutCore `11/11` + XM6 Bridge `32/32` + Model 2A `16/16`（含 NCDT 预编与 `PAIRQ.BIN/.BAK`）+ `nf_ptp` `9/9` + PhotoMenu `6/6`。 |
| **ARM64 Unicorn 机器码测试** | **PASS（`31/31`）** | `test_nf_ptp_unicorn` `4/4`（含 6 项只读拒写安全边界）+ EVF 全链路 `27/27`。 |
| **全系统 `z8-qemu`（5 套回归 + 本地 E2E）** | **PASS（`0` panic）** | Suite 1 菜单/持久化/待机唤醒/安全旁路 `28/28`；Suite 2A 纯净卡现场开实况 `DCIM/100LIVE_` UUID 一致；Suite 2B 冷启胶片模拟+实况（`photos_completed=1`, `live_applied=479`）；Suite 3 原生 EX MCU EVF `9/9`；Suite 4 断电残留脏文件 + 损坏 `PAIRQ.BIN` 回退 `.BAK` 续传 `9/9`；本地单会话 Live → PLAY → REC 全链路 PASS（`z8_unk=0`, `z9_unk=0`, `panics=0`）。 |

> *附：Fenestra 5 插件版 **`V71.7-r17`（`9be010ef` / `0x03492697`）** 同样通过 CEVA-XM6 `57/57`、0-Q-Spill `1,549` 函数、Host ASan+UBSan `72/72`、ARM64 Unicorn `11/11` 与整机 QEMU `#19/#20/#21-r17` `72/72`（仍保持 `physical_camera_verified = false`）。*

### 已知限制与注意事项（触发条件与缓解措施）

| 场景 / 功能 | 触发条件 | 实际后果与缓解措施 |
| :--- | :--- | :--- |
| **3D LUT 导致取景与对焦帧数不稳定** | 开启 3D LUT（尤其叠加 EVF、持续 AF-C 或 HDF/颗粒/实况） | 3D LUT 阶段耗时高，易超过 60 Hz 预算导致帧数波动/掉帧。追求流畅体验请关闭 3D LUT 或关闭 `3D LUT 调色 → 实时取景预览`。 |
| **拍完实况立即操作（切模式 / 关机 / 拔卡）** | 快门后 `◎ LIVE` 仍在 1.5 s 后录或闪烁 `BUSY` 写 `.MOV` 期间 | 强行打断 Wave5 封装会丢弃本次 `.MOV`，极端情况可能卡死；请待 `◎ LIVE` 停止闪烁再操作（`r24`/`r25` 已把耗时压至 `~1.7–2.0 s`，且后台 JPG 拷图支持 `PAIRQ.BIN/.BAK` 断电续传）。 |
| **实况画质限制** | 仅设为纯 RAW（`.NEF`）或 `SDR/HLG HEIF`（`.HIF`）且无 `.JPG` | 实况配对需要 `.JPG`（单拍 JPEG 或 RAW+JPEG）；纯 `.HIF` / 纯 `.NEF` 不生成配对实况。 |
| **先开 3D LUT 再开 HDF 回退降速** | 先分配 LUT 预览池后再新开 HDF 且缓冲跨 512 MiB 边界 | XM6 自动安全回退至 ARM NEON 导致降速。在 `3D LUT 调色 → 重置预览缓冲` 或重启相机即可恢复。 |
| **缺少 `ZF_GRAIN.BIN` 或空卡无 `FENESTRA/`** | 未自备 `FENESTRA/ZF_GRAIN.BIN`，或换新卡未建 `FENESTRA/` | 缺 `ZF_GRAIN.BIN` 仅胶片颗粒不生效（HDF / 实况 / LUT / C64 / 竖屏 / S&Q 全部正常）；无 `FENESTRA/` 自动进入 0 字节安全旁路，可在机身菜单一键创建。 |
| **刷回原厂固件前未重置画幅** | 使用了 `4:3 / 2.39:1 / 65:24` 裁切后直接刷回官方 `C 3.11` / `C 3.12` | 原厂固件不识别新增画幅可能导致黑屏；**刷回原厂前务必先将「选择图像区域」改回 `FX`**。 |

---

## 开发者编译（Core SDK 与历史归档）

```bash
# 1. 编译独立 .wlm SDK 插件（无需原厂固件，仅用于 Fenestra 路线）
python host/build_sdk_module.py examples/hello/module.c --id hello --target z8-c311 --output-dir build/hello-z8

# 2. 编译 QEMU 专用 Z8 Core 仿真 MAIN（严禁刷机！输入 81,807,709 B 原厂 C3.11 MAIN）
python host/build_z8_core.py --firmware /path/to/z8-c311-main.bin --output-dir build/z8-core-local

# 3. 提交前开源清单自检（确保无专有固件/密钥/ZF_GRAIN.BIN 混入）
python -B verify_source.py
```

---

## 文档索引与许可协议

- **完整用户与全菜单详解手册**：**[详细使用教程与全菜单选项/文本详解（中文）](docs/features-and-usage.zh-CN.md)** · [Complete Feature & Menu Reference (EN)](docs/features-and-usage.md)
- **一键复制 AI 打包提示词**：**[docs/ai-build-prompt.md](docs/ai-build-prompt.md)**（支持 Claude Code / Codex / Cursor / Antigravity）
- **构建器与只读 USB 工具**：[离线构建器 `nfp-builder/`](research/z8-live/nfp-builder/README.md) · [Linux/WSL2 从零编译 `from-stock-v71r7/`](research/z8-live/from-stock-v71r7/README.md) · [只读 USB 探针说明](research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/tools/README-USB-PROBE.txt)
- **核心与 SDK 文档**：[快速上手](docs/getting-started.md) · [系统架构](docs/architecture.md) · [SDK API 手册](docs/api-reference.md) · [模块开发](docs/module-development.md) · [模块包格式](docs/module-format.md) · [USB/PTP 调试](docs/debugging.md) · [平台移植说明](docs/porting.md)
- **Z8 Live 历史研究归档**：[Live 源码目录导览](research/z8-live/README.md) · [从原厂固件重建 v36](research/z8-live/from-stock/README.md) · [V62 版本说明](research/z8-live/build-tools/livediag/feat-onemov/RELEASE-v62.md) · [核心移植记录](port-z8/PORT-STATUS.md)
- **配套整机模拟器**：[`YCX81/z8-qemu`](https://github.com/YCX81/z8-qemu)
- **许可证**：采用 [CC BY-NC-SA 4.0](LICENSE)，附带 [商业摄影例外许可](EXCEPTIONS.md) 与 [Z8 移植适用范围说明](LICENSE-Z8.md)——**允许使用本软件从事收费商业摄影、婚礼跟拍及影视制作**，但**禁止出售本软件/衍生模块或提供有偿代刷机服务**。第三方公开组件保留其各自原有开源许可。
