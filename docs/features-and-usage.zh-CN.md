# Fenestra for Nikon Z8 (`C3.11`) 完整使用教程与全菜单选项/文本含义详解

[English](features-and-usage.md) | **简体中文** | [返回 README](../README.zh-CN.md) · [AI 一键打包提示词](ai-build-prompt.md)

本手册是 **Nikon Z8（原厂固件 C3.11，仓库分支 `z8-c311`）** 的权威用户参考，涵盖全部两个发行路线：

- **[Part A：`V71.7-r31` 无 Fenestra 纯净 EL1 版（`Z_8_0416.bin` / `C 4.16`，最新旗舰）](#part-av717-r31-pure-el1无-fenestra完整使用教程与全菜单选项文本含义详解)** — 逐行拆解 `设定菜单第 0 项 → Z8 扩展设置（Page 0x5D5）` 全部 7 个子页、安全旁路、照片菜单第 47 项 `选择 LUT（Page 0x5D6）`、**`r31` 原生尼康 S&Q 入口（视频拍摄菜单第 45 项 Page `0x551`、`g2` 第 94 项、`g1` 视频 `i` 菜单第 39 项）**、所有 HUD 指示符、每一个状态码与诊断文本字段、帧数矩阵及只读 WinLab USB 探针。
- **[Part B：Fenestra 5 插件 SDK 版（`V71.7-r17` / `Z_8_0406.bin` / `C 4.06`）完整参考](#part-bfenestra-5-插件-sdk-版v717-r17完整参考)** — 保留纯净 7 行 `Fenestra` 主菜单、`插件管理` 与 5 款开源 `.wlm` 插件完整菜单表、升级说明、故障排查及 Core SDK 开发者命令。

---

# Part A：`V71.7-r31` Pure EL1（无 Fenestra）完整使用教程与全菜单选项/文本含义详解

## A.1 版本标识、`r18`–`r31` 核心进化与帧数表现

### A.1.1 固件标识（`V71.7-r31`）

| 项目 | 精确值 |
| :--- | :--- |
| **发布名称** | **`Z8-v71r7r31-NoFenestra-WinLab-34ab1a4d`**（`V71.7-r31`） |
| **基准原厂固件** | Nikon Z8 **`C 3.11`**（`Z_8_0311.bin`，`99,051,117 B`，SHA-256 `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`） |
| **升级包文件名与大小** | **`Z_8_0416.bin`**（`99,051,117 B`） |
| **Package SHA-256（`04.16.p0`）** | `f3805d446033e5410eb499588ac8458c433aa52f6d2c2101512173ede89ac3f5` |
| **MAIN（`eg2070`）SHA-256** | `34ab1a4d092601ce8db1abd3220200e6d7bb481e1d6a32c2dc63c28869e31609`（`81,807,709 B`） |
| **机身显示版本 / 内部标识** | **`C 4.16`**（`04.16.p0` / `eg2070_0416p0.bi`） |
| **Build ID** | **`0xb99c5ff2`**（位于 `0x401FE060`） |
| **实体相机验证状态** | **`physical_camera_verified = false`** *（待最终 Z8 刷机签收；直接构建于已通过实体 Z8 真机验证的 `V71.7-r25` `C 4.10` 与 `V71.7-r29` `C 4.14` 基线之上）* |
| **Fenestra / `.wlm` 依赖** | **零 Fenestra Core、零 `.wlm`、零 `STARTUP-Z8.0`、零 `BOOT-Z8.FLAG`** |
| **内置上游 NFP `v0.5.1`** | 完整内置重定位后的全部 4 组 NFP `v0.5.1`（`video-recording`、`log-colour`、`still-photo-tools`、`raw-precapture`） |

### A.1.2 `r18`–`r31` 关键升级脉络

1. **零 Fenestra 纯净 EL1 架构（`r18`–`r22`）**：移除 Fenestra Core 与 EL0 插件加载器，释放 200 KiB 静态 RX 空间（`0x401B0000..0x401E2000`）承载原生 **Setup Menu 第 0 项 `Z8 扩展设置`（Page `0x5D5`）**；恢复 30 处原厂钩子；原生 `FX_SCENE_KEEP` 完整恢复 LCD/EVF 与回放页 `◎ LIVE` 徽标；支持原生 DCF 过滤（`0x4086bd9c`）与默认主卡 `DCIM/100LIVE_` 苹果直扫。
2. **独立纯 EL1 只读 WinLab USB PTP 诊断（`r23`）**：仅挂载 3 处只读 PTP 钩子（`0x407dea74` / `0x407dd4a0` / `0x40356a74`），固件端硬拒绝所有内存写入、AT 翻译、Shell、Linux 桥及 MMIO 访问；Windows 10/11 原生 WPD 免换驱动，安全旁路模式下自动 0 字节休眠。
3. **EVF 120 Hz/60 Hz 掉帧根治 + 实况极速停转与断电续传（`r24`）**：新增 120 Hz ISP 滞回检测（`evf_src_is_120hz`）、关闭 42 ms `hold_3t`、1 帧/VSync 节拍；后录预编 4 张 `udta/NCDT` 预览 JPEG；25 MB 苹果配对 `.JPG` 拷图交由 `LIVE_PAIR_Q` + **`LIVEDATA/PAIRQ.BIN/.BAK`** 后台断电续传，实况停转从 **`~4.0 s` 压至 `~1.7–2.0 s`**。
4. **AF-C EVF 优化与初代 S&Q（`r25`，真机已验证 `C 4.10`）**：新增 `hold_60hz`、2-Bank 异步 XM6 重叠、16 行细粒度 SMP 条带、`filmsim_runtime_xm6_still_in_flight()`、无锁 `.MOV` 写盘与初代 12 档 S&Q。
5. **动态扭曲环面 Zf 颗粒与 `12 Mbps` 实况短片（`r26`）**：升级尼康 Zf 银盐颗粒至动态扭曲环面相位（`69/69` XM6 `dcli.exe` 0-diff）、解锁实况中/大颗粒尺寸（`3/5/9`）、提升实况 HEVC 码率至 `12 Mbps`。
6. **三风格光学柔焦 HDF（`r27`）**：在 CEVA-XM6 Core 0 Slot 41 与 ARM NEON 同步新增 **`标准` / `黑柔 (通透)` / `白柔 (柔雾)`** 三种光学高光扩散风格。
7. **真机 USB 实拍取证根修与 AF-S `EV_C0` 门控（`r28`–`r29`，真机已验证 `C 4.14`）**：修复 AF-C 100% 快门音与实况配对、`START+1` 抢占、连拍 3D LUT 零闪烁、EVF 30 fps 礼让、16 fps 顺滑 `◎ LIVE` 动画、`cl==0` 500 ms 票据兜底，以及 **AF-S 未合焦白框拦拍 `EV_C0` 真实曝光门控**（500 ms 内无真实曝光静默丢弃，彻底消除误转圈）。
8. **全编码双管线 S&Q（`r30`，`C 4.15`）**：同时打通 **Pipeline B（Apple ProRes 422 HQ / ProRes RAW HQ / N-RAW + Pipe B 自动静音 + 双流锁步抽帧 `isp_seen_b` + 录影方向锁）** 与 **Pipeline A（H.265 / H.264 / Proxy MP4）**，新增双 VPS+SPS VUI 帧率改写（`0x402F72F8`）与尼康 `NCTG` Tag `0x0016` 播放帧率覆写（`0x406D2900`）。
9. **原厂级尼康 S&Q 菜单与交互集成（`r31`，`C 4.16`）**：新增 **视频拍摄菜单第 45 项 → Page `0x551`**、**`g2` 自定义控制第 94 项**（A–D 4 组 16 键按住+指令拨盘与 `f6` 锁定 + 黄色 `[S&Q]` 按住胶囊/常态白色 HUD 徽标）、**`g1` 视频 `i` 菜单第 39 项**（原生 `0x810C` 胶片图标 + 拨盘实时调档，严格与拍照 `f1` 隔离），并修正诊断页标签为 `C 4.16 Pure EL1 +USB`。

### A.1.3 帧数与性能表现提醒（开启 3D LUT 必读）

> [!WARNING]
> **开启 3D LUT 会导致取景与对焦帧数不稳定！**
> 实体 Z8 WinLab USB 遥测（`r11_evf_fast` 112 帧 + `C 4.09` 20.2 秒 81 帧高频抓包）：3D LUT 阶段本身需 `~5.71 ms` 中位耗时（AF-C 竞争时可达 `~11.73 ms`），叠加 XM6（`~8.43 ms`）+ 拷贝（`~2.55 ms`）后在 EVF（`1280×852`）静止时即达 `16.59 ms`（60 Hz 悬崖线），持续 AF-C 飙升至 `22.5–24.0 ms`。即使 `C 4.10` 已加入异步 XM6 重叠与 `hold_60hz`，**开启 3D LUT 在 EVF / AF-C 下仍会出现帧数波动**。追求流畅取景请关闭 3D LUT，或仅关闭 `3D LUT 调色 → 实时取景预览`。

| 组合模式（是否开启 3D LUT） | LCD（`1024×682`） | EVF（`1280×852`） | 实测依据与建议 |
| :--- | :--- | :--- | :--- |
| **HDF / 胶片颗粒 / HDF + 颗粒**（关 3D LUT，关实况） | **稳约 60 fps** | **稳约 60 fps** | 实机 `C 4.08` XM6 均值 `8.43 ms` + 拷贝 `~2.55 ms` ≈ `~11 ms`（远小于 `16.67 ms`）；日常最稳。 |
| **HDF + 胶片颗粒 + 实况照片**（关 3D LUT） | **顺滑（最高 ~60 fps）** | **正常顺滑（最高 ~60 fps），重 AF-C/静照平滑节拍保持** | 反向单通道 `Layer 0 → Live` 省去重复 XM6；实况 `.MOV` 稳录 `29.97 fps`，`LIVE_BUSY` `~1.7–2.0 s`。 |
| **开启 3D LUT**（单独或任意叠加） | 静止较顺，AF-C/摇镜易波动 | **帧数不稳定（60↔30 fps 抖动/掉帧）** | 实机 `r11`/`C 4.09` 总耗时越过 `16.67 ms` 阈值（AF-C `22.5–24.0 ms`）。建议关闭 LUT 或其取景预览。 |

---

## A.2 存储卡文件结构、持久化机制与安全旁路规则

纯净版不依赖任何 `.wlm` 或 `STARTUP-Z8.0`。所有设置变更在 GUI 线程**零写卡**（即时生效于 EL1 DRAM），随后由 CPU2 prio-30 后台线程（`ext_cfg.c`）采用 **双槽交替 + IEEE 802.3 CRC32** 原子落盘到活动存储卡的 `FENESTRA/` 目录：

| 卡上相对路径 | 格式 / 体积 | 维护方式 | 详细说明 |
| :--- | :--- | :--- | :--- |
| `Z_8_0416.bin` | 加密升级容器（`99,051,117 B`） | 仅升级期放置 | 升级完成后**立即删除**。 |
| `FENESTRA/` | 空目录即可激活 | 用户建或机内一键创建 | 开机最多等待 `3.0 s` 待所有已插卡挂载完毕；检测到任一卡含 `FENESTRA/` 即进入纯净激活态，否则进入 0 字节安全旁路。 |
| `FENESTRA/ZF_GRAIN.BIN` | `27,588 B`（`ZFG1`+CRC32） | 用户自备（可选） | **仅启用尼康 Zf 胶片颗粒时需要**；不放此文件时 HDF、实况、3D LUT、C64、竖屏、S&Q 全部正常工作。 |
| `FENESTRA/LUTS/<分类>/*.cube` | 单文件 `<= 2 MiB` | 用户自备（可选） | 3D/1D `.cube` 文件（仅 ASCII 文件名，支持 1 级目录）；放于 `FENESTRA/*.cube` 则显示在「根目录 LUT」。 |
| `FENESTRA/live-z8.0`, `live-z8.1` | `64 B`（`FLP1`+CRC32） | 机内双槽自动维护 | 实况开关、快门静音、回放按键、实况存储位置（`100LIVE_` / `LIVE\`）。 |
| `FENESTRA/FLMSIM0.CFG`, `FLMSIM1.CFG` | `64 B`（`ZFS1`+CRC32） | 机内双槽自动维护 | 胶片颗粒、强度、尺寸、锐度、HDF 强度、三风格 HDF（标准/黑柔/白柔）、应用模式、实况联动、取景预览、XM6 模式。 |
| `FENESTRA/FLMREC0.CFG`, `FLMREC1.CFG` | 95 槽（`ZFR1`+CRC32） | 可选复用 | `应用模式 = 按预设自动` 时读取的 95 槽 NP3 绑定表（兼容从 Fenestra 版继承的配方）。 |
| `FENESTRA/FXLUT0.CFG`, `FXLUT1.CFG` | `32 B`（`ZLT1`+CRC32） | 机内双槽自动维护 | 3D LUT 总开关、取景预览、照片直出、实况视频四项开关。 |
| `FENESTRA/FXPHOTO0.CFG`, `FXPHOTO1.CFG` | `96 B`（`FXPHOTO`+CRC32） | 机内双槽自动维护 | 照片菜单第 47 项当前选中的 `.cube` 相对路径。 |
| `FENESTRA/SLTCARD0.CFG`, `SLTCARD1.CFG` | `32 B`（`SCD1`+CRC32） | 机内双槽自动维护 | C64 首选存储卡（`自动` / `CFx (A)` / `SD (B)`）。 |
| `FENESTRA/SCSEL0.CFG`, `SCSEL1.CFG` | `32 B`（`SCS1`+CRC32） | 机内双槽自动维护 | C64 当前照片/视频扩展槽位选择与安全停机代理值。 |
| `FENESTRA/SC<08x>.REC` | 原子化代数存档 | 机内自动/手动同步 | C10–C64 照片与视频自定义优化校准记录（修改后空闲 5 s 自动提交，或点击「立即同步到存储卡」）。 |
| `FENESTRA/PORTRAIT0.CFG`, `PORTRAIT1.CFG` | `32 B`（`ZPT1`+CRC32） | 机内双槽自动维护 | 竖屏录像跨重启持久化配置（默认关闭）。 |
| `FENESTRA/SQ0.CFG`, `SQ1.CFG` | `32 B`（`ZSQ1`+CRC32） | 机内双槽自动维护 | S&Q 总开关、模式、录影自动静音、`g2` 按组（A–D）按键掩码与 `g1` 视频 `i` 菜单格位掩码。 |
| `SAFE.FLAG` 或 `FENESTRA/SAFE.FLAG` | 任意大小（空文件即可） | 用户应急放置 | **无条件最高优先级安全旁路**：A 卡或 B 卡根目录或 `FENESTRA/` 下存在 `SAFE.FLAG` 即强制 0 字节休眠（包括 C64 退回 9 槽、USB PTP 退回原厂）。 |
| `DCIM/100LIVE_/DSC_xxxx.{JPG,MOV}` | 苹果 Live Photo 配对 | 机内写入（默认模式） | 同名 `.JPG` + `.MOV` 携带相同 Apple Content Identifier UUID，连接 iPhone/iPad/Mac 直接识别为实况照片；机内回放由 DCF 过滤自动隐藏避免重复显示。 |
| `LIVE/100NCZ_8/DSC_xxxx.MOV` | 经典实况目录 | 机内写入（兼容模式） | 仅当 `实况存储位置 = 兼容 LIVE\` 时使用。 |
| `LIVEDATA/100NCZ_8/DSC_xxxx.{MAN,LVP}` | 机内配对清单 | 机内自动维护 | 供机内回放识别 `◎ LIVE` 徽标与 `REC` 键播放原厂视频桥。 |
| `LIVEDATA/PAIRQ.BIN`, `PAIRQ.BAK` | 双缓冲 CRC32 账本 | 临时自动创建/清零 | 后台静默拷图至 `DCIM/100LIVE_` 的断电续传队列；全部拷完后自动删除。 |
| `LIVEDATA/LIVELOG.BIN` | 二进制环形日志（`LLG2`） | 按需导出 | 点击「实况照片 → 导出实况诊断日志」时写入活动卡 `LIVEDATA/LIVELOG.BIN`。 |

---

## A.3 入口菜单、标题栏状态徽标与根目录详解（Page `0x5D5`）

| 设定菜单第 0 项 | `Z8 扩展设置` 根目录 | 安全旁路（无卡） | 安全旁路（`SAFE.FLAG`） |
| :---: | :---: | :---: | :---: |
| ![设定菜单第 0 项](images/v717r25-setup-menu-zh.png) | ![扩展设置根目录](images/v717r25-ext-root-zh.png) | ![安全旁路无卡](images/v717r25-safe-bypass-nocard-zh.png) | ![安全旁路 SAFE](images/v717r25-safe-bypass-flag-zh.png) |

### A.3.1 入口菜单（原厂设定菜单 Page `0x297` 第 0 行）

- **菜单标题**：`Z8 扩展设置`（简体中文）/ `Z8 擴展設定`（繁體中文）/ `Z8 Extensions`（EN）/ `Z8 拡張設定`（JA），位于「格式化存储卡」正上方。
- **底部帮助提示**：`设置实况照片、胶片模拟、3D LUT、C64 滤镜槽与竖屏录像。`（`Configure Live Photo, Film Sim, 3D LUT, C64 and Portrait Video.`）

### A.3.2 标题栏右侧状态文本含义（4 种状态）

| 简体中文 | 繁體中文 | English | 日本語 | 精确含义 |
| :--- | :--- | :--- | :--- | :--- |
| **`纯净模式 (A卡)`** | `純淨模式 (A卡)` | `Pure EL1 (A:)` | `EL1 (A)` | 全部纯净 EL1 扩展已激活，当前配置与 C64/LUT 均绑定到 **A 卡（CFexpress Type B）** 的 `A:\FENESTRA\`。 |
| **`纯净模式 (B卡)`** | `純淨模式 (B卡)` | `Pure EL1 (B:)` | `EL1 (B)` | 全部纯净 EL1 扩展已激活，当前配置与 C64/LUT 均绑定到 **B 卡（SD）** 的 `B:\FENESTRA\`。 |
| **`安全旁路 (无卡)`** | `安全旁路 (無卡)` | `Safe (No Card)` | `セーフ (未検出)` | 未插卡或已插存储卡中均未发现 `FENESTRA/` 目录。所有扩展 **0 字节休眠**，C64 保持原厂 9 槽，USB PTP 保持 100% 原厂。 |
| **`安全旁路 (SAFE)`** | `安全旁路 (SAFE)` | `Safe (SAFE.FLAG)` | `セーフ (SAFE)` | 在 A 卡或 B 卡根目录或 `FENESTRA/` 下检测到 **`SAFE.FLAG`**。触发物理应急安全旁路，所有扩展强制 **0 字节休眠**。 |

### A.3.3 根目录 8 行（正常模式）与 4 行（安全旁路模式）

**正常模式（8 行）**：

| 行号 | 简体中文 | 繁體中文 | English | 日本語 | 右侧动态显示值 | 按 `OK` / 右键行为 |
| :-: | :--- | :--- | :--- | :--- | :--- | :--- |
| 0 | `实况照片` | `實況照片` | `Live Photo` | `ライブフォト` | `开启` / `关闭` | 进入 [子页 1：实况照片](#a4-子页-1实况照片live-photo全选项与状态码详解) |
| 1 | `胶片模拟 / HDF` | `膠片模擬 / HDF` | `Film Sim / HDF` | `フィルム / HDF` | `开启` / `关闭` *(颗粒>0 或 HDF>0 时显示开启)* | 进入 [子页 2：胶片模拟 / HDF](#a5-子页-2胶片模拟--hdffilm-sim--hdf全选项详解) |
| 2 | `3D LUT 调色` | `3D LUT 調色` | `3D LUT Grading` | `3D LUT 調整` | `开启` / `关闭` *(反映 `master_on`)* | 进入 [子页 3：3D LUT 调色](#a6-子页-33d-lut-调色3d-lut-grading与照片菜单第-47-项详解) |
| 3 | `C64 滤镜槽` | `C64 濾鏡槽` | `C64 Slots` | `C64 枠` | `<9\|32\|64> (A:\|B:)` *(例：`64 (A:)`)* | 进入 [子页 4：C64 滤镜槽](#a7-子页-4c64-滤镜槽c64-slots全选项详解) |
| 4 | `竖屏录像` | `直拍錄影` | `Portrait Video` | `縦動画モード` | `开启` / `关闭` | **就地直接开关**（即时生效并保存至 `PORTRAIT0/1.CFG`，见 [A.8](#a8-根目录第-5-行竖屏录像portrait-video)） |
| 5 | `慢与快动作 (S&Q)` | `慢與快動作 (S&Q)` | `Slow & Quick (S&Q)` | `スロー&クイック (S&Q)` | `关闭` / `慢 24p..60p` / `快 2x..30x` | 进入 [子页 6：慢与快动作 (S&Q)](#a9-子页-6慢与快动作-sqslow--quick-sq全选项详解) |
| 6 | `诊断与恢复默认` | `系統與恢復預設` | `Diagnostics & Reset` | `情報と初期化` | — | 进入 [子页 7：诊断与恢复默认](#a10-子页-7诊断与恢复默认diagnostics--reset全字段详解) |
| 7 | `返回` | `返回` | `Back` | `戻る` | — | 返回原厂设定菜单 |

**安全旁路模式（4 行）**：

| 行号 | 简体中文 | 繁體中文 | English | 日本語 | 说明与操作 |
| :-: | :--- | :--- | :--- | :--- | :--- |
| 0 | `扩展已休眠 (0 占用)` | `擴展已休眠 (0 佔用)` | `Extensions dormant (0 B)` | `全拡張は停止中 (0 B)` | 只读状态提示：所有扩展未分配内存池，机身与原厂完全一致。 |
| 1（无卡/无目录） | `在存储卡创建 FENESTRA 目录` | `在記憶卡建立 FENESTRA 目錄` | `Create FENESTRA/ on Card` | `カードに FENESTRA 作成` | 按 `OK` 自动在 A 卡（或回退 B 卡）创建 `FENESTRA/` 并立即重新探测激活，**无需电脑**。 |
| 1（SAFE.FLAG） | `删除卡上 SAFE.FLAG 后重启` | `刪除卡上 SAFE.FLAG 後重啟` | `Delete SAFE.FLAG & restart` | `SAFE.FLAG 削除後に再起動` | 只读操作提示：请用电脑/读卡器删除存储卡上的 `SAFE.FLAG` 后重新开关机即可恢复。 |
| 2 | `诊断与恢复默认` | `系統與恢復預設` | `Diagnostics & Reset` | `情報と初期化` | 可只读查看诊断信息（旁路模式下禁用「恢复全部默认设置」）。 |
| 3 | `返回` | `返回` | `Back` | `戻る` | 返回原厂设定菜单。 |

---

## A.4 子页 1：`实况照片`（`Live Photo`）全选项与状态码详解

| `实况照片` 子页 | 实时取景 `◎ LIVE` 亮白就绪 | 回放页 `◎ LIVE` 徽标 | 按 `REC` 键回放桥接 |
| :---: | :---: | :---: | :---: |
| ![实况照片子页](images/v717r25-ext-livephoto-zh.png) | ![取景 LIVE 就绪](images/v717r25-liveview-ready.png) | ![回放 LIVE 徽标](images/v717r25-playback-live-badge.png) | ![REC 键回放桥](images/v717r25-playback-rec-bridge.png) |

### A.4.1 逐行菜单项与默认值（7 行，双槽持久化至 `live-z8.0` / `live-z8.1`）

| 行号 | 简体中文 | 繁體中文 | English | 日本語 | 可选值 | 默认值 | 功能与行为详解 |
| :-: | :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| 0 | `< 返回上一级` | `< 返回上一層` | `< Back` | `< 戻る` | 操作 | — | 返回 `Z8 扩展设置` 根目录（按方向左键或触控返回亦可）。 |
| 1 | `实况开关` | `實況開關` | `Live Capture` | `ライブ撮影` | `关闭` / `开启` | **`关闭`** | 实况照片总开关（`1280×852` HEVC + 48 kHz 24-bit 立体声，前录 ~1.5 s + 后录 ~1.5 s）。**拍摄画质须设为 `JPEG` 或 `RAW + JPEG`**。 |
| 2 | `快门静音` | `快門靜音` | `Shutter Mute` | `シャッター静音` | `关闭` / `开启` | **`关闭`** | **注意词义**：`关闭`（默认）= 保留正常快门声；设为 **`开启`** = 在拍照模式开启实况期间抑制电子快门提示音，防止快门“咔嚓”声被录进实况音频（原厂机身静音模式始终具有更高优先级）。*(对比：旧版 Fenestra `livephoto.wlm` 中该项叫「快门声音」，逻辑相反。)* |
| 3 | `回放按键` | `重播按鍵` | `Playback Key` | `再生ボタン` | `REC` / `关闭` | **`REC`** | 在单张照片回放看到左上角 `◎ LIVE` 时，按下机身录像 **`REC` 键** 直接调用尼康原厂有声视频播放器（Page `0x56c`）播放实况短片，播完自动退回原照片。 |
| 4 | `实况存储位置` | `實況儲存位置` | `Live Folder` | `保存先フォルダ` | `主卡 100LIVE_` / `兼容 LIVE\` | **`主卡 100LIVE_`** | **`主卡 100LIVE_`（推荐默认）**：将 `.MOV` 写入 `DCIM/100LIVE_/`，由 `LIVE_PAIR_Q` 后台静默拷贝同名 `.JPG` 并注入一致的 Apple Content Identifier UUID；连接 iPhone / iPad / Mac「照片」App 直接扫描导入即为 **Apple 原生实况照片**，同时机身 DCF 过滤自动隐藏 `100LIVE_` 避免机内回放重复。<br>**`兼容 LIVE\`**：沿用旧版路径写入 `LIVE/<目录>/DSC_xxxx.MOV`（不生成 `DCIM/100LIVE_` 副拷贝）。 |
| 5 | `导出实况诊断日志` | `匯出實況記錄檔` | `Export Live Log` | `ログを出力` | 操作 | — | 触发 `LP_OP_FLUSH_LOG`，将内存诊断环形缓冲导出为活动卡 **`LIVEDATA/LIVELOG.BIN`**（供排查异常）。 |
| 6 | `统计` | `統計` | `Stats` | `回数` | 只读实时遥测 | — | 格式：`<阶段> TX <成功> [E<错误>] ENC <编码帧> PB <回放>`（完整解码见下表）。 |

### A.4.2 `统计` 行每一个文本字段与阶段码解码

示例：`统计: RDY TX 12 ENC 3480 PB 3` 或 `统计: BSY TX 12 E1 ENC 3510 PB 3`

| 字段 / 代码 | 对应源码常量 | 精确含义 |
| :--- | :--- | :--- |
| **`OFF`** | `LP_UI_OFF (0)` | 实况已关闭或未激活。 |
| **`PRP`** | `LP_UI_PREPARING (1)` | 正在启动 Wave5 或前录环形缓冲蓄帧中（取景器 12 格 `◎ LIVE` 圆环 `1/12`–`11/12` 逐格点亮，约需 `1.5 s`）。 |
| **`WRM`** | `LP_UI_SHORT_CLIP (2)` | 短预热片段态（缓冲已启动但尚未满 1.5 s 完整前录，按快门可拍出较短片段）。 |
| **`RDY`** | `LP_UI_READY (3)` | **就绪**（取景器 `◎ LIVE` 12/12 亮白常亮，`display_status = 0xC03`），可随时按快门拍出完整 3 秒实况。 |
| **`BSY`** | `LP_UI_BUSY (4)` | **正在后录 / 封装保存**（`0xC07`）：正在采集快门后 1.5 s 并写入 `.MOV + .MAN`（`r24`/`r25` 约需 `1.7–2.0 s`）；请勿在此时强行关机或拔卡。 |
| **`ERR`** | `LP_UI_UNAVAILABLE (5)` | 实况暂不可用（如资源不足、异常模式或运行错误）。 |
| **`CRD`** | `LP_UI_CARD_ERR (6)` | 存储卡读写或关闭错误（请检查卡剩余空间或卡片健康状况）。 |
| **`TX <n>`** | `live_tx` | 本次开机以来**成功完成**的实况照片封装张数。 |
| **`E<n>`** | `live_tx_err` | *(仅当 > 0 时显示)* 实况事务失败次数（例如拍摄了纯 `.NEF` / 纯 `.HIF` 导致配对中止或卡写入失败）。 |
| **`ENC <n>`** | `live_encoded` | 本次会话中 Wave5 硬件编码器累计编码的 HEVC 实况视频总帧数。 |
| **`PB <n>`** | `live_pb_frames` | 本次会话中实况回放桥触发与播放帧计数（`pb->nb_starts + pb->frames`）。 |

### A.4.3 Live View `◎ LIVE` 徽标与 `PAIRQ.BIN/.BAK` 断电续传说明

- **12 格圆环进度与 AF-S `EV_C0` 真实曝光门控（`r29+`）**：取景画面左上角（LCD 与 EVF 均支持）显示 `◎ LIVE`——灰色/半亮且外圈 12 格顺时针点亮表示正在前录预热（`PRP`）；12 格满格变为**亮白色黑描边**表示就绪（`RDY`）；按快门确认曝光后进入 16 fps 顺滑加载动画（`BSY`）。在 AF-S（`a2: 对焦优先`）白框未合焦被原厂拦拍时，`◎ LIVE` 会等待传感器 `EV_C0` 确认真实曝光才转圈，500 ms 内无曝光静默丢弃，彻底消除误转圈。
- **后台静默拷图与 `LIVEDATA/PAIRQ.BIN/.BAK` 断电续传**：在默认 `主卡 100LIVE_` 模式下，按快门后 `.MOV + .MAN`（`r26+` 升级为 `12 Mbps` HEVC）率先完成，25 MB 的配对 `.JPG` 拷贝交由 `LIVE_PAIR_Q` 后台队列静默完成，不阻塞 `LIVE_BUSY`。若在后台拷图期间突然关机、拔电池、进回放或连拍，系统会立即安全中止半截拷贝并在 `LIVEDATA/PAIRQ.BIN`（及备份 `PAIRQ.BAK`）保留 CRC32 账本；下次开机稳定空闲 `2.5 s` 后（即使实况已关闭、绝不占用 Class `0x24` 内存），自动清理断电残留残缺文件并完整补拷、自动销账。

---

## A.5 子页 2：`胶片模拟 / HDF`（`Film Sim / HDF`）全选项详解

| `胶片模拟 / HDF` 子页 | 光学 HDF：`标准` | 光学 HDF：`黑柔 (通透)` | 光学 HDF：`白柔 (柔雾)` |
| :---: | :---: | :---: | :---: |
| ![胶片模拟 / HDF 子页](images/v717r25-ext-filmsim-zh.png) | ![HDF 标准](images/v717r30-hdf-standard.png) | ![HDF 黑柔](images/v717r30-hdf-blackmist.png) | ![HDF 白柔](images/v717r30-hdf-whitemist.png) |

> **严格光学管线顺序**：`14-bit .NEF RAW` 严格 `0-diff` 原样写入；JPEG / 取景 / 实况依次经过 **`Stage 0: 3D LUT`** → **`Stage 1: 三风格光学柔焦 HDF（线性光多尺度高光扩散）`** → **`Stage 2: 动态扭曲环面尼康 Zf 18 档银盐颗粒`**（在最顶层叠加）。

### A.5.1 逐行菜单项与默认值（12 行，双槽持久化至 `FLMSIM0.CFG` / `FLMSIM1.CFG`）

| 行号 | 简体中文 | 繁體中文 | English | 日本語 | 可选值 | 默认值 | 功能与行为详解 |
| :-: | :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| 0 | `< 返回上一级` | `< 返回上一層` | `< Back` | `< 戻る` | 操作 | — | 返回根目录。 |
| 1 | `胶片颗粒` | `膠片顆粒` | `Film Grain` | `グレイン効果` | `关闭` / `Zf 颗粒` | **`关闭`** | 动态扭曲环面尼康 Zf C3.01 银盐颗粒开关（需卡内自备 `27,588 B` `FENESTRA/ZF_GRAIN.BIN`）。由关闭切到 `Zf 颗粒` 时若当前强度为 `0`，会自动设为 `3`。 |
| 2 | `颗粒强度` | `顆粒強度` | `Grain Strength` | `グレイン強度` | `0`, `1`, `2`, `3`, `4`, `5`, `6` | **`0`** | 6 档颗粒强度（6 强度 × 3 尺寸 = 18 档）；设为 `1..6` 自动开启 `Zf 颗粒`，调回 `0` 自动关闭颗粒。 |
| 3 | `颗粒尺寸` | `顆粒尺寸` | `Grain Size` | `グレインサイズ` | `小` / `中` / `大` | **`中`** | 颗粒团簇物理尺寸：`小 (1)` ≈ ISO 100–200、`中 (2)` ≈ ISO 400、`大 (3)` ≈ 迫冲 ISO 1600–3200（`r26+` 已同步解锁实况视频中/大颗粒尺寸 `3/5/9`）。 |
| 4 | `颗粒锐度` | `顆粒銳度` | `Grain Sharpness` | `グレインシャープ` | `清晰` / `Zf 原版` | **`清晰`** | **`清晰`（推荐默认）**：仅对带符号的颗粒增量做柔化，**100% 保留 Z8 45.4MP 原生解析力**；`Zf 原版` 逐位复刻尼康 Zf `BlurLineRing`。 |
| 5 | `光学黑柔 HDF` | `光學黑柔 HDF` | `Optical HDF` | `HDF 効果` | `关闭` / `弱` / `中` / `强` | **`关闭`** | 线性光高光扩散强度（`弱 = 1/8`、`中 = 1/4`、`强 = 1/2`）。与颗粒完全正交，**无需 `ZF_GRAIN.BIN` 即可单独开启**。 |
| 6 | `光学柔焦风格` | `光學柔焦風格` | `HDF Style` | `HDF スタイル` | `标准` / `黑柔 (通透)` / `白柔 (柔雾)` | **`标准`** | *（`r27` 新增）*在 CEVA-XM6 Core 0 Slot 41 与 ARM NEON 实时切换三种光学漫射风格：`标准`（经典理光 HDF 均衡光晕）、`黑柔 (通透)`（暗部扎实克制、电影感紧致晕光）、`白柔 (柔雾)`（整体柔雾提亮梦幻感）。 |
| 7 | `应用模式` | `套用模式` | `Apply Mode` | `適用モード` | `全局` / `按预设自动` | **`全局`** | `全局` 对所有优化校准统一生效；`按预设自动`（`Per-NP3`）按当前选中的优化校准自动读取卡内 `FLMREC0/1.CFG` 与 `SC*.REC +0x39C` 绑定配方，未绑定档位自动 0 占用休眠。 |
| 8 | `实况视频联动` | `實況影片聯動` | `Live Link` | `ライブ連動` | `关闭` / `开启` | **`关闭`** | 将当前三风格 HDF 与动态胶片颗粒同步应用到 `1280×852` `12 Mbps` HEVC 实况照片短片。 |
| 9 | `取景实时预览` | `取景即時預覽` | `Live View Preview` | `ライブプレビュー` | `关闭` / `开启` | **`关闭`** | 在背屏 LCD 与取景器 EVF 上通过 Layer 0 实时所见即所得（WYSIWYG）预览三风格 HDF 与颗粒效果。 |
| 10 | `XM6 加速` | `XM6 加速` | `XM6 Engine` | `XM6 エンジン` | `自动` / `仅 ARM` | **`自动`** | **`自动`（推荐）**：优先调用 EXPEED 7 **CEVA-XM6 Core 0 硬件矢量 DSP**（Slot 39/40/41），异常时零风险自动回退位精确 ARM NEON；`仅 ARM` 强制走 CPU ARM NEON。 |
| 11 | `XM6 硬件自检` | `XM6 硬體自檢` | `XM6 Self-Test` | `XM6 テスト` | `点击运行` → `测试中...` → `通过 4/4` / `失败` | `点击运行` | 按 `OK` 在后台执行 4 场景 0-diff 硬件校验（Slot 39 Zf Exact、Slot 39 Zf Sharp、Slot 41 HDF Still、Slot 41 HDF Live）。真机正常返回 **`通过 4/4`**；在无物理 XM6 硅片的 `z8-qemu` 中返回 `失败` 属正常（运行期自动回退 ARM NEON）。 |

---

## A.6 子页 3：`3D LUT 调色`（`3D LUT Grading`）与照片菜单第 47 项详解

| 照片拍摄菜单第 47 项：`选择 LUT`（`已载入`） | 实时取景 3D LUT 生效画面 |
| :---: | :---: |
| ![照片菜单选择 LUT](images/v717r25-photo-lut-selected-zh.png) | ![实时取景 LUT 生效](images/v717r25-liveview-lut-active.png) |

### A.6.1 `Z8 扩展设置 → 3D LUT 调色` 逐行菜单项（8 行，持久化至 `FXLUT0/1.CFG`）

| 行号 | 简体中文 | 繁體中文 | English | 日本語 | 可选值 | 默认值 | 功能与行为详解 |
| :-: | :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| 0 | `< 返回上一级` | `< 返回上一層` | `< Back` | `< 戻る` | 操作 | — | 返回根目录。 |
| 1 | `3D LUT 总开关` | `3D LUT 總開關` | `3D LUT Master` | `3D LUT 全体` | `开启` / `关闭` | **`开启`** | 3D LUT 总门控；关闭后照片拍摄菜单第 47 项同步显示 `选择 LUT (已关闭)` 并释放资源。 |
| 2 | `实时取景预览` | `即時取景預覽` | `Viewfinder Preview` | `ライブ表示` | `开启` / `关闭` | **`开启`** | 控制 EVF 与背屏 Layer 0 实时取景是否渲染 3D LUT。**⚠️ 若觉取景/对焦帧数不稳定，关闭此项即可恢复流畅取景，同时仍可保留「照片直出应用」！** |
| 3 | `照片直出应用` | `照片直出套用` | `Still JPEG` | `静止画 JPEG` | `开启` / `关闭` | **`开启`** | 控制 45.4MP 静态直出 JPEG 是否套用当前 `.cube` LUT（**14-bit `.NEF` RAW 严格 0 改动**）。 |
| 4 | `实况视频应用` | `實況影片套用` | `Live Photo Video` | `ライブ動画` | `开启` / `关闭` | **`开启`** | 控制 `1280×852` HEVC 实况短片是否套用当前 `.cube` LUT。 |
| 5 | `清除当前 LUT` | `清除目前 LUT` | `Clear Active LUT` | `LUT を解除` | 操作 | — | 立即卸载当前 LUT 并清除 `FXPHOTO0/1.CFG`。 |
| 6 | `重置预览缓冲` | `重設預覽緩衝` | `Reset Preview Pool` | `プレビュー再初期化` | 操作 | — | 重新初始化 Layer 0 预览内存池（当「先开 LUT 后开 HDF」导致缓冲跨 512 MiB 边界触发 XM6 回退降速时，按此一键恢复）。 |
| 7 | `当前` | `目前` | `Active` | `現在` | 只读路径 / `无` | `无` | 显示当前生效 `.cube` 的相对路径（如 `LUTS\01-Fuji-Film\WarmFilm.cube`），未加载时显示 `无`。 |

### A.6.2 原厂照片拍摄菜单第 47 项：`选择 LUT`（Page `0x5D6`）全文本与限制详解

- **入口位置**：原厂 **照片拍摄菜单第 47 项**（`0x2DE7`）：
  - 正常启用：`选择 LUT` / `選擇 LUT` / `Select LUT` / `LUT 選択`
  - 安全旁路 / 模块未启用：`选择 LUT (未启用)` / `Select LUT (Off)` → 提示 `请插入含 FENESTRA 目录的卡，或在 设定 > Z8 扩展设置 中查看。`
  - `3D LUT 总开关 = 关闭`：`选择 LUT (已关闭)` / `Select LUT (Off)` → 提示 `请在 设定 > Z8 扩展设置 > 3D LUT 中开启。`
- **23 行原生分页浏览器**：
  - **第 0 行**：根目录显示 **`无LUT`**（`Off` / 清除当前 LUT）；进入分类目录后显示 **`返回上一级`**（`Back`）。
  - **第 1–20 行**：每页最多 20 项，按字母升序排列；若 `FENESTRA/` 根目录放有平铺 `.cube` 文件，会出现 **`根目录 LUT`**（`Root LUTs`）入口。
  - **第 21 / 22 行**：超过 20 项时自动出现 **`上一页`**（`Prev`）与 **`下一页`**（`Next`）。
- **文件与目录硬限制**（源自 `photo_catalog.c` & `photo_menu.h`）：
  - 仅识别 **ASCII 文件名**（拒绝非 ASCII 字符）、单文件上限 **`2 MiB`（`2,097,152 B`）**、相对路径总长 `< 64 B`、仅支持 1 级分类子目录（`FENESTRA/LUTS/<分类>/*.cube`）及根目录平铺（`FENESTRA/*.cube`）。
  - 进入视频模式自动 `pool_suspend` 释放为 `0 B`（视频不套用照片 LUT），切回拍照自动恢复。
- **10 组内置多语分类文件夹自动译名**（放在 `FENESTRA/LUTS/<文件夹名>/` 下即自动显示中文，同时也支持任意自定义 ASCII 文件夹名）：

| 卡内文件夹名（`FENESTRA/LUTS/`） | 简体中文显示 | 繁體中文显示 | English / JA 显示 |
| :--- | :--- | :--- | :--- |
| `01-Fuji-Film` | `FUJI 色调` | `FUJI 色調` | `01 Fuji Film` |
| `02-Kodak-Negative` | `Kodak 负片` | `Kodak 負片` | `02 Kodak Negative` |
| `03-Classic-Negative` | `传统负片` | `傳統負片` | `03 Classic Negative` |
| `04-Color-Slide` | `彩色反转片` | `彩色反轉片` | `04 Color Slide` |
| `05-Black-and-White` | `黑白片` | `黑白片` | `05 Black and White` |
| `06-Instant-Polaroid` | `拍立得即显` | `拍立得即顯` | `06 Instant Polaroid` |
| `07-Cinema-Print` | `电影色调` | `電影色調` | `07 Cinema Print` |
| `08-Camera-Style` | `相机直出与机内风格` | `相機直出與機內風格` | `08 Camera Style` |
| `09-Portrait-Daily` | `人像与日常拍摄` | `人像與日常拍攝` | `09 Portrait Daily` |
| `10-Creative-Vintage` | `创意色调` | `創意色調` | `10 Creative Vintage` |

- **Page `0x5D6` 标题状态栏全部 17 种状态文本含义**（源自 `photo_ui.c`）：

| 简体中文 | English | 精确含义 |
| :--- | :--- | :--- |
| `无LUT` | `No LUT` | 当前未加载任何 LUT。 |
| `等待载入` | `Loading` | 选中的 `.cube` 已入队等待后台工作线程处理。 |
| `正在读取` | `Reading` | 正在流式读取存储卡上的 `.cube` 文件。 |
| `正在处理 <0..100%>` | `Preparing <0..100%>` | 正在解析并预烘焙 528 KiB L2 `64×64×33` YCbCr 3D LUT（带实时百分比）。 |
| `已载入` | `Ready` | LUT 已就绪并激活。 |
| `找不到 LUT 文件` | `LUT file missing` | 记录的路径已不存在或换卡后缺少该 `.cube`。 |
| `LUT 载入失败` | `LUT load failed` | 通用读取/加载错误。 |
| `LUT 文件无效` | `Invalid LUT file` | `.cube` 语法损坏、维度非法或校验失败。 |
| `内存不足` | `Insufficient memory` | 预览/工作区内存预算不足（可重试或重启）。 |
| `存储卡关闭失败` | `Card close failed` | 存储卡句柄关闭返回错误（检查卡片）。 |
| `已载入，保存失败` | `Ready / save failed` | LUT 已在当前会话生效，但写入 `FXPHOTO0/1.CFG` 失败（卡满/写保护）。 |
| `无LUT，保存失败` | `No LUT / save failed` | LUT 已清除，但持久化清除记录失败。 |
| `LUT 启动失败` | `LUT worker failed` | 后台 LUT 工作线程启动异常。 |
| `LUT 设置读取失败` | `LUT settings invalid` | 双槽 `FXPHOTO0/1.CFG` 均损坏。 |
| `无LUT，正在关闭预览` | `No LUT / closing preview` | 正在安全退还并关闭 Layer 0 预览池。 |
| `LUT 暂不可用` | `LUT unavailable` | 处于安全旁路或未插入含 `FENESTRA/` 的卡。 |
| `3D LUT 已关闭` | `3D LUT Off` | `Z8 扩展设置 → 3D LUT 调色 → 3D LUT 总开关` 为关闭。 |

---

## A.7 子页 4：`C64 滤镜槽`（`C64 Slots`）全选项详解

扩展 Nikon Z8 照片与视频自定义优化校准槽位至 `C-1..C-64`，内置全机 7+ 处实时合成 **`[FC]C-10..C-64`** 原生云创图标与 `Fn` + 指令拨盘切槽，通过纯 EL1 `slotcard.c` 原子维护 `FENESTRA/SC<gen>.REC`。

| 行号 | 简体中文 | 繁體中文 | English | 日本語 | 可选值 | 默认值 | 功能与文本含义详解 |
| :-: | :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| 0 | `< 返回上一级` | `< 返回上一層` | `< Back` | `< 戻る` | 操作 | — | 返回根目录。 |
| 1 | `C64 槽位上限` | `C64 槽位上限` | `C64 Slot Limit` | `C64 上限` | `64` / `32` / `9` | **`64`** | 按 `OK` 在 `64 → 32 → 9（原厂上限）→ 64` 间循环，**即时生效并触发存档同步**（无需重启）。 |
| 2 | `首选存储卡` | `首選記憶卡` | `Preferred Card` | `優先カード` | `自动` / `CFx (A)` / `SD (B)` | **`自动`** | 持久化至 `SLTCARD0/1.CFG`，下次开机/换卡生效；双卡都存在 `FENESTRA/` 时决定优先使用哪张卡的扩展与 C64 存档。 |
| 3 | `立即同步到存储卡` | `立即同步到記憶卡` | `Sync C64 to Card` | `カードへ同期` | 操作 | — | 立即将内存中修改过的 `C10..C64` 记录刷盘生成新的 `SC*.REC` 与 `SCSEL0/1.CFG`（平时修改后空闲约 5 s 也会自动提交）。 |
| 4 | `已载入` | `已載入` | `Slots` | `読込数` | `<used>  Gen <n>  Save <n>` | — | **`<used>`**：当前已占用的扩展槽位数（照片+视频 `C10..C64`，范围 `0..110`）；**`Gen <n>`**：当前最高有效 `SC<08x>.REC` 存档代数；**`Save <n>`**：本次开机累计提交存档次数。 |
| 5 | `活动存储卡` | `活動記憶卡` | `Active Card` | `使用カード` | `A: (CFx)` / `B: (SD)` | — | 显示当前实际挂载 `FENESTRA/` 的卡槽。 |

---

## A.8 根目录第 5 行：`竖屏录像`（`Portrait Video`）

- **位置**：`Z8 扩展设置` 根目录第 5 行（Row 4）：`竖屏录像: 关闭 / 开启`（`直拍錄影` / `Portrait Video` / `縦動画モード`）。
- **默认值**：**`关闭`**。
- **行为与持久化**：按 `OK` **就地即时开关** 8-hook `PortraitPB`（写入视频 `tkhd` 旋转矩阵 + `NCTG 0x0018` 正立元数据、开启 90° 竖屏录像 OSD 与直方图、机内竖屏正立回放与缩略图）。与旧版 `portrait.wlm`（重启失效）不同，纯净版会**自动双槽持久化至 `FENESTRA/PORTRAIT0.CFG` / `PORTRAIT1.CFG`**，跨重启保持你的选择。

---

## A.9 子页 6 与原生尼康菜单：`慢与快动作 (S&Q)`（`r30` 全编码双管线 + `r31` 原生交互）

| 视频拍摄菜单第 45 项：`S&Q` | 原生 S&Q 菜单（Page `0x551`） | `g2` 自定义控制（`Fn2`） | `g1` 视频 `i` 菜单磁贴 |
| :---: | :---: | :---: | :---: |
| ![视频拍摄菜单第 45 项](images/v717r31-video-menu-row45-sq.png) | ![Page 0x551 S&Q 菜单](images/v717r31-page551-sq-menu.png) | ![g2 Fn2 绑定 S&Q](images/v717r31-g2-fn2-bound-sq.png) | ![g1 视频 i 菜单 S&Q](images/v717r31-g1-imenu-bound-sq.png) |

| 视频取景：按住 `Fn2` + 拨盘黄色 `[S&Q]` 胶囊 | 视频 `i` 菜单指令拨盘实时调档（`慢 30p`） |
| :---: | :---: |
| ![视频取景 Fn2 按住黄色 S&Q 胶囊](images/v717r31-liveview-sq-hold-dial.png) | ![视频 i 菜单 S&Q 实时切档](images/v717r31-video-imenu-sq-live.png) |

纯 EL1 硬件级 **全编码双管线升格慢动作（Overcrank）+ 降格快动作（Undercrank）** 引擎（18 处 S&Q EL1 钩子，双槽持久化至 `FENESTRA/SQ0.CFG` / `SQ1.CFG`）：

- **全编码双管线支持（`r30`）**：
  - **Pipeline A（H.265 / H.264 / Proxy MP4）**：在 Muxer 打开、Wave5 **双 VPS + SPS VUI 帧率层**（`0x402F72F8`）以及尼康 **`NCTG` Tag `0x0016` 播放帧率字段**（`0x406D2900`）三路同步改写，使机内回放与电脑剪辑软件均原生按慢/快动作播放！降格模式在 ISP 送入 Wave5 Queue-0 前按 `1/N` 实时抽帧，停录时干净补齐 4 帧批处理尾帧。
  - **Pipeline B（Apple ProRes 422 HQ / ProRes RAW HQ / N-RAW）**：完整支持升格慢放与降格快放，包含 **双流锁步抽帧（`isp_seen_b`）**、**Pipe B 自动静音** 与 **Pipe B 录影方向锁**。
- **3 大原生尼康视频交互入口（`r31`）**：
  1. **视频拍摄菜单第 45 项（Page `0x0FE` → 子页 `Page 0x551`，共 14 行）**：直接在原厂视频菜单内选择 `关闭`、5 档升格慢放（`-> 24p/25p/30p/50p/60p`）、6 档降格快放（`2x..30x`）以及 `录影自动静音`（`开启`/`关闭`）。
  2. **`g2` 自定义控制（Page `0x1F6` + Page `0x235` 第 94 项）**：可将 S&Q 绑定至 A / B / C / D 各组中任意 **16 个带拨盘按键**（`Fn1`/`Fn2`/`Fn3`/`DISP`/`ISO`/`EV`/`AF-ON`/`SUB-OK`/`L-Fn` 等）；视频待机态按住该键 + 转动主/副指令拨盘（或配合原厂 `f6` 释放按钮以使用拨盘锁定）即可免菜单切档，并弹出 **黄色 `[S&Q]` 按住提示胶囊** 与常态白色 HUD 徽标。
  3. **`g1` 视频自定义 `i` 菜单（Page `0x1F4` + Page `0x1F5` 第 39 项）**：可将原生 **`0x810C` S&Q 胶片图标**（`72×36` PNG）放置到 12 个视频 `i` 菜单格位中的任意格，支持按 `OK` 进入 `Page 0x551` 或直接在 `i` 菜单中转动指令拨盘切档（严格与拍照 `f1` 隔离）。

### A.9.1 `Z8 扩展设置 → 慢与快动作 (S&Q)` 总控与诊断页（7 行）

| 行号 | 简体中文 | 繁體中文 | English | 日本語 | 可选值 / 格式 | 默认值 | 功能与文本含义详解 |
| :-: | :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| 0 | `< 返回上一级` | `< 返回上一層` | `< Back` | `< 戻る` | 操作 | — | 返回根目录。 |
| 1 | `S&Q 总开关` | `S&Q 總開關` | `S&Q Master` | `S&Q 全体` | `开启` / `关闭` | **`开启`** | 总门控开关；关闭后自动隐藏视频菜单第 45 项、`g2` 第 94 项与 `g1` 第 39 项并停用 S&Q。 |
| 2 | `S&Q 模式` | `S&Q 模式` | `S&Q Mode` | `S&Q モード` | 共 **12 档**（见下表） | **`关闭`** | 选择关闭、5 档升格慢放或 6 档降格快放倍率（与视频菜单 Page `0x551` 实时同步）。 |
| 3 | `重置当前模式 (关闭)` | `重設目前模式 (關閉)` | `Reset Mode to Off` | `S&Q を OFF に戻す` | 操作 | — | 一键将当前 S&Q 模式恢复为 `关闭` 并保存 `SQ0/1.CFG`。 |
| 4 | `快捷键 (g2)` | `快捷鍵 (g2)` | `Hotkey (g2)` | `ボタン (g2)` | `[A..D] <按键> [(f6)]` / `无` | `[A] 无` | 只读显示当前自定义库（`[A]`–`[D]`）在 `g2` 第 94 项中已绑定的实体按键；若开启了原厂 `f6` 锁定则附带 `(f6)`。 |
| 5 | `i 菜单 (g1)` | `i 選單 (g1)` | `i-Menu (g1)` | `i メニュー (g1)` | `#<1..12>...` / `无` | `无` | 只读显示在 `g1` 第 39 项中已绑定 S&Q 的视频 `i` 菜单格位编号。 |
| 6 | `统计` | `統計` | `Stats` | `回数` | `R <n> D <n> K <n> i <n>` | — | **`R`**：本次开机已启动的 S&Q 录影场次数；**`D`**：降格门控丢弃的 ISP 帧数；**`K`**：通过 `g2` 快捷键+拨盘切档次数；**`i`**：通过视频 `i` 菜单实时切档次数。 |

**全部 12 档 `S&Q 模式` 精确参数对照表**：

| 序号 | 简体中文菜单名 | 根目录短名 | English 菜单名 | 精确帧率 / 抽帧倍率 | 典型用法示例 |
| :-: | :--- | :--- | :--- | :--- | :--- |
| 0 | `关闭` | `关闭` | `Off` | 原厂正常录影 | 关闭 S&Q。 |
| 1 | `升格慢放 -> 24p` | `慢 24p` | `Slow -> 24p` | `23.976 fps` (`24000/1001`) | 4K 120p 拍 → 机内直出 5× 电影慢动作。 |
| 2 | `升格慢放 -> 25p` | `慢 25p` | `Slow -> 25p` | `25.000 fps` (`25000/1000`) | PAL 4K 100p → 4× 慢动作，50p → 2×。 |
| 3 | `升格慢放 -> 30p` | `慢 30p` | `Slow -> 30p` | `29.970 fps` (`30000/1001`) | 4K 120p → 4×，4K 60p → 2×。 |
| 4 | `升格慢放 -> 50p` | `慢 50p` | `Slow -> 50p` | `50.000 fps` (`50000/1000`) | PAL 4K 100p → 2× 高帧率慢动作。 |
| 5 | `升格慢放 -> 60p` | `慢 60p` | `Slow -> 60p` | `59.940 fps` (`60000/1001`) | 4K 120p → 2× 60p 慢动作。 |
| 6 | `降格快放 2x` | `快 2x` | `Fast 2x (1/2)` | 保留 `1/2` ISP 帧 | 2 倍快进。 |
| 7 | `降格快放 4x` | `快 4x` | `Fast 4x (1/4)` | 保留 `1/4` ISP 帧 | 4 倍快进（街头漫步加速）。 |
| 8 | `降格快放 8x` | `快 8x` | `Fast 8x (1/8)` | 保留 `1/8` ISP 帧 | 8 倍快进（车流/人群）。 |
| 9 | `降格快放 12x` | `快 12x` | `Fast 12x (1/12)` | 保留 `1/12` ISP 帧 | 12 倍快进。 |
| 10 | `降格快放 24x` | `快 24x` | `Fast 24x (1/24)` | 保留 `1/24` ISP 帧 | 24 倍延时（云层流动）。 |
| 11 | `降格快放 30x` | `快 30x` | `Fast 30x (1/30)` | 保留 `1/30` ISP 帧 | 30 倍高速延时（如 30p 下每秒 1 帧）。 |

---

## A.10 子页 7：`诊断与恢复默认`（`Diagnostics & Reset`）全字段详解

| `诊断与恢复默认` 子页（`C 4.16`） | 原厂固件版本页 `C 4.16` |
| :---: | :---: |
| ![诊断与恢复默认 C 4.16](images/v717r31-ext-diag-c416.png) | ![固件版本 C 4.16](images/v717r31-firmware-c416.png) |

| 行号 | 简体中文 / 显示样式 | English / Format | 精确字段含义与操作 |
| :-: | :--- | :--- | :--- |
| 0 | `< 返回上一级` | `< Back` | 返回根目录。 |
| 1 | `固件: C 4.16 Pure EL1 +USB` | `Firmware: C 4.16 Pure EL1 +USB` | 确认当前运行 `V71.7-r31` 纯净 EL1（`C 4.16`，Build ID **`0xb99c5ff2`**，与原厂「设定菜单 → 固件版本」一致）。 |
| 2 | `配置保存: OK <n> ERR <n>` | `Config Saves: OK <n> ERR <n>` | 本次开机以来所有双槽 `.CFG` 持久化成功次数（`OK`）与失败次数（`ERR`）。正常应见 `ERR 0`。 |
| 3 | `LP:<n> FS:<n> XM6:<n>` | `LP:<tx> FS:<stills> XM6:<xm6_ok>` | **`LP`**：成功完成的实况照片张数；**`FS`**：应用了胶片模拟/HDF 的 45.4MP 静照张数；**`XM6`**：其中由 EXPEED 7 CEVA-XM6 硬件加速完成的静照张数。 |
| 4 | `LUT:<n> C64:<n> USB:<ON\|OFF>[(<reqs>)]` | `LUT:<grades> C64:<slots> USB:ON/OFF(<reqs>)` | **`LUT`**：累计完成的 LUT 调色次数；**`C64`**：已载入的扩展优化校准槽位数（`C10..C64`）；**`USB:ON / OFF`**：只读 WinLab USB PTP 诊断服务在线状态（安全旁路或待机时为 `OFF`），收到主机只读请求后括号内显示累计请求次数 `(<reqs>)`。 |
| 5 | `恢复全部默认设置` | `Reset All Defaults` | **二次按 `OK` 防误触确认**：<br>第 1 次按 `OK` → 变为 **`再次按 OK 确认恢复默认!`**（`Tap OK again to Reset!`）；<br>第 2 次按 `OK` → 显示 **`已恢复默认设置`**（`Defaults Restored`），将实况（关、静音关、REC、主卡 `100LIVE_`）、胶片模拟/三风格 HDF（全关、标准、清晰、全局、XM6 自动）、3D LUT（4 开关全开并清除当前 LUT）、竖屏录像（关）、S&Q（总开关开、模式关、自动静音开）、首选卡（自动）及 C64 上限（64）全部恢复默认并落盘！*(安全旁路下禁用)* |

---

## A.11 独立只读 WinLab USB 诊断探针（`TOOLS/z8_nf_probe.py`）详解

工具源码位于 [`research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/tools/`](../research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/tools/)（含完整说明 [`README-USB-PROBE.txt`](../research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/tools/README-USB-PROBE.txt)）。

- **硬编码只读安全边界**：固件端仅允许只读访问合法 DRAM（`0xA00000000..0xA40000000`）与 ROM（`0x40000000..0x50000000`），**强制拒绝**内存写（subop 3）、AT 地址翻译（subop 1）、RTOS Shell（subop 4..8）、Linux 桥（op 6）及一切 MMIO/越界地址。安全旁路模式下自动关闭（`USB:OFF`）。
- **安装依赖**：
  - **Windows 10/11 / WinLab（推荐免换驱动）**：使用系统原生 WPD MTP 扩展，仅需 `pip install comtypes`。
  - **macOS / Linux**：安装 `libusb` + `pip3 install pyusb`（macOS 如遇 PTP 端口占用，先执行 `killall ptpcamerad`）。

### 常用命令与输出字段解码

```bash
# 1. 握手并查看 Build ID、EL1 寄存器、Z8NfControlState 与根指针
python z8_nf_probe.py info

# 2. 运行 6 项只读安全边界自检（验证写内存/AT/Shell/Linux桥/MMIO/越界全部被固件拒绝）
python z8_nf_probe.py selftest-ro

# 3. 连续采样实时遥测（支持单次或连续采样导出 JSON）
python z8_nf_probe.py snap --count 10 --interval 1.0 --out z8_trace.json

# 4. 只读查看任意有效 DRAM/ROM 区间（示例：查看 112 字节 Z8NfControlState）
python z8_nf_probe.py peek 0xA1171B090 112
```

**`snap` 控制台输出与 JSON 关键字段含义**：

| 字段 | 含义 |
| :--- | :--- |
| `bid` / `build_id` | 固件 Build ID（`V71.7-r31` 为 `0xb99c5ff2`）。 |
| `card` / `nf_ctrl.active_drive` | 活动 `FENESTRA/` 卡槽（`A`、`B` 或 `NONE`）。 |
| `badge` / `ui_state.badge_label` | 实况徽标状态：`DETACHED`、`PREROLL (k/12)`、`WARM`、`READY (LIVE)`、`BUSY`、`ERR`。 |
| `pres/fail` | 实况图标绘制成功/失败次数（`icon_presents` / `icon_present_fail`）。 |
| `live_req`, `enc`, `tx` | 实况开关、Wave5 已编码帧数、`成功/失败` 事务数。 |
| `pb_rec`, `nb` | 回放页已消费的 `REC` 键次数与原厂视频桥启动次数。 |
| `route`, `fps`, `grades`, `sub` | Layer 0 当前路由（`LCD`/`EVF`）、实测毫帧率（`fps_milli`，如 `60000` ≈ 60 fps）、已调色帧数、送显替换次数。 |
| `layer0.evf_src_120hz` / `evf_vsync_120hz` | 是否处于 120 Hz ISP 源帧率模式 / 120 Hz VSync 模式。 |
| `layer0.frame_us` / `last_lut_us` / `last_hdf_us` / `last_grain_us` | 最近一帧总耗时及 LUT / HDF / 颗粒各阶段微秒级耗时。 |
| `layer0.wait_no_bank` / `overlapped_frames` | Bank 饥饿计数（理想为 `0`）与异步 XM6 重叠帧数。 |
| `xm6` / `xm6_bridge` | XM6 硬件状态、`breaker_tripped`、`still_ok`、`live_ok`、`fallback_cnt`。 |
| `flight` | 64 槽黑盒飞行记录器（`JPEG_GRADE`、`XM6_SUBMIT`、`POOL_SUSPEND`、`L0_WYSIWYG`、`STALL` 等最近 24 条事件）。 |

---

## A.12 内置上游 NFP `v0.5.1` 四组功能速览

`V71.7-r31`（及 `V71.7-r17`）均完整内置重定位至 `< 0x40B50000` 的上游 [NikonFirmwarePatch `v0.5.1`](../research/z8-live/nfp-builder/README.md) 全部 4 组功能，直接在尼康原厂照片/视频菜单中使用：

- **`video-recording`**：N-RAW 12-bit 3:2 片门全开（8.3K 30/25/24p、4.1K 120p 至 24p）、N-RAW 四档画质、变形宽银幕反挤压显示、ProRes HQ/422/LT/Proxy + HQ 星标、H.265 五档码率。
- **`log-colour`**：视频 Log 菜单可选 `N-Log / BT.2020`、`S-Log3 / S-Gamut3.Cine`、`Log3G10 / REDWideGamutRGB`（含图标与查看辅助）。
- **`still-photo-tools`**：10-bit `SDR HEIF`（`.HIF`）、新增 `4:3` / `2.39:1` / `65:24` 照片裁切比例、机内像素位移合成（仅完整 FX 无损 NEF 组）。
- **`raw-precapture`**：`C15 / C30` RAW 预拍（FX/DX，HE/HE★）。
- **⚠️ 回退原厂红线**：**刷回官方原厂固件前，务必先把照片「选择图像区域」改回 `FX`**（避免原厂固件不识别新增裁切比例而黑屏）。

---
---

# Part B：Fenestra 5 插件 SDK 版（`V71.7-r17`）完整参考

> 如果你选择的是 **`live-filmsim`（Fenestra 5 插件 SDK 版，`V71.7-r17`，`Z_8_0406.bin`，内部 `04.06.p0`，Bootguard Build ID `0x03492697`，MAIN `9be010ef`，`physical_camera_verified = false`）**，本节保留该路线的全部 5 款 `.wlm` 插件逐行菜单表、存储卡文件清单与故障排查参考。

## B.1 存储卡文件清单（`V71.7-r17`）

| 相对存储卡根目录路径 | 精确体积 / 格式 | 分类 | 用途与注意事项 |
| :--- | :--- | :--- | :--- |
| `Z_8_0406.bin` | 加密升级容器（`99,051,117 B`） | 仅升级期放置 | 升级完毕请删除。 |
| `FENESTRA/STARTUP-Z8.0` | `64 B` | 发行文件 (1/6) | Fenestra 启动与自动激活配置（由 `nfp-builder` 导出）。 |
| `FENESTRA/filmsim.wlm` | `32,540 B` | 发行文件 (2/6) | Zf 颗粒 / 理光 HDF / XM6 DSP / 按云创 NP3 绑定插件（三语）。 |
| `FENESTRA/livephoto.wlm` | `15,860 B` | 发行文件 (3/6) | 实况照片、全双工快门声音、回放按键与调试统计插件（三语）。 |
| `FENESTRA/lut.wlm` | `15,624 B` | 发行文件 (4/6) | 实时 3D LUT 开关、清除与图层 0 调试插件（三语）。 |
| `FENESTRA/slotcard.wlm` | `56,552 B` | 发行文件 (5/6) | 双卡 C32/C64 滤镜槽插件（三语 + 调试子页）。 |
| `FENESTRA/portrait.wlm` | `7,348 B` | 发行文件 (6/6) | 竖屏录像运行期开关与调试子页插件（三语）。 |
| `FENESTRA/ZF_GRAIN.BIN` | `27,588 B`（`ZFG1`+CRC32） | 用户自备（可选） | 启用颗粒时必需；其余功能不依赖。 |
| `FENESTRA/LUTS/<分类>/*.cube`, `FENESTRA/*.cube` | 单文件 `<= 2 MiB` | 可选素材 | 照片拍摄菜单第 47 项直接浏览。 |
| `FENESTRA/*.CFG`, `SC*.REC`, `live-z8.*` | 双槽 CRC32 | 机内自动维护 | 所有设置跨版本兼容（包括迁移到 Part A 纯净版）。 |

## B.2 纯净 7 行 `Fenestra` 主菜单与 `插件管理`

| 纯净 7 行 `Fenestra` 主菜单 | `插件管理`（5 款内置插件） | 异常关机保护 |
| :---: | :---: | :---: |
| ![Fenestra 主菜单](images/v717-fenestra-home-zh.png) | ![插件管理 5 插件](images/v717-plugin-manager-5wlm-zh.png) | ![异常关机保护](images/abnormal-shutdown.png) |

- `设定菜单 → Fenestra` 为简洁 7 行主控面板（含 `已加载插件`、`异常关机保护`）；全部 5 款插件支持 `简体中文 / 繁體中文 / English` 实时语言热切换（`SLOTS_LANG_GET` op 15，0 缺字）。

## B.3 5 款内置 `.wlm` 插件完整菜单对照表

### 1. `lut.wlm`（`3D LUT 调色`，13 项）

| # | 层级 | 简体中文 | 繁體中文 | English | 类型 / 可选值 | 默认值 | 功能说明 |
| :-: | :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| 1 | 根页面 | `3D LUT 调色` | `3D LUT 調色` | `3D LUT` | 根页面 | — | `插件管理` 入口页。 |
| 2 | 主页 | `3D LUT 开关` | `3D LUT 開關` | `3D LUT Enable` | `开启` / `关闭` | **`开启`** | 总开关（`FXLUT0/1.CFG`）。 |
| 3 | 主页 | `当前 LUT` | `目前 LUT` | `Active LUT` | 只读显示 | `无` | 当前 `.cube` 文件名。 |
| 4 | 主页 | `取景实时预览` | `取景即時預覽` | `Live View Preview` | `开启` / `关闭` | **`开启`** | EVF/背屏 Layer 0 预览门控。 |
| 5 | 主页 | `照片 LUT` | `照片 LUT` | `Still JPEG LUT` | `开启` / `关闭` | **`开启`** | 45.4MP JPEG 门控（`.NEF` 0 改动）。 |
| 6 | 主页 | `实况照片 LUT` | `實況照片 LUT` | `Live Photo LUT` | `开启` / `关闭` | **`开启`** | 实况短片门控。 |
| 7 | 主页 | `清除当前 LUT` | `清除目前 LUT` | `Clear Active LUT` | 操作 | — | 立即卸载并清除 `FXPHOTO0/1.CFG`。 |
| 8 | 子页 | `调试设置` | `調試設定` | `Debug Settings` | 子页面 | — | 5 行调试子页。 |
| 9 | 调试 | `管线与加速` | `管線與加速` | `Pipeline & Accel` | 只读 | — | `<OFF\|IDLE\|1D-XM6\|3D-NEON\|3D-CPU> C<核数> Gen:<代数>`。 |
| 10 | 调试 | `图层 0 预览` | `圖層 0 預覽` | `Layer 0 Preview` | 只读 | — | `WS:<MiB>M <fps>fps Sub:<提交数> REJ:<拒绝数>`。 |
| 11 | 调试 | `健康与隔离` | `健康與隔離` | `Health & Drive` | 只读 | — | `NEON:<0\|1> Q:<隔离标志> Pool:<池状态> [A\|B]`。 |
| 12 | 调试 | `看门狗状态` | `看門狗狀態` | `Watchdog` | 只读 | — | `WD:<轮询数> Phase:<阶段> Err:<错误码>`。 |
| 13 | 调试 | `重置预览工作区` | `重設預覽工作區` | `Reset Preview Pool` | 操作 | — | 重置图层 0 预览工作区。 |

### 2. `filmsim.wlm`（`胶片模拟 / HDF`，16 项）

| # | 层级 | 简体中文 | 繁體中文 | English | 类型 / 可选值 | 默认值 | 功能说明 |
| :-: | :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| 1 | 根页面 | `胶片模拟 / HDF` | `膠片模擬 / HDF` | `Film Simulation` | 根页面 | — | `插件管理` 入口页。 |
| 2 | 主页 | `生效模式` | `生效模式` | `Apply Mode` | `全局生效` / `按优化校准` | **`全局生效`** | 全局或 95 槽按云创 NP3 绑定。 |
| 3 | 主页 | `颗粒强度` | `顆粒強度` | `Grain Intensity` | `关闭`, `1..6` | **`关闭`** | 尼康 Zf 颗粒强度（需 `ZF_GRAIN.BIN`）。 |
| 4 | 主页 | `颗粒大小` | `顆粒大小` | `Grain Size` | `1 (小)` / `2 (中)` / `3 (大)` | **`2 (中)`** | 颗粒团簇物理尺寸。 |
| 5 | 主页 | `颗粒质感` | `顆粒質感` | `Grain Texture` | `柔和 (Zf)` / `清晰` | **`清晰`** | `清晰` 保留 45.4MP 锐度。 |
| 6 | 主页 | `高光柔焦 HDF` | `高光柔焦 HDF` | `HDF Level` | `关闭` / `弱 (1/8)` / `中 (1/4)` / `强 (1/2)` | **`关闭`** | 理光光学高光扩散滤镜。 |
| 7 | 主页 | `实况照片联动` | `實況照片聯動` | `Live Photo Link` | `关闭` / `开启` | **`关闭`** | 同步至实况短片。 |
| 8 | 主页 | `取景实时预览` | `取景即時預覽` | `WYSIWYG Preview` | `关闭` / `开启` | **`关闭`** | EVF/背屏实时预览。 |
| 9 | 主页 | `绑定当前配方` | `關聯目前配方` | `Bind Active NP3` | 操作 | — | 绑定到当前优化校准（`FLMREC0/1.CFG` + `SC*.REC +0x39C`）。 |
| 10 | 主页 | `清除当前配方` | `清除目前配方` | `Clear Active NP3` | 操作 | — | 解除当前槽位绑定。 |
| 11 | 子页 | `调试设置` | `調試設定` | `Debug Settings` | 子页面 | — | 5 行 XM6 与诊断子页。 |
| 12 | 调试 | `XM6 DSP 模式` | `XM6 DSP 模式` | `XM6 DSP Mode` | `自动` / `仅 CPU` | **`自动`** | 优先 CEVA-XM6 或强制 ARM NEON。 |
| 13 | 调试 | `运行 XM6 自检` | `執行 XM6 自檢` | `Run XM6 Self-Test` | 操作 | — | 4 场景 0-diff 校验并写 `FENESTRA/XM6_DIAG.LOG`。 |
| 14 | 调试 | `重置 XM6 熔断器` | `重設 XM6 熔斷器` | `Reset XM6 Breaker` | 操作 | — | 清除熔断恢复硬件加速。 |
| 15 | 调试 | `硬件与运行状态` | `硬體與運行狀態` | `Hardware & Runtime` | 只读 | — | `EL1:<ON\|DM\|IN\|E#> S:<静图> L:<实况> XM6:<OK\|CPU\|NO\|TR\|LF> [A\|B]`。 |
| 16 | 调试 | `恢复默认设置` | `還原預設設定` | `Reset Defaults` | 弹窗确认 | — | 还原默认设置。 |

### 3. `livephoto.wlm`（`实况照片`，11 项）

| # | 层级 | 简体中文 | 繁體中文 | English | 类型 / 可选值 | 默认值 | 功能说明 |
| :-: | :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| 1 | 根页面 | `实况照片` | `實況照片` | `Live Photo` | 根页面 | — | `live-z8.0` / `live-z8.1` 双槽持久化。 |
| 2 | 主页 | `实况照片` | `實況照片` | `Live Photo` | `关闭` / `开启` | **`关闭`** | 实况总开关（`LIVE/<目录>/DSC_xxxx.MOV`）。 |
| 3 | 主页 | `快门声音` | `快門聲音` | `Shutter Sound` | `开启` / `关闭` | **`开启`** | 全双工音频快门声开关（机身静音模式优先）。 |
| 4 | 主页 | `回放按键` | `回放按鍵` | `Playback Key` | `REC 键` / `关闭` | **`REC 键`** | 回放按 `REC` 调起原厂播放器。 |
| 5 | 主页 | `当前状态` | `目前狀態` | `Status` | 只读 | `关闭` | `关闭/准备中/短片段/就绪/保存中/不可用/卡错误`。 |
| 6 | 子页 | `调试设置` | `調試設定` | `Debug Settings` | 子页面 | — | 5 行调试子页。 |
| 7–11 | 调试 | `录制统计` / `Wave5 与音频` / `回放与双卡` / `关机保护与日志` / `导出诊断日志` | — | `Capture Stats` / `Wave5 & Audio` / `Playback & Drive` / `Flag & Log` / `Export LIVELOG.BIN` | 只读 / 操作 | — | 分别显示 `Tx/Enc/Drop`、`W5/Aud`、`REC/PB [A\|B]`、`Park/Log` 及导出 `LIVELOG.BIN`。 |

### 4. `slotcard.wlm`（7 项）与 `portrait.wlm`（5 项）

- **`slotcard.wlm`（`C64 滤镜槽`）**：`滤镜槽容量`（`C64` / `C32`，重启生效）、`存储卡`（`自动` / `CFx (A)` / `SD (B)`，重启生效）、`调试设置`（`插槽状态`、`存储日志`、`卡槽引导`）。
- **`portrait.wlm`（`竖屏录像`）**：`竖屏录像`（运行期即时开关，不跨重启持久化；永久关闭请到 `Fenestra → 已加载插件` 禁用）、`调试设置`（`运行状态`、`说明`）。

---

## 故障排查与开发者速查

| 现象 | 常见原因 | 解决方法 |
| :--- | :--- | :--- |
| 纯净版显示 `安全旁路 (无卡)` 或 `安全旁路 (SAFE)` | 换了不含 `FENESTRA/` 的新卡，或卡上存在 `SAFE.FLAG` | 无目录时直接点菜单第 2 行 `在存储卡创建 FENESTRA 目录` 一键激活；存在 `SAFE.FLAG` 时用电脑删除后重启。 |
| `诊断与恢复默认` 显示 `C 4.09 Pure EL1 +USB`，而机身是 `C 4.10` | `r25` 诊断页内静态文字未改版本号 | 属正常纯文案差异，真实版本以原厂「固件版本」显示 `C 4.10` 与 Build ID `0xd5be0a7a` 为准。 |
| 取景或持续 AF-C 帧数明显波动掉帧 | 开启了 **3D LUT**（尤其叠加 EVF / HDF / 颗粒 / 实况） | 关闭 3D LUT，或在 `3D LUT 调色` 中关闭 `实时取景预览`。 |
| 拍了实况却在 `DCIM/100LIVE_` 没找到对应 `.MOV` / `.JPG` | 画质设为纯 `.NEF` 或纯 `.HIF`，或拍完后未等 `◎ LIVE` 保存完成就强行操作 | 画质务必设为 `JPEG` 或 `RAW + JPEG`；若仅 `.JPG` 尚未拷完遇断电，重新开机静置 2.5 s 待 `PAIRQ.BIN` 自动补拷即可。 |
| 颗粒未生效 | 缺少 `FENESTRA/ZF_GRAIN.BIN`，或 `应用模式 = 按预设自动` 且当前档位未绑定 | 核对卡上 `27,588 B` `ZF_GRAIN.BIN`（`ZFG1`+CRC32）；或切换 `应用模式 = 全局`。 |
| 照片菜单看不到 `.cube` 文件 | 文件 `> 2 MiB`、目录嵌套超过 1 级或含非 ASCII 文件名 | 使用 ASCII 文件名且 `<= 2 MiB`，放于 `FENESTRA/*.cube` 或 `FENESTRA/LUTS/<分类>/*.cube`。 |
| 刷回官方原厂固件后黑屏 | 刷回前照片画幅停留在 `4:3 / 2.39:1 / 65:24` | 重新刷回自定义固件，把「选择图像区域」改回 **`FX`** 后再刷回官方固件。 |

```bash
# 1. 编译独立 .wlm 插件（Fenestra SDK 路线，无需原厂固件）
python host/build_sdk_module.py examples/hello/module.c --id hello --target z8-c311 --output-dir build/hello-z8-local

# 2. 编译 QEMU 专用核心镜像（严禁刷机！输入 81,807,709 B 原厂 C3.11 MAIN）
python host/build_z8_core.py --firmware /path/to/z8-c311-original-main.bin --output-dir build/z8-core-local

# 3. Linux/WSL2 从原厂 Z_8_0311.bin 从零编译 V71.7-r25 无 Fenestra 纯净版（或 --variant fenestra）
python3 research/z8-live/from-stock-v71r7/build.py \
  --variant nofenestra --stock /path/to/Z_8_0311.bin --qemu-root /path/to/z8-qemu --output-dir /path/to/out_v71r25

# 4. 提交前开源清单自检
python -B verify_source.py
```

- 延伸参考：[AI 一键打包提示词](ai-build-prompt.md) · [from-stock-v71r7/README.md](../research/z8-live/from-stock-v71r7/README.md) · [nfp-builder/README.md](../research/z8-live/nfp-builder/README.md) · [README-USB-PROBE.txt](../research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/tools/README-USB-PROBE.txt) · [debugging.md](debugging.md)。
- **许可协议**：[CC BY-NC-SA 4.0](../LICENSE) + [商业摄影例外许可](../EXCEPTIONS.md) + [Z8 移植适用范围说明](../LICENSE-Z8.md)。
