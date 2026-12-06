# DS 记录族静态全像核对表（Task 10 Step 5）

日期：2026-12-06。被测对象：整合线 `main.main`（`out-aio-f1/main.main`，SHA-256 见 `integration.json` 的 `hashes.main`，本表不抄该值）。

修复波次 1 换过整合镜像（Q3 暂存地址的修复只动 Q3 代码的三个字节）。在新镜像上重跑本扫描：3204 行命中与首次冻结那次逐行相同，总量表与下表的数字不变。

本表回答三件事：

1. fork 六组的编辑集里，到底有哪些写入者碰了 DS 记录族 `0xA03D5Cxxx`。
2. item `0x1257` 的 +2 字节是否保持原厂空闲语义（六组不写 +2）。
3. spaf 的掩码族 `0xA03D49D04` 与 DS 记录族是否零重叠。

## 方法

扫描四个镜像加一份编辑集：

| 镜像 | 来源 | 作用 |
| --- | --- | --- |
| 整合镜像 | `out-aio-f1/main.main` | 被测对象 |
| vanilla r31 | `out-p0-b/main.main` | 基线（fenestra + NFP v0.5.x 层） |
| stock | `Z_8_0311.bin` 解出的 MAIN | 原厂参照 |
| fork 六组 | `refs/NikonFirmwarePatch/.worktrees/aio-six/build/six/Z_8_0447.bin` 的 EG 载荷 | 「照常」参照 |

编辑集指 AIO apply 的产物：`relocation.map_edits` 映射后的全部编辑，加 `units_relocated/` 下 17 个换址单元的冻结字节。

每个镜像都扫两类 DS 记录族地址的物化形式：

- 字面量池里的 8 字节小端常量（`ldr xN, =0xA03D5Cxxx` 的池项）。
- movz/movk 立即数链（`movz #低位16 ; movk #0x03d4 或 0x03d5, lsl #16 ; movk #0xa, lsl #32`）。中段指令按掩码匹配后用逐指令模拟还原完整值。

族范围：`0xA03D5C000..0xA03D5CFFF` 为记录族本体，`0xA03D5B000..0xA03D5BFFF` 与 `0xA03D5D000..0xA03D5DFFF` 为警戒带（一并报告），`0xA03D49D00..0xA03D49D10` 为 spaf 掩码族。另外核对了 Stage 1 的 12 条 RAM 初始化补丁的 `new_hex`。

扫描脚本在 `reference/scripts/ds_scan.py`，参数见它的文档串。本表两次运行的参数都是默认值（`--build out-aio-f1 --vanilla out-p0-b --out out-aio-ds-scan`）。完整命中清单在 `<worktree>/out-aio-ds-scan/scan.json`（会话产物，不入 git）。

## 总量

计数单位是行：每处物化一行，归属逐行判定。核对表的「fork 写入者」单元格列的是位点，多数未标形式（字面量还是立即数链）；45 行的 14 字面量加 31 链拆分以重跑输出为准（`ds_scan.py` 的汇总打印，以及 `out-aio-ds-scan/scan.json` 的 `kind` 字段）。

| 镜像 | 族内命中（按形式） | 原厂继承 | fork/v0.5.x 层拥有 |
| --- | --- | --- | --- |
| 整合镜像 | 813（782 字面量 + 31 立即数链） | 768 | 45（14 字面量 + 31 链） |
| vanilla r31 | 810（780 字面量 + 30 立即数链） | 768 | 42（12 字面量 + 30 链，v0.5.x 层） |
| fork 六组 | 813（782 字面量 + 31 立即数链） | 768 | 45（14 字面量 + 31 链） |
| stock | 768（全部字面量） | 768 | 0 |

原厂继承的 768 处集中在 `0x4400A5C0` 与 `0x44DBxxxx` 的两张原厂记录表和原厂代码里，四个镜像全部相同：整合与 fork 六组都没有改动任何一处原厂族内字面量。整合镜像的 45 处 fork 拥有命中（14 处字面量加 31 处立即数链）全部落在六组编辑集内。vanilla 的 810 行等于原厂的 768 行加 v0.5.x 层的 42 行（12 字面量加 30 链）；AIO 把 v0.5.x 层换成 fork 六组后，行袋逐键逐数等于 vanilla 的行袋加 spaf 的 3 行（2 处 `0xA03D49D04` 字面量加 1 处 `0xA03D49D08` 立即数链），即非 spaf 部分与 v0.5.x 层逐位一致、spaf 三处为新增。

