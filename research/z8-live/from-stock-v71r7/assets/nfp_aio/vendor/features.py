"""Compose the seven feature groups against one exact original C3.11 payload."""
import binascii
import json
import re
from pathlib import Path
from types import SimpleNamespace
from z8prores.package import require, sha
from z8prores.patcher import public_words
from z8prores.menu import Image
from z8patch.compiled import load, unit_base, unit_sources, unit_asm_sources
from z8patch.contract import (assert_no_cross_region_pointers, assert_no_org_directives,
                              registered_unit_entries)
from z8patch.shared import Strings, VideoMenu, loader

FEATURES = ('video-recording','log-colour','still-photo-tools','raw-precapture','video-orientation',
            'custom-shutter-sound','sp-af')
ROOT = Path(__file__).resolve().parent
STOCK_SHA = 'f85e0138e2f5e660ece8560de62e0d12cb795e0e14983e50f20b61dce906c46c'


def selected_features(features):
    require(features and len(features)==len(set(features)),
            'Select one or more supported features, without duplicates')
    unknown=[f for f in features if f not in FEATURES]
    require(not unknown,'Unknown feature group: '+', '.join(map(repr,unknown))+'; supported: '+'+'.join(FEATURES))
    # The seven groups are one product, with one sanctioned omission: the
    # six-group generation mode drops video-orientation. compose, build and
    # compatibility all pass through here, so every other selection stops
    # with this one message, which names both supported selections.
    require(set(features)==set(FEATURES) or set(features)==set(FEATURES)-{'video-orientation'},
            'Only two selections are supported: the full selection '+'+'.join(FEATURES)
            +' or the six-group generation mode '
            +'+'.join(f for f in FEATURES if f!='video-orientation'))
    return [f for f in FEATURES if f in features]


def compatibility(eg, features):
    chosen = selected_features(features)
    require(len(eg)==81807711 and sha(eg)==STOCK_SHA, 'Incompatible input: exact original C3.11 EG required')
    recipes=json.loads((ROOT/'resources/combinations.json').read_text())
    profile=dict(recipes['profiles']['+'.join(chosen)])
    profile['patches']=[recipes['patches'][i] for i in profile['patches']]
    return {'composition':profile}, eg[0x14EAA90:0x14EAA98].decode()


