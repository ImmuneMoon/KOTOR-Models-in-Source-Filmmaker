# kotor_poselib.py - runs INSIDE Source Filmmaker (Python 2.7). Shared by the right-click
# scripts "KOTOR pose" and "KOTOR face" and by the banner scene builder.
#
# It applies the presets sfm_poses.py lifted from KOTOR's own animations:
#   pose   - a body pose (dance, flirt, sit, point...), whole body or one part (an arm,
#            the legs, the upper body, the head), so poses mix: dance legs + point arm.
#   face   - an expression (laugh, smile, grin, leer, smirk, sneer, frown, worried, shock,
#            talk) at any strength; 0 = rest face, 1 = as KOTOR plays it, >1 = stronger.
#   reset  - the face (or a part of the body) back to the model's rest pose.
# Presets come from the model's own animations when there are some (kotor_poses\own\),
# else from the shared library (poses.json / faces.json; female or male source, picked by
# which skeleton matches the model better).
#
# How a value is set: like SFM's own tools, by keying the control's animation channel at
# the playhead. Applied at one time it is a still pose; applied again at another playhead
# time it adds a key there, so poses and faces animate between the two.
# Everything it does is written to <work folder>\logs\kotor_poselib.txt.
import json
import math
import os
import traceback

DATA = os.path.dirname(os.path.abspath(__file__))
LOGFILE = r"@@LOG_DIR@@\kotor_poselib.txt"

# Bones in each body part, by KOTOR's bone names (lower-case substrings).
ARM = ('collar', 'bicep', 'forearm', 'hand', 'fngr', 'thumb')
PARTS = {
    'whole body': lambda n: True,
    'upper body': lambda n: any(k in n for k in ARM + ('torso', 'breast', 'neck', 'head', 'hturn')),
    'right arm': lambda n: n.startswith('r') and any(k in n for k in ARM),
    'left arm': lambda n: n.startswith('l') and any(k in n for k in ARM),
    'both arms': lambda n: any(k in n for k in ARM),
    'legs': lambda n: any(k in n for k in ('thigh', 'shin', 'foot', 'toe')),
    'head and neck': lambda n: any(k in n for k in ('neck', 'head', 'hturn')),
}
FACE_EXTRA = ('eyellid', 'eyerlid', 'eyela', 'eyera', 'teethlower', 'teethupper')


def log(msg):
    f = open(LOGFILE, 'a')
    f.write(str(msg) + '\n')
    f.close()


def is_face(name):
    n = name.lower()
    return n.startswith('f_') or n in FACE_EXTRA


# ---------------------------------------------------------------- quaternions (x, y, z, w)

def qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def qscale(q, s):
    """The rotation q scaled to s times its angle (s may be over 1 to exaggerate)."""
    x, y, z, w = q
    if w < 0:
        x, y, z, w = -x, -y, -z, -w
    ang = 2 * math.acos(max(-1.0, min(1.0, w)))
    sn = math.sqrt(x * x + y * y + z * z)
    if sn < 1e-9:
        return (0.0, 0.0, 0.0, 1.0)
    h = ang * s / 2
    return (x / sn * math.sin(h), y / sn * math.sin(h), z / sn * math.sin(h), math.cos(h))


def axis_q(axis, deg):
    h = math.radians(deg) / 2.0
    a = {'x': (1, 0, 0), 'y': (0, 1, 0), 'z': (0, 0, 1)}[axis.lower()]
    return (a[0] * math.sin(h), a[1] * math.sin(h), a[2] * math.sin(h), math.cos(h))


# ---------------------------------------------------------------- data

def model_id(animset):
    gm = animset.GetValue('gameModel')
    if gm is None:
        return None
    name = gm.GetValue('modelName').replace('\\', '/').lower()
    if name.startswith('models/'):
        name = name[len('models/'):]
    if name.startswith('kotor/'):
        name = name[len('kotor/'):]
    return name[:-4] if name.endswith('.mdl') else name


def load(rel):
    p = os.path.join(DATA, *rel.split('/'))
    return json.load(open(p)) if os.path.exists(p) else None


def rest_of(animset):
    mid = model_id(animset)
    r = load('rest/%s.json' % mid) if mid else None
    return r['bones'] if r else None


