# z8-qemu 冒烟记录：整合线 04.16.p0

日期：2026-12-08。本文件记四次会话：aio-004（rows96 行标签修复之后的镜像，当前有效）、aio-003（spaf 标题 id 修复之后的镜像，已被取代）、aio-002（修复波次 1 之后的镜像，已被取代）和 aio-001（首次冻结的镜像，已被取代）。四次都只做代理可以自己完成的部分：启动到拍摄就绪、抓帧、查日志、正常退出。拍照、录短片、快门声导入、spaf 勾选页都要按键，只出方案不执行，见 `plan-qemu-button-sequences.md` 与 `plan-manual-checklist.md`。

## 当前状态（rows96 行标签修复之后）

| 项 | 结果 |
| --- | --- |
| 引导冒烟 | 通过。会话 aio-004，被测镜像的 SHA-256 等于 `integration.json` 的 `hashes.main` |
| 交互冒烟 | 这份镜像未做。按键序列和人工核验等用户确认后再跑 |
| 刷入真机 | 这份镜像未刷。上一份镜像在真机上暴露了 rows96 行标签残留；这份镜像的真机三阶段从 `plan-device-stages.md` 第 0 步重新开始，用户确认之前不要刷 |

这三条与 `integration.json` 的 `verification.status`、`assets/nfp_aio/README.md` 的「Verification status」一节说的是同一件事。

## aio-004：rows96 行标签修复之后的镜像

### 这次换的是什么

上一份镜像（aio-003 所测）的 96 行表（rows96.bin）里，行 17 与行 95 的四个标签字仍请求旧标题 id 0xC41（十进制 3137，opengate-nraw 的首个字符串表 id），「活动拍摄对象侦测选项」菜单这两行的标签显示成分辨率文本。fork 把四个字改到 0xCB3（提交 bed4d86、06fa01a），整合线重 vendor、按既有机制重跑换址单元（字节不变）、再冻结，得到这份镜像。镜像与上一份相差 8 字节，逐字节清单见 `integration.json` 的 `freeze.image_delta`，根因与验证见 `fix-rows96.md`。

### 载荷制备

从构建目录 `out-aio-h2` 出发（本波的构建目录见 `integration.json` 的 `verification.reproducibility.runs`）：

1. 把上一份镜像的三个文件改名保留在同目录，后缀 `.freeze3`（`.freeze2` 已被更早的一份占用，按序取 3）：`MAIN_0416p0.bi`、`Z_8_0416.bin`、`Z_8_0416.dec`。没有删除。
2. 复制 `out-aio-h2/Z_8_0416.bin` 到 `z8-qemu/.local/firmware/Z_8_0416.bin`。
3. 在 worktree 根目录运行 `reference/scripts/cut_main_payload.py`。脚本调用 nikon-fw-key-tool 的 `decrypt_firmware.py` 解密，再按模块表切出 MAIN。解密时五个模块 CRC 加包 CRC 全部通过，模块表与 stock 同构，EG 模块 `eg2070_0416p0.bi` 在 body+0x8E0D4、长 0x4E0495F。
4. 脚本切出载荷 `.local/firmware/MAIN_0416p0.bi`：81,807,709 字节，去掉模块尾部 2 字节 CRC。脚本核对模块 CRC、长度，并核对载荷的 SHA-256 等于构建侧的 `main.main`。哈希值见 `integration.json` 的 `hashes.main`，本文不抄。

```sh
Z8Q=/home/gjk/git-repos/Nikon_Z8_RE/z8-qemu
cp out-aio-h2/Z_8_0416.bin $Z8Q/.local/firmware/Z_8_0416.bin
source .venv/bin/activate
python3 -B research/z8-live/from-stock-v71r7/assets/nfp_aio/reference/scripts/cut_main_payload.py \
  --package "$PWD/out-aio-h2/Z_8_0416.bin" --main "$PWD/out-aio-h2/main.main" \
  --dec $Z8Q/.local/firmware/Z_8_0416.dec --out $Z8Q/.local/firmware/MAIN_0416p0.bi \
  --python $Z8Q/.local/venv/bin/python
```

载荷是最终镜像（loader 终点 0x40C00000，不是中间镜像的 0x40B8A000）。长度等于原厂 MAIN。

### 卡制备

