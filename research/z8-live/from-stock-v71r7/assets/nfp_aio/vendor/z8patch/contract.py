"""Independent structural checks, using fixed firmware facts and group semantics.

No composer, assembler, linker or resource-generator imports; the only
inputs are the two images, the feature list and, for the unit facts, the
frozen reviewed recipes resources/compiled.json (the video-orientation unit
bound, the custom-shutter-sound unit length and symbols, and the
shuttersound entry symbols the sp-af chain facts name) and
resources/shuttersound.json (the hash of the custom-shutter-sound unit
with its ten replay slots filled).

The build-time address-coupling guards at the bottom are the
machine-enforced form of the NikonFirmwarePatch
iron rules: unit sources stay pure code + pool (.org ban), emit-region
bytes may only name registered unit entry symbols, and a unit's data
stores must resolve outside the read-only cave.
"""
import hashlib, json, re, struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STRING_TABLES = 0x40A7C000   # shared language offset tables (E2: moved up from 0x40A70000)

# One table entry per byte value: 1 when some PC-relative branch-family
# recognizer could accept a word carrying that byte in its most significant
# position (the little-endian word's byte 3), else 0.  Filtering on those
# bytes first, via one strided slice and one translate pass, keeps the
# whole-image chain census at bytes speed; only candidate words pay the
# bit-math decode.  The technique is the retired z8spaf overlay's
# chain-safety scan, kept here as the contract's own census.
_BRANCH_TOP_BYTES = bytes(
    1 if (b & 0x7C) == 0x14 or b == 0x54 or (b & 0x7E) in (0x34, 0x36) else 0
    for b in range(256))


def _sext(value, bits):
    """Sign-extend the low `bits` bits of value."""
    return value - (1 << bits) if value & (1 << (bits - 1)) else value


def _branch_family_target(word, at):
    """The target of one PC-relative branch-family word at VA at; None otherwise.

    Covers b and bl (imm26), b.cond, cbz and cbnz (imm19), tbz and tbnz
    (imm14) -- every family a word could use to reach a fixed target.  This
    decodes rather than pattern-matches: a word that merely looks
    branch-like still has to compute the exact target before it counts.
    """
    if (word & 0x7C000000) == 0x14000000:      # b / bl
        return at + _sext(word & 0x03FFFFFF, 26) * 4
    if (word & 0xFF000010) == 0x54000000:      # b.cond
        return at + _sext(word >> 5 & 0x7FFFF, 19) * 4
    if (word & 0x7E000000) == 0x34000000:      # cbz / cbnz
        return at + _sext(word >> 5 & 0x7FFFF, 19) * 4
    if (word & 0x7E000000) == 0x36000000:      # tbz / tbnz
        return at + _sext(word >> 5 & 0x3FFF, 14) * 4
    return None


def _branches_to(image, target, base=0x40160000):
    """(va, word) of every aligned word of the image branching to target."""
    top = image[3::4]
    marked = top.translate(_BRANCH_TOP_BYTES)
    hits = []
    pos = marked.find(1)
    while pos != -1:
        off = pos * 4
        word = struct.unpack_from('<I', image, off)[0]
        if _branch_family_target(word, base + off) == target:
            hits.append((base + off, word))
        pos = marked.find(1, pos + 1)
    return hits


# The sp-af fact tables (design spec 4.5).  The contract takes images, not
# edit rows or module trees, so these are its own pins: the 32 core hook
# sites (the emitter ledger minus its 33rd vendored site 0x4032E130, which
# the custom-shutter-sound group owns) and the nine pinned spaf-core entry
# addresses those words must name.  Each hook site pins three columns --
# (site, link bit, pinned entry): a word pointing at the wrong pinned
# entry or carrying the wrong branch kind must fail, not just a word
# outside the entry set.  tests/test_spaf_contract.py keeps both tables
# in step with z8spaf/patcher.py.
SPAF_HOOK_SITES = (
    (0x403db694, False, 0x401A0000), (0x40d60ec8, False, 0x401A00CC),
    (0x403af53c, False, 0x401A00C8), (0x403fe284, True, 0x401A00DC),
    (0x403fe2dc, True, 0x401A00D0), (0x40401264, True, 0x401A00DC),
    (0x404012b0, True, 0x401A00D0), (0x40507274, True, 0x401A00DC),
    (0x405072b8, True, 0x401A00D0), (0x40616888, True, 0x401A00DC),
    (0x4061694c, True, 0x401A00D0), (0x40618b84, True, 0x401A00DC),
    (0x40618be0, True, 0x401A00D0), (0x402ede28, True, 0x401A00E8),
    (0x402ede44, True, 0x401A0100), (0x402ee174, True, 0x401A00E8),
    (0x402ee190, True, 0x401A0100), (0x402ee28c, True, 0x401A00E8),
    (0x402ee2a8, True, 0x401A0100), (0x402ef13c, True, 0x401A00E8),
    (0x402ef158, True, 0x401A0100), (0x402ef284, True, 0x401A00E8),
    (0x402ef2a0, True, 0x401A0100), (0x402ef3e0, True, 0x401A00E8),
    (0x402ef3fc, True, 0x401A0100), (0x402ef598, True, 0x401A00E8),
    (0x402ef5b4, True, 0x401A0100), (0x402ef7e4, True, 0x401A00E8),
    (0x402ef800, True, 0x401A0100), (0x402ef8a0, True, 0x401A00E8),
    (0x402ef8bc, True, 0x401A0100), (0x402eeb38, True, 0x401A0110),
)
# The nine pinned spaf-core entries (spec 4.2 fixed offsets from 0x401A0000:
# the 32 hook words and the chain patch name these addresses).
SPAF_CORE_ENTRIES = (0x401A0000, 0x401A0040, 0x401A00C8, 0x401A00CC, 0x401A00D0,
                     0x401A00DC, 0x401A00E8, 0x401A0100, 0x401A0110)
# The sha256 of z8spaf/data/z9-slice.bin (the same digest
# tests/test_spaf_data.py pins): the Z9 5.30 producer slice rides the image
# at 0x401E4500..0x401E5D50 as carried bytes.
SPAF_Z9_SLICE_SHA256 = 'a03999b3c6b309d36040c12f1d2027437454c665b2b365b4da005054ec1bbd58'


