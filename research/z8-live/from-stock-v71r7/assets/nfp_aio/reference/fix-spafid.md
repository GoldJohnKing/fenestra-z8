# 记录：spaf 标题消息 id 修复（0xC41 改到 0xCB3）在整合线上的再冻结

日期：2026-12-06。本文件记这次修复在整合线上的做法和验证结果。哈希与 Build ID 的权威来源是 `integration.json`。任务要求本文件抄录新旧包的值，每一处抄录都注明对应的字段。

## 根因

spaf 页标题用的消息 id 是 0xC41，也就是十进制 3137，而这个数是 opengate-nraw 在 fork 字符串表里的首个 id。0x4032E130 解析链上的 spaf 段先比较、先命中，把别的页面请求的 3137 号文本换成了 SP 页标题。

展开说明三点：

- 链的顺序是快门声段、fenestra 段、spaf 段。spaf 段是换址后的 `spaf_menu_text`（入口 0x40A311A8）。它的分类器对 w1 做 `cmp w1, #0xC41`，命中就返回 SP 页标题。语言 0 的标题是 Active subject detection options（64 字节），语言 8 是「活动拍摄对象侦测选项」（20 字节）。
- fork 字符串表的登记表是 `vendor/z8patch/shared.py` 的 `STRING_IDS`，3137 到 3141 分给 opengate-nraw。画幅尺寸页首行和视频 i 菜单主拨盘条第一个 3:2 档请求的都是 3137。
- 真机第一阶段用的是上一份镜像（包哈希见 `integration.json` 的 `freeze.previous.hashes.package`）。用户看到 N-RAW 下画幅尺寸页首行显示 SP 页标题，缺陷由此发现。这是 fork 自身的缺陷，任何同时带 spaf 和 opengate 的 fork 构建都有。

## fork 修复

- 提交：`2a514d8`（修复，含测试、单元固定值与配方再冻结）和 `2eba932`（文档），分支 `feature/aio-six`。
- 改法：标题 id 改到 0xCB3（十进制 3251，超过七组字符串表的最大 id 3250）。改动四处：`z8spaf/src/core.S` 分类器的比较指令、同一文件数据尾的消息 id 字、`z8spaf/src/text.S` 九个跳板的比较指令、`z8spaf/data/page-data.bin` 里请求标题的两行（偏移 3268 与 4468）。
- fork 侧证据：碰撞守护测试先失败后通过，差分测试改成配对场景，全量 279 条通过。细节见 fork 仓库的 `docs/sp-af.md`。

## 整合线做了什么

### 第一步：重 vendor

`vendor.lock.json` 的源提交从 `519ab5727d7941e3e3357a2b7ec1ce0705764961` 换成 `2eba932967c576ab84b1dc5d346626a59c8e2959`。闭包共 244 个文件，没有增删，9 个变化，235 个不变。

| 文件 | 变化 | 来源 |
| --- | --- | --- |
| `z8spaf/src/core.S` | 标题 id 改到 0xCB3，注释同步 | 修复提交 `2a514d8` |
| `z8spaf/src/text.S` | 九个跳板的标题 id 改到 0xCB3 | 修复提交 `2a514d8` |
| `z8spaf/data/page-data.bin` | 两处小端字 0xC41 改 0xCB3（gitignore 的字节件，按 lock 核对） | 修复提交 `2a514d8` |
| `z8spaf/diff.py` | `assert_same` 增加 `ignore` 参数 | 修复提交 `2a514d8` |
| `resources/compiled.json` | spaf-core 与 spaf-text 的 sha256，加六个 spaf 单元的源指纹 | 修复提交 `2a514d8` |
| `resources/combinations.json` | 3 行，只改 `new_sha256`（spaf-core、spaf-text、checkbox page data） | 修复提交 `2a514d8` |
| `resources/spaf-core.bin`、`resources/spaf-text.bin` | 新单元字节（gitignore 的字节件，按 lock 核对） | 修复提交 `2a514d8` |
| `features.py` | `selected_features` 的报错文字改为列出两种选择，判断条件没变 | fork 修复波次 2 的提交 `7e7f6e5` |

两点与派发时的预期清单不同，如实记录：

- `features.py` 也在变化清单里。上一次 vendor 的基点是 `519ab572`，fork 修复波次 2 的两个提交（`13c9179`、`7e7f6e5`）没有重 vendor 过，这次一并带进来。闭包内的效果只有这一处报错文字。
- `docs/sp-af.md` 不在变化清单里。vendor 闭包不含 `docs/`，这个文件只在 fork 仓库里变了。

