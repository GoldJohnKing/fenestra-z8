"""P2 execution-level proof of the four-site hook chain (unicorn 2.1.4).

Two machines run the integrated image's chain wiring exactly as the
camera would reach it, following the fork's spaf differential suite
pattern (z8spaf/diff.Lab): map the real unit and reference bytes, stand
mocks in for the stock leaves, run one entry with a register set, and
assert exit, sp, the output stores and the mock call log.

test_menu_text_chain_four_inputs walks the 0x4032E130 chain (design
section 9) with the four canonical inputs.  The mapped image is the
integrated Stage 2 state: the relocated shutter-sound unit
(units_relocated/shuttersound.unit at 0x40A08000, its back-jump already
retargeted to T1 = 0x401EC470), the site words 0x4032E130 (apply_final's
branch to mark2_discovery_label) and 0x4032E134 (Stage 0's branch to the
relocated spaf_menu_text), the fenestra hole bytes from the P0 reference
image out-p0-b/main.main (live_ui_menu_text at 0x401EC470, the ext-menu
title lookup and its tables, live_old_menu_text at 0x401FDE38 with the
live_menu_text_resume constant), and the relocated spaf-core unit
(spaf_menu_text at 0x40A311A8).  Four inputs:

* 0xD00 (language 36): the shutter-sound segment self-serves -- the
  picker's language guard (>= 36) writes null outputs and rets, so the
  run never touches the picker state.
* 0x1F50 (language 0): the fenestra segment self-serves through the REAL
  ext-menu lookup bytes and its REAL P0 tables/strings.  Note the brief
  and the design say "fenestra 0xC52..0xCB6"; the fenestra label space
  is actually 0x1F40..0x1F4A and 0x1F50..0x1F6F (the disassembly at
  0x401EC470 in out-p0-b/main.main: cmp/sub against 0x1F40/0xA and
  0x1F50/0x1F).  0xC52..0xCB6 is the fork's feature-string space, which
  the chain serves through the final stock resolver reading the fork's
  NFP superset tables -- the same code path as the all-miss input.
* 0xCB3 (language 0): the spaf segment self-serves (the SP page title
  intercept: string 0x4327AA00, length 64).  The title id moved here
  from 0xC41 on 2026-12-06 (see the next test).
* 0x100 (language 0): every segment misses; the spaf segment's inline
  stock resolver serves the id from the synthetic RAM tables.

Every run must return to the original caller (the Lab sentinel holds
x30) with the stack pointer back at its entry value.

test_string_id_3137_reaches_the_fork_tables is the regression case of
that id move.  0xC41 is decimal 3137, the first string id of the fork's
opengate-nraw group (vendor/z8patch/shared.py STRING_IDS).  Before the
move the spaf segment intercepted the id, and the image-size page of the
composed menu showed the SP title in place of the N-RAW 3:2 row.  The
run maps the fork string tables of the integrated image
(NFP_AIO_BUILD_DIR) in their firmware shape: the stock directory pair
the resolver reads, the language directory, the superset offset table
of the language and its feature text block.  The chain must return the
text of id 3137, and that text must differ from the SP title.  The
expectation comes from the stock string the fork derives the label from
(z8opengate/e1.py labels), not from the image under test.

test_writer_chain_path walks the 0x40EA3638 natural chain in its
post-Stage-1 state: the fenestra word bl live_writer_wrap (0x401E3D40,
the P0 image already carries it; before Stage 1 the site holds the fork
word bl 0x409F262C -- facts.json chain).  The mapped pieces: the
live_writer_wrap hole bytes (whose live_old_writer constant is the baked
bl 0x409F262C), and the fork's category-1 precapture unit at its
same-address cave (vendor/resources/precapture.bin at 0x409F0000).  The
run passes op != 0, so fenestra skips its handoff, calls the constant
(the fork wrapper), whose miss path tail-branches to the original writer
0x406CC134.  The original entry is stubbed as a recording mock; the
fenestra state getter 0x401E206C is stubbed to 0 (no live UiState, the
miss condition).  The assertions: the original entry was reached with
the caller's (op, mode, J) intact, the return code flows back, and the
stack is balanced.

Fixtures: out-p0-b/main.main (the P0 reference image) and the frozen
unit files.  The regression case also needs the integrated pipeline
output (NFP_AIO_BUILD_DIR, default <worktree>/out-aio-f1).  Tests skip
when a fixture or unicorn is absent.
"""
import os
import struct
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
AIO = TESTS.parent
if str(AIO) not in sys.path:
    sys.path.insert(0, str(AIO))

