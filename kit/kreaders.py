"""Minimal read-only readers for KOTOR Aurora/Odyssey file formats.
KEY, BIF, 2DA, GFF (UTI/UTM), TLK, RIM, ERF/MOD. No external deps.

SFM KOTOR Kit copy: the original classes are unchanged. Added at the end: BIFStream and
ERFStream, which read one resource at a time with seek() instead of loading a whole
archive into memory (models.bif is close to 1 GB), for extract.py. Every file is opened
read-only ('rb'); nothing here ever writes to a game folder.
"""
import struct, os

# ---------------- TLK ----------------
class TLK:
    def __init__(self, path):
        with open(path, 'rb') as f:
            data = f.read()
        self.data = data
        sig = data[0:4]; ver = data[4:8]
        assert sig == b'TLK ' and ver == b'V3.0', (sig, ver)
        self.lang = struct.unpack_from('<I', data, 8)[0]
        self.count = struct.unpack_from('<I', data, 12)[0]
        self.str_off = struct.unpack_from('<I', data, 16)[0]
        self.entry_off = 20

    def get(self, strref):
        if strref is None:
            return None
        if strref == 0xFFFFFFFF or strref >= self.count:
            return None
        base = self.entry_off + strref * 40
        off_to_str = struct.unpack_from('<I', self.data, base + 28)[0]
        size = struct.unpack_from('<I', self.data, base + 32)[0]
        start = self.str_off + off_to_str
        raw = self.data[start:start+size]
        try:
            return raw.decode('latin-1')
        except Exception:
            return raw.decode('ascii', 'replace')

# ---------------- KEY/BIF ----------------
RT = {2017:'2da',2025:'uti',2027:'utc',2051:'utm',2010:'ncs',2009:'nss',
      2029:'ute',2032:'utp',2023:'utd',2042:'dlg',2035:'uts',2037:'utw',
      2026:'uts2',2038:'itp',2033:'uts3'}

class KEY:
    def __init__(self, path, gamedir):
        self.gamedir = gamedir
        with open(path,'rb') as f:
            data = f.read()
        self.data = data
        sig = data[0:4]; ver = data[4:8]
        assert sig == b'KEY ' and ver == b'V1  ', (sig, ver)
        self.bifcount = struct.unpack_from('<I', data, 8)[0]
        self.keycount = struct.unpack_from('<I', data, 12)[0]
        self.off_files = struct.unpack_from('<I', data, 16)[0]
        self.off_keys = struct.unpack_from('<I', data, 20)[0]
        self.bifs = []  # list of (filesize, path)
        for i in range(self.bifcount):
            base = self.off_files + i*12
            fsize, fnoff, fnsize, drives = struct.unpack_from('<IIHH', data, base)
            name = data[fnoff:fnoff+fnsize].rstrip(b'\x00').decode('latin-1')
            self.bifs.append((fsize, name.replace('\\','/')))
        # key table
        self.entries = {}  # resref.lower, restype -> resid
        self.by_resid = {}
        for i in range(self.keycount):
            base = self.off_keys + i*22
            resref = data[base:base+16].rstrip(b'\x00').decode('latin-1').lower()
            restype = struct.unpack_from('<H', data, base+16)[0]
            resid = struct.unpack_from('<I', data, base+18)[0]
            self.entries[(resref, restype)] = resid
            self.by_resid[resid] = (resref, restype)
        self._bifcache = {}

    def bif_path(self, bifidx):
        rel = self.bifs[bifidx][1]
        return os.path.join(self.gamedir, rel)

    def list_type(self, restype):
        return [(rr, rid) for (rr, rt), rid in self.entries.items() if rt == restype]

    def read_resource(self, resref, restype):
        resid = self.entries.get((resref.lower(), restype))
        if resid is None:
            return None
        return self.read_by_resid(resid)

    def read_by_resid(self, resid):
        bifidx = resid >> 20
        residx = resid & 0xFFFFF
        bif = self._get_bif(bifidx)
        return bif.read(residx)

    def _get_bif(self, bifidx):
        if bifidx not in self._bifcache:
            self._bifcache[bifidx] = BIF(self.bif_path(bifidx))
        return self._bifcache[bifidx]

class BIF:
    def __init__(self, path):
        with open(path,'rb') as f:
            self.data = f.read()
        data = self.data
        sig = data[0:4]; ver = data[4:8]
        assert sig == b'BIFF' and ver == b'V1  ', (sig, ver)
        self.varcount = struct.unpack_from('<I', data, 8)[0]
        self.fixedcount = struct.unpack_from('<I', data, 12)[0]
        self.off_var = struct.unpack_from('<I', data, 16)[0]
        self.table = {}  # residx -> (offset, size, restype)
        for i in range(self.varcount):
            base = self.off_var + i*16
            rid, off, size, rt = struct.unpack_from('<IIII', data, base)
            self.table[rid & 0xFFFFF] = (off, size, rt)

    def read(self, residx):
        e = self.table.get(residx)
        if e is None:
            return None
        off, size, rt = e
        return self.data[off:off+size]