def verify_contract(old,new,features):
    def need(ok,message):
        if not ok:raise ValueError('Composition contract: '+message)
    base=0x40160000
    read=lambda image,fmt,at:struct.unpack_from(fmt,image,at)
    framing = quality = 'video-recording' in features
    log, photo, raw = (s in features for s in ('log-colour','still-photo-tools','raw-precapture'))
    orient = 'video-orientation' in features
    spaf = 'sp-af' in features
    video=framing or quality or log or orient
    if video:
        rows,events,count=read(new,'<QQH',0x4BCC2C0)
        need((rows,events,count)==(0x40A30000,0x40A31000,44+int(quality)+int(orient)),'video menu allocation/count')
        ids=[read(new,'<I',rows-base+44*i+24)[0] for i in range(count)]
        original=[read(old,'<I',0x3AA4758+44*i+24)[0] for i in range(44)]
        need(len(ids)==len(set(ids)) and set(ids)==set(original)|({0x315A} if quality else set())|({0x315B} if orient else set()),'video menu items')
        if log:need(ids.index(0x2E38)==ids.index(0x2FC1)+1,'Log after file type')
        if quality:need(ids.index(0x311B)==ids.index(0x3118)+1 and ids.index(0x315A)==ids.index(0x311B)+1,'quality rows order')
        if orient:need(ids.index(0x315B)==ids.index(0x30A6)-1,'orientation row directly before the image-area row')
        for enabled,site,item,load in ((log,0x40572940,0x2E38,0x40572930),(quality,0x4057295C,0x311B,0x4057294C),(framing,0x40572978,0x310F,0x40572968)):
            need(new[load-base:load-base+4]==old[load-base:load-base+4],f'original hidden-item identity {item:#x}')
            need(new[site-base:site-base+4]==(bytes.fromhex('02008052') if enabled else old[site-base:site-base+4]),f'visibility {item:#x}')
        mask=read(new,'<I',0x40980F00-base)[0]
        need(mask==int(framing)+2*int(quality)+4*int(log)+8*int(orient),'shared feature mask')
        ptrs=read(new,'<5Q',0x40980F08-base)
        need([bool(p) for p in ptrs]==[quality,quality,framing,log,orient],'shared callback presence')
        # The unfrozen shared unit runs an unconditional five-slot callback
        # ring reading CONFIG+0x28 even in four-group builds, where that
        # slot keeps its stock bytes -- pin the stock firmware fact those
        # builds rely on (a nonzero stock byte would be blr'd as a callback).
        need(not any(old[0x40980F28-base:0x40980F30-base]),'fifth callback slot stock zero')
        need(0x40980000<=read(new,'<Q',0x4BF3A80)[0]<0x40980F00,'shared refresh entry')
    else:
        need(new[0x4BCC2B0:0x4BCC300]==old[0x4BCC2B0:0x4BCC300],'photo-only video page preservation')
        need(new[0xEB62EC:0xEB62F0]==old[0xEB62EC:0xEB62F0],'photo-only bank preservation')
    # 36 offset arrays: native text offsets are byte-for-byte retained, added IDs
    # are present exactly for their selected modules. String IDs stay fixed across masks.
    ranges=[(3137,3142,framing),(3142,3147,photo),(3147,3153,quality),
            (3153,3161,framing),(3161,3217,quality),(3217,3225,log),(3225,3234,framing),(3234,3238,photo),(3238,3250,photo)]+([(3250,3251,orient)] if orient else [])
    entries=3251 if photo else (3235 if framing else 3226)             # the open-gate E1/E2 strings extend the table only with framing
    entries=3252 if orient else entries                                 # the orientation title at 3250 extends it past every upstream group
    for language in range(36):
        table=read(new,'<Q',0x311C5A0+8*language)[0]
        original_table=read(old,'<Q',0x311C5A0+8*language)[0]
        if not (photo or video):
            need(table==original_table,'RAW-only keeps factory language directory')
            continue
        need(table==STRING_TABLES+language*entries*4,'language table position')
        offsets=read(new,f'<{entries}i',table-base)
        need(offsets[:3137]==read(old,'<3137i',original_table-base),'native string offsets')
        blob=read(new,'<Q',0x387AF58+8*language)[0]
        for lo,hi,enabled in ranges:
            if hi>entries-1:continue
            for ident in range(lo,hi):
                a,b=blob+offsets[ident],blob+offsets[ident+1]
                need(0x40A50000<=a<=b<=STRING_TABLES,'added string bounds')
                need(bool(b-a)==enabled,'selected string presence')
                new[a-base:b-base].decode('utf-16le')
    loader=read(new,'<II',0x1024D8C)
    end=((loader[0]>>5)&65535)|(((loader[1]>>5)&65535)<<16)
    if video or photo:
        need(0x40AE2000<=end<=0x40C00000 and end%4096==0,'copy boundary covers resources')
    else:
        # The 228-byte RAW recording menu starts at 0x409F9000 and needs the next page.
        need(end==0x409FA000,'RAW-only loader')
    need((new[0xE0FE90:0xE0FE94]!=old[0xE0FE90:0xE0FE94])==raw,'pre-capture hook ownership')
    for va in (0x40EC8D24,0x40EC8D28,0x406C2304,0x410B7C64):
        at = va-base
        need((new[at:at+4]!=old[at:at+4])==photo,'photo capture hook ownership')
    for state, present in ((0xAB,photo),(0x17D,quality)):
        pos = 0x4BFFCC0+96*state
        for delta in (40,80):
            need((new[pos+delta:pos+delta+8]!=old[pos+delta:pos+delta+8])==present,'submenu ownership')
    if photo:
        need(end>=0x40BA0000,'crop data and zero-state loader floor')
        need(read(new,'<Q',0x4DA1288)[0]==0x40B91040,'fixed C-low geometry pointer')
        need(read(new,'<H',0x40B91040-base+10)[0]==576,'fixed crop height')
        groups = read(new,'<II',0x40B80000-base+44*2)
        need(groups[0]==3238 and read(new,'<I',0x40B80000-base+44*5)[0]==3239,'crop label references')
        for row,icon in ((5,0x7110),(6,0x7111)):
            need(read(new,'<I',0x40B80000-base+44*row+20)[0]==icon,'still menu icon')
        need(read(new,'<H',0x40B84000-base+0x140)[0]==0x100,'still icon descriptors')
        need(read(new,'<H',0x4BD79D0+32)[0]==7,'crop menu row count')
        need(new[0x409ED000-base:0x409F0000-base]==bytes(0x3000),'pixel shift initial worker state')
    if log:need(end>=0x40B50000 and not any(new[0x40B0E000-base:0x40B0F100-base]),'Log private state initialized')
    if quality:need(new[0x40A40000-base]==0,'star force initially clear')
    if framing:need(not any(new[0x4097F000-base:0x40980000-base]),'AP state initialized')
    if framing:
        need(not any(new[0x4096F000-base:0x40970000-base]),'open-gate private state initialized')
        need(read(new,'<H',0x4B13000+0xA028C1690-0xA02808000)[0]==11,'video file type page: 11 rows')
    orient_result=None
    if orient:
        # Fixed facts of the video-orientation unit (cave 0x40A08000-0x40A10000;
        # symbol offsets below are fixed facts of the reviewed recipe).
        # The unit length comes from the frozen compiled.json itself, so
        # the reservation-tail bound cannot drift from the shipped bytes.
        units=json.loads((Path(__file__).resolve().parents[1]/'resources/compiled.json').read_text())['units']
        cave=0x40A08000;unit_end=cave+units['video-orientation']['bytes']
        need(not any(old[cave-base:0x40A10000-base]),'video-orientation cave free in stock')
        # The row-events clone rides its own fixed sub-window
        # 0x40A09000-0x40A09580; the gap between the unit and that window and
        # the tail past it stay stock zero.
        need(not any(new[unit_end-base:0x40A09000-base]),'video-orientation cave gap stays stock zero')
        need(not any(new[0x40A09580-base:0x40A10000-base]),'video-orientation cave tail stays stock zero')
        def branch_target(site,word):
            need(word>>26 in (0x05,0x25),f'video-orientation hook branch shape at {site:#x}')
            delta=word&0x3FFFFFF
            if delta&0x2000000:delta-=0x4000000
            return site+delta*4
        need(read(old,'<I',0x40cefd60-base)[0]==0x97FFD09F,'video-orientation matrix site stock word')
        need(cave<=branch_target(0x40cefd60,read(new,'<I',0x40cefd60-base)[0])<unit_end,'video-orientation matrix hook branch into the cave')
        need(old[0x40d17728-base:0x40d17730-base]==bytes.fromhex('08de80d28863a0f2'),'video-orientation latch site stock bytes')
        need(cave<=branch_target(0x40d17728,read(new,'<I',0x40d17728-base)[0])<unit_end,'video-orientation latch hook branch into the cave')
        need(read(new,'<I',0x40d1772C-base)[0]==0xD503201F,'video-orientation latch site trailing nop')
        need(read(old,'<I',0x40ce4294-base)[0]==0xF81A0FFC,'video-orientation track site stock word')
        need(cave<=branch_target(0x40ce4294,read(new,'<I',0x40ce4294-base)[0])<unit_end,'video-orientation track hook branch into the cave')
        need(struct.pack('<Q',0xA03D5C26A) in new[cave-base:unit_end-base],'video-orientation active value byte literal in the unit')
        # State-window migration: the unit state
        # lives in the boot-copied data mirror window EG [0x4B25800,0x4B25900)
        # (RAM 0xA0281A800).  Fixed facts: the window base literal rides in
        # the unit, the threshold and axis codes sit at the frozen offsets
        # (on-camera evidence: +X=180 grip, -X=landscape, +Y/-Y=portrait
        # pair), the sticky latch and first-boot sentinel mirror bytes ship 0
        # and the window tail byte is the 0xA5 magic (a boot-copy witness that
        # zero-initialized RAM cannot fake).
        need(struct.pack('<Q',0xA0281A800) in new[cave-base:unit_end-base],'video-orientation state window literal in the unit')
        window=new[0x4B25800:0x4B25900]
        need(struct.unpack_from('<I',window,0x6C)[0]==0x3F333333,'video-orientation threshold in the state window')
        need(window[0x70:0x76]==bytes((3,0,1,2,0,0)),'video-orientation axis codes in the state window')
        need(window[0x76]==0 and window[0x77]==0,'video-orientation sticky latch and sentinel mirror bytes ship zero')
        need(window[0xFF]==0xA5,'video-orientation state window magic byte')
        # Fixed events sub-window: the 44-record clone with its 0x3BB
        # terminator, three actions into the unit code, and the 8 B
        # emit-region pointer naming the window (the only external byte that
        # carries the table address).  `events` above is the VIDEO_EVENTS
        # pointer-table VA.
        table=new[0x40A09000-base:0x40A09580-base]
        need(read(table,'<Q',32*43)[0]==0x3BB,'video-orientation events window terminator')
        need(sum(1 for i in range(44) if read(table,'<Q',32*i+8)[0] in range(cave,unit_end))==3,
            'video-orientation events window toggle actions into the unit')
        need(read(new,'<Q',events-base+8*ids.index(0x315B))[0]==0x40A09000,'video-orientation row transition table at the fixed events window')
        # Value render: both row hooks call the stock boolean value
        # widget with the value byte itself; the retired string-id call
        # must be gone from the unit.
        words = struct.unpack_from(f'<{(unit_end - cave)//4}I', new, cave - base)
        bls = [branch_target(cave + 4 * i, w) for i, w in enumerate(words) if w >> 26 == 0x25]
        need(bls.count(0x405121E4) == 2, 'video-orientation boolean value widget calls in cave code')
        need(0x403F645C not in bls, 'video-orientation retired string-id value call still present')
        row_at=rows-base+44*ids.index(0x315B)
        need(read(new,'<I',row_at)[0]==3250,'video-orientation row title id 3250')
        need(read(new,'<I',row_at+16)[0]==0x20901005,'video-orientation row class word')
        need(read(new,'<I',row_at+20)[0]==0x1327,'video-orientation row value sub-widget')
        orient_result=dict(cave=hex(cave),unit_end=hex(unit_end),events_window='0x40a09000-0x40a09580 (fixed cave sub-window)',state_window='0xa0281a800-0xa0281a900 (boot-copied data mirror, EG 0x4b25800)',row='0x315b',title_id=3250,value_widget='0x405121e4 (stock boolean widget; string-id path 0x403f645c retired)',sentinel='0x5A armed at first boot, mirror byte ships 0')
        need(end>=0x40A10000,'copy boundary covers the video-orientation cave')
    shutter_result=None
    if 'custom-shutter-sound' in features:
        # Fixed facts of the custom shutter sound group. The unit sits in the cave
        # 0x40981000-0x40990000, the three read-only tables follow it in their own
        # pages. The unit length and the symbol addresses are fixed facts of the
        # frozen compiled.json; the hashes of the unit are the reviewed
        # shuttersound.json. No stock instruction word is written here: the ten
        # replay slots are compared with the stock words of their own sites.
        resources=Path(__file__).resolve().parents[1]/'resources'
        pins=json.loads((resources/'compiled.json').read_text())['units']['shuttersound']
        recipe=json.loads((resources/'shuttersound.json').read_text())
        symbols={k:int(v['va'],16) for k,v in pins['symbols'].items()}
        cave,tables_at,cave_end=0x40981000,0x40986000,0x40990000
        rp_at,ep_at,cp_at=0x40986000,0x40987000,0x40988000
        unit_end=cave+pins['bytes']
        hooks=(('api',0x40E3133C),('pcm',0x40D23C4C),('flags',0x40F9C5CC),('terminal',0x40F9CDA0),
               ('fast_timer',0x40F9CC64),('composite',0x40F9CFA4),('cxx_stop',0x40F9D00C),
               ('notice_sync_end',0x40E35420),('notice_async_end',0x40E35590),('label',0x4032E130))
        need(pins['bytes']==recipe['bytes'] and pins['sha256']==recipe['sha256'],'custom-shutter-sound unit pins agree')
        need(not any(old[cave-base:cave_end-base]),'custom-shutter-sound cave free in stock')
        need(cave<unit_end<=tables_at,'custom-shutter-sound unit ends before the read-only tables')
        # The unit in the image is the reviewed unit: its ten replay slots hold the
        # stock words of the sites they replaced, and with the slots zero it hashes
        # to the zero-slot recipe.
        placed=new[cave-base:unit_end-base]
        need(hashlib.sha256(placed).hexdigest()==recipe['filled_sha256'],'custom-shutter-sound filled unit differs from the reviewed recipe')
        zeroed=bytearray(placed)
        for name,site in hooks:
            at=symbols['displaced_'+name]-cave
            need(placed[at:at+4]==old[site-base:site-base+4],'custom-shutter-sound replay slot '+name+' is the stock word of its site')
            zeroed[at:at+4]=bytes(4)
        need(hashlib.sha256(zeroed).hexdigest()==recipe['sha256'],'custom-shutter-sound unit differs from the reviewed recipe')
        def reach(site,word,link=False):
            need(word>>26==(0x25 if link else 0x05),f'custom-shutter-sound branch shape at {site:#x}')
            delta=word&0x3FFFFFF
            if delta&0x2000000:delta-=0x4000000
            return site+delta*4
        for name,site in hooks:
            need(cave<=reach(site,read(new,'<I',site-base)[0])<unit_end,f'custom-shutter-sound {name} hook branch into the cave')
        need(cave<=reach(0x405A5618,read(new,'<I',0x405A5618-base)[0],True)<unit_end,'custom-shutter-sound outer type text call into the cave')
        # The callback vector of the unit names the 64 notice thunks, all inside the unit.
        vector=symbols['callback_slots']
        need(cave<=vector and vector+8*64<=unit_end,'custom-shutter-sound callback vector inside the unit')
        need(all(cave<=v<unit_end for v in read(new,'<64Q',vector-base)),'custom-shutter-sound callback slots point into the unit')
        # The type menu hands its three submit events and its refresh to the unit.
        page_off=0xA02808000-0x4B13000                # RAM VA of the data mirror minus its EG offset
        for at,stock_value in ((0x43D9EE68-base,0x405A5878),(0x43D9EE88-base,0x405A5878),
                               (0x43D9EF28-base,0x405A5878),(0xA028ED100-page_off,0x405A57F4)):
            need(read(old,'<Q',at)[0]==stock_value and cave<=read(new,'<Q',at)[0]<unit_end,
                 'custom-shutter-sound type menu callback into the unit')
        # Four MOVZ/MOVK words load the label classifier: only their immediates
        # change, and the merged immediate moves from the stock address to the
        # table window.
        chain=[(read(new,'<I',at)[0],read(old,'<I',at)[0]) for at in range(0x403EE460-base,0x403EE470-base,4)]
        need(all((after^before)&~0x1FFFE0==0 for after,before in chain),
             'custom-shutter-sound label classifier words change the immediate only')
        def loaded(which):
            value=0
            for pair in chain:
                shift=(pair[which]>>21&3)*16
                value=value&~(0xFFFF<<shift)|(pair[which]>>5&0xFFFF)<<shift
            return value
        need(loaded(1)==0x4320A3CC and loaded(0)==cp_at,'custom-shutter-sound label classifier words load the table window')
        # Five sound page fields in the boot-copied data mirror: the rows and the
        # event bindings point at the new tables, the page counts six rows and
        # the list rectangle grows from 0x1E0 to 416.
        page=0xA028CB040-page_off
        need(read(old,'<QQH',page)==(0x43D64D94,0x43D64E70,5) and read(old,'<H',page+0x18)[0]==0x1E0
             and read(old,'<H',page+0x20)[0]==0x1E0,'custom-shutter-sound sound page stock facts')
        need(read(new,'<QQH',page)==(rp_at,ep_at,6) and read(new,'<H',page+0x18)[0]==416
             and read(new,'<H',page+0x20)[0]==416,'custom-shutter-sound sound page fields')
        # The three tables clone their stock records: the five stock rows plus the
        # picker row (label 0xD00, item 0x7E20), 26 copies of the stock event
        # binding, and the stock classifier plus 41 zero class bytes.
        rp,ep,cp=rp_at-base,ep_at-base,cp_at-base
        stock_rows,stock_events,stock_classes=0x43D64D94-base,0x43D64E70-base,0x4320A3CC-base
        need(new[rp:rp+220]==old[stock_rows:stock_rows+220],'custom-shutter-sound sound rows keep the five stock rows')
        sixth,fifth=new[rp+220:rp+264],new[rp+176:rp+220]
        need(struct.unpack_from('<H',sixth,0)[0]==0xD00 and struct.unpack_from('<I',sixth,24)[0]==0x7E20
             and sixth[2:24]==fifth[2:24] and sixth[28:]==fifth[28:],'custom-shutter-sound picker row clones the fifth row')
        need(new[ep:ep+208]==old[stock_events:stock_events+8]*26,'custom-shutter-sound event bindings clone the stock binding')
        need(new[cp:cp+0xC40]==old[stock_classes:stock_classes+0xC40] and not any(new[cp+0xC40:cp+0xC69]),
             'custom-shutter-sound label classifier clones the stock classifier')
        need(not any(new[unit_end-base:rp]) and not any(new[rp+264:ep]) and not any(new[ep+208:cp])
             and not any(new[cp+0xC69:cave_end-base]),'custom-shutter-sound cave gaps stay stock zero')
        # The private BSS of the native startup grows by 8192 bytes for the unit state.
        need(read(old,'<Q',0x80E8)[0]==0x208E000 and read(new,'<Q',0x80E8)[0]==0x2090000,'custom-shutter-sound private BSS size word')
        need(end>=cave_end,'copy boundary covers the custom-shutter-sound cave')
        shutter_result=dict(cave=hex(cave),unit_end=hex(unit_end),unit_sha256=recipe['sha256'],
                            filled_sha256=recipe['filled_sha256'],callback_slots=hex(vector),
                            tables=dict(rp=[hex(rp_at),hex(rp_at+264)],ep=[hex(ep_at),hex(ep_at+208)],
                                        cp=[hex(cp_at),hex(cp_at+0xC69)]),
                            detection='0x40e3133c',bss_size='0x2090000')
    spaf_result=None
    if spaf:
        # Fixed facts of the sp-af group (design spec 4.5).  The group joins
        # as the seventh all-on member, so these facts describe the
        # seven-group product: the AF dispatcher and its 1448-entry jump
        # table keep their stock bytes (the recompression and retargeting
        # of the vendored overlay retired), the chain hands the text stub
        # its entry through the shutter-sound unit's back-jump, the 32 core
        # hook words and the two arena entry words decode onto their pinned
        # targets, the Z9 producer slice rides as carried bytes and the
        # gate unit carries its seeding literal and constants.
        # The stock jump table holds 1,448 eight-byte entries (11,584 B): the
        # stock image carries 1,448 consecutive qwords inside the dispatcher
        # span from 0x44EC94B0, and the vendored overlay span covered the same
        # 11,584 B.  The purity fact covers every entry.
        dispatch_lo,dispatch_hi=0x40F3911C,0x40F433EC   # the restored AF dispatcher
        jump_lo,jump_hi=0x44EC94B0,0x44ECC1F0           # the restored jump table
        q3=0x40F3E78C                                     # the base opengate Q3 hook word
        def decode(site,word):
            # The b/bl target of one word; the caller owns the opcode check.
            delta=word&0x3FFFFFF
            if delta&0x2000000:delta-=0x4000000
            return site+delta*4
        # Dispatcher purity: word for word stock, the sole exemption being
        # the base's own Q3 hook, which must decode as an unconditional
        # branch into the opengate unit window.
        changed=[va for va in range(dispatch_lo,dispatch_hi,4)
                 if new[va-base:va-base+4]!=old[va-base:va-base+4]]
        need(set(changed)<={q3},'sp-af dispatcher purity: the restored AF dispatcher '
             '0x40f3911c-0x40f433ec changed at %s; only the base opengate Q3 hook '
             'word 0x40f3e78c may differ'%(', '.join(hex(v) for v in sorted(changed))))
        q3_word=read(new,'<I',q3-base)[0]
        need(q3_word>>26==0x05,'sp-af Q3 hook word: the exemption at 0x40f3e78c is '
             'not an unconditional branch')
        q3_target=decode(q3,q3_word)
        need(0x40950000<=q3_target<0x40A00000,'sp-af Q3 hook word: the exemption '
             'branch leaves the opengate unit window 0x40950000-0x40a00000')
        # Jump-table purity: the whole span the dispatcher reads through its
        # five mask lanes is stock again (no template-item seeding edit).
        need(new[jump_lo-base:jump_hi-base]==old[jump_lo-base:jump_hi-base],
             'sp-af jump table purity: the restored jump table 0x44ec94b0-0x44ecc1f0 '
             'differs from stock')
        # The chain: the label site stays the base shutter-sound branch (the
        # 33rd vendored hook site, dropped from the native ledger), the
        # chain patch word is the text stub's entry, and the shutter-sound
        # unit's back-jump -- the word after its label replay slot -- is the
        # one branch into the chain entry the whole image carries.
        pins=json.loads((Path(__file__).resolve().parents[1]/'resources/compiled.json').read_text())['units']['shuttersound']
        label_entry=int(pins['symbols']['mark2_discovery_label']['va'],16)
        back_jump=int(pins['symbols']['displaced_label']['va'],16)+4
        label_word=read(new,'<I',0x4032E130-base)[0]
        need(label_word>>26==0x05,'sp-af chain: the label word at 0x4032e130 is not '
             'an unconditional branch')
        need(decode(0x4032E130,label_word)==label_entry,'sp-af chain: the label site '
             '0x4032e130 must stay the base shutter-sound label branch %s'%hex(label_entry))
        patch_word=read(new,'<I',0x4032E134-base)[0]
        need(patch_word>>26==0x05,'sp-af chain patch: the word at 0x4032e134 is not '
             'an unconditional branch')
        need(decode(0x4032E134,patch_word)==0x401A0040,'sp-af chain patch: 0x4032e134 '
             'must be b 0x401a0040')
        hits=_branches_to(new,0x4032E134)
        need(len(hits)==1 and hits[0][0]==back_jump and hits[0][1]&0xFC000000==0x14000000,
             'sp-af chain: %d words branch to the chain entry 0x4032e134 (%s); expected '
             'exactly the shutter-sound back-jump %s'%(len(hits),
             ', '.join(hex(v) for v,_ in hits) or 'none',hex(back_jump)))
        # The 32 core hook words: each site's word is exactly the pinned
        # branch kind (b or bl) and reaches exactly its pinned spaf-core
        # entry -- a membership-only check would accept a word pointing
        # at the wrong pinned entry or carrying the wrong link bit.
        for va, link, target in SPAF_HOOK_SITES:
            word=read(new,'<I',va-base)[0]
            need(word>>26==(0x25 if link else 0x05),'sp-af core hook: the word '
                 'at %#x is not the %s its pin froze'%(va,'bl' if link else 'b'))
            need(decode(va,word)==target,'sp-af core hook: the word at %#x '
                 'does not reach its pinned entry %#x'%(va,target))
        # The two arena entry words: the producer request hook is a bl into
        # the shim base, the dual-box hook a b into its stub base.
        word=read(new,'<I',0x40DFF688-base)[0]
        need(word>>26==0x25 and decode(0x40DFF688,word)==0x401E4000,'sp-af arena entry: '
             'the word at 0x40dff688 must be bl 0x401e4000')
        word=read(new,'<I',0x403852C4-base)[0]
        need(word>>26==0x05 and decode(0x403852C4,word)==0x401E5D50,'sp-af arena entry: '
             'the word at 0x403852c4 must be b 0x401e5d50')
        # The Z9 producer slice: 6,224 carried bytes, hash-pinned against
        # the z9-slice.bin digest of tests/test_spaf_data.py.
        need(hashlib.sha256(new[0x401E4500-base:0x401E5D50-base]).hexdigest()==SPAF_Z9_SLICE_SHA256,
             'sp-af Z9 slice: the region 0x401e4500-0x401e5d50 differs from the '
             'carried z9-slice.bin')
        # The gate unit's fixed window (spec 4.2); the reservation tail past
        # the placed unit ships stock zero, so the byte search covers
        # exactly the placed bytes.  The magic rides the 8-byte pool form
        # 0x000000003146415a at the unit tail.
        need(struct.pack('<I',0x3146415A) in new[0x401B2000-base:0x401B4000-base],
             'sp-af gate magic: the literal 0x3146415a is absent from the spaf-gate '
             'unit window 0x401b2000-0x401b4000 -- the in-gate mask seeding is gone')
        # The two seeding constants of spec 4.4 (the photo default 0x5F0 and
        # the video default 0x6F0): they ride MOVZ immediates in the placed
        # gate code, not pool literals, so the fact decodes the words
        # instead of byte-searching.  The mask pins the hw shift bits too
        # (the shape style of the movie-output fact): a `movz w,#imm,lsl #16`
        # carries the same immediate field but loads a different value.
        gate_words=struct.unpack_from(f'<{(0x401B4000-0x401B2000)//4}I',new,0x401B2000-base)
        gate_seeds={}
        for name,immediate in (('photo',0x5F0),('video',0x6F0)):
            sites=[0x401B2000+4*i for i,w in enumerate(gate_words)
                   if (w&0xFFE00000)==0x52800000 and (w>>5)&0xFFFF==immediate]
            need(sites,'sp-af gate seed: no MOVZ word in the spaf-gate unit window '
                 'carries the %s seeding constant %#x'%(name,immediate))
            gate_seeds[name]='movz %#x at %s'%(immediate,hex(sites[0]))
        # The language-35 directory pointer (0x4327C6B8, the directory entry
        # the vendored overlay repointed at its own tables): the native
        # build never writes it, so it keeps the base NFP redirection -- the
        # shared language-table fact above pins the same byte from its side.
        need(read(new,'<Q',0x311C6B8)[0]==STRING_TABLES+35*entries*4,
             'sp-af language-35 directory: the pointer must keep the base NFP string '
             'redirection')
        spaf_result=dict(
            dispatcher='0x40f3911c-0x40f433ec stock-pure; exemption 0x40f3e78c -> %s'%hex(q3_target),
            jump_table='0x44ec94b0-0x44ecc1f0 stock-pure',
            chain=dict(label='0x4032e130 -> 0x%08x'%label_entry,
                       patch='0x4032e134 -> 0x401a0040',
                       back_jump='0x%08x -> 0x4032e134'%back_jump),
            core_hooks=len(SPAF_HOOK_SITES),
            arena=dict(producer='0x40dff688 -> 0x401e4000',dualbox='0x403852c4 -> 0x401e5d50'),
            z9_slice_sha256=SPAF_Z9_SLICE_SHA256,
            gate_magic='0x3146415a',
            gate_seeds=gate_seeds,
            language35='base NFP redirection kept')
    # v0.5.1, video recording only: the local movie output slot holds one 1280x848 NV12 frame, and both 4.1K 3:2
    # AF geometry calls enter the fix unit in the open-gate code tail. Without the group both stay stock.
    lo,hi=read(new,'<I',0x40CF4620-base)[0],read(new,'<I',0x40CF4630-base)[0]
    need(lo&0xFFE0001F==0x5280000D and hi&0xFFE0001F==0x72A0000D,'movie output slot instruction shape')
    need(((lo>>5)&65535)|(((hi>>5)&65535)<<16)==(0x18D800 if framing else 0x151800),'movie output slot size')
    for site in (0x41055AC0,0x410567DC):
        word=read(new,'<I',site-base)[0]
        target=site+(((word&0x3FFFFFF)^0x2000000)-0x2000000)*4
        need((word>>26==0x25 and target==0x40968000) if framing else new[site-base:site-base+4]==old[site-base:site-base+4],
             '4.1K 3:2 AF geometry entry')
    return dict(status='PASS',video_menu=video,language_tables=36 if photo or video else 0,offsets_per_language=entries if photo or video else 3137,
                exact_group_visibility=True,zero_state=True,loader_end=hex(end),**{"video-orientation":orient_result},
                **{"custom-shutter-sound":shutter_result},**{"sp-af":spaf_result})


