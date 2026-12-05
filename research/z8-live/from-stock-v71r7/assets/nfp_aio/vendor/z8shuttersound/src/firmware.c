/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Unity build of the custom shutter sound unit: one translation unit for the
   z8patch.compiled linker. The unit sits in the code cave at 0x40981000 and
   carries code and read-only constants only.

   The nine vendored mark2 sources under ../firmware stay byte-identical;
   z8shuttersound/source-provenance.json pins their hashes. The entry symbol
   and the one name clash (struct file) are handled here, around the include
   lines.

   The linker places .text.entry first, so the entry stub below is the first
   byte of the unit. */

/* adapter.c defines the unit entry m2_notice_slot. A vendored definition
   cannot carry the entry section attribute, so the definition builds under
   the name m2_notice_slot_impl. The stub in .text.entry forwards the entry
   name. */
#define m2_notice_slot m2_notice_slot_impl
#include "../firmware/adapter.c"
#undef m2_notice_slot

/* Hook assembly, ported from the hooks.S that z8shuttersound/builder.py
   generated for the stacked product.

   The stock image branches to each hook_*. The hook saves the registers it
   uses, calls its C function, and restores them. Then one of two paths
   follows. If the C function reports that it handled the call, the hook
   returns. Otherwise the hook runs its replay slot displaced_*: the stock
   instruction that the hook replaced at its stock site, then a jump back
   into the stock code. hook_api is the one exception: it calls its replay
   slot, because the stock function must return to hook_api. Five hooks have
   no handled path and always run their replay slot: hook_pcm,
   hook_composite, hook_cxx_stop, hook_notice_sync_end and
   hook_notice_async_end.

   A replay slot holds zero here, because the repository carries no stock
   instruction bytes. The build refills the ten slots from the user's own
   firmware image and compares the result with the reviewed recipe hash.

   A back-jump names its stock target original_<hex>. The symbol stays
   undefined in this source; the linker resolves it to that absolute address
   and applies its branch-range check. z8videoorientation/src/hooks.S uses
   the same convention. */

/* Entry stub: m2_notice_slot(slot, code, data) forwards to the definition. */
__asm__(
    ".section .text.entry,\"ax\"\n"
    ".globl m2_notice_slot\n"
    "m2_notice_slot:\n"
    "    b m2_notice_slot_impl\n"
);

/* hook_api replaces the function entry at stock 0x40e3133c. The original
   function runs as a call (original_api below, the replay slot of this
   hook), so its return value passes through m2_api_result. A rejected
   request returns 0 to the stock caller. */
__asm__(
    ".section .text.hooks,\"ax\"\n"
    ".globl hook_api\n"
    "hook_api:\n"
    "    sub sp,sp,#96\n"
    "    stp x0,x1,[sp]\n"
    "    stp x2,x3,[sp,#16]\n"
    "    stp x4,x5,[sp,#32]\n"
    "    stp x6,x7,[sp,#48]\n"
    "    str x30,[sp,#64]\n"
    "    mov x0,sp\n"
    "    bl m2_api\n"
    "    cbnz w0,api_rejected\n"
    "    ldp x0,x1,[sp]\n"
    "    ldp x2,x3,[sp,#16]\n"
    "    ldp x4,x5,[sp,#32]\n"
    "    ldp x6,x7,[sp,#48]\n"
    "    bl original_api\n"
    "    str x0,[sp,#72]\n"
    "    mov x0,sp\n"
    "    bl m2_api_result\n"
    "    ldr x0,[sp,#72]\n"
    "    ldr x30,[sp,#64]\n"
    "    add sp,sp,#96\n"
    "    ret\n"
    "api_rejected:\n"
    "    ldr x30,[sp,#64]\n"
    "    add sp,sp,#96\n"
    "    mov w0,wzr\n"
    "    ret\n"
    ".globl original_api\n"
    "original_api:\n"
    "displaced_api:\n"
    "    .inst 0\n"
    "    b original_40e31340\n"
);

/* hook_pcm replaces the instruction at stock 0x40d23c4c. */
__asm__(
    ".section .text.hooks,\"ax\"\n"
    ".globl hook_pcm\n"
    "hook_pcm:\n"
    "    sub sp,sp,#96\n"
    "    stp x0,x1,[sp]\n"
    "    stp x2,x3,[sp,#16]\n"
    "    stp x4,x5,[sp,#32]\n"
    "    stp x6,x7,[sp,#48]\n"
    "    str x30,[sp,#64]\n"
    "    mov x0,sp\n"
    "    bl m2_pcm\n"
    "    ldp x0,x1,[sp]\n"
    "    ldp x2,x3,[sp,#16]\n"
    "    ldp x4,x5,[sp,#32]\n"
    "    ldp x6,x7,[sp,#48]\n"
    "    ldr x30,[sp,#64]\n"
    "    add sp,sp,#96\n"
    "displaced_pcm:\n"
    "    .inst 0\n"
    "    b original_40d23c50\n"
);

