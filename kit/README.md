# SFM KOTOR Kit

This kit turns **your own copy** of Star Wars: Knights of the Old Republic (KOTOR I, KOTOR II, or both)
into models and maps for **Source Filmmaker (SFM)**:

- every character, rigged with the game's own skeleton and animations, plus each character's own pose
  and face presets;
- every loose body, head, creature, droid, weapon, item, placeable, door and vehicle;
- every area as a model, plus a ready-made SFM map of it;
- for KOTOR I areas, two extra models that add back the game's baked lighting.

**The kit contains no game files.** There are no models, textures, pictures or game tables in it, and
nothing made from them. It is only scripts and this guide. Everything is built on your PC, from the game
you own. What it makes is for your own private use: don't upload the models, maps or textures anywhere
(the Steam Workshop included), and don't share them.

**Getting the kit:** on the GitHub page of
[KOTOR Models in Source Filmmaker](https://github.com/ImmuneMoon/KOTOR-Models-in-Source-Filmmaker), click
**Code › Download ZIP**, unzip it, and use the `kit` folder inside. That repo's main guide explains every step
the kit runs, if you want to know how it works or convert a single model by hand.

---

## 1. What to install first

1. **KOTOR I and/or KOTOR II** for PC (Steam or GOG). The kit reads the game folder, so the game has to be
   installed. It only reads from it and never changes anything there.
2. **Source Filmmaker**. It's free on Steam: search the Store for "Source Filmmaker".
3. **Python 3** from <https://www.python.org/downloads/>. Use version 3.10 or newer (the kit was tested
   with 3.14). When the installer asks, tick **"Add python.exe to PATH"**.
4. **Pillow**, an add-on for Python that handles pictures. Open the Command Prompt (press the Windows key,
   type `cmd`, then press Enter) and type:

       py -m pip install --upgrade Pillow

   You need Pillow 11.2 or newer (the kit was tested with 12.3).
5. **Blender** from <https://www.blender.org/download/>. Use version 4.2 or newer (the kit was tested with
   5.2).
6. **KotorBlender**, the free Blender add-on that reads KOTOR models. It is made by OpenKotOR.
   - Download the newest release `.zip` from <https://github.com/OpenKotOR/kotorblender/releases>.
     The kit was tested with version 4.0.9. Don't unzip the file.
   - In Blender, go to **Edit › Preferences › Get Extensions**.
   - Click the small arrow at the top right, choose **Install from Disk…**, then pick the `.zip`.
   - Make sure "KotorBlender" shows as enabled under **Add-ons**, then close Blender.

You also need free disk space. These are rough figures for both games:
- in the work folder, about **3 GB** for the files copied out of the game(s), growing to roughly
  **40 GB** of build files by the end;
- on SFM's drive, about **15 GB** for the finished models and maps.

---

## 2. Tell the kit where things are (`config.json`)

Put the kit folder somewhere with a plain path, using English letters only. For example: `C:\SFM KOTOR Kit`.

Open `config.json` with Notepad and fill in your own folders. In this file, **every backslash is written
twice**, as in the example. `config.example.json` explains each line.

| Line | What to put |
|---|---|
| `kotor1_install` | The KOTOR I folder: the one holding `swkotor.exe` and `chitin.key`. Put `""` if you don't own KOTOR I. |
| `kotor2_install` | The KOTOR II folder: the one holding `swkotor2.exe` and `chitin.key`. Put `""` if you don't own KOTOR II. |
| `sfm_game` | SFM's `game` folder: the one holding the `bin`, `tf` and `usermod` folders. |
| `blender_exe` | The full path to `blender.exe`. |
| `work_folder` | A folder for the kit's working files. Use a drive with plenty of free space. |
| `mod_name` | The name of the folder inside SFM's `game` folder the models go into. Leave it as `kotor_private`. |

To find a Steam game's folder: right-click the game in your Steam Library, then choose
**Manage › Browse local files**.

---

## 3. Run it

**Close SFM and Blender first.** Then open the Command Prompt in the kit folder: open the kit folder in
File Explorer, click the address bar, type `cmd`, then press Enter.

1. **Set up SFM.** Run this once:

       py -I setup_sfm.py

   This does four things:
   - makes the mod folder `SourceFilmmaker\game\kotor_private`;
   - adds one line to SFM's `usermod\gameinfo.txt` so SFM can see the mod, after saving a backup copy
     beside it named `gameinfo.txt.before-kotor_private.bak`;
   - installs the KOTOR menu scripts;
   - starts two small text files in your work folder.

   Run it again if you ever move the kit folder or the work folder.

2. **Try a small test first.** This builds Carth, a blaster pistol and the Ebon Hawk:

       py -I run_all.py --only k1/party/006_party_npc_carth,k1/weapons/w_blstrpstl_001,k1/areas/m12aa

   The first run copies the game files out, which takes a few minutes. After that, the three models and
   the Ebon Hawk map take a couple of minutes. (KOTOR II only? Try `--only k2/party/006_party_npc_carth`.)

