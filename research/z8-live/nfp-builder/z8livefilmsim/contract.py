"""Independent structural contract checks for V71.7 Live Photo & FilmSim suites.

Supports both:
- 'live-filmsim' (Fenestra 5-plugin edition, V71.7-r17)
- 'live-filmsim-nofenestra' (No-Fenestra Pure EL1 + native Page 0x5D5 & Native S&Q, V71.7-r31)

Uses only Python stdlib modules included in macos/runtime.json.
"""
import struct
from .overlay import (
    BUILD_ID_AT,
    EG_BYTES,
    FEATURE_ID,
    NOFENESTRA_FEATURE_ID,
    RUNTIME_ID_AT,
    TRAILER_ID_AT,
    VERSION_STR_AT,
    compute_build_id,
    load_meta,
    variant_spec,
    verify_fenestra_assets,
)

BASE = 0x40160000
NFP_RELOC_CEILING = 0x40B50000
PLAYBACK_FIT_SITE = 0x407138D0
PLAYBACK_FIT_TARGET = 0x4019FFC0
XM6_ELF0_OFF = 0x0151CAA0

FORBIDDEN_FENESTRA_SIGS = (
    b'FXBOOT1',
    b'FXCONF1',
    b'WonderLantern',
    b'STARTUP-Z8.0',
    b'BOOT-Z8.FLAG',
    b'LIVEPHOTO.WLM',
    b'FILMSIM.WLM',
    b'SLOTCARD.WLM',
    b'PORTRAIT.WLM',
    b'FXLUT.WLM',
)

NOFENESTRA_CUSTOM_BANKS = (
    ('pb_fix37',    0x40196000, 0x4019F020),
    ('shutter',     0x4019F020, 0x4019FF40),
    ('crop_aspect', 0x4019FF40, 0x401A0000),
    ('z8_disp_lib', 0x401A0000, 0x401B0000),
    ('ext_menu',    0x401B0000, 0x401E2000),
    ('primary',     0x401E2000, 0x401FCD00),
    ('portrait_pb', 0x401FCD00, 0x401FCF40),
    ('gui_pool',    0x401FD000, 0x401FD218),
    ('live_extra',  0x401FD218, 0x401FE000),
    ('pt_gate',     0x401FE264, 0x401FE2A8),
    ('cardslot',    0x401FE300, 0x401FEF00),
    ('font_zh',     0x401FEF00, 0x401FFF80),
    ('lut_menu',    0x40981000, 0x40990000),
    ('filmsim',     0x409B0000, 0x409D8000),
    ('lut_core',    0x409DB000, 0x409EC000),
    ('nfp_v051',    0x40B66000, 0x40B70000),
)


def _need(ok, label, message):
    if not ok:
        raise ValueError(f'{label} contract: {message}')


def _branch_target(word, va):
    imm = ((word & 0x3FFFFFF) ^ 0x2000000) - 0x2000000
    return va + imm * 4


def _decode_branch(buf, va, label):
    word = struct.unpack_from('<I', buf, va - BASE)[0]
    op = word >> 26
    _need(op in (0x05, 0x25), label, f'expected B/BL at {va:#x}, got {word:#010x}')
    return ('BL' if op == 0x25 else 'B'), _branch_target(word, va)


