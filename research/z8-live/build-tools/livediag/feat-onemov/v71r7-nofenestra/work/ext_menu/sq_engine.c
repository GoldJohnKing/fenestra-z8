/* SPDX-License-Identifier: MIT
 * Nikon Z8 C 4.09 Zero-Fenestra Pure-EL1 Slow & Quick Motion (S&Q) Engine.
 *
 * Linked strictly in .ext_menu (0x401B0000..0x401E2000).
 * ZERO writable .data/.bss globals, strict scalar (-mgeneral-regs-only),
 * 0 FP/NEON, 0 Q-spills, 0 Split LL/SC.
 *
 * Compiles cleanly both for bare-metal AArch64 EL1 and for host ASan+UBSan
 * unit tests (-DV71R7_HOST_TEST).
 */
#include "sq_engine.h"
#include "ext_menu.h"
#include "sq_icon_assets.h"
#include <string.h>

/* ============================================================================
 * 1. Pure Mode Tables & Dual-Slot CRC32 Config Codec (Host-Tested)
 * ============================================================================ */
int z8_sq_mode_is_slow(uint32_t mode) {
    return (mode >= Z8_SQ_MODE_SLOW_24P && mode <= Z8_SQ_MODE_SLOW_60P);
}

int z8_sq_mode_is_fast(uint32_t mode) {
    return (mode >= Z8_SQ_MODE_FAST_2X && mode <= Z8_SQ_MODE_FAST_30X);
}

uint32_t z8_sq_mode_stride(uint32_t mode) {
    switch (mode) {
    case Z8_SQ_MODE_FAST_2X:  return 2u;
    case Z8_SQ_MODE_FAST_4X:  return 4u;
    case Z8_SQ_MODE_FAST_8X:  return 8u;
    case Z8_SQ_MODE_FAST_12X: return 12u;
    case Z8_SQ_MODE_FAST_24X: return 24u;
    case Z8_SQ_MODE_FAST_30X: return 30u;
    default:                  return 1u;
    }
}

int z8_sq_mode_target_fps(uint32_t mode, uint32_t *num_out, uint32_t *den_out) {
    uint32_t num = 0u, den = 0u;
    switch (mode) {
    case Z8_SQ_MODE_SLOW_24P: num = 24000u; den = 1001u; break;
    case Z8_SQ_MODE_SLOW_25P: num = 25000u; den = 1000u; break;
    case Z8_SQ_MODE_SLOW_30P: num = 30000u; den = 1001u; break;
    case Z8_SQ_MODE_SLOW_50P: num = 50000u; den = 1000u; break;
    case Z8_SQ_MODE_SLOW_60P: num = 60000u; den = 1001u; break;
    default: return 0;
    }
    if (num_out) *num_out = num;
    if (den_out) *den_out = den;
    return 1;
}

static uint32_t sq_cfg_crc(const ExtSqCfg *c) {
    uint8_t raw[EXT_SQ_CFG_BYTES];
    memcpy(raw, c, sizeof(raw));
    raw[12] = raw[13] = raw[14] = raw[15] = 0u;
    return ext_crc32_ieee(raw, EXT_SQ_CFG_BYTES);
}

void ext_sq_cfg_default(ExtSqCfg *c) {
    memset(c, 0, sizeof(*c));
    c->mode    = (uint8_t)Z8_SQ_MODE_OFF;
    c->mute_on = 1u;
    c->hotkey  = (uint8_t)Z8_SQ_HKEY_FN2;
    ext_sq_cfg_finalize(c, 0u);
}

void ext_sq_cfg_finalize(ExtSqCfg *c, uint32_t seq) {
    c->magic   = EXT_SQ_CFG_MAGIC;
    c->version = EXT_SQ_CFG_VERSION;
    c->bytes   = EXT_SQ_CFG_BYTES;
    c->seq     = seq;
    if (c->mode >= Z8_SQ_MODE_COUNT) c->mode = (uint8_t)Z8_SQ_MODE_OFF;
    c->mute_on = c->mute_on ? 1u : 0u;
    if (c->hotkey >= Z8_SQ_HKEY_COUNT) c->hotkey = (uint8_t)Z8_SQ_HKEY_FN2;
    memset(c->reserved, 0, sizeof(c->reserved));
    c->crc32 = 0u;
    c->crc32 = sq_cfg_crc(c);
}

