# -*- coding: utf-8 -*-
"""
Minimal Spine 2.1.x binary (.skel) reader/writer, enough for Darkest Dungeon flipbook skeletons.
Round-trip verified against Darkest Dungeon 1 Spine 2.1.x flipbook skeletons (see verify()).
"""
import glob
import struct
import sys


class R:
    def __init__(self, b):
        self.b, self.p = b, 0

    def byte(self):
        v = self.b[self.p]; self.p += 1; return v

    def sbyte(self):
        v = struct.unpack_from(">b", self.b, self.p)[0]; self.p += 1; return v

    def boolean(self):
        return self.byte() != 0

    def f(self):
        v = struct.unpack_from(">f", self.b, self.p)[0]; self.p += 4; return v

    def i32(self):
        v = struct.unpack_from(">i", self.b, self.p)[0]; self.p += 4; return v

    def varint(self, positive=True):
        result, shift = 0, 0
        while True:
            c = self.byte()
            result |= (c & 0x7F) << shift
            shift += 7
            if not (c & 0x80):
                break
        if not positive:
            result = (result >> 1) ^ -(result & 1)
        return result

    def string(self):
        n = self.varint()
        if n == 0:
            return None
        if n == 1:
            return ""
        n -= 1
        chars = []
        for _ in range(n):  # libgdx writes n *characters* in a modified utf8
            c = self.byte()
            if c >> 4 in (12, 13):
                c = ((c & 0x1F) << 6) | (self.byte() & 0x3F)
            elif c >> 4 == 14:
                c = ((c & 0x0F) << 12) | ((self.byte() & 0x3F) << 6) | (self.byte() & 0x3F)
            chars.append(chr(c))
        return "".join(chars)

    def raw(self, n):
        v = self.b[self.p:self.p + n]; self.p += n; return v


class W:
    def __init__(self):
        self.o = bytearray()

    def byte(self, v): self.o.append(v & 0xFF)
    def sbyte(self, v): self.o += struct.pack(">b", v)
    def boolean(self, v): self.byte(1 if v else 0)
    def f(self, v): self.o += struct.pack(">f", v)
    def i32(self, v): self.o += struct.pack(">i", v)

    def varint(self, v, positive=True):
        if not positive:
            v = (v << 1) ^ (v >> 31)
        v &= 0xFFFFFFFF
        while True:
            b = v & 0x7F
            v >>= 7
            if v:
                self.byte(b | 0x80)
            else:
                self.byte(b)
                break

    def string(self, s):
        if s is None:
            self.varint(0); return
        if s == "":
            self.varint(1); return
        self.varint(len(s) + 1)
        for ch in s:
            c = ord(ch)
            if c <= 0x7F:
                self.byte(c)
            elif c <= 0x7FF:
                self.byte(0xC0 | (c >> 6)); self.byte(0x80 | (c & 0x3F))
            else:
                self.byte(0xE0 | (c >> 12)); self.byte(0x80 | ((c >> 6) & 0x3F)); self.byte(0x80 | (c & 0x3F))


T_SCALE, T_ROTATE, T_TRANSLATE, T_ATTACHMENT, T_COLOR, T_FLIPX, T_FLIPY = range(7)
A_REGION, A_BBOX, A_MESH, A_SKINNED = 0, 1, 2, 3


def read_curve(r, frame, last):
    if last:
        return None
    t = r.byte()
    if t == 2:
        return ("bezier", r.f(), r.f(), r.f(), r.f())
    return ("stepped",) if t == 1 else ("linear",)


def write_curve(w, c, last):
    if last:
        return
    if c is None or c[0] == "linear":
        w.byte(0)
    elif c[0] == "stepped":
        w.byte(1)
    else:
        w.byte(2); [w.f(x) for x in c[1:]]


def read_attachment(r, name, nonessential):
    a = {"name": r.string()}
    a["type"] = r.byte()
    t = a["type"]
    if t == A_REGION:
        a["path"] = r.string()
        a["x"], a["y"], a["sx"], a["sy"], a["rot"], a["w"], a["h"] = [r.f() for _ in range(7)]
        a["color"] = r.i32()
    elif t == A_BBOX:
        n = r.varint(); a["verts"] = [r.f() for _ in range(n)]
    elif t == A_MESH:
        a["path"] = r.string()
        n = r.varint(); a["uvs"] = [r.f() for _ in range(n)]
        n = r.varint(); a["tris"] = [r.varint() for _ in range(n)]  # short array in 2.1: readShortArray
        raise NotImplementedError("mesh attachments not supported")
    else:
        raise NotImplementedError("attachment type %d" % t)
    return a


