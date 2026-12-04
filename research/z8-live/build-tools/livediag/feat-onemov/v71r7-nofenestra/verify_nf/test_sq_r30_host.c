/* SPDX-License-Identifier: MIT
 * Host ASan + UBSan verification for Nikon Z8 C 4.15 (r30) S&Q Engine:
 *   - Pipeline A (H.264 / H.265) muxer open + Wave5 DUAL VPS (+0xB0/+0xB4) & SPS VUI (+0x1F0/+0x1F4)
 *   - Pipeline B (Apple ProRes 422 HQ / ProRes RAW HQ / N-RAW) muxer open, audio mute & All-I ISP decimation
 *   - Dual-stream Mode 3 (N-RAW / ProRes RAW + H.264 Proxy MP4) independent isp_seen vs isp_seen_b lockstep
 *   - Nikon NCTG Tag 0x0016 playback FPS override (matching factory slow-motion)
 *   - Safe Bypass / OFF / Photo-mode strict isolation
 */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "sq_engine.h"
#include "ext_menu.h"

Z8NfControlState z8_nf_host_ctrl;
Z8SqRuntimeState z8_sq_host_state;
uint32_t z8_sq_host_movie_mode = 1u;
uint32_t z8_sq_host_liveview_ok = 1u;
uint32_t z8_sq_host_rec_state = 0u;
uint32_t z8_sq_host_native_orient = 0u;
uint32_t z8_sq_host_portrait_gate = 0u;
uint32_t z8_sq_host_imenu_open = 0u;
uint32_t z8_sq_host_imenu_mode_id = 0u;
uint32_t z8_sq_host_imenu_slot = 0u;

static uint32_t rd32(const uint8_t *p) {
    uint32_t v;
    memcpy(&v, p, 4u);
    return v;
}
static void wr32(uint8_t *p, uint32_t v) { memcpy(p, &v, 4u); }
static void wr16(uint8_t *p, uint16_t v) { memcpy(p, &v, 2u); }

static void reset_env(uint32_t mode, uint32_t mute_on) {
    memset(&z8_nf_host_ctrl, 0, sizeof(z8_nf_host_ctrl));
    memset(&z8_sq_host_state, 0, sizeof(z8_sq_host_state));
    z8_nf_host_ctrl.magic = Z8_NF_CTRL_MAGIC;
    z8_nf_host_ctrl.boot_phase = Z8_NF_BOOT_ACTIVE;
    z8_nf_host_ctrl.safe_bypass = 0u;
    z8_nf_host_ctrl.enabled_mask = Z8_NF_MOD_ALL;
    z8_sq_host_movie_mode = 1u;
    z8_sq_host_rec_state = 0u;
    z8_sq_host_native_orient = 0u;
    z8_sq_runtime_apply(mode, mute_on, Z8_SQ_HKEY_FN2, 1u);
}

