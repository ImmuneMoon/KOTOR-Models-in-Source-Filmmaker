# sfm_poses.py - builds the pose and face-expression presets that SFM's right-click scripts
# (KOTOR pose / KOTOR face, in kotor_private\scripts\sfm\animset\) apply to a model.
# Run with the system Python:  python -I sfm_poses.py [model id filter]
#
# Why presets from KOTOR's own frames: the converted characters carry KOTOR's animations
# (dance, flirt, tlklaugh, victory, taunt, tlksad, horror...). One frame of one of those
# is a ready-made pose; the face bones in the talk/emote animations are ready-made
# expressions. Lifting them into presets lets you pose any KOTOR character with two
# clicks instead of turning 80 bones by hand (his banner brief, 2026-11-19: "faces show
# emotions; build reusable expression presets... applicable in SFM, documented").
#
# What it writes (all private, inside the private SFM mod folder, never anywhere public):
#   kotor_poses\rest\<model id>.json    each bone's rest (bind) position + rotation, from
#                                       the model's own ref.smd. The SFM scripts need the
#                                       rest to blend expressions and to "Reset".
#   kotor_poses\poses.json              body poses: absolute local rotations per bone
#                                       (face bones left out, so a pose never wipes the
#                                       face), plus position offsets from rest for bones
#                                       the animation moves (pelvis, rootdummy).
#   kotor_poses\faces.json              expressions: per face bone, the change from rest
#                                       (position offset + rotation delta), so they work
#                                       on any KOTOR head at any strength.
#   kotor_poses\own\<model id>.json     {'faces', 'poses'}: the same presets lifted from THAT
#                                       model's own animations (exact for its head and
#                                       skeleton); the SFM scripts prefer these. Written
#                                       for models whose animation SMDs are on disk.
# Units: SMD space, i.e. SFM's (inches), bone-local. Rotations as quaternions (x, y, z, w).
# Logs every step to logs\sfm_poses.log; a failure prints the log path.

#
# SFM KOTOR Kit copy. Changed for the kit: folders come from config.json; the shared
# library's two source models fall back to KOTOR II's copies of Bastila and Carth when
# only KOTOR II is installed; write_library() writes just the shared library (run_all.py
# calls it after the batch, which writes every model's own presets as it goes).

import json
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kitconfig as C

ROOT = C.WORK
BUILD = os.path.join(ROOT, 'sfm', 'build')
SFM_GAME = C.SFM_GAME
OUT = os.path.join(C.MOD, 'scripts', 'sfm', 'kotor_poses')
LOG = os.path.join(C.LOGS, 'sfm_poses.log')

# Face bones of KOTOR's head rig (every K1/K2 humanoid head uses these names). Anything
# starting f_ counts too. talkdummy is left out: it only carries lip-sync, not a look.
FACE = {'eyellid', 'eyerlid', 'eyela', 'eyera', 'teethlower', 'teethupper'}

# Which animation each preset comes from. 'at' is where in the animation to take the frame:
# a fraction 0..1 of its length, or 'peak' = the frame where the face (for expressions) or
# the whole body (for poses) is furthest from rest - the held, most readable moment.
# 'source' names the models whose animations serve the generic library (female, male);
# the cast's own animations also give per-model versions (kotor_poses\own\).
SOURCES = {'female': 'k1/party/004_party_npc_bastila', 'male': 'k1/party/006_party_npc_carth'}
# Kit: KOTOR II has the same two rows (its own Bastila and Carth), used when only KOTOR II
# is installed. sfm_build's batch keeps these models' animation files for write_library().
SOURCE_CHOICES = {'female': ['k1/party/004_party_npc_bastila', 'k2/party/004_party_npc_bastila'],
                  'male': ['k1/party/006_party_npc_carth', 'k2/party/006_party_npc_carth']}
LIBRARY_SOURCES = {m for ids in SOURCE_CHOICES.values() for m in ids}


