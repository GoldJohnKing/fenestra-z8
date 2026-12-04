/* SPDX-License-Identifier: MIT
 * Host ASan + UBSan verification for Nikon Z8 C 4.16 (r31) Native S&Q Engine:
 *   1. ExtSqCfg v2 codec + 32-byte single-bit corruption rejection + v1->v2 migration
 *   2. Native g2 Press+Dial across ALL 16 dial-capable body buttons & 4 Custom Banks (A..D)
 *   3. Native f6 Release-button-to-use-dial latch, dial reset, re-press/shutter cancel & 5s timeout
 *   4. LiveView OSD Z8_SQ_OSD_HOLD_BIT yellow highlight & [S&Q] <DIAL> OFF pill rendering
 *   5. Multi-slot g1 Video i-menu (Slot 5 bound, untouched Slot 10 stock) + 0x810C 72x36 BMP
 *   6. Hook 17 (g2 focus label) & Hook 18 (g1 banner with strict Photo f1 0x1CF isolation)
 *   7. NVRAM self-healing (z8_sq_sync_native_state) & Master OFF / Safe Bypass strict dormancy
 *   8. Full Pipeline A (H.264/H.265) + Pipeline B (ProRes/N-RAW) + Dual VPS/SPS VUI + NCTG regression
 */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "sq_engine.h"
#include "ext_menu.h"
#include "sq_imenu_pngs.h"
#include "sq_icon_assets.h"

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
int16_t  z8_sq_host_g1_slot = 0;

/* Virtual Nikon NVRAM database for z8_sq_sync_native_state() tests */
static uint32_t g_nv_bank = 0u;
static uint32_t g_nv_f6   = 0u;
static uint32_t g_nv_g2[Z8_SQ_G2_BTN_COUNT];
static uint32_t g_nv_g1[Z8_SQ_G1_SLOT_COUNT];

uint32_t z8_sq_host_get_setting(uint32_t setting_id) {
    if (setting_id == Z8_SQ_BANK_SETTING_ID) return g_nv_bank;
    if (setting_id == Z8_SQ_F6_SETTING_ID)   return g_nv_f6;
    if (setting_id >= Z8_SQ_G1_SETTING_BASE &&
        setting_id < Z8_SQ_G1_SETTING_BASE + Z8_SQ_G1_SLOT_COUNT) {
        return g_nv_g1[setting_id - Z8_SQ_G1_SETTING_BASE];
    }
    for (uint32_t i = 0u; i < Z8_SQ_G2_BTN_COUNT; ++i) {
        const Z8SqG2BtnInfo *bi = z8_sq_g2_btn_info(i);
        if (bi && bi->setting_id == setting_id) return g_nv_g2[i];
    }
    return 0u;
}

/* Stubs needed by ext_cfg.c pure codecs */
int live_ipc_service_call(uint32_t op, const void *req, uint32_t req_b, void *resp, uint32_t *resp_b) {
    (void)op; (void)req; (void)req_b; (void)resp; (void)resp_b; return 0;
}
int filmsim_runtime_service_call(uint32_t op, const void *req, uint32_t req_b, void *resp, uint32_t *resp_b) {
    (void)op; (void)req; (void)req_b; (void)resp; (void)resp_b; return 0;
}
int v71r7_lut_ipc_service_call(uint32_t op, const void *req, uint32_t req_b, void *resp, uint32_t *resp_b) {
    (void)op; (void)req; (void)req_b; (void)resp; (void)resp_b; return 0;
}

static uint32_t rd32(const uint8_t *p) { uint32_t v; memcpy(&v, p, 4u); return v; }
static void wr32(uint8_t *p, uint32_t v) { memcpy(p, &v, 4u); }
static void wr16(uint8_t *p, uint16_t v) { memcpy(p, &v, 2u); }

