# sfm_build.py - drive the KOTOR -> Source Filmmaker conversion end to end.
#
# SFM KOTOR Kit copy of the private pipeline's builder. Changed for the kit (and only this):
#   - folders come from config.json (kitconfig.py) instead of fixed D:\ / E:\ paths;
#   - the only job set is 'all' (sfm_jobs.py's list); the owner's private job sets
#     (pilot, rebuilt ships, portrait looks, banner) and their custom texture folders are gone;
#   - 'setup' moved to setup_sfm.py, and the hlmv 'proof' step was dropped;
#   - export() waits (up to 10 minutes) for another Blender to close before giving up,
#     and tells Blender which KOTOR add-on to use (config "blender_addon");
#   - the batch keeps the animation files of the two models the shared pose library is
#     lifted from (sfm_poses.LIBRARY_SOURCES) until sfm_poses.write_library() has run.
#
# Steps (each logs every action to <work>\logs\<step>.log; a failure prints that path):
#   export    run ONE Blender over the job list (sfm_export.py) -> SMDs + info.json per model.
#   textures  decode each TPC the models use and write the VTF directly, plus a VMT whose
#             alpha handling follows the texture's TXI notes.
#   compile   write each model's QC and run SFM's studiomdl into the mod folder.
#   batch     all of the above in chunks of 40, resumable (sfm\batch_state.json, PAUSE file).
#   manifest  write sfm\manifest.json: name, source model, type, rigged/static, status, problems.
#
# Usage:  python -I sfm_build.py <step|all> all [id filter,...]
#
# Rules followed: game installs are never touched (we read the copies extract.py made);
# everything stays on your own PC; one Blender at a time.

import json
import os
import re
import shutil
import site
import subprocess
import sys
import time

if site.getusersitepackages() not in sys.path:
    sys.path.append(site.getusersitepackages())
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kitconfig as C          # every folder comes from config.json
import ktex
import sfm_poses                # pose/face presets per model (kotor_poses folder)

ROOT = C.WORK                                                      # the work folder (extract.py's copies)
WORK = os.path.join(ROOT, 'sfm')                                   # SMDs, QCs, manifest
LOGS = C.LOGS
BLENDER = C.BLENDER
SFM_GAME = C.SFM_GAME
MOD = C.MOD                                                        # SFM mod folder the models land in
BIN = C.BIN
GAME_TAG = C.GAME_TAG
STEP = 'build'


def log(msg):
    os.makedirs(LOGS, exist_ok=True)
    line = time.strftime('%H:%M:%S ') + msg
    # The Windows console is cp1252: a stray byte in a KOTOR TXI (e.g. 0x8d) crashed the
    # batch at print (2026-11-19). Print what the console can show; the log keeps it all.
    enc = sys.stdout.encoding or 'utf-8'
    print(line.encode(enc, errors='replace').decode(enc, errors='replace'), flush=True)
    with open(os.path.join(LOGS, STEP + '.log'), 'a', encoding='utf-8') as f:
        f.write(line + '\n')


def fail(msg):
    log('FAILED: ' + msg + f'; log: {os.path.join(LOGS, STEP + ".log")}')
    sys.exit(1)


def slug(text):
    return re.sub(r'[^a-z0-9]+', '_', text.lower()).strip('_')


# ---------------------------------------------------------------- job sets

def all_jobs():
    """The full batch, built by sfm_jobs.py into sfm\\jobs_all.json. (The private pipeline
    also had hand-made job sets - pilot, ships, portrait looks, banner - the kit doesn't.)"""
    path = os.path.join(WORK, 'jobs_all.json')
    if not os.path.exists(path):
        fail(f'no job list at {path}: run sfm_jobs.py (or run_all.py) first')
    return json.load(open(path, encoding='utf-8'))


JOBSETS = {'all': all_jobs}


# (The 'setup' step - mod folder, gameinfo.txt, SFM search path - lives in setup_sfm.py.)


# ---------------------------------------------------------------- export (Blender)