def write_attachment(w, a):
    w.string(a["name"]); w.byte(a["type"])
    if a["type"] == A_REGION:
        w.string(a["path"])
        for k in ("x", "y", "sx", "sy", "rot", "w", "h"):
            w.f(a[k])
        w.i32(a["color"])
    elif a["type"] == A_BBOX:
        w.varint(len(a["verts"])); [w.f(x) for x in a["verts"]]
    else:
        raise NotImplementedError


def read_skin(r, nonessential):
    n = r.varint()
    slots = []
    for _ in range(n):
        si = r.varint()
        atts = []
        for _ in range(r.varint()):
            key = r.string()
            atts.append((key, read_attachment(r, key, nonessential)))
        slots.append((si, atts))
    return slots


def write_skin(w, slots):
    w.varint(len(slots))
    for si, atts in slots:
        w.varint(si); w.varint(len(atts))
        for key, a in atts:
            w.string(key); write_attachment(w, a)


def parse(b):
    r = R(b)
    s = {"hash": r.string(), "version": r.string(), "width": r.f(), "height": r.f()}
    s["nonessential"] = ne = r.boolean()
    if ne:
        s["images"] = r.string()
    s["bones"] = []
    for _ in range(r.varint()):
        bone = {"name": r.string(), "parent": r.varint() - 1}
        bone["x"], bone["y"], bone["sx"], bone["sy"], bone["rot"], bone["len"] = [r.f() for _ in range(6)]
        bone["flipx"], bone["flipy"], bone["iscale"], bone["irot"] = [r.boolean() for _ in range(4)]
        if ne:
            bone["color"] = r.i32()
        s["bones"].append(bone)
    s["ik"] = []
    for _ in range(r.varint()):
        ik = {"name": r.string(), "bones": [r.varint() for _ in range(r.varint())], "target": r.varint(), "mix": r.f(), "bend": r.sbyte()}
        s["ik"].append(ik)
    s["slots"] = []
    for _ in range(r.varint()):
        s["slots"].append({"name": r.string(), "bone": r.varint(), "color": r.i32(), "attachment": r.string(), "additive": r.boolean()})
    s["default_skin"] = read_skin(r, ne)
    s["skins"] = []
    for _ in range(r.varint()):
        s["skins"].append((r.string(), read_skin(r, ne)))
    s["events"] = []
    for _ in range(r.varint()):
        s["events"].append((r.string(), r.varint(False), r.f(), r.string()))
    s["animations"] = []
    for _ in range(r.varint()):
        name = r.string()
        s["animations"].append(read_anim(r, name))
    if r.p != len(b):
        raise ValueError("trailing bytes: %d of %d" % (r.p, len(b)))
    return s


def read_anim(r, name):
    an = {"name": name, "slots": [], "bones": []}
    for _ in range(r.varint()):
        si = r.varint(); tls = []
        for _ in range(r.varint()):
            t = r.byte(); fc = r.varint(); frames = []
            for fi in range(fc):
                if t == T_COLOR:
                    frames.append((r.f(), r.i32(), read_curve(r, fi, fi == fc - 1)))
                elif t == T_ATTACHMENT:
                    frames.append((r.f(), r.string()))
                else:
                    raise NotImplementedError("slot timeline %d" % t)
            tls.append((t, frames))
        an["slots"].append((si, tls))
    for _ in range(r.varint()):
        bi = r.varint(); tls = []
        for _ in range(r.varint()):
            t = r.byte(); fc = r.varint(); frames = []
            for fi in range(fc):
                if t == T_ROTATE:
                    frames.append((r.f(), r.f(), read_curve(r, fi, fi == fc - 1)))
                elif t in (T_TRANSLATE, T_SCALE):
                    frames.append((r.f(), r.f(), r.f(), read_curve(r, fi, fi == fc - 1)))
                elif t in (T_FLIPX, T_FLIPY):
                    frames.append((r.f(), r.boolean()))
                else:
                    raise NotImplementedError("bone timeline %d" % t)
            tls.append((t, frames))
        an["bones"].append((bi, tls))
    # ik, ffd, draworder: only empty supported
    for what in ("ik", "ffd", "draworder"):
        n = r.varint()
        if n:
            raise NotImplementedError("%s timelines in %s" % (what, name))
    an["events"] = []
    for _ in range(r.varint()):
        t = r.f(); ei = r.varint(); iv = r.varint(False); fv = r.f()
        has = r.boolean()
        sv = r.string() if has else None
        an["events"].append((t, ei, iv, fv, has, sv))
    return an