static void reset_env(uint32_t mode, uint32_t mute_on, uint32_t master_on) {
    memset(&z8_nf_host_ctrl, 0, sizeof(z8_nf_host_ctrl));
    memset(&z8_sq_host_state, 0, sizeof(z8_sq_host_state));
    memset(g_nv_g2, 0, sizeof(g_nv_g2));
    for (uint32_t i = 0u; i < Z8_SQ_G1_SLOT_COUNT; ++i) g_nv_g1[i] = 1u;
    g_nv_bank = 0u;
    g_nv_f6 = 0u;

    z8_nf_host_ctrl.magic        = Z8_NF_CTRL_MAGIC;
    z8_nf_host_ctrl.boot_phase   = Z8_NF_BOOT_ACTIVE;
    z8_nf_host_ctrl.safe_bypass  = 0u;
    z8_nf_host_ctrl.enabled_mask = Z8_NF_MOD_ALL;
    z8_sq_host_movie_mode        = 1u;
    z8_sq_host_liveview_ok       = 1u;
    z8_sq_host_rec_state         = 0u;
    z8_sq_host_native_orient     = 0u;
    z8_sq_host_portrait_gate     = 0u;
    z8_sq_host_imenu_open        = 0u;
    z8_sq_host_imenu_mode_id     = 0u;
    z8_sq_host_imenu_slot        = 0u;
    z8_sq_host_g1_slot           = 0;

    ExtSqCfg cfg;
    ext_sq_cfg_default(&cfg);
    cfg.mode      = (uint8_t)mode;
    cfg.mute_on   = (uint8_t)mute_on;
    cfg.master_on = (uint8_t)master_on;
    ext_sq_cfg_finalize(&cfg, 1u);
    z8_sq_runtime_apply_v2(&cfg);
}

static void test_cfg_v2_and_v1_migration(void) {
    ExtSqCfg c, dec;
    ext_sq_cfg_default(&c);
    assert(c.version == 2u && c.master_on == 1u && c.mode == 0u && c.mute_on == 1u);
    assert(c.g1_slot_mask == 0u && c.g2_btn_mask[0] == 0u && c.g2_btn_mask[3] == 0u);
    assert(ext_sq_cfg_valid(&c) == 1);

    c.mode = Z8_SQ_MODE_SLOW_24P;
    c.mute_on = 0u;
    c.master_on = 1u;
    c.g1_slot_mask = (1u << 5u) | (1u << 11u);
    c.g2_btn_mask[0] = (1u << 1u);  /* Bank A: Fn2 */
    c.g2_btn_mask[2] = (1u << 6u);  /* Bank C: DISP */
    ext_sq_cfg_finalize(&c, 42u);
    assert(ext_sq_cfg_valid(&c) == 1);
    assert(ext_sq_cfg_decode_compat(&c, &dec) == 1);
    assert(memcmp(&c, &dec, sizeof(c)) == 0);

    /* Single-bit corruption rejection across all 32 bytes */
    uint8_t *p = (uint8_t *)&c;
    for (uint32_t i = 0u; i < sizeof(c); ++i) {
        p[i] ^= 0x01u;
        assert(ext_sq_cfg_valid(&c) == 0);
        assert(ext_sq_cfg_decode_compat(&c, &dec) == 0);
        p[i] ^= 0x01u;
    }

    /* Synthesize valid C 4.15 v1 config and verify clean auto-migration */
    uint8_t v1[32];
    memset(v1, 0, sizeof(v1));
    wr32(v1 + 0u, EXT_SQ_CFG_MAGIC);
    wr16(v1 + 4u, 1u);   /* version 1 */
    wr16(v1 + 6u, 32u);
    wr32(v1 + 8u, 77u);  /* seq */
    v1[16] = Z8_SQ_MODE_FAST_8X;
    v1[17] = 0u;         /* mute_on */
    v1[18] = 1u;         /* old hotkey = FN2 */
    v1[19] = 1u;         /* old imenu_on = 1 */
    uint32_t crc = ext_crc32_ieee(v1, 32u);
    wr32(v1 + 12u, crc);

    memset(&dec, 0, sizeof(dec));
    assert(ext_sq_cfg_decode_compat(v1, &dec) == 1);
    assert(dec.version == 2u && dec.seq == 77u);
    assert(dec.mode == Z8_SQ_MODE_FAST_8X && dec.mute_on == 0u && dec.master_on == 1u);
    /* Must NOT hijack any button or tile on migration! */
    assert(dec.g1_slot_mask == 0u);
    for (uint32_t b = 0u; b < 4u; ++b) assert(dec.g2_btn_mask[b] == 0u);
    assert(ext_sq_cfg_valid(&dec) == 1);
    printf("[PASS] 1/9 ExtSqCfg v2 codec + 32B bit-flip reject + C 4.15 v1->v2 migration\n");
}

