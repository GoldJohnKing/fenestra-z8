/* SPDX-License-Identifier: MIT
 * Host ASan + UBSan verification for Zero-Fenestra ext_cfg codecs & slotcard.c!
 * Compiled with:
 *   clang -fsanitize=address,undefined -fno-omit-frame-pointer -Wall -Wextra -Werror \
 *         -DV71R7_HOST_TEST -Iwork/ext_menu -Iwork/include -Iwork/filmsim/src/include \
 *         -Iwork/lut_core -Iwork/src-fix37/ui \
 *         verify_nf/test_ext_cfg_host.c work/ext_menu/ext_cfg.c work/ext_menu/slotcard.c -o /tmp/test_ext_cfg_host
 */
#include <assert.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#include "ext_menu.h"

/* Stubs for host-test build of ext_cfg.c (only pure codecs compiled when V71R7_HOST_TEST) */
int live_ipc_service_call(uint32_t raw_op, const void *req, uint32_t req_bytes,
                          void *resp, uint32_t *resp_bytes) {
    (void)raw_op; (void)req; (void)req_bytes; (void)resp; (void)resp_bytes;
    return 0;
}
int filmsim_runtime_service_call(uint32_t op, const void *req, uint32_t req_bytes,
                                 void *resp, uint32_t *resp_bytes) {
    (void)op; (void)req; (void)req_bytes; (void)resp; (void)resp_bytes;
    return 0;
}
int v71r7_lut_ipc_service_call(uint32_t op, const void *req, uint32_t req_bytes,
                               void *resp, uint32_t *resp_bytes) {
    (void)op; (void)req; (void)req_bytes; (void)resp; (void)resp_bytes;
    return 0;
}

static void test_livephoto_codec(void) {
    uint8_t raw[EXT_LP_CFG_BYTES];
    ext_lp_cfg_encode(raw, UINT64_C(42), 1u, 1u, 2u);
    uint64_t gen = 0u;
    uint32_t req = 99u, mute = 99u, pbk = 99u;
    assert(ext_lp_cfg_decode(raw, EXT_LP_CFG_BYTES, &gen, &req, &mute, &pbk) == 1);
    assert(gen == 42u && req == 1u && mute == 1u && pbk == 2u);

    /* Backward compatibility: pb_key_cfg == 0 (legacy file before v39) -> storage_target defaults 0 */
    uint32_t st = 99u;
    ext_lp_cfg_encode(raw, UINT64_C(7), 0u, 0u, 0u);
    assert(ext_lp_cfg_decode_ex(raw, EXT_LP_CFG_BYTES, &gen, &req, &mute, &pbk, &st) == 1);
    assert(gen == 7u && req == 0u && mute == 0u && pbk == 0u && st == 0u);

    /* V71.7-r19 storage_target roundtrip (+36: 0=Primary 100LIVE_, 2=Legacy LIVE\) */
    ext_lp_cfg_encode_ex(raw, UINT64_C(88), 1u, 1u, 2u, 2u);
    assert(ext_lp_cfg_decode_ex(raw, EXT_LP_CFG_BYTES, &gen, &req, &mute, &pbk, &st) == 1);
    assert(gen == 88u && req == 1u && mute == 1u && pbk == 2u && st == 2u);

    /* Flip every single bit -> MUST reject via CRC/field validation */
    ext_lp_cfg_encode(raw, UINT64_C(99), 1u, 0u, 1u);
    for (uint32_t i = 0u; i < EXT_LP_CFG_BYTES; ++i) {
        raw[i] ^= 0x01u;
        assert(ext_lp_cfg_decode(raw, EXT_LP_CFG_BYTES, &gen, &req, &mute, &pbk) == 0);
        raw[i] ^= 0x01u;
    }
    assert(ext_lp_cfg_decode(raw, EXT_LP_CFG_BYTES - 1u, &gen, &req, &mute, &pbk) == 0);
    printf("[PASS] Live Photo FLP1 64B codec (roundtrip + 64-byte single-bit corruption rejection)\n");
}