# ---- Build-time address-coupling guards ----

ORG_DIRECTIVE = re.compile(r'(?m)^[ \t]*(?:(?:[\w.$]+|\d+):[ \t]*)?\.org\b')


def assert_no_org_directives(sources):
    """The .org scan: unit assembly sources must not pin their own layout.

    sources is the SPECS-declared unit source list (z8patch.compiled.
    unit_asm_sources, which also enforces that every *.S under a
    registered unit's source directory carries a declaration): scanning
    the declared set instead of a filesystem glob means an assembly
    source must be registered in SPECS to be built or scanned at all.
    Every source is refused on any .org directive: unit sources carry
    only code + literal pool, and placement is owned by patcher-constant
    windows (the AGENTS.md iron rule).  .balign/.space stay legal --
    in-unit padding and self-referenced data do not freeze external
    bytes.  Returns the number of sources scanned.
    """
    sources = sorted(sources)
    if not sources:
        raise ValueError('Address coupling: no unit assembly sources '
                         'declared by SPECS')
    for path in sources:
        text = path.read_text()
        hit = ORG_DIRECTIVE.search(text)
        if hit:
            line = text.count('\n', 0, hit.start()) + 1
            raise ValueError('Address coupling: %s line %d uses the banned .org '
                             'directive: unit sources stay pure code + pool, '
                             'placement belongs to patcher-constant windows'
                             % (path, line))
    return len(sources)