# ---------------- 2DA ----------------
class TwoDA:
    def __init__(self, raw):
        assert raw[0:8] == b'2DA V2.b', raw[0:8]
        # after sig line there is a newline
        pos = 8
        # next byte should be \n
        assert raw[pos:pos+1] == b'\n'
        pos += 1
        # column labels: tab separated, terminated by \0
        end = raw.index(b'\x00', pos)
        colblock = raw[pos:end].decode('latin-1')
        self.cols = colblock.split('\t')
        if self.cols and self.cols[-1] == '':
            self.cols = self.cols[:-1]
        pos = end + 1
        self.rowcount = struct.unpack_from('<I', raw, pos)[0]
        pos += 4
        # row labels: rowcount tab-terminated strings
        self.rowlabels = []
        for _ in range(self.rowcount):
            e = raw.index(b'\t', pos)
            self.rowlabels.append(raw[pos:e].decode('latin-1'))
            pos = e + 1
        ncols = len(self.cols)
        ncells = self.rowcount * ncols
        offsets = struct.unpack_from('<%dH' % ncells, raw, pos)
        pos += ncells * 2
        datasize = struct.unpack_from('<H', raw, pos)[0]
        pos += 2
        poolstart = pos
        self.cells = []
        for r in range(self.rowcount):
            row = {}
            for c in range(ncols):
                off = offsets[r*ncols + c]
                s = poolstart + off
                e = raw.index(b'\x00', s)
                row[self.cols[c]] = raw[s:e].decode('latin-1')
            self.cells.append(row)

    def get(self, row, col):
        return self.cells[row].get(col, '')

# ---------------- GFF ----------------
class GFF:
    def __init__(self, raw):
        self.raw = raw
        self.filetype = raw[0:4].decode('latin-1')
        self.ver = raw[4:8].decode('latin-1')
        (self.struct_off, self.struct_cnt, self.field_off, self.field_cnt,
         self.label_off, self.label_cnt, self.fd_off, self.fd_cnt,
         self.fi_off, self.fi_cnt, self.li_off, self.li_cnt) = struct.unpack_from('<12I', raw, 8)

    def _struct(self, idx):
        base = self.struct_off + idx*12
        t, dataoff, cnt = struct.unpack_from('<III', self.raw, base)
        return t, dataoff, cnt

    def _field(self, idx):
        base = self.field_off + idx*12
        t, labelidx, doo = struct.unpack_from('<III', self.raw, base)
        return t, labelidx, doo

    def _label(self, idx):
        base = self.label_off + idx*16
        return self.raw[base:base+16].rstrip(b'\x00').decode('latin-1')

    def struct_fields(self, structidx):
        """Return dict label -> (ftype, value) for a struct."""
        t, dataoff, cnt = self._struct(structidx)
        result = {}
        if cnt == 0:
            return result
        if cnt == 1:
            field_indices = [dataoff]
        else:
            # dataoff is a byte offset into FieldIndices array
            field_indices = struct.unpack_from('<%dI' % cnt, self.raw, self.fi_off + dataoff)
        for fidx in field_indices:
            ft, labelidx, doo = self._field(fidx)
            label = self._label(labelidx)
            result[label] = self._read_value(ft, doo)
        return result

    def top(self):
        return self.struct_fields(0)

    def _read_value(self, ftype, doo):
        raw = self.raw
        if ftype == 0:  # byte
            return doo & 0xFF
        if ftype == 1:  # char
            return doo & 0xFF
        if ftype == 2:  # word
            return doo & 0xFFFF
        if ftype == 3:  # short
            v = doo & 0xFFFF
            return v - 0x10000 if v >= 0x8000 else v
        if ftype == 4:  # dword
            return doo
        if ftype == 5:  # int
            return doo - 0x100000000 if doo >= 0x80000000 else doo
        if ftype == 6:  # dword64
            return struct.unpack_from('<Q', raw, self.fd_off + doo)[0]
        if ftype == 7:  # int64
            return struct.unpack_from('<q', raw, self.fd_off + doo)[0]
        if ftype == 8:  # float
            return struct.unpack('<f', struct.pack('<I', doo))[0]
        if ftype == 9:  # double
            return struct.unpack_from('<d', raw, self.fd_off + doo)[0]
        if ftype == 10:  # CExoString
            base = self.fd_off + doo
            size = struct.unpack_from('<I', raw, base)[0]
            return raw[base+4:base+4+size].decode('latin-1')
        if ftype == 11:  # ResRef
            base = self.fd_off + doo
            size = raw[base]
            return raw[base+1:base+1+size].decode('latin-1')
        if ftype == 12:  # CExoLocString
            base = self.fd_off + doo
            total = struct.unpack_from('<I', raw, base)[0]
            strref = struct.unpack_from('<I', raw, base+4)[0]
            cnt = struct.unpack_from('<I', raw, base+8)[0]
            subs = []
            p = base + 12
            for _ in range(cnt):
                sid = struct.unpack_from('<I', raw, p)[0]
                slen = struct.unpack_from('<I', raw, p+4)[0]
                stext = raw[p+8:p+8+slen].decode('latin-1')
                subs.append(stext)
                p += 8 + slen
            return {'strref': strref, 'subs': subs}
        if ftype == 14:  # Struct
            return ('struct', doo)
        if ftype == 15:  # List
            base = self.li_off + doo
            cnt = struct.unpack_from('<I', raw, base)[0]
            indices = struct.unpack_from('<%dI' % cnt, raw, base+4)
            return ('list', list(indices))
        return ('unknown', ftype, doo)