static void test_lut_and_portrait_codecs(void) {
    ExtLutCfg lc;
    memset(&lc, 0xA5, sizeof(lc));
    lc.master_on = 1u; lc.preview_on = 1u; lc.still_on = 0u; lc.live_on = 1u;
    ext_lut_cfg_finalize(&lc, 12u);
    assert(ext_lut_cfg_valid(&lc) == 1);
    assert(lc.seq == 12u && lc.magic == EXT_LUT_CFG_MAGIC);
    /* Bit flip rejection */
    uint8_t *lp = (uint8_t *)&lc;
    for (uint32_t i = 0u; i < sizeof(lc); ++i) {
        lp[i] ^= 0x80u;
        assert(ext_lut_cfg_valid(&lc) == 0);
        lp[i] ^= 0x80u;
    }

    ExtPortraitCfg pc;
    memset(&pc, 0x5A, sizeof(pc));
    pc.portrait_on = 1u;
    ext_pt_cfg_finalize(&pc, 5u);
    assert(ext_pt_cfg_valid(&pc) == 1);
    assert(pc.seq == 5u && pc.magic == EXT_PT_CFG_MAGIC && pc.portrait_on == 1u);
    uint8_t *pp = (uint8_t *)&pc;
    for (uint32_t i = 0u; i < sizeof(pc); ++i) {
        pp[i] ^= 0x40u;
        assert(ext_pt_cfg_valid(&pc) == 0);
        pp[i] ^= 0x40u;
    }
    printf("[PASS] FXLUT (ZLT1 32B) & PORTRAIT (ZPT1 32B) codecs (roundtrip + corruption rejection)\n");
}

static void test_slotcard_cfg_codecs(void) {
    SlotCardDriveCfg d0, d1, dsel;
    sc_cfg_finalize(&d0, 3u, SC_DRIVE_A);
    sc_cfg_finalize(&d1, 5u, SC_DRIVE_B);
    assert(sc_cfg_valid(&d0) == 1 && sc_cfg_valid(&d1) == 1);
    uint32_t slot = 99u;
    sc_cfg_select_dual(&d0, 1, &d1, 1, &dsel, &slot);
    assert(slot == 1u && dsel.drive_mode == SC_DRIVE_B && dsel.seq == 5u);

    SlotCardSelCfg s0, s1, ssel;
    sc_sel_finalize(&s0, 10u, 2u, UINT64_C(0x123456789abcdef0), 0x1009u, 0x200au, 0x258u, 0u);
    sc_sel_finalize(&s1, 11u, 3u, UINT64_C(0x123456789abcdef0), 0x1010u, 0x2011u, 0x258u, 0u);
    assert(sc_sel_valid(&s0) == 1 && sc_sel_valid(&s1) == 1);
    uint32_t has = 0u;
    sc_sel_select_dual(&s0, 1, &s1, 1, &ssel, &slot, &has);
    assert(has == 1u && slot == 1u && ssel.still_sel == 0x1010u && ssel.video_sel == 0x2011u);
    printf("[PASS] SLTCARD (ZSC1 32B) & SCSEL (ZSL1 64B) dual-slot codecs\n");
}

