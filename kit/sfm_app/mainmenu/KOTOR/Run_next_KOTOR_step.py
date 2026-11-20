# Run_next_KOTOR_step.py - SFM Scripts menu > KOTOR > Run next KOTOR step.
# Private KOTOR conversions made from your own game; never upload or share.
#
# Runs, in SFM's own scripting context, each script listed (one path per line) in
#   <work folder>\run_next.txt
# so proof steps (add models, place them, set the camera, pose, switch bodygroups) run from
# a menu click instead of typed text. Typing long lines goes through the Windows clipboard,
# which collided with other clipboard use on this PC. Errors are written to
# <work folder>\logs\run_next.txt.
import traceback

_RUN = r"@@WORK_DIR@@\run_next.txt"
_LOG = r"@@LOG_DIR@@\run_next.txt"
_out = open(_LOG, 'w')
for _path in [l.strip() for l in open(_RUN) if l.strip() and not l.startswith('#')]:
    try:
        # Pass this script's globals on: SFM injects its own 'sfm' object into each menu
        # script, and only that one knows the current shot and animation set (a plain
        # 'import sfm' gives a module whose GetCurrentShot() is None, so CreateModel fails).
        _g = dict(globals())
        _g['__name__'] = '__kotor_step__'
        execfile(_path, _g)
        _out.write('ran %s\n' % _path)
    except Exception:
        _out.write('FAILED %s\n%s\n' % (_path, traceback.format_exc()))
_out.close()
