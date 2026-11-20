# sfm_maps.py - turn each converted KOTOR area into its own SFM map (.bsp), so a scene can
# load the place straight from SFM's map list and the camera can go anywhere in it.
# (SFM draws nothing outside a map's space, so an area prop dropped on a stock map is cut
# off wherever it pokes out - seen in the pilot.)
#
# Each map is:
#   - a sealed hollow box just big enough for the area (and its window-sky planes), built
#     from tool textures: black walls for interiors and space, a skybox for outdoor areas;
#   - the area's compiled static prop at the origin (prop_static, lit per vertex by vrad);
#   - light taken from the game's own area settings (area_survey.json): the sun colour for
#     outdoor areas (light_environment), the area's dynamic ambient as a soft fill, and one
#     point light per room at the middle of its walkmesh, 2 m above the floor;
#   - an info_player_start in the first room.
# Compiled with SFM's own vbsp / vvis / vrad into SourceFilmmaker\game\<mod>\maps\
# as kotor_<k1|k2>_<layout>.bsp.
#
# SFM KOTOR Kit copy: unchanged except that the log goes to <work>\logs\maps.log (the
# folders already come from sfm_build, which reads config.json) and the job set is 'all'.
#
# Usage: python -I sfm_maps.py all [id filter,...]
# Logs each step to <work>\logs\maps.log; a failure prints the log path. Maps stay local.

import json
import math
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sfm_build as B

ROOT = B.ROOT
MAPS_SRC = os.path.join(B.WORK, 'mapsrc')
OUT = os.path.join(B.MOD, 'maps')
LOG = os.path.join(B.LOGS, 'maps.log')
UNITS = 39.37                      # metres -> Source units, as the models
LIMIT = 16000                      # Source's world is +-16384 units; keep inside it
SKY_OUTDOOR = 'sky_day01_01'


def log(msg):
    line = time.strftime('%H:%M:%S ') + msg
    print(line, flush=True)
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, 'a', encoding='utf-8') as f:
        f.write(line + '\n')


def smd_bounds(paths):
    """Bounds (Source units) of the triangle vertices in the given SMD files."""
    lo, hi = [1e9] * 3, [-1e9] * 3
    for p in paths:
        tri = False
        with open(p, encoding='ascii', errors='replace') as f:
            for line in f:
                if line.startswith('triangles'):
                    tri = True
                    continue
                if not tri:
                    continue
                parts = line.split()
                if len(parts) > 8:
                    for k in range(3):
                        v = float(parts[1 + k])
                        lo[k] = min(lo[k], v)
                        hi[k] = max(hi[k], v)
    return lo, hi


def to_source(x, y, z, offset):
    """KOTOR world metres -> the area prop's Source units: recentre on the area offset,
    then the exporter's 180 degree turn and studiomdl's +90 (net: (x, y) -> (y, -x))."""
    cx, cy, cz = offset
    return ((y - cy) * UNITS, -(x - cx) * UNITS, (z - cz) * UNITS)


# ---------------------------------------------------------------- VMF writing