# Registered-entry contract for the C-compiled units.  The frozen Release
# symbol tables (resources/compiled.json) carry no ELF binding bit, so the
# asm .global scan cannot apply: this explicit table is the registration.
# Every name below is an external-linkage hook/interface function that the
# owning patcher writes into an emit-region qword (pre-capture callback
# slots; pixel shift menu/modal/browser callbacks); each was proven by the
# existing-stock sweep of the whole firmware image.
C_UNIT_ENTRY_CONTRACT = {
    'precapture': ('precapture_display_mode', 'precapture_ordinary_code',
                   'precapture_ordinary_star', 'precapture_quality_code',
                   'precapture_quality_star'),
    'pixelshift': ('ps8_browser_entry', 'ps8_browser_event', 'ps8_browser_exit',
                   'ps8_browser_refresh',
                   'psm_menu_action', 'psm_menu_available', 'psm_modal_action',
                   'psm_modal_entry', 'psm_modal_exit', 'psm_modal_ok',
                   'psm_modal_refresh', 'psm_photo_entry', 'psm_photo_refresh'),
    'pixelshift-af': (),
    # The shutter sound recipe points three submit-event qwords and one refresh
    # qword of the type menu at these two unit entries.
    'shuttersound': ('mark2_discovery_submit', 'mark2_sound_refresh'),
}


