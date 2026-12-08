# 记录：rows96 行标签 id 残留修复（四字 0xC41 改 0xCB3）在整合线上的再冻结

日期：2026-12-08。本文件记这次修复在整合线上的做法和验证结果。哈希与 Build ID 的权威来源是 `integration.json`。任务要求本文件抄录新旧包的值，每一处抄录都注明对应的字段。

## 根因

spaf 的 96 行表（rows96.bin，4,224 B，整段携带字节）里，行 17（photo item 0x33A5）与行 95（video g6 item 0x31F3）的两个 id 字段（44 字节行的行内偏移 0 与 8，文件偏移 748、756、4180、4188）在 2026-12-06 的标题 id 迁移时没有跟着改，仍请求 0xC41（十进制 3137）。3137 是 opengate-nraw 字符串表的首个 id，所以真机上「活动拍摄对象侦测选项」菜单这两行的标签命中字符串表行 3137，显示分辨率文本「[FX] 8256×5504  30p」。这是 fork 自身的缺陷，任何同时带 spaf 和 opengate 的 fork 构建都有；细节与四触点清单见 fork 仓库的 `docs/sp-af.md`。

## fork 修复

- 提交：`bed4d86`（修复，含守护测试、钉定更新与配方再冻结）和 `06fa01a`（文档），分支 `feature/aio-six`；随后合并进主 checkout 的 `all-in-one`（合并提交 `1c96e59`）。整合线只读使用，未改动 fork。
- 改法：四个小端字 0xC41 改 0xCB3，长度不变。0xC40 与 0xC42 保持原值。六个 spaf 预编译单元字节不变（单元源未改，用钉定的 LLVM 19.1.7 重编译后与 `resources/` 的字节逐一相同）。
- fork 侧证据：新守护 `tests/test_spaf_data_message_ids.py` 以 u16/u32 两种宽度扫描 `z8spaf/data/` 全部 `.bin`，红转绿；全量 281 条通过（0 跳过 0 失败）；`check_repository --all` 0 findings；`validate_combinations`（双档案）PASS。细节见 fork 侧的 `rows96-fix-report.md`（主仓库 `.superpowers/sdd/2026-12-05-fenestra-r31-aio-integration/`）。

## 整合线做了什么

### 第一步：重 vendor

`vendor.lock.json` 的源提交从 `2eba932967c576ab84b1dc5d346626a59c8e2959` 换成 `06fa01a8e7122a6b950453830a8df15747960732`。闭包共 244 个文件，没有增删，2 个变化（`z8spaf/data/rows96.bin`、`resources/combinations.json`），242 个不变。`06fa01a` 在 `bed4d86` 之上只改 `docs/`（闭包外），所以 vendor 的字节就是修复提交的字节。

| 文件 | 变化 | 来源 |
| --- | --- | --- |
| `z8spaf/data/rows96.bin` | 四个小端字 0xC41 改 0xCB3（gitignore 的字节件，按 lock 核对；sha256 94dc7a45…，等于 fork 侧钉定） | 修复提交 `bed4d86` |
| `resources/combinations.json` | 1 行，只改 96 行表 span 的 `new_sha256`（整档 sha256 8317b6d8…，等于 fork 侧 REVIEWED_RECIPES_SHA） | 修复提交 `bed4d86` |

钉定核对：rows96 与 combinations 之外，六个 `resources/spaf-*.bin` 的哈希与 fork 侧修复后的产物逐一相同（spaf-core f501d319…、spaf-text fa3bf200…、spaf-menu 1f251293…、spaf-gate b7988ba2…、spaf-arena a4165916…、spaf-dualbox 12bcf7a6…），`vendor_snapshot.py verify` 通过。

### 第二步：重编译换址单元

`relocation.py` 重跑（编译器 LLVM 19.1.7，与上一波相同）。17 个换址单元全部字节不变，`windows.json` 一字未改。这与 fork 侧「单元源未改、重编译等于预编译字节」一致：这次的修复只动数据文件，不动任何单元。`units_relocated/` 与 `windows.json` 本波没有 git 差异。

