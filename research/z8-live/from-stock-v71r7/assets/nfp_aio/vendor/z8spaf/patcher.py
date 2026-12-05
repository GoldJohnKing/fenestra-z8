"""sp-af: the native edit emitter, the fidelity ledger of the design spec 4.3.

build_main(eg, units) turns the six compiled units and the carried bytes
of z8spaf/data/ into the sp-af edit list: dicts with offset/end/new/old/
purpose over EG offsets, the exact shape the video-orientation part feeds
features.merge with.  The ledger has three classes:

* kept byte-identical with the vendored v36-lite overlay (the bytes were
  transcribed from vendor/SP-z8-spd-v36lite/data/*.json before the vendor
  directory retired; the stock preimage words were verified against the
  genuine C 3.11 payload): the 32 core hook words, the chain patch at
  0x4032E134, the two arena entry words, the ten mask immediates, the
  three small patches, the 18 small data spans, the 96-row table, the
  event pointer table and the Z9 producer slice;
* re-encoded to the native units, address unchanged, bytes generated from
  the unit entry tables: the mode-gate word 0x40F18DDC (to spaf-gate),
  the nine trampoline site words (to spaf-text), the twelve code-pointer
  fields of the span-27 page data and the span-31 page-record slot
  0x44D54FE8 (to spaf-menu);
* never written: the restored AF dispatcher 0x40F3911C..0x40F433EC and
  jump table 0x44EC94B0..0x44ECC1F0 (FORBIDDEN_REGIONS, the empty
  intersection is asserted per edit), the identity fields, the
  language-35 directory, the shutter-sound site 0x4032E130, the two mask
  literal words 0x40F41208/0x40F414F8 (their value 0xA03D49D04 moved into
  the gate unit's pool), the four carrier words and the toggle hook
  0x40F414DC (absorbed by the spaf-menu closure).

Every emitted edit carries its stock preimage: the word and span edits
assert their pinned stock bytes through the Image expect parameter, the
unit and slice placements assert the stock-zero window (expect_zero), and
the three big data spans assert the sha256 of their stock regions
against the genuine C 3.11 payload (PAGEDATA_STOCK_SHA256,
ROWS96_STOCK_SHA256 and EVENTS96_STOCK_SHA256 below), so no edit rides
an unpinned base.

Guards wired at build time: the store census
(z8patch.contract.assert_no_cave_store_targets) runs over every unit's
code with per-unit whitelists that carry written evidence; the gate unit
must carry the magic literal (byte search); the spaf-core entries must
sit at their pinned offsets and the arena entries at their window bases
(those pins are what keep the kept-class words byte-identical); every
page-data pointer field must name an entry its unit actually registers.
"""
import struct
from pathlib import Path

from z8prores.package import require, sha
from z8patch.contract import assert_no_cave_store_targets

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'z8spaf' / 'data'
BASE = 0x40160000

# The restored regions (design spec 4.3/4.5): the recompressed dispatcher
# and the retargeted jump table go back to their stock bytes, so no sp-af
# edit may touch either interval.  The Q3 hook word 0x40F3E78C inside the
# first region belongs to the six-group base alone (opengate's own edit).
# The jump table holds 1,448 eight-byte entries (11,584 B): the stock image
# carries 1,448 consecutive qwords inside the dispatcher span from 0x44EC94B0
# and the vendored overlay span covered the same 11,584 B.  The restored
# span was therefore extended from its first pin at entry 1,384
# (0x44ECBFF0) to 0x44ECC1F0, so the guard covers every entry.
FORBIDDEN_REGIONS = ((0x40F3911C, 0x40F433EC), (0x44EC94B0, 0x44ECC1F0))

# The six units and their reserved windows (spec 4.2; pinned equal to the
# SPECS registry by tests/test_spaf_patcher.py).
UNIT_WINDOWS = {
    'spaf-core': (0x401A0000, 0x401A8000),
    'spaf-text': (0x401A8000, 0x401AA000),
    'spaf-menu': (0x401AA000, 0x401B2000),
    'spaf-gate': (0x401B2000, 0x401B4000),
    'spaf-arena': (0x401E4000, 0x401E4500),
    'spaf-dualbox': (0x401E5D50, 0x401E5DB0),
}
UNIT_PURPOSES = {
    'spaf-core': 'spaf-core unit: the menu observer core, nine pinned entries',
    'spaf-text': 'spaf-text unit: the nine title-lookup trampolines',
    'spaf-menu': 'spaf-menu unit: page handlers, fill, toggle/save/refresh flow',
    'spaf-gate': 'spaf-gate unit: the AF engine gate with in-gate mask seeding',
    'spaf-arena': 'spaf-arena unit: the producer shim',
    'spaf-dualbox': 'spaf-dualbox unit: the dual-box stub',
}