# Supplementary entry registration for assembly units whose interface hooks
# are declared .global from inside a macro body: the im_wrap macro in
# z8opengate/src/e1_hooks.S emits `.global \name` per instantiation, which
# asm_global_declarations' line regex cannot resolve, yet z8opengate/e1.py
# installs those hooks into emit-region descriptor qwords (the N-RAW i-menu
# slots).  Like the C table, every name must exist in the compiled unit's
# symbol table -- a stale or misspelled name fails loudly in
# registered_unit_entries -- and the table only ADDS registered entries;
# it never exempts any pointer from the cross-region sweep.
# Deliberately NOT listed: the `direction` macro in z8opengate/fixes/hooks.S
# also declares .global from a macro body (af_forward, af_inverse), but
# z8opengate/fix_sites.py installs those hooks as word-sized branch edits,
# and the cross-region sweep checks only 8-byte pointers, so no framing-fixes
# entry needs registration; add it here only if a future patcher starts
# writing qword pointers that name those symbols.
ASM_UNIT_ENTRY_CONTRACT = {
    'opengate': ('im_cancel_hook', 'im_dial_hook', 'im_grid_hook',
                 'im_selected_hook'),
}


def asm_global_declarations(paths):
    """Names declared .global in the given assembly sources.

    For asm units this is the registered-entry signal: link_elf exposes
    every named label (code and data alike), so the module author's .global
    directive is what marks an interface entry.
    """
    declared = set()
    for path in paths:
        declared.update(re.findall(r'^[ \t]*\.globa?l[ \t]+([\w.$]+)',
                                   path.read_text(), re.M))
    return declared