### 第三步：测试与守护

本波没有改任何测试与工具代码。上一波已就位的契约检查「每条已应用的 fork 编辑都在镜像里」本身就覆盖行表字节：修复前的镜像（out-aio-g2）在新 vendored 组合下重跑 `contract_runner.py`，在第一条行表字上就报错：

```
FAIL: Contract: fork edit at 0x43a9a0c4 (sp-af: custom 96-row table: 4,224 B of carried bytes (rows96.bin)) is missing from the image
```

0x43a9a0c4 正是 96 行表 span（VA 0x43A99DD8）加文件偏移 748 的第一个标签字。取证输出是会话产物，不入 git。

### 第四步：再冻结

`integration.json` 用 `update_integration_pins.py --build-dir out-aio-h1` 更新了五个哈希、Build ID、apply_final 之前的 main 哈希与 Build ID、`contract.pins`（derive 输出与旧值逐项相同，没有打印任何变化）。`vendor_base_commit` 换成 `06fa01a…`。`freeze` 节记本波（fix rows96 label ids），`freeze.previous` 是 spaf 标题 id 波，再往下不变。之后 `--contract-report`、`--diff-audit-report`、`--unit-tests`、`--runs`、`--method` 把验证记录写进同一文件。

### 第五步：固件迁移

待刷包与配套文件迁到主仓库的交付目录（本波起旧份进 `freeze3/` 子目录留档），z8-qemu 的三个镜像文件（`MAIN_0416p0.bi`、`Z_8_0416.bin`、`Z_8_0416.dec`）旧份改名 `.freeze3` 后新份就位。刷机前的步骤见 `plan-device-stages.md`。

## 新旧包

| 项 | 上一份（交付过的那一份，会话 aio-003 所测） | 本份 |
| --- | --- | --- |
| 包 `Z_8_0416.bin` 的 SHA-256 | `6e494f6fcb47e2ea4a509b3171ea3d63742364ccdb40279c67c5c80670357404` | `3e247343b0fa9dd13cf26f986f087d51c73beb47dfe6c6c23c1a40a361c1b058` |
| `main.main` 的 SHA-256 | `77918a573dac9c3df4f5c890e19b0fb8ec4c75e4df6c357b2438c760c14442c6` | `5fcbaa7e2249870bfcae3310f626dbacc992c8007be7f0d8017ec413818af15a` |
| Build ID | `0x3917f427` | `0xdf8c5cb2` |
| `integration.json` 字段 | `freeze.previous.hashes.package`、`freeze.previous.hashes.main`、`freeze.previous.build_id` | `hashes.package`、`hashes.main`、`build_id` |

镜像差异是 8 字节、5 个对齐字，逐字核对过（旧载荷 `MAIN_0416p0.bi`，sha256 77918a57…，对新 `main.main`）：

| 位置 | 字节数 | 内容 |
| --- | --- | --- |
| 0x43A9A0C4、0x43A9A0CC（行表文件偏移 748、756，行 17 的两个 id 字段） | 各 1 | 0xC41 改 0xCB3 |
| 0x43A9AE2C、0x43A9AE34（行表文件偏移 4180、4188，行 95 的两个 id 字段） | 各 1 | 0xC41 改 0xCB3 |
| 0x401FE060 | 4 | Build ID（0x3917f427 改 0xdf8c5cb2，apply_final 按公式重盖） |

没有别的差异。`build.py`、`apply.py`、`bundle.py`、`relocation.py`、`windows.json` 都没有改动。基底差异检查（D 门）没有遇到需要新规则的字节。

对照再保险：对本任务书里点名的旧载荷（`MAIN_0416p0.freeze2.bi`，sha256 55e39877…，spaf 标题 id 修复前的镜像）逐字 diff，差异 31 字节、18 处 = 上一波 27 字节标题 id 迁移（13 处，见上一波 `freeze.previous.image_delta`）加本波 4 个行表字节，Build ID 位点重叠，全部可归因。

