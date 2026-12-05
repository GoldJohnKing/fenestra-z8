"""P2 final step: the CHAIN table and apply_final().

apply_final runs after audit_nofenestra_final (design section 7, the final
block; section 9 for the chain).  It owns exactly eight bytes plus the Build
ID site: the 0x4032E130 chain head (assert the pinned fenestra branch
b 0x401EC470 = T1, write the relocated shutter-sound entry branch), the
0x403DB694 delayed spaf hook (assert the stock word 0x7100181F, write the
relocated spaf_menu_page branch), a decode re-check of both written words
and of the inner link 0x4032E134 (Stage 0 territory, apply_final only
verifies), and a Build ID restamp with the fenestra stamp_build_id formula
(build.py 145..149, ID_OFF as a MAIN-relative offset).

The runtime chain the two words install (design section 9):

  0x4032E130 -> mark2_discovery_label (0x40A0C710, relocated)
      WAV labels 0xD00..0xD14 self-served; miss replays the stock word
      (displaced slot) and back-jumps to T1 = 0x401EC470
  -> live_ui_menu_text (fenestra, Stage 1 bytes)
      fenestra labels 0x1F40..0x1F4A / 0x1F50..0x1F6F self-served; miss
      replays the stock word via live_old_menu_text and resumes at
      0x4032E134
  -> b spaf_menu_text (0x40A311A8, the Stage 0 write)
      SP labels 0xC40/0xC41 self-served; miss runs the inline stock
      resolver and rets

0x40EA3638 needs no wiring (the fork bl 0x409F262C is exactly the Stage 1
pre-image; Stage 1 overwrites it with the fenestra bl and the runtime chain
closes through the live_old_writer constant).  0x40D60EC8, 0x40618B84 and
0x40618BE0 stay fenestra by the Task 7 skip rules.

Fixtures: synthetic MAIN-sized images (the two sites plus the Build ID
span fit well below 4 MiB).  The expected branch words are computed by an
independent local encoder, not by the module under test.
"""
import hashlib
import struct
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
AIO = TESTS.parent
if str(AIO) not in sys.path:
    sys.path.insert(0, str(AIO))

import bundle  # noqa: E402  (module under test, one directory up)

BASE = bundle.BASE

# The two sites, their pinned pre-images and the Build ID geometry.
SITE_HEAD = 0x4032E130       # the chain head (the stock resolver entry)
SITE_SPAF = 0x403DB694       # the delayed spaf_menu_page hook
SITE_INNER = 0x4032E134      # the chain's inner link (Stage 0 writes it)
T1 = 0x401EC470              # fenestra live_ui_menu_text (facts.json chain)
PINNED_HEAD = 0x17FAF8D0     # the fenestra Stage 1 word: b 0x401EC470
PINNED_SPAF = 0x7100181F     # the stock word: cmp w0, #6
BUILD_ID_VA = 0x401FE060     # build.py BUILD_ID_VA
ID_OFF = BUILD_ID_VA - BASE  # build.py ID_OFF (MAIN-relative)
STOCK_HEAD = 0xD2958909      # the stock movz x9, #0xac48 (pre-Stage 1 state)

# Enough image to hold both sites and the Build ID word.
IMG_LEN = SITE_SPAF - BASE + 8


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


def _seeded_image() -> bytearray:
    """A synthetic post-Stage-1 image: the two pinned words and the
    inner link's Stage 0 spaf branch, Build ID site stale at zero."""
    img = bytearray(IMG_LEN)
    struct.pack_into('<I', img, SITE_HEAD - BASE, PINNED_HEAD)
    struct.pack_into('<I', img, SITE_SPAF - BASE, PINNED_SPAF)
    return img


def _seed_inner(img: bytearray, target: int) -> None:
    struct.pack_into('<I', img, SITE_INNER - BASE,
                     b_word(SITE_INNER, target))


def _windows() -> dict:
    import json
    return json.loads((AIO / 'windows.json').read_text())


def _spaf_menu_text() -> int:
    """The relocated spaf_menu_text entry windows.json pins (the inner
    link's Stage 0 branch target)."""
    return int(_windows()['units']['spaf-core']['entries']['spaf_menu_text'],
               16)


def _formula_bid(img: bytes) -> int:
    """The fenestra stamp_build_id formula, computed independently."""
    zeroed = bytearray(img)
    struct.pack_into('<I', zeroed, ID_OFF, 0)
    return struct.unpack('<I', hashlib.sha256(bytes(zeroed)).digest()[:4])[0] \
        | 0x01000000