def library_sources():
    """{kind: model id} for the first source of each kind whose animations are on disk."""
    out = {}
    for kind, ids in SOURCE_CHOICES.items():
        for m in ids:
            if os.path.isdir(os.path.join(BUILD, *m.split('/'), 'anims')):
                out[kind] = m
                break
    return out
FACES = {
    # name        anim        at      strength  keep only these bones (None = all face bones)
    'laugh':     ('tlklaugh', 'peak', 1.0, None),
    'smile':     ('tlklaugh', 'peak', 0.55, None),
    'grin':      ('victory', 'peak', 1.0, None),
    'leer':      ('flirt', 'peak', 1.0, None),
    'smirk':     ('tlklaugh', 'peak', 0.8, ['f_lmc_g', 'f_llm_g', 'f_lbrw_g', 'eyellid']),
    'sneer':     ('taunt', 'peak', 1.0, None),
    'frown':     ('tlksad', 'peak', 1.0, None),
    'worried':   ('tlkplead', 'peak', 1.0, None),
    'shock':     ('horror', 'peak', 1.0, None),
    'talk':      ('tlknorm', 'peak', 1.0, None),
}
POSES = {
    # name         anim        at       note shown in the SFM picker
    'idle':        ('pause1', 0.0, 'standing at ease'),
    'dance':       ('dance', 0.3, 'dancing, arms up'),
    'dance 2':     ('dance1', 0.5, 'dancing, swaying'),
    'flirt':       ('flirt', 'peak', 'leaning in, flirting'),
    'laugh':       ('tlklaugh', 'peak', 'laughing'),
    'victory':     ('victory', 'peak', 'cheering, fist up'),
    'taunt':       ('taunt', 'peak', 'taunting'),
    'sad talk':    ('tlksad', 'peak', 'downcast'),
    'plead':       ('tlkplead', 'peak', 'pleading'),
    'horror':      ('horror', 'peak', 'recoiling'),
    'listen':      ('listen', 0.5, 'listening, arms folded-ish'),
    'persuade':    ('persuade', 'peak', 'persuading gesture'),
    'greeting':    ('greeting', 'peak', 'waving hello'),
    'salute':      ('salute', 'peak', 'saluting'),
    # No KOTOR animation cheers with both arms up; the two-handed overhead strike holds
    # both hands highest above the head at frame 22 of 46 (found by forward kinematics
    # over every frame, 2026-11-19), which reads as dancing with arms in the air.
    'arms up':     ('f3a4', 22 / 45, 'both arms high over the head (cheering, dancing)'),
    'bow':         ('bow', 'peak', 'bowing'),
    'kneel':       ('kneel', 1.0, 'kneeling'),
    'meditate':    ('meditate', 0.5, 'sitting cross-legged'),
    'sit':         ('sitdown', 1.0, 'sitting (as on a chair)'),
    # castoutlp1 is the held loop with the arm fully out; castout1 peaks on the wind-up.
    'point':       ('castoutlp1', 0.5, 'arm thrust forward (use on one arm to point)'),
    'stealth':     ('stealth', 0.5, 'crouched, sneaking'),
    'rifle ready': ('b5a1', 0.0, 'rifle held ready (needs a rifle in the hands)'),
    'pistol ready': ('b6a1', 0.0, 'pistol held ready'),
}


def log(msg):
    line = time.strftime('%H:%M:%S ') + msg
    print(line, flush=True)
    with open(LOG, 'a', encoding='utf-8') as f:
        f.write(line + '\n')


# ---------------------------------------------------------------- maths

def euler_to_quat(rx, ry, rz):
    """SMD euler (radians, XYZ: x applied first, then y, then z) to (x, y, z, w)."""
    cx, sx = math.cos(rx / 2), math.sin(rx / 2)
    cy, sy = math.cos(ry / 2), math.sin(ry / 2)
    cz, sz = math.cos(rz / 2), math.sin(rz / 2)
    # q = qz * qy * qx
    return (sx * cy * cz - cx * sy * sz,
            cx * sy * cz + sx * cy * sz,
            cx * cy * sz - sx * sy * cz,
            cx * cy * cz + sx * sy * sz)


def qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def qinv(q):
    return (-q[0], -q[1], -q[2], q[3])


def qangle(q):
    """Turn angle of a rotation in degrees."""
    return math.degrees(2 * math.acos(min(1.0, abs(q[3]))))


def rnd(v, n=5):
    return [round(x, n) for x in v]


# ---------------------------------------------------------------- SMD reading

def read_smd(path):
    """(bones {id: (name, parent)}, frames [{name: (pos, quat)}]) from an SMD."""
    bones, frames, mode, cur = {}, [], None, None
    for line in open(path, encoding='latin-1'):
        s = line.strip()
        if s in ('nodes', 'skeleton', 'triangles'):
            mode = s
            continue
        if s == 'end':
            mode = None
            continue
        if mode == 'nodes':
            i, rest = s.split(' ', 1)
            name, parent = rest.rsplit(' ', 1)
            bones[int(i)] = (name.strip('"'), int(parent))
        elif mode == 'skeleton':
            if s.startswith('time'):
                cur = {}
                frames.append(cur)
            else:
                p = s.split()
                name = bones[int(p[0])][0]
                cur[name] = (tuple(float(v) for v in p[1:4]), euler_to_quat(*[float(v) for v in p[4:7]]))
        elif mode == 'triangles':
            break
    return bones, frames


def is_face(name):
    n = name.lower()
    return n.startswith('f_') or n in FACE


def distance(frame, rest, face):
    """How far a frame is from rest over the face bones (face=True) or body bones."""
    d = 0.0
    for name, (pos, q) in frame.items():
        if name not in rest or is_face(name) != face:
            continue
        rp, rq = rest[name]
        d += qangle(qmul(qinv(rq), q)) / 10.0 + math.dist(pos, rp)
    return d


def pick(frames, at, rest, face):
    if at == 'peak':
        return max(frames, key=lambda f: distance(f, rest, face))
    return frames[min(len(frames) - 1, int(round(at * (len(frames) - 1))))]


# ---------------------------------------------------------------- presets

def rest_of(model):
    bones, frames = read_smd(os.path.join(BUILD, *model.split('/'), 'ref.smd'))
    roots = [n for n, p in bones.values() if p == -1]
    return frames[0], roots


def expressions(model, rest):
    """Face presets from one model's animations: per bone [pos offset, rotation delta]."""
    out = {}
    for name, (anim, at, strength, keep) in FACES.items():
        path = os.path.join(BUILD, *model.split('/'), 'anims', anim + '.smd')
        if not os.path.exists(path):
            continue                                  # e.g. droids have no talk animations
        _, frames = read_smd(path)
        f = pick(frames, at, rest, True)
        bones = {}
        for b, (pos, q) in f.items():
            if not is_face(b) or b not in rest or (keep and b.lower() not in keep):
                continue
            rp, rq = rest[b]
            dp = [p - r for p, r in zip(pos, rp)]
            dq = qmul(qinv(rq), q)                    # rotation from rest, in the bone's own frame
            if max(abs(v) for v in dp) < 0.005 and qangle(dq) < 0.2:
                continue                              # bone doesn't move in this expression
            bones[b] = [rnd(dp), rnd(dq, 6)]
        out[name] = {'from': f'{anim} ({at})', 'strength': strength, 'bones': bones}
    return out


def body_pose(model, rest, roots, anim, at):
    path = os.path.join(BUILD, *model.split('/'), 'anims', anim + '.smd')
    if not os.path.exists(path):
        return None
    _, frames = read_smd(path)
    f = pick(frames, at, rest, False)
    bones = {}
    for b, (pos, q) in f.items():
        if is_face(b) or b in roots or b not in rest:
            continue                                  # face stays; the model's root is placed by rootTransform
        dp = [p - r for p, r in zip(pos, rest[b][0])]
        entry = {'q': rnd(q, 6)}
        if max(abs(v) for v in dp) > 0.05:            # only bones the animation actually moves
            entry['dp'] = rnd(dp)
        bones[b] = entry
    return bones


