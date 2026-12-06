/* spaf-text: the nine title-lookup trampolines, native rewrite (the
 * second SP AF assembly unit).
 *
 * SPECS 'spaf-text' (z8patch/compiled.py) places this unit at
 * 0x401A8000 with limit 0x401AA000.  Task 10 re-encodes the nine stock
 * site branch words to the entry symbols spaf_tramp_1..spaf_tramp_9,
 * one entry per site.  The site map:
 *
 *   entry          island in tail-region.bin      site
 *   spaf_tramp_1   0x40F4123C  (+0x214, 24 B)     0x4032DB6C
 *   spaf_tramp_2   0x40F41294  (+0x26C, 20 B)     0x4032E19C
 *   spaf_tramp_3   0x40F412A8  (+0x280)           0x4032E258
 *   spaf_tramp_4   0x40F412BC  (+0x294)           0x4032E2A0
 *   spaf_tramp_5   0x40F412D0  (+0x2A8)           0x4032E364
 *   spaf_tramp_6   0x40F412E4  (+0x2BC)           0x4032E458
 *   spaf_tramp_7   0x40F412F8  (+0x2D0)           0x4032E4B0
 *   spaf_tramp_8   0x40F4130C  (+0x2E4)           0x4032E554
 *   spaf_tramp_9   0x40F41320  (+0x2F8)           0x4032E618
 *
 * The oracle is the composed v36-lite tail region z8spaf/data/oracle/
 * tail-region.bin, 9,156 B at 0x40F41028..0x40F433EC.  Each island was
 * disassembled with capstone before this rewrite.  Trampoline 1,
 * island 0x40F4123C (serves site 0x4032DB6C):
 *
 *   40f4123c  ldr  w8, [x0]        ; the group number word
 *   40f41240  cmp  w8, #0xc41      ; SP title message? (oracle id; native 0xCB3)
 *   40f41244  b.ne 40f4124c        ; miss: skip the early return
 *   40f41248  b    4032db54        ; hit: stock accessor in front of site
 *   40f4124c  mov  x9, #0xcd5c     ; replay of the displaced site word
 *   40f41250  b    4032db70        ; miss: site + 4
 *
 * Trampolines 2..9 share one 20 B shape; the return branch is the only
 * per-island difference (listing of trampoline 2, island 0x40F41294,
 * serves site 0x4032E19C):
 *
 *   40f41294  cmp  w1, #0xc41      ; the message register (oracle id; native 0xCB3)
 *   40f41298  b.ne 40f412a0        ; miss: keep w1
 *   40f4129c  mov  w1, #0x70f      ; hit: look the title up as 0x70F
 *   40f412a0  mov  x8, #0xcd5c     ; replay of the displaced site word
 *   40f412a4  b    4032e1a0        ; site 0x4032E19C + 4
 *
 * Disassembly conclusions (recorded per the brief before writing):
 *
 * - 0xC41 (decimal 3137) is the SP page title message number in the
 *   oracle islands.  Trampoline 1 reads it from [x0], the group number
 *   word.  Stubs 2 to 9 test the message register w1 directly.
 * - On a hit, stubs 2..9 rewrite w1 to 0x70F (zero-extending x1), so
 *   the redirected title lookup runs as message 0x70F.  On a miss w1
 *   keeps its incoming value.
 * - x8 = 0xCD5C is NOT a hit-only rewrite.  The b.ne skips only the
 *   mov w1, so the replayed mov x8 runs on BOTH paths.  The plan
 *   summary said "rewrite w1 and x8 on hit, unmodified path on miss";
 *   the disassembly says the miss path still sets x8.  The
 *   differential test pins the real behavior.
 * - Trampoline 1's replay writes x9 (not x8) and only on the miss
 *   path: the hit branches past it to the stock accessor 0x4032DB54,
 *   an early return 0x18 bytes in front of the site.  The plan text
 *   named the replay as "mov x9, #0xac48"; both replay immediates are
 *   0xCD5C in the actual islands.
 * - The stock sites are not vendored in this repository, so the
 *   island's replay word is the authoritative record of the displaced
 *   site instruction (one word per site, replayed then returned to
 *   site+4).
 * - Nothing writes memory and nothing is called.  Every path ends in
 *   a plain B to stock code outside the mapped Lab pages, so every
 *   differential run ends as a 'branch' exit.
 *
 * The translation below is instruction-for-instruction: same register
 * roles, same replay immediates, same skip shape.  The unit sits at
 * 0x401A8000 while the islands sat at 0x40F41xxx, so the compiled
 * bytes differ from the oracle islands in the B immediate fields.
 * The title message id differs too (2026-12-06, the id move): the
 * islands still carry the oracle's 0xC41, but 0xC41 is decimal 3137,
 * the first opengate-nraw string id, and a camera with sp-af showed
 * the SP title in place of the N-RAW 3:2 image-size page's first row.
 * The native stubs compare 0xCB3 (decimal 3251, past the highest
 * registered string id 3250, free in both table shapes) instead; the
 * hit rewrite stays 0x70F.  The paired-scenario differential proof in
 * tests/test_spaf_diff_text.py is the acceptance gate: the oracle hit
 * (0xC41) and the native hit (0xCB3) take the same downstream path,
 * and each crossed id falls through as a miss.
 */

.text
.balign 16

/* Trampoline 1: island 0x40F4123C, site 0x4032DB6C.  The hit path
 * returns through the stock accessor in front of the site, so the
 * replay (mov x9) runs only on the miss path. */
.global spaf_tramp_1
spaf_tramp_1:
    ldr  w8, [x0]                   // the group number word
    cmp  w8, #0xcb3                 // SP title message? (moved off 0xC41: opengate-nraw owns 3137)
    b.ne 1f                          // miss: skip the early return
    b    original_4032db54           // hit: stock accessor early return
1:  mov  x9, #0xcd5c                 // replay of the displaced site word
    b    original_4032db70           // miss: site 0x4032DB6C + 4

/* Trampolines 2..9: one 20 B island per site, all sharing this shape;
 * the site continuation is the only difference. */
.macro title_tramp cont
    cmp  w1, #0xcb3                 // the message register (moved off 0xC41: opengate-nraw owns 3137)
    b.ne 1f                          // miss: keep w1
    mov  w1, #0x70f                  // hit: look the title up as 0x70F
1:  mov  x8, #0xcd5c                 // replay of the displaced site word
    b    \cont
.endm

.global spaf_tramp_2                 // island 0x40F41294, site 0x4032E19C
spaf_tramp_2:
    title_tramp original_4032e1a0

.global spaf_tramp_3                 // island 0x40F412A8, site 0x4032E258
spaf_tramp_3:
    title_tramp original_4032e25c

.global spaf_tramp_4                 // island 0x40F412BC, site 0x4032E2A0
spaf_tramp_4:
    title_tramp original_4032e2a4

.global spaf_tramp_5                 // island 0x40F412D0, site 0x4032E364
spaf_tramp_5:
    title_tramp original_4032e368

.global spaf_tramp_6                 // island 0x40F412E4, site 0x4032E458
spaf_tramp_6:
    title_tramp original_4032e45c

.global spaf_tramp_7                 // island 0x40F412F8, site 0x4032E4B0
spaf_tramp_7:
    title_tramp original_4032e4b4

.global spaf_tramp_8                 // island 0x40F4130C, site 0x4032E554
spaf_tramp_8:
    title_tramp original_4032e558

.global spaf_tramp_9                 // island 0x40F41320, site 0x4032E618
spaf_tramp_9:
    title_tramp original_4032e61c