class ChainTableTests(unittest.TestCase):
    """CHAIN's shape and its agreement with the frozen references."""

    def test_chain_carries_both_sites_with_pinned_words_and_entries(self):
        self.assertEqual(set(bundle.CHAIN), {'0x4032E130', '0x403DB694'})
        head = bundle.CHAIN['0x4032E130']
        spaf = bundle.CHAIN['0x403DB694']
        self.assertEqual(int(head['pinned_word'], 16), PINNED_HEAD)
        self.assertEqual(int(spaf['pinned_word'], 16), PINNED_SPAF)
        # The fork entries are the relocated unit entries from windows.json.
        windows = _windows()
        self.assertEqual(
            int(head['fork_entry'], 16),
            int(windows['units']['shuttersound']['entries']
                ['mark2_discovery_label'], 16))
        self.assertEqual(
            int(spaf['fork_entry'], 16),
            int(windows['units']['spaf-core']['entries']
                ['spaf_menu_page'], 16))


class ApplyFinalTests(unittest.TestCase):

    def test_apply_final_writes_two_words(self):
        # Seed the inner link with the Stage 0 branch: the relocated
        # spaf_menu_text entry from windows.json.
        img = _seeded_image()
        _seed_inner(img, _spaf_menu_text())
        before = bytes(img)
        bundle.apply_final(img)
        # The two sites decode to CHAIN's fork entries.
        head_word = struct.unpack_from('<I', img, SITE_HEAD - BASE)[0]
        spaf_word = struct.unpack_from('<I', img, SITE_SPAF - BASE)[0]
        self.assertEqual(b_target(SITE_HEAD, head_word),
                         int(bundle.CHAIN['0x4032E130']['fork_entry'], 16))
        self.assertEqual(b_target(SITE_SPAF, spaf_word),
                         int(bundle.CHAIN['0x403DB694']['fork_entry'], 16))
        # The inner link is verified, never written.
        self.assertEqual(struct.unpack_from('<I', img, SITE_INNER - BASE)[0],
                         b_word(SITE_INNER, _spaf_menu_text()))
        # Exactly twelve bytes changed: the two site words plus the Build
        # ID restamp.  Everything else is untouched.
        changed = [i for i in range(IMG_LEN) if img[i] != before[i]]
        expected = sorted(
            list(range(SITE_HEAD - BASE, SITE_HEAD - BASE + 4))
            + list(range(SITE_SPAF - BASE, SITE_SPAF - BASE + 4))
            + list(range(ID_OFF, ID_OFF + 4)))
        self.assertEqual(changed, expected)

    def test_apply_final_rejects_wrong_preimage(self):
        cases = []
        # The 0x4032E130 head still holds the stock word (Stage 1 has not
        # run): a realistic wrong pre-image.
        img = _seeded_image()
        struct.pack_into('<I', img, SITE_HEAD - BASE, STOCK_HEAD)
        _seed_inner(img, _spaf_menu_text())
        cases.append(('0x4032E130 stock word', img, SITE_HEAD))
        # A mutated fenestra word at the head.
        img = _seeded_image()
        struct.pack_into('<I', img, SITE_HEAD - BASE, PINNED_HEAD ^ 0x40)
        _seed_inner(img, _spaf_menu_text())
        cases.append(('0x4032E130 mutated fenestra word', img, SITE_HEAD))
        # The 0x403DB694 site holds something other than the stock word
        # (its pinned pre-image IS the stock word 0x7100181F).
        img = _seeded_image()
        struct.pack_into('<I', img, SITE_SPAF - BASE, PINNED_SPAF + 0x10)
        _seed_inner(img, _spaf_menu_text())
        cases.append(('0x403DB694 non-stock word', img, SITE_SPAF))
        # The inner link 0x4032E134 is not the Stage 0 spaf branch.
        img = _seeded_image()
        struct.pack_into('<I', img, SITE_INNER - BASE, 0xD299AB88)
        cases.append(('0x4032E134 stock movz, no Stage 0 branch', img,
                      SITE_INNER))
        for name, img, site in cases:
            with self.subTest(name):
                with self.assertRaises(ValueError) as caught:
                    bundle.apply_final(img)
                self.assertIn(f'{site:#x}', str(caught.exception),
                              'the failure must name the site')

    def test_apply_final_restamps_build_id(self):
        img = _seeded_image()
        _seed_inner(img, _spaf_menu_text())
        stale = 0x04060000  # a stale 04.06-era style id
        struct.pack_into('<I', img, ID_OFF, stale)
        bundle.apply_final(img)
        stamped = struct.unpack_from('<I', img, ID_OFF)[0]
        # The formula is self-consistent on the final image.
        self.assertEqual(stamped, _formula_bid(bytes(img)))
        # The restamp really happened.
        self.assertNotEqual(stamped, stale)
        img2 = bytearray(img)
        # The Build ID covers the chain bytes apply_final wrote: flip
        # one byte of the written chain word in the final image and the
        # formula computes a different id on the mutated image.
        img2[SITE_HEAD - BASE] ^= 0xFF
        self.assertNotEqual(_formula_bid(bytes(img2)), stamped)
        self.assertNotEqual(_formula_bid(bytes(img2)), stale)


if __name__ == '__main__':
    unittest.main()
