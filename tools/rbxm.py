"""Minimal reader for Roblox binary model files (.rbxm / .rbxl).

    tree = read_rbxm(path)   -> list of root Instances
    Instance: .cls, .props (dict), .children, .parent

Only the property types needed for animations and rigs are decoded (strings,
bools, numbers, enums, references, Vector3, CFrame, Color3); the rest are
skipped. Format: https://dom.rojo.space/binary.html
"""
import struct

import lz4.block


class Instance:
    def __init__(self, cls, ref):
        self.cls, self.ref = cls, ref
        self.props = {}
        self.children = []
        self.parent = None

    @property
    def name(self):
        return self.props.get("Name", "")

    def find(self, cls=None, name=None):
        for c in self.children:
            if (cls is None or c.cls == cls) and (name is None or c.name == name):
                return c
        return None

    def descendants(self):
        for c in self.children:
            yield c
            yield from c.descendants()

    def __repr__(self):
        return f"<{self.cls} {self.name!r}>"


def _untransform_i32(u):
    return (u >> 1) ^ -(u & 1)


def _interleaved(data, pos, count, width):
    """`count` values of `width` bytes stored byte-plane by byte-plane (big endian)."""
    planes = [data[pos + i * count: pos + (i + 1) * count] for i in range(width)]
    out = []
    for n in range(count):
        v = 0
        for i in range(width):
            v = (v << 8) | planes[i][n]
        out.append(v)
    return out, pos + width * count


def _i32s(data, pos, count):
    raw, pos = _interleaved(data, pos, count, 4)
    return [_untransform_i32(u) for u in raw], pos


def _f32s(data, pos, count):
    raw, pos = _interleaved(data, pos, count, 4)
    out = []
    for u in raw:
        u = ((u >> 1) | ((u & 1) << 31)) & 0xFFFFFFFF   # roblox float: sign bit moved to the end
        out.append(struct.unpack(">f", u.to_bytes(4, "big"))[0])
    return out, pos


def _refs(data, pos, count):
    vals, pos = _i32s(data, pos, count)
    out, acc = [], 0
    for v in vals:
        acc += v
        out.append(acc)
    return out, pos


def _string(data, pos):
    n = struct.unpack_from("<I", data, pos)[0]
    return data[pos + 4: pos + 4 + n], pos + 4 + n


# rotation ids for the compressed CFrame form
def _special_rotation(rid):
    rid -= 1
    axes = [(1, 0, 0), (0, 1, 0), (0, 0, 1), (-1, 0, 0), (0, -1, 0), (0, 0, -1)]
    right, up = axes[rid // 6], axes[rid % 6]
    back = (right[1] * up[2] - right[2] * up[1], right[2] * up[0] - right[0] * up[2], right[0] * up[1] - right[1] * up[0])
    # rows of the rotation matrix: columns are right, up, back
    return [right[0], up[0], back[0], right[1], up[1], back[1], right[2], up[2], back[2]]


def _decode_prop(type_id, data, pos, count):
    if type_id == 0x01:                       # String
        out = []
        for _ in range(count):
            s, pos = _string(data, pos)
            try:
                out.append(s.decode("utf-8"))
            except UnicodeDecodeError:
                out.append(s)
        return out
    if type_id == 0x02:                       # Bool
        return [b != 0 for b in data[pos: pos + count]]
    if type_id == 0x03:                       # Int32
        return _i32s(data, pos, count)[0]
    if type_id == 0x04:                       # Float32
        return _f32s(data, pos, count)[0]
    if type_id == 0x05:                       # Float64
        return list(struct.unpack_from(f"<{count}d", data, pos))
    if type_id == 0x0C:                       # Color3
        r, pos = _f32s(data, pos, count)
        g, pos = _f32s(data, pos, count)
        b, pos = _f32s(data, pos, count)
        return list(zip(r, g, b))
    if type_id == 0x0E:                       # Vector3
        x, pos = _f32s(data, pos, count)
        y, pos = _f32s(data, pos, count)
        z, pos = _f32s(data, pos, count)
        return list(zip(x, y, z))
    if type_id in (0x10, 0x11):               # CFrame, Quaternion CFrame
        rots = []
        for _ in range(count):
            rid = data[pos]
            pos += 1
            if rid == 0:
                if type_id == 0x10:
                    rots.append(list(struct.unpack_from("<9f", data, pos)))
                    pos += 36
                else:
                    qx, qy, qz, qw = struct.unpack_from("<4f", data, pos)
                    pos += 16
                    rots.append(_quat_matrix(qx, qy, qz, qw))
            else:
                rots.append(_special_rotation(rid))
        x, pos = _f32s(data, pos, count)
        y, pos = _f32s(data, pos, count)
        z, pos = _f32s(data, pos, count)
        return [{"p": (x[i], y[i], z[i]), "r": rots[i]} for i in range(count)]
    if type_id == 0x12:                       # Enum
        raw, _ = _interleaved(data, pos, count, 4)
        return raw
    if type_id == 0x13:                       # Referent
        return _refs(data, pos, count)[0]
    return None


def _quat_matrix(x, y, z, w):
    return [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w),
            2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
            2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]


def read_rbxm(path):
    data = open(path, "rb").read()
    if not data.startswith(b"<roblox!\x89\xff\r\n\x1a\n"):
        raise ValueError("not a binary roblox file")
    pos = 32
    classes, insts = {}, {}
    parents = []
    while pos < len(data):
        name = data[pos: pos + 4]
        clen, ulen = struct.unpack_from("<II", data, pos + 4)
        pos += 16
        if clen == 0:
            chunk = data[pos: pos + ulen]
            pos += ulen
        else:
            raw = data[pos: pos + clen]
            pos += clen
            if raw[:4] == b"\x28\xb5\x2f\xfd":
                raise ValueError("zstd-compressed chunks aren't supported")
            chunk = lz4.block.decompress(raw, uncompressed_size=ulen)
        if name == b"INST":
            cid = struct.unpack_from("<I", chunk, 0)[0]
            cname, p = _string(chunk, 4)
            p += 1                                         # object format
            n = struct.unpack_from("<I", chunk, p)[0]
            refs, p = _refs(chunk, p + 4, n)
            classes[cid] = (cname.decode(), refs)
            for r in refs:
                insts[r] = Instance(cname.decode(), r)
        elif name == b"PROP":
            cid = struct.unpack_from("<I", chunk, 0)[0]
            pname, p = _string(chunk, 4)
            type_id = chunk[p]
            refs = classes[cid][1]
            vals = _decode_prop(type_id, chunk, p + 1, len(refs))
            if vals is not None:
                for r, v in zip(refs, vals):
                    insts[r].props[pname.decode()] = v
        elif name == b"PRNT":
            n = struct.unpack_from("<I", chunk, 1)[0]
            kids, p = _refs(chunk, 5, n)
            pars, p = _refs(chunk, p, n)
            parents = list(zip(kids, pars))
        elif name == b"END\x00":
            break
    roots = []
    for kid, par in parents:
        inst = insts[kid]
        if par in insts:
            inst.parent = insts[par]
            insts[par].children.append(inst)
        else:
            roots.append(inst)
    return roots


def dump(inst, depth=0, props=False):
    print("  " * depth + repr(inst))
    if props:
        for k, v in inst.props.items():
            if k not in ("Name",):
                print("  " * depth + f"    .{k} = {v!r}"[:160])
    for c in inst.children:
        dump(c, depth + 1, props)


if __name__ == "__main__":
    import sys
    for root in read_rbxm(sys.argv[1]):
        dump(root, props="-p" in sys.argv)
