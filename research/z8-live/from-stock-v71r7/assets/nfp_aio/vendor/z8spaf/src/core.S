/* spaf-core: the menu observer core, native rewrite (the fifth and last
 * SP AF assembly unit: the vendored v36-lite core translated
 * instruction-for-instruction).
 *
 * SPECS 'spaf-core' (z8patch/compiled.py) places this unit at
 * 0x401A0000 with limit 0x401A8000 -- the same base the oracle occupies,
 * so every intra-unit address the code hands to the caller (the font
 * profile pointer in x1, the empty-string pointer in *x2, the blr return
 * addresses in x30) keeps its original value.  The nine entries sit at
 * PINNED offsets: +0x00 spaf_menu_page, +0x40 spaf_menu_text, +0xC8
 * spaf_menu_navigate, +0xCC spaf_system_dispatch, +0xD0 spaf_ui_poll,
 * +0xDC spaf_ui_wait, +0xE8 spaf_font_enter, +0x100 spaf_font_leave,
 * +0x110 spaf_font_line_metrics.  The offsets are the contract: the 32
 * stock hook words and the chain patch 0x4032E134 `b 0x401A0040` encode
 * these absolute addresses and stay byte-identical only while they hold.
 * The internal helpers go after +0x120 at the oracle's own offsets so
 * the blr/bl sites keep their original x30 values.
 *
 * The oracle is z8spaf/data/oracle/core-lite.bin, 1,552 B mapped at
 * 0x401A0000.  Full disassembly (capstone, written before this rewrite):
 *
 *   Menu page lookup (+0x00, 16 instructions):
 *   401a0000  cmp  w0, #6                ; the group range
 *   401a0004  b.ls 401a0010              ; group 0..6: lookup
 *   401a0008  mov  x0, xzr               ; out of range: NULL
 *   401a000c  ret
 *   401a0010  and  w8, w1, #0xffff       ; the id's low half
 *   401a0014  mov  x9, #0x50c8
 *   401a0018  lsl  w8, w8, #1
 *   401a001c  movk x9, #0x32b, lsl #16
 *   401a0020  movk x9, #0xa, lsl #32     ; x9 = 0xA032B50C8
 *   401a0024  add  w8, w8, w1, uxth      ; 3*low16(id)
 *   401a0028  ldr  x9, [x9, w0, uxtw #3] ; the group's base record
 *   401a002c  lsl  w8, w8, #5            ; 96*low16(id)
 *   401a0030  cmp  x9, #0
 *   401a0034  add  x8, x9, x8
 *   401a0038  csel x0, xzr, x8, eq       ; NULL base: NULL
 *   401a003c  ret
 *
 *   Menu text resolver (+0x40, 34 instructions):
 *   401a0040  stp  x29, x30, [sp, #-0x30]!
 *   401a0044  stp  x22, x21, [sp, #0x10]
 *   401a0048  mov  x29, sp
 *   401a004c  mov  w22, w1               ; the message id
 *   401a0050  stp  x20, x19, [sp, #0x20]
 *   401a0054  mov  x19, x3               ; the length output pointer
 *   401a0058  mov  x20, x2               ; the string output pointer
 *   401a005c  mov  w21, w0               ; the language
 *   401a0060  bl   401a04cc              ; the message classifier
 *   401a0064  cbnz w0, 401a00b8          ; hit: outputs already written
 *   401a0068  mov  x8, #0xcd5c
 *   401a006c  mov  x9, #0xac38
 *   401a0070  movk x8, #0x281, lsl #16
 *   401a0074  movk x9, #0x2f2, lsl #16
 *   401a0078  movk x8, #0xa, lsl #32     ; x8 = 0xA0281CD5C
 *   401a007c  movk x9, #0xa, lsl #32     ; x9 = 0xA02F2AC38
 *   401a0080  ldr  w8, [x8]              ; the boundary word
 *   401a0084  ldr  x10, [x9, #0x10]      ; [0xA02F2AC48], the lang dir
 *   401a0088  cmp  w8, w22
 *   401a008c  ldr  x8, [x10, w21, sxtw #3]   ; the language's offset table
 *   401a0090  ldr  x9, [x9]              ; [0xA02F2AC38], the pool dir
 *   401a0094  csel w10, w22, wzr, gt     ; limit > id ? id : 0 (signed)
 *   401a0098  add  x8, x8, w10, sxtw #2  ; table + 4*index
 *   401a009c  ldr  x9, [x9, w21, sxtw #3]    ; the language's pool
 *   401a00a0  ldp  w10, w8, [x8]         ; offset, next offset
 *   401a00a4  sxtw x10, w10
 *   401a00a8  add  x9, x9, x10           ; the string
 *   401a00ac  sub  w8, w8, w10           ; next - offset, the length
 *   401a00b0  str  x9, [x20]
 *   401a00b4  str  w8, [x19]
 *   401a00b8  ldp  x20, x19, [sp, #0x20]
 *   401a00bc  ldp  x22, x21, [sp, #0x10]
 *   401a00c0  ldp  x29, x30, [sp], #0x30
 *   401a00c4  ret
 *
 *   The branch-through stubs (+0xC8..+0xE8, 8 instructions):
 *   401a00c8  b    401a0558              ; navigate -> its impl
 *   401a00cc  b    401a0538              ; system dispatch -> its impl
 *   401a00d0  adrp x8, 401a0000
 *   401a00d4  ldr  x1, [x8, #0x5e0]      ; the stock poll function
 *   401a00d8  br   x1
 *   401a00dc  adrp x8, 401a0000
 *   401a00e0  ldr  x0, [x8, #0x5e8]      ; the stock wait function
 *   401a00e4  br   x0
 *
 *   The font entries (+0xE8..+0x12C, 17 instructions):
 *   401a00e8  nop
 *   401a00ec  adr  x1, 401a0578          ; the font profile
 *   401a00f0  mov  x0, xzr               ; the observer scope: absent
 *   401a00f4  mov  x2, xzr
 *   401a00f8  mov  x3, xzr
 *   401a00fc  b    401a012c
 *   401a0100  nop
 *   401a0104  adr  x1, 401a0578
 *   401a0108  mov  x0, xzr
 *   401a010c  b    401a0210
 *   401a0110  mov  x4, x2                ; the dimensions
 *   401a0114  mov  x3, x1                ; the layout
 *   401a0118  nop
 *   401a011c  adr  x1, 401a0578
 *   401a0120  mov  x2, x0                ; the engine
 *   401a0124  mov  x0, xzr
 *   401a0128  b    401a0258
 *
 *   Font enter implementation (+0x12C, 57 instructions; the scope
 *   tracking after the call is dead in the lite core -- x19, the scope,
 *   is always zero -- but carries the full observer shape):
 *   401a012c  stp  x29, x30, [sp, #-0x30]!
 *   401a0130  ldr  x8, [x1]              ; the profile's lock
 *   401a0134  stp  x22, x21, [sp, #0x10]
 *   401a0138  mov  x29, sp
 *   401a013c  stp  x20, x19, [sp, #0x20]
 *   401a0140  mov  x22, x3               ; the request
 *   401a0144  mov  x21, x2               ; the text regions
 *   401a0148  mov  x20, x1               ; the profile
 *   401a014c  mov  x19, x0               ; the scope
 *   401a0150  blr  x8                    ; lock()
 *   401a0154  cbz  x19, 401a0200         ; no scope: skip the observer
 *   401a0158  str  wzr, [x19, #0x18]     ; scope->active = 0
 *   401a015c  cbz  x21, 401a0200
 *   401a0160  cbz  x22, 401a0200
 *   401a0164  ldr  x1, [x22, #0x20]      ; the request's text pointer
 *   401a0168  cbz  x1, 401a0200
 *   401a016c  tbnz w1, #0, 401a0200      ; odd address: skip
 *   401a0170  mov  x0, x21
 *   401a0174  mov  w2, #2
 *   401a0178  mov  x3, xzr
 *   401a017c  bl   401a0360              ; the text-region walker
 *   401a0180  cbz  w0, 401a0200          ; not contained: skip
 *   401a0184  ldr  x8, [x20, #0x10]      ; the engine root pointer
 *   401a0188  ldr  x21, [x8]             ; the engine root
 *   401a018c  cbz  x21, 401a0200
 *   401a0190  ldr  x8, [x19]             ; scope->engine
 *   401a0194  cmp  x8, x21
 *   401a0198  b.ne 401a01a8
 *   401a019c  ldr  x1, [x19, #8]         ; scope->face
 *   401a01a0  cbnz x1, 401a01d0          ; face present: select
 *   401a01a4  b    401a01ac              ; else open one
 *   401a01a8  stp  x21, xzr, [x19]       ; engine, face = root, 0
 *   401a01ac  ldr  x8, [x20, #0x18]      ; the open_font function
 *   401a01b0  ldr  x2, [x20, #0x28]      ; the fallback data
 *   401a01b4  mov  x0, x21
 *   401a01b8  ldr  w3, [x20, #0x30]      ; the fallback bytes
 *   401a01bc  mov  w1, wzr
 *   401a01c0  blr  x8                    ; open_font(root, 0, data, bytes)
 *   401a01c4  mov  x1, x0
 *   401a01c8  str  x0, [x19, #8]         ; scope->face
 *   401a01cc  cbz  x0, 401a01f8          ; no face: error out
 *   401a01d0  ldr  x8, [x21, #0x100]     ; the engine's saved slot
 *   401a01d4  ldr  x9, [x20, #0x20]      ; the select_font function
 *   401a01d8  mov  x0, x21
 *   401a01dc  mov  w2, #3
 *   401a01e0  str  x8, [x19, #0x10]      ; scope->saved
 *   401a01e4  blr  x9                    ; select_font(root, face, 3)
 *   401a01e8  cmp  w0, #0
 *   401a01ec  cset w8, eq
 *   401a01f0  stp  w8, w0, [x19, #0x18]  ; active, error
 *   401a01f4  b    401a0200
 *   401a01f8  mov  w8, #1
 *   401a01fc  str  w8, [x19, #0x1c]      ; error = 1
 *   401a0200  ldp  x20, x19, [sp, #0x20]
 *   401a0204  ldp  x22, x21, [sp, #0x10]
 *   401a0208  ldp  x29, x30, [sp], #0x30
 *   401a020c  ret
 *
 *   Font leave implementation (+0x210, 18 instructions):
 *   401a0210  stp  x29, x30, [sp, #-0x20]!
 *   401a0214  stp  x20, x19, [sp, #0x10]
 *   401a0218  mov  x19, x1               ; the profile
 *   401a021c  mov  x29, sp
 *   401a0220  cbz  x0, 401a0248          ; no scope: just unlock
 *   401a0224  ldr  w8, [x0, #0x18]       ; scope->active
 *   401a0228  mov  x20, x0
 *   401a022c  cbz  w8, 401a0248
 *   401a0230  ldr  x8, [x19, #0x20]      ; the select_font function
 *   401a0234  ldr  x0, [x20]             ; scope->engine
 *   401a0238  mov  w2, #3
 *   401a023c  ldr  x1, [x20, #0x10]      ; scope->saved
 *   401a0240  blr  x8                    ; select_font(engine, saved, 3)
 *   401a0244  stp  wzr, w0, [x20, #0x18] ; active = 0, error = ret
 *   401a0248  ldr  x0, [x19, #8]         ; the profile's unlock
 *   401a024c  ldp  x20, x19, [sp, #0x10]
 *   401a0250  ldp  x29, x30, [sp], #0x20
 *   401a0254  br   x0                    ; unlock(), frame popped
 *
 *   Font line metrics implementation (+0x258, 66 instructions; the
 *   retry body after the cbz x24 is dead in the lite core):
 *   401a0258  sub  sp, sp, #0x60
 *   401a025c  str  x25, [sp, #0x20]
 *   401a0260  ldr  x25, [x1, #0x38]      ; the profile's measure
 *   401a0264  stp  x24, x23, [sp, #0x30]
 *   401a0268  mov  x23, x1               ; the profile
 *   401a026c  mov  x24, x0               ; the scope
 *   401a0270  stp  x22, x21, [sp, #0x40]
 *   401a0274  mov  x22, x2               ; the engine
 *   401a0278  mov  x0, x2
 *   401a027c  mov  x1, x3                ; the layout
 *   401a0280  mov  x2, x4                ; the dimensions
 *   401a0284  stp  x29, x30, [sp, #0x10]
 *   401a0288  stp  x20, x19, [sp, #0x50]
 *   401a028c  add  x29, sp, #0x10
 *   401a0290  mov  x19, x4               ; the dimensions
 *   401a0294  mov  x21, x3               ; the layout
 *   401a0298  blr  x25                   ; measure(engine, layout, dims)
 *   401a029c  mov  w20, w0               ; the stock result
 *   401a02a0  cbz  x24, 401a0340         ; no scope: skip the retry
 *   401a02a4  ldr  w8, [x24, #0x18]
 *   401a02a8  cbz  w8, 401a0340
 *   401a02ac  cbnz w20, 401a0340
 *   401a02b0  cbz  x21, 401a0340
 *   401a02b4  ldr  w8, [x19, #4]         ; dimensions[1]
 *   401a02b8  cbnz w8, 401a0340
 *   401a02bc  ldp  w8, w9, [x21, #0x10]  ; the layout bounds
 *   401a02c0  mov  w10, #0x80000001
 *   401a02c4  mov  w11, #0x7fffffff
 *   401a02c8  stp  w8, w9, [x29, #0x18]  ; saved
 *   401a02cc  add  w9, w9, w10
 *   401a02d0  mov  w10, #2
 *   401a02d4  movk w10, #0x8000, lsl #16
 *   401a02d8  stp  w8, w11, [sp, #8]     ; expanded
 *   401a02dc  cmp  w9, w10
 *   401a02e0  b.lo 401a0340
 *   401a02e4  ldr  x23, [x23, #0x40]     ; the profile's set_layout
 *   401a02e8  add  x2, sp, #8
 *   401a02ec  mov  x0, x21
 *   401a02f0  mov  w1, #1
 *   401a02f4  blr  x23                   ; set(layout, 1, expanded)
 *   401a02f8  cbnz w0, 401a0340
 *   401a02fc  mov  x2, sp
 *   401a0300  mov  x0, x22
 *   401a0304  mov  x1, x21
 *   401a0308  str  xzr, [sp]             ; natural = {0, 0}
 *   401a030c  blr  x25                   ; measure(engine, layout, natural)
 *   401a0310  mov  w22, w0
 *   401a0314  add  x2, x29, #0x18
 *   401a0318  mov  x0, x21
 *   401a031c  mov  w1, #1
 *   401a0320  blr  x23                   ; set(layout, 1, saved)
 *   401a0324  cbnz w22, 401a0340
 *   401a0328  ldr  w8, [sp, #4]          ; natural[1]
 *   401a032c  ldr  w9, [x29, #0x1c]      ; saved[1]
 *   401a0330  cmp  w8, w9
 *   401a0334  b.le 401a0340
 *   401a0338  ldr  w9, [sp]              ; natural[0]
 *   401a033c  stp  w9, w8, [x19]         ; dimensions = natural
 *   401a0340  mov  w0, w20               ; the stock result
 *   401a0344  ldp  x20, x19, [sp, #0x50]
 *   401a0348  ldp  x22, x21, [sp, #0x40]
 *   401a034c  ldr  x25, [sp, #0x20]
 *   401a0350  ldp  x24, x23, [sp, #0x30]
 *   401a0354  ldp  x29, x30, [sp, #0x10]
 *   401a0358  add  sp, sp, #0x60
 *   401a035c  ret
 *
 *   The text-region walker (+0x360, 34 instructions; only the font
 *   enter observer calls it, so it is dead in the lite core):
 *   401a0360  stp  x29, x30, [sp, #-0x30]!
 *   401a0364  str  x21, [sp, #0x10]
 *   401a0368  mov  x29, sp
 *   401a036c  mov  x21, x3               ; the out count
 *   401a0370  stp  x20, x19, [sp, #0x20]
 *   401a0374  mov  x19, x2               ; the span
 *   401a0378  mov  x20, x1               ; the address
 *   401a037c  mov  x8, x0                ; the regions
 *   401a0380  mov  x0, xzr
 *   401a0384  str  wzr, [x29, #0x1c]     ; the hop count
 *   401a0388  cbz  x8, 401a03a0
 *   401a038c  cbz  x19, 401a03a0
 *   401a0390  add  x2, x29, #0x1c
 *   401a0394  mov  x0, x8
 *   401a0398  mov  x1, x20
 *   401a039c  bl   401a03e8              ; the lock-free scanner
 *   401a03a0  cbz  x21, 401a03ac
 *   401a03a4  ldr  w8, [x29, #0x1c]
 *   401a03a8  str  w8, [x21]             ; *out = the hop count
 *   401a03ac  cbz  x0, 401a03d8
 *   401a03b0  ldr  x8, [x0]              ; the node's begin
 *   401a03b4  cmp  x8, x20
 *   401a03b8  b.hi 401a03d4              ; begin > address: outside
 *   401a03bc  ldr  x8, [x0, #8]          ; the node's end
 *   401a03c0  subs x8, x8, x20
 *   401a03c4  b.ls 401a03d4              ; end <= address: outside
 *   401a03c8  cmp  x8, x19               ; end - address vs the span
 *   401a03cc  cset w0, hs
 *   401a03d0  b    401a03d8
 *   401a03d4  mov  w0, wzr
 *   401a03d8  ldp  x20, x19, [sp, #0x20]
 *   401a03dc  ldr  x21, [sp, #0x10]
 *   401a03e0  ldp  x29, x30, [sp], #0x30
 *   401a03e4  ret
 *
 *   The lock-free scanner (+0x3E8, 57 instructions; a lock-free
 *   traversal with marker bits, only the walker calls it):
 *   401a03e8  ldar x9, [x0]
 *   401a03ec  mov  x8, xzr
 *   401a03f0  cbz  x9, 401a0450
 *   401a03f4  tbnz w9, #0, 401a0450
 *   401a03f8  mov  x8, xzr
 *   401a03fc  ldr  w10, [x2]
 *   401a0400  add  w10, w10, #1
 *   401a0404  str  w10, [x2]
 *   401a0408  ldr  w10, [x9, #0x18]      ; the node's shift
 *   401a040c  add  w11, w10, #1
 *   401a0410  lsr  x12, x1, x11
 *   401a0414  cmp  w11, #0x40
 *   401a0418  ldr  x11, [x9, #0x10]      ; the node's prefix
 *   401a041c  csel x12, xzr, x12, eq
 *   401a0420  cmp  x12, x11
 *   401a0424  b.ne 401a0474
 *   401a0428  lsr  x10, x1, x10
 *   401a042c  tbz  w10, #0, 401a0434
 *   401a0430  ldar x8, [x9]
 *   401a0434  and  x10, x10, #1
 *   401a0438  add  x9, x9, x10, lsl #3
 *   401a043c  ldar x9, [x9]              ; the child
 *   401a0440  and  x10, x9, #1
 *   401a0444  cmp  x9, #0
 *   401a0448  ccmp x10, #0, #0, ne
 *   401a044c  b.eq 401a03fc              ; live child: descend
 *   401a0450  cbz  x9, 401a0478
 *   401a0454  and  x0, x9, #0xfffffffffffffffe
 *   401a0458  ldr  w9, [x2]
 *   401a045c  ldr  x10, [x0]             ; the leaf's key
 *   401a0460  add  w9, w9, #1
 *   401a0464  cmp  x10, x1
 *   401a0468  str  w9, [x2]
 *   401a046c  b.hi 401a0478              ; key > address: miss
 *   401a0470  ret                        ; the containing leaf
 *   401a0474  csel x8, x9, x8, hi        ; prefix short of the address
 *   401a0478  cmp  x8, #0
 *   401a047c  cset w9, ne
 *   401a0480  cbz  x8, 401a04ac
 *   401a0484  tbnz w8, #0, 401a04ac
 *   401a0488  ldr  w9, [x2]
 *   401a048c  add  x8, x8, #8
 *   401a0490  add  w9, w9, #1
 *   401a0494  str  w9, [x2]
 *   401a0498  ldar x8, [x8]
 *   401a049c  cmp  x8, #0
 *   401a04a0  cset w9, ne
 *   401a04a4  cbz  x8, 401a04ac
 *   401a04a8  tbz  w8, #0, 401a0488
 *   401a04ac  cbz  w9, 401a04c4
 *   401a04b0  ldr  w9, [x2]
 *   401a04b4  and  x0, x8, #0xfffffffffffffffe
 *   401a04b8  add  w9, w9, #1
 *   401a04bc  str  w9, [x2]
 *   401a04c0  ret
 *   401a04c4  mov  x0, xzr
 *   401a04c8  ret
 *
 *   The message classifier (+0x4CC, 27 instructions):
 *   401a04cc  mov  w8, wzr
 *   401a04d0  cbz  x2, 401a0530          ; null string out: miss
 *   401a04d4  cbz  x3, 401a0530          ; null length out: miss
 *   401a04d8  cmp  w1, #0xc41            ; the title message (oracle: 0xC41; native 0xCB3, see the id note)
 *   401a04dc  b.eq 401a04fc
 *   401a04e0  cmp  w1, #0xc40            ; the subtitle message
 *   401a04e4  b.ne 401a052c              ; neither: miss
 *   401a04e8  nop
 *   401a04ec  adr  x9, 401a05d4          ; the empty string
 *   401a04f0  mov  w8, wzr               ; length 0
 *   401a04f4  str  x9, [x2]
 *   401a04f8  b    401a0520
 *   401a04fc  mov  w8, #0xaa00
 *   401a0500  cmp  w0, #8                ; the language
 *   401a0504  mov  w10, #0x14            ; 20
 *   401a0508  movk w8, #0x4327, lsl #16  ; 0x4327AA00
 *   401a050c  orr  x9, x8, #0x40         ; 0x4327AA40
 *   401a0510  csel x8, x9, x8, eq        ; the title string
 *   401a0514  mov  w9, #0x40             ; 64
 *   401a0518  str  x8, [x2]
 *   401a051c  csel w8, w10, w9, eq       ; the title length
 *   401a0520  str  w8, [x3]
 *   401a0524  mov  w8, #1                ; hit
 *   401a0528  b    401a0530
 *   401a052c  mov  w8, wzr               ; miss
 *   401a0530  mov  w0, w8
 *   401a0534  ret
 *
 *   The dispatch and navigate implementations (+0x538 and +0x558, 6
 *   instructions each, their pool words interleaved).  Each one redoes
 *   the prologue of its stock function: the four instructions at +0x538
 *   are byte-identical to the stock dispatcher's function entry
 *   0x40D60EC8, the four at +0x558 to the stock navigate's function
 *   entry 0x403AF53C, and each pool word holds the matching body entry
 *   (0x40D60ED8 and 0x403AF54C, the instruction that follows the
 *   replaced prologue).  The stock function pops the frame itself (the
 *   dispatch epilogue 0x40D60FA0..0x40D60FAC, the navigate epilogue
 *   0x403AF680..0x403AF68C), so the original caller returns normally
 *   and sp is unchanged.  Task 10 must place its hook words at the
 *   function entries 0x403AF53C and 0x40D60EC8, replacing exactly these
 *   prologues; hooking one instruction later, at the body entries,
 *   would push each frame twice:
 *   401a0538  stp  x25, x24, [sp, #-0x40]!
 *   401a053c  stp  x23, x22, [sp, #0x10]
 *   401a0540  stp  x21, x20, [sp, #0x20]
 *   401a0544  stp  x19, x30, [sp, #0x30]
 *   401a0548  ldr  x16, 401a0550         ; x16 = 0x40D60ED8
 *   401a054c  br   x16
 *   401a0550  .quad 0x40D60ED8           ; the dispatcher's body entry
 *   401a0558  str  x22, [sp, #-0x30]!
 *   401a055c  stp  x21, x20, [sp, #0x10]
 *   401a0560  stp  x19, x30, [sp, #0x20]
 *   401a0564  mov  w20, w0               ; the event word, for w20
 *   401a0568  ldr  x16, 401a0570         ; x16 = 0x403AF54C
 *   401a056c  br   x16
 *   401a0570  .quad 0x403AF54C           ; the navigate's body entry
 *
 *   The data tail (+0x578..+0x610): the font profile (the Fenestra
 *   fx_z8_font_profile: lock 0x402E5550, unlock 0x402E5564, engine root
 *   0xA02E8CA90, open_font 0x40881888, select_font 0x40880DB8, fallback
 *   data 0x42D93856, fallback bytes 0x29B0D, measure 0x4088C620,
 *   set_layout 0x4088BDAC), the font index metadata head, the SP
 *   message ids (the oracle's {0xC40, 0xC41, 0xC42}; the native unit
 *   carries {0xC40, 0xCB3, 0xC42} after the id move), the empty string
 *   (a UTF-16 NUL) the 0xC40 cell hands out, and the poll and wait
 *   function pointers the two adrp/ldr stubs load.
 *
 * Disassembly conclusions (checked against the listing above and the
 * Fenestra sources before writing, as the brief requires):
 *
 * - The lite core is the full observer family with the state compiled
 *   to absent: every entry that would consult the observer State passes
 *   zero instead (font_enter's x0/x2/x3, font_leave's x0,
 *   font_line_metrics' x0), so the scope-gated bodies are dead code,
 *   translated faithfully but never run.  The live paths are the stock
 *   passthroughs: menu_page's table lookup, menu_text's stock resolver
 *   body with the SP title intercept, the four branch-through stubs and
 *   the font profile calls.
 * - Every stock interaction goes through DATA, never a relocated
 *   symbol: the navigate and dispatch targets come from the pool words
 *   at +0x570/+0x550, the poll and wait functions from +0x5E0/+0x5E8,
 *   and the font API calls from the profile at +0x578.  The unit needs
 *   no original_ symbols at all.
 * - The RAM work tables (spec section 7, the open item):
 *   [0xA02F2AC38] is the pool/blob directory global and [0xA02F2AC48]
 *   the language directory global.  Both are RAM globals beyond the
 *   boot data mirror; the stock firmware writes them through dedicated
 *   setter leaves (the functions at 0x4032E05C and 0x4032E08C, whose
 *   str x0 instructions sit at 0x4032E06C and 0x4032E09C).  Each leaf
 *   has one call site, the bl at 0x403EE45C and the bl at 0x403EE484
 *   (the four-word x0 loads ahead of them start at 0x403EE44C and
 *   0x403EE474), both inside the initializer 0x403EDF3C, which installs
 *   the pair (stock 3.11 values: pool 0x439DAF58, language 0x4327C5A0).
 *   The call chain, as far as the static image shows: the initializer's
 *   only call site is the bl at 0x403FE0F4; the caller 0x403FE0B8 first
 *   tests the one-shot flag [0xA032CFB38] bit 0 (a tbnz skips the call
 *   and the code after it sets the flag); 0x403FE0B8 itself has no
 *   direct callers, only the function-pointer table entry at 0x44C989E8
 *   references it.  That shape matches boot-time initialization, but
 *   the image alone does not prove when the table runs.  The stock
 *   resolver 0x4032E130 reads the same pair and computes the same
 *   outputs through different code: its body 0x4032E130..0x4032E198 is
 *   26 instructions on x8/x9/x10, the core's miss path (+0x68..+0xB4,
 *   20 instructions) keeps its arguments in w21/w22/x19/x20 from the
 *   prologue, so the results are equal, the code is not.  The core
 *   never writes either global.
 * - [0xA0281CD5C], the boundary word the clamp compares the message id
 *   against, lives inside the boot data mirror (RAM 0xA02808000 mirrors
 *   the firmware image at package offset 0x4B13000) and carries the
 *   static image value 0xFFFF, "no limit".  A stock setter exists with
 *   function entry 0x4032DAC4: it branches on w0, so the arm at
 *   0x4032DAD0 writes w1 to 0xA0281CD5C and the arm at 0x4032DAE4
 *   writes w1 to 0xA0281CD58, both joining at the str w1,[x8] at
 *   0x4032DAF4, and any other w0 returns without writing.  No bl or b
 *   in the 3.11 image reaches the entry, so the word keeps its
 *   boot-copied value in practice.  The core only reads it.  The design
 *   document's 0xA02FF2AC38/0xA02FF2AB70 spellings are typos: the real
 *   struct is 0xA02F2AC38 (the 2026-12-03
 *   overlay design has it right), and 0xA02F2AB70 is the menu system's
 *   current-title-row tracker (writer 0x4032DAFC via the tail branches
 *   at 0x403EE644/0x403F2C1C, getter 0x4032DB54), which the core never
 *   touches.  The core reads exactly three RAM words:
 *   [0xA0281CD5C], [0xA02F2AC38] and [0xA02F2AC38+0x10]; its only
 *   non-stack stores are the x2 and x3 outputs.  The RAM tables are
 *   inputs, never outputs, of the core.
 *
 * The translation below is instruction-for-instruction: same register
 * roles, same frames, same internal offsets (the blr sites at +0x150 and
 * +0x298 hand their return addresses to the caller through x30, the
 * profile and empty-string addresses flow out through x1 and *x2, so
 * the intra-unit layout is part of the contract).  Two encoding changes
 * only: the two adrp instructions at +0xD0/+0xDC become
 * movz x8,#0x401a,lsl#16 -- the linker relocates nothing but branches,
 * and the movz produces the same register value (the unit's own page
 * base 0x401A0000) with the same instruction count, so the following
 * ldr still reads the pool words at +0x5E0/+0x5E8 and the observable
 * state is unchanged.  The acceptance gates in
 * tests/test_spaf_diff_core.py are the differential scenarios and the
 * byte-identity check: the compiled unit must equal the oracle
 * word-for-word, the exempted words alone excepted (the adrp pair
 * above, plus the two id-move words of the note below).
 *
 * The title message id move (2026-12-06, the second deliberate
 * divergence): the SP page title rode message 0xC41 (decimal 3137),
 * which opengate-nraw owns as its first string id, so on a real camera
 * the N-RAW 3:2 image-size page's first row showed the SP title text.
 * The native unit compares 0xCB3 (decimal 3251) instead -- past the
 * highest registered string id 3250, free in both the six-group and the
 * seven-group table shapes -- in the classifier cmp at +0x4D8, and the
 * data-tail id word at +0x5CC follows it.  0xC40 (3136, the stock empty
 * string) and 0xC42 stay: nothing requests 0xC40 from the feature
 * tables and 0xC42 is not an intercept.  The paired scenarios of
 * tests/test_spaf_diff_core.py prove the oracle's 0xC41 hit and the
 * unit's 0xCB3 hit produce the same outputs, and both crossed ids fall
 * through as misses.
 */