static void test_pipe_a_vui_dual_vps_sps(void) {
    /* Case 1: H.265 4K 120p -> SLOW_24P (both VPS +0xB0/+0xB4 and SPS VUI +0x1F0/+0x1F4 -> 1001 / 24000) */
    reset_env(Z8_SQ_MODE_SLOW_24P, 1u);
    uint8_t enc_row[36];
    memset(enc_row, 0, sizeof(enc_row));
    wr32(enc_row + 0x00u, 1u);       /* codec = 1 (H.265 HEVC) */
    wr16(enc_row + 0x06u, 3840u);
    wr16(enc_row + 0x08u, 2160u);
    wr32(enc_row + 0x0Cu, 120000u);
    wr32(enc_row + 0x10u, 1001u);

    uint8_t w5_param[0x220];
    memset(w5_param, 0, sizeof(w5_param));
    wr32(w5_param + 0x0Cu, 1001u);    /* RC den (must stay capture FPS!) */
    wr32(w5_param + 0x10u, 120000u);  /* RC num (must stay capture FPS!) */
    wr32(w5_param + 0xB0u, 1001u);    /* VPS den */
    wr32(w5_param + 0xB4u, 120000u);  /* VPS num (1x for HEVC) */
    wr32(w5_param + 0x1F0u, 1001u);   /* SPS VUI den */
    wr32(w5_param + 0x1F4u, 120000u); /* SPS VUI num (1x for HEVC) */

    sq_on_vui_setup(w5_param, enc_row);
    assert(rd32(w5_param + 0x0Cu) == 1001u && rd32(w5_param + 0x10u) == 120000u);
    assert(rd32(w5_param + 0xB0u) == 1001u && rd32(w5_param + 0xB4u) == 24000u);
    assert(rd32(w5_param + 0x1F0u) == 1001u && rd32(w5_param + 0x1F4u) == 24000u);
    assert(z8_sq_host_state.vui_patched == 1u);

    /* Case 2: H.264 1080p 60p -> SLOW_25P (both VPS and SPS VUI use 2*25000 = 50000!) */
    reset_env(Z8_SQ_MODE_SLOW_25P, 1u);
    wr32(enc_row + 0x00u, 0u);       /* codec = 0 (H.264 AVC) */
    wr32(enc_row + 0x0Cu, 60000u);
    wr32(enc_row + 0x10u, 1001u);
    wr32(w5_param + 0xB0u, 1001u);
    wr32(w5_param + 0xB4u, 120000u);
    wr32(w5_param + 0x1F0u, 1001u);
    wr32(w5_param + 0x1F4u, 120000u);

    sq_on_vui_setup(w5_param, enc_row);
    assert(rd32(w5_param + 0xB0u) == 1000u && rd32(w5_param + 0xB4u) == 50000u);
    assert(rd32(w5_param + 0x1F0u) == 1000u && rd32(w5_param + 0x1F4u) == 50000u);
    assert(z8_sq_host_state.vui_patched == 1u);

    /* Case 3: FAST mode must NOT alter VPS or SPS VUI */
    reset_env(Z8_SQ_MODE_FAST_8X, 1u);
    wr32(w5_param + 0xB0u, 1001u);
    wr32(w5_param + 0xB4u, 30000u);
    wr32(w5_param + 0x1F0u, 1001u);
    wr32(w5_param + 0x1F4u, 30000u);
    sq_on_vui_setup(w5_param, enc_row);
    assert(rd32(w5_param + 0xB4u) == 30000u && rd32(w5_param + 0x1F4u) == 30000u);
    assert(z8_sq_host_state.vui_patched == 0u);
    printf("[PASS] 1/6 Wave5 dual VPS (+0xB0/+0xB4) & SPS VUI (+0x1F0/+0x1F4) override (H.265 1x + H.264 2x + FAST skip)\n");
}

static void test_pipe_b_prores_nraw_slow(void) {
    /* Apple ProRes 422 HQ 4K 60p -> SLOW_24P */
    reset_env(Z8_SQ_MODE_SLOW_24P, 1u);
    z8_sq_host_native_orient = 2u; /* portrait right */

    uint8_t mux_b[0x80], cfg_b[0x90];
    memset(mux_b, 0, sizeof(mux_b));
    memset(cfg_b, 0, sizeof(cfg_b));
    wr32(mux_b + 0x10u, 3840u);
    wr32(mux_b + 0x14u, 2160u);
    wr32(mux_b + 0x18u, 1001u);  /* cap_den */
    wr32(mux_b + 0x1Cu, 60000u); /* cap_num */
    wr32(cfg_b + 0x6Cu, 0u);     /* 0 = ProRes 422 HQ */

    sq_on_muxer_open_b(mux_b, cfg_b);
    assert(rd32(mux_b + 0x18u) == 1001u);
    assert(rd32(mux_b + 0x1Cu) == 24000u);
    assert(z8_sq_host_state.sessions == 1u);
    assert(z8_sq_host_state.active_mode == Z8_SQ_MODE_SLOW_24P);
    assert(z8_sq_host_state.active_stride == 1u);
    assert(z8_sq_host_state.last_w == 3840u && z8_sq_host_state.last_h == 2160u);
    assert(z8_sq_host_state.last_cap_num == 60000u && z8_sq_host_state.last_cap_den == 1001u);
    assert(z8_sq_host_state.last_out_num == 24000u && z8_sq_host_state.last_out_den == 1001u);
    assert(z8_sq_host_state.last_codec == 0x10u);
    assert(z8_sq_host_state.rec_lock_active == 1u && z8_sq_host_state.rec_lock_pose == 2u);

    /* N-RAW 8.3K 60p -> SLOW_30P */
    reset_env(Z8_SQ_MODE_SLOW_30P, 1u);
    wr32(mux_b + 0x10u, 8256u);
    wr32(mux_b + 0x14u, 4644u);
    wr32(mux_b + 0x18u, 1001u);
    wr32(mux_b + 0x1Cu, 60000u);
    wr32(cfg_b + 0x6Cu, 2u); /* 2 = N-RAW */
    sq_on_muxer_open_b(mux_b, cfg_b);
    assert(rd32(mux_b + 0x18u) == 1001u && rd32(mux_b + 0x1Cu) == 30000u);
    assert(z8_sq_host_state.last_codec == 0x12u);

    /* OFF mode must leave mux_param_b FPS untouched while still latching REC orientation */
    reset_env(Z8_SQ_MODE_OFF, 1u);
    z8_sq_host_native_orient = 1u;
    wr32(mux_b + 0x18u, 1001u);
    wr32(mux_b + 0x1Cu, 60000u);
    sq_on_muxer_open_b(mux_b, cfg_b);
    assert(rd32(mux_b + 0x1Cu) == 60000u && z8_sq_host_state.sessions == 0u);
    assert(z8_sq_host_state.rec_lock_active == 1u && z8_sq_host_state.rec_lock_pose == 1u);
    printf("[PASS] 2/6 Pipeline B (ProRes 422 HQ / ProRes RAW / N-RAW) SLOW muxer override + REC orient latch\n");
}