int ext_sq_cfg_valid(const ExtSqCfg *c) {
    if (!c) return 0;
    if (c->magic != EXT_SQ_CFG_MAGIC || c->version != EXT_SQ_CFG_VERSION ||
        c->bytes != EXT_SQ_CFG_BYTES)
        return 0;
    if (c->mode >= Z8_SQ_MODE_COUNT || c->mute_on > 1u || c->hotkey >= Z8_SQ_HKEY_COUNT)
        return 0;
    for (uint32_t i = 0u; i < sizeof(c->reserved); ++i)
        if (c->reserved[i] != 0u) return 0;
    return c->crc32 == sq_cfg_crc(c);
}

/* ============================================================================
 * 2. Runtime State Control (Fixed DRAM 0xA1171B800, Lock-Free Atomic)
 * ============================================================================ */
static void sq_ensure_init(volatile Z8SqRuntimeState *st) {
    if (__atomic_load_n(&st->magic, __ATOMIC_ACQUIRE) != EXT_SQ_CFG_MAGIC) {
        for (uint32_t i = 0u; i < sizeof(Z8SqRuntimeState) / 4u; ++i)
            ((volatile uint32_t *)st)[i] = 0u;
        st->mute_on = 1u;
        st->hotkey = Z8_SQ_HKEY_FN2;
        st->active_stride = 1u;
        __atomic_store_n(&st->magic, EXT_SQ_CFG_MAGIC, __ATOMIC_RELEASE);
    }
}

void z8_sq_runtime_apply(uint32_t mode, uint32_t mute_on, uint32_t hotkey) {
    volatile Z8SqRuntimeState *st = z8_sq_state();
    sq_ensure_init(st);
    if (mode >= Z8_SQ_MODE_COUNT) mode = Z8_SQ_MODE_OFF;
    if (hotkey >= Z8_SQ_HKEY_COUNT) hotkey = Z8_SQ_HKEY_FN2;
    __atomic_store_n(&st->mode, mode, __ATOMIC_RELEASE);
    __atomic_store_n(&st->mute_on, mute_on ? 1u : 0u, __ATOMIC_RELEASE);
    __atomic_store_n(&st->hotkey, hotkey, __ATOMIC_RELEASE);
    /* Reset active_stride to 1 whenever turned OFF so stray flush never pads. */
    if (mode == Z8_SQ_MODE_OFF) {
        __atomic_store_n(&st->active_mode, Z8_SQ_MODE_OFF, __ATOMIC_RELEASE);
        __atomic_store_n(&st->active_stride, 1u, __ATOMIC_RELEASE);
    }
}

void z8_sq_runtime_reset_dormant(void) {
    volatile Z8SqRuntimeState *st = z8_sq_state();
    for (uint32_t i = 0u; i < sizeof(Z8SqRuntimeState) / 4u; ++i)
        ((volatile uint32_t *)st)[i] = 0u;
    __atomic_store_n(&st->active_stride, 1u, __ATOMIC_RELEASE);
}

/* ============================================================================
 * 3. Video-Mode OSD Status & 110x44 RGBA8 Badge Compositor
 * ============================================================================ */
uint32_t z8_sq_osd_status(void) {
    if (!z8_nf_mod_enabled(Z8_NF_MOD_SQ)) return 0u;
    const volatile Z8SqRuntimeState *st = z8_sq_state();
    if (__atomic_load_n(&st->magic, __ATOMIC_ACQUIRE) != EXT_SQ_CFG_MAGIC) return 0u;
    uint32_t mode = __atomic_load_n(&st->mode, __ATOMIC_ACQUIRE);
    if (mode == Z8_SQ_MODE_OFF || mode >= Z8_SQ_MODE_COUNT) return 0u;
    return Z8_SQ_OSD_FLAG | mode;
}

