# extract.py - copy what the converter needs out of YOUR OWN KOTOR I / II install into the
# kit's work folder, and write the small index files the job list is built from.
#
# Read-only on the games: every game file is opened with 'rb' and nothing is ever written
# inside an install folder. Run it with:   python -I extract.py [step,step,...]
# Steps (default: all of them, in this order):
#   models     every model (.mdl + .mdx) the game's chitin.key lists   -> <game>\models\
#   textures   every texture in TexturePacks\swpc_tex_tpa.erf (the high-quality pack)
#                                                                         -> <game>\textures\tpc\
#   lightmaps  every TGA picture the chitin.key lists (KOTOR I's baked room light)
#                                                                         -> <game>\lightmaps\
#   layouts    every area layout (.lyt: which room sits where)            -> <game>\layouts\
#   tables     the 2DA tables the job list reads (appearance, heads, ...) -> <game>\2da\
#   areas      maps\area_survey.json: each area's name and light colours (from the module's
#              .are file) and each room's walkable floor box (from its .wok walkmesh), plus
#              maps\manifest.json (one row per layout)
#   gear       gear\manifest.json: a readable name and a category for weapon, item and
#              placeable models (from the item templates, baseitems.2da and placeables.2da)
# <game> is kotor1 or kotor2 inside the work folder. Files already there with the right
# size are skipped, so a stopped run carries on where it was.
#
# Why these exact folders and files: they are the inputs the original (private) pipeline
# reads, laid out the same way, so the converter scripts work unchanged on them. Every
# file comes straight out of the game's own archives, byte for byte (checked against the
# private extraction on 2026-11-20). Each step logs to <work>\logs\extract.log.

import json
import os
import re
import struct
import sys
import time

KIT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, KIT)
import kitconfig as C
import kreaders as kr

log = C.Log('extract')

# Resource type numbers used by KOTOR's archives.
RT_TGA, RT_2DA, RT_MDL, RT_MDX, RT_TPC = 3, 2017, 2002, 3008, 3007
RT_LYT, RT_WOK, RT_ARE, RT_UTI = 3000, 2016, 2012, 2025
TABLES = ('appearance', 'heads', 'baseitems', 'placeables', 'surfacemat')
STEPS = ('models', 'textures', 'lightmaps', 'layouts', 'tables', 'areas', 'gear')


# ---------------------------------------------------------------- helpers

def out_dir(game, *parts):
    d = os.path.join(C.WORK, game, *parts)
    os.makedirs(d, exist_ok=True)
    return d


def write_if_needed(path, size, read):
    """Write a resource unless a file of the same size is already there. read() is only
    called when the bytes are needed. Returns True when a file was written."""
    if os.path.exists(path) and os.path.getsize(path) == size:
        return False
    data = read()
    tmp = path + '.part'
    with open(tmp, 'wb') as f:
        f.write(data)
    os.replace(tmp, path)          # never leave a half-written file under the real name
    return True


def key_of(game):
    root = C.GAMES[game]
    key = kr.KEY(os.path.join(root, 'chitin.key'), root)
    key.stream = KeyStream(key)
    return key


class KeyStream:
    """Read single chitin.key resources through BIFStream (seek + read), so a lookup in
    models.bif doesn't load the whole ~1 GB archive into memory as kr.KEY.read_resource
    would. Each BIF is opened once, read-only, and closed by close()."""

    def __init__(self, key):
        self.key, self.open = key, {}

    def by_resid(self, resid):
        idx = resid >> 20
        if idx not in self.open:
            self.open[idx] = kr.BIFStream(self.key.bif_path(idx))
        return self.open[idx].read(resid & 0xFFFFF)

    def read(self, resref, rt):
        resid = self.key.entries.get((resref.lower(), rt))
        return None if resid is None else self.by_resid(resid)

    def close(self):
        for b in self.open.values():
            b.close()
        self.open.clear()


def dump_key_types(game, key, types, folder, ext_of):
    """Copy every chitin.key resource of the given types out of the BIFs, opening each
    BIF once (read-only, one resource at a time)."""
    by_bif = {}
    for (resref, rt), resid in key.entries.items():
        if rt in types:
            by_bif.setdefault(resid >> 20, []).append((resref, rt, resid & 0xFFFFF))
    written = total = 0
    for bif_idx, items in sorted(by_bif.items()):
        path = key.bif_path(bif_idx)
        if not os.path.exists(path):
            # The key names BIFs with the game's own capitals; Windows ignores case, but
            # say which file is missing if one really is.
            log(f'  {game}: BIF listed in chitin.key not found: {path}')
            continue
        bif = kr.BIFStream(path)
        try:
            for resref, rt, residx in items:
                size = bif.size(residx)
                if size is None:
                    continue
                total += 1
                dest = os.path.join(folder, resref + ext_of[rt])
                if write_if_needed(dest, size, lambda: bif.read(residx)):
                    written += 1
        finally:
            bif.close()
        log(f'  {game}: {os.path.basename(path)}: {len(items)} files checked')
    return written, total