/* hook_flags replaces the instruction at stock 0x40f9c5cc. A non-zero result
   from m2_flags means that the C function handled the call; then the hook
   returns without the replay. */
__asm__(
    ".section .text.hooks,\"ax\"\n"
    ".globl hook_flags\n"
    "hook_flags:\n"
    "    stp x0,x30,[sp,#-16]!\n"
    "    bl m2_flags\n"
    "    mov w9,w0\n"
    "    ldp x0,x30,[sp],#16\n"
    "    cbnz w9,1f\n"
    "displaced_flags:\n"
    "    .inst 0\n"
    "    b original_40f9c5d0\n"
    "1:\n"
    "    ret\n"
);

/* hook_terminal replaces the instruction at stock 0x40f9cda0. m2_terminal
   takes the caller address, which is x30 at the stock site. */
__asm__(
    ".section .text.hooks,\"ax\"\n"
    ".globl hook_terminal\n"
    "hook_terminal:\n"
    "    stp x0,x30,[sp,#-16]!\n"
    "    mov x0,x30\n"
    "    bl m2_terminal\n"
    "    mov w9,w0\n"
    "    ldp x0,x30,[sp],#16\n"
    "    cbnz w9,1f\n"
    "displaced_terminal:\n"
    "    .inst 0\n"
    "    b original_40f9cda4\n"
    "1:\n"
    "    ret\n"
);

/* hook_fast_timer replaces the instruction at stock 0x40f9cc64. */
__asm__(
    ".section .text.hooks,\"ax\"\n"
    ".globl hook_fast_timer\n"
    "hook_fast_timer:\n"
    "    stp x0,x30,[sp,#-16]!\n"
    "    bl m2_fast_timer\n"
    "    mov w9,w0\n"
    "    ldp x0,x30,[sp],#16\n"
    "    cbnz w9,1f\n"
    "displaced_fast_timer:\n"
    "    .inst 0\n"
    "    b original_40f9cc68\n"
    "1:\n"
    "    ret\n"
);

/* hook_composite replaces the instruction at stock 0x40f9cfa4. */
__asm__(
    ".section .text.hooks,\"ax\"\n"
    ".globl hook_composite\n"
    "hook_composite:\n"
    "    sub sp,sp,#80\n"
    "    stp x0,x1,[sp]\n"
    "    stp x2,x3,[sp,#16]\n"
    "    stp x4,x5,[sp,#32]\n"
    "    stp x6,x7,[sp,#48]\n"
    "    str x30,[sp,#64]\n"
    "    bl m2_composite\n"
    "    ldp x0,x1,[sp]\n"
    "    ldp x2,x3,[sp,#16]\n"
    "    ldp x4,x5,[sp,#32]\n"
    "    ldp x6,x7,[sp,#48]\n"
    "    ldr x30,[sp,#64]\n"
    "    add sp,sp,#80\n"
    "displaced_composite:\n"
    "    .inst 0\n"
    "    b original_40f9cfa8\n"
);

/* hook_cxx_stop replaces the instruction at stock 0x40f9d00c. */
__asm__(
    ".section .text.hooks,\"ax\"\n"
    ".globl hook_cxx_stop\n"
    "hook_cxx_stop:\n"
    "    sub sp,sp,#80\n"
    "    stp x0,x1,[sp]\n"
    "    stp x2,x3,[sp,#16]\n"
    "    stp x4,x5,[sp,#32]\n"
    "    stp x6,x7,[sp,#48]\n"
    "    str x30,[sp,#64]\n"
    "    bl m2_cxx_stop\n"
    "    ldp x0,x1,[sp]\n"
    "    ldp x2,x3,[sp,#16]\n"
    "    ldp x4,x5,[sp,#32]\n"
    "    ldp x6,x7,[sp,#48]\n"
    "    ldr x30,[sp,#64]\n"
    "    add sp,sp,#80\n"
    "displaced_cxx_stop:\n"
    "    .inst 0\n"
    "    b original_40f9d010\n"
);