def blender_running():
    out = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq blender.exe', '/NH'], capture_output=True, text=True).stdout
    return out.lower().count('blender.exe')


def export(jobs):
    # One Blender at a time: several at once ran the original PC out of memory. If one is
    # open (yours, or a stuck one), wait for it to close for up to 10 minutes, then stop
    # with a message rather than start a second. The kit never closes a Blender itself.
    for waited in range(21):
        if not blender_running():
            break
        if waited == 20:
            fail('a Blender is already running; only one at a time. Close it and run again')
        log('  a Blender is already running; waiting 30 s for it to close')
        time.sleep(30)
    os.makedirs(WORK, exist_ok=True)
    jobfile = os.path.join(WORK, 'jobs_now.json')
    json.dump(jobs, open(jobfile, 'w', encoding='utf-8'), indent=1)
    blog = os.path.join(LOGS, 'export.log')
    log(f'export: {len(jobs)} jobs -> Blender (log {blog})')
    # kmdl.py inside Blender reads the add-on's module name from KOTOR_ADDON.
    env = dict(os.environ, KOTOR_ADDON=C.ADDON)
    r = subprocess.run([BLENDER, '-b', '-P', os.path.join(HERE, 'sfm_export.py'), '--', jobfile, blog],
                       capture_output=True, text=True, encoding='utf-8', errors='replace', env=env)
    for line in r.stdout.splitlines():
        if re.match(r'^\d\d:\d\d:\d\d (OK|FAILED|export done)', line):
            log('  ' + line[9:][:400])
    if r.returncode != 0:
        log(r.stderr[-2000:])
        fail(f'Blender exited {r.returncode}')


# ---------------------------------------------------------------- textures

def matdir(j):
    return j.get('matdir') or f'models/kotor/{GAME_TAG.get(j["game"], "custom")}/tex'


def tex_paths(folder, name):
    rel = f'{folder}/{name}'
    return (os.path.join(MOD, 'materialsrc', *rel.split('/')) + '.tga',
            os.path.join(MOD, 'materials', *rel.split('/')) + '.vtf',
            os.path.join(MOD, 'materials', *rel.split('/')) + '.vmt', rel)


def find_tpc(game, name):
    folder = os.path.join(ROOT, game, 'textures', 'tpc')
    p = os.path.join(folder, name + '.tpc')
    return p if os.path.exists(p) else None


def load_texture(game, name, images):
    """(image, txi) for a material name, looked up in order: the game's own TPC, then an
    image a custom .blend points at. (Kit: the private recolour folders are not looked in.)"""
    # KOTOR lightmaps (the baked room light) were extracted as TGAs to <game>\lightmaps.
    lmp = os.path.join(ROOT, game, 'lightmaps', name + '.tga')
    if game in GAME_TAG and os.path.exists(lmp):
        return ktex.Image.open(lmp).convert('RGBA'), 'kotorlightmap 1'
    tpc = find_tpc(game, name) if game in GAME_TAG else None
    if tpc:
        img, txi, _ = ktex.read_tpc(tpc)
        return img, txi
    for cand in [images.get(name) or '']:
        if cand and os.path.exists(cand):
            # A .txi beside the picture (same name) carries texture flags, as KOTOR's do.
            side = os.path.splitext(cand)[0] + '.txi'
            txi = open(side, encoding='ascii').read() if os.path.exists(side) else ''
            return ktex.Image.open(cand).convert('RGBA'), txi
    return None, ''


NL = chr(10)


