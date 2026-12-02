================================================================================
Nikon Z8 C3.11 纯净无 Fenestra + 只读 WinLab/USB 诊断固件
(v71r7r25-NoFenestra-WinLab / 04.10.p0 / 显示 C 4.10)
================================================================================

固件信息 / Firmware Identity
  文件名 / File      : Z_8_0410.bin (99,051,117 bytes)
  固件版本 / Display : C 4.10 (内部标识 04.10.p0 / eg2070_0410p0.bi)
  Build ID           : 0xd5be0a7a
  MAIN SHA-256       : 6bf348f22b6242e208047367c528f5af514c3e9167f04ff3940bba4c800e31b3
  Package SHA-256    : ba27c84407c6a924e570aee7e95064380f338d3d5a528b8a527d8e975486bf91
  真机实测状态       : physical_camera_verified = false（本版修复基于 C 4.09 实机 WinLab
                       USB 高频抓包与 12 张实拍微秒级遥测铁证，已通过全套 81.8 MB 静态硬审计 +
                       Host ASan/UBSan 全套（Layer0 24/24 + LutCore 11/11 + XM6 Bridge 32/32 +
                       Model 2A 16/16 + nf_ptp 9/9 + PhotoMenu 6/6）+ ARM64 Unicorn 31/31 +
                       win-lab 5 套全系统 QEMU 回归 + 本地单会话实况/回放/REC 端到端实测与
                       截屏目检，刷机后可立即连 WinLab USB 实测验收）

================================================================================
一、v71r7r25 (C 4.10) 核心升级（根治持续半按对焦 EVF 严重掉帧 + 实况写盘加速）
================================================================================
【核心升级 1：根治持续半按对焦（AF-C）下 EVF 严重卡顿掉帧】
在您实机 C 4.09 上通过 WinLab USB 进行 20.2 秒高频采样（81 帧，0.25 s/帧，同时开启
3D .cube LUT + FilmSim Zf Grain2 + HDF2）后，精确定位到 4 处相互放大的真机根因：
  - 正常取景（s120=0）：frame_us 中位 16.59 ms，94% 稳锁 16 ms（60 fps）；
  - 持续半按对焦（s120=1）：44% 帧间隔失锁（其中 37% 出现 8 ms 120fps 同 VSync 双切，
    覆盖未扫出帧并造成下一周期 25~33 ms 冻结），frame_us 飙升到 22.5~24.0 ms！

本版一次性闭环修复全部 4 处根因（严格维持 Layer0Ctx == 11512 B 零 ABI 偏移）：
  1. VSync 锚定 60 Hz 节拍锁（hold_60hz，复用 RouteState 尾部 4 B 对齐空洞）：
     - 在 120 Hz ISP / display_hook 驱动 60 Hz EVF VSync 下，同一 VSync 周期内且距上次
       呈帧 < 13 ms 时稳定保持前帧，彻底消除 37% 的 8 ms 双切丢帧；同时严格按 evf_vsync_seq
       跨周期即刻放行，保证零 +8.33 ms 半拍相位漂移。
  2. 恢复 need_vsync == 1 下的 2-Bank 异步 XM6 重叠流水线：
     - 开启 3D LUT + XM6 时不再在 VSync 前同步排空 pend（避免 copy+LUT+XM6 串行到 22~24 ms），
       先让 Frame N+1 的 copy + 3/4 LUT 与 XM6(N) 并行重叠，再在提交 XM6(N+1) 前精确对齐
       1 帧/60 Hz VSync；纯 HDF+Grain 路径改为双事件等待（XM6 完成或 V+1 到达）。
  3. 3/4 段单次重叠 LUT（每帧 2 次 SMP 屏障替代 4 次）+ 16 行细粒度 SMP 条带：
     - 消除 CPU2 被 AF-C/主体检测抢占时在 212 行四分屏障处的集体停顿，将条带尾延迟减半。
  4. 新增 filmsim_runtime_xm6_still_in_flight()：
     - 纯胶片模拟 45MP 静照占用 XM6 Core 0 时，EVF/LCD 不再误退化到 27 ms ARM NEON HDF。

【核心升级 2：Live Photo（H.265 / HEVC）高负载与写盘加速】
基于您 C 4.09 实机 12 张微秒级 stream.log 与 45MP photo0 实测拆解：
  - 持续半按对焦时 45MP photo0 被 C 4.09 EVF 120 Hz 双倍渲染饿死，从 ~1.5 s 拖慢到 3.2~3.5 s；
    本版 EVF 4 项优化直接将 CPU2 / XM6 Core 0 算力归还给 photo0，大幅缩短高负载实况耗时。
  - 移除 live_encode_yield() 在 .MOV 写入循环内对 live_ui_poll() 的同步抢 GUI 互斥锁调用
    （保留轻量 la_native_yield()，mux_worker 仍每 2~5 ms 在写盘前后刷新 UI 图标），
    显著收敛重 AF 下的 .MOV 写入抖动（同时严格保留 q->closed 原厂 FAT 关闭安全护栏）。