# spaf-core enters at nine pinned offsets (spec 4.2): the 32 vendored hook
# words and the chain patch name these addresses, so a moved entry breaks
# the kept-class byte identity and the build fails here.
CORE_BASE = 0x401A0000
CORE_PINNED = {
    'spaf_menu_page': 0x00, 'spaf_menu_text': 0x40,
    'spaf_menu_navigate': 0xC8, 'spaf_system_dispatch': 0xCC,
    'spaf_ui_poll': 0xD0, 'spaf_ui_wait': 0xDC,
    'spaf_font_enter': 0xE8, 'spaf_font_leave': 0x100,
    'spaf_font_line_metrics': 0x110,
}

# The 32 core hook words, transcribed from the vendored
# core-lite-hooks.json (33 sites minus the dropped shutter-sound site
# 0x4032E130): site VA, spaf-core entry symbol, stock preimage word,
# applied word.  The applied words are kept byte-identical; the pinned
# core offsets are what makes them name the native entries.
HOOK_SITES = (
    (0x403db694, 'spaf_menu_page', bytes.fromhex('1f180071'), bytes.fromhex('5b12f717')),
    (0x40d60ec8, 'spaf_system_dispatch', bytes.fromhex('f963bca9'), bytes.fromhex('81fcd017')),
    (0x403af53c, 'spaf_menu_navigate', bytes.fromhex('f60f1df8'), bytes.fromhex('e3c2f717')),
    (0x403fe284, 'spaf_ui_wait', bytes.fromhex('3364ff97'), bytes.fromhex('9687f697')),
    (0x403fe2dc, 'spaf_ui_poll', bytes.fromhex('be63ff97'), bytes.fromhex('7d87f697')),
    (0x40401264, 'spaf_ui_wait', bytes.fromhex('3b58ff97'), bytes.fromhex('9e7bf697')),
    (0x404012b0, 'spaf_ui_poll', bytes.fromhex('c957ff97'), bytes.fromhex('887bf697')),
    (0x40507274, 'spaf_ui_wait', bytes.fromhex('3740fb97'), bytes.fromhex('9a63f297')),
    (0x405072b8, 'spaf_ui_poll', bytes.fromhex('c73ffb97'), bytes.fromhex('8663f297')),
    (0x40616888, 'spaf_ui_wait', bytes.fromhex('b202f797'), bytes.fromhex('1526ee97')),
    (0x4061694c, 'spaf_ui_poll', bytes.fromhex('2202f797'), bytes.fromhex('e125ee97')),
    (0x40618b84, 'spaf_ui_wait', bytes.fromhex('f3f9f697'), bytes.fromhex('561dee97')),
    (0x40618be0, 'spaf_ui_poll', bytes.fromhex('7df9f697'), bytes.fromhex('3c1dee97')),
    (0x402ede28, 'spaf_font_enter', bytes.fromhex('caddff97'), bytes.fromhex('b0c8fa97')),
    (0x402ede44, 'spaf_font_leave', bytes.fromhex('c8ddff97'), bytes.fromhex('afc8fa97')),
    (0x402ee174, 'spaf_font_enter', bytes.fromhex('f7dcff97'), bytes.fromhex('ddc7fa97')),
    (0x402ee190, 'spaf_font_leave', bytes.fromhex('f5dcff97'), bytes.fromhex('dcc7fa97')),
    (0x402ee28c, 'spaf_font_enter', bytes.fromhex('b1dcff97'), bytes.fromhex('97c7fa97')),
    (0x402ee2a8, 'spaf_font_leave', bytes.fromhex('afdcff97'), bytes.fromhex('96c7fa97')),
    (0x402ef13c, 'spaf_font_enter', bytes.fromhex('05d9ff97'), bytes.fromhex('ebc3fa97')),
    (0x402ef158, 'spaf_font_leave', bytes.fromhex('03d9ff97'), bytes.fromhex('eac3fa97')),
    (0x402ef284, 'spaf_font_enter', bytes.fromhex('b3d8ff97'), bytes.fromhex('99c3fa97')),
    (0x402ef2a0, 'spaf_font_leave', bytes.fromhex('b1d8ff97'), bytes.fromhex('98c3fa97')),
    (0x402ef3e0, 'spaf_font_enter', bytes.fromhex('5cd8ff97'), bytes.fromhex('42c3fa97')),
    (0x402ef3fc, 'spaf_font_leave', bytes.fromhex('5ad8ff97'), bytes.fromhex('41c3fa97')),
    (0x402ef598, 'spaf_font_enter', bytes.fromhex('eed7ff97'), bytes.fromhex('d4c2fa97')),
    (0x402ef5b4, 'spaf_font_leave', bytes.fromhex('ecd7ff97'), bytes.fromhex('d3c2fa97')),
    (0x402ef7e4, 'spaf_font_enter', bytes.fromhex('5bd7ff97'), bytes.fromhex('41c2fa97')),
    (0x402ef800, 'spaf_font_leave', bytes.fromhex('59d7ff97'), bytes.fromhex('40c2fa97')),
    (0x402ef8a0, 'spaf_font_enter', bytes.fromhex('2cd7ff97'), bytes.fromhex('12c2fa97')),
    (0x402ef8bc, 'spaf_font_leave', bytes.fromhex('2ad7ff97'), bytes.fromhex('11c2fa97')),
    (0x402eeb38, 'spaf_font_line_metrics', bytes.fromhex('ba761694'), bytes.fromhex('76c5fa97')),
)