def vmt_for(rel, txi, alpha):
    """Source material from the KOTOR texture's TXI and alpha channel.
    - blending additive (saber blades, glows): unlit, additive, two-sided.
    - blending punchthrough, or a cut-out alpha (hair cards, grilles): alpha test.
    - envmaptexture/bumpyshinytexture/bumpmaptexture: the alpha is the game's mask, not
      transparency, so the surface stays opaque (the reflection itself isn't carried over).
    - other soft alpha: translucent."""
    t = ktex.parse_txi(txi)
    if t.get('kotorlightmap') == 'shade':
        # See-through black: darkens the surface beneath by KOTOR's shadow (light_layers).
        return ('"UnlitGeneric"' + NL + '{' + NL + chr(9) + '"$basetexture" "' + rel + '"' + NL
                + chr(9) + '"$translucent" "1"' + NL + chr(9) + '"$nocull" "1"' + NL + '}' + NL)
    if t.get('kotorlightmap') == 'glow':
        # Added light: KOTOR's bright light round doors, screens and lamps (light_layers).
        return ('"UnlitGeneric"' + NL + '{' + NL + chr(9) + '"$basetexture" "' + rel + '"' + NL
                + chr(9) + '"$additive" "1"' + NL + chr(9) + '"$nocull" "1"' + NL + '}' + NL)
    if 'kotorlightmap' in t:
        # KOTOR's baked light, multiplied over the fullbright surface beneath it (x2, as
        # lightmaps brighten as well as darken); $decal keeps it on top of that surface.
        return ('"Modulate"\n{\n\t"$basetexture" "' + rel + '"\n\t"$mod2x" "1"\n'
                '\t"$decal" "1"\n\t"$nocull" "1"\n}\n')
    blend = t.get('blending', '').lower()
    lines = []
    # Self-illuminated in KOTOR: drawn at full brightness, ignoring the lighting.
    shader = 'UnlitGeneric' if 'kotorselfillum' in t else 'VertexLitGeneric'
    if blend == 'additive':
        shader = 'UnlitGeneric'
        lines += ['"$additive" "1"', '"$nocull" "1"']
    elif 'envmaptexture' in t or 'bumpyshinytexture' in t or 'bumpmaptexture' in t:
        pass   # alpha is a reflection/bump mask (e.g. the Rancor's skin), not transparency
    elif blend == 'punchthrough' or alpha == 'binary':
        lines += ['"$alphatest" "1"', '"$alphatestreference" "0.5"', '"$nocull" "1"']
    elif alpha == 'soft':
        lines += ['"$translucent" "1"']
    # Our own flag for custom props: 'nocull 1' in a texture's .txi draws both sides of
    # its faces. The downloaded spa's inner walls are single-sided, so from the banner's
    # low camera its far wall vanished and the people inside showed through it.
    if t.get('nocull', '0') not in ('0', '') and '"$nocull" "1"' not in lines:
        lines += ['"$nocull" "1"']
    body = '\n'.join(['\t"$basetexture" "' + rel + '"'] + ['\t' + l for l in lines])
    return f'"{shader}"\n{{\n{body}\n}}\n'


def paint_atlas(a):
    """An area's lightmap atlas (layout from sfm_export.pack_lightmaps): each KOTOR
    lightmap pasted at its tile, its edge pixels copied out into the padding so texture
    filtering at tile borders samples the same light rather than a neighbour's."""
    from PIL import Image
    atlas = Image.new('RGB', (a['w'], a['h']), (128, 128, 128))
    pad = a['pad']
    for name, (x, y, w, h) in a['tiles'].items():
        tile = Image.open(os.path.join(a['dir'], name + '.tga')).convert('RGB')
        big = tile.resize((w + 2 * pad, h + 2 * pad), Image.NEAREST)   # rough border fill
        atlas.paste(big, (x - pad, y - pad))
        atlas.paste(tile, (x, y))
    return atlas.convert('RGBA')


SHADE_GAIN, GLOW_GAIN = 2.0, 0.9   # KOTOR multiplies its lightmaps x2; glow strength


