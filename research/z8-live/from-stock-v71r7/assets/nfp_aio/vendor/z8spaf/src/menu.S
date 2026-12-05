/* spaf-menu: the checkbox page machinery, native rewrite (the fourth SP
 * AF assembly unit: the toggle/save/refresh flow of Task 6 plus the page
 * entries, the empty callbacks and the span-31 refresh wrapper of Task 7).
 *
 * SPECS 'spaf-menu' (z8patch/compiled.py) places this unit at
 * 0x401AA000 with limit 0x401B2000.  Task 10 re-encodes the four event
 * pointer fields 0x43279FA0/0x4327AFC0/0x4327AA20/0x4327AA60 to the entry
 * symbol spaf_toggle; spaf-menu entries are not offset-pinned (the fields
 * are frozen per recipe, the video-orientation callback-slot mechanism).
 *
 * The oracle is the composed v36-lite flow spread over three places: the
 * toggle island 0x40F4143C..0x40F414F0 of the tail region
 * (z8spaf/data/oracle/tail-region.bin, mapped at 0x40F41028), the save stub
 * at arena+0x3E0 = 0x401E43E0..0x401E4454 of the arena image
 * (z8spaf/data/oracle/arena-v35.bin, mapped at 0x401E4000), and the
 * effective-type refresh island 0x40F41210..0x40F4123C of the tail region.
 * The toggle also calls the row fill 0x40F41394..0x40F4143C, which the two
 * page entry wrappers at 0x40F41338/0x40F41360 call as well; the fill is
 * translated here as a global entry since Task 7 (Task 10 re-encodes the
 * span 27 fields 0x4327A570/0x4327A968 to it).  Task 7 adds the rest of
 * the page machinery from the same tail region: the entry-handler island
 * 0x40F41338..0x40F41394 (the two page entries and the two empty
 * callbacks) and the refresh wrapper island 0x40F41520..0x40F4164C (the
 * 300 B right after the toggle island's five-qword literal pool).
 * Full disassembly (capstone, written before this rewrite):
 *
 *   Toggle island (0x40F4143C, 45 instructions):
 *   40f4143c  stp  x19, x20, [sp, #-0x30]!
 *   40f41440  stp  x21, x22, [sp, #0x10]
 *   40f41444  stp  x23, x30, [sp, #0x20]    ; the caller's x30
 *   40f41448  cbz  x0, 40f414e0             ; no context: skip
 *   40f4144c  ldr  x19, [x0]                ; the row context
 *   40f41450  cbz  x19, 40f414e0
 *   40f41454  ldrh w8, [x19, #0x32]         ; the row id
 *   40f41458  ldrh w9, [x19, #0x58]         ; the sub index
 *   40f4145c  add  w20, w8, w9              ; the table index
 *   40f41460  ldrh w8, [x19, #2]            ; the page kind
 *   40f41464  ldr  x21, 40f414f8            ; x21 = 0xA03D49D04
 *   40f41468  cmp  w8, #0x1ab
 *   40f4146c  b.ne 40f41488
 *   40f41470  cmp  w20, #0xa
 *   40f41474  b.hs 40f414e0                 ; index at or past 10: skip
 *   40f41478  ldr  x22, 40f41500            ; 0x4327A528, photo bits
 *   40f4147c  ldr  x23, 40f41508            ; 0x4327A500, photo compare
 *   40f41480  add  x21, x21, #4             ; the photo mask word
 *   40f41484  b    40f414a4
 *   40f41488  cmp  w8, #0x1b1
 *   40f4148c  b.ne 40f414e0                 ; unknown kind: skip
 *   40f41490  cmp  w20, #7
 *   40f41494  b.hs 40f414e0                 ; index at or past 7: skip
 *   40f41498  ldr  x22, 40f41510            ; 0x4327A92C, video bits
 *   40f4149c  ldr  x23, 40f41518            ; 0x4327A910, video compare
 *   40f414a0  add  x21, x21, #8             ; the video mask word
 *   40f414a4  ldr  x8, [x19, #0x50]         ; the row source block
 *   40f414a8  ldr  x8, [x8, #0x10]          ; the row table base
 *   40f414ac  mov  w9, #0x2c                ; 44, the row record size
 *   40f414b0  umaddl x8, w20, w9, x8        ; base + index*44 (zero-ext)
 *   40f414b4  ldr  w8, [x8, #0x18]          ; the row record word
 *   40f414b8  ldr  w9, [x23, w20, uxtw #2] ; the compare-table word
 *   40f414bc  cmp  w8, w9
 *   40f414c0  b.ne 40f414e0                 ; record mismatch: skip
 *   40f414c4  ldr  w10, [x22, w20, uxtw #2] ; the row's bit
 *   40f414c8  ldr  w11, [x21]               ; the mask word
 *   40f414cc  eor  w11, w11, w10            ; flip the bit
 *   40f414d0  str  w11, [x21]
 *   40f414d4  mov  x0, x19                  ; the fill's argument
 *   40f414d8  bl   40f41394                 ; the row fill
 *   40f414dc  b    401e43e0                 ; into the arena save stub
 *   40f414e0  ldp  x23, x30, [sp, #0x20]    ; the epilogue (skip target)
 *   40f414e4  ldp  x21, x22, [sp, #0x10]
 *   40f414e8  ldp  x19, x20, [sp], #0x30
 *   40f414ec  ret                           ; back to the original caller
 *   40f414f0  b    40f41210                 ; the 4 B return point
 *   ; pool: 40f414f8 = 0xA03D49D04, 40f41500 = 0x4327A528,
 *   ;       40f41508 = 0x4327A500, 40f41510 = 0x4327A92C,
 *   ;       40f41518 = 0x4327A910 (five qwords, shared with the fill)
 *
 *   Row fill (0x40F41394, 42 instructions):
 *   40f41394  stp  x19, x20, [sp, #-0x30]!
 *   40f41398  stp  x21, x22, [sp, #0x10]
 *   40f4139c  stp  x23, x30, [sp, #0x20]
 *   40f413a0  cbz  x0, 40f4142c
 *   40f413a4  mov  x19, x0
 *   40f413a8  ldrh w8, [x19, #2]            ; the page kind again
 *   40f413ac  ldr  x9, 40f414f8             ; x9 = 0xA03D49D04
 *   40f413b0  cmp  w8, #0x1ab
 *   40f413b4  b.ne 40f413cc
 *   40f413b8  ldr  w20, [x9, #4]            ; the photo mask (post-flip)
 *   40f413bc  ldr  x21, 40f41500            ; 0x4327A528, photo bits
 *   40f413c0  ldr  x22, 40f41508            ; 0x4327A500, photo compare
 *   40f413c4  mov  w23, #0xa
 *   40f413c8  b    40f413e4
 *   40f413cc  cmp  w8, #0x1b1
 *   40f413d0  b.ne 40f4142c
 *   40f413d4  ldr  w20, [x9, #8]            ; the video mask (post-flip)
 *   40f413d8  ldr  x21, 40f41510            ; 0x4327A92C, video bits
 *   40f413dc  ldr  x22, 40f41518            ; 0x4327A910, video compare
 *   40f413e0  mov  w23, #7
 *   40f413e4  mov  x9, #0x9b70
 *   40f413e8  movk x9, #0x32f, lsl #16
 *   40f413ec  movk x9, #0xa, lsl #32
 *   40f413f0  add  x9, x9, #0x94            ; x9 = 0xA032F9C04
 *   40f413f4  mov  w10, w23                 ; the loop count
 *   40f413f8  ldr  w11, [x21], #4           ; the row's bit
 *   40f413fc  tst  w20, w11
 *   40f41400  cset w12, ne                  ; 1 when the bit is on
 *   40f41404  str  w12, [x9], #4            ; the checkbox word
 *   40f41408  subs w10, w10, #1
 *   40f4140c  b.ne 40f413f8
 *   40f41410  mov  x0, x19                  ; the row context
 *   40f41414  mov  w1, #0x25                ; the first row message id
 *   40f41418  mov  w2, w23                  ; the row count
 *   40f4141c  mov  x3, x22                  ; the compare table
 *   40f41420  mov  x16, #0x1ce8
 *   40f41424  movk x16, #0x4051, lsl #16    ; x16 = 0x40511CE8
 *   40f41428  blr  x16                      ; the row build
 *   40f4142c  ldp  x23, x30, [sp, #0x20]
 *   40f41430  ldp  x21, x22, [sp, #0x10]
 *   40f41434  ldp  x19, x20, [sp], #0x30
 *   40f41438  ret
 *
 *   Save stub (arena+0x3E0 = 0x401E43E0, 29 instructions, then three nops):
 *   401e43e0  ldr  w9, [x22, w20, uxtw #2] ; the row's bit (bits table!)
 *   401e43e4  ldr  w10, [x21]              ; the flipped mask word
 *   401e43e8  tst  w10, w9
 *   401e43ec  cset w1, ne                  ; the new checkbox state
 *   401e43f0  ldr  w0, [x23, w20, uxtw #2] ; the row id (compare table!)
 *   401e43f4  bl   4050a5f8                ; the row refresh
 *   401e43f8  mov  x9, #0x9d08
 *   401e43fc  movk x9, #0x3d4, lsl #16
 *   401e4400  movk x9, #0xa, lsl #32       ; x9 = 0xA03D49D08 (photo word)
 *   401e4404  cmp  x21, x9                 ; which mask word was flipped?
 *   401e4408  mov  w1, #0x1d76
 *   401e440c  movk w1, #0x200, lsl #16     ; 0x02001D76, photo carrier
 *   401e4410  b.eq 401e441c
 *   401e4414  mov  w1, #0x54b
 *   401e4418  movk w1, #0x200, lsl #16     ; 0x0200054B, video carrier
 *   401e441c  str  w1, [sp, #-0x10]!       ; the carrier slot
 *   401e4420  mov  w0, wzr
 *   401e4424  bl   41014524                ; acquire(0, carrier)
 *   401e4428  cbz  x0, 401e4444            ; no handle: skip the record
 *   401e442c  str  x0, [sp, #8]            ; the handle slot
 *   401e4430  ldr  w1, [sp]                ; the carrier id
 *   401e4434  ldr  w2, [x21]               ; the new mask word
 *   401e4438  bl   4101438c                ; record(handle, carrier, mask)
 *   401e443c  ldr  x0, [sp, #8]
 *   401e4440  bl   41014200                ; push(handle)
 *   401e4444  add  sp, sp, #0x10           ; drop the carrier slot
 *   401e4448  mov  x30, #0x14e0
 *   401e444c  movk x30, #0x40f4, lsl #16   ; x30 = 0x40F414E0 (!)
 *   401e4450  b    40f414f0                ; the return point
 *
 *   Refresh island (0x40F41210, 11 instructions):
 *   40f41210  stp  x29, x30, [sp, #-0x20]!
 *   40f41214  mov  x29, sp
 *   40f41218  mov  w8, #0x21f6
 *   40f4121c  movk w8, #0x400, lsl #16     ; w8 = 0x040021F6
 *   40f41220  str  w8, [sp, #0x10]         ; the argument word
 *   40f41224  mov  w0, #1
 *   40f41228  add  x1, sp, #0x10           ; its address
 *   40f4122c  mov  w2, wzr
 *   40f41230  bl   40ec4e08                ; the effective-type refresh
 *   40f41234  ldp  x29, x30, [sp], #0x20
 *   40f41238  ret
 *
 *   Entry-handler island (0x40F41338, 23 instructions to 0x40F41394):
 *   40f41338  stp  x19, x30, [sp, #-0x10]! ; the photo page entry
 *   40f4133c  mov  x19, x0                 ; the page context
 *   40f41340  mov  w1, #0x350e             ; the photo page id
 *   40f41344  mov  x16, #0x48
 *   40f41348  movk x16, #0x403b, lsl #16   ; x16 = 0x403B0048
 *   40f4134c  blr  x16                     ; the page dispatcher
 *   40f41350  mov  x0, x19                 ; the page context back
 *   40f41354  bl   40f41394                ; the row fill
 *   40f41358  ldp  x19, x30, [sp], #0x10
 *   40f4135c  ret
 *   40f41360  stp  x19, x30, [sp, #-0x10]! ; the video page entry
 *   40f41364  mov  x19, x0                 ; the page context
 *   40f41368  mov  w1, #0x3510             ; the video page id
 *   40f4136c  mov  x16, #0x48
 *   40f41370  movk x16, #0x403b, lsl #16   ; x16 = 0x403B0048
 *   40f41374  blr  x16                     ; the page dispatcher
 *   40f41378  mov  x0, x19                 ; the page context back
 *   40f4137c  bl   40f41394                ; the row fill
 *   40f41380  ldp  x19, x30, [sp], #0x10
 *   40f41384  ret
 *   40f41388  ret                          ; the empty callback
 *   40f4138c  mov  w0, #1                  ; the constant-one callback
 *   40f41390  ret
 *
 *   Refresh wrapper island (0x40F41520, 75 instructions to 0x40F4164C):
 *   40f41520  stp  x19, x20, [sp, #-0x20]!
 *   40f41524  stp  x21, x30, [sp, #0x10]   ; the caller's x30
 *   40f41528  mov  x19, x0                 ; the page context
 *   40f4152c  mov  x16, #0x8d90
 *   40f41530  movk x16, #0x4051, lsl #16   ; x16 = 0x40518D90
 *   40f41534  blr  x16                     ; the whole-page refresh
 *   40f41538  mov  x20, x0                 ; its return is the answer
 *   40f4153c  cbz  x19, 40f4163c           ; no context: skip
 *   40f41540  ldrh w8, [x19, #2]           ; the page kind
 *   40f41544  cmp  w8, #0x17e              ; the span-31 page
 *   40f41548  b.ne 40f4163c                ; another page: skip
 *   40f4154c  mov  x0, x19
 *   40f41550  mov  w1, #0x33a5             ; the first message id
 *   40f41554  mov  w2, #0x4baa             ; the text row argument
 *   40f41558  mov  x16, #0xa6f0
 *   40f4155c  movk x16, #0x4050, lsl #16   ; x16 = 0x4050A6F0
 *   40f41560  blr  x16                     ; the row lookup
 *   40f41564  cbz  x0, 40f41594            ; no row: skip the block
 *   40f41568  mov  x21, x0                 ; the row handle
 *   40f4156c  mov  w1, #0xd8b              ; the first text message
 *   40f41570  mov  x16, #0x645c
 *   40f41574  movk x16, #0x403f, lsl #16   ; x16 = 0x403F645C
 *   40f41578  blr  x16                     ; the row text
 *   40f4157c  mov  x0, x21
 *   40f41580  mov  w1, #0x4000             ; the state word
 *   40f41584  mov  w2, #0x45               ; the first state argument
 *   40f41588  mov  x16, #0x6254
 *   40f4158c  movk x16, #0x403f, lsl #16   ; x16 = 0x403F6254
 *   40f41590  blr  x16                     ; the row state set
 *   40f41594  mov  x0, x19                 ; the second block
 *   40f41598  mov  w1, #0x33a5
 *   40f4159c  mov  w2, #0x4ba7             ; the state row argument
 *   40f415a0  mov  x16, #0xa6f0
 *   40f415a4  movk x16, #0x4050, lsl #16   ; x16 = 0x4050A6F0
 *   40f415a8  blr  x16                     ; the row lookup
 *   40f415ac  cbz  x0, 40f415c4            ; no row: skip the clear
 *   40f415b0  mov  w1, wzr
 *   40f415b4  mov  w2, wzr
 *   40f415b8  mov  x16, #0x17f0
 *   40f415bc  movk x16, #0x403f, lsl #16   ; x16 = 0x403F17F0
 *   40f415c0  blr  x16                     ; the row state clear
 *   40f415c4  mov  x0, x19                 ; the third block
 *   40f415c8  mov  w1, #0x31f3             ; the second message id
 *   40f415cc  mov  w2, #0x4baa             ; the text row argument
 *   40f415d0  mov  x16, #0xa6f0
 *   40f415d4  movk x16, #0x4050, lsl #16   ; x16 = 0x4050A6F0
 *   40f415d8  blr  x16                     ; the row lookup
 *   40f415dc  cbz  x0, 40f4160c            ; no row: skip the block
 *   40f415e0  mov  x21, x0                 ; the row handle
 *   40f415e4  mov  w1, #0xd97              ; the second text message
 *   40f415e8  mov  x16, #0x645c
 *   40f415ec  movk x16, #0x403f, lsl #16   ; x16 = 0x403F645C
 *   40f415f0  blr  x16                     ; the row text
 *   40f415f4  mov  x0, x21
 *   40f415f8  mov  w1, #0x4000             ; the state word
 *   40f415fc  mov  w2, #0x4b               ; the second state argument
 *   40f41600  mov  x16, #0x6254
 *   40f41604  movk x16, #0x403f, lsl #16   ; x16 = 0x403F6254
 *   40f41608  blr  x16                     ; the row state set
 *   40f4160c  mov  x0, x19                 ; the fourth block
 *   40f41610  mov  w1, #0x31f3
 *   40f41614  mov  w2, #0x4ba7             ; the state row argument
 *   40f41618  mov  x16, #0xa6f0
 *   40f4161c  movk x16, #0x4050, lsl #16   ; x16 = 0x4050A6F0
 *   40f41620  blr  x16                     ; the row lookup
 *   40f41624  cbz  x0, 40f4163c            ; no row: skip to the end
 *   40f41628  mov  w1, wzr
 *   40f4162c  mov  w2, wzr
 *   40f41630  mov  x16, #0x17f0
 *   40f41634  movk x16, #0x403f, lsl #16   ; x16 = 0x403F17F0
 *   40f41638  blr  x16                     ; the row state clear
 *   40f4163c  mov  x0, x20                 ; the first call's return
 *   40f41640  ldp  x21, x30, [sp, #0x10]
 *   40f41644  ldp  x19, x20, [sp], #0x20
 *   40f41648  ret                          ; back to the caller
 *
 * Disassembly conclusions (checked against the prior analysis before
 * writing, as the brief requires):
 *
 * - The x30 control flow: the toggle saves the caller's x30 in its 0x30
 *   frame.  The taken path calls the fill (bl, so x30 becomes 0x40F414DC),
 *   the fill returns normally, and the plain branch at 0x40F414DC enters
 *   the arena save stub with the toggle's frame still live and x20/x21/x22/
 *   x23 still carrying the index, the flipped mask word address, the bits
 *   table and the compare table: the stub is a continuation of the toggle,
 *   not an independent function.  The stub's exit rebuilds x30 = 0x40F414E0
 *   (the toggle's epilogue, movz/movk, NOT the refresh), branches through
 *   the 4 B return point 0x40F414F0 (b 0x40F41210) into the refresh, and
 *   the refresh's own ret lands on the epilogue, which restores the
 *   caller's x30 and returns.  Nothing after 0x40F414DC ever reads the
 *   bl's return address; the rebuild is the whole return mechanism.
 * - The gates: null x0, null [x0], a page kind other than 0x1AB/0x1B1, an
 *   index at or past the table bound (unsigned b.hs: 10 photo, 7 video) and
 *   a row record word that differs from the compare word all skip to the
 *   epilogue with nothing called and nothing stored.  On those paths only
 *   the caller-scratch x8 and x9 keep the last loaded values (the record
 *   word and the compare word on the deepest path); x19..x23 are restored
 *   by the epilogue.
 * - The flip: the mask base 0xA03D49D04 arrives through the island's own
 *   pool (0x40F414F8); the photo word is base+4 and the video word base+8;
 *   the bit comes from the bits table indexed by the row id plus the sub
 *   index; the record check reads [[x19+0x50]+0x10 + index*44 + 0x18].
 * - The fill reads the mask AFTER the flip and rewrites the checkbox array
 *   at 0xA032F9C04 (the 0xA032F9B70 record plus 0x94), one word per row,
 *   cset of tst mask,bit, in table order; then it calls the row build
 *   0x40511CE8 through blr x16 with (row context, 0x25, count, compare
 *   table).  x16 keeps 0x40511CE8 into the caller (the register call, not
 *   bl, is what pins x16's final value).
 * - The stub's carrier selection compares x21 (the flip target) with
 *   0xA03D49D08 (the photo word): equal means the photo carrier 0x02001D76,
 *   anything else the video carrier 0x0200054B.  The record value is the
 *   whole new mask word ([x21], 32 bit), not the single bit.  A zero
 *   acquire return skips the record and push entirely (cbz).
 * - The refresh is a plain leaf with a 0x20 frame: the constant 0x040021F6
 *   is stored at [sp+0x10] and its address is the second argument, the
 *   first is 1 and the third 0.  Its ret returns to the rebuilt x30.
 * - The flow writes data only in the toggle (the mask word) and the fill
 *   (the checkbox words); every other write is a stack spill.  The sp
 *   chain on the taken path: 0x30 (toggle) + 0x30 (fill, popped) + 0x10
 *   (carrier slot, popped) + 0x20 (refresh, popped) -> the epilogue
 *   restores the entry sp exactly.
 *
 * Disassembly conclusions for the Task 7 islands (checked against the
 * capstone listing above before writing, as the brief requires):
 *
 * - The page entries are twins: a 0x10 frame holding x19 and the caller's
 *   x30, the incoming page context moved from x0 to x19, a register call
 *   (movz/movk x16, blr) to the page dispatcher 0x403B0048 with the
 *   context still in x0 and w1 carrying the page id (0x350E photo,
 *   0x3510 video -- the dispatcher argument, not the page kind word),
 *   the context restored into x0, then bl into the fill.  The entry never
 *   gates anything itself: the dispatcher runs whatever the context is,
 *   the fill's own kind gates decide whether rows are built, and the
 *   dispatcher's return value dies at the mov x0, x19.  x16 keeps
 *   0x403B0048 when the fill skips, 0x40511CE8 (the fill's row build)
 *   when it runs.
 * - The empty callbacks are a bare ret and a mov w0,#1; ret: no frame, no
 *   calls, no stores, x0 preserved by the first and forced to 1 by the
 *   second.
 * - The refresh wrapper keeps a 0x20 frame (x19, x20, x21, the caller's
 *   x30), calls 0x40518D90 first with the incoming x0 untouched and
 *   returns that call's result from x20 -- every other call's return is
 *   discarded.  The body is gated twice: a null context (cbz x19) and a
 *   page kind other than 0x17E both skip straight to the epilogue, which
 *   leaves x1, x2 and x16 as the caller passed them (x16 still
 *   0x40518D90 from the first call).
 * - The body is four lookup blocks, all shaped the same: lookup
 *   0x4050A6F0 with (context, message id, row argument) -- the pairs
 *   (0x33A5, 0x4BAA), (0x33A5, 0x4BA7), (0x31F3, 0x4BAA) and (0x31F3,
 *   0x4BA7).  Each 0x4BAA hit (a text row) runs the text call 0x403F645C
 *   with w1 = 0xD8B or 0xD97 (x2 still carries the lookup's 0x4BAA) and
 *   the state call 0x403F6254 with (0x4000, 0x45 or 0x4B) on the row
 *   handle saved in x21; each 0x4BA7 hit runs the state clear 0x403F17F0
 *   with (0, 0) straight on the lookup's x0 (no x21 save).  Every stock
 *   call is a register call whose movz/movk x16 survives into the
 *   caller: the final x16 is 0x403F17F0 after a last-block hit,
 *   0x4050A6F0 after a last-block miss.  A zero lookup
 *   return skips its whole block via cbz; nothing is stored anywhere in
 *   the wrapper, so its only memory writes are the four frame spills.
 * - The wrapper has no literal pool: every constant is a movz/movk
 *   immediate, so nothing new joins the pool the toggle and the fill
 *   share.
 *
 * The translation below is instruction-for-instruction: same register
 * roles, same frames, same literals (the five pool qwords move into the
 * unit's own pool), same blr x16 and movz/movk chains (the final x16, x9
 * and w8 values are caller-visible).  Four structural changes stay inside
 * the unit, none observable in calls, stores, final registers, x30 or sp:
 * the branch at 0x40F414DC becomes the internal branch to spaf_save, the
 * stub's rebuilt x30 becomes adr of the unit's own epilogue label (the
 * original movz/movk wrote 0x40F414E0, an absolute address that no longer
 * belongs to the flow), the 4 B return point 0x40F414F0 becomes the direct
 * internal branch to spaf_efftype_refresh, and the two page entries' bl
 * into the fill becomes the internal bl spaf_fill (the fill is a global
 * entry now, but the call stays a plain bl like the original).  The stock
 * calls (0x4050A5F8, 0x41014524, 0x4101438C, 0x41014200, 0x40EC4E08) go
 * through original_ symbols, all within the linker's +-128 MiB window of
 * 0x401AA000; the dispatcher and wrapper calls stay register calls
 * (movz/movk x16 then blr) exactly as the islands wrote them, so their
 * x16 values survive into the caller.  The differential proofs in
 * tests/test_spaf_diff_menu_toggle.py and
 * tests/test_spaf_diff_menu_page.py are the acceptance gates.
 */

