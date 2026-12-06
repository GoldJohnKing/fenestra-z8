#!/usr/bin/env python3
"""P3 contract re-run: the vendored fork contract on the integrated image.

The fork proves its own product with z8patch/contract.py
verify_contract(old, new, features): independent structural facts over
the stock and the patched MAIN image.  The integrated image carries the
same fork layer, so the same contract must hold on it -- but the
integration moved parts the contract names as literals:

  * the shutter-sound window 0x40981000..0x40990000 -> 0x40A08000..0x40A10000;
  * the sp-af family 0x401A0000.. / 0x401E4000.. -> 0x40A31168..;
  * the still-photo area tables of regions B/C -> their v0.5.1 addresses;
  * the Pool #6 movie output slot: fenestra's 0x001C2000 superset stays;
  * five hook sites where fenestra wins (design section 9).

Parameterization (the least invasive form found): the vendored file is
never edited.  The runner reads the source text of verify_contract()
with inspect, applies SUBSTITUTIONS -- each one an exact text with an
asserted occurrence count, replaced by an expression over a parameter
object P -- compiles the result in memory and runs it.  A re-vendor that
changes any substituted line fails loudly at load.  The relocated values
come from windows.json (the frozen window map), never from hand-typed
numbers.  Two module globals the function reads change with the layout:
SPAF_HOOK_SITES (the three fenestra-kept sites leave the table, the
entries move with the sp-af window) and SPAF_Z9_SLICE_SHA256 (the hash
of the carried Z9 slice at its new address: its 30 BL words that call
ten stock functions are re-encoded, the carried file itself still
matches the fork pin).

Two proofs frame the mechanism (tests/test_contract_runner.py): under
the fork's own layout parameters the parameterized function passes the
fork's own six-group image exactly like the unpatched function and
returns the same result; under the relocated parameters the same fork
image fails at a relocation-dependent fact.

What verify() checks, in order:

  1. the parameterized vendored contract on (stock MAIN, integrated
     MAIN, the six groups).  `old` is the pure stock MAIN: the replay
     slots are compared with the stock words of their own sites.  The
     video-orientation block is skipped by the feature list.
  2. the chain facts the vendored contract cannot state: the
     shutter-sound back-jump goes to T1, the one branch into
     0x4032E134 is fenestra's live_old_menu_text resume branch;
  3. the Z9 slice byte for byte: the carried code with exactly its 30
     external BL words re-encoded;
  4. the 0x40EA3638 overlay site: fenestra's live_writer_wrap word, with
     the fork semantics kept through the baked live_old_writer call
     into the fork precapture unit;
  5. the three fenestra-kept sp-af sites (0x40D60EC8, 0x40618B84,
     0x40618BE0): the fenestra words, cross-checked against the pinned
     values, the fenestra build manifests and the vanilla r31 image;
  6. the single-writer sites (Pool #6, loader end, PLAYBACK_FIT,
     identity 04.16.p0);
  7. the S&Q clone: the 46-row fenestra table clones the fork's 45 rows
     verbatim, and those 45 rows equal the vanilla ROM table;
  8. every relocated unit sits byte-exact at its window;
  9. every applied fork edit is present in the image (the one documented
     exception: 0x40EA3638, which Stage 1 overwrites on purpose);
  10. the RAM alias census: every 64-bit RAM constant in the fork's
      write ranges (MOVZ/MOVK chains and literals) minus the vendored
      alias offset Q3_ALIAS must stay out of the fenestra regions, and
      the Q3 stash fact: the stash page holds exactly the three
      generator chains and the opengate unit literal, all at
      0xA0FF52000, with a zero image hole and the same four sites as
      the vanilla image (fix wave 1, findings C-1 and I-3);
  11. Guard A (code cave read-only) on the relocated sp-af and
      shutter-sound units, the cross-region pointer census with the
      fenestra regions registered as occupied, the entry contract;
  12. the fenestra layer read back from the final image (82 Stage 1
      hooks, 12 RAM init patches) and the Build ID formula, then the
      Build ID pre-image: restoring the two chain words and restamping
      must give the pinned pre-final Build ID and main.main hash --
      last, so a mutated image fails at the fact it mutates.

Usage (from research/z8-live/from-stock-v71r7/):

  python3 assets/nfp_aio/contract_runner.py --build-dir out-aio-f1 \
      [--vanilla-dir out-p0-b] [--json report.json]

The tool first compares the five hashes of the build directory with
integration.json (--skip-pins leaves that out).  --derive prints the
contract.pins block a build directory holds (the re-freeze path).

Exit status 0 when every fact holds, 1 otherwise; every failure names
its site.
"""
from __future__ import annotations

import argparse
import ast
import binascii
import hashlib
import importlib
import inspect
import json
import struct
import sys
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import bundle  # noqa: E402  (sibling: the vendored tree and the compose)

BASE = bundle.BASE
MAIN_BYTES = bundle.MAIN_BYTES
EG_BYTES = bundle.EG_BYTES
BUILD_ID_VA = bundle.BUILD_ID_VA

SIX = ['video-recording', 'log-colour', 'still-photo-tools',
       'raw-precapture', 'custom-shutter-sound', 'sp-af']

# The three sp-af hook sites fenestra owns (design section 9): the fork
# pass-through stubs lose no logic, the fenestra words stay.
FENESTRA_KEPT_SITES = (0x40D60EC8, 0x40618B84, 0x40618BE0)
# The one site both sides hook, where the fork word is the Stage 1
# pre-image and the runtime chain closes through live_old_writer.
OVERLAY_SITE = 0x40EA3638

CHAIN_HEAD, CHAIN_INNER = bundle.SITE_HEAD, bundle.SITE_INNER


class ContractError(ValueError):
    """A contract fact failed; the message names its site."""


def need(ok, message):
    if not ok:
        raise ContractError('Contract: ' + message)


# ------------------------------------------------------------- vendored

_VENDORED: dict[str, object] = {}


def vendored():
    """The vendored z8patch.contract module, unmodified (vendor.lock.json
    is the record of its bytes).

    The module must come from the vendored tree: a z8patch.contract
    cached in sys.modules from another toolkit (the rc2 one the host
    imported earlier) would run its facts under this runner's name
    (fix wave 1, finding M-8).
    """
    if 'contract' not in _VENDORED:
        bundle.ensure_vendor()
        # import_module honors sys.modules first; `from z8patch import
        # contract` would return the package attribute even when another
        # toolkit's module sits under the dotted name.
        contract = importlib.import_module('z8patch.contract')
        if not bundle.is_vendored(contract):
            raise ContractError(
                'a foreign z8patch.contract module is already imported: '
                f'{getattr(contract, "__file__", None)}; import bundle '
                'first, or call bundle.host_handoff() when the host '
                'composed another NFP toolkit in this interpreter')
        _VENDORED['contract'] = contract
    return _VENDORED['contract']


def compiled():
    if 'compiled' not in _VENDORED:
        _VENDORED['compiled'] = json.loads(
            (bundle.VENDOR / 'resources/compiled.json').read_text())['units']
    return _VENDORED['compiled']


def shutter_recipe():
    if 'shutter_recipe' not in _VENDORED:
        _VENDORED['shutter_recipe'] = json.loads(
            (bundle.VENDOR / 'resources/shuttersound.json').read_text())
    return _VENDORED['shutter_recipe']


def windows_json() -> dict:
    return json.loads((HERE / 'windows.json').read_text())


def facts_json() -> dict:
    return json.loads((HERE / 'reference' / 'facts.json').read_text())


def integration_json() -> dict:
    return json.loads((HERE / 'integration.json').read_text())


def vendored_source() -> str:
    """The source text of the vendored verify_contract, verbatim."""
    return inspect.getsource(vendored().verify_contract)


# ------------------------------------------------- the substitution table
#
# (exact vendored text, replacement, pinned occurrence count).  Every
# replacement is an expression over the parameter object P; the values
# come from windows.json (integrated_layout) or equal the original
# literal (fork_layout).  Messages that would name a stale address on
# failure are replaced with neutral wording.