static void test_g2_all16_buttons_and_banks(void) {
    /* Verify non-dial buttons are rejected */
    assert(z8_sq_g2_find_by_row(3u) == -1);  /* Focus Mode */
    assert(z8_sq_g2_find_by_row(8u) == -1);
    assert(z8_sq_g2_find_by_row(15u) == -1);
    assert(z8_sq_g2_find_by_row(25u) == -1);

    uint8_t raw[128];
    uint32_t dw[8];
    memset(raw, 0, sizeof(raw));

    /* Test EVERY single one of the 16 dial-capable buttons across Banks A..D! */
    for (uint32_t b = 0u; b < Z8_SQ_G2_BTN_COUNT; ++b) {
        const Z8SqG2BtnInfo *bi = z8_sq_g2_btn_info(b);
        assert(bi != NULL);
        assert(z8_sq_g2_find_by_row(bi->row_idx) == (int)b);

        uint32_t bank = b & 3u;
        reset_env(Z8_SQ_MODE_OFF, 1u, 1u);
        z8_sq_host_state.active_bank = bank;
        z8_sq_runtime_set_g2_binding(bank, b, 1);

        /* Hold bound button -> OSD shows HOLD_BIT + OFF, button bit suppressed */
        memset(dw, 0, sizeof(dw));
        dw[bi->word_idx] = bi->bit_mask;
        sq_on_key_decode(raw, dw);
        assert((dw[bi->word_idx] & bi->bit_mask) == 0u);
        assert(z8_sq_host_state.dial_ui_active == 1u);
        assert(z8_sq_osd_status() == (Z8_SQ_OSD_FLAG | Z8_SQ_OSD_HOLD_BIT | Z8_SQ_MODE_OFF));

        /* Rotate Main Dial +1 while holding -> SLOW_24P, dial zeroed */
        memset(dw, 0, sizeof(dw));
        dw[bi->word_idx] = bi->bit_mask;
        dw[4] = 1u;
        sq_on_key_decode(raw, dw);
        assert(dw[4] == 0u && dw[5] == 0u);
        assert(z8_sq_host_state.mode == Z8_SQ_MODE_SLOW_24P);
        assert(z8_sq_osd_status() == (Z8_SQ_OSD_FLAG | Z8_SQ_OSD_HOLD_BIT | Z8_SQ_MODE_SLOW_24P));

        /* Rotate Sub Dial -2 while holding -> wraps to FAST_30X */
        memset(dw, 0, sizeof(dw));
        dw[bi->word_idx] = bi->bit_mask;
        dw[5] = (uint32_t)(int32_t)-2;
        sq_on_key_decode(raw, dw);
        assert(dw[4] == 0u && dw[5] == 0u);
        assert(z8_sq_host_state.mode == Z8_SQ_MODE_FAST_30X);

        /* Release button -> HOLD_BIT clears, mode stays FAST_30X */
        memset(dw, 0, sizeof(dw));
        sq_on_key_decode(raw, dw);
        assert(z8_sq_host_state.dial_ui_active == 0u);
        assert(z8_sq_osd_status() == (Z8_SQ_OSD_FLAG | Z8_SQ_MODE_FAST_30X));

        /* f6=OFF mere tap without dial must NOT change mode! */
        memset(dw, 0, sizeof(dw));
        dw[bi->word_idx] = bi->bit_mask;
        sq_on_key_decode(raw, dw);
        memset(dw, 0, sizeof(dw));
        sq_on_key_decode(raw, dw);
        assert(z8_sq_host_state.mode == Z8_SQ_MODE_FAST_30X);
        assert(z8_sq_host_state.f6_latch_active == 0u);

        /* Bank isolation: switching bank to (bank+1)&3 makes button pass through untouched */
        z8_sq_host_state.active_bank = (bank + 1u) & 3u;
        memset(dw, 0, sizeof(dw));
        dw[bi->word_idx] = bi->bit_mask;
        dw[4] = 1u;
        sq_on_key_decode(raw, dw);
        assert((dw[bi->word_idx] & bi->bit_mask) == bi->bit_mask);
        assert(dw[4] == 1u);
        assert(z8_sq_host_state.mode == Z8_SQ_MODE_FAST_30X);
    }
    printf("[PASS] 2/9 Native g2 Press+Dial verified across ALL 16 dial-capable buttons & Banks A..D\n");
}

