# sfm_export.py - turn KOTOR models into Source SMD files (reference mesh + one SMD per
# animation) plus an info.json the QC writer reads. Runs INSIDE Blender, but only to
# borrow the io_scene_kotor reader and mathutils; no Blender objects are made, so one
# Blender can work through a long job list without growing.
#
# Usage (ONE Blender at a time - the PC ran out of memory with several):
#   blender -b -P sfm_export.py -- <jobs.json> <log file>
# jobs.json is a list of jobs written by sfm_build.py; see that file for the fields.
#
# What it does, and the rules it follows:
# - Every KOTOR node (dummy, mesh, saber) becomes a Source bone, keeping its name, so the
#   game's own skeleton is what an animator poses in SFM. Skin-mesh nodes, emitters, lights
#   and walkmesh (AABB) nodes carry no bone.
# - Geometry is written only for meshes the game draws: render flag on AND a texture.
#   Untextured meshes are hitboxes/shadow plates, and render-off meshes are the "_g" bone
#   placeholders and shadow shells (traps from the gear/ship/area pipelines).
# - A separate head model is merged onto the body the way the game seats it: the head's
#   bones from its animroot (neck_g) down hang under the body's `headhook`, and replace the
#   body's same-named bones. (Evidence: heads carry their own neck/face bones with rest
#   poses that differ from the body's copies by up to 3.5 cm, and the game animates the
#   head's own bones; reusing the body's would pivot the head in the wrong place.)
# - Animations come from the whole supermodel chain (model -> supermodel -> ...); a nearer
#   model's animation overrides a same-named one further down. Rotation keys are absolute
#   local quaternions (x,y,z,w); position keys are offsets from the bone's rest position,
#   times the model's animscale (both as the io_scene_kotor add-on reads them).
# - Units: KOTOR uses metres, Source uses inches -> x 39.37. Axes: both Z-up; see TURN.
#
# PRIVATE: reads your own extracted game files; output stays on your PC.
# SFM KOTOR Kit: a copy of the private pipeline's exporter, code unchanged (it names no folders;
# everything it needs arrives in the job list sfm_build.py writes).

import json
import math
import os
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kmdl
from mathutils import Matrix, Quaternion, Vector

SCALE = 39.37                                   # metres -> Source units (inches)
# KOTOR models face +Y. studiomdl adds its own default +90 degree turn about Z to every SMD
# (Valve's SMDs face -Y), so we turn 180 degrees to -Y and let studiomdl finish the job;
# the compiled model then faces Source's forward (+X). Proven in hlmv against a player model.
TURN = Matrix.Rotation(math.radians(180), 4, 'Z')
FPS = 30
MAX_LINKS = 3                                   # Source keeps at most 3 bone weights per vertex

LOGFILE = None


def log(msg):
    line = time.strftime('%H:%M:%S ') + msg
    print(line, flush=True)
    if LOGFILE:
        with open(LOGFILE, 'a', encoding='utf-8') as f:
            f.write(line + '\n')


# ---------------------------------------------------------------- reading models

def kind_of(node):
    return type(node).__name__


def local_matrix(node):
    """Bone transform of a node relative to its parent: translation then rotation.
    (Node scale is not a bone property in Source; it's baked into the vertices instead.)"""
    return Matrix.Translation(Vector(node.position)) @ Quaternion(node.orientation).to_matrix().to_4x4()


def node_scale(node):
    """A node's own scale. Lightsaber blades rest at scale 0 until ignited; show them lit."""
    s = getattr(node, 'scale', 1.0) or 1.0
    return 1.0 if abs(s) < 1e-3 else s


def has_geometry(node, problems, allow_blank=False):
    """True for meshes the game actually draws (render on and textured).
    allow_blank: a look that sets a texture also fills meshes whose bitmap the game left
    blank for appearance.2da to supply (some KOTOR II bodies: n_duros, n_smuggler...)."""
    if kind_of(node) in ('AabbNode', 'EmitterNode', 'LightNode'):
        return False
    if not getattr(node, 'verts', None) or not getattr(node, 'facelist', None):
        return False
    if not getattr(node, 'render', 1):
        return False
    bitmap = (getattr(node, 'bitmap', '') or '').strip()
    if not bitmap or bitmap.lower() == 'null':
        return allow_blank
    if bitmap.lower().endswith('shad') or 'shadow' in bitmap.lower():
        # The game's fake shadow blob (e.g. lmg_bikeshad under the swoop bike): a
        # translucent plane that floats under the model in SFM, which lights for real.
        return False
    return True


def supermodel_chain(model, folders, problems):
    """[model, its supermodel, that one's supermodel, ...] - loaded once each."""
    chain, seen, m = [model], {model.name.lower()}, model
    while m.supermodel and m.supermodel.lower() not in ('null', '') and m.supermodel.lower() not in seen:
        path = kmdl.find_model(m.supermodel, folders)
        if not path:
            problems.append(f'supermodel {m.supermodel} not found')
            break
        m = kmdl.load(path)
        seen.add(m.name.lower())
        chain.append(m)
    return chain