/* Callback vector. For audio slot i, m2_api registers notice_slot_i as the
   completion callback. Each thunk moves (code, data) to (w1, x2), sets the
   slot number in w0, and jumps to m2_notice_slot. */
__asm__(
    ".section .text.hooks,\"ax\"\n"
    ".globl notice_slot_0,notice_slot_1,notice_slot_2,notice_slot_3\n"
    ".globl notice_slot_4,notice_slot_5,notice_slot_6,notice_slot_7\n"
    ".globl notice_slot_8,notice_slot_9,notice_slot_10,notice_slot_11\n"
    ".globl notice_slot_12,notice_slot_13,notice_slot_14,notice_slot_15\n"
    ".globl notice_slot_16,notice_slot_17,notice_slot_18,notice_slot_19\n"
    ".globl notice_slot_20,notice_slot_21,notice_slot_22,notice_slot_23\n"
    ".globl notice_slot_24,notice_slot_25,notice_slot_26,notice_slot_27\n"
    ".globl notice_slot_28,notice_slot_29,notice_slot_30,notice_slot_31\n"
    ".globl notice_slot_32,notice_slot_33,notice_slot_34,notice_slot_35\n"
    ".globl notice_slot_36,notice_slot_37,notice_slot_38,notice_slot_39\n"
    ".globl notice_slot_40,notice_slot_41,notice_slot_42,notice_slot_43\n"
    ".globl notice_slot_44,notice_slot_45,notice_slot_46,notice_slot_47\n"
    ".globl notice_slot_48,notice_slot_49,notice_slot_50,notice_slot_51\n"
    ".globl notice_slot_52,notice_slot_53,notice_slot_54,notice_slot_55\n"
    ".globl notice_slot_56,notice_slot_57,notice_slot_58,notice_slot_59\n"
    ".globl notice_slot_60,notice_slot_61,notice_slot_62,notice_slot_63\n"
    "notice_slot_0: mov x2,x1; mov w1,w0; mov w0,#0; b m2_notice_slot\n"
    "notice_slot_1: mov x2,x1; mov w1,w0; mov w0,#1; b m2_notice_slot\n"
    "notice_slot_2: mov x2,x1; mov w1,w0; mov w0,#2; b m2_notice_slot\n"
    "notice_slot_3: mov x2,x1; mov w1,w0; mov w0,#3; b m2_notice_slot\n"
    "notice_slot_4: mov x2,x1; mov w1,w0; mov w0,#4; b m2_notice_slot\n"
    "notice_slot_5: mov x2,x1; mov w1,w0; mov w0,#5; b m2_notice_slot\n"
    "notice_slot_6: mov x2,x1; mov w1,w0; mov w0,#6; b m2_notice_slot\n"
    "notice_slot_7: mov x2,x1; mov w1,w0; mov w0,#7; b m2_notice_slot\n"
    "notice_slot_8: mov x2,x1; mov w1,w0; mov w0,#8; b m2_notice_slot\n"
    "notice_slot_9: mov x2,x1; mov w1,w0; mov w0,#9; b m2_notice_slot\n"
    "notice_slot_10: mov x2,x1; mov w1,w0; mov w0,#10; b m2_notice_slot\n"
    "notice_slot_11: mov x2,x1; mov w1,w0; mov w0,#11; b m2_notice_slot\n"
    "notice_slot_12: mov x2,x1; mov w1,w0; mov w0,#12; b m2_notice_slot\n"
    "notice_slot_13: mov x2,x1; mov w1,w0; mov w0,#13; b m2_notice_slot\n"
    "notice_slot_14: mov x2,x1; mov w1,w0; mov w0,#14; b m2_notice_slot\n"
    "notice_slot_15: mov x2,x1; mov w1,w0; mov w0,#15; b m2_notice_slot\n"
    "notice_slot_16: mov x2,x1; mov w1,w0; mov w0,#16; b m2_notice_slot\n"
    "notice_slot_17: mov x2,x1; mov w1,w0; mov w0,#17; b m2_notice_slot\n"
    "notice_slot_18: mov x2,x1; mov w1,w0; mov w0,#18; b m2_notice_slot\n"
    "notice_slot_19: mov x2,x1; mov w1,w0; mov w0,#19; b m2_notice_slot\n"
    "notice_slot_20: mov x2,x1; mov w1,w0; mov w0,#20; b m2_notice_slot\n"
    "notice_slot_21: mov x2,x1; mov w1,w0; mov w0,#21; b m2_notice_slot\n"
    "notice_slot_22: mov x2,x1; mov w1,w0; mov w0,#22; b m2_notice_slot\n"
    "notice_slot_23: mov x2,x1; mov w1,w0; mov w0,#23; b m2_notice_slot\n"
    "notice_slot_24: mov x2,x1; mov w1,w0; mov w0,#24; b m2_notice_slot\n"
    "notice_slot_25: mov x2,x1; mov w1,w0; mov w0,#25; b m2_notice_slot\n"
    "notice_slot_26: mov x2,x1; mov w1,w0; mov w0,#26; b m2_notice_slot\n"
    "notice_slot_27: mov x2,x1; mov w1,w0; mov w0,#27; b m2_notice_slot\n"
    "notice_slot_28: mov x2,x1; mov w1,w0; mov w0,#28; b m2_notice_slot\n"
    "notice_slot_29: mov x2,x1; mov w1,w0; mov w0,#29; b m2_notice_slot\n"
    "notice_slot_30: mov x2,x1; mov w1,w0; mov w0,#30; b m2_notice_slot\n"
    "notice_slot_31: mov x2,x1; mov w1,w0; mov w0,#31; b m2_notice_slot\n"
    "notice_slot_32: mov x2,x1; mov w1,w0; mov w0,#32; b m2_notice_slot\n"
    "notice_slot_33: mov x2,x1; mov w1,w0; mov w0,#33; b m2_notice_slot\n"
    "notice_slot_34: mov x2,x1; mov w1,w0; mov w0,#34; b m2_notice_slot\n"
    "notice_slot_35: mov x2,x1; mov w1,w0; mov w0,#35; b m2_notice_slot\n"
    "notice_slot_36: mov x2,x1; mov w1,w0; mov w0,#36; b m2_notice_slot\n"
    "notice_slot_37: mov x2,x1; mov w1,w0; mov w0,#37; b m2_notice_slot\n"
    "notice_slot_38: mov x2,x1; mov w1,w0; mov w0,#38; b m2_notice_slot\n"
    "notice_slot_39: mov x2,x1; mov w1,w0; mov w0,#39; b m2_notice_slot\n"
    "notice_slot_40: mov x2,x1; mov w1,w0; mov w0,#40; b m2_notice_slot\n"
    "notice_slot_41: mov x2,x1; mov w1,w0; mov w0,#41; b m2_notice_slot\n"
    "notice_slot_42: mov x2,x1; mov w1,w0; mov w0,#42; b m2_notice_slot\n"
    "notice_slot_43: mov x2,x1; mov w1,w0; mov w0,#43; b m2_notice_slot\n"
    "notice_slot_44: mov x2,x1; mov w1,w0; mov w0,#44; b m2_notice_slot\n"
    "notice_slot_45: mov x2,x1; mov w1,w0; mov w0,#45; b m2_notice_slot\n"
    "notice_slot_46: mov x2,x1; mov w1,w0; mov w0,#46; b m2_notice_slot\n"
    "notice_slot_47: mov x2,x1; mov w1,w0; mov w0,#47; b m2_notice_slot\n"
    "notice_slot_48: mov x2,x1; mov w1,w0; mov w0,#48; b m2_notice_slot\n"
    "notice_slot_49: mov x2,x1; mov w1,w0; mov w0,#49; b m2_notice_slot\n"
    "notice_slot_50: mov x2,x1; mov w1,w0; mov w0,#50; b m2_notice_slot\n"
    "notice_slot_51: mov x2,x1; mov w1,w0; mov w0,#51; b m2_notice_slot\n"
    "notice_slot_52: mov x2,x1; mov w1,w0; mov w0,#52; b m2_notice_slot\n"
    "notice_slot_53: mov x2,x1; mov w1,w0; mov w0,#53; b m2_notice_slot\n"
    "notice_slot_54: mov x2,x1; mov w1,w0; mov w0,#54; b m2_notice_slot\n"
    "notice_slot_55: mov x2,x1; mov w1,w0; mov w0,#55; b m2_notice_slot\n"
    "notice_slot_56: mov x2,x1; mov w1,w0; mov w0,#56; b m2_notice_slot\n"
    "notice_slot_57: mov x2,x1; mov w1,w0; mov w0,#57; b m2_notice_slot\n"
    "notice_slot_58: mov x2,x1; mov w1,w0; mov w0,#58; b m2_notice_slot\n"
    "notice_slot_59: mov x2,x1; mov w1,w0; mov w0,#59; b m2_notice_slot\n"
    "notice_slot_60: mov x2,x1; mov w1,w0; mov w0,#60; b m2_notice_slot\n"
    "notice_slot_61: mov x2,x1; mov w1,w0; mov w0,#61; b m2_notice_slot\n"
    "notice_slot_62: mov x2,x1; mov w1,w0; mov w0,#62; b m2_notice_slot\n"
    "notice_slot_63: mov x2,x1; mov w1,w0; mov w0,#63; b m2_notice_slot\n"
);

