/* SPDX-License-Identifier: MIT
 * Nikon Z8 C 4.09 Zero-Fenestra Pure-EL1 Slow & Quick Motion (S&Q) Engine.
 *
 * Unified Overcrank (Slow Motion) + Undercrank (Fast Motion) architecture:
 *   - Overcrank (Modes 1..5): overrides muxer fps_den/fps_num + Wave5 SPS VUI
 *     timing so any camera capture rate (4K 120/100/60/50/30/25p, 8K 60/50/30p,
 *     1080p 120/60p, H.265/H.264/ProRes) writes directly at 24p/25p/30p/50p/60p
 *     in-camera slow motion with zero post-retiming and optional auto-mute.
 *   - Undercrank (Modes 6..11): decimates ISP->Wave5 frames at 1/N (2x..30x)
 *     BEFORE queue-0 enqueue and pushed-frame counter increment (0x40D08514),
 *     paired with clean 4-frame batch flush tail-padding (0x402F66F4) so stop
 *     finalization never hangs or raises error 0x400.
 *   - Physical Video-Mode Hotkey (Fn2 / Fn1 / DISP / Off) cycles S&Q presets
 *     live in Video LiveView standby without entering menus.
 *   - Sony S&Q x Nikon Z8 native 110x44 RGBA8 OSD badge rendered over LCD+EVF
 *     through live_ui.c's proven OpenVG surface.
 *
 * STRICT INVARIANTS:
 *   - Linked in .ext_menu (0x401B0000..0x401E2000).
 *   - ZERO writable .data/.bss globals (state at boot-cleared 0xA1171B800).
 *   - Strict scalar (-mgeneral-regs-only, 0 FP/NEON, 0 Q-spills, 0 Split LL/SC).
 */
#ifndef Z8_SQ_ENGINE_H
#define Z8_SQ_ENGINE_H

#include <stddef.h>
#include <stdint.h>

#include "../include/z8_nf_shared.h"

#define EXT_SQ_CFG_MAGIC        UINT32_C(0x3151535A) /* 'ZSQ1' */
#define EXT_SQ_CFG_VERSION      1u
#define EXT_SQ_CFG_BYTES        32u

#define Z8_SQ_OSD_FLAG          UINT32_C(0x80000000)

enum Z8SqMode {
    Z8_SQ_MODE_OFF      = 0u,
    Z8_SQ_MODE_SLOW_24P = 1u,  /* -> 23.976 fps (24000/1001) */
    Z8_SQ_MODE_SLOW_25P = 2u,  /* -> 25.000 fps (25000/1000) */
    Z8_SQ_MODE_SLOW_30P = 3u,  /* -> 29.970 fps (30000/1001) */
    Z8_SQ_MODE_SLOW_50P = 4u,  /* -> 50.000 fps (50000/1000) */
    Z8_SQ_MODE_SLOW_60P = 5u,  /* -> 59.940 fps (60000/1001) */
    Z8_SQ_MODE_FAST_2X  = 6u,  /* 2x  (keep 1 of 2 ISP frames) */
    Z8_SQ_MODE_FAST_4X  = 7u,  /* 4x  (keep 1 of 4 ISP frames) */
    Z8_SQ_MODE_FAST_8X  = 8u,  /* 8x  (keep 1 of 8 ISP frames) */
    Z8_SQ_MODE_FAST_12X = 9u,  /* 12x (keep 1 of 12 ISP frames) */
    Z8_SQ_MODE_FAST_24X = 10u, /* 24x (keep 1 of 24 ISP frames) */
    Z8_SQ_MODE_FAST_30X = 11u, /* 30x (keep 1 of 30 ISP frames) */
    Z8_SQ_MODE_COUNT    = 12u
};

enum Z8SqHotkey {
    Z8_SQ_HKEY_OFF   = 0u,
    Z8_SQ_HKEY_FN2   = 1u, /* Default: Fn2 */
    Z8_SQ_HKEY_FN1   = 2u,
    Z8_SQ_HKEY_DISP  = 3u,
    Z8_SQ_HKEY_COUNT = 4u
};

/* 32-byte dual-slot CRC32 persisted config (FENESTRA\SQ0.CFG / SQ1.CFG) */
typedef struct {
    uint32_t magic;
    uint16_t version;
    uint16_t bytes;
    uint32_t seq;
    uint32_t crc32;
    uint8_t  mode;
    uint8_t  mute_on;
    uint8_t  hotkey;
    uint8_t  reserved[13];
} ExtSqCfg;
_Static_assert(sizeof(ExtSqCfg) == EXT_SQ_CFG_BYTES, "ExtSqCfg must be 32 B");