static void test_slotcard_store_roundtrip(void) {
    /* In-memory virtual filesystem for slotcard.c commit -> reload */
    static uint8_t files[4][SC_FILE_MAX];
    static uint32_t flens[4];
    memset(files, 0, sizeof(files));
    memset(flens, 0, sizeof(flens));

    Sc sc_wr;
    sc_init(&sc_wr, UINT64_C(0xdeadbeef12345678), 1u);
    /* Put 2 extended records: photo C10 (idx 9) & video C15 (idx 64+14=78) */
    uint8_t rec_a[SC_RECORD], rec_b[SC_RECORD];
    memset(rec_a, 0, sizeof(rec_a));
    memset(rec_b, 0, sizeof(rec_b));
    rec_a[0] = 1u; rec_a[8] = 'A'; rec_a[9] = 'B';
    rec_b[0] = 1u; rec_b[8] = 'X'; rec_b[9] = 'Y';
    sc_put_record(&sc_wr, 9u, rec_a);
    sc_put_record(&sc_wr, 78u, rec_b);
    sc_wr.next_selection[0] = 0x1009u;
    sc_wr.next_selection[1] = 0x200eu;
    sc_wr.next_proxy[0] = 0x258u;
    sc_wr.next_proxy[1] = 0u;
    sc_wr.next_limit = 64u;
    sc_begin_commit(&sc_wr);

    ScIo io;
    ScReply rep;
    memset(&rep, 0, sizeof(rep));
    uint32_t open_gen = 0u, pos = 0u;
    for (int step = 0; step < 256; ++step) {
        if (sc_next(&sc_wr, &rep, &io) == SC_DONE) break;
        memset(&rep, 0, sizeof(rep));
        if (io.op == SC_IO_CREATE) {
            assert(io.gen >= 1u && io.gen < 4u);
            open_gen = io.gen; flens[open_gen] = 0u; pos = 0u;
            rep.result = SC_R_OK;
        } else if (io.op == SC_IO_WRITE) {
            memcpy(files[open_gen] + pos, io.write, io.bytes);
            pos += io.bytes;
            if (pos > flens[open_gen]) flens[open_gen] = pos;
            rep.result = SC_R_OK; rep.done = io.bytes;
        } else if (io.op == SC_IO_OPEN_READ) {
            if (io.gen < 4u && flens[io.gen] > 0u) { open_gen = io.gen; pos = 0u; rep.result = SC_R_OK; }
            else rep.result = SC_R_MISSING;
        } else if (io.op == SC_IO_READ) {
            uint32_t avail = flens[open_gen] > pos ? flens[open_gen] - pos : 0u;
            uint32_t take = io.bytes < avail ? io.bytes : avail;
            if (take) memcpy(io.read, files[open_gen] + pos, take);
            pos += take;
            rep.result = SC_R_OK; rep.done = take;
        } else if (io.op == SC_IO_CLOSE) {
            rep.result = SC_R_OK;
        } else if (io.op == SC_IO_SCAN) {
            uint32_t best = 0u;
            for (uint32_t g = 1u; g < 4u; ++g) if (flens[g] > 0u) best = g;
            rep.result = SC_R_OK; rep.value = best;
        }
    }
    assert(sc_wr.status == SC_OK && sc_wr.head == 1u && flens[1] > SC_HEADER);

    /* Reload from cold Sc */
    Sc sc_rd;
    sc_init(&sc_rd, UINT64_C(0x1111222233334444), 1u);
    sc_begin_load(&sc_rd);
    memset(&rep, 0, sizeof(rep));
    for (int step = 0; step < 256; ++step) {
        if (sc_next(&sc_rd, &rep, &io) == SC_DONE) break;
        memset(&rep, 0, sizeof(rep));
        if (io.op == SC_IO_SCAN) {
            uint32_t best = 0u;
            for (uint32_t g = 1u; g < 4u; ++g) if (flens[g] > 0u) best = g;
            rep.result = SC_R_OK; rep.value = best;
        } else if (io.op == SC_IO_OPEN_READ) {
            if (io.gen < 4u && flens[io.gen] > 0u) { open_gen = io.gen; pos = 0u; rep.result = SC_R_OK; }
            else rep.result = SC_R_MISSING;
        } else if (io.op == SC_IO_READ) {
            uint32_t avail = flens[open_gen] > pos ? flens[open_gen] - pos : 0u;
            uint32_t take = io.bytes < avail ? io.bytes : avail;
            if (take) memcpy(io.read, files[open_gen] + pos, take);
            pos += take;
            rep.result = SC_R_OK; rep.done = take;
        } else if (io.op == SC_IO_CLOSE) {
            rep.result = SC_R_OK;
        }
    }
    assert(sc_rd.status == SC_OK);
    assert(sc_rd.head == 1u && sc_rd.limit == 64u);
    assert(sc_rd.selection[0] == 0x1009u && sc_rd.selection[1] == 0x200eu);
    assert(sc_rd.used[9] == 1u && memcmp(sc_rd.records[9], rec_a, SC_RECORD) == 0);
    assert(sc_rd.used[78] == 1u && memcmp(sc_rd.records[78], rec_b, SC_RECORD) == 0);
    printf("[PASS] slotcard.c SC*.REC full commit -> cold reload roundtrip (gen=1, limit=64, 2 records verified)\n");
}

int main(void) {
    test_livephoto_codec();
    test_lut_and_portrait_codecs();
    test_slotcard_cfg_codecs();
    test_slotcard_store_roundtrip();
    printf("ALL HOST ASAN+UBSAN ZERO-FENESTRA TESTS PASSED!\n");
    return 0;
}