def compose(eg, features, compiler='clang', code_source='prebuilt', *, check_recipe=True):
    """Feature edits only. Maintainer recipe generation is explicit and separate.

    features is the seven groups together, or the six-group selection without
    video-orientation; selected_features refuses anything else."""
    chosen = selected_features(features)
    require(len(eg)==81807711 and sha(eg)==STOCK_SHA, 'Incompatible input: exact original C3.11 EG required')
    require(code_source in ('source','prebuilt'), 'Select prebuilt or source')
    # Every group builds. Video recording comes first, as the framing module and then
    # the video-quality module. Log colour, raw pre-capture and the still-photo tools
    # follow. Then framing rebuilds its file type rows after those groups. Video
    # orientation, the custom shutter sound and the SP AF group come last; the
    # six-group mode leaves video-orientation out of the shared menu and loader.
    modules = []
    modules.extend(('framing','video-quality'))
    modules.append('log-colour')
    if 'video-orientation' in chosen:
        modules.append('video-orientation')
    condition_sources = {}
    img = Image(eg)
    strings,menu=Strings(),VideoMenu(eg)
    detail,callbacks={},{}
    # Build-time address-coupling guards: the .org scan refuses any .org in
    # the SPECS-declared unit assembly sources on every build; placements
    # accumulate below and the cross-region pointer sweep runs once the
    # emit region is complete.
    assert_no_org_directives(unit_asm_sources())
    placements=[]

    def record(name,size,entries):
        base=unit_base(name)
        placements.append((name,base,base+size,
                           registered_unit_entries(name,entries,unit_sources(name))))

    def unit(name):
        code,meta=load(name,code_source,compiler)
        entries={k:int(v['va'],16) for k,v in meta['symbols'].items()}
        record(name,len(code),entries)
        return code,entries

    def merge(feature,source,refinements=()):
        for e in source.edits:
            pc = 0x40160000+e['offset']
            if pc == 0x41184D8C and feature == 'photo-areas':
                continue  # final loader includes this area's private zero-filled buffers
            if pc == 0x403A036C and feature in ('opengate-nraw','sdr-heif'):
                from z8patch.photo_shared import branch_target
                condition_sources[feature] = branch_target(e)
                continue
            if pc in (0x4032DC64,0x4032DD34) and feature == 'stars':
                continue  # first test the relocated photo icon range; miss enters this star accessor
            if menu.consumed(e):continue
            overlap=[x for x in img.edits if e['offset']<x['end'] and x['offset']<e['end']]
            if overlap:
                require(e['offset']+0x40160000 in refinements and len(overlap)==1,'Unregistered feature overlap')
                previous=overlap[0]
                require(previous['offset']<=e['offset'] and e['end']<=previous['end'],'Partial refinement')
                require(bytes(img.new[e['offset']:e['end']])==e['old'],'Refinement base mismatch')
                at=e['offset']-previous['offset'];data=bytearray(previous['new'])
                data[at:at+len(e['new'])]=e['new'];previous['new']=bytes(data)
                previous['purpose']+='; '+feature+': '+e['purpose']
                img.new[e['offset']:e['end']]=e['new']
            else:
                require(eg[e['offset']:e['end']]==e['old'],'Feature expects a non-stock base')
                img.put(e['offset'],e['new'],feature+': '+e['purpose'])

    from z8opengate.patcher import build_main
    code,og_entries=unit('opengate')
    part,detail['opengate-nraw']=build_main(eg,code,og_entries,strings)
    menu.collect(part,0x2FC1)       # E2: "Video file type" row help id
    merge('opengate-nraw',part)
    from z8anamorphic.patcher import build_main
    code,entries=unit('anamorphic')
    ap,detail['anamorphic']=build_main(bytes(part.new),code,entries,strings)
    menu.collect(ap,0x310F)
    merge('anamorphic',ap,(0x40960C98,0x40962B58,0x409616A4,0x407138D0))
    callbacks['anamorphic']=entries['ap_menu_refresh_hook']
    from z8opengate.fix_sites import build_main as framing_fixes, REFINED
    fix_code,fix_entries=unit('framing-fixes')
    fixes,detail['framing-fixes']=framing_fixes(bytes(img.new),fix_code,fix_entries,og_entries,entries)
    merge('framing-fixes',fixes,REFINED)
    star,star_entries=unit('quality')
    if 'opengate-e1' in strings.groups:
        from z8prores.help_text import family_help
        for translations in strings.groups['opengate-e1']:
            translations[-1] = family_help(translations[-1])
    from z8prores.menu import build_main
    part,detail['prores']=build_main(eg,strings,star_entries['tier_hq_ok'])
    menu.collect(part,0x311B);merge('prores',part)
    callbacks['prores']=int(detail['prores']['entries']['refresh'],16)
    prores_ok=int(detail['prores']['entries']['ok'],16)
    from z8h265.patcher import build_main
    code,entries=unit('h265')
    part,detail['h265']=build_main(eg,code,entries,strings,star_entries['tier_ok_star'])
    m=detail['h265']['menu']
    menu.add(0x315A,bytes.fromhex(m['row_hex']),int(m['row_table'],16))
    merge('h265',part);callbacks['h265']=entries['tier_refresh_hook']
    from z8quality.patcher import build_main
    part,detail['stars']=build_main(eg,star,star_entries,entries['tier_ok_hook'],prores_ok)
    merge('stars',part)
    from z8log.patcher import build_main
    code,entries=unit('log')
    part,detail['log']=build_main(eg,code,entries,strings)
    menu.collect(part,0x2E38);merge('log',part)
    callbacks['log']=entries['lg_menu_refresh_hook']
    from z8precapture.patcher import edits
    code,meta=load('precapture',code_source,compiler)
    record('precapture',len(code),{k:int(v['va'],16) for k,v in meta['symbols'].items()})
    for e in edits(code,meta['symbols']):img.put(e['offset'],e['new'],e['purpose'])
    from z8precapture.menu.sites import apply as raw_menu
    code_menu,entries=unit('precapture-menu')
    require(0x409F0000+len(code)<=0x409F9000,'Pre-capture code reaches RAW menu')
    for site,old,new in raw_menu(eg,code_menu,entries):
        img.put(site-0x40160000,new,'pre-capture RAW recording menu',expect=old)
    detail['precapture']=dict(code_sha256=meta['sha256'],code_bytes=len(code),diagnostics=False,
                              space_fallback=True,remaining_count=True,dx=True,lossless_fallback='HE*')
    from z8pixelshift.patcher import build_main
    code,meta=load('pixelshift',code_source,compiler)
    af,af_meta=load('pixelshift-af',code_source,compiler)
    record('pixelshift',len(code),{k:int(v['va'],16) for k,v in meta['symbols'].items()})
    record('pixelshift-af',len(af),{k:int(v['va'],16) for k,v in af_meta['symbols'].items()})
    part,detail['pixelshift']=build_main(eg,code,meta['symbols'],af,strings)
    merge('pixelshift',part)
    from z8heif.patcher import build_main as heif
    part, detail['sdr-heif'] = heif(eg,strings,unit)
    merge('sdr-heif',part)
    from z8area.patcher import build_main as crop
    part, detail['photo-areas'] = crop(eg,strings,unit,star_entries)
    merge('photo-areas',part)
    from z8patch.photo_shared import emit_condition
    emit_condition(img,condition_sources)
    from z8opengate.e1 import refresh_file_type_rows
    detail['opengate-nraw']['e1']['file_type_page']['rows_rebuilt_after_groups']=refresh_file_type_rows(img)
    if 'video-orientation' in chosen:
        from z8videoorientation.patcher import build_main
        code,entries=unit('video-orientation')
        part,detail['video-orientation']=build_main(eg,code,entries,strings)
        m=detail['video-orientation']['menu']
        menu.add(int(m['item'],16),bytes.fromhex(m['row_hex']),int(m['row_table'],16))
        merge('video-orientation',part);callbacks['video-orientation']=entries['orient_refresh_hook']
    from z8shuttersound.patcher import build_main
    code,meta=load('shuttersound',code_source,compiler)
    entries={k:int(v['va'],16) for k,v in meta['symbols'].items()}
    record('shuttersound',len(code),entries)
    build_main(eg,bytearray(code),entries,img,detail)
    from z8spaf.patcher import build_main as spaf_build, UNIT_WINDOWS as spaf_windows
    # The seventh group. The branch mirrors the others: unit() loads each
    # SPECS unit, records its placement span and converts the entry table
    # to {symbol: int}. SP keeps its own page callbacks (the carried
    # checkbox page data installs them), so no shared-menu callback slot
    # is registered here. z8spaf's emitter returns the edit list itself --
    # the one shape difference from the Image-returning groups -- and
    # merge reads .edits, so the list rides a one-attribute namespace.
    spaf_units={}
    for name in spaf_windows:
        spaf_units[name]=unit(name)
    spaf_edits=spaf_build(eg,spaf_units)
    merge('sp-af',SimpleNamespace(edits=spaf_edits))
    detail['sp-af']=dict(edits=len(spaf_edits),
                         units={name:[hex(base),hex(base+len(spaf_units[name][0]))]
                                for name,(base,_) in spaf_windows.items()})
    detail['strings']=strings.emit(img)
    if callbacks:
        code,entries=unit('shared')
        detail['menu']=menu.emit(img,modules,code,entries,callbacks)
    else:detail['menu']=None
    detail['loader']=loader(img,modules + ['still-photo-tools','custom-shutter-sound'])
    # The SP unit windows (and the Z9 slice below the dualbox window's
    # end) all end far below the copy floor, so the boundary the six
    # groups froze already copies them and no floor entry is needed.
    # loader() sweeps every edit at or above VA 0x408BF8F0 itself, so a
    # future window placed inside the copied section lifts the boundary
    # over its own placement bytes; this guard fires only when a
    # window's reserved end sits at or above 0x40C00000 -- past the end
    # of the section the loader copies, where no floor entry could
    # reach -- instead of staying silent.
    require(max(limit for _,limit in spaf_windows.values())<=int(detail['loader']['end'],16),
            'sp-af: a unit window lies above the shared copy boundary')
    # Pointer sweep: with every edit in place, emit-region qwords outside the unit
    # spans may only name registered unit entry symbols.
    assert_no_cross_region_pointers(img.edits, placements)
    rows = [dict(offset=hex(e['offset']),bytes=len(e['new']),purpose=e['purpose'],
                 old_sha256=sha(e['old']),new_sha256=sha(e['new'])) for e in sorted(img.edits,key=lambda r:r['offset'])]
    if check_recipe:
        profile = compatibility(eg,chosen)[0]['composition']
        require(rows==profile['patches'], 'Generated edits differ from the reviewed combination recipe')
    return img, detail, rows