/* 128-byte fixed boot-cleared EL1 runtime + telemetry block at 0xA1171B800 */
typedef struct {
    uint32_t magic;          /* +0x00: EXT_SQ_CFG_MAGIC ('ZSQ1') */
    uint32_t mode;           /* +0x04: Z8_SQ_MODE_* */
    uint32_t mute_on;        /* +0x08: 0 or 1 */
    uint32_t hotkey;         /* +0x0C: Z8_SQ_HKEY_* */
    uint32_t active_mode;    /* +0x10: latched mode for active/last rec session */
    uint32_t active_stride;  /* +0x14: latched ISP decimation stride (1 or 2..30) */
    uint32_t hotkey_prev;    /* +0x18: previous raw hotkey state */
    uint32_t hotkey_latch;   /* +0x1C: 1 while suppressing stock button until release */
    uint32_t sessions;       /* +0x20: S&Q recording sessions started */
    uint32_t vui_patched;    /* +0x24: Wave5 SPS VUI overrides applied */
    uint32_t audio_muted;    /* +0x28: audio-track mutes applied */
    uint32_t isp_seen;       /* +0x2C: ISP frames seen in current/last session */
    uint32_t isp_kept;       /* +0x30: ISP frames kept & sent to Wave5 */
    uint32_t isp_dropped;    /* +0x34: ISP frames dropped by undercrank gate */
    uint32_t w5_padded;      /* +0x38: clean 4-frame tail pads on stop */
    uint32_t hotkey_cycles;  /* +0x3C: hotkey preset switches performed */
    uint32_t last_cap_num;   /* +0x40: last session capture fps_num */
    uint32_t last_cap_den;   /* +0x44: last session capture fps_den */
    uint32_t last_out_num;   /* +0x48: last session output fps_num */
    uint32_t last_out_den;   /* +0x4C: last session output fps_den */
    uint32_t last_w;         /* +0x50: last session video width */
    uint32_t last_h;         /* +0x54: last session video height */
    uint32_t last_codec;     /* +0x58: last session codec id */
    uint32_t reserved[9];    /* +0x5C..+0x7F */
} Z8SqRuntimeState;
_Static_assert(sizeof(Z8SqRuntimeState) == 128u, "Z8SqRuntimeState must be 128 B");

#ifdef V71R7_HOST_TEST
extern Z8SqRuntimeState z8_sq_host_state;
static inline volatile Z8SqRuntimeState *z8_sq_state(void) {
    return &z8_sq_host_state;
}
#else
static inline volatile Z8SqRuntimeState *z8_sq_state(void) {
    return (volatile Z8SqRuntimeState *)(uintptr_t)Z8_NF_SQ_STATE_VA;
}
#endif

/* Pure config codec & math helpers (also host ASan/UBSan unit-tested!) */
void     ext_sq_cfg_default(ExtSqCfg *c);
void     ext_sq_cfg_finalize(ExtSqCfg *c, uint32_t seq);
int      ext_sq_cfg_valid(const ExtSqCfg *c);
int      z8_sq_mode_is_slow(uint32_t mode);
int      z8_sq_mode_is_fast(uint32_t mode);
uint32_t z8_sq_mode_stride(uint32_t mode);
int      z8_sq_mode_target_fps(uint32_t mode, uint32_t *num_out, uint32_t *den_out);

/* Runtime state control (called from ext_cfg.c) */
void     z8_sq_runtime_apply(uint32_t mode, uint32_t mute_on, uint32_t hotkey);
void     z8_sq_runtime_reset_dormant(void);

/* Video-Mode OSD interface (called from live_ui.c) */
uint32_t z8_sq_osd_status(void);
void     z8_sq_osd_compose_rgba(uint32_t sq_status, uint8_t *rgba_out);

/* C hook handlers (invoked from sq_hooks.S) */
void     sq_on_muxer_open(uint8_t *mux_param, const uint8_t *enc_row, const uint8_t *mov_cfg);
void     sq_on_vui_setup(uint8_t *w5_param, const uint8_t *enc_row);
uint32_t sq_on_audio_mute(uint32_t orig_audio_fmt);
uint32_t sq_on_isp_frame(void);
uint32_t sq_on_w5_tail_pad(void);
void     sq_on_key_decode(const uint8_t *raw_body, uint32_t *decoded_words);

#endif /* Z8_SQ_ENGINE_H */
