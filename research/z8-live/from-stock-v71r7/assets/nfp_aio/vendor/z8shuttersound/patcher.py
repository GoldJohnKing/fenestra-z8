# SPDX-License-Identifier: GPL-3.0-or-later
# Derived from s3lemming/z9-firmware-patch at 88a6f3e5195d7f38792dc8eddeb1526fde4096dc.
# The edits are the ones of the retired stacked product (builder.build), placed in the cave.
"""The custom shutter sound group: the unit in its cave and the recipe edits around it.

build_main is the compose branch of the group. It reads the ten replayed stock
words from the input, fills them into the zero-slot unit and checks the filled
unit against the reviewed recipe. It then emits 29 edits into the compose image:

* the unit, as one edit, at CAVE, and the three read-only tables in their own
  windows below it: the sound rows rp, the event bindings ep and the label
  classifier cp, each cloned from its stock record (spec 2.4);
* the 25 recipe edits (spec 4.3): the ten hook branches, the outer type text
  call, the four classifier words, the four callback qwords, the five sound
  page fields and the BSS size word.

The tree carries no stock instruction word. The preimage of a hook site is the
word of the input, the same word that fills the replay slot, and the hash of
the filled unit pins all ten (spec 2.3). The data preimages are the values of
spec 2.4. The classifier words are the one MOVZ/MOVK chain of the image that
loads the stock classifier.

The store census runs on the two hand-written assembly sections of the unit,
.text.hooks and .text.labels, and on nothing else. The C code follows the
precapture and pixel shift precedent (spec 4.4).

img is the compose image, z8prores.menu.Image. Its edits take EG offsets.
"""
import json
import struct

from z8patch import compiled
from z8patch.contract import assert_no_cave_store_targets
from z8patch.image import BASE, branch, data_off
from z8prores.package import require, sha

from . import builder
from .builder import DISPLACED, branch_target

# The unit window is the SPECS cave and limit. CAVE_END closes the reservation
# window around it: the unit, the three table pages and the tail (spec 4.2).
CAVE = 0x40981000
UNIT_LIMIT = 0x40986000
CAVE_END = 0x40990000
# The three read-only tables, one page each, below the unit window.
RP_AT = 0x40986000
EP_AT = 0x40987000
CP_AT = 0x40988000
# The api hook site. verify.py reads this word to detect the group.
DETECTION = 0x40E3133C
RECIPE = compiled.ROOT / 'resources' / 'shuttersound.json'

# Stock records that the three tables clone (spec 2.4).
STOCK_ROWS, STOCK_EVENTS, STOCK_CLASSES = 0x43D64D94, 0x43D64E70, 0x4320A3CC
ROW_BYTES = 44                                        # one sound row is eleven words
STOCK_ROW_COUNT, EXTRA_ROWS = 5, 1                    # the sixth row is the picker row
WAV_ROW_LABEL = builder.WAV_LABEL_BASE                # its label id, at +0
WAV_ROW_ITEM = 0x7E20                                 # its item id, at +24
STOCK_BINDINGS, EXTRA_BINDINGS = 5, 21
STOCK_CLASS_BYTES, EXTRA_CLASS_BYTES, CLASS_FILL_AT = 0xC40, 41, 0x925

# The sound page record in the boot-copied data mirror.
PAGE_ROWS, PAGE_EVENTS, PAGE_COUNT = 0xA028CB040, 0xA028CB048, 0xA028CB050
PAGE_RECT = (0xA028CB058, 0xA028CB060)                # the list rectangle, two words
STOCK_RECT, LIST_RECT = 0x1E0, 416
# The three submit events and the refresh of the type menu.
SUBMIT_SITES, REFRESH_SITE = (0x43D9EE68, 0x43D9EE88, 0x43D9EF28), 0xA028ED100
STOCK_SUBMIT, STOCK_REFRESH = 0x405A5878, 0x405A57F4
# The outer type text call: the stock text setter.
OUTER_TEXT_SITE, OUTER_TEXT_STOCK_CALL = 0x405A5618, 0x403F2920
# The native startup private BSS size word: 8192 bytes more, for the unit state.
BSS_SIZE_SITE, STOCK_BSS_SIZE, BSS_SIZE = 0x401680E8, 0x208E000, 0x2090000
# 64-bit MOVZ and MOVK, any shift and any register.
MOVZ_X, MOVK_X = 0xD2800000, 0xF2800000