# The chain entry (spec 4.2.3): the shutter-sound label hook replays the
# stock word of 0x4032E130 and returns to 0x4032E134, so the word here
# becomes the branch that gives the SP text stub its entry.  The stock
# preimage word 0xD299AB88 (movz x8, #0xCD5C) was verified against the
# genuine payload; the design spec's 0xD295AB88 is a transcription slip.
CHAIN_VA = 0x4032E134
CHAIN_STOCK = bytes.fromhex('88ab99d2')

# The mode-gate word: the vendored span branched to the tail island
# 0x40F41100; the native build re-encodes it to the spaf-gate entry
# (spec 4.3 re-encoded class).
GATE_VA = 0x40F18DDC
GATE_STOCK = bytes.fromhex('1f340071')     # cmp w0, #0xd1

# The nine title-lookup trampoline sites (spec 2.3; the single source --
# tests/test_spaf_diff_text.py imports this table).  Site 1 displaces
# movz x9, #0xCD5C (word 0xD299AB89), sites 2 to 9 displace movz x8,
# #0xCD5C (word 0xD299AB88): the stock words the islands replay (verified
# against the genuine payload, file byte order).
TRAMPOLINE_SITES = {
    1: 0x4032DB6C, 2: 0x4032E19C, 3: 0x4032E258, 4: 0x4032E2A0,
    5: 0x4032E364, 6: 0x4032E458, 7: 0x4032E4B0, 8: 0x4032E554,
    9: 0x4032E618,
}
TRAMPOLINE_STOCK = {1: bytes.fromhex('89ab99d2')}
TRAMPOLINE_STOCK.update({i: bytes.fromhex('88ab99d2') for i in range(2, 10)})

# The fifteen kept word patches, transcribed from the vendored
# patches-lite.json: site VA, vendored name, stock preimage, applied word.
# The two mask literal words, the four carrier words and the toggle hook
# of that file are deliberately absent (dropped class).
PATCH_WORDS = (
    (0x403852c4, 'entry_S2_dualbox_E', bytes.fromhex('1f4d0071'), bytes.fromhex('a382f917')),
    (0x40dff688, 'entry_S1_producer', bytes.fromhex('0a900094'), bytes.fromhex('5e92cf97')),
    (0x4042c044, 'mask_4042C044', bytes.fromhex('0a0f8752'), bytes.fromhex('ca0f8752')),
    (0x40db64b4, 'mask_40DB64B4', bytes.fromhex('0d0f8752'), bytes.fromhex('cd0f8752')),
    (0x40dfc6b8, 'mask_40DFC6B8', bytes.fromhex('0a038652'), bytes.fromhex('ca038652')),
    (0x40e2cc14, 'mask_40E2CC14', bytes.fromhex('0a038652'), bytes.fromhex('ca038652')),
    (0x40e3e698, 'mask_40E3E698', bytes.fromhex('0b0b8652'), bytes.fromhex('4b0b8652')),
    (0x40f18de8, 'mask_40F18DE8', bytes.fromhex('090b8652'), bytes.fromhex('490b8652')),
    (0x40f2d450, 'mask_40F2D450', bytes.fromhex('0a0b8752'), bytes.fromhex('ca0b8752')),
    (0x40f2d7cc, 'mask_40F2D7CC', bytes.fromhex('0b078752'), bytes.fromhex('cb078752')),
    (0x40f2cc68, 'mask_40F2CC68', bytes.fromhex('0a0f8752'), bytes.fromhex('ca0f8752')),
    (0x40f2ed7c, 'mask_40F2ED7C', bytes.fromhex('0a038652'), bytes.fromhex('ca038652')),
    (0x40f2cb70, 'cond_branch_40f2cb70', bytes.fromhex('08030054'), bytes.fromhex('18000014')),
    (0x4102fee4, 'logical_imm_4102fee4', bytes.fromhex('e92b1d32'), bytes.fromhex('e9331f32')),
    (0x40e2f7e4, 'naturalize_40e2f7e4', bytes.fromhex('e8030032'), bytes.fromhex('fbffff17')),
)
PATCH_PURPOSES = {
    'entry_S2_dualbox_E': 'dual-box stub entry: b 0x401e5d50 (the spaf-dualbox base)',
    'entry_S1_producer': 'producer request entry: bl 0x401e4000 (the spaf-arena shim base)',
    'cond_branch_40f2cb70': 'conditional branch becomes unconditional (seed path opens)',
    'logical_imm_4102fee4': 'logical immediate widened to the full mask width',
    'naturalize_40e2f7e4': 'seed normalization: the instruction becomes the loop-back branch',
}