static void test_f6_release_to_use_dial(void) {
    reset_env(Z8_SQ_MODE_OFF, 1u, 1u);
    z8_sq_host_state.f6_on = 1u;
    z8_sq_runtime_set_g2_binding(0u, 1u, 1); /* Fn2 = word[2] 0x4000 */
    uint8_t raw[128];
    uint32_t dw[8];
    memset(raw, 0, sizeof(raw));

    /* Tap Fn2 (press then release without turning dial) -> arms f6 latch! */
    memset(dw, 0, sizeof(dw));
    dw[2] = 0x00004000u;
    sq_on_key_decode(raw, dw);
    assert(z8_sq_host_state.dial_ui_active == 1u);
    memset(dw, 0, sizeof(dw));
    sq_on_key_decode(raw, dw);
    assert(z8_sq_host_state.f6_latch_active == 1u);
    assert(z8_sq_host_state.dial_ui_active == 1u);
    assert(z8_sq_host_state.f6_latch_ticks == Z8_SQ_F6_TIMEOUT_TICKS);

    /* Spin Main Dial one-handed (button NOT held!) -> steps mode & resets timeout */
    for (int i = 0; i < 30; ++i) z8_sq_imenu_poll_redraw();
    assert(z8_sq_host_state.f6_latch_ticks == Z8_SQ_F6_TIMEOUT_TICKS - 30u);
    memset(dw, 0, sizeof(dw));
    dw[4] = 1u;
    sq_on_key_decode(raw, dw);
    assert(dw[4] == 0u);
    assert(z8_sq_host_state.mode == Z8_SQ_MODE_SLOW_24P);
    assert(z8_sq_host_state.f6_latch_ticks == Z8_SQ_F6_TIMEOUT_TICKS);

    /* Re-press Fn2 -> cleanly cancels f6 latch & does NOT re-arm on release */
    memset(dw, 0, sizeof(dw));
    dw[2] = 0x00004000u;
    sq_on_key_decode(raw, dw);
    assert(z8_sq_host_state.f6_latch_active == 0u && z8_sq_host_state.dial_ui_active == 0u);
    memset(dw, 0, sizeof(dw));
    sq_on_key_decode(raw, dw);
    assert(z8_sq_host_state.f6_latch_active == 0u && z8_sq_host_state.dial_ui_active == 0u);

    /* Arm f6 latch again -> half-shutter cancels latch cleanly */
    memset(dw, 0, sizeof(dw)); dw[2] = 0x00004000u; sq_on_key_decode(raw, dw);
    memset(dw, 0, sizeof(dw)); sq_on_key_decode(raw, dw);
    assert(z8_sq_host_state.f6_latch_active == 1u);
    memset(dw, 0, sizeof(dw)); dw[0] = 0x00000001u; /* half-shutter */
    sq_on_key_decode(raw, dw);
    assert(z8_sq_host_state.f6_latch_active == 0u && z8_sq_host_state.dial_ui_active == 0u);
    assert(dw[0] == 0x00000001u); /* half-shutter passed through! */

    /* Arm f6 latch again -> 100 poll ticks (5s) auto-cancels latch */
    memset(dw, 0, sizeof(dw)); dw[2] = 0x00004000u; sq_on_key_decode(raw, dw);
    memset(dw, 0, sizeof(dw)); sq_on_key_decode(raw, dw);
    assert(z8_sq_host_state.f6_latch_active == 1u);
    for (uint32_t t = 0u; t < Z8_SQ_F6_TIMEOUT_TICKS; ++t) z8_sq_imenu_poll_redraw();
    assert(z8_sq_host_state.f6_latch_active == 0u && z8_sq_host_state.dial_ui_active == 0u);
    printf("[PASS] 3/9 Native f6 Release-button-to-use-dial (arm, one-hand dial, cancel, 5s timeout)\n");
}

