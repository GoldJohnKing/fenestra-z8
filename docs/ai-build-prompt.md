# AI 一键打包提示词（Copy-Paste AI Firmware Packaging Prompt）

[返回中文 README](../README.zh-CN.md) | [Back to English README](../README.md) · [详细功能与菜单手册 (中文)](features-and-usage.zh-CN.md) | [Detailed Reference (EN)](features-and-usage.md)

将下方提示词直接复制并粘贴到任意支持终端的 AI 编程助手（如 **Claude Code**、**Codex**、**Cursor**、**Antigravity**、**Windsurf** 等），即可自动完成环境检测、拉取 `YCX81/fenestra-z8`、核对你的官方原厂 `Z_8_0311.bin`、按你的选择离线构建并独立核验 Nikon Z8 固件（支持 **最新旗舰 `V71.7-r31` 无 Fenestra 纯净版 `live-filmsim-nofenestra`**、**Fenestra 5 插件版 `live-filmsim`** 及 **纯上游 NFP `v0.5.1`**），最后输出完整的存储卡部署、刷机与回退检查清单。

> [!IMPORTANT]
> **开始前请自行准备官方 Nikon Z8 `C 3.11` 原厂固件 `Z_8_0311.bin`**（`99,051,117` 字节，SHA-256 `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`）。本仓库不分发任何预编译固件二进制、Nikon 密钥或 `ZF_GRAIN.BIN`。
> 如需获取官方 `C 3.11` 归档，可参考 Wayback Machine 保存的 Nikon 原始链接（遵守尼康许可条款）：[`Z_8_0311.bin`（Wayback）](https://web.archive.org/web/20260921081340id_/https://download.nikonimglib.com/archive8/wP5Vr003qbpC07ibhJ666rmRfF47/Z_8_0311.bin)。

---

## 中文提示词（直接全文复制发送给 AI 助手）

```markdown
请作为我的 Nikon Z8 固件本地离线打包助手，严格按以下流程帮我在当前电脑上构建并独立核验自定义固件。全程仅在本地安全执行，不要替我连接相机或写入存储卡，也不要猜测任何校验值或路径。

### 第 1 步：检查本地环境与原厂输入文件
1. 检测当前操作系统（macOS / Linux / Windows PowerShell / Windows WSL2）、CPU 架构、Python 版本（需要 Python 3.10+）以及 `git` 是否可用。
2. 询问我（或在我已提供路径时直接核对）官方原厂 Nikon Z8 C 3.11 固件 `Z_8_0311.bin` 的本地路径。
   - 如果我还没有该文件，先告诉我可通过 Nikon 官方渠道或 Wayback 归档获取 `Z_8_0311.bin`，等我放好后再继续。
3. 计算并核对输入文件的字节数与 SHA-256，必须严格等于：
   - 字节数：`99051117`
   - SHA-256：`d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`
   - 不支持 C 3.12 或已打过补丁的 `.bin`；校验不符立即停止并说明原因。

### 第 2 步：拉取仓库并让我确认打包方案
1. 克隆仓库 `https://github.com/YCX81/fenestra-z8.git`（分支 `z8-c311`）到我指定或当前目录下的 `fenestra-z8/`，进入 `fenestra-z8/research/z8-live/nfp-builder/`。
2. 在构建前，用简明中文向我确认以下 3 项选择（提供默认值，我回复“按默认”即可继续）：
   - **版本变体**（注意前两项互斥，不可同时选择）：
     1. **`live-filmsim-nofenestra`（默认最新旗舰 · V71.7-r31 无 Fenestra 纯净 EL1 版，C 4.16）**：零 Fenestra / 零 `.wlm` / 零 `STARTUP-Z8.0`；原生「设定菜单第 0 项 → Z8 扩展设置」；含实况照片（主卡 `DCIM/100LIVE_` 苹果直扫 + `PAIRQ` 断电续传 + `12 Mbps` HEVC + AF-S `EV_C0` 门控）、三风格光学 HDF（标准/黑柔/白柔）与动态扭曲环面 Zf 颗粒（XM6 硬件加速）、3D LUT、C64、竖屏录像、全编码双管线原生 S&Q（视频拍摄菜单第 45 项 Page `0x551` + `g2` 第 94 项 + `g1` 视频 `i` 菜单第 39 项）、只读 USB 诊断，并自动包含重定位后的全部 4 组 NFP v0.5.1 功能（注：`r31` 当前为 `physical_camera_verified=false`，构建于已实机验证的 `r25`/`r29` 基线之上）。
     2. **`live-filmsim`（Fenestra 5 插件 SDK 版 · V71.7-r17，C 4.06）**：含 Fenestra 核心、插件管理与 5 款开源 `.wlm` 插件（需将导出的 `FENESTRA/` 一并拷入存储卡），自动包含全部 4 组 NFP v0.5.1 功能。
     3. **仅上游 NFP v0.5.1 功能组**（任意组合 `video-recording`、`log-colour`、`still-photo-tools`、`raw-precapture`）。
   - **目标版本号与 Tag**：
     - 选 `live-filmsim-nofenestra` 默认 `--version 04.16 --tag p0`（生成 `Z_8_0416.bin`）；
     - 选 `live-filmsim` 默认 `--version 04.06 --tag p0`（生成 `Z_8_0406.bin`）；
     - 选纯 NFP v0.5.1 默认 `--version 04.08 --tag p0`。
     - 也支持我自定义任意 `--version NN.NN --tag tD`（不可使用 `00.xx.t0` 上机）。
   - **构建形态**：
     - 默认直接用 Python CLI 构建固件 `.bin`；
     - 如果当前是 Apple 芯片 macOS 14+ 且我需要图形界面 App，再帮我用 `tools/build_release.py` + `macos/scripts/build_app.py` 编译 `Z8 Patch Builder.app` / `.dmg`（前提先确认本机已安装 Apple clang 21.0.0 与 Swift 6.3+）。

### 第 3 步：安装依赖、构建并独立核验
1. 在 `research/z8-live/nfp-builder/` 下创建 `.venv` 并安装 `requirements.txt`（不要污染系统全局 Python）。
2. 先执行输入自检：
   `python patch.py <path/to/Z_8_0311.bin> --check`
3. 使用一个全新的输出目录（例如 `build/z8-v71r31/`）执行 `patch.py` 构建：
   - 推荐纯净版示例：
     `python patch.py <path/to/Z_8_0311.bin> --features live-filmsim-nofenestra --version 04.16 --tag p0 --output build/z8-v71r31`
   - 若直接从 Git 源码编译纯 NFP v0.5.1 单元而缺少预编译单元，按 README 说明视需要传入 `--code-source source --compiler clang`（提示已核对编译器版本）。
4. **必须紧接着运行独立的 `verify.py` 完整校验**：
   `python verify.py <path/to/Z_8_0311.bin> <output_dir>/Z_8_<NNNN>.bin --features <chosen_features> --version <NN.NN> --tag <tD>`
5. 核对并向我汇报生成文件的精确路径、字节数与 SHA-256：
   - 若为 `live-filmsim-nofenestra` + `04.16.p0`，对照已知黄金校验值：
     Package SHA-256 = `f3805d446033e5410eb499588ac8458c433aa52f6d2c2101512173ede89ac3f5`（`99,051,117 B`）。
   - 若为 `live-filmsim` + `04.06.p0`，对照已知黄金校验值：
     Package SHA-256 = `e9f84e16b3778e806f2b8f6a376ad0e876cbfce5ca02565a58c6273ca426e27a`（`99,051,117 B`）。

### 第 4 步：输出存储卡部署、刷机与安全回退清单
全部核验 PASS 后，请按我选择的版本，为我打印一份清晰的可执行检查清单，必须包含：
1. **存储卡拷贝内容**：
   - 若为 **纯净版 `live-filmsim-nofenestra`**：仅需将 `Z_8_NNNN.bin` 拷入存储卡根目录，并在卡根目录建一个空的 `FENESTRA/` 文件夹即可（无需任何 `.wlm` 或 `STARTUP-Z8.0`；也可刷完后在机身「设定菜单 → Z8 扩展设置 → 在存储卡创建 FENESTRA 目录」一键创建）。
   - 若为 **Fenestra 5 插件版 `live-filmsim`**：需将 `Z_8_NNNN.bin` 与输出目录下的整个 `FENESTRA/`（含 `STARTUP-Z8.0` 与 5 个 `.wlm`）一并拷入存储卡根目录。
   - 提醒：若要使用尼康 Zf 银盐颗粒，需自行将合法提取的 `ZF_GRAIN.BIN`（`27,588 B`）放入卡上 `FENESTRA/`；三风格光学 HDF、实况照片、3D LUT、C64、竖屏录像与原生 S&Q 均**不依赖** `ZF_GRAIN.BIN`。
2. **刷机步骤**：满电状态 → 插入存储卡 → 机身「设定菜单 → 固件版本 → 更新」→ 完成后删除根目录 `Z_8_NNNN.bin`（保留 `FENESTRA/`）。
   - 若为纯净版 `C 4.16`：确认「设定菜单 → 固件版本」显示 `C 4.16`，「Z8 扩展设置 → 诊断与恢复默认」显示 `C 4.16 Pure EL1 +USB`，同时明确提醒 `r31` 当前为 `physical_camera_verified=false`。
3. **关键拍摄与性能注意事项**：
   - **开启 3D LUT 会导致取景与对焦帧数不稳定**，追求流畅取景/跟焦请关闭 3D LUT 或关闭「3D LUT → 实时取景预览」。
   - 实况照片画质必须选择 **`JPEG` 或 `RAW + JPEG`**，等待 `◎ LIVE` 亮白就绪再拍、保存完毕再操作。
4. **安全旁路与回退原厂清单**：
   - 纯净版应急安全旁路：拔卡、删除 `FENESTRA/` 或在卡根目录 / `FENESTRA/` 放置任意 `SAFE.FLAG` 文件开机即可 0 字节休眠。
   - **刷回官方原厂固件（如 `Z_8_0311.bin`）之前，务必先把照片「选择图像区域」改回 `FX`**（避免切回原厂时因新增裁切比例导致黑屏）。
```

---

## English Prompt (Copy & Paste Directly Into Your AI Coding Assistant)

```markdown
Act as my local offline Nikon Z8 firmware build & verification assistant. Follow the steps below strictly on my local machine. Do NOT attempt to connect to a camera or write to memory cards, and do NOT guess any file paths or SHA-256 hashes.

### Step 1: Inspect Environment & Verify Stock `Z_8_0311.bin`
1. Detect my OS (macOS / Linux / Windows PowerShell / Windows WSL2), CPU architecture, Python version (Python 3.10+ required), and `git`.
2. Ask me for the local path to my official unmodified Nikon Z8 `C 3.11` firmware file `Z_8_0311.bin` (or verify it immediately if I already provided it).
   - If I do not have it yet, explain that Nikon's original `Z_8_0311.bin` (under Nikon's license terms, also archived on Wayback Machine) is required, and pause until I provide it.