最强的横向结论：fork 六组镜像与整合镜像的族内地址多重集完全相同（逐地址计数零差异）。整合既没有引入 fork 之外的 DS 记录族写入者，也没有丢失任何一个。

## 核对表

「fork 写入者」列给出整合镜像里的全部物化位点；「stock」列是原厂表/代码里的既有命中（不是 fork 写的）。

| 地址 | 含义 | fork 写入者（整合镜像位点） | stock 命中 | 结论 |
| --- | --- | --- | --- | --- |
| `0xA03D5C26A` `0xA03D5C53A` `0xA03D5C80A` `0xA03D5CADA` `0xA03D5CDAA` | item `0x1257` 活动记录与 A–D 四个存储库的 +2 字节 | 无 | 无（四镜像全零） | 通过。+2 保持原厂空闲 |
| `0xA03D5C269` | H.265 档位（item `0x1257` 的 +1） | h265 编辑 `0x40A102C8`；quality(stars) 编辑 `0x40A413A8` | 无 | 通过。两个位点与 fork 六组逐字节同数同址，「照常」成立 |
| `0xA03D5C0AD` | anamorphic AP1 设置字节 | framing-fixes 编辑 `0x40968790`；anamorphic AP4 编辑 `0x40970BA0` | 无 | 通过，2 处与 fork 六组一致 |
| `0xA03D5C0DD` | log 色彩类型字节 | log 编辑 `0x40B009B8` | 无 | 通过，1 处一致 |
| `0xA03D5C029` | prores VALUE_RAM / quality GRADE_RAM（存储的选择） | stars 编辑 `0x40A413B0`（1 字面量）加 prores 两个编辑里的 14 处立即数链（`0x40A00014` 到 `0x40A0022C`） | 无 | 通过，15 处一致 |
| `0xA03D5C02A` | prores STASH_RAM（VALUE_ITEM +2，回放剪辑的档位暂存） | prores 编辑 `0x40A001FC`、`0x40A00200`、`0x40A00250`、`0x40A00254` | 无 | 通过，4 处一致 |
| `0xA03D5C014` | FILE_TYPE_RAM（DS item `1206`） | opengate 单元 `0x40960458`；Q3 立即数链 `0x4095113C`、`0x40951140`；stars 编辑 `0x40A413A0` | 2 处（原厂表） | 通过，4 处一致 |
| `0xA03D5C02B` | opengate OG_FLAG（开放标志，非 DS item） | opengate 单元 `0x40960B30` | 无 | 通过，1 处一致 |
| `0xA03D5C0AE` | opengate OG_MEM（DS item `122C` 的 +2/+3，另一 N-RAW 模式位） | opengate 单元 `0x40963188` | 无 | 通过，1 处一致 |
| `0xA03D5C274` | opengate SIZE_RAM（DS item `125A`） | opengate 单元 `0x409632A8` | 2 处（原厂表） | 通过，1 处一致 |
| `0xA03D5C27C` | opengate RATE_RAM（DS item `125C`） | 无（由基址加偏移计算） | 2 处（原厂表） | 通过，与 fork 六组一致 |
| `0xA03D5C028` | prores VALUE_ITEM（WbMovieSameStill，DS type 0） | 无（走原厂设置引擎） | 2 处（原厂表） | 通过 |
| `0xA03D5BFFC` | prores MOVIE_BLOCK 基址（DS group 12h，0x2D0 字节） | 无（构建期常量，不物化） | 5 处（原厂表） | 通过 |
| `0xA03D5C000` | DS 记录区基址 | framing-fixes 编辑 `0x40968138`（作加偏移的基址用） | 不适用 | 通过，基址引用，见「方法边界」 |
| `0xA03D5C290` | Q3 的 movie block 暂存字（`MOVIE_BLOCK+0x294`，同时是原厂表里的一条记录基址） | Q3 立即数链 10 处（`0x40951100` 到 `0x40951324` 区间共 12 行链，其中 2 行是 `0xA03D5C014`，已计入上一行） | 2 处（原厂表） | 与 fork 六组和 vanilla 三方一致（各 12 处 = 2 处原厂表字面量 + 10 处 Q3 链），v0.5.x 层既有用法，非本次整合引入 |
| `0xA03D49D04` | spaf 设置块掩码基址 | spaf-menu 单元 `0x40A31D80`、spaf-gate 单元 `0x40A31F30`（换址前在 fork 布局 `0x401AA380`、`0x401B2130`） | 3 处（原厂数据） | 通过，2 处均为 spaf 单元 |
| `0xA03D49D08` | spaf 掩码照片字（+4） | spaf-menu 单元立即数链 `0x40A31B7C`（fork 布局 `0x401AA17C`） | 无 | 通过，1 处为 spaf 单元 |
| `0xA03D49D0C` | spaf 掩码视频字（+8） | 无（由基址 `+8` 计算得出） | 无 | 通过 |