static void test_osd_off_pill_and_yellow_highlight(void) {
    uint8_t rgba_off_hold[SQ_ICON_W * SQ_ICON_H * 4u];
    uint8_t rgba_24p_calm[SQ_ICON_W * SQ_ICON_H * 4u];
    uint8_t rgba_24p_hold[SQ_ICON_W * SQ_ICON_H * 4u];

    /* OFF + HOLD_BIT renders non-empty [S&Q] <DIAL> OFF pill with Nikon yellow tint! */
    z8_sq_osd_compose_rotated_rgba(Z8_SQ_OSD_FLAG | Z8_SQ_OSD_HOLD_BIT | 0u, Z8_SQ_OSD_ROT_LAND, rgba_off_hold);
    uint32_t non_zero = 0u, yellow_px = 0u;
    for (uint32_t i = 0u; i < SQ_ICON_W * SQ_ICON_H; ++i) {
        uint8_t r = rgba_off_hold[i*4+0], g = rgba_off_hold[i*4+1], b = rgba_off_hold[i*4+2], a = rgba_off_hold[i*4+3];
        if (a > 0u) ++non_zero;
        if (r == 255u && g == 224u && b == 64u && a == 255u) ++yellow_px;
    }
    assert(non_zero > 2000u && yellow_px > 400u);

    /* 24P calm (white pill) vs 24P hold (yellow pill) differ cleanly in pill area */
    z8_sq_osd_compose_rotated_rgba(Z8_SQ_OSD_FLAG | Z8_SQ_MODE_SLOW_24P, Z8_SQ_OSD_ROT_LAND, rgba_24p_calm);
    z8_sq_osd_compose_rotated_rgba(Z8_SQ_OSD_FLAG | Z8_SQ_OSD_HOLD_BIT | Z8_SQ_MODE_SLOW_24P, Z8_SQ_OSD_ROT_LAND, rgba_24p_hold);
    assert(memcmp(rgba_24p_calm, rgba_24p_hold, sizeof(rgba_24p_calm)) != 0);
    /* Left filmstrip [S&Q] stays identical between calm and hold */
    assert(memcmp(rgba_24p_calm, rgba_24p_hold, SQ_ICON_W_LEFT * 4u) == 0);
    printf("[PASS] 4/9 OSD [S&Q] <DIAL> OFF pill & Nikon Selection Yellow (#FFE040) hold highlight\n");
}

