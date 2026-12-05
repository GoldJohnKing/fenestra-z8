/* spaf-arena: the producer shim, native rewrite (the sixth SP AF
 * assembly unit, the last one before the core).
 *
 * SPECS 'spaf-arena' (z8patch/compiled.py) places this unit at
 * 0x401E4000 with limit 0x401E4500.  The entry symbol spaf_shim sits
 * exactly at the base: the image patch 0x40DFF688 (bl 0x401E4000,
 * Task 10 emits it) encodes that absolute target.  The carried Z9
 * 5.30 producer slice (z8spaf/data/z9-slice.bin, 6,224 B) lands right
 * above this window at 0x401E4500 as a data edit, and this unit calls
 * it there.
 *
 * The oracle is the first 924 B of the composed v36-lite arena image
 * z8spaf/data/oracle/arena-v35.bin: 0x401E4000..0x401E439C, 231
 * instructions, the producer front end the v36-lite compose wired the
 * patch word 0x40DFF688 to.  Full disassembly (capstone, VA
 * 0x401E4000, written before this rewrite):
 *
 *   401e4000  mov        x15, #0xe8f0
 *   401e4004  movk       x15, #0x382, lsl #16
 *   401e4008  movk       x15, #0xa, lsl #32
 *   401e400c  movk       x15, #0, lsl #48
 *   401e4010  mov        x9, #0x68b8
 *   401e4014  movk       x9, #0x37d, lsl #16
 *   401e4018  movk       x9, #0xa, lsl #32
 *   401e401c  movk       x9, #0, lsl #48
 *   401e4020  cmp        x0, x9
 *   401e4024  b.lo       #0x401e4354
 *   401e4028  mov        x9, #0x9420
 *   401e402c  movk       x9, #0x37d, lsl #16
 *   401e4030  movk       x9, #0xa, lsl #32
 *   401e4034  movk       x9, #0, lsl #48
 *   401e4038  cmp        x0, x9
 *   401e403c  b.hs       #0x401e4354
 *   401e4040  mov        x9, #0xd9b0
 *   401e4044  movk       x9, #0x38f, lsl #16
 *   401e4048  movk       x9, #0xa, lsl #32
 *   401e404c  movk       x9, #0, lsl #48
 *   401e4050  cmp        x1, x9
 *   401e4054  b.ne       #0x401e4360
 *   401e4058  mov        x9, #0
 *   401e405c  movk       x9, #0, lsl #16
 *   401e4060  movk       x9, #8, lsl #32
 *   401e4064  movk       x9, #0, lsl #48
 *   401e4068  cmp        x2, x9
 *   401e406c  b.lo       #0x401e408c
 *   401e4070  mov        x9, #0
 *   401e4074  movk       x9, #0, lsl #16
 *   401e4078  movk       x9, #0x10, lsl #32
 *   401e407c  movk       x9, #0, lsl #48
 *   401e4080  cmp        x2, x9
 *   401e4084  b.hs       #0x401e436c
 *   401e4088  b          #0x401e40bc
 *   401e408c  mov        x9, #0
 *   401e4090  movk       x9, #0xa000, lsl #16
 *   401e4094  movk       x9, #0, lsl #32
 *   401e4098  movk       x9, #0, lsl #48
 *   401e409c  cmp        x2, x9
 *   401e40a0  b.lo       #0x401e436c
 *   401e40a4  mov        x9, #0
 *   401e40a8  movk       x9, #0xa060, lsl #16
 *   401e40ac  movk       x9, #0, lsl #32
 *   401e40b0  movk       x9, #0, lsl #48
 *   401e40b4  cmp        x2, x9
 *   401e40b8  b.hs       #0x401e436c
 *   401e40bc  tst        x2, #7
 *   401e40c0  b.ne       #0x401e436c
 *   401e40c4  mov        x9, #0x7998
 *   401e40c8  movk       x9, #0x34f, lsl #16
 *   401e40cc  movk       x9, #0xa, lsl #32
 *   401e40d0  movk       x9, #0, lsl #48
 *   401e40d4  ldr        x9, [x9]
 *   401e40d8  cbz        x9, #0x401e4378
 *   401e40dc  mov        x10, #0
 *   401e40e0  movk       x10, #0, lsl #16
 *   401e40e4  movk       x10, #0x10, lsl #32
 *   401e40e8  movk       x10, #0, lsl #48
 *   401e40ec  cmp        x9, x10
 *   401e40f0  b.hs       #0x401e4378
 *   401e40f4  ldr        x9, [x9, #0x9e0]
 *   401e40f8  cbz        x9, #0x401e4378
 *   401e40fc  mov        x10, #0
 *   401e4100  movk       x10, #0, lsl #16
 *   401e4104  movk       x10, #0x10, lsl #32
 *   401e4108  movk       x10, #0, lsl #48
 *   401e410c  cmp        x9, x10
 *   401e4110  b.hs       #0x401e4378
 *   401e4114  ldr        w10, [x9, #0x58]
 *   401e4118  cmp        w10, #1
 *   401e411c  b.eq       #0x401e4128
 *   401e4120  cmp        w10, #0xc
 *   401e4124  b.ne       #0x401e4378
 *   401e4128  mov        w10, #0x11
 *   401e412c  nop
 *   401e4130  sub        sp, sp, #0x870
 *   401e4134  stp        x19, x20, [sp]
 *   401e4138  stp        x21, x22, [sp, #0x10]
 *   401e413c  stp        x23, x24, [sp, #0x20]
 *   401e4140  stp        x25, x26, [sp, #0x30]
 *   401e4144  str        x30, [sp, #0x40]
 *   401e4148  mov        x19, x0
 *   401e414c  mov        x21, x1
 *   401e4150  mov        x22, x2
 *   401e4154  mov        x23, #0xe8f0
 *   401e4158  movk       x23, #0x382, lsl #16
 *   401e415c  movk       x23, #0xa, lsl #32
 *   401e4160  movk       x23, #0, lsl #48
 *   401e4164  add        x20, sp, #0x50
 *   401e4168  add        x24, sp, #0x810
 *   401e416c  mov        x0, x20
 *   401e4170  mov        x1, x19
 *   401e4174  mov        w2, #0x100
 *   401e4178  bl         #0x401e4384
 *   401e417c  add        x0, x20, #0x128
 *   401e4180  add        x1, x19, #0x110
 *   401e4184  mov        w2, #0x100
 *   401e4188  bl         #0x401e4384
 *   401e418c  add        x0, x20, #0x240
 *   401e4190  add        x1, x19, #0x210
 *   401e4194  mov        w2, #0x100
 *   401e4198  bl         #0x401e4384
 *   401e419c  add        x0, x20, #0x358
 *   401e41a0  add        x1, x19, #0x310
 *   401e41a4  mov        w2, #0x100
 *   401e41a8  bl         #0x401e4384
 *   401e41ac  add        x0, x20, #0x470
 *   401e41b0  add        x1, x19, #0x410
 *   401e41b4  mov        w2, #0x100
 *   401e41b8  bl         #0x401e4384
 *   401e41bc  add        x0, x20, #0x588
 *   401e41c0  add        x1, x19, #0x510
 *   401e41c4  mov        w2, #0x100
 *   401e41c8  bl         #0x401e4384
 *   401e41cc  add        x0, x20, #0x6a0
 *   401e41d0  add        x1, x19, #0x610
 *   401e41d4  mov        w2, #0x100
 *   401e41d8  bl         #0x401e4384
 *   401e41dc  add        x0, x20, #0x7b4
 *   401e41e0  mov        x1, #0x9414
 *   401e41e4  movk       x1, #0x37d, lsl #16
 *   401e41e8  movk       x1, #0xa, lsl #32
 *   401e41ec  movk       x1, #0, lsl #48
 *   401e41f0  mov        w2, #0xc
 *   401e41f4  bl         #0x401e4384
 *   401e41f8  sub        x9, x21, #0x298
 *   401e41fc  ldr        x9, [x9]
 *   401e4200  cbz        x9, #0x401e420c
 *   401e4204  ldr        w10, [x9, #0x1214]
 *   401e4208  b          #0x401e4210
 *   401e420c  mov        w10, #0
 *   401e4210  str        w10, [x24, #0x24]
 *   401e4214  mov        x0, x24
 *   401e4218  mov        x1, x23
 *   401e421c  mov        w2, #0x24
 *   401e4220  bl         #0x401e4384
 *   401e4224  ldr        w10, [x23, #0x24]
 *   401e4228  str        w10, [x24, #0x28]
 *   401e422c  ldr        w10, [x23, #0x28]
 *   401e4230  str        w10, [x24, #0x2c]
 *   401e4234  ldr        w10, [x23, #0x2c]
 *   401e4238  str        w10, [x24, #0x30]
 *   401e423c  ldr        w10, [x23, #0x30]
 *   401e4240  str        w10, [x24, #0x34]
 *   401e4244  add        x0, x24, #0x38
 *   401e4248  add        x1, x23, #0x38
 *   401e424c  mov        w2, #0x20
 *   401e4250  bl         #0x401e4384
 *   401e4254  mov        x0, x20
 *   401e4258  mov        x1, x21
 *   401e425c  mov        x2, x22
 *   401e4260  bl         #0x401e4500
 *   401e4264  mov        w10, #0x16
 *   401e4268  nop
 *   401e426c  mov        x0, x19
 *   401e4270  mov        x1, x20
 *   401e4274  mov        w2, #0x100
 *   401e4278  bl         #0x401e4384
 *   401e427c  add        x0, x19, #0x110
 *   401e4280  add        x1, x20, #0x128
 *   401e4284  mov        w2, #0x100
 *   401e4288  bl         #0x401e4384
 *   401e428c  add        x0, x19, #0x210
 *   401e4290  add        x1, x20, #0x240
 *   401e4294  mov        w2, #0x100
 *   401e4298  bl         #0x401e4384
 *   401e429c  add        x0, x19, #0x310
 *   401e42a0  add        x1, x20, #0x358
 *   401e42a4  mov        w2, #0x100
 *   401e42a8  bl         #0x401e4384
 *   401e42ac  add        x0, x19, #0x410
 *   401e42b0  add        x1, x20, #0x470
 *   401e42b4  mov        w2, #0x100
 *   401e42b8  bl         #0x401e4384
 *   401e42bc  add        x0, x19, #0x510
 *   401e42c0  add        x1, x20, #0x588
 *   401e42c4  mov        w2, #0x100
 *   401e42c8  bl         #0x401e4384
 *   401e42cc  add        x0, x19, #0x610
 *   401e42d0  add        x1, x20, #0x6a0
 *   401e42d4  mov        w2, #0x100
 *   401e42d8  bl         #0x401e4384
 *   401e42dc  mov        x0, #0x9414
 *   401e42e0  movk       x0, #0x37d, lsl #16
 *   401e42e4  movk       x0, #0xa, lsl #32
 *   401e42e8  movk       x0, #0, lsl #48
 *   401e42ec  add        x1, x20, #0x7b4
 *   401e42f0  mov        w2, #0xc
 *   401e42f4  bl         #0x401e4384
 *   401e42f8  mov        x0, x23
 *   401e42fc  mov        x1, x24
 *   401e4300  mov        w2, #0x24
 *   401e4304  bl         #0x401e4384
 *   401e4308  ldr        w10, [x24, #0x28]
 *   401e430c  str        w10, [x23, #0x24]
 *   401e4310  ldr        w10, [x24, #0x2c]
 *   401e4314  str        w10, [x23, #0x28]
 *   401e4318  ldr        w10, [x24, #0x30]
 *   401e431c  str        w10, [x23, #0x2c]
 *   401e4320  ldr        w10, [x24, #0x34]
 *   401e4324  str        w10, [x23, #0x30]
 *   401e4328  add        x0, x23, #0x38
 *   401e432c  add        x1, x24, #0x38
 *   401e4330  mov        w2, #0x20
 *   401e4334  bl         #0x401e4384
 *   401e4338  ldr        x30, [sp, #0x40]
 *   401e433c  ldp        x25, x26, [sp, #0x30]
 *   401e4340  ldp        x23, x24, [sp, #0x20]
 *   401e4344  ldp        x21, x22, [sp, #0x10]
 *   401e4348  ldp        x19, x20, [sp]
 *   401e434c  add        sp, sp, #0x870
 *   401e4350  ret
 *   401e4354  mov        w10, #0x12
 *   401e4358  nop
 *   401e435c  b          #0x40e236b0
 *   401e4360  mov        w10, #0x13
 *   401e4364  nop
 *   401e4368  b          #0x40e236b0
 *   401e436c  mov        w10, #0x14
 *   401e4370  nop
 *   401e4374  b          #0x40e236b0
 *   401e4378  mov        w10, #0x15
 *   401e437c  nop
 *   401e4380  b          #0x40e236b0
 *   401e4384  cbz        x2, #0x401e4398
 *   401e4388  ldrb       w3, [x1], #1
 *   401e438c  strb       w3, [x0], #1
 *   401e4390  subs       x2, x2, #1
 *   401e4394  cbnz       x2, #0x401e4388
 *   401e4398  ret
 *
 * Disassembly conclusions (checked against the task brief before
 * writing, as the brief requires):
 *
 * - The shim is a precondition gate, a request builder and a writeback
 *   around one call.  The gates run before any frame: x0 inside
 *   [0xA037D68B8, 0xA037D9420) (the producer context object, 0x2B68 B,
 *   the 0xC B record at its end included), x1 equal to the magic
 *   0xA038FD9B0, x2 inside [0xA0000000, 0xA0600000) or
 *   [0x800000000, 0x1000000000) and 8-aligned, then the pointer chain:
 *   [0xA034F7998] non-null and below 0x1000000000, its +0x9E0 word
 *   non-null and below 0x1000000000, and the mode word
 *   [[0xA034F7998]+0x9E0]+0x58 equal to 1 (photo) or 0xC (video).
 * - Each failed gate leaves a marker in w10 (0x12 the x0 window, 0x13
 *   the magic, 0x14 the x2 window, 0x15 the chain) and tail-branches
 *   to the original producer 0x40E236B0 with x0, x1 and x2 exactly as
 *   the caller passed them: the producer sees the unmodified request.
 *   x15 carries 0xA0382E8F0 (the engine state base) from the first
 *   instruction on every path, checked or not, and survives into the
 *   caller.  The nops after the markers are compose-time padding,
 *   translated verbatim.
 * - The success path keeps a 0x870 frame: x19..x26 and the caller's
 *   x30 spilled at [sp..0x48], x19 = x0 (the context), x21 = x1 (the
 *   magic), x22 = x2 (the output buffer), x23 = 0xA0382E8F0 (the
 *   engine state), x20 = sp+0x50 (the request buffer, 0x7C0 B) and
 *   x24 = sp+0x810 (the engine scratch, 0x58 B).
 * - The request build is eight byte copies through the in-shim memcpy
 *   at 0x401E4384: seven 0x100 B boxes from the context (stride 0x110)
 *   into the request slots 0x0, 0x128, 0x240, 0x358, 0x470, 0x588 and
 *   0x6A0, and a 0xC B record from 0xA037D9414 into request+0x7B4.
 *   The engine state follows into the frame scratch at sp+0x810,
 *   which is request+0x7C0: the request's own engine region.  The save
 *   writes the w10 word at scratch+0x24 first, then a 0x24 B copy at
 *   scratch+0, four words engine+0x24..0x30 at scratch+0x28..0x34, and
 *   a 0x20 B copy at scratch+0x38.  w10 itself is [x1-0x298] or, when
 *   that pointer is non-null, [[x1-0x298]+0x1214].  The engine word at
 *   +0x34..0x38 is neither saved nor restored, and the w10 word is
 *   never read back: it dies in the scratch.
 * - The slice call passes (x0 = the request buffer, x1 = the magic,
 *   x2 = the caller's output buffer) and returns normally.  The slice
 *   never touches the context directly: it reads the boxes through
 *   the request, treats request+0x7C0 as the engine state (its x27
 *   register) and updates engine words there, reads fields of the
 *   magic region and the output buffer, and writes flags to absolute
 *   RAM around 0xA0292xxxx.  The writeback then replays every build
 *   copy in reverse direction (the seven boxes back into the context,
 *   the record back to 0xA037D9414, the scratch back into the engine
 *   state), so the slice's engine updates persist and everything else
 *   returns unchanged.  The epilogue restores the frame and the run
 *   returns.  The success markers 0x11 (before the frame) and 0x16
 *   (after the slice) in w10 are transient: the writeback word copies
 *   reload w10, so the final x10 is the engine word the last copy
 *   fetched.
 * - The byte memcpy at 0x401E4384 (cbz, ldrb/strb post-indexed loop,
 *   ret) is the shim's only internal callee: 20 of its 21 BLs.  It
 *   leaves w3 holding the last byte it moved, which flows into the
 *   slice as its x3.
 * - The called stock functions, the complete list.  The shim's own
 *   externals are exactly two: 0x401E4500 (the carried Z9 slice entry,
 *   one bl, the call this unit exists to make) and 0x40E236B0 (the
 *   original producer, four b tails, one per precondition failure).
 *   The task brief's "about 30 BLs to about 10 stock functions" live
 *   in the SLICE this unit calls, not in the shim: 0x40DB7650 (1
 *   site), 0x40DFE878 (6), 0x40DFE898 (2), 0x40DFE988 (8), 0x40DFEA00
 *   (1), 0x40E03740 (5), 0x40E038E8 (1), 0x40E03DB0 (1), 0x40E116E8
 *   (4) and 0x40E24E18 (1), 30 sites in total.  The slice is carried
 *   data, not unit code, so those ten stay slice-internal calls.  The
 *   differential test mocks all ten, so the slice itself executes for
 *   real on both sides of the comparison.
 *
 * The translation below is instruction-for-instruction: same register
 * roles, same constants (the original carries no literal pool: every
 * constant is a movz/movk chain, kept verbatim), same branch shape.
 * The unit sits at the oracle's own base and every branch target (the
 * internal labels, the slice entry 0x401E4500, the fallback
 * 0x40E236B0) keeps its original absolute address, so the assembled
 * 924 B are identical to the oracle bytes, word for word.  The 20 BLs
 * into the byte memcpy stay internal BLs to the translated memcpy
 * label.  The slice call and the four fallback tails go through
 * original_ symbols, all inside the linker's +-128 MiB window of
 * 0x401E4000.  The differential proof in
 * tests/test_spaf_diff_shim.py is the acceptance gate.
 */