def verify_contract(old_eg, new_eg, variant=FEATURE_ID):
    """Verify key V71.7 invariants on the generated EG payload."""
    spec = variant_spec(variant)
    label = spec['label']
    _need(len(old_eg) == EG_BYTES and len(new_eg) == EG_BYTES, label, 'EG payload length mismatch')
    read = lambda buf, fmt, at: struct.unpack_from(fmt, buf, at)

    # 1. Loader copy end == 0x40C00000 (covers Stage 3 CJK ext 2 + all relocated NFP caves).
    lo_ld, hi_ld = read(new_eg, '<II', 0x1024D8C)
    loader_end = ((lo_ld >> 5) & 65535) | (((hi_ld >> 5) & 65535) << 16)
    _need(loader_end == 0x40C00000, label, f'loader_copy_end must be 0x40c00000, got {loader_end:#x}')

    # 2. Pool #6 movie/EVF output slot size == 0x001C2000 (strict superset of NFP v0.5.1 0x18D800).
    lo_p6 = read(new_eg, '<I', 0x40CF4620 - BASE)[0]
    hi_p6 = read(new_eg, '<I', 0x40CF4630 - BASE)[0]
    _need((lo_p6 & 0xFFE0001F) == 0x5280000D and (hi_p6 & 0xFFE0001F) == 0x72A0000D,
          label, 'Pool #6 slot instruction shape')
    pool6_size = ((lo_p6 >> 5) & 65535) | (((hi_p6 >> 5) & 65535) << 16)
    _need(pool6_size == 0x001C2000, label, f'Pool #6 slot size must be 0x001c2000, got {pool6_size:#x}')

    # 3. Relocated NFP v0.5.1 pointers all sit strictly below 0x40B50000.
    clow_ptr = read(new_eg, '<Q', 0x4DA1288)[0]
    _need(clow_ptr == 0x40AF1040 and clow_ptr < NFP_RELOC_CEILING,
          label, f'relocated C-low geometry pointer mismatch: {clow_ptr:#x}')
    _need(read(new_eg, '<H', clow_ptr - BASE + 10)[0] == 576, label, 'relocated C-low fixed crop height')

    area_menu_va = 0x40B16000
    area_icons_va = 0x40B1A000
    _need(area_menu_va < NFP_RELOC_CEILING and area_icons_va < NFP_RELOC_CEILING, label, 'area VA ceiling')
    _need(read(new_eg, '<I', area_menu_va - BASE + 44 * 2)[0] == 3238 and
          read(new_eg, '<I', area_menu_va - BASE + 44 * 5)[0] == 3239,
          label, 'relocated crop label references')
    for row, icon in ((5, 0x7110), (6, 0x7111)):
        _need(read(new_eg, '<I', area_menu_va - BASE + 44 * row + 20)[0] == icon,
              label, f'relocated still menu icon row {row}')
    _need(read(new_eg, '<H', area_icons_va - BASE + 0x140)[0] == 0x100,
          label, 'relocated still icon descriptors')
    _need(read(new_eg, '<H', 0x4BD79D0 + 32)[0] == 7, label, 'crop menu row count')

    # Video menu & 4.1K 3:2 AF geometry hooks (relocated NFP v0.5.1).
    rows, events, count = read(new_eg, '<QQH', 0x4BCC2C0)
    _need((rows, events, count) == (0x40A30000, 0x40A31000, 45), label, 'video menu allocation/count')
    _need(read(new_eg, '<H', 0x4B13000 + 0xA028C1690 - 0xA02808000)[0] == 11,
          label, 'video file type page: 11 rows')
    for site in (0x41055AC0, 0x410567DC):
        word = read(new_eg, '<I', site - BASE)[0]
        _need((word >> 26) == 0x25 and _branch_target(word, site) == 0x40968000,
              label, f'4.1K 3:2 AF geometry entry at {site:#x}')

    # 4. PLAYBACK_FIT branch at 0x407138D0 -> 0x4019FFC0.
    pb_word = read(new_eg, '<I', PLAYBACK_FIT_SITE - BASE)[0]
    _need((pb_word >> 26) == 0x05 and _branch_target(pb_word, PLAYBACK_FIT_SITE) == PLAYBACK_FIT_TARGET,
          label, f'PLAYBACK_FIT branch at {PLAYBACK_FIT_SITE:#x} must target {PLAYBACK_FIT_TARGET:#x}')

    # 5. Bootguard / Build ID validity + identity consistency.
    stored_bid = read(new_eg, '<I', BUILD_ID_AT)[0]
    expected_bid = compute_build_id(memoryview(new_eg)[:-2])
    _need((stored_bid & 0x01000000) != 0 and stored_bid == expected_bid,
          label, f'Bootguard build_id mismatch: stored={stored_bid:#x}, expected={expected_bid:#x}')
    identity = new_eg[RUNTIME_ID_AT:RUNTIME_ID_AT + 8]
    _need(new_eg[TRAILER_ID_AT:TRAILER_ID_AT + 8] == identity, label, 'runtime/trailer identity mismatch')

    # 6. XM6 Core 0 ELF0 magic, class, PHDR count, and Slots 39/40/41 entries.
    _need(new_eg[XM6_ELF0_OFF:XM6_ELF0_OFF + 4] == b'\x7fELF' and new_eg[XM6_ELF0_OFF + 4] == 1,
          label, 'XM6 ELF0 header magic/class mismatch')
    phnum = read(new_eg, '<H', XM6_ELF0_OFF + 44)[0]
    _need(phnum == 16, label, f'XM6 ELF0 e_phnum must be 16, got {phnum}')
    s39, s40, s41 = read(new_eg, '<3I', 0x01528214)
    _need((s39, s40, s41) == (0x418C4580, 0x418C4580, 0x418C45E0),
          label, 'XM6 ELF0 function table slots 39/40/41 mismatch')

    meta = load_meta(variant)

    # 7. Variant-specific checks.
    if variant == NOFENESTRA_FEATURE_ID:
        # Zero Fenestra signatures anywhere in the 81.8 MB EG image.
        for sig in FORBIDDEN_FENESTRA_SIGS:
            pos = new_eg.find(sig)
            _need(pos == -1, label, f'forbidden Fenestra signature {sig!r} found at {pos:#x}')
        # Legacy Fenestra bootguard cave remains zero; r17 version string is not stamped at VERSION_STR_AT
        # (which sits inside live_primary 0x401E2000..0x401FCD00 on r28+ builds).
        _need(not any(new_eg[0x401FE000 - BASE:0x401FE060 - BASE]), label, '0x401FE000..0x401FE060 must remain zero')
        _need(new_eg[VERSION_STR_AT:VERSION_STR_AT + 5] != identity[:5],
              label, f'{VERSION_STR_AT:#x} must not carry Fenestra r17 version string')
        # Stock 0x403DB694 stays pure stock (no Fenestra menu-context hook).
        _need(new_eg[0x403DB694 - BASE:0x403DB694 - BASE + 4] == bytes.fromhex('1f180071'),
              label, '0x403DB694 must remain stock')
        # Pure EL1 native UI, playback, and read-only WinLab USB PTP hooks.
        for va, op, lo, hi, desc in (
            (0x4032E130, 'B',  0x401E2000, 0x401FCD00, 'live_ui_menu_text'),
            (0x40D60EC8, 'B',  0x401E2000, 0x401FCD00, 'live_ui_system_dispatch'),
            (0x40618B84, 'BL', 0x40196000, 0x4019F020, 'pb_ui_wait_wrap'),
            (0x40618BE0, 'BL', 0x40196000, 0x4019F020, 'pb_ui_poll_wrap'),
            (0x407DEA74, 'B',  0x401B0000, 0x401E2000, 'z8_nf_ptp_lookup'),
            (0x407DD4A0, 'B',  0x401B0000, 0x401E2000, 'z8_nf_ptp_session'),
            (0x40356A74, 'B',  0x401B0000, 0x401E2000, 'z8_nf_ptp_operations'),
        ):
            got_op, tgt = _decode_branch(new_eg, va, label)
            _need(got_op == op and lo <= tgt < hi, label,
                  f'{desc} @ {va:#x} must be {op} into {lo:#x}..{hi:#x}, got {got_op} {tgt:#x}')
        # Zero TLBI / TTBR write / ERET / unexpected AT instructions in custom RX banks.
        for bname, blo, bhi in NOFENESTRA_CUSTOM_BANKS:
            raw = memoryview(new_eg)[blo - BASE:bhi - BASE]
            allow_at = bname in ('primary', 'filmsim')
            for i, (w,) in enumerate(struct.iter_unpack('<I', raw)):
                is_tlbi = (w & 0xFFF8F000) == 0xD5088000
                is_at = ((w & 0xFFFFFFC0) == 0xD5087800) and not allow_at
                is_ttbr = (w & 0xFFFFFFC0) == 0xD5182000
                is_eret = (w == 0xD69F03E0)
                _need(not (is_tlbi or is_at or is_ttbr or is_eret), label,
                      f'forbidden system insn {w:#010x} in {bname} @ {blo + i * 4:#x}')
        _need(meta.get('fenestra_free') is True and meta.get('fenestra') == {},
              label, 'nofenestra_overlay.json must declare fenestra_free=true and empty fenestra map')
        return dict(
            status='PASS',
            profile_id=meta['id'],
            variant=variant,
            fenestra_free=True,
            fenestra_signatures=0,
            nf_ptp_ro_hooks=3,
            loader_end=hex(loader_end),
            pool6_slot_size=hex(pool6_size),
            relocated_clow_ptr=hex(clow_ptr),
            playback_fit_target=hex(PLAYBACK_FIT_TARGET),
            build_id=f'0x{stored_bid:08x}',
            xm6_elf0_phnum=phnum,
            fenestra_files=0,
        )

    # Fenestra V71.7-r17 checks.
    _need(new_eg[VERSION_STR_AT:VERSION_STR_AT + 5] == identity[:5],
          label, f'{VERSION_STR_AT:#010x} version string mismatch')
    _need(new_eg.find(b'FXBOOT1') != -1, label, 'missing Fenestra FXBOOT1 signature')
    fenestra = verify_fenestra_assets(meta)

    return dict(
        status='PASS',
        profile_id=meta['id'],
        variant=variant,
        fenestra_free=False,
        loader_end=hex(loader_end),
        pool6_slot_size=hex(pool6_size),
        relocated_clow_ptr=hex(clow_ptr),
        playback_fit_target=hex(PLAYBACK_FIT_TARGET),
        build_id=f'0x{stored_bid:08x}',
        xm6_elf0_phnum=phnum,
        fenestra_files=len(fenestra),
    )