void z8_sq_osd_compose_rgba(uint32_t sq_status, uint8_t *rgba_out) {
    if (!rgba_out) return;
    uint32_t mode = sq_status & 0xFFu;
    if (mode < 1u || mode > SQ_ICON_PILLS) {
        memset(rgba_out, 0, SQ_ICON_W * SQ_ICON_H * 4u);
        return;
    }
    uint32_t pill_idx = mode - 1u;
    int is_slow = z8_sq_mode_is_slow(mode);
    const uint8_t *hdr_src = is_slow ? k_sq_icon_hdr_slow : k_sq_icon_hdr_fast;
    const uint8_t *pill_src = k_sq_icon_pills[pill_idx];
    uint32_t hr = is_slow ? SQ_ICON_GOLD_R : SQ_ICON_CYAN_R;
    uint32_t hg = is_slow ? SQ_ICON_GOLD_G : SQ_ICON_CYAN_G;
    uint32_t hb = is_slow ? SQ_ICON_GOLD_B : SQ_ICON_CYAN_B;

    /* Straight RGBA8 layout matching OpenVG VG_sABGR_8888 (format 193) on LE AArch64 */
    for (uint32_t y = 0u; y < SQ_ICON_H; ++y) {
        uint8_t *row_out = rgba_out + y * (SQ_ICON_W * 4u);
        const uint8_t *lrow = k_sq_icon_left + y * SQ_ICON_W_LEFT;
        for (uint32_t x = 0u; x < SQ_ICON_W_LEFT; ++x) {
            uint32_t v = lrow[x];
            uint8_t c = (uint8_t)((v >> 4u) * 17u);
            uint8_t a = (uint8_t)((v & 15u) * 17u);
            uint8_t *p = row_out + x * 4u;
            p[0] = c; p[1] = c; p[2] = c; p[3] = a;
        }
        if (y < SQ_ICON_H_HDR) {
            const uint8_t *hrow = hdr_src + y * SQ_ICON_W_RIGHT;
            for (uint32_t x = 0u; x < SQ_ICON_W_RIGHT; ++x) {
                uint32_t v = hrow[x];
                uint32_t t4 = v >> 4u;
                uint8_t a = (uint8_t)((v & 15u) * 17u);
                uint8_t *p = row_out + (SQ_ICON_W_LEFT + x) * 4u;
                p[0] = (uint8_t)((hr * t4 + 7u) / 15u);
                p[1] = (uint8_t)((hg * t4 + 7u) / 15u);
                p[2] = (uint8_t)((hb * t4 + 7u) / 15u);
                p[3] = a;
            }
        } else {
            const uint8_t *prow = pill_src + (y - SQ_ICON_H_HDR) * SQ_ICON_W_RIGHT;
            for (uint32_t x = 0u; x < SQ_ICON_W_RIGHT; ++x) {
                uint32_t v = prow[x];
                uint8_t c = (uint8_t)((v >> 4u) * 17u);
                uint8_t a = (uint8_t)((v & 15u) * 17u);
                uint8_t *p = row_out + (SQ_ICON_W_LEFT + x) * 4u;
                p[0] = c; p[1] = c; p[2] = c; p[3] = a;
            }
        }
    }
}

/* ============================================================================
 * 4. Bare-Metal & Host-Testable Recording / Hotkey Hook Handlers
 * ============================================================================ */