.text
.balign 16
.global spaf_toggle
spaf_toggle:
    stp  x19, x20, [sp, #-0x30]!     // 40f4143c: the caller's x19..x23, x30
    stp  x21, x22, [sp, #0x10]       // 40f41440
    stp  x23, x30, [sp, #0x20]       // 40f41444
    cbz  x0, .Ltoggle_done           // 40f41448: no context: skip
    ldr  x19, [x0]                   // 40f4144c: the row context
    cbz  x19, .Ltoggle_done          // 40f41450
    ldrh w8, [x19, #0x32]            // 40f41454: the row id
    ldrh w9, [x19, #0x58]            // 40f41458: the sub index
    add  w20, w8, w9                 // 40f4145c: the table index
    ldrh w8, [x19, #2]               // 40f41460: the page kind
    ldr  x21, =0xA03D49D04           // 40f41464 (literal was at 40f414f8)
    cmp  w8, #0x1ab                  // 40f41468: the photo page
    b.ne .Lvideo_page                // 40f4146c
    cmp  w20, #0xa                   // 40f41470
    b.hs .Ltoggle_done               // 40f41474: index past the table
    ldr  x22, =0x4327A528            // 40f41478: the photo bits
    ldr  x23, =0x4327A500            // 40f4147c: the photo compare values
    add  x21, x21, #4                // 40f41480: the photo mask word
    b    .Lcheck_record              // 40f41484
.Lvideo_page:
    cmp  w8, #0x1b1                  // 40f41488: the video page
    b.ne .Ltoggle_done               // 40f4148c: unknown kind
    cmp  w20, #7                     // 40f41490
    b.hs .Ltoggle_done               // 40f41494: index past the table
    ldr  x22, =0x4327A92C            // 40f41498: the video bits
    ldr  x23, =0x4327A910            // 40f4149c: the video compare values
    add  x21, x21, #8                // 40f414a0: the video mask word
.Lcheck_record:
    ldr  x8, [x19, #0x50]            // 40f414a4: the row source block
    ldr  x8, [x8, #0x10]             // 40f414a8: the row table base
    mov  w9, #0x2c                   // 40f414ac: 44, the row record size
    umaddl x8, w20, w9, x8           // 40f414b0: base + index*44
    ldr  w8, [x8, #0x18]             // 40f414b4: the row record word
    ldr  w9, [x23, w20, uxtw #2]     // 40f414b8: the compare-table word
    cmp  w8, w9                      // 40f414bc
    b.ne .Ltoggle_done               // 40f414c0: record mismatch
    ldr  w10, [x22, w20, uxtw #2]    // 40f414c4: the row's bit
    ldr  w11, [x21]                  // 40f414c8: the mask word
    eor  w11, w11, w10               // 40f414cc: flip the bit
    str  w11, [x21]                  // 40f414d0
    mov  x0, x19                     // 40f414d4: the fill's argument
    bl   spaf_fill                   // 40f414d8 (was bl 0x40f41394)
    b    spaf_save                   // 40f414dc (was b 0x401e43e0)
.Ltoggle_done:                       // == 40f414e0: the epilogue
    ldp  x23, x30, [sp, #0x20]       // 40f414e0
    ldp  x21, x22, [sp, #0x10]       // 40f414e4
    ldp  x19, x20, [sp], #0x30       // 40f414e8
    ret                              // 40f414ec: back to the caller

/* The row fill (the 0x40F41394 translation).  A global entry since
 * Task 7: the two page entries below call it, and Task 10 re-encodes the
 * span 27 fields 0x4327A570/0x4327A968 to this symbol. */
.global spaf_fill
spaf_fill:
    stp  x19, x20, [sp, #-0x30]!     // 40f41394
    stp  x21, x22, [sp, #0x10]       // 40f41398
    stp  x23, x30, [sp, #0x20]       // 40f4139c
    cbz  x0, .Lfill_done             // 40f413a0
    mov  x19, x0                     // 40f413a4
    ldrh w8, [x19, #2]               // 40f413a8: the page kind again
    ldr  x9, =0xA03D49D04            // 40f413ac (literal was at 40f414f8)
    cmp  w8, #0x1ab                  // 40f413b0
    b.ne .Lfill_video                // 40f413b4
    ldr  w20, [x9, #4]               // 40f413b8: the photo mask, post-flip
    ldr  x21, =0x4327A528            // 40f413bc: the photo bits
    ldr  x22, =0x4327A500            // 40f413c0: the photo compare values
    mov  w23, #0xa                   // 40f413c4: ten rows
    b    .Lfill_loop                 // 40f413c8
.Lfill_video:
    cmp  w8, #0x1b1                  // 40f413cc
    b.ne .Lfill_done                 // 40f413d0
    ldr  w20, [x9, #8]               // 40f413d4: the video mask, post-flip
    ldr  x21, =0x4327A92C            // 40f413d8: the video bits
    ldr  x22, =0x4327A910            // 40f413dc: the video compare values
    mov  w23, #7                     // 40f413e0: seven rows
.Lfill_loop:
    mov  x9, #0x9b70                 // 40f413e4: the checkbox record base
    movk x9, #0x32f, lsl #16
    movk x9, #0xa, lsl #32
    add  x9, x9, #0x94               // 40f413f0: x9 = 0xA032F9C04
    mov  w10, w23                    // 40f413f4: the loop count
.Lfill_each:
    ldr  w11, [x21], #4              // 40f413f8: the row's bit
    tst  w20, w11                    // 40f413fc
    cset w12, ne                     // 40f41400: 1 when the bit is on
    str  w12, [x9], #4               // 40f41404: the checkbox word
    subs w10, w10, #1                // 40f41408
    b.ne .Lfill_each                 // 40f4140c
    mov  x0, x19                     // 40f41410: the row context
    mov  w1, #0x25                   // 40f41414: the first row message id
    mov  w2, w23                     // 40f41418: the row count
    mov  x3, x22                     // 40f4141c: the compare table
    mov  x16, #0x1ce8                // 40f41420: the row build
    movk x16, #0x4051, lsl #16       // 40f41424: x16 = 0x40511CE8
    blr  x16                         // 40f41428: register call, keeps x16
.Lfill_done:
    ldp  x23, x30, [sp, #0x20]       // 40f4142c
    ldp  x21, x22, [sp, #0x10]       // 40f41430
    ldp  x19, x20, [sp], #0x30       // 40f41434
    ret                              // 40f41438

.global spaf_save
spaf_save:
    ldr  w9, [x22, w20, uxtw #2]     // 401e43e0: the row's bit
    ldr  w10, [x21]                  // 401e43e4: the flipped mask word
    tst  w10, w9                     // 401e43e8
    cset w1, ne                      // 401e43ec: the new checkbox state
    ldr  w0, [x23, w20, uxtw #2]     // 401e43f0: the row id
    bl   original_4050a5f8           // 401e43f4: the row refresh
    mov  x9, #0x9d08                 // 401e43f8: the photo word address
    movk x9, #0x3d4, lsl #16
    movk x9, #0xa, lsl #32           // 401e4400: x9 = 0xA03D49D08
    cmp  x21, x9                     // 401e4404: which mask word?
    mov  w1, #0x1d76                 // 401e4408: the photo carrier
    movk w1, #0x200, lsl #16
    b.eq .Lcarrier                   // 401e4410
    mov  w1, #0x54b                  // 401e4414: the video carrier
    movk w1, #0x200, lsl #16
.Lcarrier:
    str  w1, [sp, #-0x10]!           // 401e441c: the carrier slot
    mov  w0, wzr                     // 401e4420
    bl   original_41014524           // 401e4424: acquire(0, carrier)
    cbz  x0, .Ltransaction_done      // 401e4428: no handle: skip
    str  x0, [sp, #8]                // 401e442c: the handle slot
    ldr  w1, [sp]                    // 401e4430: the carrier id
    ldr  w2, [x21]                   // 401e4434: the new mask word
    bl   original_4101438c           // 401e4438: record(handle, carrier, mask)
    ldr  x0, [sp, #8]                // 401e443c
    bl   original_41014200           // 401e4440: push(handle)
.Ltransaction_done:
    add  sp, sp, #0x10               // 401e4444: drop the carrier slot
    adr  x30, .Ltoggle_done          // 401e4448: the rebuilt return (was
                                     //  movz/movk x30 = 0x40F414E0)
    b    spaf_efftype_refresh        // 401e4450 (was b 0x40f414f0, the
                                     //  4 B return point)

.global spaf_efftype_refresh
spaf_efftype_refresh:
    stp  x29, x30, [sp, #-0x20]!     // 40f41210
    mov  x29, sp                     // 40f41214
    mov  w8, #0x21f6                 // 40f41218: the message constant
    movk w8, #0x400, lsl #16         // 40f4121c: w8 = 0x040021F6
    str  w8, [sp, #0x10]             // 40f41220: the argument word
    mov  w0, #1                      // 40f41224
    add  x1, sp, #0x10               // 40f41228: its address
    mov  w2, wzr                     // 40f4122c
    bl   original_40ec4e08           // 40f41230: the effective-type refresh
    ldp  x29, x30, [sp], #0x20       // 40f41234
    ret                              // 40f41238: to the rebuilt x30

/* Task 7: the page machinery, appended after the Task 6 flow.  The two
 * page entries and the two empty callbacks translate the entry-handler
 * island 0x40F41338..0x40F41394, the refresh wrapper translates the
 * island 0x40F41520..0x40F4164C.  Everything is a straight
 * instruction-for-instruction translation: the entries' bl into the fill
 * becomes the internal bl spaf_fill (same opcode, same frame, same
 * register roles), and the wrapper's stock calls stay register calls --
 * movz/movk x16 then blr -- so the last call's x16 value keeps flowing
 * into the caller exactly as the island left it. */

.global spaf_page_entry_photo
spaf_page_entry_photo:
    stp  x19, x30, [sp, #-0x10]!     // 40f41338: the context and the
                                     //  caller's return address
    mov  x19, x0                     // 40f4133c: keep the page context
    mov  w1, #0x350e                 // 40f41340: the photo page id
    mov  x16, #0x48                  // 40f41344: the page dispatcher
    movk x16, #0x403b, lsl #16       // 40f41348: x16 = 0x403B0048
    blr  x16                         // 40f4134c: dispatch(ctx, 0x350E)
    mov  x0, x19                     // 40f41350: the page context back
    bl   spaf_fill                   // 40f41354 (was bl 0x40f41394)
    ldp  x19, x30, [sp], #0x10       // 40f41358
    ret                              // 40f4135c: back to the caller

.global spaf_page_entry_video
spaf_page_entry_video:
    stp  x19, x30, [sp, #-0x10]!     // 40f41360: the context and the
                                     //  caller's return address
    mov  x19, x0                     // 40f41364: keep the page context
    mov  w1, #0x3510                 // 40f41368: the video page id
    mov  x16, #0x48                  // 40f4136c: the page dispatcher
    movk x16, #0x403b, lsl #16       // 40f41370: x16 = 0x403B0048
    blr  x16                         // 40f41374: dispatch(ctx, 0x3510)
    mov  x0, x19                     // 40f41378: the page context back
    bl   spaf_fill                   // 40f4137c (was bl 0x40f41394)
    ldp  x19, x30, [sp], #0x10       // 40f41380
    ret                              // 40f41384: back to the caller

.global spaf_cb_ret
spaf_cb_ret:
    ret                              // 40f41388: the empty callback

.global spaf_cb_one
spaf_cb_one:
    mov  w0, #1                      // 40f4138c: the constant-one callback
    ret                              // 40f41390

.global spaf_refresh_wrapper
spaf_refresh_wrapper:
    stp  x19, x20, [sp, #-0x20]!     // 40f41520: the context, the answer
                                     //  slot, the row handle, the
                                     //  caller's return address
    stp  x21, x30, [sp, #0x10]       // 40f41524
    mov  x19, x0                     // 40f41528: the page context
    mov  x16, #0x8d90                // 40f4152c: the whole-page refresh
    movk x16, #0x4051, lsl #16       // 40f41530: x16 = 0x40518D90
    blr  x16                         // 40f41534
    mov  x20, x0                     // 40f41538: its return is the answer
    cbz  x19, .Lwrap_done            // 40f4153c: no context: skip
    ldrh w8, [x19, #2]               // 40f41540: the page kind
    cmp  w8, #0x17e                  // 40f41544: the span-31 page
    b.ne .Lwrap_done                 // 40f41548: another page: skip
    mov  x0, x19                     // 40f4154c: the first block
    mov  w1, #0x33a5                 // 40f41550
    mov  w2, #0x4baa                 // 40f41554: the text row argument
    mov  x16, #0xa6f0                // 40f41558: the row lookup
    movk x16, #0x4050, lsl #16       // 40f4155c: x16 = 0x4050A6F0
    blr  x16                         // 40f41560
    cbz  x0, .Lwrap_second           // 40f41564: no row: skip the block
    mov  x21, x0                     // 40f41568: the row handle
    mov  w1, #0xd8b                  // 40f4156c: the first text message
    mov  x16, #0x645c                // 40f41570: the row text
    movk x16, #0x403f, lsl #16       // 40f41574: x16 = 0x403F645C
    blr  x16                         // 40f41578
    mov  x0, x21                     // 40f4157c
    mov  w1, #0x4000                 // 40f41580: the state word
    mov  w2, #0x45                   // 40f41584: the first state argument
    mov  x16, #0x6254                // 40f41588: the row state set
    movk x16, #0x403f, lsl #16       // 40f4158c: x16 = 0x403F6254
    blr  x16                         // 40f41590
.Lwrap_second:                       // == 40f41594: the second block
    mov  x0, x19                     // 40f41594
    mov  w1, #0x33a5                 // 40f41598
    mov  w2, #0x4ba7                 // 40f4159c: the state row argument
    mov  x16, #0xa6f0                // 40f415a0: the row lookup
    movk x16, #0x4050, lsl #16       // 40f415a4: x16 = 0x4050A6F0
    blr  x16                         // 40f415a8
    cbz  x0, .Lwrap_third            // 40f415ac: no row: skip the clear
    mov  w1, wzr                     // 40f415b0
    mov  w2, wzr                     // 40f415b4
    mov  x16, #0x17f0                // 40f415b8: the row state clear
    movk x16, #0x403f, lsl #16       // 40f415bc: x16 = 0x403F17F0
    blr  x16                         // 40f415c0
.Lwrap_third:                        // == 40f415c4: the third block
    mov  x0, x19                     // 40f415c4
    mov  w1, #0x31f3                 // 40f415c8: the second message id
    mov  w2, #0x4baa                 // 40f415cc: the text row argument
    mov  x16, #0xa6f0                // 40f415d0: the row lookup
    movk x16, #0x4050, lsl #16       // 40f415d4: x16 = 0x4050A6F0
    blr  x16                         // 40f415d8
    cbz  x0, .Lwrap_fourth           // 40f415dc: no row: skip the block
    mov  x21, x0                     // 40f415e0: the row handle
    mov  w1, #0xd97                  // 40f415e4: the second text message
    mov  x16, #0x645c                // 40f415e8: the row text
    movk x16, #0x403f, lsl #16       // 40f415ec: x16 = 0x403F645C
    blr  x16                         // 40f415f0
    mov  x0, x21                     // 40f415f4
    mov  w1, #0x4000                 // 40f415f8: the state word
    mov  w2, #0x4b                   // 40f415fc: the second state argument
    mov  x16, #0x6254                // 40f41600: the row state set
    movk x16, #0x403f, lsl #16       // 40f41604: x16 = 0x403F6254
    blr  x16                         // 40f41608
.Lwrap_fourth:                       // == 40f4160c: the fourth block
    mov  x0, x19                     // 40f4160c
    mov  w1, #0x31f3                 // 40f41610
    mov  w2, #0x4ba7                 // 40f41614: the state row argument
    mov  x16, #0xa6f0                // 40f41618: the row lookup
    movk x16, #0x4050, lsl #16       // 40f4161c: x16 = 0x4050A6F0
    blr  x16                         // 40f41620
    cbz  x0, .Lwrap_done             // 40f41624: no row: skip to the end
    mov  w1, wzr                     // 40f41628
    mov  w2, wzr                     // 40f4162c
    mov  x16, #0x17f0                // 40f41630: the row state clear
    movk x16, #0x403f, lsl #16       // 40f41634: x16 = 0x403F17F0
    blr  x16                         // 40f41638
.Lwrap_done:                         // == 40f4163c: the epilogue
    mov  x0, x20                     // 40f4163c: the first call's return
    ldp  x21, x30, [sp, #0x10]       // 40f41640
    ldp  x19, x20, [sp], #0x20       // 40f41644
    ret                              // 40f41648: back to the caller