从共享空白模板 `.local/blank-card.raw` 用 `reference/scripts/make_smoke_card.py` 新制 `.local/aio-card-004.raw`。方法仍是 `inject_exfat.py` 的直写（不挂载、不用 root），内容两项：

- `FENESTRA/`：空目录（fenestra 激活条件）。
- `CUSTOM_SOUND/test.wav`：96,044 字节，RIFF WAV、16-bit LE PCM、48 kHz 立体声、0.5 秒。文件由 `reference/scripts/make_smoke_wav.py` 生成。

```sh
python3 research/z8-live/from-stock-v71r7/assets/nfp_aio/reference/scripts/make_smoke_wav.py /tmp/opencode/aio-rows96/test.wav
python3 research/z8-live/from-stock-v71r7/assets/nfp_aio/reference/scripts/make_smoke_card.py \
  --z8-qemu $Z8Q --card $Z8Q/.local/aio-card-004.raw \
  --wav /tmp/opencode/aio-rows96/test.wav --receipt /tmp/opencode/aio-rows96/aio-card-004.json
```

验证：`catalog` 列出 `FENESTRA`、`CUSTOM_SOUND`、`CUSTOM_SOUND/test.wav` 三项；回读哈希与源文件一致；`fsck.exfat -n` 干净（3 目录 1 文件）。回执是会话产物，不入 git。

### 会话

```sh
cd /home/gjk/git-repos/Nikon_Z8_RE/z8-qemu && source .local/env.sh
.local/venv/bin/python tools/run_native.py \
  --firmware .local/firmware/MAIN_0416p0.bi \
  --mcu .local/firmware/EX.bi \
  --qemu .local/build/qemu-system-aarch64 \
  --raw .local/liveview.raw \
  --output .local/runs/aio-004 \
  --port 8798 --native-controls --seconds 420 \
  --experimental-main-sha256 5fcbaa7e2249870bfcae3310f626dbacc992c8007be7f0d8017ec413818af15a \
  --card .local/aio-card-004.raw
```

命令里的哈希参数是 `integration.json` 的 `hashes.main` 在 rows96 行标签修复之后的值，方便直接抄用；固件换过以后先核对 `integration.json`，再改这个值。

运行目录 `z8-qemu/.local/runs/aio-004`（`.local` 不进 git）。全程零按键零拨盘输入（`/state` 的 `submitted_inputs` 一直是 0），只读状态和抓帧。监控用 `reference/scripts/smoke_monitor.py`：轮询 `/state`、每 12 秒抓一帧 `/frame.png`、看到就绪后 5 秒再抓一帧、然后 POST `/stop`。时间线写在运行目录的 `smoke-monitor.json`。

```sh
python3 research/z8-live/from-stock-v71r7/assets/nfp_aio/reference/scripts/smoke_monitor.py \
  /home/gjk/git-repos/Nikon_Z8_RE/z8-qemu/.local/runs/aio-004 8798 420
```

### 判定

| 项 | 结果 |
| --- | --- |
| checks | 208/208 通过，0 失败（通道 8 时钟词 55 项、通道 9 时钟词 151 项、无未建模 MMIO 1 项、无意外停机 1 项） |
| error | null |
| owned_qemu_stopped | true（经 `/stop` 退出，事后没有残留 QEMU 进程） |
| firmware_sha256 | 等于 `integration.json` 的 `hashes.main`（实验钉接受的就是这份整合 MAIN） |
| 拍摄就绪 | 墙钟 114.1 秒时 `/state` 的 `ready` 为 true，`shooting_mode` 为 photo |
| 串行帧 | main 287 / mcu 285，bad_frames 0 |
| Z8_UNKNOWN（未建模 MMIO） | 0 处 |
| panic / abort | 0 处 |
| fault / assert / error 关键字 | 命中 7 行，全是良性内容：`default 128MiB`（fault 是 default 的一部分）、`Z8_152_RESET asserted=`（指标行，2 行）、`mean_abs_error`（指标名，4 行） |
| 输入计数 | submitted_inputs 0 |

日志是运行目录的 `stderr.log`，678,154 字节（8,526 行），全量扫描。`uart-tx.log` 为空，与 aio-001 到 aio-003 先例一致。

### 帧产物

| 文件 | 内容 |
| --- | --- |
| `frame-t000s.png` 到 `frame-t108s.png` | 就绪前面板未开扫，均为 1×1 占位帧（69 字节） |
| `frame-ready.png`、`frame-ready-settled.png` | 就绪画面，1024×682，66,143 字节（尺寸读自 PNG 头） |
| `final.png` / `final.ppm` | 会话结束帧 |