#ifdef V71R7_HOST_TEST
extern uint32_t z8_sq_host_movie_mode;
extern uint32_t z8_sq_host_liveview_ok;
extern uint32_t z8_sq_host_rec_state;
static inline int sq_is_movie_mode(void) { return z8_sq_host_movie_mode != 0u; }
static inline int sq_in_video_liveview_standby(void) {
    return z8_sq_host_movie_mode != 0u && z8_sq_host_liveview_ok != 0u &&
           z8_sq_host_rec_state == 0u;
}
#else
static inline int sq_is_movie_mode(void) {
    return *(const volatile uint32_t *)(uintptr_t)UINT64_C(0xA03BD062C) != 0u;
}
static inline int sq_in_video_liveview_standby(void) {
    if (!sq_is_movie_mode()) return 0;
    uintptr_t v = *(const volatile uintptr_t *)(uintptr_t)UINT64_C(0xA032280C8);
    if (v < UINT64_C(0xA00000000) || v > UINT64_C(0xA40000000) - 0x100u || (v & 7u)) return 0;
    uint32_t vid = *(const volatile uint32_t *)(v + 0x54u) & 0xFFFFu;
    uint32_t vst = *(const volatile uint32_t *)(v + 0xD0u);
    if (vid != 0x3u || vst != 1u) return 0;
    /* Do not switch S&Q presets while recording/flushing (0xA031B6038 != 0) */
    uint32_t rec = *(const volatile uint32_t *)(uintptr_t)UINT64_C(0xA031B6038);
    if (rec != 0u) return 0;
    return 1;
}
#endif

static inline uint32_t rd_le32(const uint8_t *p) {
    uint32_t v;
    memcpy(&v, p, sizeof(v));
    return v;
}

static inline uint16_t rd_le16(const uint8_t *p) {
    uint16_t v;
    memcpy(&v, p, sizeof(v));
    return v;
}

static inline void wr_le32(uint8_t *p, uint32_t v) {
    memcpy(p, &v, sizeof(v));
}

static uint32_t sq_active_cfg_mode(void) {
    if (!z8_nf_mod_enabled(Z8_NF_MOD_SQ)) return Z8_SQ_MODE_OFF;
    if (!sq_is_movie_mode()) return Z8_SQ_MODE_OFF;
    const volatile Z8SqRuntimeState *st = z8_sq_state();
    if (__atomic_load_n(&st->magic, __ATOMIC_ACQUIRE) != EXT_SQ_CFG_MAGIC) return Z8_SQ_MODE_OFF;
    uint32_t m = __atomic_load_n(&st->mode, __ATOMIC_ACQUIRE);
    return (m < Z8_SQ_MODE_COUNT) ? m : Z8_SQ_MODE_OFF;
}

/* Hook 1 (0x40D09094): Muxer Open FPS Override & Session Latch */
void sq_on_muxer_open(uint8_t *mux_param, const uint8_t *enc_row, const uint8_t *mov_cfg) {
    (void)mov_cfg;
    volatile Z8SqRuntimeState *st = z8_sq_state();
    if (__atomic_load_n(&st->magic, __ATOMIC_ACQUIRE) != EXT_SQ_CFG_MAGIC) return;

    uint32_t mode = sq_active_cfg_mode();
    if (mode == Z8_SQ_MODE_OFF) {
        __atomic_store_n(&st->active_mode, Z8_SQ_MODE_OFF, __ATOMIC_RELEASE);
        __atomic_store_n(&st->active_stride, 1u, __ATOMIC_RELEASE);
        return;
    }

    uint32_t cap_den = mux_param ? rd_le32(mux_param + 0x28u) : 0u;
    uint32_t cap_num = mux_param ? rd_le32(mux_param + 0x2Cu) : 0u;
    uint32_t out_num = cap_num;
    uint32_t out_den = cap_den;
    uint32_t stride = 1u;

    if (enc_row) {
        st->last_codec = (uint32_t)enc_row[0];
        st->last_w     = (uint32_t)rd_le16(enc_row + 6u);
        st->last_h     = (uint32_t)rd_le16(enc_row + 8u);
        if (!cap_num) cap_num = rd_le32(enc_row + 0x0Cu);
        if (!cap_den) cap_den = rd_le32(enc_row + 0x10u);
    }

    if (z8_sq_mode_is_slow(mode)) {
        if (z8_sq_mode_target_fps(mode, &out_num, &out_den) && mux_param) {
            wr_le32(mux_param + 0x28u, out_den);
            wr_le32(mux_param + 0x2Cu, out_num);
        }
        stride = 1u;
    } else if (z8_sq_mode_is_fast(mode)) {
        stride = z8_sq_mode_stride(mode);
        out_num = cap_num;
        out_den = cap_den;
    }

    st->last_cap_num = cap_num;
    st->last_cap_den = cap_den;
    st->last_out_num = out_num;
    st->last_out_den = out_den;
    __atomic_store_n(&st->isp_seen, 0u, __ATOMIC_RELAXED);
    __atomic_store_n(&st->isp_kept, 0u, __ATOMIC_RELAXED);
    __atomic_store_n(&st->isp_dropped, 0u, __ATOMIC_RELAXED);
    __atomic_store_n(&st->active_mode, mode, __ATOMIC_RELEASE);
    __atomic_store_n(&st->active_stride, stride, __ATOMIC_RELEASE);
    __atomic_fetch_add(&st->sessions, 1u, __ATOMIC_RELAXED);
}