def registered_unit_entries(name, entries, sources):
    """Registered entry VAs of a loaded unit, as (symbol -> VA).

    entries is the loaded symbol table (symbol -> VA).  C units use the
    explicit C_UNIT_ENTRY_CONTRACT (stale names fail loudly); asm units
    use their .global declarations intersected with the symbol table,
    plus ASM_UNIT_ENTRY_CONTRACT for entries whose .global the macro
    expansion hides from the line scan (same stale-name discipline).
    """
    if name in C_UNIT_ENTRY_CONTRACT:
        missing = [s for s in C_UNIT_ENTRY_CONTRACT[name] if s not in entries]
        if missing:
            raise ValueError('Address coupling: C unit entry contract stale '
                             'for %s, symbols missing from the unit: %s'
                             % (name, missing))
        return {s: entries[s] for s in C_UNIT_ENTRY_CONTRACT[name]}
    extra = ASM_UNIT_ENTRY_CONTRACT.get(name, ())
    missing = [s for s in extra if s not in entries]
    if missing:
        raise ValueError('Address coupling: ASM unit entry contract stale '
                         'for %s, symbols missing from the unit: %s'
                         % (name, missing))
    declared = asm_global_declarations(sources) & set(entries)
    declared |= set(extra)
    return {s: entries[s] for s in declared}