/* hook_notice_sync_end and hook_notice_async_end replace the instructions at
   stock 0x40e35420 and 0x40e35590. m2_notice_retired retires the completed
   callback registrations, so that the audio API can reuse their slots; no
   PCM is freed. Then the stock instruction runs. */
__asm__(
    ".section .text.hooks,\"ax\"\n"
    ".globl hook_notice_sync_end\n"
    "hook_notice_sync_end:\n"
    "    stp x0,x30,[sp,#-16]!\n"
    "    bl m2_notice_retired\n"
    "    ldp x0,x30,[sp],#16\n"
    "displaced_notice_sync_end:\n"
    "    .inst 0\n"
    "    b original_40e35424\n"
    ".globl hook_notice_async_end\n"
    "hook_notice_async_end:\n"
    "    stp x0,x30,[sp,#-16]!\n"
    "    bl m2_notice_retired\n"
    "    ldp x0,x30,[sp],#16\n"
    "displaced_notice_async_end:\n"
    "    .inst 0\n"
    "    b original_40e35594\n"
);

/* callback_slots[slot] is the completion callback of that audio slot. */
__asm__(
    ".section .rodata.callbacks,\"a\"\n"
    ".balign 8\n"
    ".globl callback_slots\n"
    "callback_slots:\n"
    "    .quad notice_slot_0,notice_slot_1,notice_slot_2,notice_slot_3\n"
    "    .quad notice_slot_4,notice_slot_5,notice_slot_6,notice_slot_7\n"
    "    .quad notice_slot_8,notice_slot_9,notice_slot_10,notice_slot_11\n"
    "    .quad notice_slot_12,notice_slot_13,notice_slot_14,notice_slot_15\n"
    "    .quad notice_slot_16,notice_slot_17,notice_slot_18,notice_slot_19\n"
    "    .quad notice_slot_20,notice_slot_21,notice_slot_22,notice_slot_23\n"
    "    .quad notice_slot_24,notice_slot_25,notice_slot_26,notice_slot_27\n"
    "    .quad notice_slot_28,notice_slot_29,notice_slot_30,notice_slot_31\n"
    "    .quad notice_slot_32,notice_slot_33,notice_slot_34,notice_slot_35\n"
    "    .quad notice_slot_36,notice_slot_37,notice_slot_38,notice_slot_39\n"
    "    .quad notice_slot_40,notice_slot_41,notice_slot_42,notice_slot_43\n"
    "    .quad notice_slot_44,notice_slot_45,notice_slot_46,notice_slot_47\n"
    "    .quad notice_slot_48,notice_slot_49,notice_slot_50,notice_slot_51\n"
    "    .quad notice_slot_52,notice_slot_53,notice_slot_54,notice_slot_55\n"
    "    .quad notice_slot_56,notice_slot_57,notice_slot_58,notice_slot_59\n"
    "    .quad notice_slot_60,notice_slot_61,notice_slot_62,notice_slot_63\n"
);

/* mark2_discovery_label replaces the instruction at stock 0x4032e130 in the
   stock text resolver. Label ids below 0xD00 and from 0xD15 up stay with the
   stock resolver (replay slot, then back to stock). Ids 0xD00..0xD14 are the
   picker labels; they go to mark2_picker_label. */
__asm__(
    ".section .text.labels,\"ax\"\n"
    ".globl mark2_discovery_label\n"
    "mark2_discovery_label:\n"
    "    cmp w1,#0xd00\n"
    "    b.lo 3f\n"
    "    cmp w1,#0xd15\n"
    "    b.lo mark2_picker_label\n"
    "3:\n"
    "displaced_label:\n"
    "    .inst 0\n"
    "    b original_4032e134\n"
);

/* picker.c declares struct file for the scanned WAV entries. profile_native.c
   below declares a different struct file (the native file object) with the
   same tag. The rename keeps the two tags apart; it does not change the
   vendored text. */
#define file picker_file
#include "../firmware/picker.c"
#undef file

#include "../firmware/mark2_import.c"
#include "../firmware/mark2_native_file.c"
#include "../firmware/profile.c"
#include "../firmware/profile_native.c"
#include "../firmware/runtime.c"