/* Hook 2 (0x402F6FF8): Wave5 Bitstream SPS VUI FPS Override (Overcrank) */
void sq_on_vui_setup(uint8_t *w5_param, const uint8_t *enc_row) {
    if (!w5_param) return;
    uint32_t mode = sq_active_cfg_mode();
    if (!z8_sq_mode_is_slow(mode)) return;

    uint32_t out_num = 0u, out_den = 0u;
    if (!z8_sq_mode_target_fps(mode, &out_num, &out_den)) return;

    /* Preserve stock H.264 (2*fps_num) vs H.265 (1*fps_num) time_scale convention */
    uint32_t scale_shift = 0u;
    if (enc_row) {
        uint32_t stock_num = rd_le32(enc_row + 0x0Cu);
        uint32_t stock_ts  = rd_le32(w5_param + 0xB4u);
        if (stock_num != 0u && stock_ts == (stock_num << 1u)) scale_shift = 1u;
    }
    wr_le32(w5_param + 0xB0u, out_den);
    wr_le32(w5_param + 0xB4u, out_num << scale_shift);
    __atomic_fetch_add(&z8_sq_state()->vui_patched, 1u, __ATOMIC_RELAXED);
}

/* Hook 3 (0x407269BC): Master Audio Format Auto-Mute ([sp+0xC8] -> mov_cfg[+0xC0])
 *   orig_audio_fmt: 0=OFF, 1=LPCM16, 2=LPCM24, 3/4=AAC.
 *   Returning 0 disables LPCM/AAC capture, mux_open audio track, AND writer [x21+0x8B]. */
uint32_t sq_on_audio_mute(uint32_t orig_audio_fmt) {
    if (orig_audio_fmt == 0u) return 0u;
    uint32_t mode = sq_active_cfg_mode();
    if (mode == Z8_SQ_MODE_OFF) return orig_audio_fmt;
    volatile Z8SqRuntimeState *st = z8_sq_state();
    if (!__atomic_load_n(&st->mute_on, __ATOMIC_ACQUIRE)) return orig_audio_fmt;
    __atomic_fetch_add(&st->audio_muted, 1u, __ATOMIC_RELAXED);
    return 0u;
}

/* Hook 4 (0x40D08514): ISP -> Wave5 Queue-0 Frame Decimation Gate (Undercrank)
 * Returns 1 to KEEP frame (forward to queue 0 + [x27+8]++), 0 to DROP cleanly. */
uint32_t sq_on_isp_frame(void) {
    if (!z8_nf_mod_enabled(Z8_NF_MOD_SQ) || !sq_is_movie_mode()) return 1u;
    volatile Z8SqRuntimeState *st = z8_sq_state();
    if (__atomic_load_n(&st->magic, __ATOMIC_ACQUIRE) != EXT_SQ_CFG_MAGIC) return 1u;
    uint32_t stride = __atomic_load_n(&st->active_stride, __ATOMIC_ACQUIRE);
    if (stride < 2u) return 1u;

    uint32_t idx = __atomic_fetch_add(&st->isp_seen, 1u, __ATOMIC_RELAXED);
    if ((idx % stride) == 0u) {
        __atomic_fetch_add(&st->isp_kept, 1u, __ATOMIC_RELAXED);
        return 1u;
    }
    __atomic_fetch_add(&st->isp_dropped, 1u, __ATOMIC_RELAXED);
    return 0u;
}