def anim_table(chain):
    """name -> Animation, nearer models first (they override)."""
    table = {}
    for m in chain:
        for a in m.animations:
            table.setdefault(a.name.lower(), a)
    return table


def anim_keys(anim):
    """lower node name -> {'position': rows, 'orientation': rows} for one animation."""
    keys = {}
    stack = [anim.root_node] if anim.root_node else []
    while stack:
        n = stack.pop()
        if n.keyframes:
            keys[n.name.lower()] = n.keyframes
        stack.extend(n.children)
    return keys


# ---------------------------------------------------------------- the merged skeleton

class Bone:
    def __init__(self, name, parent, rest, src, animatable):
        self.name = name            # name written to the SMD (game name, made unique)
        self.key = name.lower()     # name used to match animation keys and weights
        self.parent = parent        # index or -1
        self.rest = rest            # local Matrix (metres), relative to parent
        self.src = src              # 'body' or 'head': which animation chain drives it
        self.animatable = animatable
        self.world = None


def build(job, problems):
    folders = job['model_folders']
    body = kmdl.load(kmdl.find_model(job['body'], folders))
    head = None
    if job.get('head'):
        hp = kmdl.find_model(job['head'], folders)
        if hp:
            head = kmdl.load(hp)
        else:
            problems.append(f"head {job['head']} not found")

    bones, by_key = [], {}
    meshes = []          # (node, world matrix incl. scale, src, rigid bone index or None)

    def add_bone(name, parent, rest, src, animatable):
        base, n = name, 1
        while name.lower() in by_key:          # KOTOR names are unique per model, but two
            n += 1                              # merged models could clash: keep both.
            name = f'{base}_{n}'
        b = Bone(name, parent, rest, src, animatable)
        bones.append(b)
        by_key[b.key] = len(bones) - 1
        return len(bones) - 1

    # Head subtree to graft (from its animroot, usually neck_g), and the body names it replaces.
    head_root, replaced = None, set()
    if head:
        want = (head.animroot or 'neck_g').lower()
        for n, _ in kmdl.walk(head.root_node):
            if n.name.lower() == want:
                head_root = n
                break
        if head_root is None:
            problems.append(f'head animroot {want} not found; head skipped')
            head = None
        else:
            replaced = {n.name.lower() for n, _ in kmdl.walk(head_root)}

    body_animroot = (body.animroot or body.root_node.name).lower()
    blank_body, blank_head = bool(job.get('tex')), bool(job.get('headtex'))

    def skip_bone(node):
        """Nodes that aren't bones: skin-mesh holders, emitters, lights, walkmeshes."""
        return kind_of(node) in ('SkinmeshNode', 'EmitterNode', 'LightNode', 'AabbNode') and not node.children

    # Walk the body; nodes whose name the head replaces are dropped with their subtree.
    def walk_body(node, parent_idx, parent_world, under_animroot):
        under = under_animroot or node.name.lower() == body_animroot
        if head and node.name.lower() in replaced:
            return
        world = parent_world @ local_matrix(node)
        idx = parent_idx
        if not skip_bone(node):
            idx = add_bone(node.name, parent_idx, local_matrix(node), 'body', under)
            bones[idx].world = world
        if has_geometry(node, problems, blank_body):
            geo_world = world @ Matrix.Scale(node_scale(node), 4)
            meshes.append((node, geo_world, 'body', None if kind_of(node) == 'SkinmeshNode' else idx))
        for c in node.children:
            walk_body(c, idx, world, under)

    walk_body(body.root_node, -1, Matrix.Identity(4), False)

    if head:
        # Where the game seats the head: the body's headhook (fallback: the replaced
        # node's old parent, e.g. necklwr_g).
        hook = by_key.get('headhook')
        if hook is None:
            hook = by_key.get('necklwr_g', 0)
            problems.append('no headhook on body; head seated on ' + bones[hook].name)
        hook_world = bones[hook].world

        def head_world(target):
            """World matrix of a head node with the head's root placed at the hook."""
            path, n = [], target
            while n is not None:
                path.append(n)
                n = n.parent
            m = Matrix.Identity(4)
            for n in reversed(path):
                m = m @ local_matrix(n)
            return hook_world @ m

        def walk_head(node, parent_idx):
            world = head_world(node)
            rest = bones[parent_idx].world.inverted() @ world
            idx = parent_idx
            if not skip_bone(node):
                idx = add_bone(node.name, parent_idx, rest, 'head', True)
                bones[idx].world = world
            if has_geometry(node, problems, blank_head):
                meshes.append((node, world @ Matrix.Scale(node_scale(node), 4), 'head',
                               None if kind_of(node) == 'SkinmeshNode' else idx))
            for c in node.children:
                walk_head(c, idx)

        walk_head(head_root, hook)
        # The head's skin meshes hang off the head model's root, outside the grafted subtree.
        for n, _ in kmdl.walk(head.root_node):
            if kind_of(n) == 'SkinmeshNode' and has_geometry(n, problems, blank_head):
                meshes.append((n, head_world(n) @ Matrix.Scale(node_scale(n), 4), 'head', None))
            elif has_geometry(n, problems, blank_head) and n.name.lower() not in replaced and kind_of(n) != 'SkinmeshNode':
                # A drawn rigid mesh outside the head subtree would have no bone of its own.
                meshes.append((n, head_world(n) @ Matrix.Scale(node_scale(n), 4), 'head', hook))

    if job.get('head_from'):
        lift_donor_head(job, bones, by_key, meshes, problems)

    return body, head, bones, by_key, meshes


