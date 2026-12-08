# 方案：z8-qemu 固定按键序列（Task 10 交互部分，待用户确认后执行）

日期：2026-12-08。适用对象：整合线 04.16.p0（`z8-qemu/.local/firmware/MAIN_0416p0.bi`）。载荷的 SHA-256 以 `integration.json` 的 `hashes.main` 为准。下文命令里的哈希参数写的是该字段在 rows96 行标签修复之后的值，方便直接抄用；固件换过以后，先核对 `integration.json`，再改命令里的值。

按主仓 AGENTS.md 的交互规则：下面每一条都是固定序列，执行前需用户逐条确认；确认后代理按序发送，判定只看日志、状态与卡产物，不看截图。按键名取自 z8-qemu `tools/control.py` 的 BUTTONS 表：`menu`、`up`、`down`、`left`、`right`、`ok`、`half`、`i`、`play`、`disp`、`protect`、`delete`。每条之间用 `/state` 确认 `submitted_inputs` 增长与画面无卡死（`display_frames` 持续增长）。

通用会话参数（与 `qemu-smoke.md` 的冒烟会话相同，换运行目录与端口，卡用新制备的一张）。第 3、4 条需要带 `FENESTRA/` 目录和 `CUSTOM_SOUND/test.wav` 的卡，在 worktree 根目录制备：

```sh
python3 research/z8-live/from-stock-v71r7/assets/nfp_aio/reference/scripts/make_smoke_wav.py /tmp/opencode/test.wav
python3 research/z8-live/from-stock-v71r7/assets/nfp_aio/reference/scripts/make_smoke_card.py \
  --z8-qemu /home/gjk/git-repos/Nikon_Z8_RE/z8-qemu \
  --card /home/gjk/git-repos/Nikon_Z8_RE/z8-qemu/.local/aio-card-002.raw \
  --wav /tmp/opencode/test.wav --receipt /tmp/opencode/aio-card-002.json
```

会话命令：

```sh
cd /home/gjk/git-repos/Nikon_Z8_RE/z8-qemu && source .local/env.sh
.local/venv/bin/python tools/run_native.py \
  --firmware .local/firmware/MAIN_0416p0.bi \
  --mcu .local/firmware/EX.bi \
  --qemu .local/build/qemu-system-aarch64 \
  --raw .local/liveview.raw \
  --output .local/runs/aio-0NN \
  --port 879N --native-controls --seconds 600 \
  --experimental-main-sha256 5fcbaa7e2249870bfcae3310f626dbacc992c8007be7f0d8017ec413818af15a \
  --card .local/aio-card-0NN.raw
```

## 1. 拍照（半按加全按）

Web 控制口没有全按键（BUTTONS 表只有 `half` 对应半按 G1）。两条可选路径：

**路径 A（推荐，已验证的固定序列流程）**：`z8-qemu/.local/run_patched_capture.py`。它走 photo-capture.md 的完整拍摄流程：开机稳定 120 虚拟秒后执行固定菜单序列（把画质菜单切到 RAW 无损压缩），再半按加全按快门，照片落卡。菜单序列是文档已验收的：

```
menu,down,down,down,down,down,down,down,down,down,down,ok,up,ok,menu,menu
```

命令（新输出目录、新卡拷贝）：

```sh
.local/venv/bin/python .local/run_patched_capture.py \
  --main .local/firmware/MAIN_0416p0.bi \
  --main-sha256 5fcbaa7e2249870bfcae3310f626dbacc992c8007be7f0d8017ec413818af15a \
  --identity 04.16.p0 --output .local/runs/aio-cap-001
```

预期结果（全部可脚本核对）：`result.json` 的 checks 逐项通过、`error` 为 null、`owned_qemu_stopped` 为 true；拍摄卡里出现 `DCIM/100NCZ_8/DSC_0001.NEF`（用 `tools/inspect_card_volume.py` 的 catalog 列目录）与 `NC_FLLST.DAT`；用 `tools/extract_card_file.py` 抽出 NEF，记录 SHA-256。注意：`tools/audit_nef.py` 的固件钉只收原厂 MAIN，整合线的 NEF 审计止步于抽取与哈希登记，解码审计不适用。

**路径 B（原生会话内单张）**：带 HE 档位的会话加 POST `/capture`。`/capture` 内部自走四段触点（t0 半按 G1=0，t+2 全按 G13=0，t+6 全按释放，t+8 半按释放）。run_native.py 自身没有 HE 旗标，需要照 `run_patched_movie.py` 的包装方式补一个带 HE 选项的运行器，成本高于路径 A，仅当需要「会话内连拍快门声」时才用。

## 2. 短片录制（开始加停止）

用 `z8-qemu/.local/run_patched_movie.py`（包装 run_movie.py：触点回放加 serial5 PCM 喂送，保证音轨存在）。触点时间表 `tools/native-movie-recording-contacts.json` 已验证：虚拟 16 秒半按脉冲、20 秒切到 Movie、30/30.4 秒 Record 按下与释放（触点 22.12）、40/40.4 秒第二轮、50 秒切回 Photo。

