# 方案：z8-qemu 人工核验清单（Task 10 Step 3，用户在 web 控制端口操作）

日期：2026-12-06。适用对象：整合线 04.16.p0。会话由代理起，用户在浏览器操作，代理全程只读 `/state` 与日志。

## 会话起法

以拍摄就绪模式启动（参数与 `qemu-smoke.md` 相同，端口单选、卡用新拷贝、时长按需放大）：

```sh
cd /home/gjk/git-repos/Nikon_Z8_RE/z8-qemu && source .local/env.sh
# 卡要带 FENESTRA/ 目录和 CUSTOM_SOUND/test.wav（第 4 项要用；没有 FENESTRA/ 目录时 fenestra 休眠）。
# 在 worktree 根目录先制备（脚本用法见 assets/nfp_aio/README.md 的 Files 表）：
#   python3 research/z8-live/from-stock-v71r7/assets/nfp_aio/reference/scripts/make_smoke_card.py \
#     --z8-qemu /home/gjk/git-repos/Nikon_Z8_RE/z8-qemu --card /home/gjk/git-repos/Nikon_Z8_RE/z8-qemu/.local/aio-manual-card-001.raw \
#     --wav /tmp/opencode/test.wav --receipt /tmp/opencode/aio-manual-card-001.json
.local/venv/bin/python tools/run_native.py \
  --firmware .local/firmware/MAIN_0416p0.bi \
  --mcu .local/firmware/EX.bi \
  --qemu .local/build/qemu-system-aarch64 \
  --raw .local/liveview.raw \
  --output .local/runs/aio-manual-001 \
  --port 8791 --native-controls --seconds 3600 \
  --experimental-main-sha256 5fcbaa7e2249870bfcae3310f626dbacc992c8007be7f0d8017ec413818af15a \
  --card .local/aio-manual-card-001.raw
```

注意：原生会话里相机有真实省电行为（spafn-003 在虚拟 108.3 秒自行待机关机）。14 项宜分两个会话做：第 1 到 6 项一个会话，第 7 到 14 项一个会话。一个会话里做完十余项，大约 108 虚拟秒后相机会自动待机。核验中途关机属正常，重开一个会话续做即可。会话命令里的哈希参数是 `integration.json` 的 `hashes.main` 在 rows96 行标签修复（会话 aio-004 所测镜像）之后的值，固件换过以后先核对该字段。就绪判定看 `/state` 的 `ready` 为 true（约 90 秒墙钟）。页面按键可用的在 `/state` 的 `allowed_buttons` 里列出。

## 核验项

每项的判定以用户目视为准，代理同步核对 `/state` 与 stderr.log 零异常。发现乱码、假死、双框缺一、行数不对，当场记下虚拟秒数。