/* Hook 5 (0x402F66F4): Wave5 4-Frame Batch Flush Clean Tail-Pad (Undercrank)
 * Returns 1 to silently repeat last valid frame without 0x400 error flag. */
uint32_t sq_on_w5_tail_pad(void) {
    if (!z8_nf_mod_enabled(Z8_NF_MOD_SQ) || !sq_is_movie_mode()) return 0u;
    volatile Z8SqRuntimeState *st = z8_sq_state();
    if (__atomic_load_n(&st->magic, __ATOMIC_ACQUIRE) != EXT_SQ_CFG_MAGIC) return 0u;
    if (__atomic_load_n(&st->active_stride, __ATOMIC_ACQUIRE) < 2u) return 0u;
    __atomic_fetch_add(&st->w5_padded, 1u, __ATOMIC_RELAXED);
    return 1u;
}

/* Hook 6 (0x41020F80): Physical Video-Mode Hotkey Preset Cycler
 *   raw_body:      124-byte MCU key report (Fn1=+0x3B, Fn2=+0x1C, DISP=+0x53)
 *   decoded_words: word[0] has Fn1=0x4000, Fn2=0x2000; word[2] has DISP=0x00100000 */
void sq_on_key_decode(const uint8_t *raw_body, uint32_t *decoded_words) {
    if (!raw_body || !decoded_words) return;
    if (!z8_nf_mod_enabled(Z8_NF_MOD_SQ)) return;
    volatile Z8SqRuntimeState *st = z8_sq_state();
    if (__atomic_load_n(&st->magic, __ATOMIC_ACQUIRE) != EXT_SQ_CFG_MAGIC) return;

    uint32_t hk = __atomic_load_n(&st->hotkey, __ATOMIC_ACQUIRE);
    if (hk == Z8_SQ_HKEY_OFF || hk >= Z8_SQ_HKEY_COUNT) {
        st->hotkey_prev = 0u;
        st->hotkey_latch = 0u;
        return;
    }

    uint32_t pressed = 0u;
    uint32_t word_idx = 0u;
    uint32_t mask = 0u;
    if (hk == Z8_SQ_HKEY_FN2) {
        pressed = (raw_body[0x1Cu] != 0u) ? 1u : 0u;
        word_idx = 0u;
        mask = UINT32_C(0x00002000);
    } else if (hk == Z8_SQ_HKEY_FN1) {
        pressed = (raw_body[0x3Bu] != 0u) ? 1u : 0u;
        word_idx = 0u;
        mask = UINT32_C(0x00004000);
    } else {
        pressed = (raw_body[0x53u] != 0u) ? 1u : 0u;
        word_idx = 2u;
        mask = UINT32_C(0x00100000);
    }

    uint32_t prev = st->hotkey_prev;
    st->hotkey_prev = pressed;

    if (!pressed) {
        st->hotkey_latch = 0u;
        return;
    }

    if (!prev && sq_in_video_liveview_standby()) {
        uint32_t cur = __atomic_load_n(&st->mode, __ATOMIC_ACQUIRE);
        uint32_t nxt = (cur + 1u) % Z8_SQ_MODE_COUNT;
        __atomic_store_n(&st->mode, nxt, __ATOMIC_RELEASE);
        if (nxt == Z8_SQ_MODE_OFF) {
            __atomic_store_n(&st->active_mode, Z8_SQ_MODE_OFF, __ATOMIC_RELEASE);
            __atomic_store_n(&st->active_stride, 1u, __ATOMIC_RELEASE);
        }
        __atomic_fetch_add(&st->hotkey_cycles, 1u, __ATOMIC_RELAXED);
        __atomic_fetch_or(&z8_nf_ctrl()->save_dirty_mask, Z8_NF_SAVE_SQ, __ATOMIC_RELEASE);
        st->hotkey_latch = 1u;
    }

    if (st->hotkey_latch) {
        decoded_words[word_idx] &= ~mask;
    }
}