import bundle  # noqa: E402  (module under test, one directory up)

WORKTREE_ROOT = TESTS.parents[5]
BASE = bundle.BASE
PAGE = 0x1000

P0_MAIN = WORKTREE_ROOT / 'out-p0-b' / 'main.main'
UNITS = AIO / 'units_relocated'
PRECAPTURE = AIO / 'vendor' / 'resources' / 'precapture.bin'

_P0_BYTES: bytes | None = None
_INTEGRATED_BYTES: bytes | None = None


def _p0() -> bytes:
    """The P0 reference image bytes, read once (callers check first)."""
    global _P0_BYTES
    if _P0_BYTES is None:
        _P0_BYTES = P0_MAIN.read_bytes()
    return _P0_BYTES


def _build_dir() -> Path | None:
    """The integrated pipeline output directory (NFP_AIO_BUILD_DIR,
    default <worktree>/out-aio-f1), or None when it is absent."""
    override = os.environ.get('NFP_AIO_BUILD_DIR')
    for candidate in (override, WORKTREE_ROOT / 'out-aio-f1'):
        if candidate and (Path(candidate) / 'main.main').is_file():
            return Path(candidate)
    return None


def _integrated() -> bytes:
    """The integrated image bytes of the build directory, read once."""
    global _INTEGRATED_BYTES
    if _INTEGRATED_BYTES is None:
        _INTEGRATED_BYTES = (_build_dir() / 'main.main').read_bytes()
    return _INTEGRATED_BYTES

try:
    bundle.ensure_vendor()
    from z8spaf.diff import Lab  # noqa: E402  (the fork's unicorn harness)
    LAB_IMPORT_ERROR = None
except ImportError as exc:  # unicorn not installed in this environment
    Lab = None
    LAB_IMPORT_ERROR = exc


# ---------------------------------------------------------------- encoding