def find_dir(root, name):
    """A sub-folder of an install, whatever its capitals (KOTOR II says Modules)."""
    for d in os.listdir(root):
        if d.lower() == name.lower() and os.path.isdir(os.path.join(root, d)):
            return os.path.join(root, d)
    return None


def module_archives(game):
    """(file name, entries, reader) for every module archive (.rim / .erf / .mod) in the
    install's modules folder, in name order. reader(off, size) returns the bytes."""
    d = find_dir(C.GAMES[game], 'modules')
    if not d:
        return
    for f in sorted(os.listdir(d)):
        low, path = f.lower(), os.path.join(d, f)
        if low.endswith('.rim'):
            fh = open(path, 'rb')
            head = fh.read(20)
            if head[:4] != b'RIM ':
                fh.close()
                continue
            count, off_entries = struct.unpack_from('<II', head, 12)
            fh.seek(off_entries)
            raw = fh.read(count * 32)
            entries = []
            for i in range(count):
                b = i * 32
                resref = raw[b:b + 16].rstrip(b'\x00').decode('latin-1').lower()
                rt, _rid, off, size = struct.unpack_from('<IIII', raw, b + 16)
                entries.append((resref, rt, off, size))

            def reader(off, size, fh=fh):
                fh.seek(off)
                return fh.read(size)
            yield f, entries, reader
            fh.close()
        elif low.endswith(('.erf', '.mod')):
            erf = kr.ERFStream(path)
            yield f, erf.entries, erf.read_at
            erf.close()


def tlk_of(game):
    return kr.TLK(os.path.join(C.GAMES[game], 'dialog.tlk'))


def text(tlk, loc):
    """A CExoLocString's text: the talk-table entry, else its own embedded string."""
    if not isinstance(loc, dict):
        return None
    if loc.get('strref') not in (None, 0xFFFFFFFF):
        t = tlk.get(loc['strref'])
        if t and t.strip():
            return t                     # as the game stores it (area names keep it exact)
    subs = [s for s in loc.get('subs') or [] if s.strip()]
    return subs[0] if subs else None


def clean_name(name):
    """A display name without the developers' placeholder marks: '{Prop IR 01}' is no
    name at all, 'Shelf{06}' becomes 'Shelf', and doubled spaces close up."""
    if not name:
        return None
    name = re.sub(r'\{[^}]*\}', '', name)
    name = re.sub(r'\s+', ' ', name).strip()
    return name or None


def table(game, name):
    p = os.path.join(C.WORK, game, '2da', name + '.2da')
    return kr.TwoDA(open(p, 'rb').read())


# ---------------------------------------------------------------- steps

def step_models(game, key):
    folder = out_dir(game, 'models')
    w, t = dump_key_types(game, key, {RT_MDL, RT_MDX}, folder, {RT_MDL: '.mdl', RT_MDX: '.mdx'})
    log(f'{game} models: {t} files ({w} written) -> {folder}')


def step_lightmaps(game, key):
    # The private pipeline reads <game>\lightmaps\<name>.tga. KOTOR I keeps its area
    # lightmaps as TGAs in data\lightmaps*.bif, which is every TGA the key lists.
    # (KOTOR II stores its lightmaps as TPCs instead, which the pipeline doesn't read, so
    # KOTOR II areas come out without the optional KOTOR-lighting models, as they do on
    # the original PC.)
    folder = out_dir(game, 'lightmaps')
    w, t = dump_key_types(game, key, {RT_TGA}, folder, {RT_TGA: '.tga'})
    log(f'{game} lightmaps: {t} files ({w} written) -> {folder}')


def step_layouts(game, key):
    folder = out_dir(game, 'layouts')
    w, t = dump_key_types(game, key, {RT_LYT}, folder, {RT_LYT: '.lyt'})
    log(f'{game} layouts: {t} files ({w} written) -> {folder}')


def step_tables(game, key):
    folder = out_dir(game, '2da')
    for name in TABLES:
        raw = key.stream.read(name, RT_2DA)
        if raw is None:
            log.fail(f'{game}: {name}.2da not in chitin.key')
        write_if_needed(os.path.join(folder, name + '.2da'), len(raw), lambda: raw)
    log(f'{game} tables: {", ".join(TABLES)} -> {folder}')