完整保留 r24 全部纯净特性（零 Fenestra、原生 Page 0x5D5、只读 WinLab USB PTP、
主卡 DCIM/100LIVE_ 苹果直扫、后录 NCDT 预编码、LIVE_PAIR_Q 后台静默拷图 + PAIRQ.BIN/.BAK
双缓冲 CRC32 断电续传、45MP CEVA-XM6 胶片模拟、3D LUT、EVF/LCD、C64、竖屏录像）。

================================================================================
二、刷机步骤（从 C 4.09 / C 4.08 / C 4.07 / 官方 C 3.11 均可一步直刷！）
================================================================================
1. 将 Z_8_0410.bin 拷入存储卡根目录，在相机「设定菜单 → 固件版本」一步升级至 C 4.10。
2. 刷机后可在原厂「设定菜单 → 固件版本」确认显示 C 4.10，并在「Z8 扩展设置 → 诊断与恢复默认」
   确认配置保存 OK 与 USB:ON（注：诊断页内静态文字仍显示 C 4.09 Pure EL1 +USB，属纯文案，
   实际以原厂固件版本页 C 4.10 与 Build ID 0xd5be0a7a 为准）。
3. 应急安全旁路：拔卡开机、卡上无 FENESTRA 目录，或放置 SAFE.FLAG 即可零占用安全旁路。

================================================================================
三、自动验证结果摘要（详见 EVIDENCE/）
================================================================================
  - 静态硬审计    : 37/37 原 Fenestra 钩子全量归位（30 原厂还原 + 2 PB + 2 Stage1 +
                    3 独立只读 USB PTP），0 Fenestra 签名，0 tlbi/at/ttbr/eret，
                    0 FP，0 非核 SIMD，0 Q-Spill，0 Split LL/SC，0 可写段，
                    0 未解释字节，0 缺字，3 路 99 MB 加密包回环校验通过
  - Host ASan/UBSan: Layer0 24/24 PASS（含 Suite 23 + 新 Suite 24 持续半按 AF 3D LUT+XM6
                     100% 异步重叠、VSync 锚定 hold_60hz、0 次 8ms 双切、FilmSim 静照避让）+
                     LutCore 11/11 + XM6 Bridge NEON/Scalar 32/32 + Model 2A 16/16 +
                     nf_ptp 9/9 + PhotoMenu 6/6
  - ARM64 Unicorn : test_nf_ptp_unicorn 4/4 PASS + EVF 全链路 27/27 PASS（合计 31/31）
  - 全系统 QEMU (1) 4 阶段菜单/持久化/待机唤醒/安全旁路: 28/28 PASS
                    (z8_unknown=0, z9_unknown=0, panics=0)
  - 全系统 QEMU (2A) 纯净卡 Page 0x5D5 现场开实况 -> 按快门:
                    display_status=0xc03, live_ready=true,
                    DCIM/100LIVE_/DSC_0001.MOV + .JPG (Apple UUID 92B99451-AF54-E87D-676E-243FDAE8B00E 一致),
                    tx=1, err=0, z8_unknown=0, panics=0
  - 全系统 QEMU (2B) 冷启胶片模拟 HDF/Zf 颗粒 + 实况 -> 按快门:
                    display_status=0xc03, live_ready=true,
                    photos_completed=1, live_applied=479,
                    DCIM/100LIVE_/DSC_0001.MOV + .JPG (UUID 6A4A757A-1DB1-826C-21CE-707223BA9AF8 一致), tx=1, err=0
  - 全系统 QEMU (3) 原生 EX MCU EVF (LCD -> EVF -> LCD): 9/9 PASS
                    (z8_unknown=0, z9_unknown=0, panics=0)
  - 全系统 QEMU (4) 断电残留脏文件 + 损坏 PAIRQ.BIN 回退 .BAK + 实况关闭态 0 Class 0x24 开机续传:
                    9/9 PASS (copies=1, err=0, PAIRQ 已清零,
                    z8_unknown=0, z9_unknown=0, panics=0)
  - 本地交互式 Lab  : 单会话完整跑通 C 4.10 (0xd5be0a7a) 菜单开实况 -> 12/12 LIVE 亮白 ->
                    快门 DSC_0001 (MOV=1153563 B hvc1+lpcm, UUID 7472E9A1-7942-0F15-55F8-1CB9BE4CFAFD) ->
                    同会话 PLAY 回放 Page 0x552 LIVE 徽标 -> REC 键 Page 0x56c 播实况全链路
