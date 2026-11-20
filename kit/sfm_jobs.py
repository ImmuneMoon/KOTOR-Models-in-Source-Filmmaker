# sfm_jobs.py - build the full job list (one entry per SFM model to make).
# Writes <work>\sfm\jobs_all.json, read by `sfm_build.py batch all`.
#
# SFM KOTOR Kit copy of the private pipeline's job builder. What changed and why:
#   - paths come from config.json (kitconfig.py), and the game tables are read from the
#     copies extract.py made (<work>\<game>\2da\) instead of from the install;
#   - only the games filled in config.json are used;
#   - the private custom jobs are gone: rebuilt ships, portrait "looks" and anything else
#     built from the owner's own custom files. The kit makes only what your game holds.
# Everything else is the same, so ids and categories match the original:
# - Characters: one MERGED rigged model per appearance.2da row - the row's default outfit
#   (modelb for body+head rows, else modela) with its head from heads.2da seated on
#   headhook, and the row's own body texture when it differs from the model's. Rows that
#   resolve to the same body/head/texture are made once (the others are listed as aliases).
# - Loose bodies (every body model any row lists) and loose heads (every heads.2da head)
#   as their own rigged models, to combine in SFM via headhook.
# - Every other model: creatures, NPC/party models no row uses, weapons, items,
#   placeables, doors, vehicles, effects, GUI bits - named and sorted with
#   gear\manifest.json (extract.py) where it knows the model.
# - Areas: one static prop per .lyt layout; room models no layout uses go in as loose rooms.
#
# Usage: python -I sfm_jobs.py      (logs to <work>\logs\jobs.log; a failure prints the path)

import json
import os
import re
import sys

KIT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, KIT)
import kitconfig as C
import kreaders as kr

ROOT = C.WORK                      # the work folder holds everything copied out of the game
GAMES = C.GAMES                    # only the games configured
TAG = C.GAME_TAG
WORK = os.path.join(ROOT, 'sfm')
log = C.Log('jobs')


def slug(text):
    return re.sub(r'[^a-z0-9]+', '_', (text or '').lower()).strip('_')


def cell(row, col):
    v = (row.get(col) or '').strip()
    return '' if v in ('', '****') else v


def models_in(game):
    folder = os.path.join(ROOT, game, 'models')
    return {f[:-4].lower() for f in os.listdir(folder) if f.lower().endswith('.mdl')}


def textures_in(game):
    folder = os.path.join(ROOT, game, 'textures', 'tpc')
    return {f[:-4].lower() for f in os.listdir(folder) if f.lower().endswith('.tpc')}


def twoda(game, name):
    """A 2DA table extract.py copied out of the game (same bytes the game reads)."""
    return kr.TwoDA(open(os.path.join(ROOT, game, '2da', name + '.2da'), 'rb').read())


def base_job(jid, game, category, name, body, kind, **extra):
    j = {'id': jid, 'game': game, 'category': category, 'name': name, 'body': body.lower(),
         'head': None, 'kind': kind, 'animations': True, 'era': 'now',
         'model_folders': [os.path.join(ROOT, game, 'models')] if game in TAG else [],
         'out': os.path.join(WORK, 'build', *jid.split('/'))}
    j.update(extra)
    return j


def char_category(label, body):
    l = (label or '').lower()
    if 'droid' in l or body.startswith(('c_drd', 'p_hk', 'p_t3', 'n_hk', 'c_hk')):
        return 'droids'
    if body.startswith('c_'):
        return 'creatures'
    if l.startswith('party') or body.startswith('p_'):
        return 'party'
    if 'alien' in l or 'creature' in l:
        return 'aliens'
    return 'characters'


def appearance_jobs(game, models, textures, jobs, used_models):
    app = twoda(game, 'appearance')
    heads = twoda(game, 'heads').cells
    seen = {}
    bodies, head_models = set(), set()
    for i, row in enumerate(app.cells):
        label = cell(row, 'label') or f'row{i}'
        for c in 'abcdefghij':
            m = cell(row, 'model' + c).lower()
            if m in models:
                bodies.add(m)
        mtype = cell(row, 'modeltype').upper()
        letter = 'b' if mtype == 'B' and cell(row, 'modelb').lower() in models else 'a'
        body = cell(row, 'model' + letter).lower()
        if body not in models:
            continue
        head = None
        nh = cell(row, 'normalhead')
        if mtype == 'B' and nh.isdigit() and int(nh) < len(heads):
            h = cell(heads[int(nh)], 'head').lower()
            if h in models:
                head = h
                head_models.add(h)
        # The row's body texture: tex<letter> + "01" is what the game draws by default.
        tex = None
        t = cell(row, 'tex' + letter).lower()
        for cand in (t + '01', t):
            if t and cand in textures:
                tex = cand
                break
        key_ = (body, head, tex)
        if key_ in seen:
            seen[key_]['aliases'].append(label)
            continue
        cat = char_category(label, body)
        jid = f'{TAG[game]}/{cat}/{i:03d}_{slug(label)}'
        j = base_job(jid, game, cat, label, body, 'rigged', head=head, tex=tex, tex_only_if_differs=True,
                     appearance_row=i, aliases=[])
        seen[key_] = j
        jobs.append(j)
        used_models.update({body, head} - {None})
    for h in heads:
        hm = cell(h, 'head').lower()
        if hm in models:
            head_models.add(hm)
    for b in sorted(bodies):
        jobs.append(base_job(f'{TAG[game]}/bodies/{b}', game, 'bodies', b, b, 'rigged', loose=True))
        used_models.add(b)
    for h in sorted(head_models):
        jobs.append(base_job(f'{TAG[game]}/heads/{h}', game, 'heads', h, h, 'rigged', loose=True))
        used_models.add(h)
    log(f'{game}: {sum(1 for j in jobs if j["game"] == game and j.get("appearance_row") is not None)} merged characters, '
        f'{len(bodies)} loose bodies, {len(head_models)} loose heads')


