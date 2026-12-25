# 🎬 KOTOR Models in Source Filmmaker (KOTOR I & II)

![Games: KOTOR I | II](https://img.shields.io/badge/Games-KOTOR%20I%20%7C%20II-8b0000)
![Tools: Blender, Source Filmmaker](https://img.shields.io/badge/Tools-Blender%20%7C%20Source%20Filmmaker-6f42c1)
![Personal use only](https://img.shields.io/badge/Use-personal%20only-d73a49)
[![Last updated](https://img.shields.io/github/last-commit/ImmuneMoon/KOTOR-Models-in-Source-Filmmaker?label=updated)](https://github.com/ImmuneMoon/KOTOR-Models-in-Source-Filmmaker/commits/main)
[![License: CC BY 4.0](https://img.shields.io/badge/License-CC%20BY%204.0-lightgrey)](LICENSE)

**📄 [Download the PDF](KOTOR-Models-in-Source-Filmmaker.pdf)**

## 📖 Overview
**KOTOR Models in Source Filmmaker** shows how to take characters, weapons, ships, and areas from your own copies of *Star Wars: Knights of the Old Republic* and *KOTOR II: The Sith Lords*, and bring them into Source Filmmaker (SFM) with their skeletons, textures, and animations intact, ready to pose and build scenes with.

It covers how the games store their models, extracting them, converting them for SFM, compiling them with the tools SFM already ships with, and then loading, posing, arming, and lighting them in SFM.

## ⚠️ Important Disclaimer
**For personal use with games you own. Don't redistribute the output.** The models, textures, and animations belong to the games' owners. Don't upload converted models to the Steam Workshop, share them, or post the files anywhere. This guide teaches the method only, and contains no game files.

Treat the game folders as **read-only**. Never write into the game install or your saves: copy what you need into a separate work folder first. Back up SFM's `gameinfo.txt` before you edit it (**Step 6**).

## 🚀 How to Use
Download the PDF above, or read on below. Work through the steps in order: **Steps 1 to 3** get a model out of the game, **Steps 4 to 7** turn it into an SFM model, and **Steps 8 to 13** use it in SFM: posing, lighting, and rendering scenes, and building a map for a whole area. Try one character first, all the way through, before converting a whole game.

**Want it done for you?** The [`kit`](kit) folder in this repo runs every step with scripts, for a whole game at once. See [Let the Kit Do It](#let-the-kit-do-it).

New to 3D? [Learn 3D Modeling](https://github.com/ImmuneMoon/Learn-3D-Modeling) covers Blender basics, and [Batch Image and 3D Tools](https://github.com/ImmuneMoon/Batch-Image-and-3D-Tools-GIMP-Blender-Pillow) shows how to script Blender for jobs like this one.

---

<!-- guide:start -->

## Contents
1. [How KOTOR Stores Its Models](#1-how-kotor-stores-its-models)
2. [Extract a Model](#2-extract-a-model)
3. [Import It Into Blender](#3-import-it-into-blender)
4. [Convert to Source's Format](#4-convert-to-sources-format)
5. [Convert the Textures](#5-convert-the-textures)
6. [Set Up a Folder for Your Models](#6-set-up-a-folder-for-your-models)
7. [Write the QC and Compile](#7-write-the-qc-and-compile)
8. [Load and Check the Model in SFM](#8-load-and-check-the-model-in-sfm)
9. [Pose and Animate](#9-pose-and-animate)
10. [Put a Weapon in a Hand](#10-put-a-weapon-in-a-hand)
11. [Build a Scene](#11-build-a-scene)
12. [Make a Map for an Area](#12-make-a-map-for-an-area)
13. [Optional: Script It in SFM](#13-optional-script-it-in-sfm)
14. [Troubleshooting](#14-troubleshooting)
15. [Sources](#15-sources)

## What You Need
* **KOTOR** or **KOTOR II**, installed.
* **Source Filmmaker**, free on Steam. It comes with the compile tools this guide uses, so you don't need the Source SDK.
  * **Finding the install folders:** in the Steam app, click **Library**, right-click **Source Filmmaker** (or the game), and choose **Manage** > **Browse local files**. File Explorer opens its folder. For SFM, that's the `SourceFilmmaker` folder this guide refers to.
* **Blender**, plus the free [KotorBlender](https://github.com/OpenKotOR/kotorblender) add-on from OpenKotOR, which imports KOTOR models with their animations. Use a Blender version on its tested list: version 4.0.9 lists Blender 5.2, 4.5, and 4.2. Blender's installers are at blender.org.
* **A way to extract game files:** the [Holocron Toolset](https://github.com/OpenKotOR/PyKotor) from OpenKotOR, or your own script (**Step 2**).
* Some comfort with Python helps, but isn't required for a single model.

## Let the Kit Do It
The [`kit`](https://github.com/ImmuneMoon/KOTOR-Models-in-Source-Filmmaker/tree/main/kit) folder in this repo does every step in this guide with scripts. It builds every character, creature, droid, weapon, item, placeable and area from your own install, gives each area its own SFM map, and adds menu scripts to SFM for posing, expressions, and putting props in hands.

* **It contains no game files.** It's only scripts and a guide. Everything is built on your PC, from the game you own.
* **To get it:** on the repo's page (open your web browser and go to `github.com/ImmuneMoon/KOTOR-Models-in-Source-Filmmaker`), click **Code** > **Download ZIP**, unzip it, and open the `kit` folder. To unzip it: in File Explorer, open **Downloads**, right-click the ZIP, choose **Extract All**, then click **Extract**. Its [README](https://github.com/ImmuneMoon/KOTOR-Models-in-Source-Filmmaker/blob/main/kit/README.md) walks through the install, a short test, and the full run.
* **How long it takes:** a small test of three models takes a few minutes. A full run of both games takes about a day of computer time and up to roughly 60 GB of disk.

The steps below explain what the kit does. Read them to convert a single model by hand, or when something in a run goes wrong.

## 1. How KOTOR Stores Its Models
Most of the game's files are packed into archives. These are the ones that matter:

| File | What it holds |
|---|---|
| `chitin.key` | The index. For every packed file, it lists the name, the type, and which `.bif` archive holds it. |
| `data\*.bif` | The archives the index points into: models, animations, and data tables. |
| `TexturePacks\swpc_tex_tpa.erf` | The textures, as `.tpc` files. |
| `modules\*.rim` and `*.mod` | Each area's own files, such as its rooms and layout. |
| `Override\` | Loose files. Anything here wins over the same file in a `.bif`, which is how mods work. |
| `dialog.tlk` | The game's text: names and descriptions. |

Files are looked up by name and a type number. The ones you'll use: `.mdl` (2002), `.mdx` (3008), `.tpc` (3007), and `.2da` data tables (2017).

**A model is two files with the same name:** the `.mdl` holds the node tree, faces, and animations, and the `.mdx` holds the vertex data. You always need both.

**How a character is built:**
* **The skeleton** is a set of hidden placeholder meshes, usually named with `_g` at the end, that act as bones. The visible body is made of skin meshes weighted to those bones.
* **Animations come from supermodels.** A body model names a supermodel, which names another, in a chain. A player-style body might borrow from a chain such as `S_Female02` > `S_Female01` > `S_Male02` > `S_Male01`, with about 270 animations between them. If a model and its supermodel both have an animation with the same name, the model's own one wins.
* **The head is a separate model,** with its own neck, head, and face bones. It sits on a node in the body called `headhook`.

## 2. Extract a Model
1. Make a work folder **outside** the game folder, such as `D:\KOTOR-work\`. In File Explorer, open the drive, right-click an empty spot, choose **New** > **Folder**, and type the name.
2. Extract the model's `.mdl` and `.mdx`, every supermodel in its chain, and every texture the `.mdl` names. The `.mdl` lists its supermodel's name and its texture names, so open it in the toolset to see them.
   * **Holocron Toolset:** open your game folder, find the files in the archive browser, and extract them to the work folder.
   * **Your own script:** read `chitin.key` to find which `.bif` holds each file, then read it out of that `.bif`, and read textures out of the `.erf`. These formats are simple binary tables, and [PyKotor](https://github.com/OpenKotOR/PyKotor)'s source shows how each one is laid out. Write your script to take the game folder and work folder as arguments, so it never writes inside the game folder.
3. Check `Override\` too. If the model or a texture is there, use that copy.

**Missing texture name?** Some KOTOR II models leave the texture name blank and set it in the `appearance.2da` table instead. Look the model up there to find the texture.

**Other art comes out the same way.** The game's interface art, such as the inventory icons for items, is in `TexturePacks\swpc_tex_gui.erf`, as `.tpc` files like the model textures. Extract and convert it the same way (**Step 5**) if you want it for anything of your own, under the same personal-use terms.

## 3. Import It Into Blender
1. Install KotorBlender: download the `io_scene_kotor` zip for your Blender version, then in Blender go to **Edit** > **Preferences** > **Get Extensions** > **Install from Disk**.
   * The zips are on the [KotorBlender](https://github.com/OpenKotOR/kotorblender) page on GitHub, under **Releases** on the right side of the page (unsure that's where each version is posted).
   * To open Blender, press the **Windows key**, type `Blender`, and press **Enter**.
   * **Install from Disk** is in the drop-down menu at the top right of the **Get Extensions** page. Pick the zip in the file window that opens, and confirm (unsure of the button's label).
2. **File** > **Import** > **KotOR Model (.mdl)**, and pick the model in your work folder. Keep its supermodels in the same folder, so its animations come in too.
3. Look it over and clean up:
   * **Delete meshes with no texture.** They're hitboxes and shadow planes, not part of what you see. To delete one, right-click its name in the **Outliner** (the list of objects at the top right) and choose **Delete**.
   * **Add the head after the animations,** if you're joining a head to a body, and seat it on the `headhook` node.
   * **Swords are stored standing upright,** and **lightsaber blades are scaled to 0** until they're switched on, so scale a blade up to see it.

**Optional: put one character's head on another body.** To give a character a different look, you can lift the head off one model and seat it on another body:
1. Line up the donor model's neck anchor with the body's `headhook`.
2. Keep only the donor meshes whose middle stands above the neck.
3. Map each donor bone to the nearest bone up its parent chain that the body's skeleton also has, so its weights move with the body.

Any neck or collar pieces the donor's own body supplied don't come with it, so there may be a small gap at the neck.

Things to know:
* Importing a model sets the scene back to frame 0.
* A model whose lightmap is missing renders black.
* Run only one copy of Blender at a time when you work through many models, because several at once can run the PC out of memory.

## 4. Convert to Source's Format
SFM's compiler, **studiomdl**, reads `.smd` text files: one for the model's mesh and skeleton, and one per animation. There are two ways to make them.

**Option A: Blender Source Tools.** The [Blender Source Tools](https://github.com/Artfunkel/BlenderSourceTools) add-on exports SMD files from Blender. Check that it supports your Blender version first. Apply the units and facing rules below before you export.

**Option B: write the SMD files with a script.** KotorBlender's own MDL reader gives you the model as plain data: bones, rest poses, vertices, UVs, skin weights, and animation keys. A short Python script run inside Blender can write SMD files straight from that. Nothing gets imported and exported again, so every bone name and key stays exactly as the game stores it. This is the better option for converting many models. If you write one, these are KOTOR's data rules:

| Data | How KOTOR stores it |
|---|---|
| Rotation keys | Absolute local rotations, as quaternions in the order **x, y, z, w** |
| Rest orientations | Quaternions in the order **w, x, y, z** |
| Position keys | Offsets from the bone's rest position, multiplied by the model's `animscale` |
| Animations | A model's own animation replaces a supermodel's animation with the same name |

SMD files store bone rotations as **X, Y, Z Euler angles in radians**.

**Rules for every SMD, whichever option you use:**
* **Units:** KOTOR uses metres and Source uses inches, so multiply by **39.37**. A 1.8 m human comes out about 71 units tall, close to SFM's stock humans. You can do this in the SMD itself, or with `$scale 39.37` in the QC (**Step 7**).
* **Facing:** both are Z-up, but the SMD character must **face -Y**. studiomdl adds its own 90° turn, so the compiled model ends up facing +X, which is forward in Source. KOTOR characters face +Y, so turn them 180° around Z. Check props that have a front, such as ships, after compiling: if one faces backwards, turn it another 180°.
* **Areas:** convert a whole area as one model. Centre it on its walkable rooms and put the floor at height 0, taking the floor height as the middle (median) height of the rooms' walkmeshes. Leave sky planes and star spheres out when you work out the centre, because they hang far outside the rooms and pull it off.
* **Sizes stay as the game made them.** Racing vehicles and giant creatures can look oversized next to people, and that's how the game built them.

## 5. Convert the Textures
Source uses `.vtf` texture files, each with a small `.vmt` text file that says how to draw it.

1. **Turn each texture into a TGA.** If your extractor saves PNGs, check which way up they are: KOTOR stores image rows from the bottom up, so a straight conversion can come out upside down.
2. **Make the VTF:**
   * **DXT1** for textures with no transparency, and **DXT5** for textures with an alpha channel.
   * SFM ships `vtex.exe` in `SourceFilmmaker\game\bin\`, which converts a TGA to a VTF. It takes several seconds per texture.
   * A script that writes VTF files directly is far faster for a whole game. SFM's `vtf2tga.exe`, in the same folder, turns a VTF back into a TGA, so you can check the result.
3. **Write the VMT.** Each `.tpc` can come with notes (a TXI) that say how the game blends it. Match them:

   | Texture | VMT setting |
   |---|---|
   | Solid, no transparency | none |
   | Cut-out edges, such as hair or grilles | `"$alphatest" "1"` |
   | See-through, such as glass | `"$translucent" "1"` |
   | Glow, where the TXI says `blending additive` | `"$additive" "1"` |
   | Lit from inside, such as screens and light strips | Use the `"UnlitGeneric"` shader instead of `"VertexLitGeneric"` |

   Additive glow textures have an alpha of zero, so they need `$additive` rather than an alpha setting.

   **Which textures are lit from inside?** The TXI doesn't say. The `.mdl` does: each mesh has a `selfillumcolor`, and a bright one (0.5 or more) means the game draws that mesh at full brightness whatever the lighting. Make a texture unlit when most of the meshes that use it are. Otherwise screens and lamps come out as dull grey panels.

   A basic VMT looks like this:
   ```
   "VertexLitGeneric"
   {
       "$basetexture" "models/kotor/k1/characters/example/example_body"
       "$alphatest" "1"
   }
   ```
   `$basetexture` is the VTF's path under `materials\`, without the extension.

## 6. Set Up a Folder for Your Models
Keep your converted models in their own folder next to SFM's stock ones, so they never mix with SFM's files.

1. Make a mod folder inside `SourceFilmmaker\game\`, for example `kotor_private`, with `models\` and `materials\` folders in it. A layout such as `models\kotor\k1\characters\` keeps the two games and each kind of model apart.
   * To make a folder: in File Explorer, open the folder it goes in, right-click an empty spot, choose **New** > **Folder**, and type the name.
2. Give the mod folder its own small `gameinfo.txt`. studiomdl reads it to know where to put compiled models, and the `tf` and `hl2` lines let it find SFM's shared files. To make it as `gameinfo.txt` in the mod folder, press the **Windows key**, type `notepad`, and press **Enter**, paste the text, then choose **File** > **Save as**. Go to the folder, set **Save as type** to **All files (\*.\*)** so the name doesn't end in `.txt`, type the name in **File name**, and click **Save**:
   ```
   "GameInfo"
   {
       game "KOTOR private"
       type multiplayer_only
       FileSystem
       {
           SteamAppId 1840
           ToolsAppId 1840
           SearchPaths
           {
               Game |gameinfo_path|.
               Game tf
               Game hl2
           }
       }
   }
   ```
3. **Tell SFM to load it.** Back up `SourceFilmmaker\game\usermod\gameinfo.txt`, then open it and add this line just after the `Game |gameinfo_path|.` line:
   ```
   Game kotor_private
   ```
   Restart SFM after the change.
   * **To back it up:** in File Explorer, open `SourceFilmmaker\game\usermod`, click `gameinfo.txt`, press **Ctrl+C**, then **Ctrl+V**. Windows makes a copy named `gameinfo - Copy.txt`. To undo your change later, delete the edited file and rename the copy back to `gameinfo.txt`.
   * **To edit it:** right-click `gameinfo.txt`, choose **Open with** > **Notepad**, add the line, and press **Ctrl+S** to save.
   * **To restart SFM:** close it with the **X** at its top right, then start it again from Steam (**Step 8**).

## 7. Write the QC and Compile
A `.qc` file tells studiomdl how to build the model. To make one (for example `model.qc`, next to your SMD files), press the **Windows key**, type `notepad`, and press **Enter**, paste the text, then choose **File** > **Save as**. Go to the folder, set **Save as type** to **All files (\*.\*)** so the name doesn't end in `.txt`, type the name in **File name**, and click **Save**. A basic one for a character:
```
$modelname "kotor/k1/characters/example.mdl"
$cdmaterials "models/kotor/k1/characters/example/"
$scale 39.37
$body body "body.smd"
$bonemerge "rhand"
$bonemerge "lhand"
$bodygroup blade
{
    studio "blade.smd"
    blank
}
$sequence "idle" "idle.smd" fps 30
```
* **`$scale 39.37`** converts metres to inches. Leave it out if your SMD files are already in inches.
* **`$bonemerge`** keeps bones that hold attachments, such as the hand hooks `rhand` and `lhand`, and the `headhook`. studiomdl normally drops bones with no vertices weighted to them, which leaves nothing to attach a weapon to. Add a line for every attach point you'll use.
* **`$bodygroup`** makes a part switchable, such as a lightsaber blade (on, or `blank` for off), or a set of window views as one switch.
* **`$sequence`** adds an animation. Add one line per animation SMD. Doors and containers that open keep their open and close animations the same way.
* **`$staticprop`**, on a line of its own, is for models that never move: areas and ships. An area must be compiled this way to go into its own map (**Step 12**).

Compile it with SFM's own studiomdl, in a Command Prompt opened in the folder with your QC:
```cmd
set SFM=C:\...\SourceFilmmaker\game
"%SFM%\bin\studiomdl.exe" -game "%SFM%\kotor_private" -nop4 model.qc
```
Replace `C:\...` with where SFM is installed, which is usually `steamapps\common` in your Steam library. The compiled model goes into the mod's `models\` folder. `hlmv.exe`, in the same `bin` folder, is a model viewer for a quick check.

To open the Command Prompt there: in File Explorer, open the folder with your QC, click in the address bar at the top, type `cmd`, and press **Enter**.
- `set SFM=...` keeps SFM's `game` folder path under the name `SFM`, for this window only. After that, `%SFM%` stands for that path.
- `"%SFM%\bin\studiomdl.exe"` runs SFM's compiler. `-game "%SFM%\kotor_private"` points it at your mod folder and its `gameinfo.txt` (**Step 6**). `-nop4` stops it trying to use Perforce, a version-control system Valve uses. `model.qc` is your QC file's name.
- **Went well:** no line with `ERROR` in it, and the compiled `.mdl` appears in the mod's `models\` folder, under the path in `$modelname` (unsure of studiomdl's exact last lines).
- **Lines with `ERROR`:** read the first one. It usually names the QC line or SMD file at fault. The limits below cover the usual ones for big areas.
- **`The system cannot find the path specified`:** the path in the `set SFM=` line is wrong. Fix it and run both lines again.
- **The window:** keep it open to compile again after a change. If you close it, open a new one in the same folder and run the `set` line again first.

**studiomdl's limits.** Big areas run into these:

| Limit | What to do |
|---|---|
| **32 materials** per model, counting every `$body` part | Merge textures that share a shader, or pack small ones into one atlas texture (**Step 12.3**). |
| About **65,000 vertices** in one mesh | Split the mesh into several SMD files, each its own `$body` part. |
| Very large models can **crash studiomdl** even when split | Spread the parts over two or more separate models that sit in the same place. |

## 8. Load and Check the Model in SFM
To start SFM: in the Steam app, click **Library**, click **Source Filmmaker**, then click the big button to start it (**Play** or **Launch**; unsure which label it shows). If Steam asks which program to start, pick Source Filmmaker itself (unsure of the exact choices).

1. **File** > **New session**.
2. Right-click the viewport and choose **Load Map**. Pick a stage map for characters, or a big flat map such as one of the `sfm_flatvoid` maps for ships and small areas. SFM draws nothing outside the map's space, so a big area needs a map of its own (**Step 12**).
3. In the **Animation Set Editor**, click **+** > **Create Animation Set for New Model**.
4. In the model browser, filter by folder path, for example `kotor\k1\characters`. The filter matches text anywhere in the path, so a folder path skips models with the same name from other mods. The preview shows the model's textures and its animations.
5. The model drops wherever the camera is pointing, often floating or half sunk into the floor. Move its **rootTransform** control to place it. SFM's scene is Z-up.

**SFM keeps models it has loaded.** After you recompile a model, restart SFM to see the new version. For texture changes alone, type `mat_reloadallmaterials` in SFM's console instead, and press **Enter**. The console is in the **Windows** menu at the top of SFM (unsure).

## 9. Pose and Animate
* **Switch the timeline to the Motion Editor first.** The timeline opens in the Clip Editor, which ignores moves, turns, and slider changes. Use the mode buttons at the top left of the timeline.
* **Pose by hand:** each of the game's bones becomes a control under the animation set. Select one, then rotate it in the viewport or set a key.
  * **Pick a single bone** by holding `Ctrl` and clicking its dot in the viewport. A plain click picks the whole model.
  * **Control groups:** the **+** beside a model's name in the Animation Set Editor opens its groups. A converted model puts every bone in one or two groups, which makes a long list. A script can sort the bones into groups such as Body, Face, each arm, and each leg (**Step 13**).
  * The **cursor icon** beside a group sets whether its bones can be clicked in the viewport. Turn it off for groups you keep clicking by accident, and back on if a model stops responding to clicks.
* **Use a game animation:** right-click the animation set and choose **Import** > **Sequence**. Click the animation in the list with the mouse, since pressing **Enter** in the list can import the reference pose instead. Check that the preview moves, then click **Open**. The keys start at the playhead.

## 10. Put a Weapon in a Hand
1. Add the weapon as its own animation set (**Step 8**).
2. In the **Animation Set Editor**, select the character's hand bone control, such as `rhand`, then `Ctrl` + click the weapon's **rootTransform**. The order matters: the second one you select follows the first.
3. Right-click and open the **DAG Utilities Menu**, then choose a parent constraint:
   * SFM's stock **constraint_parent** keeps the weapon where it is now, relative to the hand.
   * KOTOR weapons are built to sit at the hand hook already, so a zero offset snaps them straight into the grip. Save this one line as a `.py` file in your mod's `scripts\sfm\dag\multi\` folder, such as `SourceFilmmaker\game\kotor_private\scripts\sfm\dag\multi\attach_to_hand.py`, and it appears in the same menu:
     ```python
     sfm.ParentConstraint(mo=False)
     ```
     Make any of those folders that don't exist yet (right-click in File Explorer, **New** > **Folder**). To save the file, press the **Windows key**, type `notepad`, and press **Enter**, paste the text, then choose **File** > **Save as**. Go to the folder, set **Save as type** to **All files (\*.\*)** so the name doesn't end in `.txt`, type the name in **File name**, and click **Save**.
4. The weapon now follows the hand through every pose and animation.

## 11. Build a Scene

### 11.1 Set the stage
1. Open a session and load a map of the location with **Load Map**: the area's own map (**Step 12**), or a big flat map. A scene always needs a map, because SFM draws nothing outside one. KotorBlender can also import an area's `.lyt` layout file, which places each room where the game puts it.
2. Add each character and prop: **Animation Set Editor** > **+** > **Create Animation Set for New Model**, type part of the name in the browser, and double-click it.
3. **Place them** with each model's **rootTransform**. The area's floor sits at height 0 after conversion. A model's rotation around Z (its yaw) is the direction it faces.
4. **Seating someone?** Sitting poses slide the hips about 18 units back from the model's origin, so place the model forward of the seat by that much.
5. **Frame the shot:** hold the left mouse button in the viewport, then use `W`, `A`, `S`, `D` to fly and `Z` and `X` to move down and up.
   * The button at the bottom right of the viewport switches between the **shot camera** and the **Work Camera**. Exports render the shot camera, so frame the final picture with that one.
   * A wider field of view fits more of a cramped room in, and lifting the camera a little shows more of the floor between people.

**Switch bodygroups** (a blade on or off, which view shows through a window) in the **Element Viewer**: open the animation set's model settings and change the game model's `body` value.

### 11.2 Pose with the game's own animations
Every converted character keeps its game animations, so any single frame of one is a ready-made pose. You can import a whole animation (**Step 9**), or take just one frame:
1. Outside SFM, read each bone's local rotation at that frame, and its position too where the animation moves it. Keep the model's rest pose as well.
2. In SFM, set those values as keys on the matching bone controls (**Step 13** shows how by script).

Two choices make a pose library much more useful:
* **Leave the face bones out of body poses,** so changing a pose never wipes an expression.
* **Split poses into body parts:** whole body, upper body, one arm, legs, and head. Then poses mix, such as dancing legs with a pointing arm.

For a pointing pose, take a frame from the held loop of a casting animation, not from its start, which peaks on the wind-up.

**Turning single bones by numbers:** each bone turns about its own axes, not the world's, and KOTOR's rest pose holds the arms down at about 45°. Try one axis at a time on one bone, see which way it swings, and note it. The same bone turns the same way on every character that shares a skeleton.

### 11.3 Expressions
1. For each expression, find the frame where the face is furthest from rest. Store each face bone's change from rest: the position offset, and the rotation difference in the bone's own frame.
2. Apply it as **rest + change × strength**: 0 is neutral, 1 is the expression as the game plays it, and above 1 exaggerates it.
3. Set the other face bones back to rest, so a new expression replaces the old one instead of mixing with it.

Use each character's own animations where you can, since they fit that head exactly. Characters with different skeletons, such as droids and Wookiees, need their own sets.

### 11.4 Light it
1. **Animation Set Editor** > **+** > **Create Animation Set for New Light**. The light appears at the camera, and you move it with its **transform** control.
2. Its sliders run from 0 to 1. Close to the characters, the intensity needs to be very low, around **0.06**, aimed down from above and to one side.
3. **Keep it in front of the people it lights.** A light behind them leaves their fronts dark, and badges and faces disappear.

One key light like this turns a dim, game-lit room into a bright, poster-like image. To match a look, add a light at each place the light comes from in your reference, such as a doorway, a ceiling fixture, or a screen, each tinted that colour and kept low. KOTOR I areas can also bring back the game's own baked lighting (**Step 12.3**).

### 11.5 Your own looks and props
* **Recolour a texture:** convert the TGA, then change only the pixels in one band of hue, such as the green of a Twi'lek's skin, to a new hue. Keep each pixel's own brightness, so the shading stays as the game painted it. Lower the saturation and lift the brightness for a lighter, softer colour. Save the result under a new name, and point a copy of the model's VMT at it.
* **Props from other sites,** such as free models from Sketchfab, go through Blender like a game model. Check the licence and credit the author if you share a picture that uses one.
  * Face the prop **+Y** in Blender, like the game's models (**Step 14** has why).
  * If the texture has an alpha channel that's really a mask, save it without alpha, or parts of the prop render as holes.
  * After a Boolean cut, clear any empty material slot it leaves, or the compiled model can come out nearly empty.

### 11.6 Render and animate
* **Stills:** **File** > **Export** > **Poster** renders the shot camera at the size you choose, with anti-aliasing, which looks much cleaner than a viewport screenshot. Crop it to the shape you want afterward.
  * **Poster or Image?** **Poster** renders in tiles, so it can go far past your screen's size, such as 3840 × 2160. **Image** saves at the session's own render size.
  * **Quality settings** are under the viewport's right-click menu, **Render Settings**: anti-aliasing, depth of field, motion blur, and ambient occlusion. (**File** > **Export** > **Render Settings** only saves those settings to a file.)
  * **The export comes out darker than the viewport?** Check the ambient occlusion setting in **Render Settings**. It can be on for renders while the viewport doesn't show it, and it darkens every corner of a crowded room. Show it in the viewport to see the real result, then turn it off, or raise your lights to make up for it.
  * Exports are `.tga` files. To make a PNG, use any image editor, or these two lines of Python with Pillow installed:
    ```python
    from PIL import Image
    Image.open("poster.tga").convert("RGB").save("poster.png")
    ```
    To run them, set up Python and Pillow as in [Batch Image and 3D Tools, Section 3](https://github.com/ImmuneMoon/Batch-Image-and-3D-Tools-GIMP-Blender-Pillow#3-pillow-set-up). Save the two lines there as `to_png.py`, with the `.tga` file's full path in place of `poster.tga`, and run `python to_png.py` in that guide's PowerShell window. **Went well:** the prompt comes back and `poster.png` is in the folder you ran it from. **`No module named 'PIL'`:** Pillow isn't installed, or that guide's venv isn't on.
* **Animation:** set pose A at one time and pose B at a later one, and SFM blends between them.
* Press `Ctrl` + `S` to save the session.

**After a recompile:** if you rebuild a model with a different set of bones, a saved session puts its old values on the wrong bones and the model looks twisted. Start a new session, or remove the model and add it again.

## 12. Make a Map for an Area
SFM draws nothing outside a map's space, so a whole area placed on a stock map gets cut off wherever it pokes out. A big flat map works for small areas. For anything bigger, build the area a map of its own with the map tools SFM ships in `SourceFilmmaker\game\bin\`.

### 12.1 Lay out the map
Write the map as a `.vmf` file with a script, or build it in Hammer, the map editor in the same `bin` folder (double-click `hammer.exe` in File Explorer to open it). It needs four things:

| Part | What to put |
|---|---|
| **Walls** | A sealed, hollow box of six brush walls around the area, with some room to spare. Use the `tools/toolsblack` texture indoors and in space, and `tools/toolsskybox` outdoors. |
| **The area** | The area model at the origin, as a `prop_static`. Compile it with `$staticprop` (**Step 7**). |
| **Lights** | **The game's own lights first.** An area's room models hold light nodes, each with a colour, a radius in metres, and a brightness multiplier. Put a `light` at each one, in its colour, brighter for a bigger multiplier, with its falloff set from the radius: half brightness at half the radius, and none at about 1.25 times it. Cap very large radii (one of 200 m is a sky wash, not a lamp), or one light floods the whole map. Then add one dim `light` per room as fill, at the centre of the room's walkmesh about 2 m (79 units) above the floor, tinted with the area's ambient colour from its settings file (`.are`, in the area's module). With no light nodes, make the room lights the main lights instead. Add a `light_environment` (a sun) only if the `.are` gives the area a sun colour. |
| **A start point** | One `info_player_start`. |

Keep the box inside Source's world limit of about ±16,000 units, roughly 830 m across. Sky planes and star spheres can reach far past the rooms, so clamp the box to the limit rather than stretching it around them.

### 12.2 Compile it
In a Command Prompt, in the folder with your `.vmf`. To open one there: in File Explorer, open that folder, click in the address bar at the top, type `cmd`, and press **Enter**.
```cmd
set SFM=C:\...\SourceFilmmaker\game
set MOD=%SFM%\kotor_private
"%SFM%\bin\vbsp.exe" -game "%MOD%" area.vmf
"%SFM%\bin\vvis.exe" -game "%MOD%" -fast area
"%SFM%\bin\vrad.exe" -game "%MOD%" -StaticPropLighting -StaticPropPolys -fast area
```
* **vbsp** builds the map, **vvis** works out what can be seen from where, and **vrad** bakes the lighting.
* `-StaticPropLighting` lights the area model at each vertex, and `-StaticPropPolys` lets it cast shadows.
* A small sealed map compiles in seconds.
* `set SFM=...` and `set MOD=...` keep SFM's `game` folder and your mod folder under short names, for this window only. `-game "%MOD%"` points each tool at your mod. `-fast` does a quicker, rougher pass. `area` is the map's name: the `.vmf` file's name without `.vmf`.
* **Went well:** each tool finishes and returns to the prompt with no error, and `area.bsp` is in the folder (unsure of each tool's exact last lines).
* **vbsp mentions a leak** (unsure of the exact wording): the walls don't seal the map. Check the box of six walls (**Step 12.1**), then run all three again.
* **The window:** keep it open until vrad finishes. Closing it stops the compile. If you close it, run the two `set` lines again first.

Copy the finished `area.bsp` into your mod's `maps\` folder (in File Explorer, click `area.bsp`, press **Ctrl+C**, open `maps\`, and press **Ctrl+V**; make the `maps` folder first if it's missing). It appears in SFM's **Load Map** list when you filter by your mod.

**Rebuild the map after you recompile its area model.** The map stores details of the model as it was. With a newer model, SFM shows an engine error (`GetHardwareData failed`) and the map loads dark. Don't keep the map open in SFM while you rebuild either one.

### 12.3 Bring back the game's baked lighting (KOTOR I)
KOTOR I paints its room lighting into **lightmaps**: a second texture on each room mesh, laid out with its own second set of UVs. In the `.mdl`, a mesh names its lightmap as `bitmap2` and holds the second UVs as `uv2`. The lightmaps are TGA files in the `data\lightmaps*.bif` archives, with a TXI note that says `islightmap 1`. On their own they look like noise, because each one is many small patches packed together.

Source can't multiply a second texture onto a model: the `Modulate` shader draws black on models. Instead, add the lighting with two extra layers, each a copy of the room meshes lifted about 3 mm off the surface along its normals:

| Layer | What it does | How to make its texture | VMT |
|---|---|---|---|
| **Shade** | Darkens where the lightmap is dark | Black, with alpha = 1 − (brightness × 2), floored at 0 | `"UnlitGeneric"` with `"$translucent" "1"` and `"$nocull" "1"` |
| **Glow** | Brightens where the lightmap is above mid-grey | Each colour as (value × 2) − 1, floored at 0 | `"UnlitGeneric"` with `"$additive" "1"` and `"$nocull" "1"` |

1. **Pack the lightmaps into one atlas.** An area can have dozens of lightmaps, far past studiomdl's 32 materials (**Step 7**). Paste them all into one large texture, with a 2-pixel border around each copied from its own edge, so patches don't bleed into each other. Then move each mesh's second UVs into its patch's place in the atlas.
2. **Make one texture each for the shade and the glow** from that atlas.
3. **Compile the layers as separate models,** such as `<area>_kotorlight` (shade) and `<area>_kotorglow` (glow), split into parts under the vertex limit. Kept apart from the area model, they don't count against its materials, and you can switch them off.
4. **In SFM,** add both to the scene. They line up with the area by themselves. Click their **eye** icons to switch the game's lighting on or off.

KOTOR II stores its lightmaps as `.tpc` files in its own lightmaps archive. They need decoding like any other `.tpc` before they can go through the same steps.

## 13. Optional: Script It in SFM
SFM runs Python 2.7 scripts that can add, place, pose, and light everything exactly.

**Run scene scripts from the Rig menu.** A `.py` file in your mod's `scripts\sfm\animset\` folder appears when you right-click an animation set, under **Rig**. Save scripts with Notepad as in **Step 10**, with **Save as type** set to **All files (\*.\*)**. Only scripts started from there get the current shot. From the main **Scripts** menu (files in `scripts\sfm\mainmenu\<folder>\`) or the **Script Editor**, `sfm.GetCurrentShot()` returns nothing, and `sfm.CreateModel` fails.

Useful calls, from a Rig-menu script:
* `sfmUtils.CreateModelAnimationSet(name, modelPath)` adds a model.
* **To place a model,** set keys on its **rootTransform** position and orientation channels at the playhead, with `log.SetKey(time, value)`. Setting the model's transform directly doesn't stick, because the channels overwrite it. Lights and cameras made in SFM use a control called **transform** instead.
* **To pose,** set keys on the bone controls the same way. To hold a pose, clear a control's keys and set one key at time 0.
* **To attach a prop to a hand,** call `sfm.UsingAnimationSet(name)` and `sfm.Select(control)` for the hand bone, then the same for the prop's **rootTransform**, then `sfm.ParentConstraint(mo=False)`.
* `sfmApp.GetShotAtCurrentTime()` gives the shot at the playhead, and `sfmApp.SetHeadTimeInSeconds()` moves the playhead. A main **Scripts** menu script can work on models already in the shot this way, such as moving them or sorting their bones into control groups. It still can't add new models.
* **Control groups** belong to the animation set. To sort a model's bones into groups such as Body, Face, Right Arm, Left Arm, Right Leg, Left Leg and Other, make each group on the animation set, then move each bone's control into its group by the bone's name.
* **To remove a model,** find its node in the shot's scene by its exact name. Matching part of a name can catch other models too, such as a character and a prop named after them.
* SFM's space is Z-up, and a camera looks along its own +X axis.

Handy patterns:
* **Pickers:** a Rig-menu script can show PySide's `QInputDialog` (`getItem` for a list, `getDouble` for a number), so you pick a pose, an expression, or a strength without typing. Add your script library's folder to `sys.path` by its full path, because menu scripts may run without `__file__`.
* **Repeatable scenes:** keep a scene as a plain text list of actions, such as add, place, pose, face, attach, camera, and light, with their values, and have a Rig-menu script run it. Running it again only moves and re-poses what's already there, so you tune a layout by editing numbers. Place people by their distance in front of the camera and their offset left or right, and the list reads like a sketch of the shot.
* **A new session has no shot camera** until the first model is added through the model browser. A script can make one: create a `DmeCamera` under the shot's scene, creating the scene too if it's missing, then pick that camera in the viewport's camera list.

## 14. Troubleshooting

| What you see | Why | What to do |
|---|---|---|
| The model renders **black** in Blender | Its lightmap texture is missing. | Extract the lightmap texture the `.mdl` names into the work folder, and import again. |
| A texture is **upside down** | KOTOR stores image rows from the bottom up. | Flip the image vertically before you make the VTF. |
| Glows show as **black boxes** | Additive textures have zero alpha. | Use `"$additive" "1"` in the VMT (**Step 5**). |
| A **lightsaber has no blade** | Blades are scaled to 0 until they're switched on. | Scale the blade up, and put it in a bodygroup (**Step 7**). |
| The model **faces sideways** in SFM | The SMD wasn't facing -Y. | Turn it to face -Y before compiling (**Step 4**). |
| The model is **tiny or huge** | Metres weren't converted to inches. | Use `$scale 39.37`, or scale the SMD (**Step 4**). |
| There's **no hand bone** to attach a weapon to | studiomdl dropped a bone with no vertices. | Add `$bonemerge` for that bone (**Step 7**). |
| **No animations** came in | The supermodels weren't in the work folder. | Extract the whole supermodel chain (**Step 2**). |
| The model **isn't in SFM's browser** | SFM isn't loading your mod folder. | Check the `Game` line in `usermod\gameinfo.txt`, and restart SFM (**Step 6**). |
| The model **floats or sinks** | New models drop where the camera points. | Move its **rootTransform** (**Step 8**). |
| A model **looks twisted** in a saved session | It was recompiled with different bones. | Start a new session, or add the model again (**Step 11**). |
| **Importing a sequence** brings in the reference pose | Pressing **Enter** in the list picked the wrong entry. | Click the animation with the mouse, then **Open** (**Step 9**). |
| The **PC runs out of memory** | Several copies of Blender are running. | Run one at a time. |
| An area is **cut off** at the edges | SFM draws nothing outside the map's space. | Use a big flat map, or build the area its own map (**Step 12**). |
| An area sits **off to one side** or below the floor | Sky planes or star spheres pulled the centre away from the rooms. | Centre on the walkable rooms only, with the floor at height 0 (**Step 4**). |
| A **ship faces backwards** | Some ships are built facing the other way. | Turn it 180° before compiling. |
| A vehicle or creature looks **oversized** | That's the size the game made it. | Scale it in SFM if the shot needs it. |
| A **new session has no camera** to pick | SFM makes the shot camera when the first model is added through the model browser. | Add a model, or create a camera by script (**Step 13**). |
| A script says there's **no current shot**, or can't add a model | Only scripts started from an animation set's **Rig** menu get one. | Put it in `scripts\sfm\animset\` and run it from the **Rig** menu (**Step 13**). |
| A **custom prop faces backwards** | It was modelled facing -Y in Blender, and the conversion turns it a further 180°. | Model custom props facing +Y, like the game's models, or turn it 180° in SFM. |
| A seated character sits **too far back** | Sitting poses move the hips about 18 units back. | Place the character that much further forward (**Step 11**). |
| The scene looks **dim and flat** | It's lit only by the map's baked light. | Add one key light at low intensity, above and to one side (**Step 11**). |
| **Bones won't move,** or sliders do nothing | The timeline is in the Clip Editor. | Switch it to the Motion Editor (**Step 9**). |
| Clicking picks **the whole model** | A plain click picks the model. | `Ctrl` + click a bone's dot (**Step 9**). |
| A recompiled model **looks unchanged** in SFM | SFM keeps models it has already loaded. | Restart SFM (**Step 8**). |
| A map shows **GetHardwareData failed** and loads dark | Its area model was recompiled after the map was built. | Rebuild the map (**Step 12**). |
| An area won't compile: **too many materials** | studiomdl allows 32 materials per model. | Merge textures, or pack lightmaps into an atlas (**Steps 7 and 12.3**). |
| **studiomdl crashes** on a big area | The model is past its vertex limits. | Split it into `$body` parts, or into separate models (**Step 7**). |
| Screens and lamps look **dull grey** | They're drawn with lighting, but the game draws them at full brightness. | Use `UnlitGeneric` for textures on self-lit meshes (**Step 5**). |
| A lightmap layer draws **black** | The `Modulate` shader draws black on models. | Use the shade and glow layers instead (**Step 12.3**). |
| Faces or badges are **dark** while the room is lit | The light is behind them. | Move the light in front of them, above the camera (**Step 11**). |
| The exported picture is **darker than the viewport** | Ambient occlusion is on for renders but not shown in the viewport. | Check **Render Settings** (**Step 11**). |
| A prop from another site has **holes** | Its texture's alpha is a mask, not transparency. | Save the texture without alpha (**Step 11**). |

## 15. Sources
* OpenKotOR, [KotorBlender](https://github.com/OpenKotOR/kotorblender) (KOTOR model import and export for Blender, and its source for the animation data rules)
* OpenKotOR, [PyKotor and the Holocron Toolset](https://github.com/OpenKotOR/PyKotor) (KOTOR file formats and extraction)
* Valve Developer Community: [QC](https://developer.valvesoftware.com/wiki/QC), [Studiomdl](https://developer.valvesoftware.com/wiki/Studiomdl), [SMD](https://developer.valvesoftware.com/wiki/SMD), [VTF](https://developer.valvesoftware.com/wiki/VTF), [VMT](https://developer.valvesoftware.com/wiki/VMT), [$bonemerge](https://developer.valvesoftware.com/wiki/$bonemerge), [$bodygroup](https://developer.valvesoftware.com/wiki/$bodygroup), [$staticprop](https://developer.valvesoftware.com/wiki/$staticprop) and [Gameinfo.txt](https://developer.valvesoftware.com/wiki/Gameinfo.txt)
* Valve Developer Community, maps: [VMF](https://developer.valvesoftware.com/wiki/VMF), [VBSP](https://developer.valvesoftware.com/wiki/VBSP), [VVIS](https://developer.valvesoftware.com/wiki/VVIS), [VRAD](https://developer.valvesoftware.com/wiki/VRAD), [prop_static](https://developer.valvesoftware.com/wiki/Prop_static), [light](https://developer.valvesoftware.com/wiki/Light) and [light_environment](https://developer.valvesoftware.com/wiki/Light_environment)
* [Blender Source Tools](https://github.com/Artfunkel/BlenderSourceTools)
* Valve Developer Community, shaders: [UnlitGeneric](https://developer.valvesoftware.com/wiki/UnlitGeneric), [$translucent](https://developer.valvesoftware.com/wiki/$translucent), [$additive](https://developer.valvesoftware.com/wiki/$additive) and [$nocull](https://developer.valvesoftware.com/wiki/$nocull)

<!-- guide:end -->

## ☕ Support the Project

If you find this project helpful and want to support further development by Fulllion Creative Works, consider leaving a tip!

* [Donate via PayPal](https://www.paypal.com/donate/?hosted_button_id=LCDZX75HR4CLC)
* [Support on Ko-fi](https://ko-fi.com/fulllion)

---
© 2026 Fulllion Creative Works. All rights reserved.
