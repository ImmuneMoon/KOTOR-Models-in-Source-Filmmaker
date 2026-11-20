# run_all.py - the one command that turns your KOTOR install into SFM models and maps.
#
#   python -I run_all.py                     everything (many hours the first time)
#   python -I run_all.py --only m12aa,carth  only jobs whose id contains one of these
#                                            (handy for a quick first try)
#   python -I run_all.py --extract-again     copy the game files out again first
#
# Steps, in order (each script logs to <work>\logs\<step>.log; this one to run_all.log):
#   1. extract.py      copy models, textures, lightmaps, layouts and tables out of the
#                      game(s) and write the area and gear indexes (skipped once done)
#   2. sfm_jobs.py     list every model to make (<work>\sfm\jobs_all.json)
#   3. sfm_build.py batch   in chunks of 40: Blender exports the models (ONE Blender at a
#                      time), textures become VTF/VMT, studiomdl compiles each model and,
#                      for areas, the KOTOR-lighting companion models (_kotorlight /
#                      _kotorglow); each character's own pose and face presets are written
#   4. sfm_poses.py --library   the shared pose / face library (from Bastila and Carth)
#   5. sfm_build.py manifest    <work>\sfm\manifest.json: every model, built or not, with any problems
#   6. sfm_maps.py     one SFM map per area (kotor_k1_<area>.bsp ...) with SFM's vbsp/vvis/vrad
#
# Stopping and carrying on: the batch saves its progress after every chunk
# (<work>\sfm\batch_state.json). To stop cleanly, create an empty file named PAUSE in
# <work>\sfm\ - the batch stops before its next chunk. Delete PAUSE and run this again to
# carry on; finished models are skipped. Closing the window also works, but the chunk in
# progress is then redone.

import json
import os
import subprocess
import sys
import time

KIT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, KIT)
import kitconfig as C

log = C.Log('run_all')


def run(step, script, *args):
    """Run one kit script with this same Python in isolated mode (-I, as every kit script
    is meant to run). Stops run_all with the step's own log path if the script fails."""
    cmd = [sys.executable, '-I', os.path.join(KIT, script)] + [a for a in args if a]
    log(f'-- {step}: {" ".join(cmd[2:])}')
    t0 = time.time()
    r = subprocess.run(cmd, env=dict(os.environ, KOTOR_KIT_CONFIG=C.CONFIG_PATH))
    if r.returncode != 0:
        log.fail(f'{step} stopped (exit {r.returncode}); its own log is in {C.LOGS} '
                 f'({os.path.splitext(script)[0]}.log or the step named above)')
    log(f'   {step} done in {(time.time() - t0) / 60:.1f} min')


def extract_done():
    p = os.path.join(C.WORK, 'extract_done.json')
    if not os.path.exists(p):
        return False
    try:
        return json.load(open(p, encoding='utf-8')).get('games') == C.GAMES
    except Exception:
        return False


def main():
    args = sys.argv[1:]
    only = None
    if '--only' in args:
        i = args.index('--only')
        if i + 1 >= len(args):
            sys.exit('--only needs a list, e.g. --only m12aa,carth')
        only = args[i + 1]
    C.check('games', 'work', 'sfm', 'blender')
    if not os.path.exists(os.path.join(C.MOD, 'gameinfo.txt')):
        log.fail(f'the SFM mod folder isn\'t set up ({C.MOD}): run  python -I setup_sfm.py  first')
    log(f'== run_all (games: {", ".join(C.GAMES)}; only: {only or "everything"})')

    if '--extract-again' in args or not extract_done():
        run('extract', 'extract.py')
    else:
        log('-- extract: already done (use --extract-again to redo it)')
    run('jobs', 'sfm_jobs.py')
    run('batch', 'sfm_build.py', 'batch', 'all', only)
    pause = os.path.join(C.WORK, 'sfm', 'PAUSE')
    if os.path.exists(pause):
        log(f'paused: delete {pause} and run run_all.py again to carry on')
        return
    run('pose library', 'sfm_poses.py', '--library')
    # The manifest always lists every job (not just --only's), so a test run doesn't leave
    # a manifest that forgets models built earlier; unbuilt ones show as not_built.
    run('manifest', 'sfm_build.py', 'manifest', 'all')
    run('maps', 'sfm_maps.py', 'all', only or '', '--resume')
    state = os.path.join(C.WORK, 'sfm', 'batch_state.json')
    if os.path.exists(state):
        st = json.load(open(state, encoding='utf-8'))
        counts = {}
        for v in st.values():
            counts[v['status']] = counts.get(v['status'], 0) + 1
        log('models: ' + ', '.join(f'{k} {v}' for k, v in sorted(counts.items())))
    log(f'all done. Models: {os.path.join(C.MOD, "models", "kotor")}; maps: {os.path.join(C.MOD, "maps")}; '
        f'details: {os.path.join(C.WORK, "sfm", "manifest.json")}')


if __name__ == '__main__':
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        import traceback
        log.fail(traceback.format_exc())
