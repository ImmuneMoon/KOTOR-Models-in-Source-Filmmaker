# sfm_scene.py - runs INSIDE SFM (right-click a model > Rig > KOTOR_scene, which hands it
# the kit's folders). Builds a scene from a plain text file, one action per line, so a
# scene can be rebuilt or tweaked line by line instead of by hand. The file is
# <work folder>\scene.txt; another file can be named (full path) in <work folder>\scene_file.txt.
# (SFM KOTOR Kit copy: only the folder lookups changed; SFM's Python 2.7, so no f-strings.)
#
# Lines (fields separated by |, blank lines and # comments ignored):
#   add    | <set name> | <model path>                 add the model as a new animation set
#   place  | <set> | x y z yaw [pitch roll]            put it there (SFM units, degrees)
#   pose   | <set> | <pose name> | <body part>          KOTOR pose (kotor_poselib)
#   face   | <set> | <expression> | <strength>          KOTOR expression ("rest" = neutral)
#   reset  | <set> | <body part>                        part back to rest
#   turn   | <set> | <bone> | <x|y|z> | <degrees>       turn one bone about its own axis
#   move   | <set> | <bone> | dx dy dz                  shift one bone (its parent's axes)
#   attach | <prop set> | <character set> | <bone>      lock a prop to a bone, no offset
#   body   | <set> | <value>                            bodygroup value (e.g. saber blade)
#   camera | x y z yaw pitch [fov]                      the shot camera (as sfm_camera.py)
#   delete | <set>                                      remove an animation set and its model
#   restore| <set>                                      put a set's model back in the scene, visible
#   inspect| <set>                                      log the set's controls and their values
#   value  | <set> | <control> | <number>               set a plain control (light intensity...)
#   groups | <set> or *                                 give sets KOTOR control groups (bones pickable)
#   console| <command>                                  an SFM console command (e.g. mat_reloadallmaterials
#                                                       after a texture is rebuilt)
# Placement and poses key the channels like SFM's own tools (see kotor_poselib.set_key).
# Everything is logged to <work folder>\logs\sfm_scene.txt; an error logs its traceback and carries on.
import math
import os
import sys
import traceback

# Kit: the right-click KOTOR_scene script (installed by setup_sfm.py with your folders
# filled in) passes these three in; they are not written here so the kit names no drive.
POSES = globals().get('KOTOR_POSES')     # <SFM mod>\scripts\sfm\kotor_poses (kotor_poselib.py)
LOGS = globals().get('KOTOR_LOGS')       # <work folder>\logs
WORKDIR = globals().get('KOTOR_WORK')    # <work folder>
if not (POSES and LOGS and WORKDIR):
    raise RuntimeError('sfm_scene.py must be started from Rig > KOTOR_scene (run setup_sfm.py first)')
if not os.path.isdir(LOGS):
    os.makedirs(LOGS)
out = open(os.path.join(LOGS, 'sfm_scene.txt'), 'w')


def w(s):
    out.write(str(s) + '\n')
    out.flush()


sys.path.insert(0, POSES)
import kotor_poselib as K
reload(K)


def q_ypr(yaw, pitch=0.0, roll=0.0):
    """Source angles (degrees) to a quaternion: yaw about Z, then pitch about Y, roll about X."""
    qz = K.axis_q('z', yaw)
    qy = K.axis_q('y', pitch)
    qx = K.axis_q('x', roll)
    return K.qmul(K.qmul(qz, qy), qx)


def find(shot, name):
    sets = list(shot.GetValue('animationSets'))
    for a in sets:
        if a.GetName().lower() == name.lower():
            return a
    for a in sets:
        if a.GetName().lower().startswith(name.lower()):
            return a
    return None


def add(shot, name, path):
    import sfmUtils
    if find(shot, name) is not None:
        w('add %s: already there' % name)
        return
    a = sfmUtils.CreateModelAnimationSet(name, path)
    w('add %s <- %s: %r' % (name, path, a))


def place(shot, a, vals):
    import vs
    x, y, z, yaw = vals[:4]
    pitch = vals[4] if len(vals) > 4 else 0.0
    roll = vals[5] if len(vals) > 5 else 0.0
    q = q_ypr(yaw, pitch, roll)
    pos, rot = vs.Vector(x, y, z), vs.Quaternion(q[0], q[1], q[2], q[3])
    t = K.key_time(shot)
    for c in a.GetValue('controls'):
        # Models move by 'rootTransform'; lights and cameras made in SFM by 'transform'.
        if c.GetName() in ('rootTransform', 'transform'):
            c.SetValue('valuePosition', pos)
            c.SetValue('valueOrientation', rot)
            K.set_key(c.GetValue('positionChannel'), pos, t)
            K.set_key(c.GetValue('orientationChannel'), rot, t)
    target = a.GetValue('gameModel') or a.GetValue('light') or a.GetValue('camera')
    if target is not None:
        tr = target.GetValue('transform')
        tr.SetValue('position', pos)
        tr.SetValue('orientation', rot)
    w('place %s at %s yaw %s pitch %s roll %s' % (a.GetName(), (x, y, z), yaw, pitch, roll))