def assert_no_cross_region_pointers(rows, placements, base=0x40160000):
    """The pointer sweep: emit-region bytes may only name registered unit entries.

    rows are the composition edits (dicts with offset/end/new, EG offsets);
    placements are (name, start_va, end_va, registered_entries) for every
    unit the composition loaded.  Every 8-byte-aligned qword of the emit
    region OUTSIDE the unit spans (bytes inside a unit span are that
    unit's own business -- internal self-references) whose value falls
    inside a unit span must equal a registered entry symbol VA of that
    unit -- otherwise the frozen external bytes would couple to
    unit-internal addresses that any code growth moves.  Branch/word-sized
    hook edits are out of scope (they relocate with every refreeze by
    design).
    """
    spans = [(start, stop) for _, start, stop, _ in placements]
    for row in rows:
        at, end, raw = row['offset'], row['end'], row['new']
        pos = at + (-(base + at)) % 8
        while pos + 8 <= end:
            if not any(start - base <= pos < stop - base for start, stop in spans):
                value = struct.unpack_from('<Q', raw, pos - at)[0]
                for name, start, stop, registered in placements:
                    if start <= value < stop and value not in registered.values():
                        raise ValueError(
                            'Address coupling: emit-region qword at %s names %s '
                            'inside unit %s [%s,%s) but it is not a registered '
                            'entry symbol of that unit'
                            % (hex(base + pos), hex(value), name,
                               hex(start), hex(stop)))
            pos += 8