PROP_PREFIX = [('w_', 'weapons'), ('i_', 'items'), ('plc_', 'placeables'), ('dor_', 'doors'),
               ('v_', 'vehicles_effects'), ('fx', 'effects'), ('c_', 'creatures'), ('n_', 'characters'),
               ('p_', 'party'), ('s_', 'supermodels'), ('l_', 'characters'), ('gui', 'gui'),
               ('mainmenu', 'gui'), ('3dgui', 'gui')]
GEAR_CAT = {'weapon': 'weapons', 'item': 'items', 'armour': 'items', 'container': 'placeables',
            'vehicle': 'vehicles', 'other': 'placeables'}


def gear_index():
    g = json.load(open(os.path.join(ROOT, 'gear', 'manifest.json'), encoding='utf-8'))
    rows = [r for v in g.values() if isinstance(v, list) for r in v if isinstance(r, dict)] if isinstance(g, dict) else g
    idx = {}
    for r in rows:
        sm = (r.get('source_model') or '').lower()
        for game in (r.get('game') or []):
            idx[(game, sm)] = r
    return idx


def layouts(game):
    folder = os.path.join(ROOT, game, 'layouts')
    out = {}
    for f in os.listdir(folder):
        if not f.lower().endswith('.lyt'):
            continue
        rooms = []
        lines = open(os.path.join(folder, f), encoding='latin-1').read().splitlines()
        for i, line in enumerate(lines):
            if line.strip().lower().startswith('roomcount'):
                n = int(line.split()[1])
                for r in lines[i + 1:i + 1 + n]:
                    p = r.split()
                    if len(p) >= 4:
                        rooms.append((p[0].lower(), [float(v) for v in p[1:4]]))
                break
        out[f[:-4].lower()] = rooms
    return out


def area_and_prop_jobs(game, models, jobs, used_models, gear):
    survey = json.load(open(os.path.join(ROOT, 'maps', 'area_survey.json'), encoding='utf-8')).get(game, {})
    maps_era = {(m.get('game'), (m.get('source_layout') or '').lower()): m.get('era', 'now')
                for m in json.load(open(os.path.join(ROOT, 'maps', 'manifest.json'), encoding='utf-8'))}
    room_models = set()
    n_areas = 0
    for area, rooms in sorted(layouts(game).items()):
        rooms = [(r, at) for r, at in rooms if r in models]
        if not rooms:
            continue
        room_models.update(r for r, _ in rooms)
        name = (survey.get(area) or {}).get('name') or area
        j = base_job(f'{TAG[game]}/areas/{area}_{slug(name)}', game, 'areas', name, area, 'static',
                     animations=False, rooms=rooms, collision=False, era=maps_era.get((game, area), 'now'))
        jobs.append(j)
        n_areas += 1
    used_models.update(room_models)
    n_props = 0
    for m in sorted(models - used_models):
        cat = next((c for p, c in PROP_PREFIX if m.startswith(p)), None)
        g = gear.get((game, m))
        if g:
            cat = GEAR_CAT.get(g.get('category'), cat or 'placeables')
        if cat is None:
            cat = 'rooms_loose' if re.match(r'^(m\d|m[a-z]{2}_|\d{3})', m) else 'misc'
        rigged = cat in ('creatures', 'characters', 'party', 'droids')
        name = (g or {}).get('name') or m
        jid = f'{TAG[game]}/{cat}/{m}' + (f'_{slug(name)}' if g and g.get('name') else '')
        jobs.append(base_job(jid, game, cat, name, m, 'rigged' if rigged else 'static',
                             era=(g or {}).get('era', 'now'),
                             collision=cat not in ('rooms_loose', 'effects', 'vehicles_effects', 'gui')))
        n_props += 1
    log(f'{game}: {n_areas} areas ({len(room_models)} rooms), {n_props} other models')


def main():
    C.check('games', 'work')
    if not os.path.exists(os.path.join(ROOT, 'gear', 'manifest.json')):
        log.fail('run extract.py first (no gear\\manifest.json in the work folder)')
    os.makedirs(WORK, exist_ok=True)
    jobs = []
    gear = gear_index()
    for game in GAMES:
        models, textures = models_in(game), textures_in(game)
        used = set()
        appearance_jobs(game, models, textures, jobs, used)
        area_and_prop_jobs(game, models, jobs, used, gear)
    # (The private pipeline added its rebuilt ships and portrait looks here; the kit doesn't.)
    ids = [j['id'] for j in jobs]
    dup = {i for i in ids if ids.count(i) > 1}
    for j in jobs:                       # make ids unique without losing either job
        if j['id'] in dup:
            j['id'] += '_' + j['body']
            j['out'] = os.path.join(WORK, 'build', *j['id'].split('/'))
    out = os.path.join(WORK, 'jobs_all.json')
    json.dump(jobs, open(out, 'w', encoding='utf-8'), indent=0)
    cats = {}
    for j in jobs:
        cats[(j['game'], j['category'])] = cats.get((j['game'], j['category']), 0) + 1
    log(f'{len(jobs)} jobs -> {out}')
    for k in sorted(cats):
        log(f'  {k[0]:7s} {k[1]:18s} {cats[k]}')


if __name__ == '__main__':
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        import traceback
        log.fail(traceback.format_exc())