def light_layers(atlas):
    """Split KOTOR's lightmap atlas into the two layers SFM can draw on a model:
    'shade' - black, its alpha = how much KOTOR's light (x2) falls short of full, so the
    surface keeps that share of its brightness; 'glow' - the light above full (x2 - 1),
    added in its own colour. Together they approximate surface x lightmap x 2."""
    from PIL import Image
    rgb = atlas.convert('RGB')
    shade = Image.new('RGBA', rgb.size)
    glow = Image.new('RGB', rgb.size)
    sp, gp, src = shade.load(), glow.load(), rgb.load()
    for y in range(rgb.height):
        for x in range(rgb.width):
            r, g, b = src[x, y]
            lum = (0.3 * r + 0.59 * g + 0.11 * b) / 255.0 * SHADE_GAIN
            sp[x, y] = (0, 0, 0, int(255 * max(0.0, 1.0 - min(1.0, lum))))
            gp[x, y] = tuple(int(255 * min(1.0, max(0.0, c / 255.0 * SHADE_GAIN - 1.0) * GLOW_GAIN))
                             for c in (r, g, b))
    return shade, glow.convert('RGBA')


def textures(jobs):
    need, images, atlases, selfillum = {}, {}, {}, {}
    for j in jobs:
        info = load_info(j)
        if not info:
            continue
        images.update(info.get('images') or {})
        if info.get('lightmap_atlas'):
            atlases[info['lightmap_atlas']['name']] = info['lightmap_atlas']
        for t, (lit, total) in (info.get('selfillum') or {}).items():
            u = selfillum.setdefault(t, [0, 0])
            u[0] += lit
            u[1] += total
        for g in info['groups'].values():
            for m in g['materials']:
                need.setdefault((j['game'], matdir(j), m), []).append(j['id'])
    log(f'textures: {len(need)} distinct')
    missing = {}
    for (game, folder, name), users in sorted(need.items()):
        tga, vtf, vmt, rel = tex_paths(folder, name)
        if name.endswith('__ul'):
            # The KOTOR-lighting copy of a surface: the same picture, drawn fullbright,
            # because the lightmap laid over it carries all of its light.
            base = name[:-4]
            _, bvtf, bvmt, brel = tex_paths(folder, base)
            if not os.path.exists(bvtf):
                need.setdefault((game, folder, base), []).extend(users)
                bimg, btxi = load_texture(game, base, images)
                if bimg is None:
                    missing[base] = users
                    continue
                os.makedirs(os.path.dirname(bvtf), exist_ok=True)
                balpha = ktex.alpha_kind(bimg)
                ktex.write_vtf(bimg, bvtf, balpha)
                open(bvmt, 'w', encoding='ascii').write(vmt_for(brel, btxi, balpha))
            if not os.path.exists(vmt):
                os.makedirs(os.path.dirname(vmt), exist_ok=True)
                open(vmt, 'w', encoding='ascii').write(
                    '"UnlitGeneric"\n{\n\t"$basetexture" "' + brel + '"\n}\n')
            continue
        if os.path.exists(vtf) and os.path.exists(vmt):
            continue
        if name in atlases:
            img, txi = light_layers(paint_atlas(atlases[name]))[0], 'kotorlightmap shade'
        elif name.endswith('_glow') and name[:-5] in atlases:
            img, txi = light_layers(paint_atlas(atlases[name[:-5]]))[1], 'kotorlightmap glow'
        else:
            img, txi = load_texture(game, name, images)
        if img is None:
            missing[name] = users
            log(f'  MISSING texture {game}/{name} (used by {", ".join(users[:3])})')
            continue
        info = {'w': img.size[0], 'h': img.size[1]}
        alpha = ktex.alpha_kind(img)
        txi_keys = ktex.parse_txi(txi)
        os.makedirs(os.path.dirname(vtf), exist_ok=True)
        try:
            # Written directly (vtex.exe costs ~8 s a texture); clamp follows the TXI.
            ktex.write_vtf(img, vtf, alpha, clamp=txi_keys.get('clamp', '0') not in ('0', ''))
        except Exception as e:
            log(f'  VTF FAILED for {name}: {e!r}')
            continue
        # A texture KOTOR draws self-lit in most of its uses (wall lights, screens) gets a
        # fullbright material: sfm_export counts the uses (info.json 'selfillum').
        si = selfillum.get(name)
        if si and si[0] * 2 >= si[1]:
            txi = (txi or '') + chr(10) + 'kotorselfillum 1'
        open(vmt, 'w', encoding='ascii').write(vmt_for(rel, txi, alpha))
        log(f'  {game}/{name}: {info["w"]}x{info["h"]} alpha={alpha} txi={txi.replace(chr(13), "").replace(chr(10), "; ")[:80]}')
    json.dump(missing, open(os.path.join(WORK, 'textures_missing.json'), 'w'), indent=1)