def step_textures(game, key):
    pack = find_dir(C.GAMES[game], 'texturepacks')
    path = pack and os.path.join(pack, 'swpc_tex_tpa.erf')
    if not path or not os.path.exists(path):
        log.fail(f'{game}: TexturePacks\\swpc_tex_tpa.erf not found in {C.GAMES[game]}')
    folder = out_dir(game, 'textures', 'tpc')
    erf = kr.ERFStream(path)
    w = t = 0
    try:
        for resref, rt, off, size in erf.entries:
            if rt != RT_TPC:
                continue
            t += 1
            if write_if_needed(os.path.join(folder, resref + '.tpc'), size, lambda: erf.read_at(off, size)):
                w += 1
    finally:
        erf.close()
    log(f'{game} textures: {t} TPCs ({w} written) from {path} -> {folder}')


def walk_bounds(raw, walkable):
    """Box round a room's walkable floor, from its .wok (BWM V1.0) walkmesh: the faces
    whose surface material walks (surfacemat.2da). The vertices are already in the
    area's world space (metres). None when the room has no walkable faces."""
    if raw is None or raw[:8] != b'BWM V1.0':
        return None, 0, 0
    vc, vo, fc, fo, mo = struct.unpack_from('<5I', raw, 0x48)
    pts = []
    walk = 0
    for i in range(fc):
        if struct.unpack_from('<I', raw, mo + 4 * i)[0] not in walkable:
            continue
        walk += 1
        for vi in struct.unpack_from('<3I', raw, fo + 12 * i):
            pts.append(struct.unpack_from('<3f', raw, vo + 12 * vi))
    if not pts:
        return None, fc, 0
    return [[min(p[k] for p in pts) for k in range(3)], [max(p[k] for p in pts) for k in range(3)]], fc, walk


def read_lyt(path):
    """Rooms (name, [x, y, z]) from a .lyt layout, in file order."""
    rooms = []
    lines = open(path, encoding='latin-1').read().splitlines()
    for i, line in enumerate(lines):
        if line.strip().lower().startswith('roomcount'):
            n = int(line.split()[1])
            for r in lines[i + 1:i + 1 + n]:
                p = r.split()
                if len(p) >= 4:
                    rooms.append((p[0].lower(), [float(v) for v in p[1:4]]))
            break
    return rooms


def colour(v):
    """KOTOR packs a colour into one number as 0x00BBGGRR; return [r, g, b] in 0..1."""
    v = int(v or 0)
    return [((v >> s) & 255) / 255.0 for s in (0, 8, 16)]


def step_areas(game, key, survey, layouts_manifest):
    """Per layout: the area's name and its sun / ambient colours (from the .are file the
    module holds) and each room's walkable box. sfm_jobs.py names the area models from
    'name'; sfm_maps.py places the room lights and the sun from the rest."""
    tlk = tlk_of(game)
    sm = table(game, 'surfacemat')
    walkable = {i for i, r in enumerate(sm.cells) if (r.get('walk') or r.get('Walk')) == '1'}
    ares = {}
    for f, entries, reader in module_archives(game):
        for resref, rt, off, size in entries:
            if rt == RT_ARE and resref not in ares:
                # First module (in name order) that holds the area's .are wins.
                ares[resref] = (f, kr.GFF(reader(off, size)).top())
    out = {}
    lyt_dir = os.path.join(C.WORK, game, 'layouts')
    for f in sorted(os.listdir(lyt_dir)):
        if not f.lower().endswith('.lyt'):
            continue
        area = f[:-4].lower()
        rooms = []
        for room, at in read_lyt(os.path.join(lyt_dir, f)):
            bounds, faces, walk = walk_bounds(key.stream.read(room, RT_WOK), walkable)
            rooms.append({'room': room, 'at': at, 'faces': faces, 'walk_faces': walk, 'bounds': bounds})
        entry = {'module': None, 'name': None, 'sun_ambient': None, 'sun_diffuse': None,
                 'dyn_ambient': None, 'rooms': rooms}
        if area in ares:
            mod, top = ares[area]
            entry.update({'module': os.path.splitext(mod)[0].lower(), 'name': text(tlk, top.get('Name')),
                          'sun_ambient': colour(top.get('SunAmbientColor')),
                          'sun_diffuse': colour(top.get('SunDiffuseColor')),
                          'dyn_ambient': colour(top.get('DynAmbientColor'))})
        out[area] = entry
        # One row per layout, as the private maps manifest has. 'era' there was a
        # campaign judgement; the kit has none, so every area is 'now'.
        layouts_manifest.append({'game': game, 'source_layout': area, 'name': entry['name'] or area, 'era': 'now'})
    survey[game] = out
    named = sum(1 for e in out.values() if e['name'])
    log(f'{game} areas: {len(out)} layouts, {named} named from their .are file')