`frame-ready.png`、`frame-ready-settled.png` 和 `final.png` 与 aio-003 的同名文件逐字节相同（`cmp` 核对）：8 字节的镜像差异不进引导路径，就绪画面不变。代理没有看截图判断界面。

### 卡上的固件写入（fenestra 激活的客观证据）

会话结束后重读卡目录，固件写入了：

- `NIKON001.DSC`（512 字节）、`DCIM/`、`NIKON/Z_8`：原厂挂载初始化。
- `FENESTRA/SCSEL1.CFG`（64 字节）：fenestra 扩展的配置落盘。

无卡或无 `FENESTRA/` 目录时 fenestra 整体休眠、不会写这个文件，所以 `FENESTRA/SCSEL1.CFG` 的出现说明整合镜像里 fenestra 的卡检测与配置落盘路径都在工作。

### 与 aio-003 的对照

| 项 | aio-003（spaf 标题 id 修复之后） | aio-004（rows96 行标签修复之后） |
| --- | --- | --- |
| checks | 208/208 | 208/208 |
| error | null | null |
| 退出 | 干净退出 | 干净退出 |
| 就绪墙钟 | 123.1 秒 | 114.1 秒 |
| 串行帧 | main 292 / mcu 290 | main 287 / mcu 285 |
| 日志异常 | 0 | 0 |

就绪墙钟随宿主负载变化，串行帧计数随会话时长变化，两项都不是判定项。

## aio-003：spaf 标题 id 修复之后的镜像（已被取代）

这份镜像带着 rows96 行标签残留：96 行表里行 17 与行 95 的四个标签字仍请求 id 0xC41（十进制 3137），「活动拍摄对象侦测选项」菜单这两行的标签显示成分辨率文本。缺陷要进 spaf 勾选页才出现，引导冒烟覆盖不到，所以这次通过不能说明镜像没有问题。缺陷在真机上发现。镜像的哈希见 `integration.json` 的 `freeze.previous.hashes.main`。载荷保留为 `z8-qemu/.local/firmware/MAIN_0416p0.freeze3.bi`，卡是 `.local/aio-card-003.raw`，运行目录是 `.local/runs/aio-003`。

### 这次换的是什么

上一份镜像（aio-002 所测）的 spaf 段在 0x4032E130 链上拦截消息 id 0xC41。这个数是十进制 3137，也是 opengate-nraw 的首个字符串表 id，所以画幅尺寸页首行拿到的是 SP 页标题。fork 把标题 id 改到 0xCB3，整合线重 vendor、重编译两个换址单元、再冻结，得到这份镜像。镜像与上一份相差 27 字节，逐字节清单见 `integration.json` 的 `freeze.image_delta`，根因与验证见 `fix-spafid.md`。

### 载荷制备

从构建目录 `out-aio-g2` 出发（本波的构建目录见 `integration.json` 的 `verification.reproducibility.runs`）：

1. 把上一份镜像的三个文件改名保留在同目录，后缀 `.freeze2`：`MAIN_0416p0.bi`、`Z_8_0416.bin`、`Z_8_0416.dec`。没有删除。
2. 复制 `out-aio-g2/Z_8_0416.bin` 到 `z8-qemu/.local/firmware/Z_8_0416.bin`。
3. 在 worktree 根目录运行 `reference/scripts/cut_main_payload.py`。脚本调用 nikon-fw-key-tool 的 `decrypt_firmware.py` 解密，再按模块表切出 MAIN。解密时五个模块 CRC 加包 CRC 全部通过，模块表与 stock 同构，EG 模块 `eg2070_0416p0.bi` 在 body+0x8E0D4、长 0x4E0495F。
4. 脚本切出载荷 `.local/firmware/MAIN_0416p0.bi`：81,807,709 字节，去掉模块尾部 2 字节 CRC。脚本核对模块 CRC、长度，并核对载荷的 SHA-256 等于构建侧的 `main.main`。哈希值见 `integration.json` 的 `hashes.main`，本文不抄。