3. Verify the exact byte size and SHA-256 of `Z_8_0311.bin`:
   - Exact size: `99051117` bytes
   - Exact SHA-256: `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`
   - Reject C 3.12 or any already-patched `.bin` immediately and stop if the hash does not match.

### Step 2: Clone `YCX81/fenestra-z8` & Confirm My Build Choices
1. Clone `https://github.com/YCX81/fenestra-z8.git` (branch `z8-c311`) into `fenestra-z8/` and inspect `fenestra-z8/research/z8-live/nfp-builder/`.
2. Before building, ask me to confirm 3 choices (with clear defaults so I can just reply "use defaults"):
   - **Firmware Variant** (note: options 1 and 2 are mutually exclusive):
     1. **`live-filmsim-nofenestra` (Latest flagship default · `V71.7-r31` No-Fenestra Pure EL1, `C 4.16`)**: Zero Fenestra core / zero `.wlm` / zero `STARTUP-Z8.0`; native Setup Menu Row 0 `Z8 Extensions` (Page `0x5D5`); Live Photo (`DCIM/100LIVE_` Apple direct import + `PAIRQ.BIN/.BAK` power-loss resume + `12 Mbps` HEVC + AF-S `EV_C0` gate), 3-Style Optical HDF (Standard / Black Mist / White Mist) & dynamic twisted-torus Nikon Zf Grain (CEVA-XM6 DSP), 3D LUT, C64 slots, Portrait Video, full dual-pipeline Native S&Q (Video Shooting Menu Row 45 Page `0x551` + `g2` Row 94 + `g1` Video `i`-Menu Row 39), read-only WinLab USB PTP diagnostics, plus all 4 relocated NFP v0.5.1 groups included automatically (note: `r31` is currently `physical_camera_verified=false`, built on physically verified `r25`/`r29` baselines).
     2. **`live-filmsim` (Fenestra 5-Plugin SDK Edition · `V71.7-r17`, `C 4.06`)**: Includes Fenestra Core, Plugin Manager, and 5 open-source `.wlm` plugins (exports `FENESTRA/` alongside the `.bin`), plus all 4 relocated NFP v0.5.1 groups.
     3. **Upstream NFP v0.5.1 only**: Any non-empty combination of `video-recording`, `log-colour`, `still-photo-tools`, `raw-precapture`.
   - **Version & Tag (`--version NN.NN --tag tD`)**:
     - Default for `live-filmsim-nofenestra`: `--version 04.16 --tag p0` (`Z_8_0416.bin`).
     - Default for `live-filmsim`: `--version 04.06 --tag p0` (`Z_8_0406.bin`).
     - Default for NFP v0.5.1 only: `--version 04.08 --tag p0`.
     - Custom identities are supported (never flash `00.xx.t0` to a camera).
   - **Packaging Mode**:
     - Default: build the flashable `.bin` via Python CLI (`patch.py` + `verify.py`).
     - Optional (Apple Silicon macOS 14+ with Apple clang 21.0.0 & Swift 6.3+): also build the graphical `Z8 Patch Builder.app` / `.dmg` using `tools/build_release.py` and `macos/scripts/build_app.py`.