class Vmf:
    def __init__(self):
        self.solids, self.entities, self.next_id = [], [], 1

    def nid(self):
        self.next_id += 1
        return self.next_id

    def box(self, lo, hi, material):
        """An axis-aligned brush; planes are written clockwise as seen from outside."""
        x0, y0, z0 = lo
        x1, y1, z1 = hi
        faces = [
            ((x0, y1, z1), (x1, y1, z1), (x1, y0, z1), '[1 0 0 0] 0.25', '[0 -1 0 0] 0.25'),   # top
            ((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), '[1 0 0 0] 0.25', '[0 -1 0 0] 0.25'),   # bottom
            ((x0, y1, z1), (x0, y0, z1), (x0, y0, z0), '[0 1 0 0] 0.25', '[0 0 -1 0] 0.25'),   # -x
            ((x1, y1, z0), (x1, y0, z0), (x1, y0, z1), '[0 1 0 0] 0.25', '[0 0 -1 0] 0.25'),   # +x
            ((x1, y1, z1), (x0, y1, z1), (x0, y1, z0), '[1 0 0 0] 0.25', '[0 0 -1 0] 0.25'),   # +y
            ((x1, y0, z0), (x0, y0, z0), (x0, y0, z1), '[1 0 0 0] 0.25', '[0 0 -1 0] 0.25'),   # -y
        ]
        sides = []
        for a, b, c, u, v in faces:
            plane = ' '.join('(%g %g %g)' % p for p in (a, b, c))
            sides.append('\t\tside\n\t\t{\n\t\t\t"id" "%d"\n\t\t\t"plane" "%s"\n\t\t\t"material" "%s"\n'
                         '\t\t\t"uaxis" "%s"\n\t\t\t"vaxis" "%s"\n\t\t\t"rotation" "0"\n'
                         '\t\t\t"lightmapscale" "64"\n\t\t\t"smoothing_groups" "0"\n\t\t}\n'
                         % (self.nid(), plane, material, u, v))
        self.solids.append('\tsolid\n\t{\n\t\t"id" "%d"\n%s\t}\n' % (self.nid(), ''.join(sides)))

    def hollow(self, lo, hi, material, wall=64):
        """Six boxes sealing the inside of lo..hi (walls stand outside it)."""
        (x0, y0, z0), (x1, y1, z1) = lo, hi
        w = wall
        self.box((x0 - w, y0 - w, z1), (x1 + w, y1 + w, z1 + w), material)       # ceiling
        self.box((x0 - w, y0 - w, z0 - w), (x1 + w, y1 + w, z0), material)       # floor
        self.box((x0 - w, y0, z0), (x0, y1, z1), material)                       # -x wall
        self.box((x1, y0, z0), (x1 + w, y1, z1), material)                       # +x wall
        self.box((x0 - w, y1, z0), (x1 + w, y1 + w, z1), material)               # +y wall
        self.box((x0 - w, y0 - w, z0), (x1 + w, y0, z1), material)               # -y wall

    def entity(self, classname, **kv):
        body = ''.join('\t"%s" "%s"\n' % (k, v) for k, v in kv.items())
        self.entities.append('entity\n{\n\t"id" "%d"\n\t"classname" "%s"\n%s}\n' % (self.nid(), classname, body))

    def write(self, path, skyname):
        world = ('world\n{\n\t"id" "1"\n\t"mapversion" "1"\n\t"classname" "worldspawn"\n'
                 '\t"skyname" "%s"\n\t"maxpropscreenwidth" "-1"\n%s}\n' % (skyname, ''.join(self.solids)))
        head = ('versioninfo\n{\n\t"editorversion" "400"\n\t"editorbuild" "6157"\n\t"mapversion" "1"\n'
                '\t"formatversion" "100"\n\t"prefab" "0"\n}\n')
        with open(path, 'w', encoding='ascii') as f:
            f.write(head + world + ''.join(self.entities))


def rgb(c, scale=255):
    return ' '.join(str(int(max(0, min(1, v)) * scale)) for v in c)


KOTOR_LIGHT_SCALE = 120      # Source brightness per unit of KOTOR's light multiplier
KOTOR_LIGHT_CAP = 450        # keep multiplier-5 engine lights from blowing out
KOTOR_LIGHT_MAX_RADIUS = 60  # metres; wider KOTOR lights are skybox washes, skipped
FILL_BRIGHTNESS = 45         # the dim ambient fill per room when KOTOR's lights are used