# ---------------------------------------------------------------- QC + compile

LOOPING = re.compile(r'(pause|walk|run|loop|lp$|stealth|listen|tlk|talk|dance|sleep|meditate|dead|prone|paralyzed)')


def load_info(j):
    p = os.path.join(j['out'], 'info.json')
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else None


def write_qc(j, info, collision=True, proof_seq=None):
    """proof_seq: build a throwaway copy under kotor/_proof/ whose sequence 0 is this
    animation, so a model viewer plays it on open (used only to prove animations work)."""
    tag = GAME_TAG.get(j['game'], 'custom')
    static = not info['sequences']
    name = f'_proof/{j["id"]}' if proof_seq else j['id']
    q = [f'// Private KOTOR conversion ({j["body"]}{" + " + j["head"] if j.get("head") else ""}). Never upload or share.',
         f'$modelname "kotor/{name}.mdl"',
         f'$cdmaterials "{matdir(j)}/"',
         f'$surfaceprop "{"metal" if j["category"] in ("weapons", "droids", "vehicles", "placeables") else "flesh"}"',
         '$body "body" "ref.smd"']
    skies = []
    for group, g in info['groups'].items():
        if group.startswith('sky_'):
            skies.append(g['smd'])
        elif group.startswith(('light_', 'lmpart_', 'gmpart_')):
            continue   # KOTOR lighting lives in its own companion model (write_light_qc)
        elif group != 'body':
            q.append(f'$bodygroup "{group}"\n{{\n\tstudio "{g["smd"]}"\n\tblank\n}}')
    if skies:
        # One switch for what shows outside the windows: each sky, or none (option 0 keeps
        # the first sky so the area opens looking as the game first shows it).
        q.append('$bodygroup "sky"\n{\n' + ''.join(f'\tstudio "{smd}"\n' for smd in sorted(skies)) + '\tblank\n}')
    if static:
        q.append('$staticprop')
    seqs = list(info['sequences'])
    if proof_seq:
        seqs.sort(key=lambda s: s['name'] != proof_seq)
        s = seqs.pop(0)
        q.append(f'$sequence "{s["name"]}" "{s["smd"]}" fps 30 loop')
    q.append('$sequence "ref" "ref.smd" fps 30')
    for s in seqs:
        loop = ' loop' if LOOPING.search(s['name']) else ''
        q.append(f'$sequence "{s["name"]}" "{s["smd"]}" fps 30{loop}')
    for h in info['hooks']:
        q.append(f'$attachment "{h}" "{h}" 0 0 0 rigid')
        if not static:
            # Keep the hook as a real bone. studiomdl drops bones no vertex is weighted to,
            # and the SFM pilot showed `rhand`/`lhand` missing from Carth's controls, so a
            # weapon couldn't be locked to the exact grip point the game uses. $bonemerge
            # marks the bone as an attach target, which studiomdl always keeps.
            q.append(f'$bonemerge "{h}"')
    if static and collision:
        q.append('$collisionmodel "ref.smd"\n{\n\t$concave\n\t$maxconvexpieces 40\n\t$automass\n}')
    path = os.path.join(j['out'], 'proof.qc' if proof_seq else 'model.qc')
    open(path, 'w', encoding='ascii').write('\n'.join(q) + '\n')
    return path