```sh
Z8Q=/home/gjk/git-repos/Nikon_Z8_RE/z8-qemu
cp out-aio-g2/Z_8_0416.bin $Z8Q/.local/firmware/Z_8_0416.bin
source .venv/bin/activate
python3 -B research/z8-live/from-stock-v71r7/assets/nfp_aio/reference/scripts/cut_main_payload.py \
  --package "$PWD/out-aio-g2/Z_8_0416.bin" --main "$PWD/out-aio-g2/main.main" \
  --dec $Z8Q/.local/firmware/Z_8_0416.dec --out $Z8Q/.local/firmware/MAIN_0416p0.bi \
  --python $Z8Q/.local/venv/bin/python
```

载荷是最终镜像（loader 终点 0x40C00000，不是中间镜像的 0x40B8A000）。长度等于原厂 MAIN。

### 卡制备

从共享空白模板 `.local/blank-card.raw` 用 `reference/scripts/make_smoke_card.py` 新制 `.local/aio-card-003.raw`。方法仍是 `inject_exfat.py` 的直写（不挂载、不用 root），内容两项：

- `FENESTRA/`：空目录（fenestra 激活条件）。
- `CUSTOM_SOUND/test.wav`：96,044 字节，RIFF WAV、16-bit LE PCM、48 kHz 立体声、0.5 秒。文件由 `reference/scripts/make_smoke_wav.py` 生成。

```sh
python3 research/z8-live/from-stock-v71r7/assets/nfp_aio/reference/scripts/make_smoke_wav.py /tmp/opencode/test.wav
python3 research/z8-live/from-stock-v71r7/assets/nfp_aio/reference/scripts/make_smoke_card.py \
  --z8-qemu $Z8Q --card $Z8Q/.local/aio-card-003.raw \
  --wav /tmp/opencode/test.wav --receipt /tmp/opencode/aio-card-003.json
```

验证：`catalog` 列出 `FENESTRA`、`CUSTOM_SOUND`、`CUSTOM_SOUND/test.wav` 三项；回读哈希与源文件一致；`fsck.exfat -n` 干净（3 目录 1 文件）。回执是会话产物，不入 git。

### 会话

```sh
cd /home/gjk/git-repos/Nikon_Z8_RE/z8-qemu && source .local/env.sh
.local/venv/bin/python tools/run_native.py \
  --firmware .local/firmware/MAIN_0416p0.bi \
  --mcu .local/firmware/EX.bi \
  --qemu .local/build/qemu-system-aarch64 \
  --raw .local/liveview.raw \
  --output .local/runs/aio-003 \
  --port 8797 --native-controls --seconds 420 \
  --experimental-main-sha256 77918a573dac9c3df4f5c890e19b0fb8ec4c75e4df6c357b2438c760c14442c6 \
  --card .local/aio-card-003.raw
```

命令里的哈希参数是 `integration.json` 的 `hashes.main` 在 spaf 标题 id 修复之后的值，方便直接抄用；固件换过以后先核对 `integration.json`，再改这个值。

运行目录 `z8-qemu/.local/runs/aio-003`（`.local` 不进 git）。全程零按键零拨盘输入（`/state` 的 `submitted_inputs` 一直是 0），只读状态和抓帧。监控用 `reference/scripts/smoke_monitor.py`：轮询 `/state`、每 12 秒抓一帧 `/frame.png`、看到就绪后 5 秒再抓一帧、然后 POST `/stop`。时间线写在运行目录的 `smoke-monitor.json`。

```sh
python3 research/z8-live/from-stock-v71r7/assets/nfp_aio/reference/scripts/smoke_monitor.py \
  /home/gjk/git-repos/Nikon_Z8_RE/z8-qemu/.local/runs/aio-003 8797 420
```

### 判定

| 项 | 结果 |
| --- | --- |
| checks | 208/208 通过，0 失败（通道 8 时钟词 55 项、通道 9 时钟词 151 项、无未建模 MMIO 1 项、无意外停机 1 项） |
| error | null |
| owned_qemu_stopped | true（经 `/stop` 退出，事后没有残留 QEMU 进程） |
| firmware_sha256 | 等于 `integration.json` 的 `hashes.main`（实验钉接受的就是这份整合 MAIN） |
| 拍摄就绪 | 墙钟 123.1 秒时 `/state` 的 `ready` 为 true，`shooting_mode` 为 photo |
| 串行帧 | main 292 / mcu 290，bad_frames 0 |
| Z8_UNKNOWN（未建模 MMIO） | 0 处 |
| panic / abort | 0 处 |
| fault / assert / error 关键字 | 命中 7 行，全是良性内容：`default 128MiB`（fault 是 default 的一部分）、`Z8_152_RESET asserted=`（指标行，2 行）、`mean_abs_error`（指标名，4 行） |
| 输入计数 | submitted_inputs 0 |