def build(eg, version, tag, features, compiler='clang', code_source='prebuilt'):
    chosen = selected_features(features)
    profiles, old_identity = compatibility(eg,chosen)
    public_words(version)
    require(re.fullmatch(r'[a-z][0-9]',tag), 'Tag must be a lowercase letter and digit')
    img, detail, _ = compose(eg,chosen,compiler,code_source)
    text = f'{version}.{tag}'.encode()
    for at, raw, why in [(0xEB29FC,public_words(version),'public version'),
                         (0x14EAA90,text,'runtime identity'),(len(eg)-11,text,'trailer identity')]:
        img.put(at,raw,why)
    img.put(len(eg)-2,binascii.crc_hqx(img.new[:-2],0).to_bytes(2,'big'),'EG CRC16')
    result = bytes(img.new)
    require(binascii.crc_hqx(result,0)==0,'Invalid final payload CRC')
    end, rows, preserved = 0, [], []
    for e in sorted(img.edits,key=lambda r:r['offset']):
        at = e['offset']
        require(end<=at and result[end:at]==eg[end:at],'Change outside declared windows')
        if end<at:
            preserved.append(dict(start=end,end=at,sha256=sha(eg[end:at])))
        rows.append(dict(offset=at,bytes=len(e['new']),purpose=e['purpose'],
                         before_sha256=sha(e['old']),after_sha256=sha(e['new'])))
        end=e['end']
    require(result[end:]==eg[end:],'Unlisted final change')
    return result,dict(features=chosen,input_identity=old_identity,output_identity=text.decode(),
                       profiles={k:v['id'] for k,v in profiles.items()},edits=rows,preserved_ranges=preserved,
                       all_bytes_outside_edits_preserved=True,details=detail)
