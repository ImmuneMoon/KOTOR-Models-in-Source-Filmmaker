# KOTOR_face.py - SFM right-click script (Animation Set Editor: right-click a KOTOR model >
# Rig > KOTOR_face). Asks which expression and how strong (0 = rest face, 1 = as KOTOR
# plays it, up to 2 = exaggerated), then sets the face bones. Picking another expression
# replaces the face rather than stacking. Runs in SFM's Python 2.7; logs to
# <work folder>\logs\kotor_poselib.txt.
import os
import sys
import traceback

# SFM may run menu scripts without __file__, so the library folder is named outright.
sys.path.insert(0, r"@@POSES_DIR@@")
import kotor_poselib as K
reload(K)

try:
    try:
        sfm  # SFM injects its own sfm into menu scripts; it knows the current shot
    except NameError:
        import sfm
    shot = sfm.GetCurrentShot()
    animset = sfm.GetCurrentAnimationSet()
    faces, src = K.face_choices(animset)
    names = ['neutral (rest face)'] + sorted(faces)
    pick = K.ask_item('KOTOR face', '%s (%s expressions):' % (animset.GetName(), src), names)
    if pick:
        if pick.startswith('neutral'):
            K.apply_face(shot, animset, None)
        else:
            s = K.ask_number('KOTOR face', 'Strength (1 = as in the game):', faces[pick]['strength'], 0.0, 2.0)
            if s is not None:
                K.apply_face(shot, animset, pick, s)
except Exception:
    K.log('KOTOR_face ERROR: ' + traceback.format_exc())
