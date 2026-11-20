# KOTOR_scene.py - SFM right-click script (Animation Set Editor: right-click any animation
# set > Rig > KOTOR_scene). Builds or updates a scene from a text file (<work folder>\scene.txt unless
# <work folder>\scene_file.txt names another) by running sfm_scene.py in the kit folder. It lives in the right-click menu
# because only scripts started there get SFM's current shot, which adding models needs
# (from the Scripts menu, sfm.GetCurrentShot() is None and sfm.CreateModel fails).
import traceback
_SCENE = r"@@KIT_DIR@@\sfm_scene.py"
_LOG = r"@@LOG_DIR@@\kotor_scene_menu.txt"
try:
    _g = dict(globals())
    _g['__name__'] = '__kotor_scene__'
    # Kit: the folders sfm_scene.py needs, filled in by setup_sfm.py.
    _g['KOTOR_POSES'] = r"@@POSES_DIR@@"
    _g['KOTOR_LOGS'] = r"@@LOG_DIR@@"
    _g['KOTOR_WORK'] = r"@@WORK_DIR@@"
    execfile(_SCENE, _g)
    open(_LOG, 'w').write('ran %s\n' % _SCENE)
except Exception:
    open(_LOG, 'w').write(traceback.format_exc())