def write_light_qc(j, info, prefix='lmpart_', suffix='_kotorlight'):
    """The area's KOTOR lighting as its own model, <area>_kotorlight.mdl (the original owner,
    2026-11-20: KOTOR's baked lighting, switchable against the unlit area). It is only
    the game's lightmaps (one atlas material, Modulate x2), lying a hair above the area's
    surfaces; show it for the game's soft glows round doorways, screens and wall lights,
    hide it (its eye in SFM) to light the area yourself. Its pieces are separate $body
    parts because one mesh holds at most ~65k vertices. None if the area has none."""
    parts = sorted((g for g in info['groups'] if g.startswith(prefix)), key=lambda g: int(g.split('_')[1]))
    if not parts:
        return None
    q = [f'// Private KOTOR conversion: {j["body"]} baked lighting. Never upload or share.',
         f'$modelname "kotor/{j["id"]}{suffix}.mdl"',
         f'$cdmaterials "{matdir(j)}/"']
    q += [f'$body "{g}" "{info["groups"][g]["smd"]}"' for g in parts]
    q += ['$staticprop', f'$sequence "idle" "{info["groups"][parts[0]]["smd"]}" fps 30']
    path = os.path.join(j['out'], suffix.strip('_') + '.qc')
    open(path, 'w', encoding='ascii').write(NEWLINE.join(q) + NEWLINE)
    return path


def compile_light(j, info, studiomdl):
    """Compile the area's companion lighting models when it has them: <area>_kotorlight
    (KOTOR's shadows) and <area>_kotorglow (its glows). Returns (ok, errs)."""
    ok, errs = True, []
    for prefix, suffix in (('lmpart_', '_kotorlight'), ('gmpart_', '_kotorglow')):
        qc = write_light_qc(j, info, prefix, suffix)
        if not qc:
            continue
        r = subprocess.run([studiomdl, '-game', MOD, '-nop4', '-nox360', qc], cwd=j['out'],
                           capture_output=True, text=True, errors='replace')
        open(os.path.join(j['out'], 'studiomdl' + suffix + '.log'), 'w', encoding='utf-8').write(r.stdout + r.stderr)
        if r.returncode != 0:
            ok = False
            errs += [suffix + ': ' + l.strip() for l in r.stdout.splitlines() if 'ERROR' in l.upper()][:3]
    return ok, errs


NEWLINE = chr(10)
# (Kit: the private pipeline's hlmv 'proof' screenshots step is not included.)


def compile_one(j):
    """Write the QC and run studiomdl for one job; returns (ok, first errors). A static prop
    whose collision hull fails is retried without one (as in the pilot)."""
    studiomdl = os.path.join(BIN, 'studiomdl.exe')
    info = load_info(j)
    target = os.path.join(MOD, 'models', 'kotor', *j['id'].split('/')) + '.mdl'
    r = None
    for collision in ((True, False) if j.get('collision', True) else (False,)):
        qc = write_qc(j, info, collision)
        start = time.time()
        r = subprocess.run([studiomdl, '-game', MOD, '-nop4', '-nox360', qc], cwd=j['out'],
                           capture_output=True, text=True, errors='replace')
        open(os.path.join(j['out'], 'studiomdl.log'), 'w', encoding='utf-8').write(r.stdout + r.stderr)
        ok = r.returncode == 0 and os.path.exists(target) and os.path.getmtime(target) >= start - 2
        if ok or not (not info['sequences'] and collision):
            break
    errs = [l.strip() for l in r.stdout.splitlines() if 'ERROR' in l.upper()][:3]
    if ok:
        lok, lerrs = compile_light(j, info, studiomdl)
        if not lok:
            errs = ['kotorlight: ' + e for e in lerrs] or ['kotorlight compile failed']
    return ok, errs


