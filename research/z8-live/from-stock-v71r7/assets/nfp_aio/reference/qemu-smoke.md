# z8-qemu 冒烟记录：整合线 04.16.p0（Task 10 Step 2 自主部分）

日期：2026-12-06。被测载荷：整合线 `Z_8_0416.bin`（包 SHA-256 `f143b802740049a8b7d1490f584844bb93b581638e3e16d4f927b8d6fdf178c8`）切出的 MAIN。本记录只覆盖代理可自主完成的部分：启动到拍摄就绪、帧采集、日志检查、干净退出。拍照、录短片、快门声导入、spaf 勾选页涉及按键输入，只出方案不执行，见 `plan-qemu-button-sequences.md` 与 `plan-manual-checklist.md`。

## 载荷制备

从 worktree `out-aio-a/Z_8_0416.bin` 出发：

1. 复制到 `z8-qemu/.local/firmware/Z_8_0416.bin`。
2. 用 nikon-fw-key-tool 的 `decrypt_firmware.py`（复用 firmware.md 恢复的密钥）解密。五个模块 CRC 加包 CRC 全部通过，模块表与 stock 同构，EG 模块 `eg2070_0416p0.bi` 在 body+0x8E0D4、长 0x4E0495F。
3. 按 firmware.md 第四节的切法（body 偏移、去尾 2 字节 CRC）切出载荷 `.local/firmware/MAIN_0416p0.bi`：81,807,709 字节，SHA-256 `d4ac38f28519e087792a04407e4471c5f4c5785c6161248c240c40a8c996cd29`，与构建侧 `out-aio-a/main.main` 逐哈希一致。

载荷是 Task 9 的最终镜像（loader 终点 0x40C00000，不是中间镜像的 0x40B8A000）。长度等于原厂 MAIN，落在 z8-qemu `feature/experimental-grown-main` 的长度区间门内。

## 卡制备

模板 `blank-card.raw` 已被早前会话写脏（根目录有 NIKON001.DSC 等旧条目），先用 `tools/make_card.py` 重新生成干净模板 `.local/blank-card-task10.raw`（mkfs.exfat 1.3.2，8 GiB，128 KiB 簇）。事后已用同一工具按标准输出路径重生成共享模板 `.local/blank-card.raw` 并核验为空白，后续会话可直接用回标准路径。

卡内容按 inject_exfat.py 的直写方法（无挂载、无 root）制备 `.local/aio-card-001.raw`：

- `FENESTRA/`：空目录（fenestra 激活条件）。
- `CUSTOM_SOUND/test.wav`：96,044 字节，RIFF WAV、16-bit LE PCM、48 kHz 立体声、0.5 秒，符合 fork `docs/custom-shutter-sound.md` 的全部限制（PCM 96,000 字节 ≤ 288,000；容器 ≤ 524,288；ASCII 文件名）。

验证：`catalog` 列表与预期一致；回读哈希与源文件一致；`fsck.exfat -n` 干净（3 目录 1 文件）。制备脚本 `/tmp/opencode/make_task10_card.py`，回执 `/tmp/opencode/task10-aio-card-001.json`（会话产物，不入 git）。

## 会话

```sh
cd /home/gjk/git-repos/Nikon_Z8_RE/z8-qemu && source .local/env.sh
.local/venv/bin/python tools/run_native.py \
  --firmware .local/firmware/MAIN_0416p0.bi \
  --mcu .local/firmware/EX.bi \
  --qemu .local/build/qemu-system-aarch64 \
  --raw .local/liveview.raw \
  --output .local/runs/aio-001 \
  --port 8790 --native-controls --seconds 420 \
  --experimental-main-sha256 d4ac38f28519e087792a04407e4471c5f4c5785c6161248c240c40a8c996cd29 \
  --card .local/aio-card-001.raw
```

运行目录 `z8-qemu/.local/runs/aio-001`（.local 不进 git）。全程零按键零拨盘输入（`/state` 的 `submitted_inputs` 为 0），只读状态和抓帧。监控脚本 `/tmp/opencode/task10_monitor.py`：轮询 `/state`、每 12 秒抓一帧 `/frame.png`、就绪后 5 秒再抓一帧、然后 POST `/stop`。

## 判定

| 项 | 结果 |
| --- | --- |
| checks | 208/208 通过，0 失败 |
| error | null |
| owned_qemu_stopped | true（经 `/stop` 干净退出，无残留 QEMU 进程） |
| firmware_sha256 | `d4ac38f2…`（实验钉接受的就是整合 MAIN） |
| 拍摄就绪 | 墙钟 93.1 秒时 `ready` 为 true，`shooting_mode` = photo |
| 串行帧 | main 288 / mcu 286，bad_frames 0 |
| Z8_UNKNOWN（未建模 MMIO） | 0 处 |
| panic / abort / fault | 0 处（stderr.log 676 KB 全量扫描，命中的关键字均为良性指标名） |
| 输入计数 | submitted_inputs 0 |

对照 sp-af-native 冒烟（同机型同流程，fork 六组载荷）：同样是 208/208、error null、干净退出，就绪节奏相当（spafn-001 墙钟 181 秒含更长的收尾观察）。

## 帧产物

| 文件 | 内容 |
| --- | --- |
| `frame-t000s.png` 到 `frame-t084s.png` | 就绪前面板未开扫，均为 1×1 占位帧（69 字节） |
| `frame-ready.png`、`frame-ready-settled.png` | 就绪画面，1024×682，66,143 字节 |
| `final.png` / `final.ppm` | 会话结束帧，与就绪画面同尺寸 |

面板模型在开机阶段没有开机横幅可采：显示从空白直接进实时取景。本环境的「横幅」检查因此落在日志侧（上表零异常），画面留盘供用户人工查看。

## 卡上的固件写入（fenestra 激活的客观证据）

会话结束后重读卡目录，固件写入了：

- `NIKON001.DSC`（512 字节）、`DCIM/`、`NIKON/Z_8`：原厂挂载初始化。
- `FENESTRA/SCSEL1.CFG`（64 字节，头 4 字节 `ZSL1`，后带 CRC 字段）：fenestra 扩展的配置落盘。

无卡或无 `FENESTRA/` 目录时 fenestra 整体休眠、不会写这个文件，所以 `FENESTRA/SCSEL1.CFG` 的出现证明整合镜像里 fenestra 的卡检测与 ext_cfg 落盘路径都在工作。这同时说明直写的 exFAT 元数据能被固件的原厂 exFAT 驱动正常读写。

## 覆盖范围与未覆盖项

覆盖：最终镜像引导、原厂 EX 接管、拍摄就绪、卡挂载、fenestra 激活与落盘、零异常退出。未覆盖（按交互规则留给后续）：菜单文字路径（0x4032E130 链与 0x40EA3638 链的菜单面）、拍照与录短片、快门声导入、spaf 勾选页。这些在两份方案文档里给出步骤与判定点。