日志是运行目录的 `stderr.log`，688,292 字节，全量扫描。`uart-tx.log` 为空，与 aio-001、aio-002 和 spafn 先例一致。

### 帧产物

| 文件 | 内容 |
| --- | --- |
| `frame-t000s.png` 到 `frame-t108s.png` | 就绪前面板未开扫，均为 1×1 占位帧（69 字节） |
| `frame-t120s.png` | 面板已开扫、`ready` 还未置位时的一帧，1024×682，66,143 字节 |
| `frame-ready.png`、`frame-ready-settled.png` | 就绪画面，1024×682，66,143 字节 |
| `final.png` / `final.ppm` | 会话结束帧 |

`frame-ready.png`、`frame-ready-settled.png` 和 `final.png` 与 aio-002 的同名文件逐字节相同（`cmp` 核对）。代理没有看截图判断界面。

### 卡上的固件写入（fenestra 激活的客观证据）

会话结束后重读卡目录，固件写入了：

- `NIKON001.DSC`（512 字节）、`DCIM/`、`NIKON/Z_8`：原厂挂载初始化。
- `FENESTRA/SCSEL1.CFG`（64 字节）：fenestra 扩展的配置落盘。

无卡或无 `FENESTRA/` 目录时 fenestra 整体休眠、不会写这个文件，所以 `FENESTRA/SCSEL1.CFG` 的出现说明整合镜像里 fenestra 的卡检测与配置落盘路径都在工作。

### 与 aio-002 的对照

| 项 | aio-002（修复波次 1 之后） | aio-003（spaf 标题 id 修复之后） |
| --- | --- | --- |
| checks | 208/208 | 208/208 |
| error | null | null |
| 退出 | 干净退出 | 干净退出 |
| 就绪墙钟 | 114.1 秒 | 123.1 秒 |
| 串行帧 | main 293 / mcu 290 | main 292 / mcu 290 |
| 日志异常 | 0 | 0 |

就绪墙钟随宿主负载变化，串行帧计数随会话时长变化，两项都不是判定项。

## aio-002：修复波次 1 之后的镜像（已被取代）

这份镜像带着 spaf 标题 id 缺陷：spaf 段拦截消息 id 0xC41（十进制 3137），画幅尺寸页首行因此显示 SP 页标题。缺陷要进菜单、打开画幅尺寸页才出现，引导冒烟覆盖不到，所以这次通过不能说明镜像没有问题。缺陷在真机第一阶段发现。镜像的哈希见 `integration.json` 的 `freeze.previous.hashes.main`。载荷保留为 `z8-qemu/.local/firmware/MAIN_0416p0.freeze2.bi`，卡是 `.local/aio-card-002.raw`，运行目录是 `.local/runs/aio-002`。

### 载荷制备

从构建目录 `out-aio-f1` 出发（该波的复现记录现在在 `integration.json` 的 `freeze.previous.reproducibility`）：

1. 复制 `Z_8_0416.bin` 到 `z8-qemu/.local/firmware/Z_8_0416.bin`。
2. 在 worktree 根目录运行 `reference/scripts/cut_main_payload.py`。脚本调用 nikon-fw-key-tool 的 `decrypt_firmware.py` 解密，再按模块表切出 MAIN。解密时五个模块 CRC 加包 CRC 全部通过，模块表与 stock 同构，EG 模块 `eg2070_0416p0.bi` 在 body+0x8E0D4、长 0x4E0495F。
3. 脚本切出载荷 `.local/firmware/MAIN_0416p0.bi`：81,807,709 字节，去掉模块尾部 2 字节 CRC。脚本核对模块 CRC、长度，并核对载荷的 SHA-256 等于构建侧的 `main.main`。该镜像的哈希见 `integration.json` 的 `freeze.previous.hashes.main`，本文不抄。