def own_of(animset):
    mid = model_id(animset)
    return load('own/%s.json' % mid) if mid else None


def library_kind(rest):
    """'female' or 'male': whichever library skeleton shares more bone names."""
    best, kind = -1, 'female'
    poses = load('poses.json') or {}
    idle = poses.get('idle', {})
    for k in ('female', 'male'):
        n = len(set(idle.get(k, {})) & set(rest or {}))
        if n > best:
            best, kind = n, k
    return kind


def pose_choices(animset):
    own = own_of(animset)
    if own and own.get('poses'):
        return own['poses'], 'own'
    rest = rest_of(animset)
    kind = library_kind(rest)
    out = {}
    for name, p in (load('poses.json') or {}).items():
        if kind in p:
            out[name] = {'note': p['note'], 'from': p['from'], 'bones': p[kind]}
    return out, 'library ' + kind


def face_choices(animset):
    own = own_of(animset)
    if own and own.get('faces'):
        return own['faces'], 'own'
    kind = library_kind(rest_of(animset))
    out = {}
    for name, f in (load('faces.json') or {}).items():
        if kind in f:
            out[name] = f[kind]
        elif f:
            out[name] = f.values()[0]
    return out, 'library ' + kind


# ---------------------------------------------------------------- setting values

def controls(animset):
    return dict((c.GetName(), c) for c in animset.GetValue('controls'))


def key_time(shot):
    """The playhead in the shot's own time (channels are keyed in shot time)."""
    import sfmApp
    import vs
    try:
        head = vs.DmeTime_t(sfmApp.GetHeadTimeInSeconds())
        return shot.ToChildMediaTime(head, False)
    except Exception:
        return vs.DmeTime_t(0)


def set_key(channel, value, t):
    """Key a channel at the playhead. A key at the same time is replaced, so a still pose
    built at one time stays a single clean key; keys at other times are kept, so poses
    applied at different playhead times animate between them. (Clearing a lone key, as
    the first version did, would have wiped the previous pose of an animation.)"""
    channel.GetValue('log').SetKey(t, value)


def set_bone(ctrl, t, pos=None, rot=None):
    import vs
    if rot is not None:
        q = vs.Quaternion(rot[0], rot[1], rot[2], rot[3])
        ctrl.SetValue('valueOrientation', q)
        set_key(ctrl.GetValue('orientationChannel'), q, t)
    if pos is not None:
        v = vs.Vector(pos[0], pos[1], pos[2])
        ctrl.SetValue('valuePosition', v)
        set_key(ctrl.GetValue('positionChannel'), v, t)


def refresh():
    """Make SFM re-evaluate the channels so the viewport shows the new values."""
    import sfmApp
    try:
        sfmApp.SetHeadTimeInSeconds(sfmApp.GetHeadTimeInSeconds())
    except Exception:
        pass


# ---------------------------------------------------------------- the three actions

def apply_pose(shot, animset, name, part='whole body'):
    poses, src = pose_choices(animset)
    rest = rest_of(animset) or {}
    if name not in poses:
        log('%s: no pose "%s" (%s)' % (animset.GetName(), name, src))
        return 0
    want = PARTS[part]
    ctl, t, n = controls(animset), key_time(shot), 0
    for bone, e in poses[name]['bones'].items():
        c = ctl.get(bone)
        if c is None or not want(bone.lower()):
            continue
        pos = None
        if 'dp' in e and bone in rest:
            pos = [r + d for r, d in zip(rest[bone][0], e['dp'])]
        set_bone(c, t, pos, e['q'])
        n += 1
    refresh()
    log('%s: pose "%s" (%s, %s) on %d bones' % (animset.GetName(), name, part, src, n))
    return n


