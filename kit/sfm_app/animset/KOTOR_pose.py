# KOTOR_pose.py - SFM right-click script (Animation Set Editor: right-click a KOTOR model >
# Rig > KOTOR_pose). Asks which pose and which part of the body, then poses that part
# from KOTOR's own animation frame (see kotor_poses\kotor_poselib.py). Pick "reset to
# rest" to put the part back. Runs in SFM's Python 2.7; logs to <work folder>\logs\kotor_poselib.txt.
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
    poses, src = K.pose_choices(animset)
    names = sorted(poses)
    items = ['reset to rest'] + ['%s  -  %s' % (n, poses[n]['note']) for n in names]
    pick = K.ask_item('KOTOR pose', '%s (%s poses):' % (animset.GetName(), src), items)
    if pick:
        part = K.ask_item('KOTOR pose', 'Which part of the body?', sorted(K.PARTS, key=lambda p: p != 'whole body'))
        if part:
            if pick == 'reset to rest':
                K.reset_part(shot, animset, part)
            else:
                K.apply_pose(shot, animset, pick.split('  -  ')[0], part)
except Exception:
    K.log('KOTOR_pose ERROR: ' + traceback.format_exc())