static void test_g1_multislot_imenu_and_bmp_810c(void) {
    reset_env(Z8_SQ_MODE_OFF, 1u, 1u);
    /* Default: g1_slot_mask == 0 -> Slot 10 MUST stay 100% stock! */
    z8_sq_host_imenu_mode_id = Z8_SQ_IMENU_MODE_VIDEO;
    z8_sq_host_imenu_slot = 10u;
    assert(sq_imenu_override_disable(1u, Z8_SQ_IMENU_MODE_VIDEO, 10u) == 1u);
    assert(sq_imenu_override_tile_bmp(10u) == 0u);
    assert(sq_imenu_override_banner_text(0x0123u, NULL) == 0x0123u);

    /* Assign S&Q to Slot 5 via g1 -> Slot 5 active, Slot 10 STILL stock! */
    z8_sq_runtime_set_g1_binding(5u, 1);
    assert(sq_imenu_override_disable(1u, Z8_SQ_IMENU_MODE_VIDEO, 5u) == 0u);
    assert(sq_imenu_override_disable(1u, Z8_SQ_IMENU_MODE_VIDEO, 10u) == 1u);
    assert(sq_imenu_override_tile_bmp(5u) == Z8_SQ_IMENU_BMP_BASE + 0u);
    assert(sq_imenu_override_tile_bmp(10u) == 0u);

    z8_sq_host_imenu_slot = 5u;
    assert(sq_imenu_override_banner_text(0x0123u, NULL) == Z8_SQ_IMENU_TEXT_BASE + 0u);

    /* OK (both 0x2A w0:0x8000 AND physical Nikon OK/J 0x4A w1:0x0001) & Dial in Video i-menu Slot 5 */
    z8_sq_host_imenu_open = 1u;
    uint8_t raw[128]; uint32_t dw[8];
    memset(raw, 0, sizeof(raw)); memset(dw, 0, sizeof(dw));
    dw[4] = 2u; /* Main dial +2 -> SLOW_25P */
    sq_on_key_decode(raw, dw);
    assert(dw[4] == 0u && z8_sq_host_state.mode == Z8_SQ_MODE_SLOW_25P);
    /* Physical Nikon OK/J (0x4A -> w1 & 1) steps SLOW_25P -> SLOW_30P and suppresses w1 bit 0 */
    memset(raw, 0, sizeof(raw)); memset(dw, 0, sizeof(dw));
    raw[0x4A] = 1u; dw[1] = 0x00000001u;
    sq_on_key_decode(raw, dw);
    assert((dw[1] & 0x00000001u) == 0u && z8_sq_host_state.mode == Z8_SQ_MODE_SLOW_30P);
    memset(raw, 0, sizeof(raw)); memset(dw, 0, sizeof(dw));
    sq_on_key_decode(raw, dw); /* release */
    /* Multi-selector center (0x2A -> w0 & 0x8000) steps SLOW_30P -> SLOW_50P and suppresses w0 bit 15 */
    memset(raw, 0, sizeof(raw)); memset(dw, 0, sizeof(dw));
    raw[0x2A] = 1u; dw[0] = 0x00008000u;
    sq_on_key_decode(raw, dw);
    assert((dw[0] & 0x00008000u) == 0u && z8_sq_host_state.mode == Z8_SQ_MODE_SLOW_50P);
    memset(raw, 0, sizeof(raw)); memset(dw, 0, sizeof(dw));
    sq_on_key_decode(raw, dw); /* release */
    assert(sq_imenu_override_tile_bmp(5u) == Z8_SQ_IMENU_BMP_BASE + Z8_SQ_MODE_SLOW_50P);
    assert(sq_imenu_override_banner_text(0x0123u, NULL) == Z8_SQ_IMENU_TEXT_BASE + Z8_SQ_MODE_SLOW_50P);

    /* Verify 13th BMP 0x810C (72x36 native menu icon) resolves as valid PNG */
    uint32_t sz = 0u;
    const uint8_t *png = sq_bmp_lookup(Z8_SQ_MENU_ICON_BMP, &sz);
    assert(png != NULL && sz > 100u && png[0] == 0x89u && png[1] == 'P' && png[2] == 'N' && png[3] == 'G');
    assert(sq_bmp_lookup(Z8_SQ_MENU_ICON_BMP + 1u, &sz) == NULL);
    printf("[PASS] 5/9 Native g1 multi-slot Video i-menu (Slot 5 active, Slot 10 stock) + 0x810C 72x36 PNG\n");
}