def assert_no_cave_store_targets(code, base, window, whitelist=None):
    """Guard A: a unit's data stores must resolve outside the cave window.

    Disassembles the assembled unit (capstone; literal-pool bytes surface
    as skipdata, not instructions) and checks every data-writing
    instruction -- the whole st* family plus the LSE atomic writes
    (swp*/cas*); unknown store shapes are never a silent pass class.  The
    store's base register is resolved inside its basic block:

    * adr / adrp / ldr =literal / movz(+movk) / add-immediate chains give
      an absolute address (32-bit writes keep the paired X view in sync:
      zero-extension makes the X view take the same value); window hits
      raise;
    * an immediate addressing offset folds into the resolved address;
    * the stack (sp/wsp/x29) and incoming argument registers (x0..x7)
      are pass-through classes (the hook never owns those targets; an
      argument register REDEFINED inside the block is resolved, not
      passed through);
    * anything else (base loaded from memory, register-offset addressing,
      live-in non-argument registers) is conservatively rejected: prefer
      a false alarm over a missed cave write.

    whitelist maps a store's absolute address to a documented reason and
    is the explicit escape hatch for proven-safe unresolvable shapes.
    The resolution window is the store's basic block -- the straight-line
    run since the last control transfer of ANY kind (b/b.cond,
    cbz/cbnz/tbz/tbnz, br/blr/bl, ret; calls also clobber caller-saved
    registers).  Divergent redefinitions across a conditional branch and
    its join therefore cannot produce a false pass: any def outside the
    window is unresolvable and lands in the whitelist path.
    """
    from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
    whitelist = whitelist or {}
    code = bytes(code)
    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    md.skipdata = True
    insns = list(md.disasm(code, base))
    argument = {'x%d' % r for r in range(8)} | {'w%d' % r for r in range(8)}
    stack = {'sp', 'wsp', 'x29', 'w29'}
    defs = {}                       # register -> ('abs', value) | None

    def is_store(mnemonic):
        # Every AArch64 memory write: the st* family (str/strb/strh/stp/
        # stnp/stur/sttr/stlr plus sturb/sttrb/stadd/... variants) and the
        # LSE atomic exchanges -- an unrecognized store mnemonic is still
        # a store, never a silent pass.
        return (mnemonic.startswith('st') or mnemonic.startswith('swp')
                or mnemonic.startswith('cas'))

    def is_transfer(mnemonic):
        # Any control transfer ends the basic block (conservative window).
        return (mnemonic in ('ret', 'br', 'blr', 'bl', 'cbz', 'cbnz',
                             'tbz', 'tbnz')
                or mnemonic == 'b' or mnemonic.startswith('b.'))

    def paired(reg):
        return ('x' if reg[0] == 'w' else 'w') + reg[1:] \
            if reg[:1] in ('x', 'w') else None

    def lookup(reg):
        # An explicit None entry is a tracked-unresolvable state and must
        # not resurrect through the paired register: after an X write of
        # a value >= 2^32 the W view is dead, not inheritable.
        if reg in defs:
            return defs[reg]
        pair = paired(reg)
        return defs.get(pair) if pair else None

    def clear(reg):
        defs[reg] = None
        if reg.startswith('w'):
            defs['x' + reg[1:]] = None
        elif reg.startswith('x'):
            defs['w' + reg[1:]] = None

    def define(reg, state):
        # A 32-bit write zero-extends into the paired X register, so the
        # X view takes the SAME tracked value (I-1: dropping the alias
        # back to an "untouched argument register" was a silent pass).
        # A 64-bit write destroys the paired W view: a value below 2^32
        # keeps it exact (reading Wn after writing Xn yields the same
        # value), anything larger leaves the W view stale by construction
        # and must drop to unresolvable (A3: the stale value was readable
        # back through a W-view copy and fed a store base).
        defs[reg] = state
        if reg.startswith('w'):
            defs['x' + reg[1:]] = state
        elif reg.startswith('x'):
            defs['w' + reg[1:]] = state if not state[1] >> 32 else None

    def fail(address, message):
        if address in whitelist or hex(address) in whitelist:
            return
        raise ValueError('Store census: ' + message)

    for ins in insns:
        mnemonic, operands = ins.mnemonic, ins.op_str
        if is_store(mnemonic):
            inner = operands[operands.index('[') + 1:operands.rindex(']')]
            parts = [p.strip() for p in inner.split(',')]
            base_reg, offset = parts[0], None
            register_offset = len(parts) > 1 and not parts[1].startswith('#')
            if len(parts) > 1 and parts[1].startswith('#'):
                offset = int(parts[1][1:], 0)
            if base_reg in stack:
                pass                        # stack frame store
            elif base_reg in argument and base_reg not in defs:
                pass                        # incoming parameter target
            elif register_offset:
                fail(ins.address, 'store at %s uses register-offset '
                     'addressing (base %s): effective address not statically '
                     'resolvable' % (hex(ins.address), base_reg))
            else:
                state = defs.get(base_reg, 'live-in')
                if state == 'live-in':
                    fail(ins.address, 'cannot resolve store base %s at %s: '
                         'register has no definition in its basic block '
                         '(not an argument register)' % (base_reg, hex(ins.address)))
                elif state is None:
                    fail(ins.address, 'cannot resolve store base %s at %s: '
                         'register source is not statically resolvable'
                         % (base_reg, hex(ins.address)))
                else:
                    target = state[1] + (offset or 0)
                    if window[0] <= target < window[1]:
                        fail(ins.address, 'store at %s (base %s) resolves into '
                             'the cave window %s-%s: %s -- the cave is '
                             'read-only at EL0, unit data belongs in a '
                             'writable window'
                             % (hex(ins.address), base_reg,
                                hex(window[0]), hex(window[1]), hex(target)))
        elif mnemonic in ('adr', 'adrp'):
            dest = operands.split(',')[0].strip()
            target = int(operands.split('#')[1], 0)
            define(dest, ('abs', target))
        elif mnemonic == 'ldr' and '[' not in operands and '#' in operands:
            dest = operands.split(',')[0].strip()
            slot = int(operands.split('#')[1], 0) - base
            width = 4 if dest.startswith('w') else 8
            fmt = '<I' if width == 4 else '<Q'
            if 0 <= slot <= len(code) - width:
                define(dest, ('abs', struct.unpack_from(fmt, code, slot)[0]))
            else:
                clear(dest)
        elif mnemonic in ('movz', 'mov') and '#' in operands and '[' not in operands:
            dest, rest = [p.strip() for p in operands.split(',', 1)]
            imm = int(rest.split('#')[1].split(',')[0].strip(), 0)
            shift = 0
            if 'lsl' in rest:
                shift = int(rest.split('lsl')[1].replace('#', '').strip(), 0)
            if dest.startswith(('x', 'w')):
                define(dest, ('abs', imm << shift))
        elif mnemonic == 'movk':
            dest, rest = [p.strip() for p in operands.split(',', 1)]
            imm = int(rest.split('#')[1].split(',')[0].strip(), 0)
            shift = int(rest.split('lsl')[1].replace('#', '').strip(), 0) \
                if 'lsl' in rest else 0
            prior = defs.get(dest)
            if isinstance(prior, tuple):
                merged = (prior[1] & ~(0xFFFF << shift)) | (imm << shift)
                define(dest, ('abs', merged))
            else:
                clear(dest)
        elif mnemonic in ('add', 'sub') and operands.count(',') == 2:
            dest, source, immediate = [p.strip() for p in operands.split(',')]
            if immediate.startswith('#'):
                prior = lookup(source)
                delta = int(immediate[1:], 0) * (1 if mnemonic == 'add' else -1)
                if isinstance(prior, tuple):
                    value = prior[1] + delta
                    if dest.startswith('w'):
                        value &= 0xFFFFFFFF     # 32-bit wrap, zero-extended
                    define(dest, ('abs', value))
                else:
                    clear(dest)
            else:
                clear(dest)
        elif mnemonic == 'mov' and '#' not in operands and '[' not in operands:
            dest, source = [p.strip() for p in operands.split(',', 1)]
            state = lookup(source)
            if isinstance(state, tuple) and dest.startswith('w') and state[1] >> 32:
                state = None      # 64-bit source truncated into a 32-bit view
            if isinstance(state, tuple):
                define(dest, state)     # keeps the paired X/W view in sync
            else:
                clear(dest)
        elif not is_transfer(mnemonic):
            first = operands.split(',')[0].strip() if operands else ''
            if first.startswith(('x', 'w')) or first in ('sp', 'wsp'):
                clear(first)
        if is_transfer(mnemonic):
            defs.clear()          # any control transfer ends the basic block
