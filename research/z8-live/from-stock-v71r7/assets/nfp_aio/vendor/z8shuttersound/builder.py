# SPDX-License-Identifier: GPL-3.0-or-later
# Derived from s3lemming/z9-firmware-patch at 88a6f3e5195d7f38792dc8eddeb1526fde4096dc.
# Z8 adaptation of the upstream port; device-qualified with every feature enabled.
"""Freeze the shutter-sound unit: the maintainer tool behind resources/shuttersound.json.

The source tree contains no original instruction words. The ten hook slots
that replay a stock instruction are zero in the compiled unit, and they take
their words from the stock module of the user's own firmware image.

freeze compiles the unity source through z8patch.compiled and returns the
recipe of the unit: its size and hash with the ten slots zero (the form that
ships), the hash of the unit with the ten stock words filled in, the symbol
table and the record layout dump.
"""
import struct
import subprocess
from pathlib import Path
from z8patch import compiled
from z8prores.package import require, sha

EXPECTED_MODULE='f85e0138e2f5e660ece8560de62e0d12cb795e0e14983e50f20b61dce906c46c'
# Load address of module 2 in the firmware image: image address a sits at a - EG_BASE.
EG_BASE=0x40160000
# Picker label IDs intercepted in the stock text resolver. z8shuttersound/src/firmware.c
# writes them into the hook assembly; tests/test_shuttersound_unit.py pins the source text
# to these two values. They must stay disjoint from the feature string IDs
# (z8patch/shared.py STRING_IDS intervals); tests/test_shuttersound_ids.py pins that.
WAV_LABEL_BASE=0xD00
WAV_LABEL_COUNT=21
# Hook slots that replay one original instruction: slot label -> source VA.
DISPLACED={'api':0x40e3133c,'pcm':0x40d23c4c,'flags':0x40f9c5cc,'terminal':0x40f9cda0,'fast_timer':0x40f9cc64,'composite':0x40f9cfa4,'cxx_stop':0x40f9d00c,'notice_sync_end':0x40e35420,'notice_async_end':0x40e35590,'label':0x4032e130}

def branch_target(word, at):
    """The target VA of the B or BL `word` that sits at VA `at`.

    imm26 counts words and is signed, so a branch that goes back decodes to a
    lower address.
    """
    imm = word & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    return at + imm * 4

def stock_words(stock_eg):
    """The ten replayed stock instruction words of DISPLACED, as bytes.

    Two shape checks on the stock image come first. Both read a word from the
    input and never from this tree: the word at 0x40e31304 is a BL to the api
    site 0x40e3133c (hook_api replaces a function entry that the stock code
    calls), and the word at 0x40e314a4 is a BL as well.
    """
    def word(va):
        return struct.unpack_from('<I', stock_eg, va - EG_BASE)[0]
    call = word(0x40E31304)
    require(call & 0xFC000000 == 0x94000000 and branch_target(call, 0x40E31304) == DISPLACED['api'],
            'Stock call site 0x40e31304 does not call the api hook site 0x40e3133c')
    require(word(0x40E314A4) & 0xFC000000 == 0x94000000, 'Stock call site 0x40e314a4 is not a BL')
    return {name: struct.pack('<I', word(site)) for name, site in DISPLACED.items()}

def fill(code, symbols, stock_eg):
    """Return `code` with its ten replay slots filled from the stock image `stock_eg`.

    `symbols` maps each unit symbol to its address. A replay slot is the four
    bytes at displaced_<name>. Each slot must be zero in `code`: the repository
    carries no stock instruction bytes, and a word that is already there would
    hide a wrong fill.
    """
    base = compiled.SPECS['shuttersound']['cave']
    filled = bytearray(code)
    for name, word in stock_words(stock_eg).items():
        slot = 'displaced_' + name
        require(slot in symbols, 'The unit has no replay slot: ' + slot)
        at = symbols[slot] - base
        require(0 <= at <= len(code) - 4, 'Replay slot lies outside the unit: ' + slot)
        require(code[at:at + 4] == bytes(4), 'Replay slot is not zero: ' + slot)
        filled[at:at + 4] = word
    return bytes(filled)

def symbol_lines(symbols):
    """The linker's symbol table as nm -n lines: address, type, name, in address order.

    nm -n leaves out the mapping symbols $x and $d, and so does this table: they
    mark code and data inside a section and name nothing that a caller uses.
    z8patch.compiled reports no symbol type, so the type column holds `?`, the
    letter nm prints for a symbol type it cannot classify. The unicorn Lab
    (verify_integration.py:10) reads the address and the name only.
    """
    return ['%016x ? %s' % (int(sym['va'], 16), name)
            for name, sym in sorted(symbols.items(), key=lambda item: (int(item[1]['va'], 16), item[0]))
            if not name.startswith('$')]

def record_layouts(compiler):
    """clang's record layout dump of the unity source, at the SPECS flags.

    clang runs in the source directory on the bare file name, so the dump names
    an included file relative to that directory. The text is then the same in
    every checkout, and the recipe that carries it reproduces.
    """
    spec = compiled.SPECS['shuttersound']
    source = Path(spec['source'])
    cmd = [compiler, *spec['flags'], '-Xclang', '-fdump-record-layouts', '-fsyntax-only', source.name]
    result = subprocess.run(cmd, cwd=compiled.ROOT / source.parent, capture_output=True, text=True)
    require(result.returncode == 0, 'Compiler failed: ' + result.stderr[-5000:])
    return result.stdout

def freeze(compiler, stock_eg):
    """Return the recipe of the unity unit: the content of resources/shuttersound.json.

    `stock_eg` is module 2 of the exact original firmware (Package(...).eg).
    The unit compiles and links through z8patch.compiled, as every other unit
    does. The recipe carries no stock instruction byte: `sha256` hashes the unit
    with its ten replay slots zero, which is the form that ships, and
    `filled_sha256` hashes the unit after the ten stock words fill the slots.
    """
    require(sha(stock_eg) == EXPECTED_MODULE, 'Only the exact original Z8 C3.11 MAIN module is supported')
    code, observed = compiled.compile_unit('shuttersound', compiler)
    symbols = {name: int(sym['va'], 16) for name, sym in observed['symbols'].items()}
    return dict(bytes=len(code), sha256=sha(code), filled_sha256=sha(fill(code, symbols, stock_eg)),
                compiler=observed['compiler'], symbols=symbol_lines(observed['symbols']),
                record_layouts=record_layouts(compiler))