def batch(jobs, chunk=40, workers=4):
    """Run the whole job list in chunks: export (one Blender per chunk, so memory never
    piles up), textures, compile (4 studiomdl at once), then delete the chunk's animation
    SMDs (a character's run to ~60 MB; the compiled model keeps them). Resumable: finished
    jobs are recorded in sfm\\batch_state.json and skipped on the next run."""
    from concurrent.futures import ThreadPoolExecutor
    state_path = os.path.join(WORK, 'batch_state.json')
    state = json.load(open(state_path, encoding='utf-8')) if os.path.exists(state_path) else {}
    todo = [j for j in jobs if state.get(j['id'], {}).get('status') not in ('compiled', 'no_geometry')]
    log(f'batch: {len(jobs)} jobs, {len(jobs) - len(todo)} already done, {len(todo)} to do, chunks of {chunk}')
    pause = os.path.join(WORK, 'PAUSE')
    for start in range(0, len(todo), chunk):
        if os.path.exists(pause):
            # Clean pause between chunks (state is saved after every chunk), so other
            # Blender work can run - never two Blenders at once. Delete PAUSE and rerun
            # `batch all` to carry on where it stopped.
            log(f'batch paused before chunk {start // chunk + 1} ({pause} exists)')
            return
        part = todo[start:start + chunk]
        t0 = time.time()
        log(f'-- chunk {start // chunk + 1}/{(len(todo) + chunk - 1) // chunk}: {part[0]["id"]} .. {part[-1]["id"]}')
        try:
            export(part)
        except SystemExit:
            log('  export step reported a failure; continuing with what exported')
        textures(part)
        ready = []
        for j in part:
            info = load_info(j)
            if not info:
                state[j['id']] = {'status': 'export_failed'}
            elif sum(g['triangles'] for g in info['groups'].values()) == 0:
                state[j['id']] = {'status': 'no_geometry', 'problems': info.get('problems', [])}
            else:
                ready.append(j)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(compile_one, ready))
        for j, (ok, errs) in zip(ready, results):
            info = load_info(j)
            state[j['id']] = {'status': 'compiled' if ok else 'compile_failed', 'errors': errs,
                              'problems': info.get('problems', []), 'sequences': len(info.get('sequences', [])),
                              'bones': info.get('bone_count')}
            if ok:
                # Lift this model's own pose and face presets for SFM's kotor_pose /
                # kotor_face scripts while its animation SMDs still exist, then free the
                # space (the compiled .mdl carries the animations from here on).
                if info.get('sequences'):
                    try:
                        sfm_poses.write_model(j['id'])
                    except Exception as e:
                        log(f'  presets FAILED {j["id"]}: {e} (log {sfm_poses.LOG})')
                # Kit: the shared pose/face library is lifted from two models' animations
                # (sfm_poses.write_library, run after the batch), so theirs are kept.
                if j['id'] not in sfm_poses.LIBRARY_SOURCES:
                    shutil.rmtree(os.path.join(j['out'], 'anims'), ignore_errors=True)
            else:
                log(f'  compile FAILED {j["id"]}: {" | ".join(errs)} (see {os.path.join(j["out"], "studiomdl.log")})')
        json.dump(state, open(state_path, 'w', encoding='utf-8'), indent=0)
        done = sum(1 for v in state.values() if v['status'] == 'compiled')
        log(f'  chunk done in {time.time() - t0:.0f}s; compiled so far {done}/{len(jobs)}')
    log('batch finished; failures: ' + str(sum(1 for v in state.values() if v['status'] in ('export_failed', 'compile_failed'))))