# The 18 kept small spans, transcribed from the vendored
# af0447-spans-lite.json (purposes verbatim): site VA, size, vendored
# purpose, applied bytes, stock preimage (verified against the genuine
# payload).  Lanes 2 and 3 of the group-table pointer write their own
# stock value; the overlay wrote them too, so the ledger keeps them.
SMALL_SPANS = (
    (0x4051852c, 4, 'custom entry: skip obsolete hide33a5 block',
     bytes.fromhex('07000014'), bytes.fromhex('a1748652')),
    (0x405185d8, 4, 'custom entry: skip obsolete hide31f3 block',
     bytes.fromhex('09000014'), bytes.fromhex('613e8652')),
    (0x405187a4, 4, 'custom group table pointer lane 0',
     bytes.fromhex('13ef92d2'), bytes.fromhex('93bc98d2')),
    (0x405187ac, 4, 'custom group table pointer lane 1',
     bytes.fromhex('f364a8f2'), bytes.fromhex('1356a8f2')),
    (0x405187b0, 4, 'custom group table pointer lane 2',
     bytes.fromhex('1300c0f2'), bytes.fromhex('1300c0f2')),
    (0x405187bc, 4, 'custom group table pointer lane 3',
     bytes.fromhex('1300e0f2'), bytes.fromhex('1300e0f2')),
    (0x405187c4, 4, 'custom group lookup count95->96',
     bytes.fromhex('010c8052'), bytes.fromhex('e10b8052')),
    (0x4051ab04, 4, 'custom refresh: skip obsolete hidden33a5 old-value/number block',
     bytes.fromhex('2d000014'), bytes.fromhex('a1748652')),
    (0x4052ee60, 16, 'custom metadata lookup table pointer',
     bytes.fromhex('0aef92d2ea64a8f20a00c0f20a00e0f2'),
     bytes.fromhex('8abc98d20a56a8f20a00c0f20a00e0f2')),
    (0x4052ee9c, 4, 'custom metadata final index94->95',
     bytes.fromhex('3f7d0171'), bytes.fromhex('3f790171')),
    (0x4052eeac, 16, 'custom group-id lookup table pointer',
     bytes.fromhex('09ef92d2e964a8f20900c0f20900e0f2'),
     bytes.fromhex('89bc98d20956a8f20900c0f20900e0f2')),
    (0x4052eee4, 4, 'custom group-id final index94->95',
     bytes.fromhex('1f7d0171'), bytes.fromhex('1f790171')),
    (0x40fdbc7c, 4, 'Downstream type-consumer mode filter permits single1/dynamic2',
     bytes.fromhex('c90f8752'), bytes.fromhex('090f8752')),
    (0x44d69d08, 8, 'photo hidden custom state callbacks -> AF checkbox module',
     bytes.fromhex('50a5274300000000'), bytes.fromhex('d0a68e020a000000')),
    (0x44d69d30, 8, 'photo hidden custom state page -> AF checkbox page',
     bytes.fromhex('78a5274300000000'), bytes.fromhex('30938b020a000000')),
    (0x44d69f48, 8, 'video hidden custom state callbacks -> AF checkbox module',
     bytes.fromhex('48a9274300000000'), bytes.fromhex('c0a78e020a000000')),
    (0x44d69f70, 8, 'video hidden custom state page -> AF checkbox page',
     bytes.fromhex('70a9274300000000'), bytes.fromhex('10958b020a000000')),
    (0x44e96070, 8, 'Raw dynamic subtype record adds existing effective-type refresh association',
     bytes.fromhex('f0a9274300000000'), bytes.fromhex('0000000000000000')),
)