def attach(shot, prop, char, bone):
    """Lock prop's rootTransform to char's bone with no offset (KOTOR props sit in the palm
    already) - the same as the right-click kotor_attach_to_hand script, done by name.
    Uses the module-level sfm, which is SFM's injected one (see the main block)."""
    sfm.ClearSelection()
    sfm.UsingAnimationSet(char.GetName())
    sfm.Select(bone)
    sfm.UsingAnimationSet(prop.GetName())
    sfm.Select('rootTransform')
    r = sfm.ParentConstraint(mo=False)
    sfm.ClearSelection()
    w('attach %s -> %s.%s: %r' % (prop.GetName(), char.GetName(), bone, r))


def camera(shot, vals):
    """Put the shot camera at x y z, turned yaw about Z then pitched down by pitch (SFM
    cameras look along their local +X), with an optional field of view."""
    import vs
    cam = shot.GetValue('camera')
    if cam is None:
        cam = vs.CreateElement('DmeCamera', 'camera1', shot.GetFileId())
        shot.scene.AddChild(cam)
        shot.SetValue('camera', cam)
    q = q_ypr(vals[3], vals[4])
    t = cam.GetValue('transform')
    t.SetValue('position', vs.Vector(vals[0], vals[1], vals[2]))
    t.SetValue('orientation', vs.Quaternion(q[0], q[1], q[2], q[3]))
    if len(vals) > 5:
        cam.SetValue('fieldOfView', vals[5])
    w('camera %s at %s' % (cam.GetName(), vals))


def delete(shot, a):
    """Remove an animation set from the shot and hide its model. Elements are matched by
    name: SFM's Python wrappers are new objects each time, so '==' never matched and the
    first version only logged a delete (the old pilot Carth stayed in the banner)."""
    name = a.GetName()
    gm = a.GetValue('gameModel')
    if gm is not None:
        try:
            gm.SetValue('visible', False)    # hidden even if the removal below misses
        except Exception:
            pass
    sets = shot.GetValue('animationSets')
    removed = False
    for i in range(len(sets)):
        if sets[i].GetName() == name:
            sets.remove(i)
            removed = True
            break
    # Only the scene node named after this set: copies of one model share the model's
    # name, so matching that also removed the real Jolee when a test copy was deleted.
    for d in list(shot.scene.GetValue('children')):
        if d.GetName() == name:
            shot.scene.RemoveChild(d)
    w('deleted %s (removed from shot: %s)' % (name, removed))


def where(shot, a):
    """Report everything that decides whether a set's model shows: the model element,
    its visible flags, the scene node holding it, and where its root sits."""
    gm = a.GetValue('gameModel')
    w('where %s: model %r' % (a.GetName(), gm.GetName() if gm is not None else None))
    if gm is None:
        return
    for attr in ('visible', 'modelName', 'skin', 'body'):
        try:
            w('  model.%s = %s' % (attr, gm.GetValue(attr)))
        except Exception:
            pass
    t = gm.GetValue('transform')
    w('  model position %s' % t.GetValue('position'))
    gid = str(gm.GetId())
    for d in shot.scene.GetValue('children'):
        kids = list(d.GetValue('children')) if d.HasAttribute('children') else []
        hit = [k for k in kids if str(k.GetId()) == gid]
        if d.GetName() == a.GetName() or hit:
            vis = d.GetValue('visible') if d.HasAttribute('visible') else '?'
            w('  scene node %s visible=%s holds this model=%s children=%s'
              % (d.GetName(), vis, bool(hit), [k.GetName() for k in kids]))
    for c in a.GetValue('controls'):
        if c.GetName() == 'rootTransform':
            w('  rootTransform position %s' % c.GetValue('valuePosition'))


def restore(shot, a):
    """Put a set's model back into the scene and make it visible: undoes a model being
    detached from the scene (the old delete above took the real Jolee out with his copy)."""
    import vs
    gm = a.GetValue('gameModel')
    if gm is None:
        w('restore %s: no model' % a.GetName())
        return
    gm.SetValue('visible', True)
    names = [d.GetName() for d in shot.scene.GetValue('children')]
    if a.GetName() not in names:
        dag = vs.CreateElement('DmeDag', a.GetName(), shot.GetFileId())
        dag.AddChild(gm)
        shot.scene.AddChild(dag)
        w('restore %s: model put back into the scene' % a.GetName())
    else:
        w('restore %s: already in the scene, made visible' % a.GetName())