def compile_models(jobs):
    studiomdl = os.path.join(BIN, 'studiomdl.exe')
    for j in jobs:
        info = load_info(j)
        if not info:
            log(f'  SKIP {j["id"]}: no export')
            continue
        target = os.path.join(MOD, 'models', 'kotor', *j['id'].split('/')) + '.mdl'
        for collision in ((True, False) if j.get("collision", True) else (False,)):
            qc = write_qc(j, info, collision)
            r = subprocess.run([studiomdl, '-game', MOD, '-nop4', '-nox360', qc], cwd=j['out'],
                               capture_output=True, text=True, errors='replace')
            open(os.path.join(j['out'], 'studiomdl.log'), 'w', encoding='utf-8').write(r.stdout + r.stderr)
            ok = r.returncode == 0 and os.path.exists(target) and os.path.getmtime(target) > time.time() - 600
            if ok or not (not info['sequences'] and collision):
                break
            log(f'  {j["id"]}: compile with collision failed; retrying without')
        errs = [l for l in r.stdout.splitlines() if 'ERROR' in l.upper()][:5]
        log(f'  {"OK" if ok else "FAILED"} {j["id"]} -> {target if ok else ""} {" | ".join(errs)}'
            + ('' if ok else f' (see {os.path.join(j["out"], "studiomdl.log")})'))
        if ok and write_light_qc(j, info):
            lok, lerrs = compile_light(j, info, studiomdl)
            log(f'  {"OK" if lok else "FAILED"} {j["id"]}_kotorlight {" | ".join(lerrs)}'
                + ('' if lok else f' (see {os.path.join(j["out"], "studiomdl_kotorlight.log")})'))


# ---------------------------------------------------------------- manifest

def manifest(jobs):
    """One row per model: name, source model, type (rigged/static), status, problems, era.
    Status comes from the batch state when there is one (compiled / no_geometry /
    export_failed / compile_failed), else from whether the compiled .mdl exists."""
    state_path = os.path.join(WORK, 'batch_state.json')
    state = json.load(open(state_path, encoding='utf-8')) if os.path.exists(state_path) else {}
    rows = []
    for j in jobs:
        info = load_info(j) or {}
        target = os.path.join(MOD, 'models', 'kotor', *j['id'].split('/')) + '.mdl'
        st = state.get(j['id'], {})
        status = st.get('status') or ('compiled' if os.path.exists(target) else 'not_built')
        source = 'custom' if j['id'].startswith('custom/') else GAME_TAG.get(j['game'], j['game'])
        row = {'name': j['name'], 'id': j['id'], 'source': source, 'game_files': j['game'],
               'category': j['category'], 'source_model': j['body'], 'head': j.get('head'),
               'type': 'rigged' if (info.get('sequences') or j.get('kind') == 'rigged') else 'static',
               'bones': info.get('bone_count'), 'sequences': len(info.get('sequences', [])),
               'status': status, 'era': j.get('era', 'now'),
               'problems': info.get('problems', []) + st.get('errors', []),
               'sfm_path': f'models/kotor/{j["id"]}.mdl'}
        for k in ('aliases', 'look', 'head_from', 'tex', 'appearance_row'):
            if j.get(k):
                row[k] = j[k]
        rows.append(row)
    path = os.path.join(WORK, 'manifest.json')
    json.dump(rows, open(path, 'w', encoding='utf-8'), indent=1)
    log(f'manifest: {len(rows)} rows, {sum(r["status"] == "compiled" for r in rows)} compiled -> {path}')


def select_jobs(jobset='all', only=None):
    """The job list, narrowed to ids containing any of the 'only' pieces (run_all's filter)."""
    jobs = JOBSETS[jobset]()
    if only:
        jobs = [j for j in jobs if any(o in j['id'] for o in only)]
    return jobs


def main():
    global STEP
    if len(sys.argv) < 3 or sys.argv[2] not in JOBSETS:
        sys.exit('usage: python -I sfm_build.py <export|textures|compile|batch|manifest|all> all [id filter,...]')
    C.check('work', 'sfm', 'blender')
    step, jobset = sys.argv[1], sys.argv[2]
    only = sys.argv[3].split(',') if len(sys.argv) > 3 else None
    jobs = select_jobs(jobset, only)
    for s in (['export', 'textures', 'compile', 'manifest'] if step == 'all' else [step]):
        STEP = s
        log(f'== {s} ({jobset}, {len(jobs)} jobs)')
        {'export': lambda: export(jobs), 'textures': lambda: textures(jobs),
         'compile': lambda: compile_models(jobs), 'manifest': lambda: manifest(jobs),
         'batch': lambda: batch(jobs)}[s]()


if __name__ == '__main__':
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        import traceback
        fail(traceback.format_exc())
