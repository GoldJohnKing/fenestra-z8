/* SPDX-License-Identifier: MIT
 * Nikon Z8 C 4.09 Zero-Fenestra Slow & Quick Motion (S&Q) AArch64 ROM Hook Trampolines.
 *
 * Linked strictly inside .ext_menu (0x401B0000..0x401E2000).
 * ZERO FP/SIMD instructions, ZERO Q-spills, ZERO Split LL/SC, ZERO writable globals.
 *
 * 6 Stock-Exact Hook Sites (disjoint from all 37 Fenestra hooks and all Stage 0/1/2/3 hooks):
 *   1. 0x40D09094 (29bf40b9: ldr w9, [x25, #0xbc])  -> sq_muxer_fps_entry
 *   2. 0x402F6FF8 (6cb200b9: str w12, [x19, #0xb0]) -> sq_vui_fps_entry
 *   3. 0x407269BC (5f050071: cmp w10, #0x1)         -> sq_audio_mute_entry
 *   4. 0x40D08514 (79040034: cbz w25, 0x40d085a0)   -> sq_isp_gate_entry
 *   5. 0x402F66F4 (3d0740f9: ldr x29, [x25, #0x8])  -> sq_w5_tail_pad_entry
 *   6. 0x41020F80 (ab220029: stp w11, w8, [x21])    -> sq_key_hook_entry
 */
    .section .text.sq_hooks, "ax", %progbits
    .align 2