.text
.balign 16

/* +0x00: the page-record lookup (fx_z8_menu_page's stock tail). */
.global spaf_menu_page
spaf_menu_page:
    cmp   w0, #6                       // 401a0000: the group range
    b.ls  .Lpage_lookup                // 401a0004 -> 401a0010
    mov   x0, xzr                      // 401a0008: out of range: NULL
    ret                                // 401a000c
.Lpage_lookup:
    and   w8, w1, #0xffff              // 401a0010: the id's low half
    mov   x9, #0x50c8                  // 401a0014
    lsl   w8, w8, #1                   // 401a0018
    movk  x9, #0x32b, lsl #16          // 401a001c
    movk  x9, #0xa, lsl #32            // 401a0020: x9 = 0xA032B50C8
    add   w8, w8, w1, uxth             // 401a0024: 3*low16(id)
    ldr   x9, [x9, w0, uxtw #3]        // 401a0028: the group's base
    lsl   w8, w8, #5                   // 401a002c: 96*low16(id)
    cmp   x9, #0                       // 401a0030
    add   x8, x9, x8                   // 401a0034
    csel  x0, xzr, x8, eq              // 401a0038: NULL base: NULL
    ret                                // 401a003c

/* +0x40: the string resolver with the SP title intercept. */
.global spaf_menu_text
spaf_menu_text:
    stp   x29, x30, [sp, #-0x30]!      // 401a0040
    stp   x22, x21, [sp, #0x10]        // 401a0044
    mov   x29, sp                      // 401a0048
    mov   w22, w1                      // 401a004c: the message id
    stp   x20, x19, [sp, #0x20]        // 401a0050
    mov   x19, x3                      // 401a0054: the length out
    mov   x20, x2                      // 401a0058: the string out
    mov   w21, w0                      // 401a005c: the language
    bl    .Lspaf_message_classify      // 401a0060 (was bl 401a04cc)
    cbnz  w0, .Ltext_done              // 401a0064: hit: outputs written
    mov   x8, #0xcd5c                  // 401a0068
    mov   x9, #0xac38                  // 401a006c
    movk  x8, #0x281, lsl #16          // 401a0070
    movk  x9, #0x2f2, lsl #16          // 401a0074
    movk  x8, #0xa, lsl #32            // 401a0078: x8 = 0xA0281CD5C
    movk  x9, #0xa, lsl #32            // 401a007c: x9 = 0xA02F2AC38
    ldr   w8, [x8]                     // 401a0080: the boundary word
    ldr   x10, [x9, #0x10]             // 401a0084: [0xA02F2AC48], lang dir
    cmp   w8, w22                      // 401a0088
    ldr   x8, [x10, w21, sxtw #3]      // 401a008c: the offset table
    ldr   x9, [x9]                     // 401a0090: [0xA02F2AC38], pool dir
    csel  w10, w22, wzr, gt            // 401a0094: limit > id ? id : 0
    add   x8, x8, w10, sxtw #2         // 401a0098: table + 4*index
    ldr   x9, [x9, w21, sxtw #3]       // 401a009c: the pool
    ldp   w10, w8, [x8]                // 401a00a0: offset, next offset
    sxtw  x10, w10                     // 401a00a4
    add   x9, x9, x10                  // 401a00a8: the string
    sub   w8, w8, w10                  // 401a00ac: the length
    str   x9, [x20]                    // 401a00b0
    str   w8, [x19]                    // 401a00b4
.Ltext_done:
    ldp   x20, x19, [sp, #0x20]        // 401a00b8
    ldp   x22, x21, [sp, #0x10]        // 401a00bc
    ldp   x29, x30, [sp], #0x30        // 401a00c0
    ret                                // 401a00c4

/* +0xC8: the navigate stub. */
.global spaf_menu_navigate
spaf_menu_navigate:
    b     .Lnavigate_impl              // 401a00c8 (was b 401a0558)

/* +0xCC: the system dispatch stub. */
.global spaf_system_dispatch
spaf_system_dispatch:
    b     .Lsystem_impl                // 401a00cc (was b 401a0538)

/* +0xD0: the poll trampoline.  The oracle's adrp becomes movz (the
 * linker relocates branches only): same value, same instruction count,
 * and the ldr still reads the pool word at +0x5E0. */
.global spaf_ui_poll
spaf_ui_poll:
    movz  x8, #0x401a, lsl #16         // 401a00d0: x8 = 0x401A0000
    ldr   x1, [x8, #0x5e0]             // 401a00d4: the stock poll fn
    br    x1                           // 401a00d8

/* +0xDC: the wait trampoline (same adrp-to-movz change). */
.global spaf_ui_wait
spaf_ui_wait:
    movz  x8, #0x401a, lsl #16         // 401a00dc: x8 = 0x401A0000
    ldr   x0, [x8, #0x5e8]             // 401a00e0: the stock wait fn
    br    x0                           // 401a00e4

/* +0xE8: the font enter entry (the scope is compiled to absent). */
.global spaf_font_enter
spaf_font_enter:
    nop                                // 401a00e8
    adr   x1, .Lspaf_font_profile      // 401a00ec (adr 401a0578)
    mov   x0, xzr                      // 401a00f0
    mov   x2, xzr                      // 401a00f4
    mov   x3, xzr                      // 401a00f8
    b     .Lfont_enter_impl            // 401a00fc (was b 401a012c)

/* +0x100: the font leave entry. */
.global spaf_font_leave
spaf_font_leave:
    nop                                // 401a0100
    adr   x1, .Lspaf_font_profile      // 401a0104
    mov   x0, xzr                      // 401a0108
    b     .Lfont_leave_impl            // 401a010c (was b 401a0210)

/* +0x110: the font line metrics entry (the register shuffle: the
 * caller's x0/x1/x2 become the implementation's x2/x3/x4). */
.global spaf_font_line_metrics
spaf_font_line_metrics:
    mov   x4, x2                       // 401a0110: the dimensions
    mov   x3, x1                       // 401a0114: the layout
    nop                                // 401a0118
    adr   x1, .Lspaf_font_profile      // 401a011c
    mov   x2, x0                       // 401a0120: the engine
    mov   x0, xzr                      // 401a0124
    b     .Lfont_line_metrics_impl     // 401a0128 (was b 401a0258)

/* +0x12C: the font enter implementation (fx_native_font_enter). */
.Lfont_enter_impl:
    stp   x29, x30, [sp, #-0x30]!      // 401a012c
    ldr   x8, [x1]                     // 401a0130: the profile's lock
    stp   x22, x21, [sp, #0x10]        // 401a0134
    mov   x29, sp                      // 401a0138
    stp   x20, x19, [sp, #0x20]        // 401a013c
    mov   x22, x3                      // 401a0140: the request
    mov   x21, x2                      // 401a0144: the text regions
    mov   x20, x1                      // 401a0148: the profile
    mov   x19, x0                      // 401a014c: the scope
    blr   x8                           // 401a0150: lock()
    cbz   x19, .Lfont_enter_done       // 401a0154: no scope: skip
    str   wzr, [x19, #0x18]            // 401a0158: active = 0
    cbz   x21, .Lfont_enter_done       // 401a015c
    cbz   x22, .Lfont_enter_done       // 401a0160
    ldr   x1, [x22, #0x20]             // 401a0164: the request's text
    cbz   x1, .Lfont_enter_done        // 401a0168
    tbnz  w1, #0, .Lfont_enter_done    // 401a016c: odd address: skip
    mov   x0, x21                      // 401a0170
    mov   w2, #2                       // 401a0174
    mov   x3, xzr                      // 401a0178
    bl    .Lspaf_region_walker         // 401a017c (was bl 401a0360)
    cbz   w0, .Lfont_enter_done        // 401a0180: not contained
    ldr   x8, [x20, #0x10]             // 401a0184: the engine root ptr
    ldr   x21, [x8]                    // 401a0188: the engine root
    cbz   x21, .Lfont_enter_done       // 401a018c
    ldr   x8, [x19]                    // 401a0190: scope->engine
    cmp   x8, x21                      // 401a0194
    b.ne  .Lfont_enter_reset           // 401a0198 -> 401a01a8
    ldr   x1, [x19, #8]                // 401a019c: scope->face
    cbnz  x1, .Lfont_enter_select      // 401a01a0 -> 401a01d0
    b     .Lfont_enter_open            // 401a01a4 -> 401a01ac
.Lfont_enter_reset:
    stp   x21, xzr, [x19]              // 401a01a8: engine, face
.Lfont_enter_open:
    ldr   x8, [x20, #0x18]             // 401a01ac: the open_font fn
    ldr   x2, [x20, #0x28]             // 401a01b0: the fallback data
    mov   x0, x21                      // 401a01b4
    ldr   w3, [x20, #0x30]             // 401a01b8: the fallback bytes
    mov   w1, wzr                      // 401a01bc
    blr   x8                           // 401a01c0: open_font(...)
    mov   x1, x0                       // 401a01c4
    str   x0, [x19, #8]                // 401a01c8: scope->face
    cbz   x0, .Lfont_enter_no_face     // 401a01cc -> 401a01f8
.Lfont_enter_select:
    ldr   x8, [x21, #0x100]            // 401a01d0: the saved slot
    ldr   x9, [x20, #0x20]             // 401a01d4: the select_font fn
    mov   x0, x21                      // 401a01d8
    mov   w2, #3                       // 401a01dc
    str   x8, [x19, #0x10]             // 401a01e0: scope->saved
    blr   x9                           // 401a01e4: select_font(...)
    cmp   w0, #0                       // 401a01e8
    cset  w8, eq                       // 401a01ec
    stp   w8, w0, [x19, #0x18]         // 401a01f0: active, error
    b     .Lfont_enter_done            // 401a01f4
.Lfont_enter_no_face:
    mov   w8, #1                       // 401a01f8
    str   w8, [x19, #0x1c]             // 401a01fc: error = 1
.Lfont_enter_done:
    ldp   x20, x19, [sp, #0x20]        // 401a0200
    ldp   x22, x21, [sp, #0x10]        // 401a0204
    ldp   x29, x30, [sp], #0x30        // 401a0208
    ret                                // 401a020c

/* +0x210: the font leave implementation (fx_native_font_leave). */
.Lfont_leave_impl:
    stp   x29, x30, [sp, #-0x20]!      // 401a0210
    stp   x20, x19, [sp, #0x10]        // 401a0214
    mov   x19, x1                      // 401a0218: the profile
    mov   x29, sp                      // 401a021c
    cbz   x0, .Lfont_leave_tail        // 401a0220: no scope: unlock
    ldr   w8, [x0, #0x18]              // 401a0224: active
    mov   x20, x0                      // 401a0228
    cbz   w8, .Lfont_leave_tail        // 401a022c
    ldr   x8, [x19, #0x20]             // 401a0230: the select_font fn
    ldr   x0, [x20]                    // 401a0234: scope->engine
    mov   w2, #3                       // 401a0238
    ldr   x1, [x20, #0x10]             // 401a023c: scope->saved
    blr   x8                           // 401a0240
    stp   wzr, w0, [x20, #0x18]        // 401a0244: active, error
.Lfont_leave_tail:
    ldr   x0, [x19, #8]                // 401a0248: the unlock fn
    ldp   x20, x19, [sp, #0x10]        // 401a024c
    ldp   x29, x30, [sp], #0x20        // 401a0250
    br    x0                           // 401a0254: unlock()

/* +0x258: the line metrics implementation
 * (fx_native_font_line_metrics). */
.Lfont_line_metrics_impl:
    sub   sp, sp, #0x60                // 401a0258
    str   x25, [sp, #0x20]             // 401a025c
    ldr   x25, [x1, #0x38]             // 401a0260: the measure fn
    stp   x24, x23, [sp, #0x30]        // 401a0264
    mov   x23, x1                      // 401a0268: the profile
    mov   x24, x0                      // 401a026c: the scope
    stp   x22, x21, [sp, #0x40]        // 401a0270
    mov   x22, x2                      // 401a0274: the engine
    mov   x0, x2                       // 401a0278
    mov   x1, x3                       // 401a027c: the layout
    mov   x2, x4                       // 401a0280: the dimensions
    stp   x29, x30, [sp, #0x10]        // 401a0284
    stp   x20, x19, [sp, #0x50]        // 401a0288
    add   x29, sp, #0x10               // 401a028c
    mov   x19, x4                      // 401a0290: the dimensions
    mov   x21, x3                      // 401a0294: the layout
    blr   x25                          // 401a0298: measure(...)
    mov   w20, w0                      // 401a029c: the stock result
    cbz   x24, .Lmetrics_done          // 401a02a0: no scope: skip
    ldr   w8, [x24, #0x18]             // 401a02a4
    cbz   w8, .Lmetrics_done           // 401a02a8
    cbnz  w20, .Lmetrics_done          // 401a02ac
    cbz   x21, .Lmetrics_done          // 401a02b0
    ldr   w8, [x19, #4]                // 401a02b4: dimensions[1]
    cbnz  w8, .Lmetrics_done           // 401a02b8
    ldp   w8, w9, [x21, #0x10]         // 401a02bc: the layout bounds
    mov   w10, #0x80000001             // 401a02c0 (was mov w10,
                                       //  #-0x7fffffff, the ORR form)
    mov   w11, #0x7fffffff             // 401a02c4 (the MOVN form)
    stp   w8, w9, [x29, #0x18]         // 401a02c8: saved
    add   w9, w9, w10                  // 401a02cc
    mov   w10, #2                      // 401a02d0
    movk  w10, #0x8000, lsl #16        // 401a02d4
    stp   w8, w11, [sp, #8]            // 401a02d8: expanded
    cmp   w9, w10                      // 401a02dc
    b.lo  .Lmetrics_done               // 401a02e0
    ldr   x23, [x23, #0x40]            // 401a02e4: the set_layout fn
    add   x2, sp, #8                   // 401a02e8
    mov   x0, x21                      // 401a02ec
    mov   w1, #1                       // 401a02f0
    blr   x23                          // 401a02f4: set(expanded)
    cbnz  w0, .Lmetrics_done           // 401a02f8
    mov   x2, sp                       // 401a02fc
    mov   x0, x22                      // 401a0300
    mov   x1, x21                      // 401a0304
    str   xzr, [sp]                    // 401a0308: natural = {0, 0}
    blr   x25                          // 401a030c: measure(natural)
    mov   w22, w0                      // 401a0310
    add   x2, x29, #0x18               // 401a0314
    mov   x0, x21                      // 401a0318
    mov   w1, #1                       // 401a031c
    blr   x23                          // 401a0320: set(saved)
    cbnz  w22, .Lmetrics_done          // 401a0324
    ldr   w8, [sp, #4]                 // 401a0328: natural[1]
    ldr   w9, [x29, #0x1c]             // 401a032c: saved[1]
    cmp   w8, w9                       // 401a0330
    b.le  .Lmetrics_done               // 401a0334
    ldr   w9, [sp]                     // 401a0338: natural[0]
    stp   w9, w8, [x19]                // 401a033c: dims = natural
.Lmetrics_done:
    mov   w0, w20                      // 401a0340: the stock result
    ldp   x20, x19, [sp, #0x50]        // 401a0344
    ldp   x22, x21, [sp, #0x40]        // 401a0348
    ldr   x25, [sp, #0x20]             // 401a034c
    ldp   x24, x23, [sp, #0x30]        // 401a0350
    ldp   x29, x30, [sp, #0x10]        // 401a0354
    add   sp, sp, #0x60                // 401a0358
    ret                                // 401a035c

/* +0x360: the text-region walker (only the font enter observer body
 * calls it, so it is dead in the lite core). */
.Lspaf_region_walker:
    stp   x29, x30, [sp, #-0x30]!      // 401a0360
    str   x21, [sp, #0x10]             // 401a0364
    mov   x29, sp                      // 401a0368
    mov   x21, x3                      // 401a036c: the out count
    stp   x20, x19, [sp, #0x20]        // 401a0370
    mov   x19, x2                      // 401a0374: the span
    mov   x20, x1                      // 401a0378: the address
    mov   x8, x0                       // 401a037c: the regions
    mov   x0, xzr                      // 401a0380
    str   wzr, [x29, #0x1c]            // 401a0384: the hop count
    cbz   x8, .Lwalker_count           // 401a0388
    cbz   x19, .Lwalker_count          // 401a038c
    add   x2, x29, #0x1c               // 401a0390
    mov   x0, x8                       // 401a0394
    mov   x1, x20                      // 401a0398
    bl    .Lspaf_lockfree_scan          // 401a039c (was bl 401a03e8)
.Lwalker_count:
    cbz   x21, .Lwalker_check          // 401a03a0
    ldr   w8, [x29, #0x1c]             // 401a03a4
    str   w8, [x21]                    // 401a03a8: *out = the hops
.Lwalker_check:
    cbz   x0, .Lwalker_out             // 401a03ac: null node (x0 = 0)
    ldr   x8, [x0]                     // 401a03b0: the node begin
    cmp   x8, x20                      // 401a03b4
    b.hi  .Lwalker_zero                // 401a03b8
    ldr   x8, [x0, #8]                 // 401a03bc: the node end
    subs  x8, x8, x20                  // 401a03c0
    b.ls  .Lwalker_zero                // 401a03c4
    cmp   x8, x19                      // 401a03c8
    cset  w0, hs                       // 401a03cc
    b     .Lwalker_out                 // 401a03d0
.Lwalker_zero:
    mov   w0, wzr                      // 401a03d4
.Lwalker_out:
    ldp   x20, x19, [sp, #0x20]        // 401a03d8
    ldr   x21, [sp, #0x10]             // 401a03dc
    ldp   x29, x30, [sp], #0x30        // 401a03e0
    ret                                // 401a03e4

/* +0x3E8: the lock-free scanner (the walker's traversal). */
.Lspaf_lockfree_scan:
    ldar  x9, [x0]                     // 401a03e8
    mov   x8, xzr                      // 401a03ec
    cbz   x9, .Lscan_leaf              // 401a03f0 -> 401a0450
    tbnz  w9, #0, .Lscan_leaf          // 401a03f4
    mov   x8, xzr                      // 401a03f8
.Lscan_loop:
    ldr   w10, [x2]                    // 401a03fc
    add   w10, w10, #1                 // 401a0400
    str   w10, [x2]                    // 401a0404
    ldr   w10, [x9, #0x18]             // 401a0408: the node's shift
    add   w11, w10, #1                 // 401a040c
    lsr   x12, x1, x11                 // 401a0410
    cmp   w11, #0x40                   // 401a0414
    ldr   x11, [x9, #0x10]             // 401a0418: the node's prefix
    csel  x12, xzr, x12, eq            // 401a041c
    cmp   x12, x11                     // 401a0420
    b.ne  .Lscan_prefix_miss           // 401a0424 -> 401a0474
    lsr   x10, x1, x10                 // 401a0428
    tbz   w10, #0, .Lscan_child        // 401a042c -> 401a0434
    ldar  x8, [x9]                     // 401a0430
.Lscan_child:
    and   x10, x10, #1                 // 401a0434
    add   x9, x9, x10, lsl #3          // 401a0438
    ldar  x9, [x9]                     // 401a043c: the child
    and   x10, x9, #1                  // 401a0440
    cmp   x9, #0                       // 401a0444
    ccmp  x10, #0, #0, ne              // 401a0448
    b.eq  .Lscan_loop                  // 401a044c: live child: descend
.Lscan_leaf:
    cbz   x9, .Lscan_miss              // 401a0450 -> 401a0478
    and   x0, x9, #0xfffffffffffffffe  // 401a0454: strip the marker
    ldr   w9, [x2]                     // 401a0458
    ldr   x10, [x0]                    // 401a045c: the leaf's key
    add   w9, w9, #1                   // 401a0460
    cmp   x10, x1                      // 401a0464
    str   w9, [x2]                     // 401a0468
    b.hi  .Lscan_miss                  // 401a046c: key > address
    ret                                // 401a0470: the leaf
.Lscan_prefix_miss:
    csel  x8, x9, x8, hi               // 401a0474
.Lscan_miss:
    cmp   x8, #0                       // 401a0478
    cset  w9, ne                       // 401a047c
    cbz   x8, .Lscan_out               // 401a0480 -> 401a04ac
    tbnz  w8, #0, .Lscan_out           // 401a0484
.Lscan_chain:
    ldr   w9, [x2]                     // 401a0488
    add   x8, x8, #8                   // 401a048c
    add   w9, w9, #1                   // 401a0490
    str   w9, [x2]                     // 401a0494
    ldar  x8, [x8]                     // 401a0498
    cmp   x8, #0                       // 401a049c
    cset  w9, ne                       // 401a04a0
    cbz   x8, .Lscan_out               // 401a04a4
    tbz   w8, #0, .Lscan_chain         // 401a04a8
.Lscan_out:
    cbz   w9, .Lscan_null              // 401a04ac -> 401a04c4
    ldr   w9, [x2]                     // 401a04b0
    and   x0, x8, #0xfffffffffffffffe  // 401a04b4
    add   w9, w9, #1                   // 401a04b8
    str   w9, [x2]                     // 401a04bc
    ret                                // 401a04c0
.Lscan_null:
    mov   x0, xzr                      // 401a04c4
    ret                                // 401a04c8

/* +0x4CC: the message classifier (the SP title intercept). */
.Lspaf_message_classify:
    mov   w8, wzr                      // 401a04cc
    cbz   x2, .Lclassify_ret           // 401a04d0: null string out
    cbz   x3, .Lclassify_ret           // 401a04d4: null length out
    cmp   w1, #0xcb3                   // 401a04d8: the title message (moved off 0xC41: opengate-nraw owns 3137)
    b.eq  .Lclassify_title             // 401a04dc
    cmp   w1, #0xc40                   // 401a04e0: the subtitle message
    b.ne  .Lclassify_miss              // 401a04e4
    nop                                // 401a04e8
    adr   x9, .Lspaf_empty_string      // 401a04ec (adr 401a05d4)
    mov   w8, wzr                      // 401a04f0: length 0
    str   x9, [x2]                     // 401a04f4
    b     .Lclassify_out               // 401a04f8 -> 401a0520
.Lclassify_title:
    mov   w8, #0xaa00                  // 401a04fc
    cmp   w0, #8                       // 401a0500: the language
    mov   w10, #0x14                   // 401a0504: 20
    movk  w8, #0x4327, lsl #16         // 401a0508: 0x4327AA00
    orr   x9, x8, #0x40                // 401a050c: 0x4327AA40
    csel  x8, x9, x8, eq               // 401a0510: the title string
    mov   w9, #0x40                    // 401a0514: 64
    str   x8, [x2]                     // 401a0518
    csel  w8, w10, w9, eq              // 401a051c: the title length
.Lclassify_out:
    str   w8, [x3]                     // 401a0520
    mov   w8, #1                       // 401a0524: hit
    b     .Lclassify_ret               // 401a0528
.Lclassify_miss:
    mov   w8, wzr                      // 401a052c
.Lclassify_ret:
    mov   w0, w8                       // 401a0530
    ret                                // 401a0534

/* +0x538: the system dispatch implementation: the stock dispatcher's
 * prologue redone (byte-identical to the function entry 0x40D60EC8 the
 * Task 10 hook words replace), then a jump to the body entry 0x40D60ED8.
 * The stock function pops the 0x40 frame at 0x40D60FA0..0x40D60FAC, so
 * the caller returns normally. */
.Lsystem_impl:
    stp   x25, x24, [sp, #-0x40]!      // 401a0538
    stp   x23, x22, [sp, #0x10]        // 401a053c
    stp   x21, x20, [sp, #0x20]        // 401a0540
    stp   x19, x30, [sp, #0x30]        // 401a0544
    ldr   x16, .Lspaf_system_target    // 401a0548 (was ldr 401a0550)
    br    x16                          // 401a054c
.Lspaf_system_target:
    .quad 0x40D60ED8                   // 401a0550: the body entry

/* +0x558: the navigate implementation: the stock navigate's prologue
 * redone (byte-identical to the function entry 0x403AF53C, including
 * the w20 copy the stock body reads with its cmp w22, w20 at
 * 0x403AF584), then a jump to the body entry 0x403AF54C.  The stock
 * function pops the 0x30 frame at 0x403AF680..0x403AF68C, so the
 * caller returns normally. */
.Lnavigate_impl:
    str   x22, [sp, #-0x30]!           // 401a0558
    stp   x21, x20, [sp, #0x10]        // 401a055c
    stp   x19, x30, [sp, #0x20]        // 401a0560
    mov   w20, w0                      // 401a0564: the event word
    ldr   x16, .Lspaf_navigate_target  // 401a0568 (was ldr 401a0570)
    br    x16                          // 401a056c
.Lspaf_navigate_target:
    .quad 0x403AF54C                   // 401a0570: the body entry

/* +0x578: the font profile (the Fenestra fx_z8_font_profile). */
.Lspaf_font_profile:
    .quad 0x402E5550                   // 401a0578: lock
    .quad 0x402E5564                   // 401a0580: unlock
    .quad 0xA02E8CA90                  // 401a0588: the engine root
    .quad 0x40881888                   // 401a0590: open_font
    .quad 0x40880DB8                   // 401a0598: select_font
    .quad 0x42D93856                   // 401a05a0: the fallback data
    .quad 0x29B0D                      // 401a05a8: the fallback bytes
    .quad 0x4088C620                   // 401a05b0: measure
    .quad 0x4088BDAC                   // 401a05b8: set_layout
    .quad 0x0000000146415438           // 401a05c0: the metadata head
    .word 0x0C40, 0x0CB3, 0x0C42       // 401a05c8: the SP message ids (title moved off 0xC41)
.Lspaf_empty_string:
    .word 0                            // 401a05d4: the UTF-16 NUL
    .word 0x403DBDB4                   // 401a05d8 (inert in the lite)
    .word 0                            // 401a05dc
    .quad 0x403D71D4                   // 401a05e0: the poll target
    .quad 0x403D7350                   // 401a05e8: the wait target
    .quad 0x10                         // 401a05f0 (inert in the lite)
    .quad 0x403DB984                   // 401a05f8 (inert)
    .quad 0x403DBA50                   // 401a0600 (inert)
    .quad 0x00200000                   // 401a0608 (inert)
