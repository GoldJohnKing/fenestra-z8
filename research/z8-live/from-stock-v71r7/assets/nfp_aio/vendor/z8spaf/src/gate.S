/* spaf-gate: the AF engine gate with in-gate mask seeding, native
 * rewrite (the third SP AF assembly unit).
 *
 * SPECS 'spaf-gate' (z8patch/compiled.py) places this unit at
 * 0x401B2000 with limit 0x401B4000.  Task 10 re-encodes the mode-gate
 * patch word at 0x40F18DDC to branch to the entry symbol spaf_gate, so
 * the entry sits exactly at the unit base, and asserts the unit
 * carries the magic literal.
 *
 * The oracle is the engine gate island of the composed v36-lite tail
 * region z8spaf/data/oracle/tail-region.bin: 260 B at 0x40F41100 to
 * 0x40F41204 (65 instructions), followed by its own 8 B mask-base
 * literal at 0x40F41208 (the island-table row "mask literal A").  The
 * full disassembly (capstone, VA 0x40F41100, written before this
 * rewrite):
 *
 *   40f41100  mov  w8, wzr               ; no state bits yet
 *   40f41104  cmp  w0, #0xd
 *   40f41108  b.hi 40f411e4              ; w0 > 0xd: no bits at all
 *   40f4110c  cmp  w0, #1
 *   40f41110  b.eq 40f4115c
 *   40f41114  cmp  w0, #2
 *   40f41118  b.eq 40f411a0
 *   40f4111c  cmp  w0, #3
 *   40f41120  b.eq 40f41164
 *   40f41124  cmp  w0, #4
 *   40f41128  b.eq 40f4116c
 *   40f4112c  cmp  w0, #5
 *   40f41130  b.eq 40f41174
 *   40f41134  cmp  w0, #6
 *   40f41138  b.eq 40f41180
 *   40f4113c  cmp  w0, #0xb
 *   40f41140  b.eq 40f41188
 *   40f41144  cmp  w0, #0xc
 *   40f41148  b.eq 40f41198
 *   40f4114c  cmp  w0, #0xd
 *   40f41150  b.ne 40f411e4              ; no leg matched
 *   40f41154  mov  w8, #0x80             ; w0 == 0xd
 *   40f41158  b    40f411e4
 *   40f4115c  mov  w8, #1                ; w0 == 1
 *   40f41160  b    40f411e4
 *   40f41164  mov  w8, #0x10             ; w0 == 3
 *   40f41168  b    40f411e4
 *   40f4116c  mov  w8, #0x20             ; w0 == 4
 *   40f41170  b    40f411e4
 *   40f41174  cbnz w24, 40f411e4         ; w0 == 5, w24 != 0 skips
 *   40f41178  mov  w8, #0x100
 *   40f4117c  b    40f411e4
 *   40f41180  mov  w8, #0x400            ; w0 == 6
 *   40f41184  b    40f411e4
 *   40f41188  cmp  w24, #1               ; w0 == 0xb, w24 != 1 skips
 *   40f4118c  b.ne 40f411e4
 *   40f41190  mov  w8, #0x200
 *   40f41194  b    40f411e4
 *   40f41198  mov  w8, #0x40             ; w0 == 0xc
 *   40f4119c  b    40f411e4
 *   40f411a0  cbnz w24, 40f411e4         ; w0 == 2, w24 != 0 skips
 *   40f411a4  ldr  w9, [x20, #0xac4]     ; the mode word
 *   40f411a8  ldr  w12, [sp, #0xa4]      ; the caller frame word
 *   40f411ac  cmp  w12, #1
 *   40f411b0  b.eq 40f411d0
 *   40f411b4  cmp  w12, #2
 *   40f411b8  b.ne 40f411d4
 *   40f411bc  ldr  w12, [x20, #0x424]    ; the alternative source
 *   40f411c0  sub  w12, w12, #1
 *   40f411c4  cmp  w12, #4
 *   40f411c8  csel w9, w12, w9, lo       ; below 4 (unsigned) wins
 *   40f411cc  b    40f411d4
 *   40f411d0  ldr  w9, [x26, #0xd8]      ; the frame word 1 source
 *   40f411d4  cmp  w9, #2                ; clamp the mode to 2
 *   40f411d8  b.hi 40f411e4
 *   40f411dc  mov  w8, #2
 *   40f411e0  lsl  w8, w8, w9            ; the dynamic bit
 *   40f411e4  ldr  x14, 40f41208         ; x14 = 0xA03D49D04
 *   40f411e8  ldr  w9, [x14, #4]         ; the photo mask
 *   40f411ec  ldr  w12, [x14, #8]        ; the video mask
 *   40f411f0  cmp  w24, #0
 *   40f411f4  csel w9, w9, w12, eq       ; w24 == 0 picks photo
 *   40f411f8  tst  w8, w9
 *   40f411fc  csel w11, w10, wzr, ne     ; pass w10 on a hit
 *   40f41200  b    40f18dfc              ; back into stock code
 *
 * Disassembly conclusions (checked against the prior analysis before
 * writing, as the brief requires):
 *
 * - The gate is a ten-leg dispatcher on w0, not only a 0xd compare.
 *   The legs 1, 3, 4, 5, 6, 0xb, 0xc and 0xd produce the constant bits
 *   0x1, 0x10, 0x20, 0x100, 0x400, 0x200, 0x40 and 0x80; w0 above 0xd
 *   (b.hi, unsigned) or matching no leg leaves w8 zero.  Leg 5 needs
 *   w24 == 0 (cbnz w24 skips it); leg 0xb needs w24 == 1 exactly, so
 *   w24 == 2 skips it too.
 * - The prior analysis "[x20,#0xac4] read" is confirmed but
 *   incomplete: the dynamic leg 2 (w0 == 2, w24 == 0) always reads the
 *   caller frame word [sp,#0xa4] as well, then selects the mode word
 *   between three sources: [x20+0xac4] directly for any frame word
 *   other than 1 and 2; [x26+0xd8] for frame word 1; and [x20+0x424]-1
 *   for frame word 2, winning over the mode word only while unsigned
 *   below 4 (csel lo; the -1 wraps, so [x20+0x424] == 0 keeps the mode
 *   word).  A mode above 2 leaves w8 zero (b.hi past the shift), so
 *   the dynamic bit is one of 0x2, 0x4, 0x8.
 * - The mask base 0xA03D49D04 arrives through the island's own
 *   PC-relative literal at 0x40F41208, the eight bytes right after the
 *   exit branch.  This unit carries the same value as its own pool
 *   literal (the assembler merges the seeding's and the gate's loads
 *   into one pool quad), and the magic word rides a 4-byte pool entry
 *   beside it.
 * - The mask pair is +4 photo and +8 video; w24 == 0 selects the photo
 *   word.  The verdict is tst w8, mask then csel w11, w10, wzr: w11
 *   keeps w10 on a hit and becomes zero on a miss.  w10 itself passes
 *   through untouched.
 * - The exit branch reaches 0x40F18DFC, 0x20 past the 0x40F18DDC patch
 *   word that branches in, well inside the linker relocation window.
 * - The island is a leaf: no frame, no calls, no memory writes.  It
 *   writes w8, w9, w11, w12 and x14 only.
 * - Bit map against the upstream defaults: the photo default 0x5F0
 *   covers the legs {3, 4, 5, 6, 0xc, 0xd} and the video default 0x6F0
 *   adds leg 0xb; neither enables leg 1 nor the dynamic leg 2.  The
 *   defaults are the upstream template values, not a local choice.
 *
 * The in-gate mask seeding (design 4.4) is the one designed behavior
 * with no oracle counterpart.  At the very top of the entry the gate
 * reads the marker word at 0xA03D49D04 and compares it with the magic
 * 0x3146415A (the upstream template magic).  On a mismatch it writes
 * the photo default 0x5F0 at +4 and the video default 0x6F0 at +8
 * first and the marker last, so an interruption leaves at most a
 * missing marker and the next entry self-heals.  On a match nothing is
 * stored, so a user who turned every mode off keeps that state.  The
 * seeding uses x9, w12 and w8, three registers the gate overwrites
 * before any read, so a magic-present run is register-identical to the
 * oracle.  The store targets are the settings-block RAM record
 * 0xA03D49D04 family, not code-cave bytes, and the values re-seed
 * idempotently whenever an earlier seed was lost.
 *
 * The translation below is instruction-for-instruction: same register
 * roles, same dispatch shape, same literals.  The unit sits at
 * 0x401B2000 while the island sat at 0x40F41100, so the compiled bytes
 * differ from the oracle island in the branch immediate fields and in
 * the seeding prefix and pool.  The differential proof in
 * tests/test_spaf_diff_gate.py is the acceptance gate.
 */