### 第二步：重编译换址单元

`relocation.py` 重跑（编译器仍是 LLVM 19.1.7）。17 个换址单元里只有 spaf-core 与 spaf-text 的字节变了。`windows.json` 只改这两个单元的 `sha256` 字段；窗口、入口、`placement_source`、`old_base` 都没变。

| 单元 | 字节数 | 旧 sha256 | 新 sha256 | 字级差异 |
| --- | --- | --- | --- | --- |
| spaf-core | 1552（不变） | `9bb42f677c18ce448d284cd4d3dd0293f3f427ed75c519737fbd31d085e02de8` | `095a0143d99caac2f881136cd82c0d00bc2674c0c6c74cafcfaf0a1c2dba8017` | 2 个字：+0x4D8 比较立即数 0xC41 改 0xCB3；+0x5CC 数据字 0xC41 改 0xCB3 |
| spaf-text | 184（不变） | `bb7fe36b5eb9732c635e4c1c92ef957d7b775c5ffd7962a74e46fde328f32178` | `7afb8ba28bfb6122eb18fd54c6cc3605f263b5bef89e4f51b0ca6ba3d8db65ef` | 9 个字：九个跳板的比较立即数 0xC41 改 0xCB3 |

换址改写的那些字（spaf-core 的 +0xD0、+0xD4、+0xDC、+0xE0，spaf-text 的十个分支字）新旧完全相同，位置也相同。

### 第三步：测试更新

1. `tests/test_chain_exec.py` 的四输入用例：「命中 spaf」的输入从 0xC41 改成 0xCB3。0xC40 空串用例在差分套件里保留。
2. 新增回归用例 `test_string_id_3137_reaches_the_fork_tables`（同一个文件）。它把整合镜像里的 fork 字符串表按实际结构映射进 unicorn：原厂初始化代码写进全局变量的目录对（池目录 0x439DAF58、语言目录 0x4327C5A0）、语言目录、该语言的超集偏移表（语言 0 在 0x40A7C000，3251 项）、特征文本块。然后让真实代码从 0x4032E130 跑到底，断言返回的文本是字符串表 id 3137 的文本，并且不等于 SP 页标题。语言 0 的期望文本是 `[FX] 8256×5504  30p`，语言 8 是 `[FX] 8256x5504;  30p`。期望值的来源独立于被测镜像：原厂字符串 2034 按 fork `z8opengate/e1.py` 的 `labels()` 规则把高度 4644 换成 5504，读的是 vanilla 参考镜像 `out-p0-b/main.main`。
3. `tests/test_spaf_relocated_exec.py`（spaf 差分套件）：按 fork 侧测试的同一改法移植。oracle 字节仍拦截 0xC41，换址单元拦截 0xCB3，所以命中场景改成配对场景（两侧各喂自己的 id，断言下游行为一致），另加两个交叉场景（各喂对方的 id，两侧都按未命中处理）。负控改成把单元的 0xCB3 比较改坏后配对场景必须失败。新增一条静态用例，固定换址 spaf-core 与 oracle 的差异恰好是四个换址改写字加两个 id 迁移字。

### 第四步：再冻结

`integration.json` 更新了五个哈希、Build ID、apply_final 之前的 main 哈希与 Build ID、`vendor_base_commit`、`freeze` 节。`freeze.previous` 记上一线（修复波次 1），再往里的 `freeze.previous.previous` 记首次冻结。

### 第五步：固件迁移

待刷包与配套文件（`MANIFEST.md`、`SHA256SUMS.txt`、`integration.json`、`plan-device-stages.md`）迁到主仓库的交付目录，旧包改名留档。刷机前的步骤见 `plan-device-stages.md`。

## 新旧包

| 项 | 上一份（交付过的那一份，会话 aio-002 所测） | 本份 |
| --- | --- | --- |
| 包 `Z_8_0416.bin` 的 SHA-256 | `a9ae8e507ede9304cf394e6656bc36b2b5636d2204e5e4e1094bd197a0442565` | `6e494f6fcb47e2ea4a509b3171ea3d63742364ccdb40279c67c5c80670357404` |
| `main.main` 的 SHA-256 | `55e39877d24dc6c41971a1b9230c15edd56a5ab930f772dfa643f2e102a184ca` | `77918a573dac9c3df4f5c890e19b0fb8ec4c75e4df6c357b2438c760c14442c6` |
| Build ID | `0xc769a4d5` | `0x3917f427` |
| `integration.json` 字段 | `freeze.previous.hashes.package`、`freeze.previous.hashes.main`、`freeze.previous.build_id` | `hashes.package`、`hashes.main`、`build_id` |