# Bone-name remaps for donor heads: lower node name -> merged bone index (see lift_donor_head).
DONOR_REMAP = {}


def lift_donor_head(job, bones, by_key, meshes, problems):
    """A portrait look's alien head lifted from a full-body model (head_from), as
    render_bust.py builds it for the portraits: the donor model is moved so its neck anchor
    (headhook, else necklwr_g / neck_g / neckupr_g / head_g) sits on this body's headhook
    (plus the look's offset, scaled by its scale), and only the donor meshes whose middle
    stands above the anchor are kept. The donor has no bones of its own here: each of its
    nodes maps to the first node up its parent chain whose name the body's skeleton has
    (neck_g, head_g ...), else to headhook, so the lifted head turns with the body's head.
    The drawn neck tubes and collar seating the portraits add are not rebuilt (noted)."""
    spec = job['head_from']
    path = kmdl.find_model(spec['body'], job['model_folders'])
    if not path:
        problems.append(f"head_from donor {spec['body']} not found")
        return
    donor = kmdl.load(path)
    hook = by_key.get('headhook')
    if hook is None:
        problems.append('no headhook on body; head_from skipped')
        return
    nodes = list(kmdl.walk(donor.root_node))
    worlds = {}

    def world(n):
        if id(n) not in worlds:
            parent = world(n.parent) if n.parent is not None else Matrix.Identity(4)
            worlds[id(n)] = parent @ local_matrix(n)
        return worlds[id(n)]

    anchor = next((n for want in ('headhook', 'necklwr_g', 'neck_g', 'neckupr_g', 'head_g')
                   for n, _ in nodes if n.name.lower() == want), None)
    if anchor is None:
        problems.append(f"head_from donor {spec['body']} has no neck node")
        return
    scale = float(spec.get('scale') or 1.0)
    scaled_anchor = (Matrix.Scale(scale, 4) @ world(anchor)).to_translation()
    shift = bones[hook].world.to_translation() - scaled_anchor + Vector(spec.get('offset') or (0, 0, 0))
    place = Matrix.Translation(shift) @ Matrix.Scale(scale, 4)
    floor = world(anchor).to_translation().z + spec.get('floor', -0.02)
    remap = {}
    for n, _ in nodes:                       # nearest ancestor the body skeleton knows
        m = n
        while m is not None and m.name.lower() not in by_key:
            m = m.parent
        remap[n.name.lower()] = by_key[m.name.lower()] if m is not None else hook
    DONOR_REMAP.clear()
    DONOR_REMAP.update(remap)
    kept = 0
    for n, _ in nodes:
        # A donor whose bitmap the game leaves blank (n_duros...) is drawn when the look
        # gives it a texture, as in the portraits.
        if not has_geometry(n, problems, bool(spec.get('tex'))):
            continue
        w = world(n) @ Matrix.Scale(node_scale(n), 4)
        zs = [(w @ Vector(v)).z for v in n.verts[::5]]
        if not zs or (min(zs) + max(zs)) / 2 < floor:
            continue
        rigid = None if kind_of(n) == 'SkinmeshNode' else remap.get(n.name.lower(), hook)
        meshes.append((n, place @ w, 'donor', rigid))
        kept += 1
    if not kept:
        problems.append(f"head_from {spec['body']}: nothing above the neck")
    problems.append('head_from: neck tube / collar seating from the portraits not rebuilt')


# ---------------------------------------------------------------- writing SMD

def source_matrix(bone_index, bones, local):
    """Convert a local bone matrix (metres, KOTOR axes) to Source: scale the translation,
    and turn the root bone so the model faces +X."""
    loc, rot, _ = local.decompose()
    m = Matrix.Translation(loc * SCALE) @ rot.to_matrix().to_4x4()
    if bones[bone_index].parent < 0:
        m = TURN @ m
    return m


def fmt_bone(i, m):
    loc = m.to_translation()
    eul = m.to_3x3().to_euler('XYZ')
    return f'{i} {loc.x:.6f} {loc.y:.6f} {loc.z:.6f} {eul.x:.6f} {eul.y:.6f} {eul.z:.6f}\n'


def nodes_block(bones):
    out = ['nodes\n']
    for i, b in enumerate(bones):
        out.append(f'{i} "{b.name}" {b.parent}\n')
    out.append('end\n')
    return out


def weight_bone(name, src, by_key, fallback):
    if src == 'donor':                     # lifted alien head: names map up the donor's chain
        return DONOR_REMAP.get(name.lower(), fallback)
    """Find the merged bone for a weight name. Head weights prefer head bones; names the
    head replaced resolve to the head's version; anything unknown falls back."""
    i = by_key.get(name.lower())
    return fallback if i is None else i