# The carried data spans (z8spaf/data, hash-pinned by
# tests/test_spaf_data.py) and the span-27/31 re-encoding facts.  The
# three big spans replace genuine stock bytes (not zero windows), so
# each asserts the sha256 of its stock region: computed once from the
# official C 3.11 payload and verified identical through both local
# fixtures (the container's EG module and the z8-qemu MAIN.bi).  A
# doctored or drifted input fails the build before the edit exists.
PAGEDATA_BASE, PAGEDATA_BYTES = 0x43279498, 5564
ROWS96_VA, ROWS96_BYTES = 0x43A99DD8, 4224
EVENTS96_VA, EVENTS96_BYTES = 0x43A9AE58, 768
Z9_SLICE_VA, Z9_SLICE_BYTES = 0x401E4500, 6224
PAGEDATA_STOCK_SHA256 = ('a8c1948628698bf08be6c5842c8b0a70'
                         'a0e07f2ee2180025bf6ce65bc4db99f0')
ROWS96_STOCK_SHA256 = ('28cf8134e801212edf1fb7db95d42528'
                       'dfb74642ea4fac26d051d63d513313a4')
EVENTS96_STOCK_SHA256 = ('4b3ecf22cc826747b7732d39e042fe9d'
                         'f8b669139d5d0e6ef425979a8d99516f')
# The span-27 code-pointer fields (spec 2.3 external-entry table): field
# VA, spaf-menu entry symbol, and the old tail pointer the vendored span
# carried there (the cross-check that the field offsets are the places
# where those pointers live).
PAGEDATA_PTR_FIELDS = (
    (0x4327A550, 'spaf_page_entry_photo', 0x40F41338),
    (0x4327A948, 'spaf_page_entry_video', 0x40F41360),
    (0x4327A558, 'spaf_cb_ret', 0x40F41388),
    (0x4327A950, 'spaf_cb_ret', 0x40F41388),
    (0x4327A568, 'spaf_cb_one', 0x40F4138C),
    (0x4327A960, 'spaf_cb_one', 0x40F4138C),
    (0x4327A570, 'spaf_fill', 0x40F41394),
    (0x4327A968, 'spaf_fill', 0x40F41394),
    (0x43279FA0, 'spaf_toggle', 0x40F4143C),
    (0x43279FC0, 'spaf_toggle', 0x40F4143C),
    (0x4327A020, 'spaf_toggle', 0x40F4143C),
    (0x4327A060, 'spaf_toggle', 0x40F4143C),
)
# The span-31 page-record slot: the stock slot points at the stock page
# refresh 0x40518D90; the native build re-encodes it to the refresh
# wrapper entry of spaf-menu.
REFRESH_SLOT_VA = 0x44D54FE8
REFRESH_SLOT_STOCK = struct.pack('<Q', 0x40518D90)

# The in-gate seeding marker (spec 4.4).  The scan is a byte search, not
# a disassembly sweep: the magic rides a 4-byte pool entry at the unit
# tail, and a linear disassembly truncates on the zero half-words of the
# 0xA03D49D04 pool quad in front of it.  In the placed image the aligned
# qword at the entry reads 0x000000003146415A (the stock-zero window tail
# follows the unit); that image-level form is the contract fact of the
# later verification task.
GATE_MAGIC = 0x3146415A