def step_gear(game, key, rows):
    """Readable names for item and placeable models, so their SFM models get names
    (k1/weapons/w_blstrpstl_001_blaster_pistol) as on the original PC.
    Items: an item template (.uti) draws the model <itemclass>_<ModelVariation, 3 digits>
    (baseitems.2da); its name is the template's LocalizedName. Several templates can share
    a model: the game's generic ones (resref g_...) are preferred, then name order.
    Placeables: placeables.2da's modelname, named by its strref (else its label)."""
    tlk = tlk_of(game)
    models = {f[:-4] for f in os.listdir(os.path.join(C.WORK, game, 'models')) if f.endswith('.mdl')}
    base = table(game, 'baseitems').cells
    found = {}                                     # model -> [(sort key, name, category)]

    def add_uti(resref, raw):
        try:
            top = kr.GFF(raw).top()
        except Exception:
            return
        bi, mv = top.get('BaseItem'), top.get('ModelVariation')
        if not isinstance(bi, int) or not isinstance(mv, int) or not (0 <= bi < len(base)):
            return
        cls = (base[bi].get('itemclass') or '').strip().lower()
        if not cls or cls == '****':
            return
        model = f'{cls}_{mv:03d}'
        name = clean_name(text(tlk, top.get('LocalizedName')))
        if model in models and name:
            cat = 'weapon' if cls.startswith('w_') else 'item'
            found.setdefault(model, []).append(((not resref.startswith('g_'), resref), name, cat))

    for (resref, rt), resid in key.entries.items():
        if rt == RT_UTI:
            add_uti(resref, key.stream.by_resid(resid))
    for f, entries, reader in module_archives(game):
        for resref, rt, off, size in entries:
            if rt == RT_UTI:
                add_uti(resref, reader(off, size))
    n_items = 0
    for model, cands in sorted(found.items()):
        _, name, cat = sorted(cands)[0]
        rows.append({'source_model': model, 'game': [game], 'category': cat, 'name': name,
                     'name_source': 'item template', 'era': 'now'})
        n_items += 1
    n_plc = 0
    for r in table(game, 'placeables').cells:
        model = (r.get('modelname') or '').strip().lower()
        if model not in models or model in found:
            continue
        sr = (r.get('strref') or '').strip()
        name = clean_name(tlk.get(int(sr)) if sr.isdigit() else None)
        label = (r.get('label') or '').strip()
        name = name or (clean_name(label.replace('_', ' ')) if label != '****' else None)
        if name:
            found[model] = []
            rows.append({'source_model': model, 'game': [game], 'category': 'other', 'name': name,
                         'name_source': 'placeables.2da', 'era': 'now'})
            n_plc += 1
    log(f'{game} gear: {n_items} item models and {n_plc} placeable models named')


# ---------------------------------------------------------------- main

def main():
    C.check('games', 'work')
    steps = sys.argv[1].split(',') if len(sys.argv) > 1 else list(STEPS)
    bad = [s for s in steps if s not in STEPS]
    if bad:
        log.fail(f'unknown step(s) {bad}; steps are {", ".join(STEPS)}')
    log(f'== extract {",".join(steps)} from {", ".join(f"{g}={p}" for g, p in C.GAMES.items())} into {C.WORK}')
    survey, layouts_manifest, gear_rows = {}, [], []
    for game in C.GAMES:
        t0 = time.time()
        key = key_of(game)
        for s in steps:
            log(f'-- {game}: {s}')
            if s == 'areas':
                step_areas(game, key, survey, layouts_manifest)
            elif s == 'gear':
                step_gear(game, key, gear_rows)
            else:
                globals()['step_' + s](game, key)
        key.stream.close()
        log(f'{game} done in {time.time() - t0:.0f}s')
    if 'areas' in steps:
        os.makedirs(os.path.join(C.WORK, 'maps'), exist_ok=True)
        json.dump(survey, open(os.path.join(C.WORK, 'maps', 'area_survey.json'), 'w', encoding='utf-8'), indent=1)
        json.dump(layouts_manifest, open(os.path.join(C.WORK, 'maps', 'manifest.json'), 'w', encoding='utf-8'), indent=1)
        log(f'wrote maps\\area_survey.json and maps\\manifest.json ({len(layouts_manifest)} layouts)')
    if 'gear' in steps:
        os.makedirs(os.path.join(C.WORK, 'gear'), exist_ok=True)
        json.dump({'note': 'Built by extract.py from your own game files.', 'items': gear_rows},
                  open(os.path.join(C.WORK, 'gear', 'manifest.json'), 'w', encoding='utf-8'), indent=1)
        log(f'wrote gear\\manifest.json ({len(gear_rows)} named models)')
    # A marker run_all.py checks, so a finished extraction isn't repeated.
    if set(steps) == set(STEPS):
        json.dump({'games': C.GAMES, 'finished': time.strftime('%Y-%m-%d %H:%M:%S')},
                  open(os.path.join(C.WORK, 'extract_done.json'), 'w', encoding='utf-8'), indent=1)
    log('extract finished')


if __name__ == '__main__':
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        import traceback
        log.fail(traceback.format_exc())