def write_model(m):
    """Rest file for one model, plus its own poses and faces when its animation SMDs are
    on disk. sfm_build's batch calls this for each rigged model just before it deletes
    the animations, so every character gets its own presets."""
    os.makedirs(os.path.join(OUT, 'rest'), exist_ok=True)
    rest, roots = rest_of(m)
    path = os.path.join(OUT, 'rest', *m.split('/')) + '.json'
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump({'roots': roots, 'bones': {b: [rnd(p), rnd(q, 6)] for b, (p, q) in rest.items()}},
              open(path, 'w', encoding='utf-8'))
    if os.path.isdir(os.path.join(BUILD, *m.split('/'), 'anims')):
        # The model's own expressions and poses: exact for its head and skeleton (a
        # Wookiee, a droid or T3 doesn't share the human bone set the library uses).
        own = {'faces': expressions(m, rest), 'poses': {}}
        for name, (anim, at, note) in POSES.items():
            b = body_pose(m, rest, roots, anim, at)
            if b:
                own['poses'][name] = {'note': note, 'from': f'{anim} ({at})', 'bones': b}
        opath = os.path.join(OUT, 'own', *m.split('/')) + '.json'
        os.makedirs(os.path.dirname(opath), exist_ok=True)
        json.dump(own, open(opath, 'w', encoding='utf-8'))
        log(f'  {m}: rest + {len(own["faces"])} own expressions + {len(own["poses"])} own poses')


def main():
    only = sys.argv[1] if len(sys.argv) > 1 else ''
    os.makedirs(os.path.join(OUT, 'rest'), exist_ok=True)
    os.makedirs(os.path.join(OUT, 'own'), exist_ok=True)
    # Every built rigged model with a ref.smd gets a rest file (needed by both scripts).
    models = []
    for dirpath, _, files in os.walk(BUILD):
        if 'ref.smd' in files and 'info.json' in files:
            info = json.load(open(os.path.join(dirpath, 'info.json'), encoding='utf-8'))
            if info.get('sequences') and only in info['id']:
                models.append(info['id'])
    log(f'{len(models)} rigged models with a ref.smd (filter "{only}")')
    for m in models:
        write_model(m)
    write_library()


def write_library():
    """The generic library (poses.json / faces.json), from the female and male sources
    (merged; female first). Kit: the sources are whichever of SOURCE_CHOICES were built."""
    os.makedirs(OUT, exist_ok=True)
    sources = library_sources()
    if not sources:
        log('library: no source model (Bastila / Carth) built with its animations; skipped. '
            'Each model still has its own presets.')
        return
    faces, poses = {}, {}
    for kind, m in sources.items():
        rest, roots = rest_of(m)
        for name, e in expressions(m, rest).items():
            faces.setdefault(name, {})[kind] = e
        for name, (anim, at, note) in POSES.items():
            b = body_pose(m, rest, roots, anim, at)
            if b:
                poses.setdefault(name, {'note': note, 'from': f'{anim} ({at})'})[kind] = b
            else:
                log(f'  {m}: no {anim} for pose "{name}"')
    json.dump(faces, open(os.path.join(OUT, 'faces.json'), 'w', encoding='utf-8'), indent=1)
    json.dump(poses, open(os.path.join(OUT, 'poses.json'), 'w', encoding='utf-8'), indent=1)
    log(f'library: {len(faces)} expressions, {len(poses)} poses -> {OUT}')


os.makedirs(os.path.dirname(LOG), exist_ok=True)   # write_model may be called from sfm_build

if __name__ == '__main__':
    try:
        # Kit: '--library' writes only the shared library (run_all.py, after the batch).
        if sys.argv[1:] == ['--library']:
            write_library()
        else:
            main()
    except Exception:
        import traceback
        log('FAILED: ' + traceback.format_exc() + f'; log: {LOG}')
        sys.exit(1)
