# kmdl.py - shared helpers for the private KOTOR -> Source Filmmaker pipeline.
#
# Runs INSIDE Blender (it borrows the io_scene_kotor add-on's binary MDL reader, which
# needs Blender's mathutils). It never builds Blender objects: it reads a model into the
# add-on's plain node tree and hands back simple Python data, which sfm_build.py turns
# into Source SMD files. Reading the data directly (instead of importing into a scene and
# exporting again) keeps every bone name, rest pose and key exactly as the game stores them.
#
# PRIVATE: everything this reads comes from your own game files and stays on your PC.

import os
import bpy
import addon_utils

# SFM KOTOR Kit: the add-on's module name comes from config.json ("blender_addon"), passed
# in by sfm_build.export() as the KOTOR_ADDON environment variable. Blender installs an
# extension from disk under bl_ext.user_default.<id>, which is the default here.
ADDON = os.environ.get('KOTOR_ADDON') or 'bl_ext.user_default.io_scene_kotor'


def enable_addon():
    """Turn the KOTOR add-on on so its package (and mathutils-based reader) can be imported."""
    addon_utils.enable(ADDON, default_set=False)


def reader_classes():
    """Import the add-on's reader lazily, after enable_addon()."""
    import importlib
    reader = importlib.import_module(ADDON + '.format.mdl.reader')
    const = importlib.import_module(ADDON + '.constants')
    return reader.MdlReader, const


def load(path):
    """Read one .mdl (+ its .mdx beside it) into the add-on's Model object."""
    MdlReader, _ = reader_classes()
    return MdlReader(path).load()


def walk(node, depth=0):
    """Yield (node, depth) for every node, parents before children (the order SMD needs)."""
    yield node, depth
    for child in node.children:
        yield from walk(child, depth + 1)


def find_model(name, folders):
    """Find <name>.mdl in the first folder that has it (case-insensitive, as the game is)."""
    low = name.lower()
    for folder in folders:
        p = os.path.join(folder, low + '.mdl')
        if os.path.exists(p):
            return p
    return None