static void test_pipe_b_audio_mute_ptr(void) {
    /* Active + mute_on=1 -> LPCM (2) muted to 0 */
    reset_env(Z8_SQ_MODE_SLOW_24P, 1u);
    uint32_t fmt = 2u;
    sq_on_audio_mute_ptr(&fmt);
    assert(fmt == 0u && z8_sq_host_state.audio_muted == 1u);

    /* Active + mute_on=0 -> LPCM (2) preserved */
    reset_env(Z8_SQ_MODE_SLOW_24P, 0u);
    fmt = 2u;
    sq_on_audio_mute_ptr(&fmt);
    assert(fmt == 2u && z8_sq_host_state.audio_muted == 0u);

    /* OFF + mute_on=1 -> LPCM (2) preserved */
    reset_env(Z8_SQ_MODE_OFF, 1u);
    fmt = 2u;
    sq_on_audio_mute_ptr(&fmt);
    assert(fmt == 2u && z8_sq_host_state.audio_muted == 0u);

    /* Already muted (0) -> stays 0 without incrementing audio_muted */
    reset_env(Z8_SQ_MODE_FAST_4X, 1u);
    fmt = 0u;
    sq_on_audio_mute_ptr(&fmt);
    assert(fmt == 0u && z8_sq_host_state.audio_muted == 0u);
    printf("[PASS] 3/6 Pipeline B audio auto-mute (sq_on_audio_mute_ptr)\n");
}

static void test_dual_stream_fast_decimation_lockstep(void) {
    /* Mode 3: N-RAW (Pipeline B) + H.264 Proxy MP4 (Pipeline A) simultaneously at FAST_4X */
    reset_env(Z8_SQ_MODE_FAST_4X, 1u);

    uint8_t mux_b[0x80], cfg_b[0x90], mux_a[0x80], enc_a[36];
    memset(mux_b, 0, sizeof(mux_b));
    memset(cfg_b, 0, sizeof(cfg_b));
    memset(mux_a, 0, sizeof(mux_a));
    memset(enc_a, 0, sizeof(enc_a));
    wr32(mux_b + 0x18u, 1001u); wr32(mux_b + 0x1Cu, 30000u);
    wr32(cfg_b + 0x6Cu, 2u);
    wr32(mux_a + 0x28u, 1001u); wr32(mux_a + 0x2Cu, 30000u);
    wr32(enc_a + 0x0Cu, 30000u); wr32(enc_a + 0x10u, 1001u);

    sq_on_muxer_open_b(mux_b, cfg_b);
    sq_on_muxer_open(mux_a, enc_a, NULL);
    assert(z8_sq_host_state.active_stride == 4u);
    assert(z8_sq_host_state.sessions == 2u);

    /* Interleave 120 ISP frames on BOTH Pipeline A and Pipeline B */
    uint32_t kept_a = 0u, kept_b = 0u;
    for (uint32_t i = 0u; i < 120u; ++i) {
        uint32_t ka = sq_on_isp_frame();
        uint32_t kb = sq_on_isp_frame_b();
        assert(ka == kb); /* exact frame-for-frame lockstep! */
        assert(ka == ((i % 4u) == 0u ? 1u : 0u));
        kept_a += ka;
        kept_b += kb;
    }
    assert(kept_a == 30u && kept_b == 30u);
    assert(z8_sq_host_state.isp_seen == 120u);
    assert(z8_sq_host_state.isp_seen_b == 120u);
    assert(z8_sq_host_state.isp_kept == 60u);
    assert(z8_sq_host_state.isp_dropped == 180u);
    printf("[PASS] 4/6 Dual-stream Mode 3 (N-RAW + Proxy MP4) FAST 4x lockstep decimation (isp_seen vs isp_seen_b)\n");
}