def build_vmf(j, info, survey, path):
    """Write the VMF for one area job; returns (skyname, n_lights)."""
    out = j['out']
    groups = [os.path.join(out, g['smd']) for g in info['groups'].values()]
    lo, hi = smd_bounds([p for p in groups if os.path.exists(p)])
    pad = 256
    lo = [max(-LIMIT, v - pad) for v in lo]
    hi = [min(LIMIT, v + pad) for v in hi]
    area = survey.get(j['body'], {})
    sun = area.get('sun_diffuse') or [0, 0, 0]
    outdoor = sum(sun) > 0.05
    vmf = Vmf()
    # Outdoor: a skybox the sun can shine through. Interiors and space: plain black walls.
    vmf.hollow(lo, hi, 'TOOLS/TOOLSSKYBOX' if outdoor else 'TOOLS/TOOLSBLACK')
    vmf.entity('prop_static', origin='0 0 0', angles='0 0 0', model=f'models/kotor/{j["id"]}.mdl',
               solid='0', disableshadows='0', screenspacefade='0', fademindist='-1', fademaxdist='0')
    amb = area.get('dyn_ambient') or area.get('sun_ambient') or [0.3, 0.3, 0.3]
    if outdoor:
        vmf.entity('light_environment', origin='0 0 %d' % int(hi[2] - 128), angles='0 45 0', pitch='-55',
                   _light=rgb(sun) + ' 300', _ambient=rgb(amb) + ' 120', _lightHDR='-1 -1 -1 1',
                   _ambientHDR='-1 -1 -1 1')
    offset = info.get('offset_m') or [0, 0, 0]
    kotor_lights = info.get('kotor_lights') or []
    fill = [max(0.15, min(1.0, c * 1.6)) for c in amb]     # the area's ambient colour, lifted a little
    lights = 0
    first = None
    for room in area.get('rooms', []):
        b = room.get('bounds')
        if not b:
            continue
        (x0, y0, z0), (x1, y1, z1) = b
        x, y, z = to_source((x0 + x1) / 2, (y0 + y1) / 2, z0 + 2.0, offset)
        if first is None:
            first = (x, y, to_source(0, 0, z0, offset)[2] + 4)
        size = max(x1 - x0, y1 - y0) * UNITS
        if kotor_lights:
            # With KOTOR's own lights in the map, the room light is only a dim fill in the
            # area's own ambient colour (the game's overall fill), so the spaces between
            # KOTOR's small lights aren't pitch black.
            vmf.entity('light', origin='%d %d %d' % (x, y, z), _light=rgb(fill) + ' %d' % FILL_BRIGHTNESS,
                       _fifty_percent_distance=str(int(max(192, size * 0.45))),
                       _zero_percent_distance=str(int(max(512, size * 1.4))), _lightHDR='-1 -1 -1 1')
        else:
            # Warm-white room light, tinted toward the area's ambient; falloff sized to the room.
            tint = [0.55 + 0.45 * c for c in amb]
            vmf.entity('light', origin='%d %d %d' % (x, y, z), _light=rgb(tint) + ' 140',
                       _fifty_percent_distance=str(int(max(192, size * 0.45))),
                       _zero_percent_distance=str(int(max(512, size * 1.4))), _lightHDR='-1 -1 -1 1')
        lights += 1
    for kl in kotor_lights:
        # KOTOR's own light nodes (the original owner, 2026-11-20: "use KOTOR's lights"): the game's
        # position, colour, strength (multiplier) and range (radius, metres). Lights wider
        # than KOTOR_LIGHT_MAX_RADIUS are sky/backdrop washes for space views, left out.
        if kl['radius'] <= 0 or kl['radius'] > KOTOR_LIGHT_MAX_RADIUS:
            continue
        x, y, z = to_source(kl['pos'][0], kl['pos'][1], kl['pos'][2], offset)
        bright = int(min(KOTOR_LIGHT_CAP, KOTOR_LIGHT_SCALE * kl['multiplier']))
        rng = kl['radius'] * UNITS
        vmf.entity('light', origin='%d %d %d' % (x, y, z), _light=rgb(kl['color']) + ' %d' % bright,
                   _fifty_percent_distance=str(int(max(24, rng * 0.5))),
                   _zero_percent_distance=str(int(max(64, rng * 1.25))), _lightHDR='-1 -1 -1 1')
        lights += 1
    if first:
        vmf.entity('info_player_start', origin='%d %d %d' % first, angles='0 0 0')
    else:
        vmf.entity('info_player_start', origin='0 0 64', angles='0 0 0')
    sky = SKY_OUTDOOR if outdoor else 'sky_day01_01'
    vmf.write(path, sky)
    return outdoor, lights, lo, hi