def write_anim(w, an):
    w.string(an["name"])
    w.varint(len(an["slots"]))
    for si, tls in an["slots"]:
        w.varint(si); w.varint(len(tls))
        for t, frames in tls:
            w.byte(t); w.varint(len(frames))
            for fi, fr in enumerate(frames):
                last = fi == len(frames) - 1
                if t == T_COLOR:
                    w.f(fr[0]); w.i32(fr[1]); write_curve(w, fr[2], last)
                elif t == T_ATTACHMENT:
                    w.f(fr[0]); w.string(fr[1])
    w.varint(len(an["bones"]))
    for bi, tls in an["bones"]:
        w.varint(bi); w.varint(len(tls))
        for t, frames in tls:
            w.byte(t); w.varint(len(frames))
            for fi, fr in enumerate(frames):
                last = fi == len(frames) - 1
                if t == T_ROTATE:
                    w.f(fr[0]); w.f(fr[1]); write_curve(w, fr[2], last)
                elif t in (T_TRANSLATE, T_SCALE):
                    w.f(fr[0]); w.f(fr[1]); w.f(fr[2]); write_curve(w, fr[3], last)
                else:
                    w.f(fr[0]); w.boolean(fr[1])
    for _ in range(3):
        w.varint(0)
    ev = an.get("events", [])
    w.varint(len(ev))
    for t, ei, iv, fv, has, sv in ev:
        w.f(t); w.varint(ei); w.varint(iv, False); w.f(fv); w.boolean(has)
        if has:
            w.string(sv)


def dump(s):
    w = W()
    w.string(s["hash"]); w.string(s["version"]); w.f(s["width"]); w.f(s["height"])
    w.boolean(s["nonessential"])
    if s["nonessential"]:
        w.string(s["images"])
    w.varint(len(s["bones"]))
    for b in s["bones"]:
        w.string(b["name"]); w.varint(b["parent"] + 1)
        for k in ("x", "y", "sx", "sy", "rot", "len"):
            w.f(b[k])
        for k in ("flipx", "flipy", "iscale", "irot"):
            w.boolean(b[k])
        if s["nonessential"]:
            w.i32(b["color"])
    w.varint(len(s["ik"]))
    for ik in s["ik"]:
        w.string(ik["name"]); w.varint(len(ik["bones"])); [w.varint(x) for x in ik["bones"]]
        w.varint(ik["target"]); w.f(ik["mix"]); w.sbyte(ik["bend"])
    w.varint(len(s["slots"]))
    for sl in s["slots"]:
        w.string(sl["name"]); w.varint(sl["bone"]); w.i32(sl["color"]); w.string(sl["attachment"]); w.boolean(sl["additive"])
    write_skin(w, s["default_skin"])
    w.varint(len(s["skins"]))
    for name, sk in s["skins"]:
        w.string(name); write_skin(w, sk)
    w.varint(len(s["events"]))
    for e in s["events"]:
        w.string(e[0]); w.varint(e[1], False); w.f(e[2]); w.string(e[3])
    w.varint(len(s["animations"]))
    for an in s["animations"]:
        write_anim(w, an)
    return bytes(w.o)


def verify(paths):
    ok = bad = 0
    for p in paths:
        with open(p, "rb") as fh:
            b = fh.read()
        try:
            s = parse(b)
            if dump(s) == b:
                ok += 1
            else:
                bad += 1; print("MISMATCH", p)
        except Exception as ex:  # noqa
            bad += 1; print("FAIL", p, ex)
    print("roundtrip ok=%d bad=%d" % (ok, bad))
    return ok, bad


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        stream = sys.stdout if (len(sys.argv) >= 2 and sys.argv[1] in ("-h", "--help")) else sys.stderr
        print("Usage: python scripts/spine21.py <skel_or_glob> [...]", file=stream)
        sys.exit(0 if (len(sys.argv) >= 2 and sys.argv[1] in ("-h", "--help")) else 2)
    files = []
    for pat in sys.argv[1:]:
        files += glob.glob(pat, recursive=True)
    if not files:
        print("No .skel files matched the provided path(s)/glob(s).", file=sys.stderr)
        sys.exit(1)
    _, bad = verify(files)
    sys.exit(1 if bad else 0)