```sh
Z8Q=/home/gjk/git-repos/Nikon_Z8_RE/z8-qemu
cp out-aio-f1/Z_8_0416.bin $Z8Q/.local/firmware/Z_8_0416.bin
source .venv/bin/activate
python3 -B research/z8-live/from-stock-v71r7/assets/nfp_aio/reference/scripts/cut_main_payload.py \
  --package "$PWD/out-aio-f1/Z_8_0416.bin" --main "$PWD/out-aio-f1/main.main" \
  --dec $Z8Q/.local/firmware/Z_8_0416.dec --out $Z8Q/.local/firmware/MAIN_0416p0.bi \
  --python $Z8Q/.local/venv/bin/python
```

载荷是最终镜像（loader 终点 0x40C00000，不是中间镜像的 0x40B8A000）。长度等于原厂 MAIN，落在 z8-qemu `feature/experimental-grown-main` 的长度范围内。首次冻结的三个文件改名保留在同目录（后缀 `.freeze1`），没有删除。

### 卡制备

从共享空白模板 `.local/blank-card.raw` 用 `reference/scripts/make_smoke_card.py` 制备 `.local/aio-card-002.raw`。方法仍是 `inject_exfat.py` 的直写（不挂载、不用 root），内容两项：

- `FENESTRA/`：空目录（fenestra 激活条件）。
- `CUSTOM_SOUND/test.wav`：96,044 字节，RIFF WAV、16-bit LE PCM、48 kHz 立体声、0.5 秒，符合 fork `docs/custom-shutter-sound.md` 的限制。文件由 `reference/scripts/make_smoke_wav.py` 生成，与首次冻结那张卡上的 `test.wav` 逐字节相同。

```sh
python3 research/z8-live/from-stock-v71r7/assets/nfp_aio/reference/scripts/make_smoke_wav.py /tmp/opencode/test.wav
python3 research/z8-live/from-stock-v71r7/assets/nfp_aio/reference/scripts/make_smoke_card.py \
  --z8-qemu $Z8Q --card $Z8Q/.local/aio-card-002.raw \
  --wav /tmp/opencode/test.wav --receipt /tmp/opencode/aio-card-002.json
```

验证：`catalog` 列出 `FENESTRA`、`CUSTOM_SOUND`、`CUSTOM_SOUND/test.wav` 三项；回读哈希与源文件一致；`fsck.exfat -n` 干净（3 目录 1 文件）。回执在 `/tmp/opencode/aio-card-002.json`（会话产物，不入 git）。

### 会话

```sh
cd /home/gjk/git-repos/Nikon_Z8_RE/z8-qemu && source .local/env.sh
.local/venv/bin/python tools/run_native.py \
  --firmware .local/firmware/MAIN_0416p0.bi \
  --mcu .local/firmware/EX.bi \
  --qemu .local/build/qemu-system-aarch64 \
  --raw .local/liveview.raw \
  --output .local/runs/aio-002 \
  --port 8792 --native-controls --seconds 420 \
  --experimental-main-sha256 55e39877d24dc6c41971a1b9230c15edd56a5ab930f772dfa643f2e102a184ca \
  --card .local/aio-card-002.raw
```

命令里的哈希参数是该镜像的 SHA-256，也就是 `integration.json` 的 `freeze.previous.hashes.main`。这份镜像已被取代，不要再用它起会话；当前镜像的值在 aio-003 一节。

运行目录 `z8-qemu/.local/runs/aio-002`（`.local` 不进 git）。全程零按键零拨盘输入（`/state` 的 `submitted_inputs` 一直是 0），只读状态和抓帧。监控用 `reference/scripts/smoke_monitor.py`：轮询 `/state`、每 12 秒抓一帧 `/frame.png`、看到就绪后 5 秒再抓一帧、然后 POST `/stop`。时间线写在运行目录的 `smoke-monitor.json`。

```sh
python3 research/z8-live/from-stock-v71r7/assets/nfp_aio/reference/scripts/smoke_monitor.py \
  /home/gjk/git-repos/Nikon_Z8_RE/z8-qemu/.local/runs/aio-002 8792 420
```

### 判定