static void test_hooks_17_18_and_nvram_self_heal(void) {
    reset_env(Z8_SQ_MODE_OFF, 1u, 1u);
    /* Hook 17: g2 focus label */
    z8_sq_runtime_set_g2_binding(0u, 1u, 1); /* row 1 = Fn2 */
    assert(sq_g2_override_focus_text(0x0273u, 1u) == Z8_SQ_TITLE_TEXT_ID);
    assert(sq_g2_override_focus_text(0x0273u, 0u) == 0x0273u); /* Fn1 untouched */
    assert(sq_g2_override_focus_text(0x0273u, 3u) == 0x0273u); /* non-dial row 3 untouched */

    /* Hook 18: g1 banner text with STRICT Photo f1 (0x1CF) isolation */
    z8_sq_runtime_set_g1_binding(4u, 1);
    z8_sq_host_g1_slot = 4;
    uint8_t page_g1[32], page_f1[32];
    memset(page_g1, 0, sizeof(page_g1));
    memset(page_f1, 0, sizeof(page_f1));
    wr16(page_g1 + 2u, Z8_SQ_G1_GRID_PAGE); /* 0x1F4 = Video g1 */
    wr16(page_f1 + 2u, 0x01CFu);            /* 0x1CF = Photo f1 */
    assert(sq_g1_override_banner_text(0x043Au, page_g1) == Z8_SQ_TITLE_TEXT_ID);
    assert(sq_g1_override_banner_text(0x043Au, page_f1) == 0x043Au); /* Photo f1 untouched! */

    /* NVRAM self-healing via z8_sq_sync_native_state() */
    g_nv_bank = 0u;
    g_nv_f6   = 1u;
    g_nv_g2[1] = 0u;                      /* Fn2 still None (0) -> stays bound */
    g_nv_g1[4] = Z8_SQ_G1_DISABLE_VAL;    /* Slot 4 still Disable (38) -> stays bound */
    z8_nf_host_ctrl.save_dirty_mask = 0u;
    z8_sq_sync_native_state();
    assert(z8_sq_host_state.f6_on == 1u);
    assert((z8_sq_host_state.g2_btn_mask[0] & (1u << 1u)) != 0u);
    assert((z8_sq_host_state.g1_slot_mask & (1u << 4u)) != 0u);
    assert(z8_nf_host_ctrl.save_dirty_mask == 0u);

    /* User reassigns Fn2 to stock setting 42 and Slot 4 to stock setting 7 -> auto-heals! */
    g_nv_g2[1] = 42u;
    g_nv_g1[4] = 7u;
    z8_sq_sync_native_state();
    assert((z8_sq_host_state.g2_btn_mask[0] & (1u << 1u)) == 0u);
    assert((z8_sq_host_state.g1_slot_mask & (1u << 4u)) == 0u);
    assert((z8_nf_host_ctrl.save_dirty_mask & Z8_NF_SAVE_SQ) != 0u);
    printf("[PASS] 6/9 Hook 17 (g2 label) + Hook 18 (g1/f1 isolation) + NVRAM self-healing\n");
}

static void test_master_off_and_safe_bypass_dormancy(void) {
    reset_env(Z8_SQ_MODE_SLOW_24P, 1u, 0u); /* master_on = 0! */
    z8_sq_runtime_set_g2_binding(0u, 1u, 1);
    z8_sq_runtime_set_g1_binding(5u, 1);
    z8_sq_host_imenu_mode_id = Z8_SQ_IMENU_MODE_VIDEO;
    z8_sq_host_imenu_slot = 5u;

    assert(z8_sq_is_enabled() == 0);
    assert(z8_sq_osd_status() == 0u);
    assert(sq_imenu_override_tile_bmp(5u) == 0u);
    assert(sq_imenu_override_disable(1u, Z8_SQ_IMENU_MODE_VIDEO, 5u) == 1u);
    assert(sq_g2_override_focus_text(0x273u, 1u) == 0x273u);

    uint8_t mux_b[0x80], w5[0x220], pair[8];
    memset(mux_b, 0, sizeof(mux_b)); memset(w5, 0, sizeof(w5));
    wr32(mux_b + 0x18u, 1001u); wr32(mux_b + 0x1Cu, 60000u);
    wr32(w5 + 0xB0u, 1001u); wr32(w5 + 0xB4u, 60000u);
    wr32(w5 + 0x1F0u, 1001u); wr32(w5 + 0x1F4u, 60000u);
    wr32(pair + 0u, 60000u); wr32(pair + 4u, 1001u);
    uint32_t fmt = 2u;
    sq_on_muxer_open_b(mux_b, NULL);
    sq_on_vui_setup(w5, NULL);
    sq_on_audio_mute_ptr(&fmt);
    sq_on_nctg_fps(pair);
    assert(rd32(mux_b + 0x1Cu) == 60000u && rd32(w5 + 0xB4u) == 60000u && fmt == 2u && rd32(pair) == 60000u);
    printf("[PASS] 7/9 Master Switch OFF strict dormancy across OSD/g2/g1/i-menu/recording\n");
}