def b_word(at: int, target: int, link: bool = False) -> int:
    """Encode a B/BL word independently of the module under test."""
    delta = target - at
    assert delta % 4 == 0 and -(1 << 27) <= delta < (1 << 27)
    return (0x94000000 if link else 0x14000000) | ((delta // 4) & 0x3FFFFFF)


def b_target(at: int, word: int) -> int:
    """Decode a B/BL word independently of the module under test."""
    op = word >> 26
    assert op in (5, 37), f'not a B/BL word at {at:#x}: {word:#x}'
    imm = ((word & 0x3FFFFFF) ^ 0x2000000) - 0x2000000
    return at + imm * 4


def _movz_x(rd: int, imm: int, shift: int = 0) -> int:
    return 0xD2800000 | ((shift // 16) << 21) | (imm << 5) | rd


def _movk_x(rd: int, imm: int, shift: int = 0) -> int:
    return 0xF2800000 | ((shift // 16) << 21) | (imm << 5) | rd


RET = 0xD65F03C0


def _caller_site() -> bytes:
    """The 0x40EA3638 call site plus its return continuation.

    The site word is the fenestra bl live_writer_wrap (the post-Stage 1
    state).  The continuation at 0x40EA363C is a test-only trampoline:
    it loads the Lab sentinel into x30 and rets, so the run ends exactly
    when the chain returns to the original caller's continuation -- the
    camera would simply keep executing stock code there.
    """
    low = SENTINEL_VA & 0xFFFF
    high = (SENTINEL_VA >> 16) & 0xFFFF
    return struct.pack('<IIIII',
                       FEN_WORD,
                       _movz_x(30, low),
                       _movk_x(30, high, 16),
                       RET,
                       0)


def _p0_page(page_va: int) -> bytes:
    off = page_va - BASE
    return _p0()[off:off + PAGE]


def _fixture_ok() -> bool:
    return P0_MAIN.is_file() and UNITS.is_dir() and PRECAPTURE.is_file()


def _skip_missing(test, integrated: bool):
    """Skip a test when unicorn or a fixture is absent.  integrated
    also needs the integrated pipeline output directory."""
    if Lab is None:
        return unittest.skip(
            f'unicorn import failed: {LAB_IMPORT_ERROR}')(test)
    if not _fixture_ok():
        return unittest.skip(
            'missing fixtures (out-p0-b/main.main, units_relocated, '
            'vendor/resources/precapture.bin)')(test)
    if integrated and _build_dir() is None:
        return unittest.skip(
            'missing fixture (the integrated build directory: '
            'NFP_AIO_BUILD_DIR or out-aio-f1)')(test)
    return test


def _skip_without_fixtures(test):
    return _skip_missing(test, integrated=False)


def _skip_without_integrated(test):
    return _skip_missing(test, integrated=True)


# ------------------------------------------------------- the mapped state

# Chain geometry (facts.json chain + windows.json entries).
SITE_HEAD = 0x4032E130          # apply_final writes it
SITE_INNER = 0x4032E134         # Stage 0 writes it (the inner link)
FEN_WORD = 0x97CD01C2           # the fenestra bl live_writer_wrap word
WRITER_SITE = 0x40EA3638        # the natural-chain site (post-Stage 1)
LIVE_WRITER_WRAP = 0x401E3D40   # fenestra live_writer_wrap
LIVE_OLD_WRITER_CALL = 0x401E3DCC  # the wrap's baked bl live_old_writer
UI_STATE_FN = 0x401E206C        # fenestra state getter (mocked to 0)
LIVE_OLD_WRITER = 0x409F262C    # the wrap's baked constant: the fork entry
ORIG_WRITE = 0x406CC134         # the original still-image writer
RESTORE_HELPER = 0x401E6988     # live_writer_wrap's out-of-line epilogue

# The fenestra hole pages live_ui_menu_text and its callees occupy.
FEN_LIVE_UI_PAGE = 0x401EC000   # live_ui_menu_text (T1 = 0x401EC470)
FEN_EXT_LOOKUP_PAGE = 0x401B3000  # v71nf_ext_menu_lookup_text
FEN_EXT_TABLES_PAGE = 0x401C6000  # the ext-menu title tables
FEN_EXT_STRING_PAGE = 0x401C8000  # the title strings
FEN_OLD_MENU_PAGE = 0x401FD000  # live_old_menu_text (resume constant)

# The shutter-sound hit input: language >= 36 keeps the picker state
# (the global K) untouched -- the picker writes null outputs and rets.
WAV_LABEL = 0xD00
WAV_LANG = 0x24                 # 36: the picker's language guard

# The fenestra hit input: an ext-menu title id (the REAL fenestra label
# space; see the module docstring for the 0xC52..0xCB6 correction).
FEN_LABEL = 0x1F50
FEN_TABLE_BASE = 0x401C6E98     # the ext-menu title table (language 0)

# The spaf hit input: the SP page title (core.S .Lclassify_title).
# The title message id moved from 0xC41 to 0xCB3 on 2026-12-06: 0xC41 is
# decimal 3137, the first string id of the fork's opengate-nraw group,
# and the intercept put the SP title in place of the N-RAW 3:2 row.
SPAF_TITLE_MSG = 0xCB3
SPAF_TITLE_VA = 0x4327AA00      # the title string constant (language 0)
SPAF_TITLE_LEN = 0x40           # 64
SPAF_TITLE_LANG8_VA = 0x4327AA40  # the language-8 title variant
SPAF_TITLE_LANG8_LEN = 0x14     # 20

# The all-miss input: a stock message id served by the inline resolver.
STOCK_MSG = 0x100

# The shutter-sound hit below the language guard: the picker state the
# label lookup reads.  vendor/z8shuttersound/firmware/picker.c puts the
# struct picker behind the pointer constant K = 0xA04B89600; the compiled
# unit reads count at +0xC, label_bytes[] at +0x4C and files[] at +0x9C
# (226 B per file, the UTF-16 label first).  The fork's own integration
# test (verify_integration.py) reaches the same lookup through a real
# card import; here the scanned state is planted the way its Lab plants
# the record (fix wave 1, finding I-4).
PICKER_K = 0xA04B89600
PICKER_COUNT = PICKER_K + 0xC
PICKER_LABEL_BYTES = PICKER_K + 0x4C
PICKER_FILES = PICKER_K + 0x9C
PICKER_FILE_BYTES = 0xE2
WAV_NAME = 'test.wav'              # the card's scanned entry (18 B UTF-16)
PICKER_LABEL_1 = 0xD01                  # picker label 1 (0xD00 is the Load row)

# Synthetic RAM tables for the spaf segment's inline stock resolver (the
# same shape as the fork's test_spaf_diff_core synthetic memory).
GLOBALS_PAGE = 0xA02F2A000      # [0xA02F2AC38] pool dir, [0xA02F2AC48] lang dir
LANG_DIR_VA = 0x50010000        # the language directory array
POOL_DIR_VA = 0x50012000        # the blob directory array
LANG0_TABLE_VA = 0x50014000     # language 0 offset table
LANG0_POOL_VA = 0x50015000      # language 0 string pool
LANG0_POOL = b'\x11' * 8        # one 8-byte string at offset 0
LIMIT_PAGE = 0xA0281C000        # [0xA0281CD5C] the boundary word
TEXT_LIMIT = 0xFFFF             # the stock boot value: no limit

# The resolver's output slots.
OUT_STR_VA = 0x50020000
OUT_LEN_VA = 0x50020008

# ------------------------------------------------- the fork string tables
#
# The integrated image carries the tables the fork compose writes
# (vendor/z8patch/shared.py, Strings.emit).  The stock resolver and its
# directory pair stay; every language directory entry names a new
# offset table, the offsets stay relative to the stock string pool of
# the language, and the feature strings are UTF-16 from FORK_TEXT_VA.
# The stock initializer 0x403EDF3C installs the directory pair through
# the two four-word x0 loads below (core.S, the RAM work tables note).
LANGUAGES = 36
STOCK_POOL_DIR_VA = 0x439DAF58
STOCK_LANG_DIR_VA = 0x4327C5A0
STOCK_INIT_POOL_LOAD = 0x403EE44C
STOCK_INIT_LANG_LOAD = 0x403EE474
FORK_TEXT_VA = 0x40A50000
# The registry of the fork's string ids: STRING_IDS[name] = (first id,
# count).  opengate-nraw owns 3137, the id the SP title used to ride.
from z8patch.shared import STRING_IDS  # noqa: E402  (the vendored registry)

NRAW_LABEL_ID = STRING_IDS['opengate-nraw'][0]
FORK_FIRST_ID = min(first for first, count in STRING_IDS.values())
# The stock string the fork derives that label from: z8opengate/e1.py
# labels() swaps the 3:2 height into stock string 2034.
STOCK_SIZE_LABEL_ID = 2034
# The boot data mirror: RAM 0xA02808000 holds image offset 0x4B13000
# (z8patch/image.py DATA_VA and DATA_OFF).
MIRROR_VA, MIRROR_OFF = 0xA02808000, 0x4B13000

STACK_TOP = 0x7E001000          # the Lab's sp at every call start
SENTINEL_VA = 0x7E100000        # where a returning function lands

# Canary register no chain segment writes (prove pass-through).
X4_CANARY = 0x4444AAAA4444BBBB


def _image_bytes(image: bytes, va: int, size: int) -> bytes:
    """size bytes of an image at the firmware address va."""
    return bytes(image[va - BASE:va - BASE + size])


def _movz_chain(image: bytes, va: int) -> int:
    """The value the four-word movz/movk chain at va builds."""
    value = 0
    for step in range(4):
        word = struct.unpack('<I', _image_bytes(image, va + 4 * step, 4))[0]
        shift = ((word >> 21) & 3) * 16
        part = (word >> 5) & 0xFFFF
        if word & 0xFF800000 == 0xD2800000:      # movz
            value = part << shift
        else:
            assert word & 0xFF800000 == 0xF2800000, \
                f'not a movk at {va + 4 * step:#x}'
            value |= part << shift
    return value


def _string_at(image: bytes, language: int, ident: int) -> str:
    """String ident of one language through the stock directory pair of
    an image: the resolver's rule, in Python."""
    table = struct.unpack('<Q', _image_bytes(
        image, STOCK_LANG_DIR_VA + 8 * language, 8))[0]
    pool = struct.unpack('<Q', _image_bytes(
        image, STOCK_POOL_DIR_VA + 8 * language, 8))[0]
    start, end = struct.unpack('<ii', _image_bytes(image, table + 4 * ident, 8))
    return _image_bytes(image, pool + start, end - start).decode('utf-16le')


class _ForkStringTables:
    """The fork string tables of one language of the integrated image.

    The object reads what the resolver of spaf_menu_text walks: the
    language directory entry and the pool directory entry of the
    language, the offset table the first one names, and the text block
    the table's feature ids point into.  mount() maps each piece at its
    firmware address.  The string of NRAW_LABEL_ID is read ahead as
    (string_va, length) for the assertions.
    """

    def __init__(self, image: bytes, language: int):
        self.image = image
        self.language = language
        self.lang_dir = _image_bytes(image, STOCK_LANG_DIR_VA, 8 * LANGUAGES)
        self.pool_dir = _image_bytes(image, STOCK_POOL_DIR_VA, 8 * LANGUAGES)
        self.table_va = struct.unpack_from('<Q', self.lang_dir, 8 * language)[0]
        self.pool_va = struct.unpack_from('<Q', self.pool_dir, 8 * language)[0]
        # The languages share one table length: a neighbour's entry
        # gives the stride of this language's table.
        neighbour = language + 1 if language + 1 < LANGUAGES else language - 1
        stride = abs(struct.unpack_from('<Q', self.lang_dir, 8 * neighbour)[0]
                     - self.table_va)
        assert stride % 4 == 0 and stride // 4 > NRAW_LABEL_ID + 1, \
            'the offset table is too short'
        self.entries = stride // 4
        self.table = _image_bytes(image, self.table_va, stride)
        # The feature text block of the language runs from its first
        # feature string to the end mark behind its last one.  The
        # label of opengate-nraw is a string inside the block.
        self.block_va = self.pool_va + self.offset(FORK_FIRST_ID)
        block_end = self.pool_va + self.offset(self.entries - 1)
        start, end = self.offsets(NRAW_LABEL_ID)
        self.string_va = self.pool_va + start
        self.length = end - start
        assert FORK_TEXT_VA <= self.block_va <= self.string_va < block_end
        self.block = _image_bytes(image, self.block_va, block_end - self.block_va)

    def offset(self, index: int) -> int:
        """The pool offset at one table index.  The offsets are signed
        32-bit words (the resolver sign-extends them); the last index is
        the end mark behind the last string."""
        return struct.unpack_from('<i', self.table, 4 * index)[0]

    def offsets(self, ident: int) -> tuple[int, int]:
        """The (start, end) pool offsets of string ident: the table
        entry and the one behind it."""
        return self.offset(ident), self.offset(ident + 1)

    def mount(self, lab: 'Lab') -> None:
        """Map the tables in their firmware shape."""
        # The directory pair in the resolver's globals page.
        lab.map(GLOBALS_PAGE,
                _globals_page(STOCK_POOL_DIR_VA, STOCK_LANG_DIR_VA))
        # The boundary word, on the boot data mirror page that holds it.
        lab.map(LIMIT_PAGE, _image_bytes(
            self.image, BASE + MIRROR_OFF + (LIMIT_PAGE - MIRROR_VA), PAGE))
        lab.map(STOCK_LANG_DIR_VA, self.lang_dir)
        lab.map(STOCK_POOL_DIR_VA, self.pool_dir)
        lab.map(self.table_va, self.table)
        lab.map(self.block_va, self.block)
        # The fork page data that carries the SP title strings.
        lab.map(SPAF_TITLE_VA, _image_bytes(
            self.image, SPAF_TITLE_VA,
            SPAF_TITLE_LANG8_VA + SPAF_TITLE_LANG8_LEN - SPAF_TITLE_VA))


def _picker_page() -> bytes:
    """The picker record after one WAV was scanned: count 1, its label
    length and its display label."""
    page = bytearray(PAGE)
    label = WAV_NAME.encode('utf-16le')
    struct.pack_into('<I', page, PICKER_COUNT - (PICKER_K & -PAGE), 1)
    struct.pack_into('<I', page,
                     PICKER_LABEL_BYTES - (PICKER_K & -PAGE), len(label))
    at = PICKER_FILES - (PICKER_K & -PAGE)
    page[at:at + len(label)] = label
    return bytes(page)


def _menu_lab(tables: _ForkStringTables | None = None) -> 'Lab':
    """One machine holding the integrated chain's mapped state.

    tables None mounts the synthetic resolver tables of the four-input
    walk.  A _ForkStringTables object mounts the fork string tables of
    the integrated image in their firmware shape instead.
    """
    import json
    lab = Lab()
    windows = json.loads((AIO / 'windows.json').read_text())
    mark2 = int(windows['units']['shuttersound']['entries']
                ['mark2_discovery_label'], 16)
    spaf_text = int(windows['units']['spaf-core']['entries']
                    ['spaf_menu_text'], 16)
    # The two site words, encoded here (not by the module under test) and
    # cross-checked against the frozen references.
    assert mark2 == int(bundle.CHAIN['0x4032E130']['fork_entry'], 16)
    sites = struct.pack('<II', b_word(SITE_HEAD, mark2),
                        b_word(SITE_INNER, spaf_text))
    lab.map(SITE_HEAD, sites)
    # The relocated units.
    lab.map(0x40A08000, (UNITS / 'shuttersound.unit').read_bytes())
    lab.map(0x40A31168, (UNITS / 'spaf-core.unit').read_bytes())
    # The fenestra hole pages (P0 reference bytes).
    for page in (FEN_LIVE_UI_PAGE, FEN_EXT_LOOKUP_PAGE,
                 FEN_EXT_TABLES_PAGE, FEN_EXT_STRING_PAGE,
                 FEN_OLD_MENU_PAGE):
        lab.map(page, _p0_page(page))
    if tables is None:
        # Synthetic RAM: the resolver globals, the boundary word, the
        # per-language directories, the offset table, the pool, the
        # outputs.
        lab.map(GLOBALS_PAGE, _globals_page(POOL_DIR_VA, LANG_DIR_VA))
        limit = bytearray(PAGE)
        struct.pack_into('<I', limit, 0xA0281CD5C - LIMIT_PAGE, TEXT_LIMIT)
        lab.map(LIMIT_PAGE, bytes(limit))
        lab.map(LANG_DIR_VA, _dir_array(LANG0_TABLE_VA))
        lab.map(POOL_DIR_VA, _dir_array(LANG0_POOL_VA))
        table = bytearray(PAGE)
        struct.pack_into('<II', table, 4 * STOCK_MSG, 0, len(LANG0_POOL))
        lab.map(LANG0_TABLE_VA, bytes(table))
        lab.map(LANG0_POOL_VA, LANG0_POOL)
    else:
        tables.mount(lab)
    lab.map(OUT_STR_VA & -PAGE, bytes(PAGE))
    # The picker state behind K (one scanned WAV entry).
    lab.map(PICKER_K & -PAGE, _picker_page())
    return lab


def _globals_page(pool_dir: int, lang_dir: int) -> bytes:
    """The resolver's globals page: the pool directory pointer at
    0xA02F2AC38 and the language directory pointer at 0xA02F2AC48."""
    page = bytearray(PAGE)
    struct.pack_into('<Q', page, 0xA02F2AC38 - GLOBALS_PAGE, pool_dir)
    struct.pack_into('<Q', page, 0xA02F2AC48 - GLOBALS_PAGE, lang_dir)
    return bytes(page)


def _dir_array(slot0: int) -> bytes:
    page = bytearray(PAGE)
    struct.pack_into('<Q', page, 0, slot0)     # language 0
    return bytes(page)


def _fen_hit_expectation() -> tuple[int, int]:
    """The 0x1F50 language-0 title (pointer, byte length) from the P0
    reference image -- the ground truth the run must reproduce."""
    entry = FEN_TABLE_BASE + 0x18   # id 0x1F50, language 0 slot
    string_va = struct.unpack_from('<Q', _p0(), entry - BASE)[0]
    chars = 0
    while struct.unpack_from('<H', _p0(), string_va - BASE + 2 * chars)[0]:
        chars += 1
    return string_va, 2 * chars


class MenuTextChainTests(unittest.TestCase):

    @_skip_without_fixtures
    def test_menu_text_chain_four_inputs(self):
        string_va, string_len = _fen_hit_expectation()
        cases = [
            # (name, w0, w1, expected stores)
            ('shuttersound hit 0xD00', WAV_LANG, PICKER_LABEL_1,
             [(OUT_STR_VA, 8, 0), (OUT_LEN_VA, 4, 0)]),
            ('fenestra hit 0x1F50', 0, FEN_LABEL,
             [(OUT_STR_VA, 8, string_va), (OUT_LEN_VA, 4, string_len)]),
            ('spaf hit 0xCB3', 0, SPAF_TITLE_MSG,
             [(OUT_STR_VA, 8, SPAF_TITLE_VA), (OUT_LEN_VA, 4, SPAF_TITLE_LEN)]),
            ('all miss 0x100', 0, STOCK_MSG,
             [(OUT_STR_VA, 8, LANG0_POOL_VA), (OUT_LEN_VA, 4, len(LANG0_POOL))]),
        ]
        for name, lang, msg, expected in cases:
            with self.subTest(name):
                lab = _menu_lab()
                result = lab.call(SITE_HEAD, w0=lang, w1=msg,
                                  x2=OUT_STR_VA, x3=OUT_LEN_VA,
                                  x4=X4_CANARY)
                # Control returned to the original caller (the sentinel
                # holds the caller's return address), the stack pointer
                # is back at its entry value, and x30 still names the
                # caller: the whole chain unwound instead of looping.
                self.assertEqual(result.exit, 'return',
                                 f'pc stopped at {result.regs["pc"]:#x}')
                self.assertEqual(result.regs['sp'], STACK_TOP)
                self.assertEqual(result.regs['x30'], SENTINEL_VA)
                # The argument registers survived the chain (each hit
                # path gates on them), and the canary register too.
                self.assertEqual(result.regs['x4'], X4_CANARY)
                # The segment that hit wrote exactly its outputs.
                self.assertEqual(result.stores, expected,
                                 f'stores: {result.stores!r}')

    @_skip_without_integrated
    def test_string_id_3137_reaches_the_fork_tables(self):
        """The regression case of the title id move (2026-12-06).

        Before the move the spaf segment intercepted 0xC41 (decimal
        3137): the image-size page of the composed menu asked for
        string 3137 and got the SP title.  Now every segment misses the
        id, and the spaf segment's inline stock resolver serves it from
        the fork string tables of the integrated image.  The expected
        text follows the fork's rule for that label: the stock string
        2034 of the language with the 3:2 height (z8opengate/e1.py
        labels(); these two languages write the height without a
        separator).
        """
        image = _integrated()
        self.assertEqual(NRAW_LABEL_ID, 0xC41)
        self.assertEqual(FORK_FIRST_ID, NRAW_LABEL_ID)
        # The directory pair the Lab installs is the pair the stock
        # initializer of this image installs.
        self.assertEqual(_movz_chain(image, STOCK_INIT_POOL_LOAD),
                         STOCK_POOL_DIR_VA)
        self.assertEqual(_movz_chain(image, STOCK_INIT_LANG_LOAD),
                         STOCK_LANG_DIR_VA)
        pinned = {0: '[FX] 8256×5504  30p', 8: '[FX] 8256x5504;  30p'}
        for language in (0, 8):
            with self.subTest(language=language):
                expected = _string_at(_p0(), language,
                                      STOCK_SIZE_LABEL_ID).replace('4644', '5504')
                self.assertEqual(expected, pinned[language])
                tables = _ForkStringTables(image, language)
                lab = _menu_lab(tables)
                result = lab.call(SITE_HEAD, w0=language, w1=NRAW_LABEL_ID,
                                  x2=OUT_STR_VA, x3=OUT_LEN_VA,
                                  x4=X4_CANARY)
                self.assertEqual(result.exit, 'return',
                                 f'pc stopped at {result.regs["pc"]:#x}')
                self.assertEqual(result.regs['sp'], STACK_TOP)
                self.assertEqual(result.regs['x30'], SENTINEL_VA)
                self.assertEqual(result.regs['x4'], X4_CANARY)
                # The resolver wrote its two outputs.
                self.assertEqual([(va, width) for va, width, _ in result.stores],
                                 [(OUT_STR_VA, 8), (OUT_LEN_VA, 4)])
                _, _, string_va = result.stores[0]
                _, _, length = result.stores[1]
                shown = bytes(lab._uc.mem_read(string_va, length)).decode('utf-16le')
                # The text is the fork table's string 3137.
                self.assertEqual(shown, expected)
                self.assertEqual((string_va, length),
                                 (tables.string_va, tables.length))
                # The answer before the fix was the SP title of the
                # language: neither the pointer nor the text may be it.
                if language == 8:
                    title_va, title_len = SPAF_TITLE_LANG8_VA, SPAF_TITLE_LANG8_LEN
                else:
                    title_va, title_len = SPAF_TITLE_VA, SPAF_TITLE_LEN
                self.assertNotEqual((string_va, length), (title_va, title_len))
                title = bytes(lab._uc.mem_read(title_va, title_len)).decode('utf-16le')
                self.assertNotEqual(shown, title)

    @_skip_without_fixtures
    def test_shuttersound_hit_runs_the_wav_label_lookup(self):
        """Fix wave 1 (I-4).  The 0xD00 hit above leaves through the
        language-36 early return.  Below the guard, with a picker label,
        the shutter-sound segment reads the scanned entry out of the
        picker record K and returns its label pointer and byte length:
        the lookup path the first freeze never executed, for every
        language the guard lets through."""
        label = WAV_NAME.encode('utf-16le')
        lab = _menu_lab()
        for language in range(36):
            with self.subTest(language=language):
                result = lab.call(SITE_HEAD, w0=language, w1=PICKER_LABEL_1,
                                  x2=OUT_STR_VA, x3=OUT_LEN_VA,
                                  x4=X4_CANARY)
                self.assertEqual(result.exit, 'return',
                                 f'pc stopped at {result.regs["pc"]:#x}')
                self.assertEqual(result.regs['sp'], STACK_TOP)
                self.assertEqual(result.regs['x30'], SENTINEL_VA)
                self.assertEqual(result.regs['x4'], X4_CANARY)
                self.assertEqual(result.stores,
                                 [(OUT_STR_VA, 8, PICKER_FILES),
                                  (OUT_LEN_VA, 4, len(label))])
                # The pointer names the scanned entry's label.
                shown = bytes(lab._uc.mem_read(PICKER_FILES, len(label)))
                self.assertEqual(shown.decode('utf-16le'), WAV_NAME)
        # The controls inside the same path: a label past the scanned
        # count reaches the lookup and comes back empty, and so does
        # the first label once the record holds no entry.
        empty = [(OUT_STR_VA, 8, 0), (OUT_LEN_VA, 4, 0)]
        result = lab.call(SITE_HEAD, w0=0, w1=PICKER_LABEL_1 + 1,
                          x2=OUT_STR_VA, x3=OUT_LEN_VA, x4=X4_CANARY)
        self.assertEqual(result.exit, 'return')
        self.assertEqual(result.stores, empty)
        lab = _menu_lab()
        lab._uc.mem_write(PICKER_COUNT, struct.pack('<I', 0))
        result = lab.call(SITE_HEAD, w0=0, w1=PICKER_LABEL_1,
                          x2=OUT_STR_VA, x3=OUT_LEN_VA, x4=X4_CANARY)
        self.assertEqual(result.exit, 'return')
        self.assertEqual(result.stores, empty)


class WriterChainTests(unittest.TestCase):

    @_skip_without_fixtures
    def test_writer_chain_path(self):
        # The site word must be the fenestra bl (the post-Stage 1 state
        # this test simulates; the P0 image carries it already, the fork
        # word bl 0x409F262C is the pre-Stage 1 state facts.json pins).
        word = struct.unpack_from('<I', _p0(), WRITER_SITE - BASE)[0]
        self.assertEqual(word, FEN_WORD)
        self.assertEqual(b_target(WRITER_SITE, word), LIVE_WRITER_WRAP)
        # The wrap's live_old_writer constant must be the baked bl to
        # the fork precapture entry -- the link the natural chain rides.
        baked = struct.unpack_from('<I', _p0(),
                                   LIVE_OLD_WRITER_CALL - BASE)[0]
        self.assertEqual(baked, b_word(LIVE_OLD_WRITER_CALL,
                                       LIVE_OLD_WRITER, link=True))
        lab = Lab()
        lab.map(WRITER_SITE, _caller_site())
        # live_writer_wrap and its out-of-line epilogue helper.
        lab.map(LIVE_WRITER_WRAP & -PAGE,
                _p0_page(LIVE_WRITER_WRAP & -PAGE))
        lab.map(RESTORE_HELPER & -PAGE, _p0_page(RESTORE_HELPER & -PAGE))
        # The fork's precapture unit at its same-address cave.
        lab.map(0x409F0000, PRECAPTURE.read_bytes())
        # The fenestra state getter: no live UiState (the miss
        # condition).  The original writer: record and return.
        lab.mock(UI_STATE_FN, 'ui_state', ret=0)
        lab.mock(ORIG_WRITE, 'orig_write', ret=0)
        op, mode, job = 1, 0, 0xA05160000
        result = lab.call(WRITER_SITE, w0=op, w1=mode, x2=job,
                          x4=X4_CANARY)
        # The original writer was reached with the caller's arguments
        # intact -- the whole chain passed them through untouched.  The
        # two mocks record the live registers at their entries, so
        # x0..x2 still name (op, mode, J) at both; the fork wrapper's
        # tail leaves its branch-target constant in x3 at orig_write.
        self.assertEqual([name for name, _ in result.calls],
                         ['ui_state', 'orig_write'])
        self.assertEqual(result.calls[1][1][:3], [op, mode, job])
        self.assertEqual(result.calls[1][1][4], X4_CANARY)
        # Control returned to the original caller's continuation
        # (the trampoline lands on the sentinel), the stack pointer is
        # back at its entry value, and the original's return code
        # flows back through both wrappers.
        self.assertEqual(result.exit, 'return',
                         f'pc stopped at {result.regs["pc"]:#x}')
        self.assertEqual(result.regs['sp'], STACK_TOP)
        self.assertEqual(result.regs['x0'], 0)
        self.assertEqual(result.regs['x4'], X4_CANARY)
        # Nothing else ran: the fork wrapper took its miss path (op != 0)
        # and wrote nothing outside the Lab stack.
        self.assertEqual(result.stores, [])


if __name__ == '__main__':
    unittest.main()