def move(shot, a, bone, d):
    import vs
    c = K.controls(a).get(bone)
    if c is None:
        w('move: %s has no %s' % (a.GetName(), bone))
        return
    p = c.GetValue('valuePosition')
    K.set_bone(c, K.key_time(shot), [p.x + d[0], p.y + d[1], p.z + d[2]], None)
    w('move %s.%s by %s' % (a.GetName(), bone, d))


try:
    try:
        sfm  # SFM injects its own sfm into menu scripts; it knows the current shot
    except NameError:
        import sfm
    import sfmApp
    shot = sfm.GetCurrentShot() or sfmApp.GetShotAtCurrentTime()
    w('shot %r' % shot)
    fp = os.path.join(WORKDIR, 'scene_file.txt')
    scene = open(fp).read().strip() if os.path.exists(fp) else os.path.join(WORKDIR, 'scene.txt')
    w('scene %s' % scene)
    for n, line in enumerate(open(scene)):
        f = [p.strip() for p in line.split('|')]
        if not f[0] or f[0].startswith('#'):
            continue
        try:
            cmd = f[0].lower()
            if cmd == 'add':
                add(shot, f[1], f[2])
                continue
            if cmd == 'groups':
                for a in shot.GetValue('animationSets'):
                    if f[1] == '*' or a.GetName().lower() == f[1].lower():
                        if a.GetValue('gameModel') is not None:
                            n = K.add_control_groups(a)
                            w('groups %s: %d controls placed' % (a.GetName(), n))
                continue
            if cmd == 'console':
                import sfmApp
                sfmApp.ExecuteGameCommand(f[1])
                w('console: %s' % f[1])
                continue
            if cmd == 'camera':
                camera(shot, [float(v) for v in f[1].split()])
                continue
            a = find(shot, f[1])
            if a is None:
                w('line %d: no animation set %s' % (n + 1, f[1]))
                continue
            if cmd == 'place':
                place(shot, a, [float(v) for v in f[2].split()])
            elif cmd == 'pose':
                K.apply_pose(shot, a, f[2], f[3] if len(f) > 3 else 'whole body')
            elif cmd == 'face':
                K.apply_face(shot, a, None if f[2] == 'rest' else f[2], float(f[3]) if len(f) > 3 else None)
            elif cmd == 'reset':
                K.reset_part(shot, a, f[2])
            elif cmd == 'turn':
                K.turn_bone(shot, a, f[2], f[3], float(f[4]))
            elif cmd == 'move':
                move(shot, a, f[2], [float(v) for v in f[3].split()])
            elif cmd == 'attach':
                attach(shot, a, find(shot, f[2]), f[3])
            elif cmd == 'inspect':
                for c in a.GetValue('controls'):
                    attrs = []
                    for nm in ('value', 'valuePosition', 'valueOrientation', 'defaultValue'):
                        try:
                            if c.HasAttribute(nm):
                                attrs.append('%s=%s' % (nm, c.GetValue(nm)))
                        except Exception:
                            pass
                    w('  control %s (%s) %s' % (c.GetName(), c.GetTypeString(), ' '.join(attrs)))
                for nm in ('light', 'gameModel', 'camera'):
                    try:
                        el = a.GetValue(nm)
                        if el is not None:
                            w('  %s element %s %s' % (nm, el.GetName(), el.GetTypeString()))
                    except Exception:
                        pass
            elif cmd == 'value':
                c = K.controls(a).get(f[2])
                v = float(f[3])
                c.SetValue('value', v)
                K.set_key(c.GetValue('channel'), v, K.key_time(shot))
                w('value %s.%s = %s' % (a.GetName(), f[2], v))
            elif cmd == 'where':
                where(shot, a)
            elif cmd == 'restore':
                restore(shot, a)
            elif cmd == 'delete':
                delete(shot, a)
            elif cmd == 'body':
                a.GetValue('gameModel').SetValue('body', int(f[2]))
                w('body %s = %s' % (a.GetName(), f[2]))
            else:
                w('line %d: unknown %s' % (n + 1, cmd))
        except Exception:
            w('line %d FAILED: %s\n%s' % (n + 1, line.strip(), traceback.format_exc()))
    K.refresh()
    w('done')
except Exception:
    w('ERROR: ' + traceback.format_exc())
out.close()