.macro SQ_SAVE_CALLER
    sub sp, sp, #176
    stp x0,  x1,  [sp, #0]
    stp x2,  x3,  [sp, #16]
    stp x4,  x5,  [sp, #32]
    stp x6,  x7,  [sp, #48]
    stp x8,  x9,  [sp, #64]
    stp x10, x11, [sp, #80]
    stp x12, x13, [sp, #96]
    stp x14, x15, [sp, #112]
    stp x16, x17, [sp, #128]
    stp x18, x29, [sp, #144]
    str x30,      [sp, #160]
.endm

.macro SQ_RESTORE_CALLER
    ldr x30,      [sp, #160]
    ldp x18, x29, [sp, #144]
    ldp x16, x17, [sp, #128]
    ldp x14, x15, [sp, #112]
    ldp x12, x13, [sp, #96]
    ldp x10, x11, [sp, #80]
    ldp x8,  x9,  [sp, #64]
    ldp x6,  x7,  [sp, #48]
    ldp x4,  x5,  [sp, #32]
    ldp x2,  x3,  [sp, #16]
    ldp x0,  x1,  [sp, #0]
    add sp, sp, #176
.endm

/* ============================================================================
 * Hook 1: 0x40D09094 (ldr w9, [x25, #0xbc]) — Muxer Open FPS & Session Init
 *   x21 = muxer open params ([+0x28]=fps_den, [+0x2C]=fps_num)
 *   x20 = encoder table row ([+0x00]=codec, [+0x06]=w, [+0x08]=h, [+0x0C]=num, [+0x10]=den)
 *   x25 = movie config ([+0xB4]=rate_mode)
 * ============================================================================ */
    .global sq_muxer_fps_entry
    .type sq_muxer_fps_entry, %function
sq_muxer_fps_entry:
    SQ_SAVE_CALLER
    mov x0, x21
    mov x1, x20
    mov x2, x25
    bl  sq_on_muxer_open
    SQ_RESTORE_CALLER
    ldr w9, [x25, #0xbc]
    b   sq_muxer_fps_resume

/* ============================================================================
 * Hook 2: 0x402F6FF8 (str w12, [x19, #0xb0]) — Wave5 SPS VUI Timing Override
 *   x19 = Wave5 open params ([+0xB0]=vui_num_units_in_tick, [+0xB4]=vui_time_scale)
 *   x20 = encoder table row ([+0x0C]=fps_num, [+0x10]=fps_den)
 *   w8, w9, w10, w11, w12, x2 are LIVE across 0x402F6FF8 -> preserved via SQ_SAVE_CALLER.
 * ============================================================================ */
    .global sq_vui_fps_entry
    .type sq_vui_fps_entry, %function
sq_vui_fps_entry:
    str w12, [x19, #0xb0]
    SQ_SAVE_CALLER
    mov x0, x19
    mov x1, x20
    bl  sq_on_vui_setup
    SQ_RESTORE_CALLER
    b   sq_vui_fps_resume

/* ============================================================================
 * Hook 3: 0x407269BC (cmp w10, #0x1) — Master Audio Format Auto-Mute
 *   w9 = validated audio format (0=OFF, 1=LPCM16, 2=LPCM24, 3/4=AAC) written
 *        at 0x407269D8 to [sp+0xc8] (-> mov_cfg[+0xc0]).
 *   Zeroing w9 disables LPCM/AAC capture, mux_open audio track, AND writer
 *   [0xa031b9328+0x8b] audio-queue gate cleanly. NZCV is dead on entry.
 * ============================================================================ */
    .global sq_audio_mute_entry
    .type sq_audio_mute_entry, %function
sq_audio_mute_entry:
    SQ_SAVE_CALLER
    mov w0, w9
    bl  sq_on_audio_mute
    str x0, [sp, #72]        /* replace saved x9 (zero-extended w0) leaving x8 intact */
    SQ_RESTORE_CALLER
    cmp w10, #0x1
    b   sq_audio_mute_resume

/* ============================================================================
 * Hook 4: 0x40D08514 (cbz w25, 0x40d085a0) — ISP->Wave5 Frame Decimation Gate
 *   Runs BEFORE queue-0 enqueue (0x40ca1ab4) AND BEFORE [x27+0x8]++ pushed counter!
 *   Keep -> resume 0x40D08518; Drop -> branch 0x40D085A0.
 * ============================================================================ */
    .global sq_isp_gate_entry
    .type sq_isp_gate_entry, %function
sq_isp_gate_entry:
    cbz w25, .Lsq_isp_drop
    SQ_SAVE_CALLER
    bl  sq_on_isp_frame
    cmp w0, #0
    SQ_RESTORE_CALLER        /* ldp/ldr/add do NOT modify NZCV flags */
    b.eq .Lsq_isp_drop
    b   sq_isp_keep_resume
.Lsq_isp_drop:
    b   sq_isp_drop_resume

/* ============================================================================
 * Hook 5: 0x402F66F4 (ldr x29, [x25, #0x8]) — Wave5 4-Frame Batch Flush Tail-Pad
 *   In active undercrank (stride >= 2), repeat last valid frame pointers cleanly
 *   and jump straight to 0x402F675C, bypassing error log & 0x400 error flag.
 * ============================================================================ */
    .global sq_w5_tail_pad_entry
    .type sq_w5_tail_pad_entry, %function
sq_w5_tail_pad_entry:
    SQ_SAVE_CALLER
    bl  sq_on_w5_tail_pad
    cmp w0, #0
    SQ_RESTORE_CALLER        /* restores original x29 & all caller regs; NZCV intact */
    b.ne .Lsq_w5_clean_pad
    ldr x29, [x25, #8]
    b   sq_w5_err_resume
.Lsq_w5_clean_pad:
    ldr x29, [x25, #8]
    ldr x19, [x25, #0x18]
    b   sq_w5_pad_resume

/* ============================================================================
 * Hook 6: 0x41020F80 (stp w11, w8, [x21]) — Video-Mode Physical Hotkey Intercept
 *   x20 = raw 124-byte MCU key body (Fn1=+0x3b, Fn2=+0x1c, DISP=+0x53)
 *   x21 = decoded key words ([+0x00]=w11, [+0x04]=w8, [+0x08]=word2)
 *   x9, w10 are LIVE across 0x41020F80 -> preserved via SQ_SAVE_CALLER.
 * ============================================================================ */
    .global sq_key_hook_entry
    .type sq_key_hook_entry, %function
sq_key_hook_entry:
    stp w11, w8, [x21]
    SQ_SAVE_CALLER
    mov x0, x20
    mov x1, x21
    bl  sq_on_key_decode
    SQ_RESTORE_CALLER
    b   sq_key_hook_resume