SUBSTITUTIONS = (
    # ---- still-photo tools: the area family moved to regions B/C ----
    ("[0]==0x40B91040,'fixed C-low geometry pointer')",
     "[0]==P.c_low_geometry,'fixed C-low geometry pointer')", 1),
    ("read(new,'<H',0x40B91040-base+10)[0]==576",
     "read(new,'<H',P.c_low_geometry-base+10)[0]==576", 1),
    ("0x40B80000-base", "P.crop_groups-base", 3),
    ("0x40B84000-base+0x140", "P.crop_icons-base+0x140", 1),
    # ---- custom shutter sound: the whole window moved ----
    ("cave,tables_at,cave_end=0x40981000,0x40986000,0x40990000",
     "cave,tables_at,cave_end=P.ss_cave,P.ss_tables_at,P.ss_cave_end", 1),
    ("rp_at,ep_at,cp_at=0x40986000,0x40987000,0x40988000",
     "rp_at,ep_at,cp_at=P.ss_rp,P.ss_ep,P.ss_cp", 1),
    # the compiled.json symbol table keeps the fork's own base
    ("at=symbols['displaced_'+name]-cave",
     "at=symbols['displaced_'+name]-P.ss_old_cave", 1),
    ("hexdigest()==recipe['filled_sha256'],'custom-shutter-sound filled unit differs from the reviewed recipe')",
     "hexdigest()==P.ss_filled_sha256,"
     "'custom-shutter-sound filled unit differs from the frozen relocated unit')", 1),
    ("hexdigest()==recipe['sha256'],'custom-shutter-sound unit differs from the reviewed recipe')",
     "hexdigest()==P.ss_zero_sha256,"
     "'custom-shutter-sound unit with zeroed replay slots differs from the "
     "frozen relocated unit')", 1),
    ("vector=symbols['callback_slots']",
     "vector=P.ss_callback_slots", 1),
    ("unit_sha256=recipe['sha256'],", "unit_sha256=P.ss_zero_sha256,", 1),
    ("filled_sha256=recipe['filled_sha256'],callback_slots=hex(vector),",
     "filled_sha256=P.ss_filled_sha256,callback_slots=hex(vector),", 1),
    # ---- sp-af: the chain, relocated ----
    ("label_entry=int(pins['symbols']['mark2_discovery_label']['va'],16)",
     "label_entry=P.ss_label_entry", 1),
    ("back_jump=int(pins['symbols']['displaced_label']['va'],16)+4",
     "back_jump=P.ss_back_jump", 1),
    ("decode(0x4032E134,patch_word)==0x401A0040,",
     "decode(0x4032E134,patch_word)==P.spaf_text_entry,", 1),
    ("'must be b 0x401a0040')",
     "'must be b the relocated spaf_menu_text entry')", 1),
    ("hits[0][0]==back_jump and", "hits[0][0]==P.chain_resume_branch and", 1),
    ("'exactly the shutter-sound back-jump %s'%(len(hits),",
     "'exactly the fenestra live_old_menu_text resume branch %s "
     "(the shutter-sound back-jump goes to T1)'%(len(hits),", 1),
    ("', '.join(hex(v) for v,_ in hits) or 'none',hex(back_jump)))",
     "', '.join(hex(v) for v,_ in hits) or 'none',hex(P.chain_resume_branch)))", 1),
    # ---- sp-af: arena, dualbox, Z9 slice and gate, relocated ----
    ("decode(0x40DFF688,word)==0x401E4000,",
     "decode(0x40DFF688,word)==P.arena_base,", 1),
    ("'the word at 0x40dff688 must be bl 0x401e4000')",
     "'the word at 0x40dff688 must be bl the relocated sp-af arena base')", 1),
    ("decode(0x403852C4,word)==0x401E5D50,",
     "decode(0x403852C4,word)==P.dualbox_base,", 1),
    ("'the word at 0x403852c4 must be b 0x401e5d50')",
     "'the word at 0x403852c4 must be b the relocated sp-af dualbox base')", 1),
    ("new[0x401E4500-base:0x401E5D50-base]",
     "new[P.z9_lo-base:P.z9_hi-base]", 1),
    ("'sp-af Z9 slice: the region 0x401e4500-0x401e5d50 differs from the '",
     "'sp-af Z9 slice: the relocated region differs from the '", 1),
    ("in new[0x401B2000-base:0x401B4000-base],",
     "in new[P.gate_lo-base:P.gate_hi-base],", 1),
    ("'unit window 0x401b2000-0x401b4000 -- the in-gate mask seeding is gone')",
     "'unit window -- the in-gate mask seeding is gone')", 1),
    ("f'<{(0x401B4000-0x401B2000)//4}I',new,0x401B2000-base)",
     "f'<{(P.gate_hi-P.gate_lo)//4}I',new,P.gate_lo-base)", 1),
    ("sites=[0x401B2000+4*i for i,w in enumerate(gate_words)",
     "sites=[P.gate_lo+4*i for i,w in enumerate(gate_words)", 1),
    ("patch='0x4032e134 -> 0x401a0040',",
     "patch='0x4032e134 -> %s'%hex(P.spaf_text_entry),", 1),
    ("back_jump='0x%08x -> 0x4032e134'%back_jump),",
     "back_jump='0x%08x -> %s'%(back_jump,P.back_jump_note)),", 1),
    ("arena=dict(producer='0x40dff688 -> 0x401e4000',dualbox='0x403852c4 -> 0x401e5d50'),",
     "arena=dict(producer='0x40dff688 -> %s'%hex(P.arena_base),"
     "dualbox='0x403852c4 -> %s'%hex(P.dualbox_base)),", 1),
    # ---- single writer: Pool #6 keeps the fenestra slot ----
    ("==(0x18D800 if framing else 0x151800),'movie output slot size')",
     "==(P.movie_output_slot if framing else 0x151800),'movie output slot size')", 1),
)

_SIGNATURE = 'def verify_contract(old,new,features):'
_PARAMETERIZED = 'def verify_contract(old,new,features,P):'


def apply_substitutions(text: str) -> str:
    """The parameterized source; a stale substitution fails loudly."""
    for old, new, count in SUBSTITUTIONS:
        found = text.count(old)
        if found != count:
            raise ContractError(
                f'the vendored verify_contract text changed: {old!r} occurs '
                f'{found} times, the table pins {count} -- re-audit '
                'SUBSTITUTIONS after a re-vendor')
        text = text.replace(old, new)
    if text.count(_SIGNATURE) != 1:
        raise ContractError('the vendored verify_contract signature changed: '
                            f'{_SIGNATURE!r} is not unique')
    return text.replace(_SIGNATURE, _PARAMETERIZED)


def patched_source() -> tuple[str, list[str]]:
    """(parameterized source, the substituted originals in table order)."""
    text = apply_substitutions(vendored_source())
    return text, [old for old, _, _ in SUBSTITUTIONS]


def parameterized(params: SimpleNamespace, hook_sites: tuple):
    """Compile the parameterized verify_contract for `params`.

    hook_sites is the SPAF_HOOK_SITES table the function reads (a module
    global of the vendored file): the fork's own tuple, or the relocated
    one from reloc_hook_sites().  SPAF_Z9_SLICE_SHA256 is the other
    global the integration re-pins (params.z9_slice_sha256: the carried
    slice at the fork address, its relocated form on this line).  The
    remaining vendored globals come from the vendored module itself.
    """
    source = apply_substitutions(vendored_source())
    module = vendored()
    namespace = {
        '__name__': 'nfp_aio.contract_parameterized',
        '__file__': module.__file__,      # resources/ resolves in vendor/
        'hashlib': hashlib, 'json': json, 're': __import__('re'),
        'struct': struct, 'Path': Path,
        'STRING_TABLES': module.STRING_TABLES,
        'SPAF_HOOK_SITES': tuple(hook_sites),
        'SPAF_Z9_SLICE_SHA256': getattr(params, 'z9_slice_sha256',
                                        module.SPAF_Z9_SLICE_SHA256),
        '_branches_to': module._branches_to,
    }
    exec(compile(source, '<nfp-aio parameterized verify_contract>', 'exec'),
         namespace)
    verify = namespace['verify_contract']

    def run(old, new, features):
        return verify(old, new, features, params)
    run.source = source
    return run


# ------------------------------------------------------------- the layout

def relocated(va: int, windows: dict | None = None) -> int:
    """`va` under the frozen window map (identity outside every window)."""
    import relocation
    mapping = None if windows is None else relocation.windows_mapping(
        {name: [(int(s['old'][0], 16), int(s['old'][1], 16),
                 int(s['new'][0], 16), int(s['new'][1], 16))
                for s in (record.get('segments')
                          or [{'old': record['old'], 'new': record['new']}])]
         for name, record in windows['families'].items()})
    segment = relocation.segment_of(va, mapping)
    return va if segment is None else va + (segment[2] - segment[0])


def reloc_hook_sites() -> tuple:
    """SPAF_HOOK_SITES under the window map, minus the fenestra-kept sites.

    Every pinned spaf-core entry moves with its family; the three sites
    fenestra owns leave the table (the runner checks them against the
    fenestra words instead).
    """
    table = []
    for va, link, entry in vendored().SPAF_HOOK_SITES:
        if va in FENESTRA_KEPT_SITES:
            continue
        table.append((va, link, relocated(entry)))
    return tuple(table)


def fork_stub_entries() -> dict:
    """{fenestra-kept site: (fork stub entry, its relocated address)}."""
    return {hex(va): (entry, relocated(entry))
            for va, _link, entry in vendored().SPAF_HOOK_SITES
            if va in FENESTRA_KEPT_SITES}


def fenestra_movie_output_slot(facts: dict | None = None) -> int:
    """The Pool #6 slot size fenestra keeps, decoded from facts.json."""
    values = (facts or facts_json())['fenestra_values']
    lo = int(values['pool6_0'], 16)
    hi = int(values['pool6_30'], 16)
    return ((lo >> 5) & 0xFFFF) | (((hi >> 5) & 0xFFFF) << 16)


def _shutter_symbols() -> dict[str, int]:
    return {k: int(v['va'], 16)
            for k, v in compiled()['shuttersound']['symbols'].items()}


def zero_slot_sha256(unit: bytes, symbols: dict[str, int], old_cave: int) -> str:
    """The unit's hash with its ten replay slots zeroed (the fork's
    zero-slot recipe form, computed on the relocated unit)."""
    from z8shuttersound.patcher import DISPLACED
    zeroed = bytearray(unit)
    for name in DISPLACED:
        at = symbols['displaced_' + name] - old_cave
        struct.pack_into('<I', zeroed, at, 0)
    return hashlib.sha256(bytes(zeroed)).hexdigest()