# Store-census whitelists (Guard A, spec 4.5).  Every entry maps a store's
# absolute address to its written evidence, following the
# z8videoorientation precedent: a stale entry simply stops matching when
# unit code shifts (the shifted store then gets full checking again).
# spaf-gate, spaf-text and spaf-dualbox pass with no whitelist (the gate
# re-materializes its record base inside the seeding basic block, the
# Option B fix).
STORE_CENSUS_WHITELISTS = {
    'spaf-core': {
        0x401A00B0: 'menu_text out-param write: x20 is the incoming x2 result pointer saved at 0x401a0058; the internal message check call at 0x401a0060 (bl) ends the census window, but the callee-saved copy keeps the argument value -- the target is the caller-owned string result slot, never the unit window',
        0x401A00B4: 'menu_text out-param write: x19 is the incoming x3 result pointer saved at 0x401a0054; the call at 0x401a0060 ends the census window -- the target is the caller-owned length word, never the unit window',
        0x401A0158: 'ui-wait state update: x19 is the incoming x0 context pointer saved at 0x401a014c; the indirect observer call at 0x401a0150 (blr x8) ends the census window -- the target is the caller-owned menu-state record, never the unit window',
        0x401A01A8: 'ui-wait state update: x19 as at 0x401a0158, rejoining across the cmp/b.ne pair at 0x401a0190..0x401a0198 -- the caller-owned record again',
        0x401A01C8: 'ui-wait state update: x19 as at 0x401a0158, after the observer call at 0x401a01c0 (blr x8) -- the caller-owned record again',
        0x401A01E0: 'ui-wait state update: x19 as at 0x401a0158 -- the caller-owned record again',
        0x401A01F0: 'ui-wait state update: x19 as at 0x401a0158 -- the caller-owned record again',
        0x401A01FC: 'ui-wait state update: x19 as at 0x401a0158, on the null-observer path -- the caller-owned record again',
        0x401A0244: 'poll result frame write: x20 is the incoming x0 frame pointer saved at 0x401a0228; the observer call at 0x401a0240 (blr x8) ends the census window -- the target is the caller-owned poll frame, never the unit window',
        0x401A033C: 'font metrics write-back: x19 is the incoming x4 out-struct pointer saved at 0x401a0290 (the wait/poll common body); the metric calls at 0x401a030c and 0x401a0320 (blr x25, blr x23) end the census window -- the target is the caller-owned metrics struct, never the unit window',
        0x401A03A8: 'font_line_metrics out word: x21 is the incoming x3 out pointer saved at 0x401a036c; the traversal call at 0x401a039c (bl) ends the census window -- the target is the caller-owned output word, never the unit window',
    },
    'spaf-text': {},
    'spaf-menu': {
        0x401AA094: 'toggle mask flip: x21 has exactly two defs feeding the 0x401aa068 join -- the pool literal 0xA03D49D04 (ldr at 0x401aa028) plus 4 on the photo path (add at 0x401aa044) and plus 8 on the video path (add at 0x401aa064), i.e. the settings-block mask words 0xA03D49D08/0xA03D49D0C; the divergent defs across the join leave no single in-block def, but both values sit in the settings RAM record, far outside the unit window',
    },
    'spaf-gate': {},
    'spaf-arena': {
        0x401E4210: 'request frame build: x24 = sp + 0x810 (add at 0x401e4168), a buffer inside the shim own 0x870-byte stack frame; the intervening memcpy calls (bl 0x401e4384) end the census window -- stack frames are writable RAM, never the unit window',
        0x401E4228: 'request frame build: x24 as at 0x401e4210, after the memcpy at 0x401e4220 -- the shim stack buffer again',
        0x401E4230: 'request frame build: x24 as at 0x401e4210 -- the shim stack buffer again',
        0x401E4238: 'request frame build: x24 as at 0x401e4210 -- the shim stack buffer again',
        0x401E4240: 'request frame build: x24 as at 0x401e4210 -- the shim stack buffer again',
        0x401E430C: 'request write-back: x23 = 0xA0382E8F0, built by the movz/movk chain at 0x401e4154..0x401e4160 -- the stock RAM detection-request work area; the Z9 slice call (bl 0x401e4500) and the copy-back memcpys end the census window, and 0xA0382E8F0 lies far outside the unit window',
        0x401E4314: 'request write-back: x23 as at 0x401e430c -- the stock RAM work area again',
        0x401E431C: 'request write-back: x23 as at 0x401e430c -- the stock RAM work area again',
        0x401E4324: 'request write-back: x23 as at 0x401e430c -- the stock RAM work area again',
    },
    'spaf-dualbox': {},
}


def _unit(units, name):
    """Validate one unit record and return (code, entries)."""
    require(name in units, 'sp-af: the build needs the unit %s' % name)
    record = units[name]
    require(len(record) == 2, 'sp-af: the unit %s must be (code, entries)' % name)
    code, entries = record
    require(isinstance(code, (bytes, bytearray)),
            'sp-af: the unit %s carries no code bytes' % name)
    require(isinstance(entries, dict),
            'sp-af: the unit %s carries no entry table' % name)
    return bytes(code), entries