# What each hook site is, for the purpose of its edit.
HOOK_PURPOSES = {
    'api': 'audio API entry',
    'pcm': 'PCM hand-out',
    'flags': 'sound engine flags',
    'terminal': 'terminal notice',
    'fast_timer': 'fast timer tick',
    'composite': 'Cxx composite route',
    'cxx_stop': 'Cxx composite route stop',
    'notice_sync_end': 'sync notice end, callback registration retired',
    'notice_async_end': 'async notice end, callback registration retired',
    'label': 'text resolver, picker labels only',
}

# The two hand-written assembly sections of the unit. A section runs from its
# first label through the back-jump that follows its last replay slot. The
# store census reads these two ranges and no other part of the unit (spec 4.4).
ASM_SECTIONS = (('.text.hooks', 'hook_api', 'displaced_notice_async_end'),
                ('.text.labels', 'mark2_discovery_label', 'displaced_label'))
# Every store of the hand-written assembly goes to the stack frame of its
# hook, so the census needs no whitelist entry.
STORE_TARGET_WHITELIST = {}


def hook_entry(name):
    """The unit symbol that the hook site `name` branches to."""
    return 'mark2_discovery_label' if name == 'label' else 'hook_' + name


# The unit symbols that the recipe edits name: the ten hook entries, and the
# three entries of the BL and the four qwords.
ENTRIES = tuple(hook_entry(name) for name in DISPLACED) + (
    'mark2_discovery_submit', 'mark2_sound_refresh', 'mark2_outer_type_text')


def stock(eg, va, size):
    """The `size` stock bytes at VA `va` of the payload `eg`."""
    at = data_off(va)
    return eg[at:at + size]


def sound_rows(eg):
    """rp: the five stock sound rows and a sixth row cloned from the fifth.

    The sixth row is the picker row: its label id is the first picker label and
    its item id is the picker item. Every other field is the fifth row's.
    """
    rows = stock(eg, STOCK_ROWS, ROW_BYTES * STOCK_ROW_COUNT)
    require(len(rows) == ROW_BYTES * STOCK_ROW_COUNT, 'The stock sound rows at 0x43d64d94 are truncated')
    sixth = bytearray(rows[-ROW_BYTES:])
    struct.pack_into('<H', sixth, 0, WAV_ROW_LABEL)
    struct.pack_into('<I', sixth, 24, WAV_ROW_ITEM)
    return rows + bytes(sixth) * EXTRA_ROWS


def event_bindings(eg):
    """ep: the five stock event bindings and 21 clones of the first."""
    first = stock(eg, STOCK_EVENTS, 8)
    bindings = stock(eg, STOCK_EVENTS, 8 * STOCK_BINDINGS)
    require(len(bindings) == 8 * STOCK_BINDINGS and bindings == first * STOCK_BINDINGS,
            'The stock event bindings at 0x43d64e70 are not five equal pointers')
    return bindings + first * EXTRA_BINDINGS


def label_classes(eg):
    """cp: the stock label classifier (0xC40 bytes) and 41 copies of its zero byte at +0x925."""
    classes = stock(eg, STOCK_CLASSES, STOCK_CLASS_BYTES)
    require(len(classes) == STOCK_CLASS_BYTES, 'The stock label classifier at 0x4320a3cc is truncated')
    fill = classes[CLASS_FILL_AT:CLASS_FILL_AT + 1]
    require(fill == bytes(1), 'The stock label classifier byte at +0x925 is not zero')
    return classes + fill * EXTRA_CLASS_BYTES


def classifier_sites(eg):
    """The VAs of the four MOVZ/MOVK words that load the stock label classifier.

    The scan reads the whole image as words. A chain starts at a MOVZ whose
    immediate is the low half of the classifier address. It takes the MOVKs of
    the same register that follow within nine words, up to the lsl #48 one,
    and it names the classifier when the merged immediate is the classifier
    address. The stock image holds exactly one such chain, and it is the four
    words MOVZ, MOVK lsl #16, MOVK lsl #32 and MOVK lsl #48.
    """
    words = memoryview(eg)[:len(eg) & ~3].cast('I')
    chains = []
    for i, word in enumerate(words):
        if word & 0xFF800000 != MOVZ_X or word >> 5 & 0xFFFF != STOCK_CLASSES & 0xFFFF:
            continue
        reg, value, pcs = word & 31, word >> 5 & 0xFFFF, [BASE + 4 * i]
        for j in range(i + 1, min(i + 10, len(words))):
            n = words[j]
            if n & 0xFF80001F != MOVK_X | reg:
                continue
            shift = (n >> 21 & 3) * 16
            value = value & ~(0xFFFF << shift) | (n >> 5 & 0xFFFF) << shift
            pcs.append(BASE + 4 * j)
            if shift == 48:
                break
        if value == STOCK_CLASSES:
            chains.append(pcs)
    require(len(chains) == 1, 'The stock image holds %d MOVZ/MOVK chains for the label '
            'classifier 0x4320a3cc, expected exactly one' % len(chains))
    pcs = chains[0]
    shifts = [struct.unpack_from('<I', eg, pc - BASE)[0] >> 21 & 3 for pc in pcs]
    require(shifts == [0, 1, 2, 3], 'The classifier chain at %s is not the four words '
            'MOVZ, MOVK lsl #16, MOVK lsl #32, MOVK lsl #48' % hex(pcs[0]))
    return pcs