## 验证结果

| 项 | 结果 |
| --- | --- |
| 全部 AIO 测试 | 197 条通过，0 跳过，0 失败（数量与上一波相同，本波没有改测试） |
| 两次完整构建（`out-aio-h1`、`out-aio-h2`） | 五哈希逐项相同；两个输出目录 338 个文件逐文件相同；第二次构建的 `[NFP-AIO] apply_final pins` 行报 matches |
| `contract_runner.py` | PASS（vendored 契约 PASS，33 处替换，1416 条编辑在镜像里，8 条按规则跳过、14 条由换址单元顶替，Guard A 7 个单元，RAM 别名普查 0 命中，Q3 暂存字与 vanilla 相同） |
| `diff_audit.py` | PASS（窗口外 0 字节，`revert_residual` 空；`revert_window_differences` 仍是 0x40980000 与 0x44D53A80 两组，与上一波结构不变；差分总数 5102 段 29,926 字节，与上一波相同——行表 4 字节在 fork_edits 类内替换，不改变类字节数） |
| fork 侧全量 | 281 条通过，0 跳过，0 失败（在 `06fa01a` 的独立克隆里重跑，含 gitignore 字节件与钉定 clang 19.1.7） |
| 引导冒烟（会话 aio-004） | 结果见 `qemu-smoke.md` 的 aio-004 节 |
| Stage 0 台账 | `[NFP-AIO] Applied the six-group bundle` 行的计数与 `integration.json` 的 `pipeline.stage0_apply_report` 逐项相同（451 回退窗、1417 编辑、14 换址单元、值扫描 0 命中） |

## 产物核对（从包实测，非只信构建日志）

用 `cut_main_payload.py` 从 `out-aio-h2/Z_8_0416.bin` 解包切出 MAIN（81,807,709 B，五个模块 CRC 加包 CRC 全过，SHA-256 等于 `hashes.main`）：

- 96 行表 span（VA 0x43A99DD8，4,224 B）逐字节等于 vendored `rows96.bin`；
- 偏移 748、756、4180、4188 四个字 u16 与 u32 都读 0xCB3；
- 4,224 B 内以 u16/u32 两种宽度扫描，0 无 0xC41 残留。

## 没有覆盖到的部分

引导冒烟不按键，到不了「活动拍摄对象侦测选项」页，所以这次修复的运行期表现还没有在 z8-qemu 里看过。离线证据是契约检查的行表字节核对。运行期证据要等用户按 `plan-manual-checklist.md` 第 14 项目视核对，真机上按 `plan-device-stages.md` 第一阶段第 7 项核对。

## 环境偏离

- 构建命令与输入：`python3 -B research/z8-live/from-stock-v71r7/build.py --variant nofenestra --stock <主仓>/refs/NikonFirmwarePatch/firmware/Z_8_0311.bin --qemu-root <主仓>/refs/z8-qemu-ycx81 --core-clang <主仓>/tools/llvm-18.1.8-noble/usr/lib/llvm-18/bin/clang --output-dir out-aio-h1`（h2 同式）。环境先 `source <主仓>/tools/env.sh`（LLVM 21 在 PATH 首位，LLVM 18/19 的库在 LD_LIBRARY_PATH），Python 用 worktree 的 `.venv`。字体走 WSL 自动探测 `/mnt/c/Windows/Fonts/msyh.ttc`。
- 换址单元的编译沿用 `relocation.py` 的默认查找（主仓 `tools/llvm-19.1.7/bin/clang`），没有设 `NFP_AIO_CLANG`。
- fork 独立克隆跑测试时补了两类 gitignore 文件：`resources/*.bin`、`z8spaf/data/**/*.bin`（从 fork worktree 拷贝，字节与 vendored lock 相同），PATH 里放上钉定的 LLVM 19.1.7 让 83 条编译对拍用例不跳过。