def map_name(j):
    tag = B.GAME_TAG.get(j['game'], 'custom')
    return f'kotor_{tag}_{j["body"]}'


def compile_map(vmf):
    """vbsp -> vvis -> vrad with SFM's own tools; vrad lights the area prop per vertex
    (-StaticPropLighting) and lets it cast shadows (-StaticPropPolys)."""
    steps = [('vbsp', []), ('vvis', ['-fast']), ('vrad', ['-StaticPropLighting', '-StaticPropPolys', '-fast'])]
    out = []
    for tool, extra in steps:
        r = subprocess.run([os.path.join(B.BIN, tool + '.exe'), '-game', B.MOD] + extra + [vmf],
                           capture_output=True, text=True, errors='replace')
        out.append(r.stdout[-3000:])
        if r.returncode != 0:
            return False, tool, '\n'.join(out)
    return True, None, '\n'.join(out)


def main(which=None, only=None, resume=False):
    """Build the maps. Kit: run_all.py calls this with resume=True, which skips an area
    whose .bsp is already newer than its compiled model (so a rerun carries on)."""
    if which is None:
        args = [a for a in sys.argv[1:] if a != '--resume']
        resume = '--resume' in sys.argv
        which = args[0] if args else 'all'
        only = args[1].split(',') if len(args) > 1 else None
    jobs = [j for j in B.JOBSETS[which]() if j.get('rooms')]
    if only:
        jobs = [j for j in jobs if any(o in j['id'] for o in only)]
    os.makedirs(MAPS_SRC, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    survey_all = json.load(open(os.path.join(ROOT, 'maps', 'area_survey.json'), encoding='utf-8'))
    log(f'== maps ({which}, {len(jobs)} areas)')
    done = failed = 0
    for j in jobs:
        info = B.load_info(j)
        model = os.path.join(B.MOD, 'models', 'kotor', *j['id'].split('/')) + '.mdl'
        if not info or not os.path.exists(model):
            log(f'  SKIP {j["id"]}: area model not built yet')
            continue
        name = map_name(j)
        done_bsp = os.path.join(OUT, name + '.bsp')
        if resume and os.path.exists(done_bsp) and os.path.getmtime(done_bsp) >= os.path.getmtime(model):
            done += 1
            continue
        vmf = os.path.join(MAPS_SRC, name + '.vmf')
        t0 = time.time()
        outdoor, lights, lo, hi = build_vmf(j, info, survey_all.get(j['game'], {}), vmf)
        ok, tool, text = compile_map(vmf)
        bsp = vmf[:-4] + '.bsp'
        open(vmf[:-4] + '.compile.log', 'w', encoding='utf-8').write(text)
        if ok and os.path.exists(bsp):
            import shutil
            shutil.move(bsp, os.path.join(OUT, name + '.bsp'))   # D: -> E:, so a move, not a rename
            done += 1
            log(f'  OK {name}.bsp ({"outdoor" if outdoor else "interior"}, {lights} room lights, '
                f'{int(hi[0]-lo[0])}x{int(hi[1]-lo[1])}x{int(hi[2]-lo[2])} units, {time.time()-t0:.0f}s)')
        else:
            failed += 1
            log(f'  FAILED {name} at {tool} (see {vmf[:-4]}.compile.log)')
    log(f'maps: {done} built, {failed} failed; log: {LOG}')
    return done, failed


if __name__ == '__main__':
    try:
        main()
    except Exception:
        import traceback
        log('FAILED: ' + traceback.format_exc() + f'; log: {LOG}')
        sys.exit(1)
