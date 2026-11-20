# kitconfig.py - the one place every kit script gets its paths from.
#
# Why: the original (private) pipeline had its folders written straight into each script
# (D:\..., E:\...). A friend's PC has different drives, so every path now comes from
# config.json beside this file. Nothing else in the kit names a drive.
#
# config.json keys (see config.example.json and README.md):
#   kotor1_install     folder holding swkotor.exe and chitin.key (blank = no KOTOR I)
#   kotor2_install     folder holding swkotor2.exe and chitin.key (blank = no KOTOR II)
#   sfm_game           SourceFilmmaker\game (the folder holding bin\, usermod\, tf\ ...)
#   blender_exe        full path to blender.exe
#   work_folder        where extracted game files, build files and logs go (big: ~40 GB by the end)
#   mod_name           name of the SFM mod folder the models land in (default kotor_private)
# Optional keys (normally left out):
#   mod_folder         put the mod folder somewhere other than <sfm_game>\<mod_name>
#                      (used to test the kit without touching the real SFM install)
#   edit_usermod_gameinfo   false = setup_sfm.py does not add the mod to SFM's search
#                      paths (testing only; SFM then won't see the models)
#   blender_addon      Python module name of the KOTOR Blender add-on
#                      (default bl_ext.user_default.io_scene_kotor)
#
# Another config file can be used by setting the environment variable KOTOR_KIT_CONFIG.

import json
import os
import sys
import time

KIT = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.environ.get('KOTOR_KIT_CONFIG') or os.path.join(KIT, 'config.json')

# The game folders inside the work folder keep the private pipeline's names, so the
# copied scripts find kotor1\models, kotor2\layouts ... exactly where they expect them.
GAME_TAG = {'kotor1': 'k1', 'kotor2': 'k2'}


def _load():
    if not os.path.exists(CONFIG_PATH):
        sys.exit(f'No config file at {CONFIG_PATH}. Copy config.example.json to config.json '
                 f'and fill in your folders (see README.md).')
    with open(CONFIG_PATH, encoding='utf-8') as f:
        return json.load(f)


CFG = _load()


def _path(key, default=''):
    v = (CFG.get(key) or default or '').strip()
    return os.path.normpath(os.path.expandvars(os.path.expanduser(v))) if v else ''


# Game installs: only the ones filled in are used (a friend may own just one game).
GAMES = {g: p for g, p in (('kotor1', _path('kotor1_install')), ('kotor2', _path('kotor2_install'))) if p}
SFM_GAME = _path('sfm_game')
BIN = os.path.join(SFM_GAME, 'bin') if SFM_GAME else ''
BLENDER = _path('blender_exe')
WORK = _path('work_folder')
MOD_NAME = (CFG.get('mod_name') or 'kotor_private').strip()
MOD = _path('mod_folder') or (os.path.join(SFM_GAME, MOD_NAME) if SFM_GAME else '')
EDIT_USERMOD = CFG.get('edit_usermod_gameinfo', True) is not False
ADDON = (CFG.get('blender_addon') or 'bl_ext.user_default.io_scene_kotor').strip()
LOGS = os.path.join(WORK, 'logs') if WORK else os.path.join(KIT, 'logs')


def check(*need):
    """Stop with a plain message when a config entry a step needs is missing or wrong."""
    problems = []
    if 'games' in need:
        if not GAMES:
            problems.append('neither kotor1_install nor kotor2_install is filled in')
        for g, p in GAMES.items():
            if not os.path.exists(os.path.join(p, 'chitin.key')):
                problems.append(f'{g}_install: no chitin.key in {p}')
    if 'work' in need and not WORK:
        problems.append('work_folder is empty')
    if 'sfm' in need and not os.path.exists(os.path.join(BIN, 'studiomdl.exe')):
        problems.append(f'sfm_game: no bin\\studiomdl.exe under {SFM_GAME}')
    if 'blender' in need and not os.path.exists(BLENDER):
        problems.append(f'blender_exe: not found ({BLENDER})')
    if problems:
        sys.exit('config.json needs fixing:\n  - ' + '\n  - '.join(problems) + f'\n(config file: {CONFIG_PATH})')


class Log:
    """Step-by-step log: every line goes to the screen and to <work>\\logs\\<name>.log.
    fail() writes the reason, prints where the log is, and stops."""

    def __init__(self, name):
        os.makedirs(LOGS, exist_ok=True)
        self.path = os.path.join(LOGS, name + '.log')

    def __call__(self, msg):
        line = time.strftime('%H:%M:%S ') + str(msg)
        # The Windows console can't show every byte a KOTOR file holds; the log keeps it all.
        enc = sys.stdout.encoding or 'utf-8'
        print(line.encode(enc, errors='replace').decode(enc, errors='replace'), flush=True)
        with open(self.path, 'a', encoding='utf-8') as f:
            f.write(line + '\n')

    def fail(self, msg):
        self(f'FAILED: {msg}; log: {self.path}')
        sys.exit(1)
