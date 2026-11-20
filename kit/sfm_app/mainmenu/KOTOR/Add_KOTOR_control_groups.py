# Add_KOTOR_control_groups.py - SFM Scripts menu > KOTOR > Add KOTOR control groups.
# Private KOTOR conversions made from your own game; never upload or share.
# Gives every KOTOR model in the current shot control groups (Body, Face, Right Arm, Left
# Arm, Right Leg, Left Leg, Other), so single bones can be picked in the Animation Set
# Editor: click the triangle beside a model's name, then a group, then a bone. Models
# added by script (kotor_scene) came without groups, which left only whole-model moves.
# Logs to <work folder>\logs\kotor_poselib.txt.
import sys
import traceback
sys.path.insert(0, r"@@POSES_DIR@@")
import kotor_poselib as K
reload(K)
try:
    import sfmApp
    shot = sfmApp.GetShotAtCurrentTime() or sfmApp.GetShots()[0]
    for a in shot.GetValue('animationSets'):
        if a.GetValue('gameModel') is not None:
            K.add_control_groups(a)
except Exception:
    K.log('Add_KOTOR_control_groups ERROR: ' + traceback.format_exc())