.text
.balign 16
.global spaf_shim
spaf_shim:
    /* The precondition gates: no frame yet, arguments untouched. */
    mov  x15, #0xe8f0                 // 401e4000: x15 = 0xA0382E8F0
    movk x15, #0x382, lsl #16         // 401e4004
    movk x15, #0xa, lsl #32           // 401e4008
    movk x15, #0, lsl #48             // 401e400c
    mov  x9, #0x68b8                  // 401e4010: x9 = 0xA037D68B8
    movk x9, #0x37d, lsl #16          // 401e4014
    movk x9, #0xa, lsl #32            // 401e4018
    movk x9, #0, lsl #48              // 401e401c
    cmp  x0, x9                       // 401e4020
    b.lo .Lfb_x0                      // 401e4024 -> 401e4354
    mov  x9, #0x9420                  // 401e4028: x9 = 0xA037D9420
    movk x9, #0x37d, lsl #16          // 401e402c
    movk x9, #0xa, lsl #32            // 401e4030
    movk x9, #0, lsl #48              // 401e4034
    cmp  x0, x9                       // 401e4038
    b.hs .Lfb_x0                      // 401e403c -> 401e4354
    mov  x9, #0xd9b0                  // 401e4040: x9 = 0xA038FD9B0
    movk x9, #0x38f, lsl #16          // 401e4044
    movk x9, #0xa, lsl #32            // 401e4048
    movk x9, #0, lsl #48              // 401e404c
    cmp  x1, x9                       // 401e4050
    b.ne .Lfb_x1                      // 401e4054 -> 401e4360
    mov  x9, #0                       // 401e4058: x9 = 0x800000000
    movk x9, #0, lsl #16              // 401e405c
    movk x9, #8, lsl #32              // 401e4060
    movk x9, #0, lsl #48              // 401e4064
    cmp  x2, x9                       // 401e4068
    b.lo .Llow_window                 // 401e406c -> 401e408c
    mov  x9, #0                       // 401e4070: x9 = 0x1000000000
    movk x9, #0, lsl #16              // 401e4074
    movk x9, #0x10, lsl #32           // 401e4078
    movk x9, #0, lsl #48              // 401e407c
    cmp  x2, x9                       // 401e4080
    b.hs .Lfb_x2                      // 401e4084 -> 401e436c
    b    .Laligned                    // 401e4088 -> 401e40bc