.text
.balign 16
.global spaf_gate
spaf_gate:
    /* In-gate mask seeding (new behavior, no oracle counterpart):
     * marker absent -> write the defaults, then the marker last. */
    ldr  x9, =0xA03D49D04            // the mask record base
    ldr  w12, =0x3146415A            // the seeded marker (magic)
    ldr  w8, [x9]                     // the current marker word
    cmp  w8, w12
    b.eq 1f                           // marker present: user state stands
    /* Option B store-census fix: the branch above ends the census
     * basic block, so re-materialize the record base here.  The
     * assembler folds this load onto the existing pool quad (the
     * 0xA03D49D04 literal already serves label 12), keeping the unit
     * at 316 B and the behaviour identical. */
    ldr  x9, =0xA03D49D04            // the mask record base, again
    mov  w8, #0x5f0                   // photo mask default
    str  w8, [x9, #4]                 // data first
    mov  w8, #0x6f0                   // video mask default
    str  w8, [x9, #8]                 // data second
    str  w12, [x9]                    // marker LAST: the commit point
1:  /* The engine gate: instruction-for-instruction from 0x40F41100. */
    mov  w8, wzr                      // 40f41100: no state bits yet
    cmp  w0, #0xd                     // 40f41104
    b.hi 12f                          // 40f41108 -> 40f411e4
    cmp  w0, #1                       // 40f4110c
    b.eq 2f                           // 40f41110 -> 40f4115c
    cmp  w0, #2                       // 40f41114
    b.eq 9f                           // 40f41118 -> 40f411a0
    cmp  w0, #3                       // 40f4111c
    b.eq 3f                           // 40f41120 -> 40f41164
    cmp  w0, #4                       // 40f41124
    b.eq 4f                           // 40f41128 -> 40f4116c
    cmp  w0, #5                       // 40f4112c
    b.eq 5f                           // 40f41130 -> 40f41174
    cmp  w0, #6                       // 40f41134
    b.eq 6f                           // 40f41138 -> 40f41180
    cmp  w0, #0xb                     // 40f4113c
    b.eq 7f                           // 40f41140 -> 40f41188
    cmp  w0, #0xc                     // 40f41144
    b.eq 8f                           // 40f41148 -> 40f41198
    cmp  w0, #0xd                     // 40f4114c
    b.ne 12f                          // 40f41150 -> 40f411e4
    mov  w8, #0x80                    // 40f41154: w0 == 0xd
    b    12f                          // 40f41158
2:  mov  w8, #1                       // 40f4115c: w0 == 1
    b    12f                          // 40f41160
3:  mov  w8, #0x10                    // 40f41164: w0 == 3
    b    12f                          // 40f41168
4:  mov  w8, #0x20                    // 40f4116c: w0 == 4
    b    12f                          // 40f41170
5:  cbnz w24, 12f                     // 40f41174: w0 == 5, w24 skips it
    mov  w8, #0x100                   // 40f41178
    b    12f                          // 40f4117c
6:  mov  w8, #0x400                   // 40f41180: w0 == 6
    b    12f                          // 40f41184
7:  cmp  w24, #1                      // 40f41188: w0 == 0xb, w24 != 1 skips
    b.ne 12f                          // 40f4118c
    mov  w8, #0x200                   // 40f41190
    b    12f                          // 40f41194
8:  mov  w8, #0x40                    // 40f41198: w0 == 0xc
    b    12f                          // 40f4119c
9:  cbnz w24, 12f                     // 40f411a0: w0 == 2, w24 skips it
    ldr  w9, [x20, #0xac4]            // 40f411a4: the mode word
    ldr  w12, [sp, #0xa4]             // 40f411a8: the caller frame word
    cmp  w12, #1                      // 40f411ac
    b.eq 10f                          // 40f411b0 -> 40f411d0
    cmp  w12, #2                      // 40f411b4
    b.ne 11f                          // 40f411b8 -> 40f411d4
    ldr  w12, [x20, #0x424]           // 40f411bc: the alternative source
    sub  w12, w12, #1                 // 40f411c0
    cmp  w12, #4                      // 40f411c4
    csel w9, w12, w9, lo              // 40f411c8: below 4 (unsigned) wins
    b    11f                          // 40f411cc
10: ldr  w9, [x26, #0xd8]             // 40f411d0: the frame word 1 source
11: cmp  w9, #2                       // 40f411d4: clamp the mode to 2
    b.hi 12f                          // 40f411d8
    mov  w8, #2                       // 40f411dc
    lsl  w8, w8, w9                   // 40f411e0: the dynamic bit
12: ldr  x14, =0xA03D49D04            // 40f411e4 (literal was at 40f41208)
    ldr  w9, [x14, #4]                // 40f411e8: the photo mask
    ldr  w12, [x14, #8]               // 40f411ec: the video mask
    cmp  w24, #0                      // 40f411f0
    csel w9, w9, w12, eq              // 40f411f4: w24 == 0 picks photo
    tst  w8, w9                       // 40f411f8
    csel w11, w10, wzr, ne            // 40f411fc: pass w10 on a hit
    b    original_40f18dfc            // 40f41200: back into stock code