def apply_face(shot, animset, name, strength=None):
    """name None = rest face. Face bones not in the expression go back to rest, so
    picking a new expression replaces the old one instead of stacking on it."""
    rest = rest_of(animset)
    if rest is None:
        log('%s: no rest file for %s' % (animset.GetName(), model_id(animset)))
        return 0
    faces, src = face_choices(animset)
    e = faces.get(name) if name else None
    s = e['strength'] if (e and strength is None) else (strength if strength is not None else 1.0)
    moves = e['bones'] if e else {}
    ctl, t, n = controls(animset), key_time(shot), 0
    for bone, (rp, rq) in rest.items():
        if not is_face(bone) or bone not in ctl:
            continue
        if bone in moves:
            dp, dq = moves[bone]
            pos = [r + d * s for r, d in zip(rp, dp)]
            rot = qmul(rq, qscale(dq, s))
        else:
            pos, rot = rp, rq
        set_bone(ctl[bone], t, pos, rot)
        n += 1
    refresh()
    log('%s: face "%s" x%.2f (%s) on %d bones' % (animset.GetName(), name or 'rest', s, src, n))
    return n


def reset_part(shot, animset, part):
    rest = rest_of(animset) or {}
    want = PARTS[part]
    ctl, t, n = controls(animset), key_time(shot), 0
    for bone, (rp, rq) in rest.items():
        if bone in ctl and want(bone.lower()) and not is_face(bone):
            set_bone(ctl[bone], t, rp, rq)
            n += 1
    refresh()
    log('%s: %s reset to rest (%d bones)' % (animset.GetName(), part, n))
    return n


def turn_bone(shot, animset, bone, axis, deg):
    """Turn one bone about its own axis by deg degrees, from its current rotation."""
    c = controls(animset).get(bone)
    if c is None:
        log('%s: no control %s' % (animset.GetName(), bone))
        return
    cur = c.GetValue('valueOrientation')
    q = qmul((cur.x, cur.y, cur.z, cur.w), axis_q(axis, deg))
    set_bone(c, key_time(shot), None, q)
    log('%s: %s turned %s deg about %s' % (animset.GetName(), bone, deg, axis))


# ---------------------------------------------------------------- pickers (Qt dialogs)

def ask_item(title, label, items):
    from PySide import QtGui
    item, ok = QtGui.QInputDialog.getItem(None, title, label, items, 0, False)
    return item if ok else None


def ask_number(title, label, value, lo, hi):
    from PySide import QtGui
    v, ok = QtGui.QInputDialog.getDouble(None, title, label, value, lo, hi, 2)
    return v if ok else None


# ---------------------------------------------------------------- control groups

# Single bones couldn't be picked in SFM (2026-11-19): models added by script got no
# control groups, and SFM selects bones through a set's groups (the triangle beside its
# name). These rules sort a KOTOR skeleton's controls into the groups SFM's own rigs use.
GROUPS = [
    ('Body', lambda n: n in ('roottransform', 'rootdummy', 'cutscenedummy') or
        any(k in n for k in ('pelvis', 'torso', 'breast', 'neck', 'hturn', 'head_g', 'body'))),
    ('Face', lambda n: is_face(n) or n in ('talkdummy',)),
    ('Right Arm', lambda n: n.startswith('r') and any(k in n for k in ARM)),
    ('Left Arm', lambda n: n.startswith('l') and any(k in n for k in ARM)),
    ('Right Leg', lambda n: n.startswith('r') and any(k in n for k in ('thigh', 'shin', 'foot', 'toe'))),
    ('Left Leg', lambda n: n.startswith('l') and any(k in n for k in ('thigh', 'shin', 'foot', 'toe'))),
]


def add_control_groups(animset):
    """Give an animation set KOTOR control groups (Body, Face, arms, legs, Other) so its
    bones can be picked one by one in SFM's Animation Set Editor. Safe to run again:
    groups that exist are reused and a control already in a group is skipped."""
    root = animset.GetRootControlGroup()
    if root is None:
        log('%s: no root control group' % animset.GetName())
        return 0
    def group(name):
        if root.HasChildGroup(name, False):
            return root.FindChildByName(name, False)
        return root.CreateControlGroup(name)
    placed = 0
    for c in animset.GetValue('controls'):
        n = c.GetName().lower()
        name = next((g for g, rule in GROUPS if rule(n)), 'Other')
        g = group(name)
        try:
            if g.HasControl(c.GetName()):
                continue
        except Exception:
            pass
        g.AddControl(c)
        placed += 1
    log('%s: %d controls sorted into control groups' % (animset.GetName(), placed))
    return placed