# The ten stock functions the Z9 slice calls (vendor/z8spaf/src/arena.S:
# "those ten stay slice-internal calls"), 30 BL sites in all.
Z9_SLICE_CALLEES = (0x40DB7650, 0x40DFE878, 0x40DFE898, 0x40DFE988, 0x40DFEA00,
                    0x40E03740, 0x40E038E8, 0x40E03DB0, 0x40E116E8, 0x40E24E18)


def carried_z9_slice() -> bytes:
    """The carried slice, checked against the fork's own pin."""
    raw = (bundle.VENDOR / 'z8spaf/data/z9-slice.bin').read_bytes()
    need(hashlib.sha256(raw).hexdigest() == vendored().SPAF_Z9_SLICE_SHA256,
         'the carried z8spaf/data/z9-slice.bin differs from the fork pin '
         f'{vendored().SPAF_Z9_SLICE_SHA256}')
    return raw


def relocated_z9_slice(windows: dict | None = None) -> tuple[bytes, dict]:
    """The carried slice as it must read at its relocated address.

    The slice is carried Z9 code whose 30 BL sites call ten stock
    functions outside the sp-af block.  A BL is PC-relative, so a slice
    that moves must have those words re-encoded or every call lands
    0x84E000 bytes off; the branches inside the block (109 words) keep
    their bytes because the block keeps its relative layout.  This is
    the rule relocation.map_edits applies; the encoder here is
    independent of it, so the comparison cross-checks that rewrite.
    Returns (bytes, facts) with the counts, the callees and both hashes.
    """
    windows = windows or windows_json()
    block = windows['families']['spaf-arena-block']
    old_lo, old_hi = (int(x, 16) for x in block['old'])
    new_lo = int(block['new'][0], 16)
    old_base = int(block['z9_slice']['old'], 16)
    new_base = int(block['z9_slice']['new'], 16)
    carried = carried_z9_slice()
    need(new_base - old_base == new_lo - old_lo,
         'windows.json moves the Z9 slice by a different delta than its block')
    out = bytearray(carried)
    reencoded, internal = [], 0
    for offset in range(0, len(carried) - 3, 4):
        word = struct.unpack_from('<I', carried, offset)[0]
        if word >> 26 not in (5, 37):
            continue
        target = _target(old_base + offset, word)
        if old_lo <= target < old_hi:
            internal += 1                 # follows the block: bytes stay
            continue
        at = new_base + offset
        delta = target - at
        need(delta % 4 == 0 and -(1 << 27) <= delta < (1 << 27),
             f'the Z9 slice call at {old_base + offset:#x} to {target:#x} '
             f'is out of branch range from {at:#x}')
        struct.pack_into('<I', out, offset,
                         (word & 0xFC000000) | ((delta // 4) & 0x3FFFFFF))
        reencoded.append((offset, word, target))
    targets = sorted({target for _, _, target in reencoded})
    need(set(targets) == set(Z9_SLICE_CALLEES) and len(reencoded) == 30,
         'the Z9 slice calls %d sites on %s; the arena.S comment names 30 '
         'sites on the ten stock functions %s'
         % (len(reencoded), [hex(t) for t in targets], [hex(t) for t in Z9_SLICE_CALLEES]))
    return bytes(out), {'reencoded_bl': len(reencoded), 'internal_branches': internal,
                        'callees': [hex(t) for t in targets],
                        'carried_sha256': hashlib.sha256(carried).hexdigest(),
                        'relocated_sha256': hashlib.sha256(bytes(out)).hexdigest()}


def fork_layout() -> SimpleNamespace:
    """The parameters of the fork's own image: every value is the
    original literal, so the parameterized function is the vendored one."""
    pins, recipe = compiled()['shuttersound'], shutter_recipe()
    symbols = _shutter_symbols()
    return SimpleNamespace(
        ss_cave=0x40981000, ss_tables_at=0x40986000, ss_cave_end=0x40990000,
        ss_rp=0x40986000, ss_ep=0x40987000, ss_cp=0x40988000,
        ss_old_cave=0x40981000,
        ss_filled_sha256=recipe['filled_sha256'],
        ss_zero_sha256=recipe['sha256'],
        ss_callback_slots=symbols['callback_slots'],
        ss_label_entry=symbols['mark2_discovery_label'],
        ss_back_jump=symbols['displaced_label'] + 4,
        chain_resume_branch=symbols['displaced_label'] + 4,
        spaf_text_entry=0x401A0040,
        arena_base=0x401E4000, dualbox_base=0x401E5D50,
        z9_lo=0x401E4500, z9_hi=0x401E5D50,
        gate_lo=0x401B2000, gate_hi=0x401B4000,
        c_low_geometry=0x40B91040, crop_groups=0x40B80000,
        crop_icons=0x40B84000,
        movie_output_slot=0x18D800,
        z9_slice_sha256=vendored().SPAF_Z9_SLICE_SHA256,
        t1=None, back_jump_note='0x4032e134',
    )


def integrated_layout(windows: dict | None = None) -> SimpleNamespace:
    """The parameters of the integrated image, derived from windows.json.

    chain_resume_branch (a fenestra symbol) is filled in by
    load_context; the zero-slot hash is computed here and load_context
    compares it with the integration.json pin.
    """
    windows = windows or windows_json()
    families, units = windows['families'], windows['units']
    shutter = families['shuttersound']
    cave_lo, cave_hi = (int(x, 16) for x in shutter['new'])
    rp, ep, cp = (shutter['layout'][k] for k in ('rp', 'ep', 'cp'))
    z9 = families['spaf-arena-block']['z9_slice']
    symbols = _shutter_symbols()
    old_cave = int(units['shuttersound']['old_base'], 16)
    unit = (HERE / 'units_relocated' / units['shuttersound']['file']).read_bytes()
    need(hashlib.sha256(unit).hexdigest() == units['shuttersound']['sha256'],
         f'the frozen relocated shutter-sound unit differs from the '
         f'windows.json pin {units["shuttersound"]["sha256"]}')
    layout = SimpleNamespace(
        ss_cave=cave_lo, ss_tables_at=int(rp[0], 16), ss_cave_end=cave_hi,
        ss_rp=int(rp[0], 16), ss_ep=int(ep[0], 16), ss_cp=int(cp[0], 16),
        ss_old_cave=old_cave,
        ss_filled_sha256=units['shuttersound']['sha256'],
        ss_zero_sha256=zero_slot_sha256(unit, symbols, old_cave),
        ss_callback_slots=0, ss_label_entry=0, ss_back_jump=0,
        spaf_text_entry=int(units['spaf-core']['entries']['spaf_menu_text'], 16),
        arena_base=int(units['spaf-arena']['base'], 16),
        dualbox_base=int(units['spaf-dualbox']['base'], 16),
        z9_lo=int(z9['new'], 16), z9_hi=int(z9['new'], 16) + z9['bytes'],
        gate_lo=int(families['spaf-gate']['new'][0], 16),
        gate_hi=int(families['spaf-gate']['new'][1], 16),
        c_low_geometry=relocated(0x40B91040, windows),
        crop_groups=relocated(0x40B80000, windows),
        crop_icons=relocated(0x40B84000, windows),
        movie_output_slot=fenestra_movie_output_slot(),
        z9_slice_sha256=relocated_z9_slice(windows)[1]['relocated_sha256'],
        t1=int(windows['t1'], 16),
        back_jump_note='T1 0x%08x' % int(windows['t1'], 16),
        chain_resume_branch=None,
    )
    # The relocated entries equal the compiled.json symbols under the
    # window map: two independent sources for the same addresses.
    entries = units['shuttersound']['entries']
    for name, attribute in (('callback_slots', 'ss_callback_slots'),
                            ('mark2_discovery_label', 'ss_label_entry'),
                            ('displaced_label', 'ss_back_jump')):
        pinned = int(entries[name], 16)
        shifted = relocated(symbols[name], windows)
        need(pinned == shifted,
             f'windows.json shuttersound entry {name} {pinned:#x} differs '
             f'from the compiled.json symbol under the window map {shifted:#x}')
        setattr(layout, attribute, pinned)
    layout.ss_back_jump += 4
    need(relocated(0x401A0040, windows) == layout.spaf_text_entry,
         f'windows.json spaf-core spaf_menu_text {layout.spaf_text_entry:#x} '
         'differs from 0x401A0040 under the window map')
    back = windows['pins']['shuttersound_backjump']
    need(int(back['offset'], 16) + cave_lo == layout.ss_back_jump
         and int(back['new_target'], 16) == layout.t1,
         'windows.json pins.shuttersound_backjump does not name the '
         'relocated back-jump to T1')
    return layout


# ------------------------------------------------------------- the context

def _ast_custom_banks(build_py: Path) -> list[tuple[str, int, int]]:
    """build.py audit_nofenestra_final's custom_banks list: the sixteen
    fenestra RX banks the pipeline's own audit scans.  bundle.
    fenestra_banks() is the one AST reader; apply()'s RAM alias census
    reads the same list (fix wave 1, finding I-3)."""
    try:
        return bundle.fenestra_banks(build_py)
    except ValueError as error:
        raise ContractError(str(error)) from error


def build_id_geometry(build_py: Path | None = None) -> dict[str, int]:
    """The Build ID site as build.py computes it (BUILD_ID_VA, BASE,
    ID_OFF, by AST), refused when it disagrees with bundle.ID_OFF: the
    contract's Build ID facts read the word the host stamps (fix wave
    1, finding M-1)."""
    try:
        return bundle.build_id_geometry(build_py)
    except ValueError as error:
        raise ContractError(str(error)) from error


def _stock_package() -> Path:
    import apply as apply_mod
    package = apply_mod._resolve_stock_package()
    if package is None:
        raise ContractError('the stock C3.11 package was not found '
                            '(set NFP_AIO_STOCK_FW)')
    return package


def load_context(build_dir, vanilla_dir=None) -> SimpleNamespace:
    """Everything verify() needs besides the image under test.

    build_dir is the pipeline output (main.main, stage0-base.json,
    stage1-ranges.json, stage3/main.json); vanilla_dir is the vanilla
    r31 pipeline output (out-p0-b), optional.  The pins come from
    integration.json (the contract.pins block).
    """
    build_dir = Path(build_dir)
    windows, facts, integration = windows_json(), facts_json(), integration_json()
    ranges = json.loads((build_dir / 'stage1/stage1-ranges.json').read_text())
    stage0 = json.loads((build_dir / 'stage0/stage0-base.json').read_text())
    package = _stock_package().read_bytes()
    eg = bundle.extract_eg(package)
    stock = eg[:MAIN_BYTES]
    collected, _detail, _rows, placements = bundle.collect(eg)
    import relocation
    import apply as apply_mod
    edits = relocation.map_edits(collected)
    layout = integrated_layout(windows)
    symbols = ranges['symbols']
    need(symbols['live_menu_text_resume'] == CHAIN_INNER,
         f'fenestra live_menu_text_resume {symbols["live_menu_text_resume"]:#x} '
         f'is not the chain inner link {CHAIN_INNER:#x}')
    layout.chain_resume_branch = symbols['live_old_menu_text'] + 4
    pinned = integration.get('contract', {}).get('pins', {})
    if pinned.get('shuttersound_zero_slot_sha256'):
        need(pinned['shuttersound_zero_slot_sha256'] == layout.ss_zero_sha256,
             'integration.json contract.pins.shuttersound_zero_slot_sha256 '
             f'{pinned["shuttersound_zero_slot_sha256"]} differs from the hash '
             f'{layout.ss_zero_sha256} of the frozen relocated unit with '
             'zeroed replay slots (re-freeze: run --derive)')
    # The fenestra regions (the sixteen custom banks plus the two font
    # windows) come from apply.fenestra_regions(): the same list the
    # RAM alias census of apply() reads.
    regions = apply_mod.fenestra_regions()
    build_id_geometry()
    vanilla = None
    if vanilla_dir is not None and (Path(vanilla_dir) / 'main.main').is_file():
        vanilla = (Path(vanilla_dir) / 'main.main').read_bytes()
    return SimpleNamespace(
        build_dir=build_dir, windows=windows, facts=facts, integration=integration,
        ranges=ranges, stage0=stage0, stock=stock, eg=eg,
        edits=edits, placements=placements, layout=layout,
        symbols=symbols, regions=regions, vanilla=vanilla,
        redirect_rules=[r for r in apply_mod.RULES if r['kind'] == 'redirect'],
        skip_sites=[(lo, hi) for r in apply_mod.RULES if r['kind'] == 'skip'
                    for lo, hi in r['sites']],
    )


# ---------------------------------------------------------------- helpers

def _word(image, va):
    return struct.unpack_from('<I', image, va - BASE)[0]


def _qword(image, va):
    return struct.unpack_from('<Q', image, va - BASE)[0]


def _target(va, word):
    """The target of a B/BL word, or None for any other word."""
    if word >> 26 not in (5, 37):
        return None
    return va + (((word & 0x3FFFFFF) ^ 0x2000000) - 0x2000000) * 4


def _branches_to(image, target, lo=None, hi=None):
    """(va, word) of every aligned B/BL word in [lo, hi) (default the
    whole image) branching to target."""
    lo = BASE if lo is None else lo
    hi = BASE + len(image) if hi is None else hi
    return [(va, _word(image, va)) for va in range(lo, hi - 3, 4)
            if _target(va, _word(image, va)) == target]


# ----------------------------------------------------------------- verify
#
# verify() runs the fact groups below in order.  Each group is a
# function (new, old, ctx) -> its part of the report, so a test can aim
# one mutation at one group.  The vendored contract runs first: it owns
# every fork fact.  The Build ID formula and its pre-image run last:
# any mutation makes the Build ID stale, so an earlier group must name
# a mutated fact.

def verify(new: bytes, old: bytes, ctx: SimpleNamespace) -> dict:
    """Run every contract fact on `new` (integrated MAIN) against `old`
    (stock MAIN).  Raises ContractError naming the first failing site;
    returns the report dict when every fact holds."""
    need(len(new) == MAIN_BYTES and len(old) == MAIN_BYTES,
         f'image lengths {len(new)}/{len(old)}, expected {MAIN_BYTES}')
    report = {'schema': 'nfp-aio.contract/v1',
              'image_sha256': hashlib.sha256(new).hexdigest(),
              'stock_sha256': hashlib.sha256(old).hexdigest(),
              'substitutions': len(SUBSTITUTIONS)}
    report['vendored'] = vendored_contract(new, old, ctx)
    report['chain'] = chain_facts(new, old, ctx)
    report['z9_slice'] = z9_slice_fact(new, ctx)
    report['fenestra_overlay_site'] = overlay_site_facts(new, ctx)
    report['fenestra_kept_sites'] = kept_site_facts(new, ctx)
    report['single_writer'] = single_writer_facts(new, ctx)
    report['sq_clone'] = sq_clone_facts(new, ctx)
    report['relocated_units'] = relocated_unit_facts(new, ctx)
    report['fork_edits_present'] = fork_edits_present(new, ctx)
    report['ram_alias'] = ram_alias_fact(new, ctx)
    report['q3_stash'] = q3_stash_fact(new, ctx)
    report['guard_a'] = guard_a(new, ctx)
    report['cross_region_pointers'] = run_census(ctx)
    crossing = fenestra_qwords_into_fork_units(new, ctx)
    need(not crossing, 'the layers couple through a frozen pointer: '
         + '; '.join(crossing))
    report['cross_region_pointers']['fenestra_qwords_into_fork_units'] = 0
    report['entry_contract'] = entry_contract(ctx)
    report['fenestra_readback'] = fenestra_readback(new, ctx)
    report['build_id_preimage'] = build_id_preimage(new, ctx)
    report['status'] = 'PASS'
    return report


def vendored_contract(new: bytes, old: bytes, ctx: SimpleNamespace) -> dict:
    """1. The parameterized vendored contract on (stock MAIN, integrated
    MAIN, the six groups)."""
    return parameterized(ctx.layout, reloc_hook_sites())(old, new, SIX)


def chain_facts(new: bytes, old: bytes, ctx: SimpleNamespace) -> dict:
    """2. The chain facts the vendored contract cannot state: the
    shutter-sound back-jump goes to T1, and T1 is the Stage 1 entry."""
    layout, symbols = ctx.layout, ctx.symbols
    unit_lo = layout.ss_cave
    unit_hi = unit_lo + compiled()['shuttersound']['bytes']
    need(_target(layout.ss_back_jump, _word(new, layout.ss_back_jump)) == layout.t1,
         f'sp-af chain: the shutter-sound back-jump at {layout.ss_back_jump:#x} '
         f'does not branch to T1 {layout.t1:#x} (the fenestra '
         'live_ui_menu_text entry)')
    back_jumps = _branches_to(new, layout.t1, unit_lo, unit_hi)
    need([va for va, _ in back_jumps] == [layout.ss_back_jump],
         'sp-af chain: %d words of the relocated shutter-sound unit branch '
         'to T1 (%s); expected exactly the back-jump 0x%08x'
         % (len(back_jumps), ', '.join(hex(va) for va, _ in back_jumps)
            or 'none', layout.ss_back_jump))
    need(symbols['live_ui_menu_text'] == layout.t1,
         f'fenestra live_ui_menu_text {symbols["live_ui_menu_text"]:#x} is '
         f'not the chain terminal T1 {layout.t1:#x} windows.json pins')
    need(_word(new, symbols['live_old_menu_text']) == _word(old, CHAIN_HEAD),
         f'the fenestra replay word at {symbols["live_old_menu_text"]:#x} is '
         'not the stock word of the chain head 0x4032e130')
    return {
        'head': '0x4032e130 -> 0x%08x' % layout.ss_label_entry,
        'inner': '0x4032e134 -> 0x%08x' % layout.spaf_text_entry,
        'back_jump': '0x%08x -> T1 0x%08x' % (layout.ss_back_jump, layout.t1),
        'resume_branch': '0x%08x -> 0x%08x' % (layout.chain_resume_branch, CHAIN_INNER),
    }


def z9_slice_fact(new: bytes, ctx: SimpleNamespace) -> dict:
    """The Z9 slice byte for byte: the carried code with exactly its 30
    out-of-block BL words re-encoded (the vendored fact compares the
    hash of this form)."""
    slice_bytes, slice_facts = relocated_z9_slice(ctx.windows)
    z9_lo = ctx.layout.z9_lo
    need(bytes(new[z9_lo - BASE:z9_lo - BASE + len(slice_bytes)]) == slice_bytes,
         f'the Z9 slice at {z9_lo:#x} ({len(slice_bytes)} B) is not the '
         'carried slice with its external BL words re-encoded for the new '
         'address')
    return dict(slice_facts, va=hex(z9_lo), bytes=len(slice_bytes))


def overlay_site_facts(new: bytes, ctx: SimpleNamespace) -> dict:
    """3. The 0x40EA3638 overlay site: fenestra's live_writer_wrap word,
    with the fork semantics kept through the baked live_old_writer call
    into the fork precapture unit."""
    pinned = ctx.integration['contract']['pins']
    overlay = pinned.get('fenestra_overlay_site', {})
    chain = ctx.facts['chain']['0x40EA3638']
    word = _word(new, OVERLAY_SITE)
    need(word == int(chain['word'], 16),
         f'the overlay site {OVERLAY_SITE:#x} holds {word:#010x}, expected the '
         f'fenestra live_writer_wrap word {chain["word"]} (the fork word '
         f'{chain["fork_word"]} means Stage 1 did not run or was bypassed)')
    need(overlay.get('word', chain['word']).lower() == chain['word'].lower()
         and _target(OVERLAY_SITE, word) == int(overlay.get('target', chain['target']), 16),
         f'the overlay site {OVERLAY_SITE:#x} does not decode to the pinned '
         f'live_writer_wrap {overlay.get("target", chain["target"])}')
    symbols = ctx.symbols
    wrap = symbols['live_writer_wrap']
    need(int(chain['target'], 16) == wrap,
         f'facts.json names live_writer_wrap {chain["target"]}, the Stage 1 '
         f'symbol table {wrap:#x}')
    old_writer = symbols['live_old_writer']
    fork_entry = int(compiled()['precapture']['symbols']['precapture_write_file']['va'], 16)
    need(old_writer == fork_entry == int(chain['fork_target'], 16),
         f'fenestra live_old_writer {old_writer:#x} is not the fork '
         f'precapture_write_file entry {fork_entry:#x}')
    after = min(va for va in symbols.values() if va > wrap)
    bakes = _branches_to(new, old_writer, wrap, after)
    need(len(bakes) == 1 and bakes[0][1] >> 26 == 0x25,
         'the live_writer_wrap bake of live_old_writer: %d BL words in '
         '[0x%08x, 0x%08x) call 0x%08x (%s); expected exactly one'
         % (len(bakes), wrap, after, old_writer,
            ', '.join(hex(va) for va, _ in bakes) or 'none'))
    pre = compiled()['precapture']
    span = new[0x409F0000 - BASE:0x409F0000 - BASE + pre['bytes']]
    need(bytes(span) == (bundle.VENDOR / pre['resource']).read_bytes()
         and hashlib.sha256(span).hexdigest() == pre['sha256'],
         f'the fork precapture unit at 0x409f0000 ({pre["bytes"]} B) is not '
         'the reviewed recipe bytes')
    return {'site': hex(OVERLAY_SITE), 'word': hex(word), 'target': hex(wrap),
            'live_old_writer': hex(old_writer),
            'bake_site': hex(bakes[0][0]),
            'closes_through_live_old_writer': True}


def kept_site_facts(new: bytes, ctx: SimpleNamespace) -> dict:
    """4. The three fenestra-kept sp-af sites: the fenestra words,
    cross-checked against integration.json, the fenestra build manifests
    and the vanilla r31 image."""
    kept = ctx.integration['contract']['pins'].get('fenestra_kept_sites', {})
    need(set(kept) == {hex(va) for va in FENESTRA_KEPT_SITES},
         'integration.json fenestra_kept_sites must pin exactly '
         f'{[hex(va) for va in FENESTRA_KEPT_SITES]}')
    stage1_hooks = {int(h['address'], 16): h for h in ctx.ranges['hooks']}
    exported = ctx.stage0['exported_symbols']
    report = {}
    for va in FENESTRA_KEPT_SITES:
        pin = kept[hex(va)]
        word = _word(new, va)
        target = _target(va, word)
        stub = fork_stub_entries()[hex(va)][1]
        need(word == int(pin['word'], 16) and target == int(pin['target'], 16),
             f'the fenestra-kept sp-af site {va:#x} holds {word:#010x} -> '
             f'{target and hex(target)}, expected the fenestra word '
             f'{pin["word"]} -> {pin["target"]} (the fork pass-through stub '
             f'{stub:#x} must stay out)')
        if va == 0x40D60EC8:
            hook = stage1_hooks[va]
            fact = ctx.facts['chain']['0x40D60EC8']
            need(target == int(hook['target'], 16) == int(fact['target'], 16)
                 and word == int(fact['word'], 16),
                 f'the fenestra-kept site {va:#x} disagrees with the Stage 1 '
                 f'hook record ({hook["target"]}) or facts.json ({fact["target"]})')
            owner = hook['symbol']
        else:
            owner = 'pb_ui_wait_wrap' if va == 0x40618B84 else 'pb_ui_poll_wrap'
            need(target == int(exported[owner], 16),
                 f'the fenestra-kept site {va:#x} does not branch to the Stage 0 '
                 f'{owner} {exported[owner]}')
        if ctx.vanilla is not None:
            need(_word(ctx.vanilla, va) == word,
                 f'the fenestra-kept site {va:#x} differs from the vanilla '
                 'r31 image')
        report[hex(va)] = {'word': hex(word), 'target': hex(target),
                           'owner': owner, 'fork_stub_entry': hex(stub)}
    return report


def single_writer_facts(new: bytes, ctx: SimpleNamespace) -> dict:
    """5. The single-writer sites: Pool #6, the loader end, PLAYBACK_FIT
    and the identity stay fenestra's (the fork edits are skipped)."""
    values = ctx.facts['fenestra_values']
    need(_word(new, 0x40CF4620) == int(values['pool6_0'], 16)
         and _word(new, 0x40CF4630) == int(values['pool6_30'], 16),
         f'Pool #6 movie output slot: {[_word(new, v) for v in (0x40CF4620, 0x40CF4630)]}, '
         f'expected the fenestra words {values["pool6_0"]}/{values["pool6_30"]}')
    end = ((_word(new, 0x41184D8C) >> 5) & 0xFFFF) \
        | (((_word(new, 0x41184D90) >> 5) & 0xFFFF) << 16)
    need(end == int(values['loader_end_final'], 16),
         f'the loader copy end at 0x41184d8c decodes to {end:#x}, expected the '
         f'fenestra final value {values["loader_end_final"]}')
    need(_word(new, 0x407138D0) == int(values['playback_fit_word'], 16),
         f'PLAYBACK_FIT 0x407138d0 holds {_word(new, 0x407138D0):#010x}, '
         f'expected the fenestra aspect_fix word {values["playback_fit_word"]}')
    need(new[0xEB29FC:0xEB2A08] == struct.pack('<3I', 0x52868608, 0x72A625C8, 0x528006C9)
         and new[0x14EAA90:0x14EAA98] == b'04.16.p0'
         and new[-9:-1] == b'04.16.p0',
         'identity: the three MAIN identity sites do not read 04.16.p0')
    return {'pool6': hex(fenestra_movie_output_slot(ctx.facts)),
            'loader_end': hex(end),
            'playback_fit': hex(_word(new, 0x407138D0)),
            'identity': '04.16.p0 at 0x410129fc, 0x4164aa90 and the trailer'}


def sq_clone_facts(new: bytes, ctx: SimpleNamespace) -> dict:
    """6. The S&Q clone: the 46-row fenestra table clones the fork's 45
    rows verbatim, and those 45 rows equal the vanilla ROM table."""
    patches = {p['name']: p for p in ctx.ranges['ram_init_patches']}
    patch = patches['video_menu_0x0fe_parent_desc_ptr']
    desc_ptr = struct.unpack_from('<Q', new, int(patch['file_offset'], 16))[0]
    clone = ctx.symbols['v71nf_video_parent_desc']
    need(desc_ptr == clone == struct.unpack('<Q', bytes.fromhex(patch['new_hex']))[0],
         f'the Video Shooting Menu page desc pointer {desc_ptr:#x} is not the '
         f'fenestra S&Q clone v71nf_video_parent_desc {clone:#x}')
    _flags, _pad, _layout, rows, events, count = struct.unpack_from(
        '<IIQQQH', new, clone - BASE)
    bank_lo, bank_hi = 0x401B0000, 0x401E2000       # the fenestra ext_menu bank
    need(count == 46 and bank_lo <= rows < bank_hi and bank_lo <= events < bank_hi
         and rows % 4 == 0 and events % 8 == 0,
         f'the S&Q clone descriptor at {clone:#x}: count {count}, rows '
         f'{rows:#x}, events {events:#x}; expected 46 rows with both tables '
         f'inside the ext_menu bank {bank_lo:#x}..{bank_hi:#x}')
    rom_rows, rom_events = 0x40A30000, 0x40A31000
    need(new[rows - BASE:rows - BASE + 45 * 44] == new[rom_rows - BASE:rom_rows - BASE + 45 * 44]
         and new[events - BASE:events - BASE + 45 * 8] == new[rom_events - BASE:rom_events - BASE + 45 * 8],
         f'the S&Q clone rows at {rows:#x} do not clone the fork 45-row table '
         f'at {rom_rows:#x}/{rom_events:#x} verbatim')
    row45 = struct.unpack_from('<11I', new, rows - BASE + 45 * 44)
    need(row45[6] == 0x2DE9 and row45[0] == 0x1F6C,
         f'the S&Q clone row 45 {row45[6]:#x} is not the Slow & Quick item 0x2de9')
    if ctx.vanilla is not None:
        need(new[rom_rows - BASE:rom_events - BASE + 45 * 8]
             == ctx.vanilla[rom_rows - BASE:rom_events - BASE + 45 * 8],
             'the video menu row table and pointer table at 0x40a30000 '
             'differ from the vanilla r31 image (the S&Q clone source)')
    return {'descriptor': hex(clone), 'rows': hex(rows),
            'events': hex(events), 'count': count}


def relocated_unit_facts(new: bytes, ctx: SimpleNamespace) -> dict:
    """7. Every relocated unit sits byte-exact at its window, under its
    limit and under the 0x40B50000 bound."""
    report = {}
    units = ctx.windows['units']
    for name, record in sorted(units.items(), key=lambda kv: int(kv[1]['base'], 16)):
        base, size = int(record['base'], 16), record['bytes']
        span = new[base - BASE:base - BASE + size]
        if record.get('placement_source', 'units_relocated') == 'units_relocated':
            frozen = (HERE / 'units_relocated' / record['file']).read_bytes()
            need(hashlib.sha256(span).hexdigest() == record['sha256']
                 and span == frozen,
                 f'the relocated unit {name} at {base:#x} ({size} B) is not '
                 f'the frozen bytes of units_relocated/{record["file"]}')
        else:
            edit = next((e for e in ctx.edits
                         if BASE + e['offset'] == base and BASE + e['end'] == base + size), None)
            need(edit is not None and bytes(span) == _redirected(edit, ctx),
                 f'the compose-placed unit {name} at {base:#x} ({size} B) is '
                 'not the mapped compose placement edit')
        need(base + size <= int(record['limit'], 16) <= 0x40B50000,
             f'the relocated unit {name} spans {base + size:#x}, beyond its '
             f'window limit {record["limit"]} or the 0x40B50000 bound')
        report[name] = hex(base)
    return report


def fork_edits_present(new: bytes, ctx: SimpleNamespace) -> dict:
    """8. Every fork edit the image should carry is present.

    Three classes are not expected as edits: the fourteen
    units_relocated placement edits (apply() drops them and writes the
    frozen unit files, checked by relocated_unit_facts), the eight edits
    a skip rule suppresses, and 0x40EA3638, which Stage 1 overwrites on
    purpose (the overlay site).  Anything else that differs from its
    mapped bytes names its site."""
    superseded = {(int(record['base'], 16), int(record['base'], 16) + record['bytes'])
                  for record in ctx.windows['units'].values()
                  if record.get('placement_source', 'units_relocated') == 'units_relocated'}
    skipped, overwritten, replaced, present = [], [], 0, 0
    for edit in ctx.edits:
        lo, hi = BASE + edit['offset'], BASE + edit['end']
        if (lo, hi) in superseded:
            replaced += 1
            continue
        if any(s < hi and lo < e for s, e in ctx.skip_sites):
            skipped.append(edit)
            continue
        want = _redirected(edit, ctx)
        span = new[edit['offset']:edit['end']]
        if span == want:
            present += 1
            continue
        if lo == OVERLAY_SITE:
            overwritten.append(hex(lo))       # Stage 1 writes live_writer_wrap
            continue
        at = next(i for i in range(len(span)) if span[i] != want[i])
        raise ContractError(
            f'Contract: fork edit at {lo + at:#x} ({edit["purpose"]}) is '
            'missing from the image')
    need(overwritten == [hex(OVERLAY_SITE)],
         f'the fork edits Stage 1 overwrites: {overwritten}; expected only '
         f'{OVERLAY_SITE:#x} (live_writer_wrap)')
    return {'edits': len(ctx.edits), 'present': present,
            'skipped_by_rule': len(skipped),
            'replaced_by_units_relocated': replaced,
            'overwritten_by_fenestra': overwritten}


def fenestra_readback(new: bytes, ctx: SimpleNamespace) -> dict:
    """10. The fenestra layer read back from the final image (82 Stage 1
    hooks, 12 RAM init patches) and the Build ID formula.

    81 of the 82 hooks read back exactly as recorded. The 82nd is the
    chain head 0x4032E130: apply_final replaced the Stage 1 branch
    (b T1) with the shutter-sound branch, and the Stage 1 record must
    still name T1 -- that is what makes the chain land in
    live_ui_menu_text."""
    hooks = 0
    for hook in ctx.ranges['hooks']:
        va = int(hook['address'], 16)
        word = _word(new, va)
        if va == CHAIN_HEAD:
            ok = int(hook['target'], 16) == ctx.layout.t1 \
                and _target(va, word) == ctx.layout.ss_label_entry
        elif hook['instruction'] == 'PTR64':
            ok = _qword(new, va) == int(hook['target'], 16)
        else:
            link = 0x25 if hook['instruction'] == 'BL' else 0x05
            ok = word >> 26 == link and _target(va, word) == int(hook['target'], 16)
        need(ok, f'the Stage 1 hook at {va:#x} ({hook["symbol"]}) does not '
                 f'read back as {hook["instruction"]} {hook["target"]}'
                 + ('' if va != CHAIN_HEAD else
                    ' with the chain head branch to '
                    f'{ctx.layout.ss_label_entry:#x} that apply_final writes'))
        hooks += 1
    need(hooks == 82, f'{hooks} Stage 1 hooks in the range file, expected 82')
    for patch in ctx.ranges['ram_init_patches']:
        off, size = int(patch['file_offset'], 16), int(patch['bytes'])
        need(new[off:off + size] == bytes.fromhex(patch['new_hex']),
             f'the Stage 1 RAM init patch {patch["name"]} at {patch["va"]} '
             'does not read back')
    scratch = bytearray(new)
    struct.pack_into('<I', scratch, BUILD_ID_VA - BASE, 0)
    expected = struct.unpack('<I', hashlib.sha256(bytes(scratch)).digest()[:4])[0] | 0x01000000
    need(_word(new, BUILD_ID_VA) == expected,
         f'the Build ID at {BUILD_ID_VA:#x} is {_word(new, BUILD_ID_VA):#010x}, '
         f'the fenestra formula computes {expected:#010x}')
    return {'stage1_hooks': hooks,
            'ram_init_patches': len(ctx.ranges['ram_init_patches']),
            'build_id': hex(expected)}


def _redirected(edit: dict, ctx) -> bytes:
    """The edit's new bytes with the redirect rules applied (the same
    rewrite apply() performs)."""
    import apply as apply_mod
    return apply_mod._redirect_payload(edit, ctx.redirect_rules, [0])


def fork_write_ranges(ctx: SimpleNamespace) -> tuple[list, dict]:
    """The MAIN-relative ranges apply() wrote for the fork layer (the
    edit payloads and the relocated unit placements) and the plan they
    come from: apply.write_plan() over the mapped edits, the frozen
    RULES and the windows.json units.  apply() iterates the same plan,
    so the ranges are the build's actual fork writes (diff_audit.py's
    apply_replay is the independent comparison)."""
    import apply as apply_mod
    plan = apply_mod.write_plan(ctx.edits, apply_mod.RULES,
                                ctx.windows['units'])
    return apply_mod._merge(plan['edit_ranges'] + plan['unit_ranges']), plan


def ram_alias_fact(new: bytes, ctx: SimpleNamespace) -> dict:
    """10a. The RAM alias census on the final image.

    Every 64-bit RAM constant inside the fork's write ranges (a
    MOVZ/MOVK chain or an 8-byte literal in [0xA00000000,
    0xB00000000)) minus the vendored alias offset Q3_ALIAS must stay
    out of the fenestra regions.  apply() runs the same census at
    Stage 0 over what it wrote; this fact reads the final image, so a
    later stage that moved a fork byte into the band is seen too."""
    import apply as apply_mod
    ranges, plan = fork_write_ranges(ctx)
    hits = apply_mod.ram_constants(new, BASE, ranges=ranges)
    flagged = apply_mod.ram_alias_census(hits, ctx.regions)
    need(not flagged,
         'RAM alias census, a fork constant names a fenestra region as '
         'RAM: ' + '; '.join(flagged[:6])
         + (f' (+{len(flagged) - 6} more)' if len(flagged) > 6 else ''))
    return {'chains': sum(h['kind'] == 'chain' for h in hits),
            'literals': sum(h['kind'] == 'literal' for h in hits),
            'unseeded': sum(h.get('seeded') is False for h in hits),
            'flagged': 0,
            'write_ranges': len(ranges),
            'edits_written': len(plan['stream']),
            'fenestra_regions': len(ctx.regions)}


def q3_stash_fact(new: bytes, ctx: SimpleNamespace) -> dict:
    """10b. The Q3 stash fact on the whole image.

    The Q3 movie-block stash address is materialized four times (the
    three MOVZ/MOVK chains the vendored generator emits into the Q3
    code and the opengate unit's pool literal).  Every materialization
    in the stash page must read 0xA0FF52000, vanilla r31's region D
    value: its image alias 0x40952000 is a zero hole, while the fork's
    own 0xA0FF50000 aliases 0x40950000 inside the fenestra cjk_ext_1
    font window (fix wave 1, finding C-1).  The four sites must be the
    ones the stash's own redirect rule names (a redirect rule for
    another value is none of this fact's business), and with a vanilla
    reference the vanilla image must carry the same four."""
    import apply as apply_mod
    hits = apply_mod.ram_constants(new, BASE, band=apply_mod.STASH_PAGE)
    value = apply_mod.STASH_VALUE
    wrong = [h for h in hits if h['value'] != value]
    need(not wrong,
         'Q3 stash materializations that differ from '
         f'{value:#x}: ' + '; '.join(
             f"{h['kind']} {h['value']:#x} at {h['va']:#x}" for h in wrong))
    counts = {'chains': sum(h['kind'] == 'chain' for h in hits),
              'literals': sum(h['kind'] == 'literal' for h in hits)}
    need(counts == dict(apply_mod.STASH_EXPECTED),
         f'the image carries {counts["chains"]} chains and '
         f'{counts["literals"]} literals of the Q3 stash page; expected '
         f'{apply_mod.STASH_EXPECTED["chains"]} chains and '
         f'{apply_mod.STASH_EXPECTED["literals"]} literal (three '
         'generator chains and the opengate unit literal)')
    sites = [[h['kind'], f"{h['va']:#x}"] for h in hits]
    # Fix wave 2 (A4): only the redirect rule that rewrites the fork
    # stash word names stash materialization sites.  A redirect rule
    # for another value (a second rule added later) keeps its own
    # sites out of this expectation instead of extending it.
    fork_word = apply_mod.STASH_PAGE[0] & 0xFFFFFFFF
    stash_word = apply_mod.STASH_VALUE & 0xFFFFFFFF
    stash_rules = [rule for rule in ctx.redirect_rules
                   if rule.get('values', {}).get(fork_word) == stash_word]
    need(len(stash_rules) == 1,
         f'{len(stash_rules)} redirect rules rewrite the fork stash word '
         f'{fork_word:#x} to {stash_word:#x} -- exactly one rule must')
    expected = []
    for lo, hi in stash_rules[0]['sites']:
        expected.append(['chain' if hi - lo == 4 else 'literal',
                         f"{lo + (8 if hi - lo == 4 else 0):#x}"])
    need(sites == sorted(expected),
         'the Q3 stash materializations sit at ' + str(sites)
         + '; the redirect rule names ' + str(sorted(expected)))
    alias_va = value - apply_mod.q3_alias()
    hole_zero = new[alias_va - BASE:alias_va - BASE + 8] == bytes(8)
    need(hole_zero and not any(lo <= alias_va < hi
                               for _n, lo, hi in ctx.regions),
         f'the Q3 stash image alias {alias_va:#x} is not a free zero '
         'hole outside the fenestra regions')
    vanilla_identical = None
    if ctx.vanilla is not None:
        theirs = apply_mod.ram_constants(ctx.vanilla, BASE,
                                         band=apply_mod.STASH_PAGE)
        vanilla_identical = [
            (h['kind'], h['va'], h['value']) for h in theirs] == [
            (h['kind'], h['va'], h['value']) for h in hits]
        need(vanilla_identical,
             'the vanilla r31 image does not carry the same four Q3 '
             'stash materializations at the same sites and value')
    return {'value': f'{value:#x}', **counts, 'sites': sites,
            'image_alias': f'{alias_va:#x}', 'hole_zero': bool(hole_zero),
            'vanilla_identical': vanilla_identical}


def build_id_preimage(new: bytes, ctx: SimpleNamespace) -> dict:
    """12. The Build ID pre-image: restoring the two chain words
    apply_final wrote and restamping with the fenestra formula must
    give back the pre-final Build ID and the pre-final main.main hash
    Stage 3 produced (both pinned in integration.json).  apply_final
    asserts the pre-image before it writes; this reads the fact off
    the final image (fix wave 1, finding M-1)."""
    undo = bytearray(new)
    facts = ctx.facts['chain']
    struct.pack_into('<I', undo, bundle.SITE_HEAD - BASE,
                     int(facts['0x4032E130']['word'], 16))
    struct.pack_into('<I', undo, bundle.SITE_SPAF - BASE,
                     int(facts['0x403DB694']['word'], 16))
    pre = bundle._formula_build_id(undo)
    struct.pack_into('<I', undo, bundle.ID_OFF, pre)
    integration = ctx.integration
    need(f'{pre:#010x}' == integration['pre_final_build_id'].lower(),
         f'the Build ID pre-image is {pre:#010x}, integration.json pins '
         f'pre_final_build_id {integration["pre_final_build_id"]}')
    undone = hashlib.sha256(bytes(undo)).hexdigest()
    need(undone == integration['pre_final_main_sha256'],
         'restoring the apply_final pre-images gives '
         f'{undone}, not the pinned pre_final_main_sha256 '
         f'{integration["pre_final_main_sha256"]}')
    return {'pre_build_id': f'{pre:#010x}',
            'pre_final_main_sha256': undone}


def guard_a(new: bytes, ctx: SimpleNamespace) -> dict:
    """Guard A on the relocated sp-af and shutter-sound units: a unit's
    data stores must resolve outside its own read-only window.  The fork
    runs this census on the same units at the fork addresses; here the
    code, the window and the whitelist addresses all follow the window
    map."""
    contract = vendored()
    from z8spaf import patcher as spaf_patcher
    from z8shuttersound import patcher as shutter_patcher
    units = ctx.windows['units']
    names = []
    for name, (old_base, _old_limit) in spaf_patcher.UNIT_WINDOWS.items():
        record = units[name]
        base, size = int(record['base'], 16), record['bytes']
        code = new[base - BASE:base - BASE + size]
        delta = base - old_base
        whitelist = {va + delta: reason for va, reason in
                     spaf_patcher.STORE_CENSUS_WHITELISTS[name].items()}
        contract.assert_no_cave_store_targets(
            code, base, (base, int(record['limit'], 16)), whitelist)
        names.append(name)
    shutter = units['shuttersound']
    cave, end = int(shutter['base'], 16), int(ctx.windows['families']['shuttersound']['new'][1], 16)
    delta = cave - int(shutter['old_base'], 16)
    symbols = _shutter_symbols()
    size = compiled()['shuttersound']['bytes']
    code = new[cave - BASE:cave - BASE + size]
    for _section, start, stop in shutter_patcher.census_sections(symbols, size):
        contract.assert_no_cave_store_targets(
            code[start + delta - cave:stop + delta - cave], start + delta,
            (cave, end), {va + delta: reason for va, reason in
                          shutter_patcher.STORE_TARGET_WHITELIST.items()})
    names.append('shuttersound')
    return {'units': len(names), 'unit_names': names}


def run_census(ctx: SimpleNamespace, extra_edits=None) -> dict:
    """The cross-region pointer census on the integrated layout.

    rows are the mapped compose edits (the fork's emit region at the new
    addresses); placements are the fork units at their final addresses
    with their registered entries, plus the fenestra regions registered
    as occupied with no entries: an emit-region qword naming an address
    inside one of them fails exactly like one naming a unit-internal
    address.
    """
    contract = vendored()
    windows = ctx.windows['units']
    placements = []
    for placement in ctx.placements:
        name = placement['unit']
        delta = 0
        if name in windows:
            # the unit moved: its registered entries move with it
            delta = int(windows[name]['base'], 16) - placement['base']
            pinned = windows[name]['entries']
            need(all(pinned[symbol] == hex(va + delta)
                     for symbol, va in placement['entries'].items()),
                 f'windows.json entries of {name} disagree with the compose '
                 'placement record under the window map')
        placements.append((name, placement['base'] + delta,
                           placement['base'] + delta + placement['bytes'],
                           {symbol: va + delta
                            for symbol, va in placement['entries'].items()}))
    region_names = []
    for name, lo, hi in ctx.regions:
        placements.append(('fenestra:' + name, lo, hi, {}))
        region_names.append(name)
    rows = list(ctx.edits) + list(extra_edits or [])
    contract.assert_no_cross_region_pointers(rows, placements)
    return {'fork_edits': len(rows), 'fork_units': len(ctx.placements),
            'fenestra_regions': len(region_names),
            'fenestra_region_names': region_names}


def census_with_extra_edit(ctx: SimpleNamespace, va: int, value: int) -> dict:
    """Diagnostic form of the census: one synthetic 8-byte emit edit at
    `va` carrying the qword `value` joins the fork edits."""
    return run_census(ctx, [{'offset': va - BASE, 'end': va - BASE + 8,
                             'old': bytes(8), 'new': struct.pack('<Q', value),
                             'purpose': 'synthetic diagnostic edit'}])


def fenestra_qwords_into_fork_units(new: bytes, ctx: SimpleNamespace) -> list:
    """Fenestra's pointer writes that name an address inside a fork unit.

    A Stage 1 pointer that reached into a fork unit would couple two
    layers through a frozen address; the layers connect through branch
    words only (live_old_writer).  Every 8-byte-aligned qword of the
    Stage 1 PTR64 hooks and of the RAM init patches is examined.
    """
    windows = ctx.windows['units']
    spans = []
    for placement in ctx.placements:
        base = int(windows[placement['unit']]['base'], 16) \
            if placement['unit'] in windows else placement['base']
        spans.append((placement['unit'], base, base + placement['bytes']))
    found = []
    for hook in ctx.ranges['hooks']:
        if hook['instruction'] == 'PTR64':
            found += _names_unit(_qword(new, int(hook['address'], 16)), spans,
                                 int(hook['address'], 16))
    for patch in ctx.ranges['ram_init_patches']:
        va, raw = int(patch['va'], 16), bytes.fromhex(patch['new_hex'])
        for offset in range(-(va % 8) % 8, len(raw) - 7, 8):
            found += _names_unit(struct.unpack_from('<Q', raw, offset)[0], spans, va + offset)
    return found


def _names_unit(value: int, spans, va: int) -> list[str]:
    return [f'the fenestra qword at {va:#x} names {value:#x} inside the fork '
            f'unit {name}' for name, lo, hi in spans if lo <= value < hi]


def entry_contract(ctx: SimpleNamespace) -> dict:
    """registered_unit_entries for every fork unit with the relocated
    symbol tables: a stale or misspelled entry name fails loudly."""
    contract = vendored()
    from z8patch import compiled as compiled_mod
    pins = compiled()
    relocated_units = ctx.windows['units']
    checked = 0
    for placement in ctx.placements:
        name = placement['unit']
        delta = 0
        if name in relocated_units:
            record = relocated_units[name]
            delta = int(record['base'], 16) - placement['base']
        entries = {k: int(v['va'], 16) + delta for k, v in pins[name]['symbols'].items()}
        registered = contract.registered_unit_entries(
            name, entries, compiled_mod.unit_sources(name))
        need({k: v for k, v in registered.items()}
             == {k: v + delta for k, v in placement['entries'].items()},
             f'entry contract: the registered entries of {name} under the '
             'window map differ from the compose placement record')
        checked += 1
    sources = contract.assert_no_org_directives(compiled_mod.unit_asm_sources())
    return {'units': checked, 'asm_sources_scanned': sources}


# ---------------------------------------------------------- derive (pins)

# The fork stub each fenestra-kept site would have named (the spaf-core
# symbol table of resources/compiled.json, at the entries SPAF_HOOK_SITES
# pins for the three sites).
STUB_SYMBOLS = {0x40D60EC8: 'spaf_system_dispatch',
                0x40618B84: 'spaf_ui_wait',
                0x40618BE0: 'spaf_ui_poll'}


def derive_pins(build_dir) -> dict:
    """The candidate `contract` block of integration.json for a build.

    A re-freeze runs this on the new build directory and compares the
    result with the committed block: every value here is what the
    integrated image and the fenestra build manifests hold.
    """
    build_dir = Path(build_dir)
    main = (build_dir / 'main.main').read_bytes()
    ranges = json.loads((build_dir / 'stage1/stage1-ranges.json').read_text())
    stage0 = json.loads((build_dir / 'stage0/stage0-base.json').read_text())
    hooks = {int(hook['address'], 16): hook for hook in ranges['hooks']}
    stubs = fork_stub_entries()
    kept = {}
    for va in FENESTRA_KEPT_SITES:
        word, target = _word(main, va), _target(va, _word(main, va))
        if va == 0x40D60EC8:
            owner = f'Stage 1 hook {hooks[va]["symbol"]} (stage1-ranges.json)'
        else:
            name = 'pb_ui_wait_wrap' if va == 0x40618B84 else 'pb_ui_poll_wrap'
            owner = f'Stage 0 {name} (stage0-base.json exported_symbols)'
        kept[hex(va)] = {
            'word': '0x%08x' % word, 'target': '0x%08x' % target,
            'owner': owner,
            'fork_stub': '%s (pass-through stub, relocated entry 0x%08x)'
                         % (STUB_SYMBOLS[va], stubs[hex(va)][1])}
    fork_target = int(compiled()['precapture']['symbols']['precapture_write_file']['va'], 16)
    overlay = {
        'site': hex(OVERLAY_SITE),
        'word': '0x%08x' % _word(main, OVERLAY_SITE),
        'target': '0x%08x' % _target(OVERLAY_SITE, _word(main, OVERLAY_SITE)),
        'owner': 'Stage 1 hook %s (stage1-ranges.json)' % hooks[OVERLAY_SITE]['symbol'],
        'fork_target': '0x%08x' % fork_target,
    }
    return {
        'fenestra_kept_sites': kept,
        'fenestra_overlay_site': overlay,
        'shuttersound_zero_slot_sha256': integrated_layout().ss_zero_sha256,
        'chain_resume_branch': '0x%08x' % (ranges['symbols']['live_old_menu_text'] + 4),
    }


# ------------------------------------------------------------------- CLI

def check_build_dir(build_dir: Path, integration: dict) -> dict:
    """The five pinned hashes, the Build ID and the EG geometry of a
    pipeline output directory.  Raises ContractError with the prefix
    "Pins:" so a stale pin reads apart from a contract fact."""
    def pin(ok, message):
        if not ok:
            raise ContractError('Pins: ' + message)

    build_dir = Path(build_dir)
    files = {'stage0': 'stage0/stage0-base.main', 'stage1': 'stage1/stage1.main',
             'stage2': 'stage2/stage2.main', 'main': 'main.main',
             'package': 'Z_8_0416.bin'}
    got = {}
    for key, rel in files.items():
        path = build_dir / rel
        pin(path.is_file(), f'{path} is missing from the build directory')
        digest = hashlib.sha256()
        with path.open('rb') as handle:
            for block in iter(lambda: handle.read(1 << 20), b''):
                digest.update(block)
        got[key] = digest.hexdigest()
        pin(got[key] == integration['hashes'][key],
             f'{rel} hashes {got[key]}, integration.json pins '
             f'{integration["hashes"][key]}')
    main = (build_dir / 'main.main').read_bytes()
    pin(len(main) == MAIN_BYTES, f'main.main is {len(main)} B, expected {MAIN_BYTES}')
    bid = struct.unpack_from('<I', main, BUILD_ID_VA - BASE)[0]
    pin(hex(bid) == integration['build_id'].lower(),
         f'the Build ID {bid:#010x} differs from the integration.json pin '
         f'{integration["build_id"]}')
    # The package under the stock envelope tables: the vendored Package
    # class cannot parse a patched packet (its table recovery needs the
    # stock zero window that CJK_EXT_2 now fills), so the EG is read at
    # the stock EG offset the way build.py's packer writes it.
    bundle.ensure_vendor()
    from z8prores.package import Package, transform, AUTH_APPEND
    packet = (build_dir / 'Z_8_0416.bin').read_bytes()
    body = transform(packet[32:], Package(_stock_package().read_bytes()).tables)
    eg = body[581844:581844 + EG_BYTES]
    pin(len(eg) == EG_BYTES and eg[:MAIN_BYTES] == main
         and binascii.crc_hqx(eg, 0) == 0,
         f'the package EG is {len(eg)} B; expected {EG_BYTES} B carrying '
         'main.main and a zero CRC16')
    pin(body[112:128] == b'eg2070_0416p0.bi'
         and packet[:20] == hashlib.sha1(body + AUTH_APPEND).digest(),
         'the package module name or authentication digest is not the '
         "04.16.p0 one build.py's packer writes")
    receipt = json.loads((build_dir / 'reconstruction-v71r7-nofenestra.json').read_text())
    pin(receipt['main_sha256'] == got['main'] and receipt['package_sha256'] == got['package']
         and receipt['stage0_sha256'] == got['stage0'] and receipt['stage1_sha256'] == got['stage1']
         and receipt['stage2_sha256'] == got['stage2'],
         'the pipeline receipt disagrees with the files on disk')
    return {'hashes': got, 'build_id': hex(bid), 'eg_bytes': len(eg)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--build-dir', type=Path, required=True,
                        help='integrated pipeline output directory (out-aio-*)')
    parser.add_argument('--vanilla-dir', type=Path,
                        help='vanilla r31 pipeline output (out-p0-b) for the '
                             'fenestra-value cross-checks')
    parser.add_argument('--json', type=Path, help='also write the report here')
    parser.add_argument('--skip-pins', action='store_true',
                        help='do not verify the build directory against '
                             'integration.json (first pin of a new build)')
    parser.add_argument('--derive', action='store_true',
                        help='print the contract block the build directory '
                             'holds (the candidate integration.json block of '
                             'a re-freeze) and exit')
    args = parser.parse_args(argv)
    try:
        if args.derive:
            block = derive_pins(args.build_dir)
            if args.json:
                args.json.write_text(json.dumps(block, indent=2) + '\n')
            print(json.dumps(block, indent=2))
            return 0
        integration = integration_json()
        summary = None
        if not args.skip_pins:
            summary = check_build_dir(args.build_dir, integration)
        ctx = load_context(args.build_dir, args.vanilla_dir)
        report = verify((args.build_dir / 'main.main').read_bytes(), ctx.stock, ctx)
        if summary:
            report['build'] = summary
        if args.json:
            args.json.write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps(report, indent=2))
        return 0
    except (ContractError, ValueError) as error:
        print('FAIL: ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