### Step 3: Set Up Venv, Build & Independently Verify
1. Create a local virtual environment `.venv` inside `research/z8-live/nfp-builder/` and install `requirements.txt`.
2. Run input check first:
   `python patch.py <path/to/Z_8_0311.bin> --check`
3. Build into a fresh non-existent output directory (e.g. `build/z8-v71r31/`):
   - Recommended Pure EL1 example:
     `python patch.py <path/to/Z_8_0311.bin> --features live-filmsim-nofenestra --version 04.16 --tag p0 --output build/z8-v71r31`
   - If building upstream NFP-only groups directly from a raw Git clone without prebuilt units, pass `--code-source source --compiler clang` per README instructions and verify compiler compatibility.
4. **Immediately run independent verification via `verify.py`**:
   `python verify.py <path/to/Z_8_0311.bin> <output_dir>/Z_8_<NNNN>.bin --features <chosen_features> --version <NN.NN> --tag <tD>`
5. Compute and report exact output file paths, sizes, and SHA-256 checksums:
   - For `live-filmsim-nofenestra` at `04.16.p0`, confirm exact match with golden SHA-256:
     `f3805d446033e5410eb499588ac8458c433aa52f6d2c2101512173ede89ac3f5` (`99,051,117` bytes).
   - For `live-filmsim` at `04.06.p0`, confirm exact match with golden SHA-256:
     `e9f84e16b3778e806f2b8f6a376ad0e876cbfce5ca02565a58c6273ca426e27a` (`99,051,117` bytes).