def census_sections(symbols, size):
    """The (section, start, end) ranges of the two hand-written assembly sections.

    Every hook, thunk and replay slot label of the unit must lie in its
    section's range. A block that the source adds after the last one of a
    section would otherwise reach the image outside the census.
    """
    sections = []
    for section, first, last in ASM_SECTIONS:
        start, end = symbols[first], symbols[last] + 8
        require(CAVE <= start < end <= CAVE + size,
                'The %s section of the shutter-sound unit lies outside the unit' % section)
        sections.append((section, start, end))
    for name, va in symbols.items():
        if name.startswith(('hook_', 'notice_slot_', 'displaced_')):
            home = '.text.labels' if name == 'displaced_label' else '.text.hooks'
            inside = [section for section, start, end in sections if start <= va < end]
            require(inside == [home], 'The hand-written label %s lies outside %s' % (name, home))
    return sections


def build_main(eg, code, symbols, img, detail):
    """Emit the group into `img` and set `detail['custom-shutter-sound']`.

    eg is the stock payload. code is the zero-slot unit, a bytearray: its ten
    replay slots take the stock words of their sites in place. symbols maps
    each unit symbol to its VA. img is the compose image. Every check runs
    before the first edit, so a refused input leaves code and img as they were.
    """
    recipe = json.loads(RECIPE.read_text(encoding='utf-8'))
    require(sha(code) == recipe['sha256'] and len(code) == recipe['bytes'],
            'The zero-slot shutter-sound unit differs from the reviewed recipe')
    require(CAVE + len(code) <= UNIT_LIMIT, 'The shutter-sound unit reaches the read-only table windows')
    require(not any(eg[CAVE - BASE:CAVE_END - BASE]),
            'The shutter-sound cave is not free in the stock image')
    filled = builder.fill(code, symbols, eg)
    require(sha(filled) == recipe['filled_sha256'],
            'Filled shutter-sound unit differs from the reviewed recipe')
    # Store census: the two hand-written sections of the filled unit, the
    # bytes that the recipe pins. The cave is read-only at EL0.
    sections = census_sections(symbols, len(filled))
    for _, start, end in sections:
        assert_no_cave_store_targets(filled[start - CAVE:end - CAVE], start,
                                     (CAVE, CAVE_END), STORE_TARGET_WHITELIST)

    # The three tables and the classifier chain come from the stock image.
    rp, ep, cp = sound_rows(eg), event_bindings(eg), label_classes(eg)
    pcs = classifier_sites(eg)
    # (VA, new bytes, purpose, preimage or None, expect_zero) of every edit.
    edits = []

    def edit(va, data, purpose, expect=None, expect_zero=False):
        edits.append((va, data, purpose, expect, expect_zero))

    edit(CAVE, filled, 'custom-shutter-sound unit: hooks, notice thunks, callback vector, '
         'adapter, picker and profiles; the ten replay slots hold the stock words of the input',
         expect_zero=True)
    edit(RP_AT, rp, 'custom-shutter-sound sound rows: the five stock rows and the picker row '
         '(label 0xD00, item 0x7E20)', expect_zero=True)
    edit(EP_AT, ep, 'custom-shutter-sound event bindings: the five stock qwords and 21 clones',
         expect_zero=True)
    edit(CP_AT, cp, 'custom-shutter-sound label classifier: the stock 0xC40 bytes and 41 zero '
         'class bytes', expect_zero=True)
    # Ten hook branches. The preimage is the stock word of the site, which the
    # unit replays from its slot: the tree does not carry it.
    for name, site in DISPLACED.items():
        edit(site, branch(site, symbols[hook_entry(name)]),
             'custom-shutter-sound %s: b %s; the unit replays the stock instruction'
             % (HOOK_PURPOSES[name], hook_entry(name)), expect=stock(eg, site, 4))
    # The outer type text call.
    call = struct.unpack('<I', stock(eg, OUTER_TEXT_SITE, 4))[0]
    require(call & 0xFC000000 == 0x94000000 and branch_target(call, OUTER_TEXT_SITE) == OUTER_TEXT_STOCK_CALL,
            'The stock outer type text site 0x405a5618 is not a BL to 0x403f2920')
    edit(OUTER_TEXT_SITE, branch(OUTER_TEXT_SITE, symbols['mark2_outer_type_text'], link=True),
         'custom-shutter-sound outer type text: bl 0x403f2920 -> bl mark2_outer_type_text (CUS when '
         'a custom sound is selected)', expect=struct.pack('<I', call))
    # Four classifier words: the immediate of each word becomes the classifier's new address.
    for pc in pcs:
        word = struct.unpack('<I', stock(eg, pc, 4))[0]
        shift = (word >> 21 & 3) * 16
        edit(pc, struct.pack('<I', (word & ~(0xFFFF << 5)) | (CP_AT >> shift & 0xFFFF) << 5),
             'custom-shutter-sound label classifier: the MOVZ/MOVK chain loads 0x40988000 instead '
             'of 0x4320a3cc', expect=struct.pack('<I', word))
    # Four callback qwords.
    for site in SUBMIT_SITES:
        edit(site, struct.pack('<Q', symbols['mark2_discovery_submit']),
             'custom-shutter-sound type menu: submit event -> mark2_discovery_submit',
             expect=struct.pack('<Q', STOCK_SUBMIT))
    edit(REFRESH_SITE, struct.pack('<Q', symbols['mark2_sound_refresh']),
         'custom-shutter-sound type menu: refresh and file highlight -> mark2_sound_refresh',
         expect=struct.pack('<Q', STOCK_REFRESH))
    # Five sound page fields.
    edit(PAGE_ROWS, struct.pack('<Q', RP_AT), 'custom-shutter-sound sound page: rows -> the six-row table',
         expect=struct.pack('<Q', STOCK_ROWS))
    edit(PAGE_EVENTS, struct.pack('<Q', EP_AT), 'custom-shutter-sound sound page: event bindings -> the 26-entry table',
         expect=struct.pack('<Q', STOCK_EVENTS))
    edit(PAGE_COUNT, struct.pack('<H', STOCK_ROW_COUNT + EXTRA_ROWS), 'custom-shutter-sound sound page: six rows',
         expect=struct.pack('<H', STOCK_ROW_COUNT))
    for site in PAGE_RECT:
        edit(site, struct.pack('<H', LIST_RECT), 'custom-shutter-sound sound page: list rectangle 0x1e0 -> 416',
             expect=struct.pack('<H', STOCK_RECT))
    # The BSS size word.
    edit(BSS_SIZE_SITE, struct.pack('<Q', BSS_SIZE),
         'custom-shutter-sound: native startup private BSS 0x208e000 -> 0x2090000, 8192 bytes for the unit state',
         expect=struct.pack('<Q', STOCK_BSS_SIZE))
    # Every preimage is checked against the input before the first edit.
    for va, _, _, expect, _ in edits:
        if expect is not None:
            require(stock(eg, va, len(expect)) == expect,
                    'The stock image differs at %s from the reviewed preimage of the shutter sound edits' % hex(va))

    code[:] = filled
    for va, data, purpose, expect, expect_zero in edits:
        img.put(data_off(va), data, purpose, expect_zero=expect_zero, expect=expect)
    detail['custom-shutter-sound'] = dict(
        cave=dict(window=[hex(CAVE), hex(CAVE_END)], stock_zero=True, unit_limit=hex(UNIT_LIMIT)),
        unit=dict(bytes=len(filled), sha256=recipe['sha256'], filled_sha256=recipe['filled_sha256']),
        slots={name: [hex(site), hex(symbols['displaced_' + name])] for name, site in DISPLACED.items()},
        entries={name: hex(symbols[name]) for name in ENTRIES},
        detection=hex(DETECTION),
        tables=dict(rp=[hex(RP_AT), hex(RP_AT + len(rp))], ep=[hex(EP_AT), hex(EP_AT + len(ep))],
                    cp=[hex(CP_AT), hex(CP_AT + len(cp))]),
        classifier=dict(stock=hex(STOCK_CLASSES), table=hex(CP_AT), sites=[hex(pc) for pc in pcs]),
        bss=dict(site=hex(BSS_SIZE_SITE), stock=hex(STOCK_BSS_SIZE), size=hex(BSS_SIZE)),
        store_census=dict(window=[hex(CAVE), hex(CAVE_END)], whitelist=len(STORE_TARGET_WHITELIST),
                          sections={section: [hex(start), hex(end)] for section, start, end in sections}),
        edits=dict(unit=1, tables=3, hooks=len(DISPLACED), outer_type_text=1, classifier=len(pcs),
                   qwords=len(SUBMIT_SITES) + 1, sound_page=3 + len(PAGE_RECT), bss=1, total=len(edits)))