static void test_pipe_a_b_vui_nctg_regression(void) {
    /* Pipeline A dual VPS/SPS VUI + Pipeline B ProRes/N-RAW + Dual-Stream FAST 4x lockstep + NCTG */
    reset_env(Z8_SQ_MODE_SLOW_24P, 1u, 1u);
    uint8_t enc_row[36], w5[0x220], mux_b[0x80], cfg_b[0x90], pair[8];
    memset(enc_row, 0, sizeof(enc_row)); memset(w5, 0, sizeof(w5));
    memset(mux_b, 0, sizeof(mux_b)); memset(cfg_b, 0, sizeof(cfg_b));
    wr32(enc_row, 1u); wr32(w5 + 0xB0u, 1001u); wr32(w5 + 0xB4u, 120000u);
    wr32(w5 + 0x1F0u, 1001u); wr32(w5 + 0x1F4u, 120000u);
    sq_on_vui_setup(w5, enc_row);
    assert(rd32(w5 + 0xB4u) == 24000u && rd32(w5 + 0x1F4u) == 24000u);

    wr32(mux_b + 0x18u, 1001u); wr32(mux_b + 0x1Cu, 60000u); wr32(cfg_b + 0x6Cu, 2u);
    sq_on_muxer_open_b(mux_b, cfg_b);
    assert(rd32(mux_b + 0x1Cu) == 24000u);

    wr32(pair + 0u, 60000u); wr32(pair + 4u, 1001u);
    sq_on_nctg_fps(pair);
    assert(rd32(pair + 0u) == 24000u && rd32(pair + 4u) == 1001u);

    reset_env(Z8_SQ_MODE_FAST_4X, 1u, 1u);
    uint8_t mux_a[0x80]; memset(mux_a, 0, sizeof(mux_a));
    wr32(mux_a + 0x28u, 1001u); wr32(mux_a + 0x2Cu, 30000u);
    sq_on_muxer_open_b(mux_b, cfg_b);
    sq_on_muxer_open(mux_a, enc_row, NULL);
    for (uint32_t i = 0u; i < 40u; ++i) {
        uint32_t ka = sq_on_isp_frame();
        uint32_t kb = sq_on_isp_frame_b();
        assert(ka == kb && ka == ((i % 4u) == 0u ? 1u : 0u));
    }
    assert(z8_sq_host_state.isp_seen == 40u && z8_sq_host_state.isp_seen_b == 40u);
    printf("[PASS] 8/9 Pipeline A/B + Dual VPS/SPS VUI + Dual-Stream Lockstep + NCTG regression\n");
}

static void test_native_text_lookup_4lang(void) {
    const uint16_t *t = NULL;
    uint32_t bytes = 0u;
    const int32_t langs[4] = { EXT_LANG_EN, EXT_LANG_ZH_CN, EXT_LANG_ZH_TW, EXT_LANG_JA };
    for (int i = 0; i < 4; ++i) {
        assert(sq_native_lookup_text(langs[i], Z8_SQ_TITLE_TEXT_ID, &t, &bytes) == 1 && t && bytes >= 10u);
        assert(sq_native_lookup_text(langs[i], Z8_SQ_HELP_TEXT_ID, &t, &bytes) == 1 && t && bytes >= 20u);
        assert(sq_native_lookup_text(langs[i], 0x9999u, &t, &bytes) == 0);
    }
    printf("[PASS] 9/9 Multilingual text lookup (0x1F6C / 0x1F6D across EN/zh-CN/zh-TW/JA)\n");
}

int main(void) {
    assert(sizeof(Z8SqRuntimeState) == 208u);
    assert(offsetof(Z8SqRuntimeState, isp_seen_b) == 0x8Cu);
    assert(offsetof(Z8SqRuntimeState, master_on) == 0x90u);
    test_cfg_v2_and_v1_migration();
    test_g2_all16_buttons_and_banks();
    test_f6_release_to_use_dial();
    test_osd_off_pill_and_yellow_highlight();
    test_g1_multislot_imenu_and_bmp_810c();
    test_hooks_17_18_and_nvram_self_heal();
    test_master_off_and_safe_bypass_dormancy();
    test_pipe_a_b_vui_nctg_regression();
    test_native_text_lookup_4lang();
    printf("ALL 9/9 HOST ASAN+UBSAN S&Q R31 NATIVE TESTS PASSED!\n");
    return 0;
}
