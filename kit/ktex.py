# ktex.py - read a KOTOR .tpc texture into a Pillow image, plus its TXI notes.
# (SFM KOTOR Kit: an unchanged copy of the private pipeline's ktex.py. The PNG folder
# mentioned below is not made by the kit; the kit always decodes the TPCs.)
#
# Why not use the PNGs already in kotor1|2\textures\png: they are stored upside down
# (the TPC keeps its bottom row first) and came out with alpha flattened to 255, and they
# dropped the TXI text the game appends to each TPC (blending mode, envmap, etc.), which
# decides how the Source material must treat alpha. So we decode the TPC itself.
#
# DXT decoding: Pillow can't read TPC, but it can read DDS, so the top mip is wrapped in a
# minimal DDS header and decoded by Pillow (fast, C code) instead of a slow Python loop.
# Plain Python + Pillow; no Blender needed. Reads only the extracted copies.

import io
import site
import struct
import sys

# We run under `python -I` (standing rule for anything touching game data), which also
# hides the per-user site-packages where Pillow lives; add just that folder back.
if site.getusersitepackages() not in sys.path:
    sys.path.append(site.getusersitepackages())
from PIL import Image

GRAY, RGB, RGBA = 1, 2, 4


def _mip_bytes(enc, compressed, w, h):
    """Size in bytes of one mip level, as the game lays them out."""
    if compressed:
        block = 8 if enc == RGB else 16          # DXT1 for RGB, DXT5 for RGBA
        return max(block, block * ((w + 3) // 4) * ((h + 3) // 4))
    return w * h * {GRAY: 1, RGB: 3, RGBA: 4}.get(enc, 4)


def _dds(w, h, fourcc, payload):
    """Build a minimal one-mip DDS file around DXT block data so Pillow can decode it."""
    hdr = struct.pack('<4sIIIIIII44x', b'DDS ', 124, 0x1 | 0x2 | 0x4 | 0x1000 | 0x80000,
                      h, w, len(payload), 0, 1)
    pf = struct.pack('<II4sIIIII', 32, 0x4, fourcc, 0, 0, 0, 0, 0)
    caps = struct.pack('<IIIII', 0x1000, 0, 0, 0, 0)
    return hdr + pf + caps + payload


def read_tpc(path):
    """Return (Pillow RGBA image, upright; txi text; info dict).

    Cube maps (height = 6 x width) come back as the first face only - they are only used
    as environment maps, which this pipeline doesn't carry over to Source.
    """
    data = open(path, 'rb').read()
    size0, _alpha, w, h, enc, mips = struct.unpack_from('<IfHHBB', data, 0)
    compressed = size0 > 0
    faces = 6 if h and w and h // w == 6 else 1
    fh = h // faces
    # Work out where the pixel data ends: the TXI text (if any) follows it.
    end = 128
    for _ in range(faces):
        for lvl in range(max(mips, 1)):
            end += _mip_bytes(enc, compressed, max(1, w >> lvl), max(1, fh >> lvl))
    txi = data[end:].split(b'\0')[0].decode('latin-1', 'replace').strip() if len(data) > end else ''
    top = data[128:128 + _mip_bytes(enc, compressed, w, fh)]
    if compressed:
        fourcc = b'DXT1' if enc == RGB else b'DXT5'
        img = Image.open(io.BytesIO(_dds(w, fh, fourcc, top))).convert('RGBA')
    elif enc == GRAY:
        img = Image.frombytes('L', (w, fh), top).convert('RGBA')
    elif enc == RGB:
        img = Image.frombytes('RGB', (w, fh), top).convert('RGBA')
    else:
        img = Image.frombytes('RGBA', (w, fh), top)
    # The TPC stores its bottom row first; Source wants top row first.
    img = img.transpose(Image.FLIP_TOP_BOTTOM)
    return img, txi, {'w': w, 'h': fh, 'enc': enc, 'compressed': compressed, 'cube': faces == 6}


def parse_txi(txi):
    """TXI is 'key value' lines; return a lower-cased dict of the ones we care about."""
    out = {}
    for line in txi.splitlines():
        parts = line.strip().split(None, 1)
        if parts:
            out[parts[0].lower()] = parts[1].strip() if len(parts) > 1 else ''
    return out


def alpha_kind(img):
    """Describe the alpha channel for the material:
    'none'   - no pixel below half alpha (fully opaque, or only faint noise: Bastila's
               body texture has 0.4% low pixels and is plainly opaque in the game);
    'binary' - cut-outs (hair cards, grilles): low pixels exist and alpha is mostly 0/255;
    'soft'   - real gradients over a large share of the texture (glass, smoke)."""
    hist = img.getchannel('A').histogram()
    total = sum(hist)
    low = sum(hist[:128])
    if low < 0.005 * total:
        return 'none'
    middle = sum(hist[16:240])
    return 'soft' if middle > 0.3 * total else 'binary'


# ---------------------------------------------------------------- VTF writer
# SFM's own vtex.exe takes ~8 s per texture (even batched), which is ~15 hours for the
# whole rip, so VTF 7.2 files are written here directly: DXT1 (opaque) or DXT5 (alpha),
# full mip chain, no low-res thumbnail. Checked against SFM's vtf2tga.exe.

VTF_DXT1, VTF_DXT5 = 13, 15
FLAG_CLAMPS, FLAG_CLAMPT, FLAG_EIGHTBITALPHA = 0x4, 0x8, 0x2000


def _pow2(n):
    p = 1
    while p < n:
        p *= 2
    return p


def _dxt_blocks(img, fmt):
    """Encode one mip with Pillow's DDS writer and return just the block data."""
    w, h = img.size
    if w < 4 or h < 4:                        # DXT works on 4x4 blocks; pad tiny mips
        pad = Image.new('RGBA', (max(4, w), max(4, h)))
        pad.paste(img, (0, 0))
        img = pad
    buf = io.BytesIO()
    img.save(buf, 'DDS', pixel_format=fmt)
    return buf.getvalue()[128:]


def write_vtf(img, path, alpha, clamp=False):
    img = img.convert('RGBA')
    w, h = img.size
    if (w, h) != (_pow2(w), _pow2(h)):        # Source wants power-of-two sizes
        img = img.resize((_pow2(w), _pow2(h)), Image.LANCZOS)
        w, h = img.size
    fmt, code = ('DXT5', VTF_DXT5) if alpha != 'none' else ('DXT1', VTF_DXT1)
    mips = [img]
    while mips[-1].size != (1, 1):
        mw, mh = mips[-1].size
        mips.append(img.resize((max(1, mw // 2), max(1, mh // 2)), Image.LANCZOS))
    flags = (FLAG_EIGHTBITALPHA if alpha != 'none' else 0) | ((FLAG_CLAMPS | FLAG_CLAMPT) if clamp else 0)
    small = img.convert('RGB').resize((1, 1), Image.BOX).getpixel((0, 0))
    refl = [((c / 255.0) ** 2.2) for c in small]
    header = struct.pack('<4sIII HHI HH4x 3f4x f I B I BB H',
                         b'VTF\0', 7, 2, 80, w, h, flags, 1, 0, *refl, 1.0, code, len(mips),
                         0xFFFFFFFF, 0, 0, 1)
    header = header.ljust(80, b'\0')
    data = b''.join(_dxt_blocks(m, fmt) for m in reversed(mips))   # smallest mip first
    with open(path, 'wb') as f:
        f.write(header + data)