3. **Build everything:**

       py -I run_all.py

   **How long it takes:** a full run makes about 2,300 models per game. That's around **a day of computer
   time** for both games, at roughly three models a minute. The maps come after that.

   **Stopping and carrying on:**
   - You can stop at any time. To stop neatly, make an empty file called `PAUSE` in `<work folder>\sfm\`.
     The run stops before its next group of 40 models.
   - To carry on, delete `PAUSE` and run `py -I run_all.py` again. Finished models are skipped.
   - Closing the window also stops it. The group in progress is then simply redone next time.
   - Only one Blender may run at a time. If you have Blender open, the kit waits up to 10 minutes for you
     to close it, then stops with a message.

   **When something goes wrong:**
   - The message names a log file in `<work folder>\logs\`. Each step writes everything it does there.
   - `<work folder>\sfm\manifest.json` lists every model, whether it was built, and any problems.
   - A handful of the game's models have nothing visible to draw. They're listed as `no_geometry`, which
     is normal.

When it finishes:
- the models are in `SourceFilmmaker\game\kotor_private\models\kotor\k1\...` and `...\k2\...`;
- the maps are in `SourceFilmmaker\game\kotor_private\maps\`, named `kotor_k1_<area>.bsp` and
  `kotor_k2_<area>.bsp`.

---

## 4. Using it in SFM

### Loading a map and adding models

- **Load a KOTOR map.**
  1. Start SFM and open or make a session.
  2. In the viewport, click "Click here to load a map", or use the map button at the top of the viewport.
  3. Pick `kotor_k1_m12aa`, for example; that one is the Ebon Hawk.

  Each map is a sealed room around the area with the area already placed in it, lit from the game's own
  light colours.
- **Add a model.**
  1. In the **Animation Set Editor**, click **+ › Create Animation Set for New Model**.
  2. Type part of a name in the search box, for example `carth`.
  3. Pick the model. Everything is under `kotor\k1\…` or `kotor\k2\…`, sorted into folders:
     `party`, `characters`, `aliens`, `creatures`, `droids`, `heads`, `bodies`, `weapons`, `items`,
     `placeables`, `doors`, `vehicles`, `areas` and more.
- **Characters** stand on the floor at height 0, facing forward. Areas are moved so their floor is at
  height 0 too.
- **Moving the view:** hold the left mouse button in the viewport to look around, and keep holding it while
  you press **W A S D** to fly. The button at the bottom right of the viewport switches between the shot
  camera and the Work Camera. Pictures are taken from the shot camera, so frame your final shot with it.
- **SFM keeps models it has loaded.** If you rebuild a model, restart SFM to see the new version.

### Posing

- **Switch the timeline to the Motion Editor first.** SFM opens in the Clip Editor, which ignores moves,
  turns and slider changes. Use the mode buttons at the top left of the timeline.
- **Pick one bone:** hold **Ctrl** and click a bone's dot in the viewport.
- **Move or turn it:** press **W** to move the picked bone, or **E** to rotate it.
- **Control groups:** click the small **+** (triangle) beside a model's name in the Animation Set Editor.
  The groups are Body, Face, Right Arm, Left Arm, Right Leg, Left Leg and Other. Open a group to pick a
  single bone from the list.
  - The **cursor icon** beside a group turns "selectable in the viewport" on or off. Turn it off for
    groups you don't want to click by accident.
  - If a model has no groups (for example, one added by a script), choose
    **Scripts › KOTOR › Add KOTOR control groups**.
- **Ready-made poses and faces:** right-click the model in the Animation Set Editor and open **Rig**.
  - **KOTOR_pose** offers poses taken from the game's own animations: dance, flirt, sit, kneel, salute,
    pistol ready and more. You pick the pose and the body part, so you can mix them: dancing legs with a
    pointing arm, for instance. "reset to rest" undoes it.
  - **KOTOR_face** offers expressions: laugh, smile, grin, sneer, frown, worried, shock and more. You also
    set a strength: 0 is a calm face, 1 is as in the game, and up to 2 exaggerates it.
  - **KOTOR_scene** builds a whole scene from the text file `<work folder>\scene.txt`. The file has
    examples. The full list of actions is at the top of `sfm_scene.py`.
  - A pose or face is keyed at the playhead. Apply another at a different time and SFM animates between
    the two.

### Props in hands

To put a weapon or other prop in a character's hand:
1. Pick the character's hand bone, `rhand` or `lhand`.
2. Ctrl+click the prop's `rootTransform`.
3. Right-click and choose **DAG Utilities Menu › kotor_attach_to_hand**.

The prop snaps into the game's own grip point and follows the hand.

### Lighting

- **KOTOR I areas** come with two extra models in the same `areas` folder:
  - `<area>_kotorlight` holds the game's baked shadows;
  - `<area>_kotorglow` holds the game's baked glows round doors, screens and lamps.

  Add both to the scene; they sit exactly over the area. Click their **eye** icons to switch the game's
  lighting on or off. With them off, you light the area yourself with SFM lights.
- **Every area's map** has the game's own lights in it, placed where the game puts them, in their colours,
  plus a dim fill light in each room. Screens and lamps that glow in the game stay bright.
- **Your own lights:** **+ › Create Animation Set for New Light** puts a light at the camera. Keep it low,
  about 0.06 intensity close to people, and **in front of** the people it lights: a light behind them leaves
  their faces dark. To match a picture, add one light where each light in it comes from (a doorway, a
  ceiling lamp, a screen), each tinted that colour.
- **Don't open a map while the kit is still building.** If an area is rebuilt while its map is open, SFM
  shows "GetHardwareData failed" and the map goes dark. The run rebuilds the maps at the end; restart SFM
  after it finishes.

### Saving pictures

- **Render quality:** right-click the viewport and choose **Render Settings**: anti-aliasing, depth of
  field, motion blur and ambient occlusion. (**File › Export › Render Settings** only saves those settings
  to a file.)
- **Save a still picture:** use **File › Export › Poster**. Choose a size and SFM saves a `.tga` file.
  Poster renders in tiles, so it can go far past your screen's size, such as 3840 × 2160. **Image** saves
  at the session's own render size.
- **Picture darker than the viewport?** Check ambient occlusion in **Render Settings**. It can be on for
  pictures while the viewport doesn't show it, and it darkens every corner of a crowded room. Show it in the
  viewport to see the real result, then turn it off, or raise your lights.
- **Turn the `.tga` into a PNG:** Pillow, which you installed for the kit, can do it. In a Command Prompt
  in the picture's folder:

      py -c "from PIL import Image; Image.open('poster.tga').convert('RGB').save('poster.png')"

  GIMP (free, <https://www.gimp.org/>) works too: **File › Open**, then **File › Export As…** with a name
  ending in `.png`.

---

## 5. Optional extra props (not part of the kit)

Two free models from Sketchfab were used in one scene made with the original version of this converter.
They are **not** included, and the kit doesn't convert them. If you want them, download them yourself and
credit the authors if you share a picture that uses them. Both are CC Attribution:
- "JBL Charge 3 speaker" by Oleksii Rozumnyi:
  <https://sketchfab.com/3d-models/jbl-charge-3-speaker-661f85fe3e4048f59785b2a75ffa52f8>
- "Soulmate Jacuzzi" by NXTLVLPLY: <https://sketchfab.com/3d-models/soulmate-jacuzzi-ae75ae3e7dd24652b008e95e8b4b93d5>

---

## 6. If something goes wrong

- **"config.json needs fixing"**: the message names the line. Check that folder exists, and that every
  backslash is written twice.
- **"No module named PIL"**: Pillow isn't installed for this Python. Run `py -m pip install --upgrade Pillow`.
- **Blender errors about the add-on** (in `<work folder>\logs\export.log`): open Blender, check that
  KotorBlender is installed and enabled, then run again.
  - If Blender installed it somewhere other than its usual "user_default" place, add this line to
    `config.json`: `"blender_addon": "bl_ext.<repository name>.io_scene_kotor"`.
- **SFM doesn't show the models**:
  - Run `py -I setup_sfm.py` again and restart SFM.
  - Check that `SourceFilmmaker\game\usermod\gameinfo.txt` has the line `Game kotor_private`.
  - To undo the kit's change to SFM, copy `gameinfo.txt.before-kotor_private.bak` back over
    `gameinfo.txt`.
- **KOTOR II areas have no `_kotorlight` / `_kotorglow` models.** That's expected: KOTOR II stores its baked
  lighting differently, and the converter doesn't read it yet. The areas and maps themselves are fine.

## What's in the kit

| File | What it does |
|---|---|
| `config.json`, `config.example.json` | Your folders. |
| `setup_sfm.py` | Sets up SFM's mod folder and installs the KOTOR menu scripts. |
| `run_all.py` | Runs every step below in order. |
| `extract.py` | Copies what's needed out of your game install (read-only). |
| `sfm_jobs.py` | Lists every model to make. |
| `sfm_build.py` | Exports with Blender, makes textures, compiles models, writes the manifest. |
| `sfm_export.py`, `kmdl.py` | Run inside Blender; read KOTOR models through KotorBlender. |
| `ktex.py` | Reads KOTOR textures and writes SFM textures. |
| `sfm_poses.py` | Pose and face presets. |
| `sfm_maps.py` | One SFM map per area. |
| `sfm_scene.py` | Builds a scene inside SFM from `scene.txt`. |
| `kreaders.py` | Readers for KOTOR's archive and table formats. |
| `kitconfig.py` | Reads `config.json` and writes the step-by-step logs. |
| `sfm_app\` | The scripts that run inside SFM; `setup_sfm.py` installs them. |