| 项 | 结果 |
| --- | --- |
| checks | 208/208 通过，0 失败（通道 8 时钟词 55 项、通道 9 时钟词 151 项、无未建模 MMIO 1 项、无意外停机 1 项） |
| error | null |
| owned_qemu_stopped | true（经 `/stop` 退出，事后没有残留 QEMU 进程） |
| firmware_sha256 | 等于 `integration.json` 的 `freeze.previous.hashes.main`（实验钉接受的就是那份整合 MAIN） |
| 拍摄就绪 | 墙钟 114.1 秒时 `/state` 的 `ready` 为 true，`shooting_mode` 为 photo |
| 串行帧 | main 293 / mcu 290，bad_frames 0 |
| Z8_UNKNOWN（未建模 MMIO） | 0 处 |
| panic / abort | 0 处 |
| fault / assert / error 关键字 | 命中 7 行，全是良性内容：`default 128MiB`（fault 是 default 的一部分）、`Z8_152_RESET asserted=`（指标行）、`mean_abs_error`（指标名） |
| 输入计数 | submitted_inputs 0 |

日志是运行目录的 `stderr.log`，688,270 字节，全量扫描。`uart-tx.log` 为空，与 aio-001 和 spafn 先例一致。

### 帧产物

| 文件 | 内容 |
| --- | --- |
| `frame-t000s.png` 到 `frame-t108s.png` | 就绪前面板未开扫，均为 1×1 占位帧（69 字节） |
| `frame-ready.png`、`frame-ready-settled.png` | 就绪画面，1024×682，66,143 字节（尺寸读自 PNG 头） |
| `final.png` / `final.ppm` | 会话结束帧 |

面板模型在开机阶段没有开机横幅可采：显示从空白直接进实时取景。所以「横幅」检查落在日志侧（上表零异常），画面留盘供用户人工查看。代理没有看截图判断界面。

### 卡上的固件写入（fenestra 激活的客观证据）

会话结束后重读卡目录，固件写入了：

- `NIKON001.DSC`（512 字节）、`DCIM/`、`NIKON/Z_8`：原厂挂载初始化。
- `FENESTRA/SCSEL1.CFG`（64 字节）：fenestra 扩展的配置落盘。

无卡或无 `FENESTRA/` 目录时 fenestra 整体休眠、不会写这个文件，所以 `FENESTRA/SCSEL1.CFG` 的出现说明整合镜像里 fenestra 的卡检测与配置落盘路径都在工作。

### 与 aio-001 的对照

| 项 | aio-001（首次冻结） | aio-002（修复波次 1 之后） |
| --- | --- | --- |
| checks | 208/208 | 208/208 |
| error | null | null |
| 退出 | 干净退出 | 干净退出 |
| 就绪墙钟 | 93.1 秒 | 114.1 秒 |
| 串行帧 | main 288 / mcu 286 | main 293 / mcu 290 |
| 日志异常 | 0 | 0 |

就绪墙钟两次不同，判定不看墙钟（墙钟随宿主负载变化）。串行帧计数随会话时长变化，也不是判定项。两次的 `frame-ready.png` 和 `final.png` 逐字节相同（`cmp` 核对，代理没有看图判断界面）。

## aio-001：首次冻结的镜像（已被取代）

首次冻结的镜像带着评审发现 C-1：Q3 代码里三条立即数链仍指向 0xA0FF50000，那是 0x40950000 的 RAM 别名，落在 fenestra 的 `cjk_ext_1` 字体窗里。那次会话的判定同样是 208/208、error null、干净退出。C-1 的故障要进菜单、走到 N-RAW 画质子页、往暂存字写数时才会出现，引导冒烟覆盖不到，所以那次通过不能说明镜像没有问题。镜像的哈希见 `integration.json` 的 `freeze.previous.previous.hashes.main`。载荷保留为 `z8-qemu/.local/firmware/MAIN_0416p0.freeze1.bi`，卡是 `.local/aio-card-001.raw`，运行目录是 `.local/runs/aio-001`。

## 覆盖范围与未覆盖项

覆盖：最终镜像引导、原厂 EX 接管、拍摄就绪、卡挂载、fenestra 激活与落盘、零异常退出。未覆盖（按交互规则留给后续）：菜单文字路径（0x4032E130 链与 0x40EA3638 链的菜单面）、拍照与录短片、快门声导入、spaf 勾选页。这些在两份方案文档里给出步骤与判定点。

spaf 标题 id 修复的运行期路径也在未覆盖之列：画幅尺寸页首行的文本要进菜单才看得到，引导冒烟不按键，到不了那一页。离线证据是 `tests/test_chain_exec.py` 的回归用例（真实代码在 unicorn 里解析到字符串表）；运行期证据要等用户按 `plan-manual-checklist.md` 第 11、12 项目视核对。