镜像差异是 27 字节，分 13 处，逐字节核对过（旧载荷 `MAIN_0416p0.freeze2.bi` 对新 `main.main`）：

| 位置 | 字节数 | 内容 |
| --- | --- | --- |
| 0x40A31640（spaf-core +0x4D8） | 2 | 比较立即数 0xC41 改 0xCB3 |
| 0x40A31734（spaf-core +0x5CC） | 1 | 数据尾消息 id 字 |
| 0x40A31804 到 0x40A318A4（spaf-text，九个字） | 18 | 九个跳板的比较立即数 |
| 0x4327A15C、0x4327A60C（页数据偏移 3268、4468） | 2 | 请求标题的两行 |
| 0x401FE060 | 4 | Build ID |

没有别的差异。build.py 没有改动，`apply.py`、`bundle.py`、`relocation.py` 也没有改动。基底差异检查（D 门）没有遇到需要新规则的字节。

## 验证结果

| 项 | 结果 |
| --- | --- |
| 全部 AIO 测试 | 197 条通过，0 跳过，0 失败（原 193 条，新增 4 条） |
| 两次完整构建（`out-aio-g1`、`out-aio-g2`） | 五哈希逐项相同；两个输出目录 338 个文件逐文件相同；第二次构建的 `[NFP-AIO] apply_final pins` 行报 matches |
| `contract_runner.py` | PASS（vendored 契约 PASS，33 处替换，1416 条编辑在镜像里，Guard A 7 个单元，RAM 别名普查 0 命中，Q3 暂存字与 vanilla 相同） |
| `diff_audit.py` | PASS（窗口外 0 字节，`revert_residual` 空；`revert_window_differences` 仍是 0x40980000 与 0x44D53A80 两组，结构不变） |
| 引导冒烟（会话 aio-003） | 208/208 检查通过，error null，零 panic，`/stop` 干净退出；记录见 `qemu-smoke.md` |
| DS 记录族扫描 | 3204 行与首次冻结的扫描逐行相同（整合镜像 813 处，其中原厂 768、fork 拥有 45） |

## 回归用例在修复前失败的证据

回归用例写完时，vendored 树和换址单元已经是修复后的版本，无法直接得到修复前的失败。取证方法：把 `units_relocated/spaf-core.unit` 与 `spaf-text.unit` 临时换回提交里的旧字节（sha256 `9bb42f67…`、`bb7fe36b…`），只跑 `test_chain_exec`，然后换回新字节并逐字节核对。结果：

- 语言 0：`AssertionError: 'Active subject detection options' != '[FX] 8256×5504  30p'`
- 语言 8：`AssertionError: '活动拍摄对象侦测选项' != '[FX] 8256x5504;  30p'`

第二个正是真机上看到的现象。同样的方法跑差分套件，57 条里报 28 项失败（配对标题、交叉单元格、负控、静态 id 迁移用例、跳板命中与交叉），说明更新后的套件能认出旧单元。取证输出是会话产物，不入 git。

## 没有覆盖到的部分

引导冒烟不按键，到不了画幅尺寸页，所以这次修复的运行期表现还没有在 z8-qemu 里看过。离线证据是 unicorn 里的回归用例。运行期证据要等用户按 `plan-manual-checklist.md` 第 11 到 13 项目视核对，真机上按 `plan-device-stages.md` 第一阶段第 6 项核对。

## 环境偏离

- worktree 的 Python 环境按全局规范用 `uv venv` 加 `uv pip` 建立。
- `tools/env.sh` 把 LLVM 21 排在 PATH 首位。换址单元的编译用 `NFP_AIO_CLANG` 显式指定 LLVM 19.1.7 的 clang。
- 夹具重建：`build/base_stage0_pre_nfp.bin`（81,807,709 字节，sha256 等于 `facts.json` 的 `base_pre_nfp_sha256`）由一次带临时仪表化的 vanilla 流水线重生成，五哈希与 `facts.json` 逐项相同，仪表化文件没有进 git。vanilla 参考镜像在 `out-p0-b`，其 `main.main` 与 `z8-qemu/.local/firmware/MAIN_vanilla31.bi` 逐字节相同。
