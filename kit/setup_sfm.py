# setup_sfm.py - get Source Filmmaker ready for the converted KOTOR models. Run once
# (again after moving the kit or the work folder):   python -I setup_sfm.py
#
# What it does, each step logged to <work>\logs\setup.log (a failure prints that path):
#   1. makes the mod folder SourceFilmmaker\game\<mod_name> (default kotor_private) with its
#      own gameinfo.txt - the folder the converter compiles models and maps into;
#   2. adds that folder to SFM's search paths, one line in SourceFilmmaker\game\usermod\
#      gameinfo.txt, so SFM's model browser and map list see it. The file is backed up first
#      (gameinfo.txt.before-<mod_name>.bak, kept from the first run) and the line is only
#      added once. Skipped when config.json says "edit_usermod_gameinfo": false (testing);
#   3. installs the in-SFM scripts from the kit's sfm_app folder into
#      <mod>\scripts\sfm\ (Rig > KOTOR_pose / KOTOR_face / KOTOR_scene, Scripts > KOTOR >
#      Add KOTOR control groups / Run next KOTOR step, and the right-click
#      kotor_attach_to_hand), with this PC's folders written into them;
#   4. starts the text files those scripts read: <work>\run_next.txt and <work>\scene.txt.
# It never touches the game installs, and changes nothing in SFM besides the one line.

import os
import re
import shutil
import sys

KIT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, KIT)
import kitconfig as C

log = C.Log('setup')
APP = os.path.join(KIT, 'sfm_app')

# The mod's own gameinfo.txt: its models and materials first, then the stock TF2 / HL2
# content SFM ships with (studiomdl and vrad look things up through these paths).
MOD_GAMEINFO = '''"GameInfo"
{
	// Private KOTOR conversions made from your own game. Never upload or share.
	game	"KOTOR private"
	type	multiplayer_only
	FileSystem
	{
		SteamAppId	1840
		ToolsAppId	1840
		SearchPaths
		{
			Game	|gameinfo_path|.
			Game	tf
			Game	hl2
		}
	}
}
'''

SCENE_TXT = '''# scene.txt - a scene for Rig > KOTOR_scene (right-click any model in SFM's Animation
# Set Editor > Rig > KOTOR_scene). One action per line, fields separated by |.
# Lines starting with # are ignored. Remove the # in front of a line to use it. Examples:
#
# add    | carth | models/kotor/k1/party/006_party_npc_carth.mdl
# place  | carth | 0 0 0 90
# pose   | carth | idle | whole body
# face   | carth | smile | 1
# add    | pistol | models/kotor/k1/weapons/w_blstrpstl_001_blaster_pistol.mdl
# attach | pistol | carth | rhand
# camera | -120 0 60 0 5 50
#
# The full list of actions is at the top of sfm_scene.py in the kit folder.
'''

RUN_NEXT_TXT = '''# run_next.txt - Scripts > KOTOR > Run next KOTOR step runs, inside SFM, every script
# listed here (one full path per line). Lines starting with # are ignored. Leave it empty
# unless you write your own SFM scripts.
'''


def make_mod():
    os.makedirs(C.MOD, exist_ok=True)
    gi = os.path.join(C.MOD, 'gameinfo.txt')
    if not os.path.exists(gi):
        open(gi, 'w', encoding='ascii').write(MOD_GAMEINFO)
        log(f'wrote {gi}')
    else:
        log(f'mod folder ready: {C.MOD}')


def search_path_entry():
    """What goes after 'Game' in usermod\\gameinfo.txt: the folder's name when it sits in
    SourceFilmmaker\\game (as normal), else its full path."""
    if os.path.normcase(os.path.dirname(C.MOD)) == os.path.normcase(C.SFM_GAME):
        return os.path.basename(C.MOD)
    return '"' + C.MOD + '"'


def add_search_path():
    if not C.EDIT_USERMOD:
        log('config says edit_usermod_gameinfo: false - SFM search paths left alone '
            '(SFM will not see these models until the mod is added)')
        return
    user = os.path.join(C.SFM_GAME, 'usermod', 'gameinfo.txt')
    if not os.path.exists(user):
        log.fail(f'{user} not found - is sfm_game in config.json the SourceFilmmaker\\game folder?')
    text = open(user, encoding='latin-1').read()
    entry = search_path_entry()
    if re.search(r'^\s*Game\s+' + re.escape(entry) + r'\s*$', text, re.M | re.I):
        log(f'usermod gameinfo already lists {entry}')
        return
    backup = user + f'.before-{C.MOD_NAME}.bak'
    if not os.path.exists(backup):
        shutil.copy2(user, backup)
        log(f'backed up {user} -> {backup}')
    # Insert right after SFM's own '|gameinfo_path|.' line, so the mod is searched early.
    new, n = re.subn(r'^(\s*Game\s+\|gameinfo_path\|\.\s*\n)', lambda m: m.group(1) + '\t\t\tGame\t\t\t\t' + entry + '\n',
                     text, count=1, flags=re.M)
    if n != 1:
        log.fail('could not find the |gameinfo_path| search path line in usermod gameinfo.txt; '
                 f'add the line "Game {entry}" under SearchPaths by hand')
    open(user, 'w', encoding='latin-1').write(new)
    log(f'added "Game {entry}" to SFM search paths ({user})')


def install_scripts():
    """Copy sfm_app\\** into <mod>\\scripts\\sfm\\, filling in this PC's folders."""
    fills = {'@@POSES_DIR@@': os.path.join(C.MOD, 'scripts', 'sfm', 'kotor_poses'),
             '@@LOG_DIR@@': C.LOGS, '@@KIT_DIR@@': KIT, '@@WORK_DIR@@': C.WORK}
    for name, path in fills.items():
        # SFM runs Python 2.7, which reads these paths as plain byte strings.
        if not path.isascii():
            log.fail(f'SFM\'s Python can\'t use a folder with non-English letters: {path}. '
                     'Move the kit / work folder / SFM to a plain path and run setup again.')
    dest_root = os.path.join(C.MOD, 'scripts', 'sfm')
    n = 0
    for dirpath, _, files in os.walk(APP):
        for f in files:
            if not f.endswith('.py'):
                continue
            src = os.path.join(dirpath, f)
            dest = os.path.join(dest_root, os.path.relpath(src, APP))
            text = open(src, encoding='utf-8').read()
            for k, v in fills.items():
                text = text.replace(k, v)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            open(dest, 'w', encoding='ascii', newline='\n').write(text)
            # A compiled copy left by an older install would shadow the new text in SFM.
            stale = dest[:-3] + '.pyc'
            if os.path.exists(stale):
                os.remove(stale)
            log(f'installed {os.path.relpath(dest, C.MOD)}')
            n += 1
    log(f'{n} SFM scripts installed under {dest_root}')


def start_text_files():
    os.makedirs(C.WORK, exist_ok=True)
    for name, text in (('scene.txt', SCENE_TXT), ('run_next.txt', RUN_NEXT_TXT)):
        p = os.path.join(C.WORK, name)
        if not os.path.exists(p):
            open(p, 'w', encoding='ascii').write(text)
            log(f'wrote {p}')


def main():
    C.check('work', 'sfm')
    log(f'== setup: mod folder {C.MOD}')
    make_mod()
    add_search_path()
    install_scripts()
    start_text_files()
    log('setup finished')


if __name__ == '__main__':
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        import traceback
        log.fail(traceback.format_exc())