.Llow_window:                          // == 401e408c
    mov  x9, #0                       // 401e408c: x9 = 0xA0000000
    movk x9, #0xa000, lsl #16         // 401e4090
    movk x9, #0, lsl #32              // 401e4094
    movk x9, #0, lsl #48              // 401e4098
    cmp  x2, x9                       // 401e409c
    b.lo .Lfb_x2                      // 401e40a0 -> 401e436c
    mov  x9, #0                       // 401e40a4: x9 = 0xA0600000
    movk x9, #0xa060, lsl #16         // 401e40a8
    movk x9, #0, lsl #32              // 401e40ac
    movk x9, #0, lsl #48              // 401e40b0
    cmp  x2, x9                       // 401e40b4
    b.hs .Lfb_x2                      // 401e40b8 -> 401e436c
.Laligned:                             // == 401e40bc
    tst  x2, #7                       // 401e40bc
    b.ne .Lfb_x2                      // 401e40c0 -> 401e436c
    mov  x9, #0x7998                  // 401e40c4: x9 = 0xA034F7998
    movk x9, #0x34f, lsl #16          // 401e40c8
    movk x9, #0xa, lsl #32            // 401e40cc
    movk x9, #0, lsl #48              // 401e40d0
    ldr  x9, [x9]                     // 401e40d4: the chain root
    cbz  x9, .Lfb_chain               // 401e40d8 -> 401e4378
    mov  x10, #0                      // 401e40dc: x10 = 0x1000000000
    movk x10, #0, lsl #16             // 401e40e0
    movk x10, #0x10, lsl #32          // 401e40e4
    movk x10, #0, lsl #48             // 401e40e8
    cmp  x9, x10                      // 401e40ec
    b.hs .Lfb_chain                   // 401e40f0 -> 401e4378
    ldr  x9, [x9, #0x9e0]             // 401e40f4: the chain middle
    cbz  x9, .Lfb_chain               // 401e40f8 -> 401e4378
    mov  x10, #0                      // 401e40fc: x10 = 0x1000000000
    movk x10, #0, lsl #16             // 401e4100
    movk x10, #0x10, lsl #32          // 401e4104
    movk x10, #0, lsl #48             // 401e4108
    cmp  x9, x10                      // 401e410c
    b.hs .Lfb_chain                   // 401e4110 -> 401e4378
    ldr  w10, [x9, #0x58]             // 401e4114: the mode word
    cmp  w10, #1                      // 401e4118
    b.eq .Lmode_ok                    // 401e411c -> 401e4128
    cmp  w10, #0xc                    // 401e4120
    b.ne .Lfb_chain                   // 401e4124 -> 401e4378
.Lmode_ok:                             // == 401e4128
    mov  w10, #0x11                   // 401e4128: the success marker
    nop                               // 401e412c

    /* The 0x870 frame and the register roles. */
    sub  sp, sp, #0x870               // 401e4130
    stp  x19, x20, [sp]               // 401e4134
    stp  x21, x22, [sp, #0x10]        // 401e4138
    stp  x23, x24, [sp, #0x20]        // 401e413c
    stp  x25, x26, [sp, #0x30]        // 401e4140
    str  x30, [sp, #0x40]             // 401e4144: the caller's x30
    mov  x19, x0                      // 401e4148: the context
    mov  x21, x1                      // 401e414c: the magic
    mov  x22, x2                      // 401e4150: the output buffer
    mov  x23, #0xe8f0                 // 401e4154: x23 = 0xA0382E8F0
    movk x23, #0x382, lsl #16         // 401e4158
    movk x23, #0xa, lsl #32           // 401e415c
    movk x23, #0, lsl #48             // 401e4160
    add  x20, sp, #0x50               // 401e4164: the request buffer
    add  x24, sp, #0x810              // 401e4168: the engine scratch

    /* The request build: seven boxes then the record, byte by byte. */
    mov  x0, x20                      // 401e416c: box 1
    mov  x1, x19                     // 401e4170
    mov  w2, #0x100                  // 401e4174
    bl   .Lmemcpy                     // 401e4178
    add  x0, x20, #0x128              // 401e417c: box 2
    add  x1, x19, #0x110             // 401e4180
    mov  w2, #0x100                  // 401e4184
    bl   .Lmemcpy                     // 401e4188
    add  x0, x20, #0x240              // 401e418c: box 3
    add  x1, x19, #0x210             // 401e4190
    mov  w2, #0x100                  // 401e4194
    bl   .Lmemcpy                     // 401e4198
    add  x0, x20, #0x358              // 401e419c: box 4
    add  x1, x19, #0x310             // 401e41a0
    mov  w2, #0x100                  // 401e41a4
    bl   .Lmemcpy                     // 401e41a8
    add  x0, x20, #0x470              // 401e41ac: box 5
    add  x1, x19, #0x410             // 401e41b0
    mov  w2, #0x100                  // 401e41b4
    bl   .Lmemcpy                     // 401e41b8
    add  x0, x20, #0x588              // 401e41bc: box 6
    add  x1, x19, #0x510             // 401e41c0
    mov  w2, #0x100                  // 401e41c4
    bl   .Lmemcpy                     // 401e41c8
    add  x0, x20, #0x6a0              // 401e41cc: box 7
    add  x1, x19, #0x610             // 401e41d0
    mov  w2, #0x100                  // 401e41d4
    bl   .Lmemcpy                     // 401e41d8
    add  x0, x20, #0x7b4              // 401e41dc: the record slot
    mov  x1, #0x9414                  // 401e41e0: x1 = 0xA037D9414
    movk x1, #0x37d, lsl #16          // 401e41e4
    movk x1, #0xa, lsl #32            // 401e41e8
    movk x1, #0, lsl #48              // 401e41ec
    mov  w2, #0xc                    // 401e41f0
    bl   .Lmemcpy                     // 401e41f4

    /* The engine state save into the frame scratch, w10 word first.
     * The scratch is request+0x7C0: the slice reads and updates the
     * engine words through it, and the writeback below persists those
     * updates back into the real engine state. */
    sub  x9, x21, #0x298              // 401e41f8: the w10 chain root
    ldr  x9, [x9]                     // 401e41fc
    cbz  x9, .Lw10_zero               // 401e4200 -> 401e420c
    ldr  w10, [x9, #0x1214]           // 401e4204: the deep word
    b    .Lw10_done                   // 401e4208 -> 401e4210
.Lw10_zero:                            // == 401e420c
    mov  w10, #0                      // 401e420c: the null chain
.Lw10_done:                            // == 401e4210
    str  w10, [x24, #0x24]            // 401e4210
    mov  x0, x24                      // 401e4214: the 0x24 B head
    mov  x1, x23                     // 401e4218
    mov  w2, #0x24                   // 401e421c
    bl   .Lmemcpy                     // 401e4220
    ldr  w10, [x23, #0x24]            // 401e4224: the four words
    str  w10, [x24, #0x28]            // 401e4228
    ldr  w10, [x23, #0x28]            // 401e422c
    str  w10, [x24, #0x2c]            // 401e4230
    ldr  w10, [x23, #0x2c]            // 401e4234
    str  w10, [x24, #0x30]            // 401e4238
    ldr  w10, [x23, #0x30]            // 401e423c
    str  w10, [x24, #0x34]            // 401e4240
    add  x0, x24, #0x38               // 401e4244: the 0x20 B tail
    add  x1, x23, #0x38              // 401e4248
    mov  w2, #0x20                   // 401e424c
    bl   .Lmemcpy                     // 401e4250

    /* The producer slice: the one call this unit exists to make.  It
     * takes the request buffer (not the context), the magic and the
     * caller's output buffer. */
    mov  x0, x20                      // 401e4254: the request buffer
    mov  x1, x21                      // 401e4258: the magic
    mov  x2, x22                      // 401e425c: the output buffer
    bl   original_401e4500            // 401e4260: the carried slice
    mov  w10, #0x16                   // 401e4264: the post-slice marker
    nop                               // 401e4268

    /* The writeback: every build copy replayed in reverse direction. */
    mov  x0, x19                      // 401e426c: box 1 back
    mov  x1, x20                     // 401e4270
    mov  w2, #0x100                  // 401e4274
    bl   .Lmemcpy                     // 401e4278
    add  x0, x19, #0x110              // 401e427c: box 2 back
    add  x1, x20, #0x128             // 401e4280
    mov  w2, #0x100                  // 401e4284
    bl   .Lmemcpy                     // 401e4288
    add  x0, x19, #0x210              // 401e428c: box 3 back
    add  x1, x20, #0x240             // 401e4290
    mov  w2, #0x100                  // 401e4294
    bl   .Lmemcpy                     // 401e4298
    add  x0, x19, #0x310              // 401e429c: box 4 back
    add  x1, x20, #0x358             // 401e42a0
    mov  w2, #0x100                  // 401e42a4
    bl   .Lmemcpy                     // 401e42a8
    add  x0, x19, #0x410              // 401e42ac: box 5 back
    add  x1, x20, #0x470             // 401e42b0
    mov  w2, #0x100                  // 401e42b4
    bl   .Lmemcpy                     // 401e42b8
    add  x0, x19, #0x510              // 401e42bc: box 6 back
    add  x1, x20, #0x588             // 401e42c0
    mov  w2, #0x100                  // 401e42c4
    bl   .Lmemcpy                     // 401e42c8
    add  x0, x19, #0x610              // 401e42cc: box 7 back
    add  x1, x20, #0x6a0             // 401e42d0
    mov  w2, #0x100                  // 401e42d4
    bl   .Lmemcpy                     // 401e42d8
    mov  x0, #0x9414                  // 401e42dc: the record back
    movk x0, #0x37d, lsl #16          // 401e42e0
    movk x0, #0xa, lsl #32            // 401e42e4
    movk x0, #0, lsl #48              // 401e42e8
    add  x1, x20, #0x7b4              // 401e42ec
    mov  w2, #0xc                    // 401e42f0
    bl   .Lmemcpy                     // 401e42f4

    /* The engine state restore from the scratch: the slice's updates
     * persist through this copy. */
    mov  x0, x23                      // 401e42f8: the 0x24 B head
    mov  x1, x24                     // 401e42fc
    mov  w2, #0x24                   // 401e4300
    bl   .Lmemcpy                     // 401e4304
    ldr  w10, [x24, #0x28]            // 401e4308: the four words
    str  w10, [x23, #0x24]            // 401e430c
    ldr  w10, [x24, #0x2c]            // 401e4310
    str  w10, [x23, #0x28]            // 401e4314
    ldr  w10, [x24, #0x30]            // 401e4318
    str  w10, [x23, #0x2c]            // 401e431c
    ldr  w10, [x24, #0x34]            // 401e4320
    str  w10, [x23, #0x30]            // 401e4324
    add  x0, x23, #0x38               // 401e4328: the 0x20 B tail
    add  x1, x24, #0x38              // 401e432c
    mov  w2, #0x20                   // 401e4330
    bl   .Lmemcpy                     // 401e4334

.Lepilogue:                            // == 401e4338
    ldr  x30, [sp, #0x40]             // 401e4338: the caller's x30
    ldp  x25, x26, [sp, #0x30]        // 401e433c
    ldp  x23, x24, [sp, #0x20]        // 401e4340
    ldp  x21, x22, [sp, #0x10]        // 401e4344
    ldp  x19, x20, [sp]               // 401e4348
    add  sp, sp, #0x870               // 401e434c
    ret                               // 401e4350

    /* The four precondition failures: a marker, a padding nop, and
     * the tail branch to the original producer. */
.Lfb_x0:                               // == 401e4354
    mov  w10, #0x12                   // 401e4354
    nop                               // 401e4358
    b    original_40e236b0            // 401e435c
.Lfb_x1:                               // == 401e4360
    mov  w10, #0x13                   // 401e4360
    nop                               // 401e4364
    b    original_40e236b0            // 401e4368
.Lfb_x2:                               // == 401e436c
    mov  w10, #0x14                   // 401e436c
    nop                               // 401e4370
    b    original_40e236b0            // 401e4374
.Lfb_chain:                            // == 401e4378
    mov  w10, #0x15                   // 401e4378
    nop                               // 401e437c
    b    original_40e236b0            // 401e4380

    /* The in-shim byte memcpy: 20 BLs reach this label.  The last
     * byte it moves stays in w3 and flows on as the slice's x3. */
.Lmemcpy:                              // == 401e4384
    cbz  x2, .Lmcpy_done              // 401e4384
.Lmcpy_loop:                           // == 401e4388
    ldrb w3, [x1], #1                 // 401e4388
    strb w3, [x0], #1                 // 401e438c
    subs x2, x2, #1                   // 401e4390
    cbnz x2, .Lmcpy_loop              // 401e4394
.Lmcpy_done:                           // == 401e4398
    ret                               // 401e4398