def _entry(units, name, symbol):
    """The VA of a registered entry, refusing names the unit never declared."""
    require(name in units, 'sp-af: the build needs the unit %s' % name)
    entries = units[name][1]
    require(symbol in entries,
            'sp-af: the %s unit does not register the entry %s' % (name, symbol))
    return entries[symbol]


def _put(img, va, data, purpose, expect=None, expect_zero=False):
    """One edit, guarded against the restored regions before anything else."""
    end = va + len(data)
    for lo, hi in FORBIDDEN_REGIONS:
        require(not (va < hi and lo < end),
                'sp-af: the edit at %#x (%s) falls inside the restored region '
                '[%#x, %#x) -- the dispatcher and jump table keep their stock '
                'bytes' % (va, purpose, lo, hi))
    img.put(va, data, purpose, expect=expect, expect_zero=expect_zero)


def _assert_gate_magic(code):
    """The gate unit must carry the seeded marker literal (spec 4.5)."""
    require(struct.pack('<I', GATE_MAGIC) in code,
            'sp-af: the spaf-gate unit carries no magic literal %#x -- the '
            'in-gate mask seeding is gone' % GATE_MAGIC)


def _require_stock(eg, va, size, digest, what):
    """Assert the input carries the genuine stock bytes over one region.

    The three big data spans replace live stock data instead of a zero
    window, so their preimage assertion is the sha256 of the region
    rather than one expectable constant: the digest pins those bytes as
    tightly as a word preimage without embedding them in the module.
    """
    at = va - BASE
    require(sha(eg[at:at + size]) == digest,
            'sp-af: the stock %s preimage at VA %#x does not match the '
            'genuine C 3.11 payload (expected sha256 %s)' % (what, va, digest))