static void test_nctg_tag16_override(void) {
    /* SLOW_24P in Movie mode -> Tag 0x0016 updated to (24000, 1001) */
    reset_env(Z8_SQ_MODE_SLOW_24P, 1u);
    uint8_t pair[8];
    wr32(pair + 0u, 60000u);
    wr32(pair + 4u, 1001u);
    sq_on_nctg_fps(pair);
    assert(rd32(pair + 0u) == 24000u && rd32(pair + 4u) == 1001u);

    /* FAST_8X -> Tag 0x0016 stays at container fps (30000, 1001) */
    reset_env(Z8_SQ_MODE_FAST_8X, 1u);
    wr32(pair + 0u, 30000u);
    wr32(pair + 4u, 1001u);
    sq_on_nctg_fps(pair);
    assert(rd32(pair + 0u) == 30000u && rd32(pair + 4u) == 1001u);

    /* Photo mode -> Tag 0x0016 untouched */
    reset_env(Z8_SQ_MODE_SLOW_24P, 1u);
    z8_sq_host_movie_mode = 0u;
    wr32(pair + 0u, 60000u);
    wr32(pair + 4u, 1001u);
    sq_on_nctg_fps(pair);
    assert(rd32(pair + 0u) == 60000u && rd32(pair + 4u) == 1001u);
    printf("[PASS] 5/6 Nikon NCTG Tag 0x0016 playback FPS override + FAST/Photo isolation\n");
}

static void test_safe_bypass_isolation(void) {
    reset_env(Z8_SQ_MODE_SLOW_24P, 1u);
    z8_nf_host_ctrl.safe_bypass = 1u;

    uint8_t mux_b[0x80], w5[0x220], pair[8];
    memset(mux_b, 0, sizeof(mux_b));
    memset(w5, 0, sizeof(w5));
    wr32(mux_b + 0x18u, 1001u); wr32(mux_b + 0x1Cu, 60000u);
    wr32(w5 + 0xB0u, 1001u);    wr32(w5 + 0xB4u, 60000u);
    wr32(w5 + 0x1F0u, 1001u);   wr32(w5 + 0x1F4u, 60000u);
    wr32(pair + 0u, 60000u);    wr32(pair + 4u, 1001u);
    uint32_t fmt = 2u;

    sq_on_muxer_open_b(mux_b, NULL);
    sq_on_vui_setup(w5, NULL);
    sq_on_audio_mute_ptr(&fmt);
    sq_on_nctg_fps(pair);

    assert(rd32(mux_b + 0x1Cu) == 60000u);
    assert(rd32(w5 + 0xB4u) == 60000u && rd32(w5 + 0x1F4u) == 60000u);
    assert(fmt == 2u);
    assert(rd32(pair + 0u) == 60000u);
    assert(sq_on_isp_frame_b() == 1u);
    assert(z8_sq_host_state.sessions == 0u && z8_sq_host_state.vui_patched == 0u);
    printf("[PASS] 6/6 Safe Bypass strict dormant isolation across all Pipeline A/B/NCTG hooks\n");
}

int main(void) {
    assert(sizeof(Z8SqRuntimeState) == 144u);
    assert(offsetof(Z8SqRuntimeState, isp_seen_b) == 0x8Cu);
    test_pipe_a_vui_dual_vps_sps();
    test_pipe_b_prores_nraw_slow();
    test_pipe_b_audio_mute_ptr();
    test_dual_stream_fast_decimation_lockstep();
    test_nctg_tag16_override();
    test_safe_bypass_isolation();
    printf("ALL 6/6 HOST ASAN+UBSAN S&Q R30 TESTS PASSED!\n");
    return 0;
}
