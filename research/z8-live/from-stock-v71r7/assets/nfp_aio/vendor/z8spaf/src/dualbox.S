/* spaf-dualbox: the SP AF dual-box stub, native rewrite (first SP AF unit).
 *
 * SPECS 'spaf-dualbox' (z8patch/compiled.py) places this unit at
 * 0x401E5D50 with limit 0x401E5DB0 -- the 96-byte island window of the
 * arena code cave region.  Task 10 emits the entry branch
 * 0x403852C4 -> 0x401E5D50, replacing the stock stub call site; the
 * entry symbol spaf_dualbox therefore sits exactly at the unit base.
 *
 * The oracle is the original island at arena+0x1D50 of the pinned v36-lite
 * arena image (z8spaf/data/oracle/arena-v35.bin).  Its full disassembly
 * (capstone, VA 0x401E5D50):
 *
 *   401e5d50  stp  x9, x10, [sp, #-0x20]!     ; save x9/x10, 0x20 frame
 *   401e5d54  str  x11, [sp, #0x10]           ; save x11
 *   401e5d58  mov  w9, #0x11
 *   401e5d5c  cmp  w8, w9
 *   401e5d60  b.eq 401e5d70                   ; w8 == 0x11: check descriptor
 *   401e5d64  mov  w9, #0x13
 *   401e5d68  cmp  w8, w9
 *   401e5d6c  b.ne 401e5da0                   ; w8 != 0x13: skip box path
 *   401e5d70  ldr  w9, [x23, #0x48]           ; single-point mode word
 *   401e5d74  cmp  w9, #1
 *   401e5d78  b.ne 401e5da0                   ; not mode 1: skip box path
 *   401e5d7c  mov  w8, #6                     ; route to combo element handler
 *   401e5d80  mov  x10, #0x7884               ; x10 = 0xA03227884
 *   401e5d84  movk x10, #0x322, lsl #16
 *   401e5d88  movk x10, #0xa, lsl #32
 *   401e5d8c  ldr  w11, [x23, #0xa0]          ; box command word
 *   401e5d90  str  w11, [x10]
 *   401e5d94  ldr  w11, [x23, #0xa4]          ; box data word
 *   401e5d98  str  w11, [x10, #8]             ; 0xA0322788C
 *   401e5d9c  dmb  ish                        ; order the mailbox pair
 *   401e5da0  ldr  x11, [sp, #0x10]           ; restore x11
 *   401e5da4  ldp  x9, x10, [sp], #0x20       ; restore x9/x10, drop frame
 *   401e5da8  cmp  w8, #0x13                  ; flags for the continuation
 *   401e5dac  b    0x403852c8                 ; back into stock code
 *
 * Disassembly conclusions (checked against the plan pseudocode before
 * writing, as the brief requires):
 *
 * - The two rectangle words go to the box mailbox registers
 *   0xA03227884 and 0xA0322788C through w11, as 32-bit stores.  x0 and
 *   the upper half of x8 are never loaded from the descriptor: the plan
 *   pseudocode ("fill x0/x8") is wrong on this point, and the task-3
 *   differential test pins the real behavior (x0 passes through
 *   untouched).
 * - The descriptor is read from x23 only.  The stale global at
 *   0xA03227C50 is never referenced; nothing writes R+4.
 * - The gate is w8 0x11 or 0x13 AND [x23+0x48] == 1; on the taken path
 *   w8 becomes 6 (zero-extending x8), on the skip paths w8 survives.
 * - x9/x10/x11 are saved in a 0x20 stack frame and restored; sp ends
 *   where it started, and the epilogue's cmp re-arms NZCV for the stock
 *   code that follows 0x403852C8.
 * - The final branch reaches 0x403852C8 as a plain B with delta
 *   0x19F51C, well inside the linker's original_ relocation window.
 *
 * The translation below is instruction-for-instruction: same registers,
 * same frame, same movz/movk mailbox constant (a literal pool would add
 * pool bytes to a unit whose window is exactly the 24 original words).
 * The compiled bytes are byte-identical to the oracle island; the
 * differential proof in tests/test_spaf_diff_dualbox.py is the
 * acceptance gate either way.
 */

.text
.balign 16
.global spaf_dualbox
spaf_dualbox:
    stp  x9, x10, [sp, #-0x20]!
    str  x11, [sp, #0x10]
    mov  w9, #0x11                 // gate leg 1: single-point AF state 0x11
    cmp  w8, w9
    b.eq 1f
    mov  w9, #0x13                 // gate leg 2: single-point AF state 0x13
    cmp  w8, w9
    b.ne 2f
1:  ldr  w9, [x23, #0x48]          // descriptor from x23: mode word
    cmp  w9, #1
    b.ne 2f
    mov  w8, #6                    // route into the combo element handler
    mov  x10, #0x7884              // x10 = 0xA03227884, box command register
    movk x10, #0x322, lsl #16
    movk x10, #0xa, lsl #32
    ldr  w11, [x23, #0xa0]         // rectangle word 1 -> mailbox, not x0
    str  w11, [x10]
    ldr  w11, [x23, #0xa4]         // rectangle word 2 -> mailbox, not x8
    str  w11, [x10, #8]            // 0xA0322788C, box data register
    dmb  ish                       // the stock stub orders the mailbox pair
2:  ldr  x11, [sp, #0x10]          // restore the caller's x9/x10/x11
    ldp  x9, x10, [sp], #0x20
    cmp  w8, #0x13                 // flags for the stock continuation
    b    original_403852c8         // tail branch back into stock code