```sh
cp .local/blank-card.raw .local/aio-movie-card-001.raw
.local/venv/bin/python .local/run_patched_movie.py \
  --main .local/firmware/MAIN_0416p0.bi \
  --main-sha256 5fcbaa7e2249870bfcae3310f626dbacc992c8007be7f0d8017ec413818af15a \
  --identity 04.16.p0 \
  --mcu .local/firmware/EX.bi \
  --qemu .local/build/qemu-system-aarch64 \
  --raw .local/liveview.raw \
  --output .local/runs/aio-movie-001 \
  --card .local/aio-movie-card-001.raw \
  --contacts tools/native-movie-recording-contacts.json
```

预期结果：`result.json` checks 全过、`delivered_contacts` 为 8、`serial5_pcm_feeds` 非空；卡上 `DCIM/100NCZ_8/DSC_0001.MOV` 与 `DSC_0002.MOV`；ffprobe 显示 HEVC 3840×2160 视频轨加 LPCM 24 位 48 kHz 双声道音轨；`ffmpeg -v error -f null -` 零错误；`fsck.exfat -n` 干净。判定以轨结构与解码为准，字节数不作门。

## 3. 快门声导入 WAV（设定菜单导航到 Load WAV 行）

目标：设定菜单 → 照相机声音 → 快门音类型 → `Load WAV from card` 行 → ok → 文件列表选 `test.wav` → ok。卡上 `CUSTOM_SOUND/test.wav` 已备好（见 `qemu-smoke.md` 的卡制备）。

按键序列（原生会话内、等 ready 之后逐键发 `/button/<名>`，每键间隔约 1 虚拟秒）：

```
menu                     打开菜单（照片模式下先进照片拍摄菜单）
left（或 right，奇数次）  切到设定菜单（SETUP）页签
down,down,down,down      到「照相机声音」（具体行数以首跑校准为准）
ok                       进入照相机声音
down,down                到「快门音类型」
ok                       进入类型页（A–E 外应出现 Load WAV from card 行）
down,……,down             移到 Load WAV from card 行
ok                       进入卡上文件列表
down                     选 test.wav（列表只有 1 个文件时应已高亮）
ok                       确认导入
menu,menu                逐级退回拍摄就绪
```

注：行数未校准。现阶段由人工清单执行（`plan-manual-checklist.md` 第 4 项），或首跑时校准。

标注：Z8 设定菜单的页签顺序与行号没有脚本侧事实来源，`down` 的次数以首跑为准：用户（或代理在用户确认后）第一次执行时逐步发送并在每步后读 `/state`（`submitted_inputs` 递增、`display_frames` 不停），行到位的标志是列表内容变化。序列一旦校准就固定下来，写入本文件再跑。

预期结果（客观判定）：导入确认后卡上出现 `M2SND0.CFG` 或 `M2SND1.CFG`（会话结束后用 catalog 核对，不靠截图）；类型行外层显示 `CUS` 由执行者目视确认；随后在任何一次拍照（第 1 条）里快门声走自定义音。可选加强：会话参数加 `--native-audio-output .local/runs/aio-0NN/shutter.wav`，拍照后检查该 WAV 非空且时长合理，作为「真的播了卡上的音」的证据。

## 4. spaf 勾选页打开

目标：照片拍摄菜单 A 页（photo A）a16 行之后新增的复选框页。

按键序列：

```
menu                     打开菜单，进照片拍摄菜单（A 页签）
down,……,down             移过 a16 行之后的 SP 侦测复选框入口（行数首跑校准）
ok                       进入勾选页（每行一个拍摄对象类型）
down,ok                  移到某一行并勾选（掩码字当场翻转）
menu,menu                退回拍摄就绪
half                     半按对焦：单点 AF 框与拍摄对象检测框双框共存
```

注：行数未校准。现阶段由人工清单执行（`plan-manual-checklist.md` 第 5 项），或首跑时校准。

预期结果（客观判定）：勾选后 stderr.log 保持零 Z8_UNKNOWN、零 fault、零 panic（菜单文字路径 0x4032E130 链与切换流程不炸的日志证据）；会话正常退出（`owned_qemu_stopped` true）；勾选持久化走设置事务（group 0x12 记录位），干净关机重启后保持——QEMU 侧等价操作是结束会话后用同一张卡再起一个会话核对勾选仍在（用户目视）。双框共存画面由执行者目视确认，帧留盘。

## 执行顺序建议

先 1 后 3（导入后复拍一张，顺带验快门声），再 4（含半按双框），最后 2（录制约 12 分钟墙钟）。每条跑完即归档 `result.json` 摘要与卡目录清单，异常立即停并向用户报告日志位点。