# ---------------- RIM ----------------
class RIM:
    def __init__(self, path):
        with open(path,'rb') as f:
            self.data = f.read()
        data = self.data
        assert data[0:4] == b'RIM ', data[0:4]
        self.count = struct.unpack_from('<I', data, 12)[0]
        self.off_entries = struct.unpack_from('<I', data, 16)[0]
        self.entries = []  # (resref, restype, offset, size)
        for i in range(self.count):
            base = self.off_entries + i*32
            resref = data[base:base+16].rstrip(b'\x00').decode('latin-1').lower()
            restype = struct.unpack_from('<I', data, base+16)[0]
            resid = struct.unpack_from('<I', data, base+20)[0]
            off = struct.unpack_from('<I', data, base+24)[0]
            size = struct.unpack_from('<I', data, base+28)[0]
            self.entries.append((resref, restype, off, size))

    def read(self, resref, restype):
        for rr, rt, off, size in self.entries:
            if rr == resref.lower() and rt == restype:
                return self.data[off:off+size]
        return None

# ---------------- ERF/MOD ----------------
class ERF:
    def __init__(self, path):
        with open(path,'rb') as f:
            self.data = f.read()
        data = self.data
        sig = data[0:4]
        assert sig in (b'ERF ', b'MOD ', b'SAV ', b'HAK '), sig
        self.entrycount = struct.unpack_from('<I', data, 16)[0]
        self.off_keys = struct.unpack_from('<I', data, 24)[0]
        self.off_res = struct.unpack_from('<I', data, 28)[0]
        self.entries = []  # (resref, restype, offset, size)
        for i in range(self.entrycount):
            kbase = self.off_keys + i*24
            resref = data[kbase:kbase+16].rstrip(b'\x00').decode('latin-1').lower()
            resid = struct.unpack_from('<I', data, kbase+16)[0]
            restype = struct.unpack_from('<H', data, kbase+20)[0]
            rbase = self.off_res + i*8
            off = struct.unpack_from('<I', data, rbase)[0]
            size = struct.unpack_from('<I', data, rbase+4)[0]
            self.entries.append((resref, restype, off, size))

    def read(self, resref, restype):
        for rr, rt, off, size in self.entries:
            if rr == resref.lower() and rt == restype:
                return self.data[off:off+size]
        return None


# ---------------- streaming readers (added for the SFM KOTOR Kit) ----------------
# Same formats as BIF / ERF above, but only the tables are read up front; each resource
# is read on request with seek(). The file stays open read-only until close().

class BIFStream:
    """A BIF archive read one resource at a time. table: residx -> (offset, size, restype)."""
    def __init__(self, path):
        self.f = open(path, 'rb')
        head = self.f.read(20)
        assert head[0:4] == b'BIFF' and head[4:8] == b'V1  ', head[0:8]
        varcount, _fixed, off_var = struct.unpack_from('<III', head, 8)
        self.f.seek(off_var)
        raw = self.f.read(varcount * 16)
        self.table = {}
        for i in range(varcount):
            rid, off, size, rt = struct.unpack_from('<IIII', raw, i * 16)
            self.table[rid & 0xFFFFF] = (off, size, rt)

    def read(self, residx):
        e = self.table.get(residx)
        if e is None:
            return None
        self.f.seek(e[0])
        return self.f.read(e[1])

    def size(self, residx):
        e = self.table.get(residx)
        return e[1] if e else None

    def close(self):
        self.f.close()


class ERFStream:
    """An ERF/MOD archive (e.g. TexturePacks/swpc_tex_tpa.erf) read one resource at a time.
    entries: list of (resref lower-case, restype, offset, size), as ERF above."""
    def __init__(self, path):
        self.f = open(path, 'rb')
        head = self.f.read(32)
        assert head[0:4] in (b'ERF ', b'MOD ', b'SAV ', b'HAK '), head[0:4]
        count = struct.unpack_from('<I', head, 16)[0]
        off_keys, off_res = struct.unpack_from('<II', head, 24)
        self.f.seek(off_keys)
        keys = self.f.read(count * 24)
        self.f.seek(off_res)
        res = self.f.read(count * 8)
        self.entries = []
        for i in range(count):
            resref = keys[i*24:i*24+16].rstrip(b'\x00').decode('latin-1').lower()
            restype = struct.unpack_from('<H', keys, i*24+20)[0]
            off, size = struct.unpack_from('<II', res, i*8)
            self.entries.append((resref, restype, off, size))

    def read_at(self, off, size):
        self.f.seek(off)
        return self.f.read(size)

    def close(self):
        self.f.close()