### Step 4: Print Memory-Card, Flashing & Safe Rollback Checklist
Once `verify.py` passes, print a concise, actionable checklist tailored to my selected variant:
1. **Memory Card Copy Instructions**:
   - **No-Fenestra Pure EL1 (`live-filmsim-nofenestra`)**: Copy `Z_8_NNNN.bin` to card root and create an empty `FENESTRA/` folder at card root (zero `.wlm` files and zero `STARTUP-Z8.0` needed; alternatively, after flashing, use `Setup Menu → Z8 Extensions → Create FENESTRA/ on Card`).
   - **Fenestra 5-Plugin (`live-filmsim`)**: Copy both `Z_8_NNNN.bin` and the entire exported `FENESTRA/` folder (`STARTUP-Z8.0` + 5 `.wlm` files) to card root.
   - Note on `ZF_GRAIN.BIN`: Only required if using Nikon Zf Film Grain (supply your own `27,588 B` `FENESTRA/ZF_GRAIN.BIN`). 3-Style Optical HDF, Live Photo, 3D LUT, C64, Portrait Video, and Native S&Q work without it.
2. **Flashing Steps**: Full battery → insert card → `Setup Menu → Firmware version → Update` → delete `Z_8_NNNN.bin` from card root afterward (keep `FENESTRA/`).
   - For Pure EL1 `C 4.16`: verify `Setup Menu → Firmware version` shows `C 4.16` and `Z8 Extensions → Diagnostics & Reset` shows `C 4.16 Pure EL1 +USB`, and clearly state `r31` is `physical_camera_verified=false`.