def write_reference(path, bones, by_key, meshes, texmap, problems, group_of):
    """Write the reference SMD (bind pose + triangles). Returns materials used per group."""
    groups = {}
    turn3 = TURN.to_3x3()
    for node, world, src, rigid in meshes:
        tex = (getattr(node, 'bitmap', '') or '').lower()
        if tex == 'null':
            tex = ''
        tex = texmap.get(src, {}).get(tex, tex)   # a look's texture overrides, per body/head
        group = group_of(node, tex)
        lines = groups.setdefault(group, [])
        nrm_world = world.to_3x3().inverted_safe().transposed()
        verts = node.verts
        normals = getattr(node, 'normals', []) or []
        uvs = node.uv1 or []
        weights = getattr(node, 'weights', None) or []
        fallback = rigid if rigid is not None else 0
        for face in node.facelist.vertices:
            if len(face) != 3 or max(face) >= len(verts):
                continue
            a, b, c = (Vector(verts[i]) for i in face)
            face_n = (b - a).cross(c - a)
            face_n = face_n.normalized() if face_n.length > 0 else Vector((0, 0, 1))
            lines.append(f'{tex}\n')
            for vi in face:
                p = turn3 @ ((world @ Vector(verts[vi])) * SCALE)
                n = Vector(normals[vi]) if vi < len(normals) else face_n
                n = (turn3 @ (nrm_world @ n)).normalized() if n.length > 0 else Vector((0, 0, 1))
                u, v = (uvs[vi][0], uvs[vi][1]) if vi < len(uvs) else (0.0, 0.0)
                if rigid is not None or not weights or vi >= len(weights):
                    links = [(fallback, 1.0)]
                else:
                    links = [(weight_bone(bn, src, by_key, fallback), w) for bn, w in weights[vi] if w > 0]
                    links.sort(key=lambda x: -x[1])
                    links = links[:MAX_LINKS] or [(fallback, 1.0)]
                    total = sum(w for _, w in links) or 1.0
                    links = [(bi, w / total) for bi, w in links]
                parent = links[0][0]
                link_txt = ' '.join(f'{bi} {w:.6f}' for bi, w in links)
                lines.append(f'{parent} {p.x:.6f} {p.y:.6f} {p.z:.6f} {n.x:.6f} {n.y:.6f} {n.z:.6f} '
                             f'{u:.6f} {v:.6f} {len(links)} {link_txt}\n')
    written = {}
    for group, lines in groups.items():
        out = ['version 1\n'] + nodes_block(bones) + ['skeleton\n', 'time 0\n']
        for i, b in enumerate(bones):
            out.append(fmt_bone(i, source_matrix(i, bones, b.rest)))
        out += ['end\n', 'triangles\n'] + lines + ['end\n']
        gpath = path if group == 'body' else path.replace('.smd', f'_{group}.smd')
        with open(gpath, 'w', encoding='ascii', errors='replace') as f:
            f.writelines(out)
        written[group] = {'smd': os.path.basename(gpath),
                          'materials': sorted({l.strip() for l in lines[::4]}),
                          'triangles': len(lines) // 4}
    return written


def sample(rows, t, width):
    """Value of a KOTOR controller at time t (linear between keys; bezier rows use the
    key value and ignore the tangents)."""
    if not rows:
        return None
    if t <= rows[0][0]:
        return rows[0][1:1 + width]
    for k in range(1, len(rows)):
        if t <= rows[k][0]:
            t0, t1 = rows[k - 1][0], rows[k][0]
            f = 0.0 if t1 <= t0 else (t - t0) / (t1 - t0)
            return [rows[k - 1][1 + j] * (1 - f) + rows[k][1 + j] * f for j in range(width)] if width == 3 \
                else ('slerp', rows[k - 1][1:5], rows[k][1:5], f)
    return rows[-1][1:1 + width]


def quat_at(rows, t):
    v = sample(rows, t, 4)
    if v is None:
        return None
    if isinstance(v, tuple):
        _, a, b, f = v
        qa = Quaternion((a[3], a[0], a[1], a[2])).normalized()
        qb = Quaternion((b[3], b[0], b[1], b[2])).normalized()
        return qa.slerp(qb, f)
    return Quaternion((v[3], v[0], v[1], v[2])).normalized()


def write_animation(path, bones, tables, animscales, name):
    """Sample one animation at 30 fps for every bone, from the chain that drives it."""
    anims = {src: tables[src].get(name) for src in tables}
    keysets = {src: (anim_keys(a) if a else {}) for src, a in anims.items()}
    length = max(a.length for a in anims.values() if a)
    frames = max(1, int(round(length * FPS)) + 1)
    out = ['version 1\n'] + nodes_block(bones) + ['skeleton\n']
    for fr in range(frames):
        t = min(fr / FPS, length)
        out.append(f'time {fr}\n')
        for i, b in enumerate(bones):
            loc, rot, _ = b.rest.decompose()
            keys = keysets.get(b.src, {}).get(b.key) if b.animatable else None
            if keys:
                if 'orientation' in keys:
                    q = quat_at(keys['orientation'], t)
                    if q is not None:
                        rot = q
                if 'position' in keys:
                    d = sample(keys['position'], t, 3)
                    if d is not None:
                        loc = loc + Vector(d) * animscales[b.src]
            local = Matrix.Translation(loc) @ rot.to_matrix().to_4x4()
            out.append(fmt_bone(i, source_matrix(i, bones, local)))
    out.append('end\n')
    with open(path, 'w', encoding='ascii') as f:
        f.writelines(out)
    return frames, length


# ---------------------------------------------------------------- one job

def saber_group(model_class):
    """Split geometry into switchable bodygroups:
    - lightsaber blades ('blade'), so a saber can be shown lit or unlit;
    - area window skies and star fields ('sky_<texture>'): the Ebon Hawk alone stacks one
      sky plane per planet and the game shows the current stop's; the QC turns them into
      one 'sky' bodygroup with an option per sky plus 'none'."""
    def group_of(node, tex):
        if getattr(node, '_group', None):          # an area's lighting layer (see Layer)
            return node._group
        if model_class == 'LIGHTSABER' and (kind_of(node) == 'LightsaberNode' or tex.startswith('w_lsabre')):
            return 'blade'
        if model_class == 'STATIC' and ('sky' in tex or 'stars' in tex):
            return 'sky_' + tex
        return 'body'
    return group_of


def look_textures(job, meshes):
    """Texture swaps for a portrait look, as render_bust.py applies them:
    'swap' {old: new} on everything; 'tex' replaces the body's main texture (tex_of, else
    the bitmap most body meshes use) and fills blank bitmaps; 'headtex' replaces every
    texture on the head."""
    swap = {k.lower(): v.lower() for k, v in (job.get('swap') or {}).items()}
    maps = {'body': dict(swap), 'head': dict(swap), 'room': {}, 'blend': {}, 'donor': {}}
    hf = job.get('head_from') or {}
    if hf.get('tex'):
        counts = {}
        for node, _, src, _ in meshes:
            b = (getattr(node, 'bitmap', '') or '').lower()
            if src == 'donor' and b not in ('', 'null'):
                counts[b] = counts.get(b, 0) + 1
        target = (hf.get('tex_of') or (max(counts, key=counts.get) if counts else '')).lower()
        maps['donor'].update({target: hf['tex'].lower(), '': hf['tex'].lower()})
    if job.get('tex'):
        counts = {}
        for node, _, src, _ in meshes:
            b = (getattr(node, 'bitmap', '') or '').lower()
            if src == 'body' and b not in ('', 'null'):
                counts[b] = counts.get(b, 0) + 1
        target = (job.get('tex_of') or (max(counts, key=counts.get) if counts else '')).lower()
        maps['body'].update({target: job['tex'].lower(), '': job['tex'].lower()})
    if job.get('headtex'):
        for node, _, src, _ in meshes:
            if src == 'head':
                maps['head'][(getattr(node, 'bitmap', '') or '').lower()] = job['headtex'].lower()
    return maps


# ---------------------------------------------------------------- areas and custom .blend files

class Flat:
    """A mesh in the shape write_reference expects, for geometry that doesn't come from a
    KOTOR node (custom .blend files)."""
    def __init__(self, bitmap, verts, normals, uv1, faces):
        self.bitmap, self.verts, self.normals, self.uv1 = bitmap, verts, normals, uv1
        self.facelist = type('F', (), {'vertices': faces})()
        self.weights = None


class Layer:
    """One room mesh drawn again as a layer of the area's 'lighting' bodygroup (the original owner,
    2026-11-20: bring KOTOR's baked lighting in, switchable against the unlit area):
    the same triangles with another material and UV set, filed under `group`. `lift`
    nudges the layer off the surface (metres, along the normals) so a lightmap overlay
    never fights the surface under it for depth."""
    def __init__(self, node, group, bitmap, uv, lift=0.0):
        self._group, self.bitmap, self.uv1 = group, bitmap, uv
        self.normals = getattr(node, 'normals', []) or []
        self.facelist, self.weights = node.facelist, None
        if lift and self.normals:
            self.verts = [tuple(v[i] + n[i] * lift for i in range(3)) for v, n in zip(node.verts, self.normals)]
        else:
            self.verts = node.verts


def lighting_layers(n):
    """KOTOR lightmapped rooms carry a second picture (bitmap2, the baked light: soft
    glows round doorways, screens and wall lights) on a second UV set (uv2). Returns the
    mesh itself (drawn as always) plus a 'light_kotor' layer: the lightmap on uv2,
    multiplied over the surface (Modulate x2). The QC makes that layer a switch, KOTOR
    lighting on or off. None when the mesh has no lightmap (self-lit strips, screens and
    skies stay as they are).
    First try (2026-11-20) also drew fullbright copies of every surface; studiomdl allows
    32 materials per model and the copies doubled them, so the layer is overlay-only."""
    lm = (getattr(n, 'bitmap2', '') or '').lower()
    uv2 = getattr(n, 'uv2', None)
    tex = (getattr(n, 'bitmap', '') or '').lower()
    if not lm or lm == 'null' or not uv2 or not tex or tex == 'null':
        return None
    return [n, Layer(n, 'light_kotor', lm, uv2, lift=0.003)]


LIGHT_PART_TRIS = 18000   # per piece of the lighting model: under Source's ~65k vertices a mesh


def split_light_parts(meshes):
    """Spread the 'light_kotor' layers over pieces 'lmpart_0', 'lmpart_1'... of at most
    LIGHT_PART_TRIS triangles. They become the companion lighting model's $body parts:
    one 70k-triangle piece crashed studiomdl (the Ebon Hawk, 2026-11-20)."""
    part, count = 0, 0
    for n, _, _, _ in meshes:
        if isinstance(n, Layer) and n._group == 'light_kotor':
            tris = len(n.facelist.vertices)
            if count and count + tris > LIGHT_PART_TRIS:
                part, count = part + 1, 0
            # Glow layers go to their own model (gmpart_*): shade and glow together in one
            # model (140k triangles) crashed studiomdl; each alone (70k) compiles.
            n._group = f'{"gmpart" if n.bitmap.endswith("_glow") else "lmpart"}_{part}'
            count += tris



def tga_size(path):
    """Width and height from a TGA header (Blender's Python has no Pillow)."""
    with open(path, 'rb') as f:
        h = f.read(18)
    return int.from_bytes(h[12:14], 'little'), int.from_bytes(h[14:16], 'little')


ATLAS_PAD = 2   # pixels of edge-copied border round each lightmap, so filtering doesn't bleed


def pack_lightmaps(job, meshes, problems):
    """Pack every lightmap the area's 'light_kotor' layers use into one atlas and remap
    their UVs into it. Why: Source allows 32 materials per model piece, and the Ebon Hawk
    alone has 97 small lightmaps (2-128 px each), so one atlas material replaces them all.
    The layout (pixels, top-left origin) goes to info.json for the texture step to paint."""
    lm_dir = os.path.join(os.path.dirname(job['model_folders'][0]), 'lightmaps')
    layers = [n for n, _, _, _ in meshes if isinstance(n, Layer) and n._group == 'light_kotor']   # before split
    sizes = {}
    for n in layers:
        if n.bitmap not in sizes:
            path = os.path.join(lm_dir, n.bitmap + '.tga')
            sizes[n.bitmap] = tga_size(path) if os.path.exists(path) else None
            if sizes[n.bitmap] is None:
                problems.append(f'lightmap {n.bitmap} not found')
    found = {k: v for k, v in sizes.items() if v}
    if not found:
        return
    W = 256
    while True:                                   # shelf-pack, tallest first; grow until it fits
        tiles, x, y, shelf = {}, 0, 0, 0
        for name, (w, h) in sorted(found.items(), key=lambda kv: (-kv[1][1], kv[0])):
            pw, ph = w + 2 * ATLAS_PAD, h + 2 * ATLAS_PAD
            if x + pw > W:
                x, y, shelf = 0, y + shelf, 0
            tiles[name] = [x + ATLAS_PAD, y + ATLAS_PAD, w, h]
            x, shelf = x + pw, max(shelf, ph)
        H = 1
        while H < y + shelf:
            H *= 2
        if H <= W:
            break
        W *= 2
    atlas = (job['body'] + '_lmatlas').lower()
    for n in layers:
        t = tiles.get(n.bitmap)
        if not t:
            continue
        tx, ty, w, h = t
        # u across from the tile's left; v up from the tile's bottom (image rows run down).
        n.uv1 = [(( tx + u * w) / W, 1.0 - (ty + (1.0 - v) * h) / H) for u, v in n.uv1]
        n.bitmap = atlas
    # SFM's multiply shader (Modulate) draws black on models (tested 2026-11-20), so the
    # light is two ordinary layers instead: the atlas itself becomes a see-through black
    # 'shade' layer (darkens where KOTOR's light is dim) and a copy, '<atlas>_glow', adds
    # light where KOTOR's light runs bright (the soft halos round doors, screens, lamps).
    glow = []
    for item in meshes:
        n = item[0]
        if isinstance(n, Layer) and n._group == 'light_kotor' and n.bitmap == atlas:
            g = Layer.__new__(Layer)
            g.__dict__.update(n.__dict__)
            g.bitmap = atlas + '_glow'
            glow.append((g,) + tuple(item[1:]))
    meshes.extend(glow)
    job['_lmatlas'] = {'name': atlas, 'dir': lm_dir, 'w': W, 'h': H, 'pad': ATLAS_PAD, 'tiles': tiles}


def build_area(job, problems):
    """One static prop per area: every room from the .lyt, at its layout position, with
    the game's hidden meshes stripped (walkmesh/AABB, emitters, untextured boxes, shadow
    blobs - see has_geometry). The whole area is moved so the middle of its rooms sits at
    SFM's origin and its walkable floor at height 0, so a character dropped at z=0 stands
    on the floor; the offset (metres) is recorded in info.json.

    Why (SFM pilot, 2026-11-19): centring on ALL geometry let the window-sky planes and the
    star sphere, which hang far outside the ship, drag the centre off the rooms, and the
    Ebon Hawk's floor sat 1.8 m up. The floor now comes from the rooms' own walkmeshes
    (median height of their AABB vertices); the centre from the drawn room geometry only."""
    bones = [Bone('area_root', -1, Matrix.Identity(4), 'room', False)]
    meshes, floor_z, lights = [], [], []
    job['_kotor_lights'] = lights
    for room, at in job['rooms']:
        path = kmdl.find_model(room, job['model_folders'])
        if not path:
            problems.append(f'room {room} not found')
            continue
        m = kmdl.load(path)
        place = Matrix.Translation(Vector(at))
        for n, _ in kmdl.walk(m.root_node):
            if kind_of(n) == 'AabbNode' and getattr(n, 'verts', None):
                w = place @ n.from_root
                floor_z += [(w @ Vector(v)).z for v in n.verts]
            if 'Light' in kind_of(n):
                # KOTOR's own light nodes (colour, range, strength): the lights the game
                # shines on characters. Recorded in KOTOR world metres for sfm_maps, which
                # places them in the map (the original owner, 2026-11-20: "use KOTOR's lights").
                w = (place @ n.from_root).translation
                lights.append({'room': room, 'name': n.name, 'pos': [w.x, w.y, w.z],
                               'color': list(getattr(n, 'color', None) or [1, 1, 1]),
                               'radius': float(getattr(n, 'radius', 0) or 0),
                               'multiplier': float(getattr(n, 'multiplier', 1) or 1)})
            if has_geometry(n, problems):
                layers = lighting_layers(n) if job.get('lighting', True) else None
                for item in (layers or [n]):
                    meshes.append((item, place @ n.from_root, 'room', 0))
    if meshes:
        def is_sky(n):
            b = (getattr(n, 'bitmap', '') or '').lower()
            return 'sky' in b or 'stars' in b
        solid = [(n, w) for n, w, _, _ in meshes if not is_sky(n)] or [(n, w) for n, w, _, _ in meshes]
        pts = [(w @ Vector(n.verts[i])) for n, w in solid for i in range(0, len(n.verts), 7)]
        cx = (min(p.x for p in pts) + max(p.x for p in pts)) / 2
        cy = (min(p.y for p in pts) + max(p.y for p in pts)) / 2
        cz = sorted(floor_z)[len(floor_z) // 2] if floor_z else min(p.z for p in pts)
        shift = Matrix.Translation(Vector((-cx, -cy, -cz)))
        meshes = [(n, shift @ w, s, r) for n, w, s, r in meshes]
        job['_offset_m'] = [cx, cy, cz]
        pack_lightmaps(job, meshes, problems)
        split_light_parts(meshes)
    return None, None, bones, {'area_root': 0}, meshes


def build_blend(job, problems):
    """A custom .blend (rebuilt ships etc.) as a static prop: every rendered mesh object,
    modifiers applied, triangulated; material = its image texture's file name, and the
    image paths are recorded so the texture step can convert them. Units are assumed
    to be metres with KOTOR's +Y forward, as the ship pipeline built them."""
    import bpy
    bpy.ops.wm.open_mainfile(filepath=job['blend'], load_ui=False)
    deps = bpy.context.evaluated_depsgraph_get()
    bones = [Bone('root', -1, Matrix.Identity(4), 'blend', False)]
    meshes, images = [], {}
    for ob in bpy.context.scene.objects:
        if ob.type != 'MESH' or ob.hide_render or not ob.visible_get():
            continue
        ev = ob.evaluated_get(deps)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        uv = me.uv_layers.active.data if me.uv_layers.active else None
        by_mat = {}
        for tri in me.loop_triangles:
            by_mat.setdefault(tri.material_index, []).append(tri)
        for mi, tris in by_mat.items():
            mat = ob.material_slots[mi].material if mi < len(ob.material_slots) else None
            img = None
            if mat and mat.use_nodes:
                img = next((nd.image for nd in mat.node_tree.nodes if nd.type == 'TEX_IMAGE' and nd.image), None)
            if img is None:
                problems.append(f'{ob.name}: untextured faces dropped')
                continue
            # Name the material from the resolved file: the .blend stores '//textures\x.png'.
            full = bpy.path.abspath(img.filepath, library=img.library) if img.filepath else ''
            name = os.path.splitext(os.path.basename(full.replace('/', os.sep)) or img.name)[0].lower()
            images[name] = full
            verts, normals, uvs, faces = [], [], [], []
            for tri in tris:
                face = []
                for k in range(3):
                    li = tri.loops[k]
                    verts.append(tuple(me.vertices[tri.vertices[k]].co))
                    normals.append(tuple(me.corner_normals[li].vector) if hasattr(me, 'corner_normals') else tuple(tri.normal))
                    uvs.append(tuple(uv[li].uv) if uv else (0.0, 0.0))
                    face.append(len(verts) - 1)
                faces.append(tuple(face))
            meshes.append((Flat(name, verts, normals, uvs, faces), ob.matrix_world.copy(), 'blend', 0))
        ev.to_mesh_clear()
    job['_images'] = images
    return None, None, bones, {'root': 0}, meshes


def run_job(job):
    problems = []
    out = job['out']
    os.makedirs(os.path.join(out, 'anims'), exist_ok=True)
    if job.get('rooms'):
        body, head, bones, by_key, meshes = build_area(job, problems)
    elif job.get('blend'):
        body, head, bones, by_key, meshes = build_blend(job, problems)
    else:
        body, head, bones, by_key, meshes = build(job, problems)
    if job.get('yaw'):
        # Static props only: turn a model whose file faces backwards (the rebuilt Ebon
        # Hawk's nose points at KOTOR -Y) so every vehicle faces SFM's forward.
        spin = Matrix.Rotation(math.radians(job['yaw']), 4, 'Z')
        meshes = [(n, spin @ w, s, r) for n, w, s, r in meshes]
    model_class = str(body.classification).split('.')[-1].upper() if body else job.get('kind', 'static').upper()
    if not meshes:
        problems.append('no drawn meshes')
    texmap = look_textures(job, meshes)
    # Self-illuminated surfaces (KOTOR's selfillumcolor): wall-light strips, lit panels and
    # screens that the game draws at full brightness whatever the lighting. Counted per
    # texture so the texture step can make those materials fullbright (the original owner,
    # 2026-11-20: the Ebon Hawk's hallway lights round the left door were dark in SFM).
    selfillum = {}
    for n, _, src, _ in meshes:
        if isinstance(n, Layer):
            continue
        tex = (getattr(n, 'bitmap', '') or '').lower()
        if not tex or tex == 'null':
            continue
        si = getattr(n, 'selfillumcolor', None) or (0, 0, 0)
        use = selfillum.setdefault(tex, [0, 0])
        use[1] += 1
        if max(si) >= 0.5:
            use[0] += 1
    groups = write_reference(os.path.join(out, 'ref.smd'), bones, by_key, meshes, texmap, problems,
                             saber_group(model_class))
    seqs = []
    if job.get('animations', True) and body is not None:
        folders = job['model_folders']
        tables = {'body': anim_table(supermodel_chain(body, folders, problems))}
        animscales = {'body': body.animscale or 1.0}
        if head:
            tables['head'] = anim_table(supermodel_chain(head, folders, problems))
            animscales['head'] = head.animscale or 1.0
        for name in sorted(tables['body']):
            safe = ''.join(ch if ch.isalnum() or ch in '_-' else '_' for ch in name)
            frames, length = write_animation(os.path.join(out, 'anims', safe + '.smd'), bones, tables, animscales, name)
            seqs.append({'name': safe, 'smd': f'anims/{safe}.smd', 'frames': frames, 'length': round(length, 3)})
    hooks = [b.name for b in bones if b.key in ('rhand', 'lhand', 'headhook', 'lightsaberhook', 'impact',
                                                   'impact_bolt', 'camerahook', 'freelookhook', 'gogglehook',
                                                   'maskhook', 'handconjure', 'headconjure')]
    info = {
        'id': job['id'], 'body': job['body'], 'head': job.get('head'), 'game': job['game'],
        'classification': model_class, 'supermodel': body.supermodel if body else None,
        'images': job.get('_images', {}), 'offset_m': job.get('_offset_m'),
        'lightmap_atlas': job.get('_lmatlas'),
        'kotor_lights': job.get('_kotor_lights', []),
        'selfillum': {t: u for t, u in selfillum.items() if u[0]},   # texture: [self-lit uses, all uses]
        'bones': [b.name for b in bones], 'bone_count': len(bones),
        'groups': groups, 'sequences': seqs, 'hooks': hooks, 'problems': problems,
    }
    with open(os.path.join(out, 'info.json'), 'w', encoding='utf-8') as f:
        json.dump(info, f, indent=1)
    return info


def main():
    global LOGFILE
    args = sys.argv[sys.argv.index('--') + 1:]
    jobs = json.load(open(args[0], encoding='utf-8'))
    LOGFILE = args[1]
    kmdl.enable_addon()
    failed = 0
    for job in jobs:
        t0 = time.time()
        try:
            info = run_job(job)
            tris = sum(g['triangles'] for g in info['groups'].values())
            log(f"OK {job['id']}: {info['bone_count']} bones, {tris} tris, {len(info['sequences'])} sequences, "
                f"{len(info['problems'])} problems, {time.time() - t0:.1f}s")
        except Exception:
            failed += 1
            log(f"FAILED {job['id']}: {traceback.format_exc()}")
    log(f'export done: {len(jobs) - failed} ok, {failed} failed; log: {LOGFILE}')


if __name__ == '__main__':
    main()