## 专项判定

1. **item `0x1257` 的 +2 保持原厂空闲**：五个 +2 地址（活动记录加四个库存储）在整合镜像、vanilla、stock、fork 六组四个镜像和整个编辑集里命中数全部为零。fork 自己的记载（`z8videoorientation/patcher.py` 对全 EG 的字面量与 movz 链零命中扫描）与本表独立复核一致。video-orientation 不在六组内，`0x1257 +2` 无任何写入者。
2. **H.265 档位 +1 照常**：`0xA03D5C269` 在整合镜像里的两个位点（h265、quality）与 fork 六组镜像完全相同。vanilla 里同样两处（v0.5.x 层的对应代码，同地址）。
3. **anamorphic / log / prores 各字节**：见上表，各自的位点集合与 fork 六组逐项相等。
4. **spaf 掩码族与 DS 记录族零重叠**：两族地址区间本身不相交；实测上，整合镜像里 spaf 单元拥有的 `0xA03D5Cxxx` 字面量/立即数链为零，spaf 之外的非原厂 `0xA03D49D04` 族命中为零。spaf 的三个掩码字（基址、+4、+8）只出现在 spaf 单元里，DS 记录族（`0xA03D5B/0xA03D5C` 段）的 42 处 fork 命中全部在非 spaf 的六组编辑与单元里（fork 拥有共 45 行：DS 记录族 42 行、掩码族 3 行；5B 段为零）。
5. **12 条 Stage 1 RAM 初始化补丁**：`new_hex` 里零 DS 记录族字面量。它们改的是数据镜像段里的菜单描述符指针（指向 `0x40xxxxxx` 代码/表区）。

## 方法边界

- 「物化形式」覆盖字面量池与 movz/movk 链，与 fork 自己给 `0x1257 +2` 空闲性做证明时的统计方式一致。扫描脚本定义了 32 位 movk 的匹配尾（MOVK_03D_TAIL_W）但没有把它加进候选循环，所以 `movk wN, #0x03d4/0x03d5, lsl #16` 形式的 w 寄存器链会漏扫；四个镜像用同一逻辑扫描，横向结论（多重集一致、逐项同数）不受影响。基址加立即数偏移的计算式访问（例如 framing-fixes 拿 `0xA03D5C000` 当基址、spaf 拿 `0xA03D49D04` 加 `+4/+8`）无法当字面量枚举，本表用横向对照约束：fork 六组与整合镜像的族内多重集零差异，说明整合没有改动 fork 的任何一处物化访问；vanilla 与整合在非 spaf 地址上逐项同数，说明这些访问模式与既有 v0.5.x 层一致。
- `0xA03D5C290` 是 Q3 暂存字，同时是原厂表里的记录基址。这是 fork（及更早的 v0.5.x 层）的既有设计，三镜像同数，本次整合未触碰。记录在案，供后续如需深究时追踪。
- 归属判定用 `windows.json` 单元窗、fenestra 区（`diff_audit` 同源的 custom_banks 解析）和映射后编辑区间三层取最小包含者。vanilla 镜像不带归属表，它的行不做单元/编辑归属；总量表对 vanilla 的拆分（768 行原厂加 42 行 v0.5.x 层）来自与 stock 行袋的逐键差，不是归属判定的产物——那 42 行 v0.5.x 层命中按其位点归 v0.5.x 层，其余 768 行为原厂。上表「stock 命中」列以 stock 镜像的直接扫描为准。