| 序 | 项目 | 操作路径 | 预期 |
| --- | --- | --- | --- |
| 1 | 扩展设置根页 | 设定菜单第 0 项「Z8 扩展设置」（「格式化存储卡」正上方） | 根页 7 行正常渲染：返回、（子页）等；无乱码无假死 |
| 2 | 扩展设置 7 个子页 | 根页逐行进入各子页（含第 5 行「慢与快动作 (S&Q)」总控诊断页） | 每页行文本、取值、返回都正常 |
| 3 | LUT 预览 | 照片菜单第 47 项「选择 LUT」 | 当前卡 `FENESTRA/` 无 `LUTS/` 目录，预期显示空列表或关闭态提示（如「Select LUT (Off)」文案族）；如需实测预览，先往卡里放一个合法 `.cube` 再核 |
| 4 | 快门声 Load WAV 行与 CUS 显示 | 设定菜单 → 照相机声音 → 快门音类型 | 类型页在 A–E 之外出现「Load WAV from card」行；选中 `test.wav` 后外层类型显示 CUS；卡上出现 M2SND0.CFG/M2SND1.CFG |
| 5 | spaf 勾选页与双框共存 | 照片拍摄菜单 A 页 a16 行之后的新复选框页；勾选后半按对焦 | 勾选页逐行可勾可取消；单点 AF 框与拍摄对象检测框同时出现且互不遮挡 |
| 6 | S&Q 三入口 | 视频拍摄菜单第 45 项（Page 0x551）；g2 自定义控制第 94 项；g1 视频 i 菜单第 39 项 | 三处入口都在、都能进 S&Q 设定，档位显示一致 |
| 7 | 46 行视频菜单 | 视频拍摄菜单整页 | 共 46 行：fork 六组的行与 S&Q 行共存，行数对、滚动到底不异常 |
| 8 | 六组各自的菜单行与取值 | 逐组核对：video-recording（opengate N-RAW/文件类型/码率等行）、log 色彩、照片工具（画质/星级族）、RAW 预拍、快门声（第 4 项已含）、spaf（第 5 项已含） | 每组的行存在、取值可选可存、改完返回不丢 |
| 9 | 菜单文字链回归 | 以上各项来回进出、中英文界面各抽一页 | 任何页面不出现乱码、白屏、卡死；stderr.log 全程零 Z8_UNKNOWN 零 panic |
| 10 | N-RAW 画质子页 | 视频拍摄菜单 → 视频画质/文件类型族 → N-RAW 画质子页，进入后返回 | 子页可进可退，行文本正常；stderr.log 零异常 |
| 11 | 画幅尺寸页首行文本 | 文件类型设为 N-RAW，进视频拍摄菜单里选影像区域（画面尺寸）的那一页，看第一行；菜单项名称以相机显示为准 | 第一行（3:2 的 FX 档）显示该档的画面尺寸与帧率标签（英文界面 `[FX] 8256×5504  30p`，中文界面 `[FX] 8256x5504;  30p`），不是 SP 页标题（英文 Active subject detection options，中文「活动拍摄对象侦测选项」）；下面几个 3:2 档的标签同样正常 |
| 12 | 视频 i 菜单主拨盘条的 3:2 档标签 | 视频模式按 i 键，看主拨盘条（影像区域条）上第一个 3:2 档的标签 | 标签是该档的尺寸文本，不是 SP 页标题 |
| 13 | SP 勾选页的页标题 | 第 5 项的 spaf 勾选页，进入后看页标题 | 页标题仍是 SP 的标题（英文 Active subject detection options，中文「活动拍摄对象侦测选项」），行文本正常 |
| 14 | SP 勾选页的行标签 | 第 5 项的 spaf 勾选页（照片页与视频 g6 页都看），逐行看行标签，重点是行 17（photo item 0x33A5）与行 95（video g6 item 0x31F3）对应的行 | 每行的标签是它自己的选项文本，不出现分辨率文本（英文界面 `[FX] 8256×5504  30p`，中文界面 `[FX] 8256x5504;  30p`） |

第 9 项对应 Task 9 评审关注点：0x4032E130 链（菜单文字路径）与 0x40EA3638 链的异常要靠这轮交互才会暴露，冒烟的零日志异常只覆盖到就绪为止。

第 10 项覆盖修复波次 1 的 Q3 暂存修复（C-1 redirect）的运行期路径：进 N-RAW 画质子页会跑起 Q3 代码，那段代码要按重定向后的暂存地址 0xA0FF52000 取录像数据块；地址仍是旧值时会在此处访问到 cjk_ext_1 字库窗，表现为乱码或当机。

第 11 到 13 项覆盖 2026-12-06 的 spaf 标题 id 修复（`fix-spafid.md`）。修复前 spaf 段在 0x4032E130 链上拦截消息 id 3137，画幅尺寸页首行和视频 i 菜单主拨盘条第一个 3:2 档的标签被换成 SP 页标题（真机第一阶段发现）。修复后拦截 id 是 0xCB3，3137 落到 fork 字符串表。第 13 项确认标题搬到新 id 之后，SP 页自己的标题没有丢。

第 14 项覆盖 2026-12-08 的 rows96 行标签修复（`fix-rows96.md`）。修复前 96 行表里行 17 与行 95 的四个标签字仍请求 id 3137，「活动拍摄对象侦测选项」菜单这两行的标签显示分辨率文本（真机发现）。修复后四个字请求 0xCB3。第 14 项确认这两行的标签回到自己的选项文本，其余行不受影响。

## 记录方式

用户逐项报「过 / 不过 / 现象描述」，代理把结论写进本文件末尾的核验记录节（含会话号、虚拟秒数、异常位点）。会话结束用 `/stop`（代理来发），之后归档 `result.json`、帧目录、卡目录清单。
