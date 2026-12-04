> 当前四组版本 v0.5.1 的机身测试范围见[验证记录](validation.md)。本文按功能列出实际限制。

# 已知问题与功能限制 / Known issues and feature limits

适用于基于官方 Nikon Z8 C 3.11 的当前四组版本 v0.5.1；历史公开版本限制保留具体版本号。以下列出当前实现中已确认的问题和明确的功能限制；操作方法见各功能指南，验证记录见[当前版本验证](validation.md)。

## Windows 工具包修订

原 v0.3.0 在 Windows 上构建预拍摄、像素位移或开放门时，可能报 `Compiled patch source does not match the reviewed recipe`，而 `--check` 仍通过。v0.3.0-r1 修复了路径分隔符比较。请重新解压完整修订工具包到新目录，使用原厂 C 3.11 输入和一个尚不存在的输出目录；无需修改配方或关闭哈希检查。`--check` 检查输入兼容性，不代表完整构建已验证。详见 [issue #12](https://github.com/XinmiaoZhao/NikonFirmwarePatch/issues/12)。

## RAW 连拍与预拍摄

- **预拍支持 FX/DX、L、C15/C30、HE／HE★，不支持无损压缩。** C15/C30 中无损压缩选项禁用，普通拍照保存的无损按高效率★记录，回到普通拍照即恢复。C60/C120 RAW、HLG/HEIF 和副卡独立 JPEG 尺寸计划不支持。
- **近满卡处理仍按 JPEG 计划。** 剩余张数已计入 NEF 及普通 JPEG 品质，但拍摄准入、提交预留、自动溢出换卡和 r／缓冲显示仍沿用原厂高速 JPEG 计划；排队等待写入的 NEF 没有全部预留空间。显示张数不能作为可写 NEF 数量的保证。数据库拒绝登记时会尝试 JPEG 回退，包括 RAW-only 设置；每张目标卡都应留足空间。
- **RAW 写卡积压会缩短连拍和预拍窗口。** RAW 帧缓冲保留到 NEF 写完，比原厂 JPEG 更早积压；连续短间隔拍摄时，可用帧数会减少。HE★ 比 HE 占用更多缓冲与卡空间。贡献者在 C30 FX 仅 RAW 下测得写卡约每秒 5–6 张，缓冲在 HE★ 约 66 张、HE 约 134 张后写满（[PR #50](https://github.com/XinmiaoZhao/NikonFirmwarePatch/pull/50)）。
- **停止文件会持续阻止额外 NEF 写入。** NEF 写入失败、写后找不到文件或超出默认 1.5 秒处理预算时，会尝试创建 `Z8PRESTP.BIN`。该文件存在期间，后续帧尝试回退 JPEG；重启不会清除它，主卡的停止状态还会影响副卡共享的 RAW 缓冲。处理方法见[停止文件指南](stop-file.md)。
- **部分元数据缺失。** 生成的 NEF 缺少部分原厂镜头校正块（畸变与暗角）、灰度子图及 XMP 校正数据，Lightroom 等软件不能自动套用机内镜头校正（[#23](https://github.com/XinmiaoZhao/NikonFirmwarePatch/issues/23)）。
- **机内不能润饰预拍 NEF。** “润饰 › NEF (RAW) 处理”会提示无法编辑：生成的 NEF 头只有 3 个子 IFD，相机的读取器要求 6 个（[#27](https://github.com/XinmiaoZhao/NikonFirmwarePatch/issues/27)）。
- **系列回放显示异常。** 预拍连拍在回放中不能按系列正常显示；仅 RAW 时，元数据里的连拍起始文件类型写成 JPG（[#23](https://github.com/XinmiaoZhao/NikonFirmwarePatch/issues/23)）。
- **预拍沿用自己的格式与画幅。** 同时安装照片工具时，C15／C30 仍按 FX 或 DX 写 NEF／JPEG。C15 至 C120 中压缩照片使用 JPEG，HEIF 与新增画幅禁用。

详细设置与双卡规则见 [RAW／预拍摄指南](raw-precapture.md#简体中文)。

## Log 与反挤压

- **剪辑软件可能误识别 Log。** Resolve 把 S-Log3／Log3G10 片段识别为 Rec709 (Scene)，需要在媒体池手动指定输入色域与曲线，见 [Log 后期流程](log-colour.md)。
- **S-Log3 与 Log3G10 的色彩为拟合结果。** 两种 Log 的录像矩阵按同场景 N-RAW 的解码结果拟合，部分场景或暗光下可能出现偏色，见[色彩报告](log-colour-report.md)。
- S-Log3 保留原厂的非负截断；高饱和青蓝、暗部及不同曝光的表现见[色彩报告](log-colour-report.md)。
- Log3G10 录像不含 RED 解码 N-RAW 时引入的 F 映射，需要时在后期使用 [F LUT](../luts/README.md)。
- 反挤压只改变显示几何，录像保持原始像素比例。影片回放使用当前倍率，回放其他镜头拍摄的片段时请切换到对应倍率或关闭。

## ProRes

- **重设视频拍摄菜单不会重设新增档位。** 重设后如需改变档位，应在画质菜单中重新选择。
- 新增档位沿用原 ProRes 422 路径的画幅和帧率范围；不增加 ProRes RAW 或 3:2。

档位、菜单库和文件编码标识见 [ProRes 指南](prores.md)。

## 像素位移合成

- **v0.3.0／v0.3.0-r1 只识别起始文件编号为 `0001`、`2049`、`4097`、`6145`、`8193` 的组**，其他组列表为空（[issue #17](https://github.com/XinmiaoZhao/NikonFirmwarePatch/issues/17)）。v0.4.0 起已修复；机身上从 4660 和 4664 起拍的 4 张与 16 张组均合成成功。
- **列表不显示被拒帧的数量或原因。** 已识别为像素位移、但因格式或完整性检查被拒的帧不会出现在列表中；空列表不一定表示卡上没有像素位移照片。若相机拍出的完整组仍不出现，请保留原片并报告。
- **输入限完整的 4／8／16／32 张 FX/L、8256×5504、14-bit 无损压缩 NEF 组。** HE／HE★、DX、残缺或重复组不能合成，RAW 预拍生成的 HE／HE★ NEF 也不适用。
- **机内缩略图只显示首帧。** 合成输出为 NEFX，需在电脑上查看；机内回放不能用来查看最终合成结果。
- 4／8 张组输出 8256×5504，16／32 张组输出 16512×11008。重复合成另起文件名，不覆盖原片或旧输出。

组选择、输出与取消操作见[像素位移指南](pixelshift.md)。

## SDR HEIF

- **选择 SDR HEIF 后，部分选项会变化。** 与原厂 HLG 一样，HDR 叠加和多重曝光禁用，照片菜单的延时视频固定为 H.265 10 位。改回 JPEG 即恢复。
- **C15 至 C120 不能拍 HEIF。** 进入这些档位后，压缩照片临时改用 JPEG，HEIF 禁用；回到普通释放模式会恢复当前菜单库保存的偏好。
- **HEIF 兼容性因软件而异。** 已在 macOS 预览、iPhone 照片、Windows 11 照片和小米 13 Ultra 相册中确认能打开、颜色正确；其他软件、设备和系统版本不保证能正常识别。各平台的适配做法见 [SDR HEIF 指南](sdr-heif.md#兼容性)。

设置与兼容软件见 [SDR HEIF 指南](sdr-heif.md)。

## 照片裁切比例

- **刷入其他固件之前，先把图像区域改回 FX。** 原厂固件和不含照片工具的包没有新画幅的参数，取景可能反复重试或保持黑屏。
- **高速画面捕捉中不能用新增画幅。** C15/C30 只能选 FX 和 DX；C60/C120 与原厂一样不能选择图像区域。
- **软件显示的裁切名称可能不对。** 实际像素尺寸正确，但元数据借用了原厂已有的裁切代码：exiftool 把 4:3 显示为“5:4 Crop”，2.39:1 显示为“3:2 Crop”，65:24 显示为“2.8x Movie Crop”。

画幅尺寸见[照片裁切指南](photo-crop.md)。

## N-RAW 3:2 与 N-RAW 四档

- **3:2 只限 N-RAW 文件类型。** “N-RAW 12位 3:2(NEV)”提供 8.3K 30／25／24p（8256×5504）和 4.1K 120p 至 24p（4128×2752）。8.3K 3:2 最高 30p，ProRes／H.265 仍为 16:9。i 菜单没有文件类型项，需在视频拍摄菜单切换。
- **离开 3:2 后对焦点可能停在多出的一行。** 按一次多重选择器即可回到 16:9 网格。
- **3:2 画面最上、最下各一行对焦点可能不会启用。** N-RAW 3:2 下，自动区域 AF 的合焦绿框可能最多只亮到从上数第二行和从下数第二行；对象跟踪 AF 把对焦框放在最外一行后按 OK，框可能向内移动一行。
- **两档画质的软件会合并档位名称。** 为兼容这类读取器，Fine 映射为 High、Basic 映射为 Normal；软件显示的两档名称不能用于区分实际的四档编码。
- **低码率档位有细节损失。** Basic 使用 1.0 bit/像素预算，实拍已观察到高频纹理减弱。8.3K 3:2 High 为 2.5 bit/像素，低于普通 8.3K 30／25／24p High 的 3.0 bit/像素；不能把两者视为相同的单位像素压缩预算。

模式选择与各档码率预算见 [N-RAW 3:2 指南](opengate-nraw.md)。

## 实况照片与胶片模拟 — 无 Fenestra 纯净 EL1 版（V71.7-r31 / C 4.16，推荐）

- **开启 3D LUT 会导致取景帧率不稳定。** 触发条件：在实时取景中开启 `.cube` 3D LUT（尤其配合 EVF 取景、AF-C 连续对焦或同时叠加 HDF 与颗粒）。后果：真机遥测显示 3D LUT 会额外增加约 `5.7 ms`（中位数）至 `11.7 ms`（AF 抢占高负载）耗时，将 `EVF + HDF + 颗粒` 单帧时间从约 `16.6 ms` 推高至 `22.5–24.0 ms`，导致明显掉帧与节拍波动；拍摄流畅画面时建议关闭 3D LUT 或关闭「实时取景预览」。14-bit `.NEF` 严格保持原厂 0 改动；单文件上限 `2 MiB`；进入视频模式自动将 LUT 预览池释放为 `0 B` 并挂起，切回拍照模式自动恢复。
- **HDF（标准／黑柔／白柔三风格）+ 动态胶片颗粒 + 实况照片组合表现（不含 3D LUT）。** 在不启用 3D LUT 时，CEVA-XM6 硬件 DSP 平均仅耗约 `8.43 ms`（充裕低于 60 Hz `16.67 ms` 预算），单独或同时开启三风格 HDF 与动态 Zf 胶片颗粒（含 Live 中/大尺寸与 12 Mbps HEVC）在 LCD 与 EVF 上均保持约 60 fps 流畅；叠加实况照片采用反向单次遍历 `Layer 0 → Live` 共享、EVF `hold_60hz` 帧率锁定、AF-S `EV_C0` 真实曝光门控、预编码 NCDT 与 `PAIRQ` 后台复制，可在避免 LUT 帧率波动的同时获得流畅取景与约 29.97 fps 实况 `.MOV`。
- **拍摄实况仍需含 JPEG 并等待 `◎LIVE` 保存结束（支持 `PAIRQ` 断电续传）。** 触发条件：使用纯 `.NEF` / `HEIF` 拍摄，或在按快门后 `◎LIVE` 仍在约 1.5 秒后录／保存期间切视频模式、反复按回放、关机或拔卡。后果：纯 `.NEF` 与 `.HIF` 无法配对实况短片，请务必选择 `JPEG` 或 `RAW + JPEG`；强行打断 Wave5 硬件交接会丢弃本次实况 `.MOV` 并有卡死风险。AF-S 白框未合焦拦拍时不再误转圈（500 ms 无曝光静默丢弃）。若在 Apple 兼容 `100LIVE_` 副卡拷贝期间意外断电，`PAIRQ.BIN/.BAK` 持久化队列会在下次开机自动安全续传剩余副本。
- **零 `.wlm` / 零 `STARTUP-Z8.0` 纯净部署与安全旁路（Safe Bypass）。** 触发条件：刷入 `Z_8_NNNN.bin` 后尚未创建 `FENESTRA/` 目录、未插卡、卡根目录存在 `SAFE.FLAG`，或需要 Zf 银盐颗粒但未自备 `ZF_GRAIN.BIN`。后果：纯净 EL1 版不导出也不需要任何 `.wlm` 插件与 `STARTUP-Z8.0`；仅需在存储卡根目录建立空的 `FENESTRA/` 文件夹（或在机身「设定菜单 → Z8 扩展设置 → 在存储卡创建 FENESTRA 目录」一键创建）即可启用全部原生扩展。无卡、缺少 `FENESTRA/` 目录或卡根目录放置 `SAFE.FLAG` 时自动进入 `0 B` 休眠安全旁路；缺少 `ZF_GRAIN.BIN` 仅 Zf 颗粒不生效（不影响 HDF、3D LUT、实况、S&Q 与竖屏录像）。
- **原生 S&Q 全编码管线与只读 USB 诊断边界。** `V71.7-r31`（C 4.16，`Z_8_0416.bin` / Build ID `0xb99c5ff2`）已完整覆盖 H.265 / H.264、ProRes 422 HQ / ProRes RAW HQ 与 N-RAW 双管线（同步 VPS/SPS VUI 与尼康 `NCTG` Tag `0x0016` 并自动静音），并原生集成至视频拍摄菜单第 45 项（Page `0x551`）、`g2` 自定义控制第 94 项与 `g1` 视频 `i` 菜单第 39 项；拍摄明显慢动作（如 `慢 24p`）请将视频帧率设为 60p（2.5×）或 120p（5.0×）。内置 WinLab USB PTP 诊断接口严格遵循只读遥测边界，不暴露任何内存写入命令。
- **与 Fenestra 版互斥、自动包含重定位 NFP v0.5.1 及回退注意。** `live-filmsim-nofenestra` 与 `live-filmsim`（Fenestra 5 插件版）互斥，不可同时选择；选择本组会自动整合全部四组重定位至 `< 0x40B50000` 的 NFP v0.5.1 功能（`Pool #6 = 0x001C2000`）。前序 `V71.7-r25`（C 4.10）与 `V71.7-r29`（C 4.14）已完成实体真机验证；当前 **`V71.7-r31`（C 4.16，`Z_8_0416.bin`）已通过离线全量静态硬审计、Host ASan/UBSan、XM6 DSP 69/69、ARM64 Unicorn 44/44 与统一 QEMU 11.1.1 原生 S&Q 6 流程全链路验证，尚待最终真机实测签收（`physical_camera_verified = false`）**，请勿用于不可替代的工作；刷回原厂或不含照片工具的固件前须先将「选择图像区域」改回 `FX`，升级后删除存储卡根目录 `Z_8_NNNN.bin`。

## 实况照片与胶片模拟套件（Fenestra 5 插件版，V71.7-r17）

- **开启 3D LUT 会导致取景帧率不稳定（Fenestra 版同受影响）。** 触发条件：启用实时 3D LUT 预览（尤其在 EVF 取景、AF-C 对焦或同时叠加 HDF 与颗粒时）。后果：真机遥测显示 3D LUT 增加约 `5.7 ms`（中位数）至 `11.7 ms`（AF 抢占高负载）开销，将 `EVF + HDF + 颗粒` 单帧耗时从约 `16.6 ms` 推升至 `22.5–24.0 ms`，出现明显帧率不稳定与掉帧；关闭 3D LUT 或关闭取景实时预览即可恢复顺滑。
- **拍摄实况照片时必须等待 `◎LIVE` 保存结束再操作，否则有黑屏或死机风险。** 触发条件：按快门后 `◎LIVE` 仍在采集后半段（约 1.5 秒）或处于闪烁／`Busy` 保存封装阶段时，立即切换视频模式、反复按回放键（尤其开启原厂「图像查看」自动回放时）、关机、拔电池或热拔存储卡。后果：Wave5 硬件编码器正与原厂视频／回放模块交接（最长等待 3 秒排空），强行打断会直接丢弃本次实况 `.MOV`（及双卡副卡副本），极端情况下可能引发**黑屏、回放无响应或机身卡死**（需拔电池重启，并触发异常关机防变砖保护）。请等待 `◎LIVE` 恢复常亮就绪后再回放、切模式或关机；开机或返回取景后也请等待约 1.5 秒待 `◎LIVE` 就绪再拍。
- **实况照片仅支持含 JPEG 的画质模式（纯 NEF 或 HEIF 无法生成实况）。** 触发条件：画质仅设为纯 RAW（`.NEF`）或开启 `SDR HEIF`／`HLG HEIF`（`.HIF`）而未同时保存 `.JPG`。后果：实况配对依赖 `.JPG` 写入凭证，纯 `.HIF` 会立刻中止封装，纯 `.NEF` 超时后丢弃实况短片；拍摄实况请务必选择 `JPEG` 或 `RAW + JPEG`。
- **EVF 取景全开时会出现明显掉帧与卡顿。** 触发条件：使用取景器（EVF，1280×852，像素量较背屏 1024×682 多 56%）并同时开启实时 3D LUT 预览、光学柔焦 HDF、颗粒与实况照片。后果：单帧耗时超过 60 Hz 预算（16.7 ms）并叠加协作让出与节拍回退，EVF 取景明显掉帧卡顿（背屏基本可用）。缓解：使用 EVF 时关闭「取景实时预览」或关闭 HDF／颗粒中的一至两项，仅保留成片输出。
- **实况照片（Live Photo）在重负载下会出现明显掉帧或重复帧。** 触发条件：开启实况照片的同时叠加 3D LUT、HDF 或颗粒（尤其是 EVF 取景拍摄、快门连拍或快速摇镜头时）。后果：Layer 0 异步推帧节拍与 Live 编码宽限窗失配，或重负载触发共享超时回退，导出的实况 `.MOV` 短片出现明显掉帧与重复帧；若在上一张 `◎LIVE` 仍处于 `Busy` 保存阶段再次按快门，新照片仅保存静图而不生成配对实况短片。
- **先开 3D LUT 后开 HDF 可能触发 XM6 回退降速。** 触发条件：先启用 3D LUT 实时预览分配工作区，随后在 `filmsim.wlm` 中新开启高光柔焦 HDF。后果：若预览缓冲跨 512 MiB 边界，CEVA-XM6 硬件 DSP 会优雅回退为 ARM NEON 计算，导致取景帧率进一步下降。在 `lut.wlm › 调试设置 › 重置预览工作区` 或重启机身即可恢复硬件加速。
- **必须同时部署 FENESTRA/ 全部 6 个开源文件到存储卡根目录（颗粒需自备 ZF_GRAIN.BIN）。** 触发条件：仅刷入 `Z_8_NNNN.bin` 而漏拷 `FENESTRA/`（`STARTUP-Z8.0` 及 5 个 `.wlm` 插件），或未自行放置 `ZF_GRAIN.BIN`。后果：缺少 `STARTUP-Z8.0` 或 `.wlm` 会导致插件无法加载；缺少 `ZF_GRAIN.BIN` 时颗粒强度不生效（不影响 3D LUT、HDF 与实况照片）。在「已加载插件」中停用 `.wlm` 需重启机身生效。
- **3D LUT 仅作用于预览、JPEG 与实况，不改动 NEF 且录像模式自动挂起。** 触发条件：加载 `.cube` 3D LUT（单文件上限 2 MiB，放于 `FENESTRA/LUTS/<分类>/` 或 `FENESTRA/`）后拍摄 RAW+JPEG，或切换至视频拍摄模式。后果：14-bit `.NEF` RAW 严格保持原厂 0 改动；超过 2 MiB 的 `.cube` 会被拒载；进入视频模式时 3D LUT 预览池自动挂起并释放为 `0 B`（视频录制不套用照片 LUT），切回照片模式自动恢复。
- **升级、双卡与回退原厂固件前的使用注意事项。** 触发条件：刷机升级、双卡切换、停用插件或刷回原厂固件时操作不当。后果：刷回原厂或不含照片工具的固件前未将「选择图像区域」改回 FX 可能导致取景黑屏；升级后请删除根目录 `Z_8_NNNN.bin` 但保留 `FENESTRA/` 及 `.CFG` / `SC*.REC`；切勿同时启用两个同 ID 的 `.wlm`；双卡下需确保所选卡槽（`slotcard.wlm`）已插卡且包含 `FENESTRA/`；异常断电可能触发防变砖安全旁路，正常关机重启即可恢复。
- **自动包含重定位后的全部四组 NFP v0.5.1 功能。** 触发条件：勾选 `live-filmsim` 构建固件（无论是否同时勾选其余四组）。后果：输出固件自动整合重定位至 `< 0x40B50000` 的视频录制、Log 色彩、照片工具与 RAW 预拍摄，`Pool #6` 保持 `0x001C2000` 超集，与未勾选本组时的上游原版偏移不混编；`V71.7-r17` 已完成离线 Host/ARM64/QEMU 全量验证，尚待最终真机实测签收，请勿用于不可替代的商业工作。

详情见 [实况照片与胶片模拟套件指南](live-filmsim.md)。

## English

### Windows toolkit revision

The original v0.3.0 can reject pre-capture, pixel-shift or open-gate builds on Windows with `Compiled patch source does not match the reviewed recipe`, even when `--check` passes. v0.3.0-r1 fixes path-separator comparison. Extract the complete revised toolkit into a fresh directory and build from official C 3.11 into a new output directory. Keep the recipes and hash checks intact. `--check` validates input compatibility; it is not a complete build check. See [issue #12](https://github.com/XinmiaoZhao/NikonFirmwarePatch/issues/12).

Applies to the current four-group release, v0.5.1, built from official Nikon Z8 C 3.11. Historical limitations name their affected releases.

### RAW capture and pre-capture

- Pre-capture supports FX/DX, L, C15/C30 and HE/HE★, not lossless compression. C15/C30 disable the lossless option; a lossless setting saved for ordinary shooting is recorded as HE★ there and restored afterwards. C60/C120 RAW, HLG/HEIF and separately sized secondary JPEG plans are not supported.
- Admission, reservations, overflow switching and r/buffer display retain the stock JPEG plan, although the remaining-shot estimate includes NEF and ordinary JPEG quality. Queued NEFs are not all reserved. Database refusal attempts JPEG fallback even for RAW-only. Keep space on each destination card; the displayed count is not a guaranteed NEF capacity.
- RAW buffers remain occupied until NEF writing finishes. Write backlog reduces available burst/history frames; HE★ uses more memory and card space than HE. A contributor measured about 5–6 NEFs written per second at C30 FX RAW only, with the buffer full after about 66 (HE★) or 134 (HE) frames ([PR #50](https://github.com/XinmiaoZhao/NikonFirmwarePatch/pull/50)).
- Failed, missing or over-budget NEF writes attempt to create `Z8PRESTP.BIN`. Its presence blocks further extra NEFs and prompts JPEG fallback; restarting does not clear it. A primary-card stop also affects the shared secondary RAW buffer. See the [stop-file guide](stop-file.md#english-summary).
- Some lens-correction blocks (distortion and vignetting), a grayscale subimage and XMP correction metadata are absent, so applications such as Lightroom cannot apply the in-camera lens corrections ([#23](https://github.com/XinmiaoZhao/NikonFirmwarePatch/issues/23)).
- Retouch › NEF (RAW) processing refuses pre-capture NEFs: their header has three sub-IFDs and the camera's reader requires six ([#27](https://github.com/XinmiaoZhao/NikonFirmwarePatch/issues/27)).
- Series playback does not group pre-capture bursts correctly; with RAW only, the burst-start file type in the metadata reads JPG ([#23](https://github.com/XinmiaoZhao/NikonFirmwarePatch/issues/23)).
- With the still-photo tools installed, C15/C30 still writes NEF/JPEG in FX or DX. C15 through C120 use JPEG for compressed photos and disable HEIF and the added image areas.

### Log and desqueeze

- Editing software can misread Log. Resolve identifies S-Log3/Log3G10 clips as Rec709 (Scene); assign the input gamut and curve in the media pool. See [Log settings and grading](log-colour.md#english).
- S-Log3 and Log3G10 colour is fitted: their recording matrices are fitted to the decoded same-scene N-RAW, so some scenes or low light can show a colour cast. See the [colour report](log-colour-report.en.md).
- S-Log3 keeps the stock non-negative clamp. See the [colour report](log-colour-report.en.md) for saturated cyan-blue, shadows and other exposures.
- Log3G10 recordings omit the F mapping that RED applies when decoding N-RAW; apply the [F LUT](../luts/README.md) in post if needed.
- Desqueeze changes the display geometry only; recordings keep their pixel aspect. Playback uses the current factor, so switch it or turn it off when reviewing clips from other lenses.

### ProRes

- Resetting the movie menu does not reset the added grade; select the desired grade again.
- Dimensions and frame rates remain those of stock ProRes 422. ProRes RAW and 3:2 are not added.

### Pixel shift

- **v0.3.0/v0.3.0-r1 recognize only groups whose first file number is `0001`, `2049`, `4097`, `6145` or `8193`**; other groups give an empty list ([issue #17](https://github.com/XinmiaoZhao/NikonFirmwarePatch/issues/17)). v0.4.0 fixed group recognition. On camera, 4- and 16-frame groups starting at 4660 and 4664 merged successfully.
- The list does not show how many frames were refused or why. Frames recognized as pixel shift but refused by the format or completeness checks are omitted, so an empty list does not prove that the card has no pixel-shift shots. If a complete camera group is still missing, keep the originals and report it.
- Requires complete 4/8/16/32-frame FX/L 8256×5504 14-bit lossless NEF groups. HE/HE★, DX, incomplete and duplicate groups are unsupported.
- Thumbnails show the first frame. View the merged NEFX on a computer; camera playback does not display the merged result.
- Output is 8256×5504 for 4/8 frames and 16512×11008 for 16/32. Repeated merges use new filenames without overwriting inputs or earlier outputs.

### SDR HEIF

- With SDR HEIF selected, HDR overlay and multiple exposure are disabled and the photo menu's time-lapse movie is fixed to H.265 10-bit, as with stock HLG. Selecting JPEG restores them.
- C15 through C120 cannot shoot HEIF. These modes use JPEG for compressed photos and disable HEIF; an ordinary release mode restores the active bank’s saved preference.
- HEIF support varies by application. The files are confirmed to open with correct colour in macOS Preview, iPhone Photos, Windows 11 Photos and the Xiaomi 13 Ultra gallery; other applications, devices and system versions may not read them correctly. See the [SDR HEIF guide](sdr-heif.md#compatibility) for how each platform is handled.

See the [SDR HEIF guide](sdr-heif.md).

### Still crop ratios

- Return the image area to FX before installing other firmware. Stock firmware and packages without the still-photo tools lack the parameters for the new areas; live view can keep retrying or stay black.
- The added areas are not available in high-speed frame capture. C15/C30 offer only FX and DX; at C60/C120 Choose image area is unavailable, as on the stock camera.
- Pixel dimensions are correct, but the metadata reuses existing stock crop codes: exiftool shows 4:3 as "5:4 Crop", 2.39:1 as "3:2 Crop" and 65:24 as "2.8x Movie Crop".

See the [still crop guide](photo-crop.md).

### N-RAW 3:2 and N-RAW tiers

- 3:2 is limited to the N-RAW 12-bit 3:2 (NEV) file type: 8.3K 30/25/24p (8256×5504) and 4.1K 120p to 24p (4128×2752). 8.3K 3:2 stops at 30p, and ProRes/H.265 stay 16:9. The i menu has no file type item; switch in the video recording menu.
- After leaving 3:2, the focus point can remain on an extra row; press the multi selector once to return to the 16:9 grid.
- In N-RAW 3:2, auto-area AF and subject-tracking AF may not use the top and bottom rows of focus points: auto-area AF may light its in-focus boxes only as far as the second row from the top and bottom, and a subject-tracking AF frame placed on the outermost row may move one row inward when OK is pressed.
- Compatibility metadata maps Fine to High and Basic to Normal for two-tier readers. Those labels cannot distinguish all four actual encoding grades.
- Basic uses a 1.0-bit/pixel budget, with reduced fine texture observed in camera samples. 8.3K 3:2 High uses 2.5 bits/pixel versus 3.0 for ordinary 8.3K 30/25/24p High.

### Live Photo & FilmSim — No-Fenestra Pure EL1 (V71.7-r31 / C 4.16, Recommended)

- **Enabling 3D LUT causes unstable frame rates.** Trigger: activating real-time `.cube` 3D LUT preview (especially in the EVF, under heavy AF-C tracking, or combined with HDF and grain). Consequence: real Z8 telemetry shows 3D LUT adds ~5.7 ms median (up to ~11.7 ms under AF contention), pushing EVF + HDF + Grain frame time from ~16.6 ms to 22.5–24.0 ms and causing noticeable frame-rate instability. Disable 3D LUT or turn off LUT Live View Preview for smooth shooting. 14-bit `.NEF` remains untouched, `.cube` files are capped at 2 MiB, and Movie mode suspends the LUT pool to `0 B`.
- **3-Style HDF + Dynamic Film Grain + Live Photo performance (without 3D LUT).** Without 3D LUT, the CEVA-XM6 hardware DSP averages ~8.43 ms (well inside the 16.67 ms 60 Hz budget), so 3-style HDF (Standard / Black Mist / White Mist), dynamic twisted-torus Zf Grain (including unlocked Live Medium/Large sizes and 12 Mbps HEVC), and HDF + Grain stay smooth (~60 fps on LCD and EVF). Adding Live Photo uses reverse single-pass `Layer 0 → Live` sharing, EVF `hold_60hz` locking, AF-S `EV_C0` real-exposure gating, pre-encoded NCDT, and `PAIRQ` background copy for smooth LCD/EVF framing and ~29.97 fps Live `.MOV` clips.
- **Live Photo requires JPEG output and waiting for `◎LIVE` to finish saving (`PAIRQ` power-loss resume).** Trigger: shooting RAW-only (`.NEF`) or `HEIF` (`.HIF`), or switching to Movie mode, rapidly entering Playback, powering off or ejecting a card during post-roll (~1.5 s) or saving. Consequence: use `JPEG` or `RAW + JPEG` to pair Live `.MOV` clips; interrupting Wave5 handoff drops the clip and risks a hang. Unconfirmed AF-S white-box presses no longer spin `◎LIVE` (silently discarded after 500 ms). Interrupted Apple `100LIVE_` secondary-card copies resume safely on next boot via `PAIRQ.BIN/.BAK`.
- **Zero-`.wlm` / zero-`STARTUP-Z8.0` deployment and Safe Bypass.** Trigger: flashing `Z_8_NNNN.bin` without a `FENESTRA/` folder on the card, booting with no card, placing `SAFE.FLAG` on the card root, or omitting user-supplied `ZF_GRAIN.BIN`. Consequence: Pure EL1 exports and requires zero `.wlm` files and zero `STARTUP-Z8.0`; create an empty `FENESTRA/` directory on the memory card (or use `Setup Menu → Z8 Extensions → Create FENESTRA/ on Card`) to activate. Without `FENESTRA/`, with no card, or with `SAFE.FLAG` present, extensions stay `0 B` dormant (Safe Bypass). Supply your own `ZF_GRAIN.BIN` inside `FENESTRA/` if using Zf grain.
- **Native S&Q dual-pipeline support and read-only WinLab USB PTP boundary.** `V71.7-r31` (`Z_8_0416.bin`, C 4.16, Build ID `0xb99c5ff2`) covers both Pipeline A (H.265 / H.264 / Proxy MP4) and Pipeline B (ProRes 422 HQ / ProRes RAW HQ / N-RAW) with dual VPS + SPS VUI FPS override, Nikon `NCTG` Tag `0x0016` playback FPS override, automatic audio mute, and native UI entries in Video Shooting Menu Row 45 (Page `0x551`), `g2` Custom Controls Row 94, and `g1` Video `i`-Menu Row 39. For visible slow motion (`Slow 24p`), set camera video frame rate to 60p (2.5×) or 120p (5.0×). The built-in WinLab USB PTP probe is strictly read-only telemetry with zero write commands.
- **Mutually exclusive with Fenestra edition, automatically includes relocated NFP v0.5.1, and rollback notes.** `live-filmsim-nofenestra` and `live-filmsim` cannot be selected together; selecting `live-filmsim-nofenestra` automatically includes all four relocated NFP v0.5.1 groups (`Pool #6 = 0x001C2000`). Prior milestones `V71.7-r25` (C 4.10) and `V71.7-r29` (C 4.14) were physical-camera tested; current **`V71.7-r31` (`Z_8_0416.bin`, C 4.16) passes all offline static hard-audits, Host ASan/UBSan, XM6 DSP 69/69, ARM64 Unicorn 44/44, and Unified QEMU 11.1.1 6-flow Native S&Q E2E and awaits physical-camera sign-off (`physical_camera_verified = false`)** — do not use for irreplaceable work. Return Image Area to `FX` before flashing stock or non-photo-tools firmware, and delete `Z_8_NNNN.bin` from the card root after updating.

### Live Photo & FilmSim Suite (Fenestra 5-Plugin Edition, V71.7-r17)

- **Enabling 3D LUT causes unstable frame rates.** Trigger: enabling real-time 3D LUT preview (especially in EVF, under AF-C contention, or combined with HDF and grain). Consequence: real Z8 telemetry shows 3D LUT adds ~5.7 ms median (up to ~11.7 ms under AF contention), pushing EVF + HDF + Grain from ~16.6 ms to 22.5–24.0 ms; disable 3D LUT or LUT Live View Preview to restore smooth live view.
- **Wait for `◎LIVE` to finish saving before playback, mode switch, power-off or card removal (freeze/black-screen risk).** Trigger: switching to Movie mode, repeatedly pressing Playback (especially with Image Review on), powering off, pulling the battery or ejecting a card while `◎LIVE` is still capturing post-roll (~1.5 s) or saving (`Busy`). Consequence: Wave5 hardware handoff (up to 3 s drain) is interrupted, aborting the `.MOV` (and secondary-card twin copy) and in edge cases risking a **black screen, unresponsive playback or camera hang** requiring a battery pull (which triggers boot-guard safe bypass). Always wait until `◎LIVE` returns to steady ready before switching modes, playing back or turning off the camera; also wait ~1.5 s after entering Live View for the pre-roll buffer to fill.
- **Live Photo requires JPEG output (RAW-only `.NEF` or `.HIF` HEIF will not pair).** Trigger: shooting RAW-only (`.NEF`) or `SDR HEIF`/`HLG HEIF` (`.HIF`) without `.JPG`. Consequence: Live pairing requires a `.JPG` write ticket; `.HIF`-only aborts immediately and `.NEF`-only discards the clip after timeout. Use `JPEG` or `RAW + JPEG` for Live Photo.
- **EVF live view drops frames and stutters when all features are enabled.** Trigger: using the EVF (1280×852, 56% more pixels than the 1024×682 LCD) with real-time 3D LUT preview, optical HDF, grain and Live Photo all turned on. Consequence: per-frame time exceeds the 60 Hz budget (16.7 ms) and triggers cooperative sleep and pacing fallback, causing noticeable EVF stutter while the rear LCD remains mostly usable. Mitigation: disable Live View Preview or turn off HDF or grain when shooting through the EVF.
- **Live Photo `.MOV` clips drop or repeat frames under heavy load.** Trigger: recording Live Photo while 3D LUT, HDF or grain are enabled (especially via EVF, during panning, or in rapid shooting). Consequence: asynchronous Layer 0 push cadence mismatches the Live encoder grace window or triggers shared-feed fallback, producing dropped/repeated frames in the `.MOV` clip; firing another shot while `◎LIVE` is `Busy` saves the still normally without a paired Live clip.
- **Enabling 3D LUT before HDF can cause CEVA-XM6 fallback.** Trigger: activating 3D LUT preview first so the workspace allocates without a 512 MiB boundary guard, then enabling HDF in `filmsim.wlm`. Consequence: if a preview bank straddles a 512 MiB boundary, XM6 falls back to ARM NEON and lowers preview frame rate. Reset the preview pool in `lut.wlm › Debug Settings` or reboot to restore hardware acceleration.
- **All 6 open-source files in `FENESTRA/` must be copied to the card root (supply `ZF_GRAIN.BIN` yourself for grain).** Trigger: flashing `Z_8_NNNN.bin` without copying `STARTUP-Z8.0` and the 5 `.wlm` plugins, or omitting `ZF_GRAIN.BIN`. Consequence: missing `STARTUP-Z8.0`/`.wlm` prevents plugins from loading; missing `ZF_GRAIN.BIN` disables film grain (3D LUT, HDF and Live Photo still work). Disabling a `.wlm` plugin takes effect after reboot.
- **3D LUT applies to preview, JPEG and Live Photo only; `.NEF` is untouched and Movie mode suspends the pool.** Trigger: loading a `.cube` LUT (max 2 MiB per file under `FENESTRA/LUTS/<category>/` or `FENESTRA/`) for RAW+JPEG shooting or switching to Movie mode. Consequence: 14-bit `.NEF` stays bit-identical to stock; files over 2 MiB are rejected; entering Movie mode suspends the LUT workspace to `0 B` (video does not use photo LUTs) and restores it when returning to Photo mode.
- **Upgrade, dual-card, plugin and rollback precautions.** Trigger: flashing, switching cards, disabling plugins or reverting to stock firmware. Consequence: failing to return Image Area to FX before flashing stock/non-photo-tools firmware can cause a black live-view screen; delete `Z_8_NNNN.bin` after updating while keeping `FENESTRA/`, `.CFG` and `SC*.REC`; never enable two `.wlm` files with the same ID; ensure the selected card slot in `slotcard.wlm` holds `FENESTRA/`; abnormal power loss can trigger boot-guard safe bypass until a clean power cycle.
- **Selecting this group automatically includes all four relocated NFP v0.5.1 feature groups.** Trigger: selecting `live-filmsim` alone or with other groups. Consequence: outputs the complete V71.7-r17 image with Video Recording, Log Colour, Photo Tools and RAW Pre-capture relocated below `0x40B50000` (`Pool #6` at `0x001C2000`); V71.7-r17 passes all offline Host/ARM64/QEMU suites and awaits final physical-camera sign-off — do not use for irreplaceable work.

See the [Live Photo & FilmSim guide](live-filmsim.md#english).