3. **Key Shooting & Frame-Rate Notes**:
   - **Enabling 3D LUT causes unstable viewfinder/AF frame rates**; disable 3D LUT (or disable `3D LUT Grading → Viewfinder Preview`) whenever smooth frame rate is a priority.
   - For Live Photo, set Image Quality to **`JPEG` or `RAW + JPEG`**, wait for steady white `◎ LIVE`, and wait for saving to complete before mode switch / playback / power-off.
4. **Safe Bypass & Stock Rollback Checklist**:
   - Pure EL1 instant Safe Bypass (0 B dormant): boot without a card, without `FENESTRA/`, or with an empty `SAFE.FLAG` at card root or `FENESTRA/SAFE.FLAG`.
   - **Before flashing back to official stock firmware (e.g. `Z_8_0311.bin`), ALWAYS reset Photo Shooting Menu → Image Area back to `FX`** to prevent a black screen caused by custom crop ratios.
```

---

## 进阶：Linux / WSL2 从零编译完整源码（From-Stock）提示词补充

如果你不仅想通过 `nfp-builder` 离线增量打包，而是想在 **Linux / Windows WSL2** 上直接从开源 C/汇编源码编译出 `V71.7-r31` 无 Fenestra 纯净版（零预编译增量补丁），可在发送上述提示词时额外附带一句：

> **中文补充**：「请改用 `research/z8-live/from-stock-v71r7/build.py --variant nofenestra` 搭配 `YCX81/z8-qemu` 从开源源码从零完整编译 `V71.7-r31`（先检查 `clang-21` / `ld.lld` / `fonttools` 与 CJK 字体路径）。」
>
> **English add-on**: "Instead of `nfp-builder`, compile `V71.7-r31` completely from open-source C/ASM via `research/z8-live/from-stock-v71r7/build.py --variant nofenestra` alongside `YCX81/z8-qemu` (first verify `clang-21`, `ld.lld`, `fonttools`, and CJK font paths)."