def build_main(eg, units):
    """Emit the sp-af edit list over the stock EG payload.

    units maps the six unit names to (code, entries) records, the shape
    z8patch.compiled.load returns.  The returned list carries the edit
    dicts of z8patch.image.Image (offset/end/new/old/purpose, EG
    offsets), the shape features.merge consumes.  Raises ValueError on
    any ledger violation: a store into a unit window, a missing magic
    literal, an entry that moved off its pin or was never registered, an
    edit thrown into a restored region, or a preimage that does not
    match the stock bytes the ledger pinned.
    """
    # Imported here, not at module level, so the unicorn-only
    # differential suites can import TRAMPOLINE_SITES without capstone:
    # z8patch.image pulls z8prores.menu, which imports capstone eagerly.
    from z8patch.image import Image, branch

    loaded = {}
    for name in UNIT_WINDOWS:
        code, entries = _unit(units, name)
        base, limit = UNIT_WINDOWS[name]
        require(len(code) <= limit - base,
                'sp-af: the %s unit is %d bytes and exceeds its window '
                '%#x..%#x' % (name, len(code), base, limit))
        for symbol, va in entries.items():
            require(isinstance(va, int) and base <= va < base + len(code),
                    'sp-af: the %s entry %s (%r) lies outside the unit span'
                    % (name, symbol, va))
        # Guard A: a unit's data stores must resolve outside its own
        # read-only window; whitelist entries carry written evidence.
        assert_no_cave_store_targets(code, base, (base, limit),
                                      STORE_CENSUS_WHITELISTS[name])
        loaded[name] = (code, entries)
    _assert_gate_magic(loaded['spaf-gate'][0])

    # Entry pins: the spaf-core offsets and the arena-class bases are the
    # facts that keep the kept-class words byte-identical.
    for symbol, offset in CORE_PINNED.items():
        require(_entry(units, 'spaf-core', symbol) == CORE_BASE + offset,
                'sp-af: the spaf-core entry %s must sit at its pinned offset '
                '+%#x -- the 32 hook words and the chain patch name that '
                'address' % (symbol, offset))
    for name, symbol, base in (('spaf-arena', 'spaf_shim', 0x401E4000),
                               ('spaf-dualbox', 'spaf_dualbox', 0x401E5D50)):
        require(_entry(units, name, symbol) == base,
                'sp-af: the %s entry must sit at its window base %#x -- the '
                'vendored arena words name that address' % (symbol, base))

    img = Image(eg)
    slice_ = (DATA / 'z9-slice.bin').read_bytes()
    require(len(slice_) == Z9_SLICE_BYTES,
            'sp-af: the carried Z9 slice changed size (%d bytes)' % len(slice_))
    for name in UNIT_WINDOWS:
        code, _ = loaded[name]
        _put(img, UNIT_WINDOWS[name][0], code, UNIT_PURPOSES[name],
             expect_zero=True)
    _put(img, Z9_SLICE_VA, slice_,
         'Z9 5.30 producer slice: 6,224 B of carried bytes (z9-slice.bin)',
         expect_zero=True)
    for va, symbol, before, after in HOOK_SITES:
        link = struct.unpack('<I', after)[0] >> 26 == 0x25
        _put(img, va, after,
             'core hook: the stock word becomes %s %s' % ('bl ' if link else 'b ', symbol),
             expect=before)
    _put(img, CHAIN_VA, branch(CHAIN_VA, _entry(units, 'spaf-core', 'spaf_menu_text')),
         'chain entry: the word after the shutter-sound label hook becomes b 0x401a0040',
         expect=CHAIN_STOCK)
    for va, name, old, new in PATCH_WORDS:
        require(name in PATCH_PURPOSES or name.startswith('mask_'),
                'sp-af: no purpose for the vendored patch %s' % name)
        purpose = PATCH_PURPOSES.get(name, 'AF mode-mask immediate (vendored %s)' % name)
        _put(img, va, new, purpose, expect=old)
    _put(img, GATE_VA, branch(GATE_VA, _entry(units, 'spaf-gate', 'spaf_gate')),
         'mode-gate word: the branch moves to the spaf-gate entry (in-gate mask seeding)',
         expect=GATE_STOCK)
    for idx in sorted(TRAMPOLINE_SITES):
        va = TRAMPOLINE_SITES[idx]
        _put(img, va, branch(va, _entry(units, 'spaf-text', 'spaf_tramp_%d' % idx)),
             'title-lookup trampoline %d: the site branch word moves to spaf_tramp_%d'
             % (idx, idx), expect=TRAMPOLINE_STOCK[idx])
    for va, size, purpose, new, stock in SMALL_SPANS:
        _put(img, va, new, purpose, expect=stock)
    rows = (DATA / 'rows96.bin').read_bytes()
    events = (DATA / 'events96.bin').read_bytes()
    require(len(rows) == ROWS96_BYTES and len(events) == EVENTS96_BYTES,
            'sp-af: a carried data span changed size (rows96 %d, events96 %d)'
            % (len(rows), len(events)))
    _require_stock(eg, ROWS96_VA, ROWS96_BYTES, ROWS96_STOCK_SHA256,
                   '96-row table')
    _put(img, ROWS96_VA, rows,
         'custom 96-row table: 4,224 B of carried bytes (rows96.bin)')
    _require_stock(eg, EVENTS96_VA, EVENTS96_BYTES, EVENTS96_STOCK_SHA256,
                   'event pointer table')
    _put(img, EVENTS96_VA, events,
         'custom event pointer table: 768 B of carried bytes (events96.bin)')
    # Span 27: the carried page data with the twelve code-pointer fields
    # re-encoded to the registered spaf-menu entries.  The old-tail
    # cross-check proves the field offsets are the places where the
    # vendored pointers lived.
    page = bytearray((DATA / 'page-data.bin').read_bytes())
    require(len(page) == PAGEDATA_BYTES, 'sp-af: the carried page data is not '
            '%d bytes' % PAGEDATA_BYTES)
    for va, symbol, old_tail in PAGEDATA_PTR_FIELDS:
        at = va - PAGEDATA_BASE
        require(va % 8 == 0 and 0 <= at <= len(page) - 8,
                'sp-af: the page-data pointer field %#x is not an aligned '
                'qword inside the span' % va)
        require(struct.unpack_from('<Q', page, at)[0] == old_tail,
                'sp-af: the carried page data does not hold the tail pointer '
                '%#x at field %#x -- the field offset moved' % (old_tail, va))
        struct.pack_into('<Q', page, at, _entry(units, 'spaf-menu', symbol))
    _require_stock(eg, PAGEDATA_BASE, PAGEDATA_BYTES, PAGEDATA_STOCK_SHA256,
                   'checkbox page data')
    _put(img, PAGEDATA_BASE, bytes(page),
         'checkbox page data: 5,564 B of carried bytes with the twelve code '
         'pointers re-encoded to spaf-menu entries')
    _put(img, REFRESH_SLOT_VA,
         struct.pack('<Q', _entry(units, 'spaf-menu', 'spaf_refresh_wrapper')),
         'page-record refresh slot: the pointer moves to spaf_refresh_wrapper',
         expect=REFRESH_SLOT_STOCK)
    return img.edits
