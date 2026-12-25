#!/usr/bin/env python3
"""Write a tiny VRM 1.0 avatar (a skin body and a cotton shirt) for the loader test.  make_vrm.py out.vrm"""
import json, struct, sys, zlib

BONES = [("hips", None, (0, 1, 0)), ("spine", "hips", (0, .1, 0)), ("chest", "spine", (0, .12, 0)),
         ("neck", "chest", (0, .22, 0)), ("head", "neck", (0, .08, 0))]
for s, x in (("left", 1), ("right", -1)):
    BONES += [(s + "UpperLeg", "hips", (.09 * x, -.05, 0)), (s + "LowerLeg", s + "UpperLeg", (0, -.42, 0)),
              (s + "Foot", s + "LowerLeg", (0, -.42, 0)), (s + "Shoulder", "chest", (.03 * x, .18, 0)),
              (s + "UpperArm", s + "Shoulder", (.1 * x, 0, 0)), (s + "LowerArm", s + "UpperArm", (.24 * x, 0, 0)),
              (s + "Hand", s + "LowerArm", (.22 * x, 0, 0))]
idx = {b[0]: i for i, b in enumerate(BONES)}
world = {}
for n, p, t in BONES:
    world[n] = tuple(a + b for a, b in zip(t, world[p] if p else (0, 0, 0)))


def png(rgb, n=128):
    rows = b"".join(b"\0" + bytes(c for x in range(n) for c in (*(max(0, v - ((x ^ y) & 15)) for v in rgb), 255))
                    for y in range(n))
    ch = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return (b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 6, 0, 0, 0))
            + ch(b"IDAT", zlib.compress(rows)) + ch(b"IEND", b""))


blob, views, acc = b"", [], []


def view(d):
    global blob
    blob += bytes(-len(blob) % 4)
    views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(d)})
    blob += d
    return len(views) - 1


def accessor(d, comp, typ, count, **k):
    acc.append({"bufferView": view(d), "componentType": comp, "type": typ, "count": count, **k})
    return len(acc) - 1


def prim(names, size, mat):
    """One small box around each named bone."""
    P, N, U, J, W, I = [], [], [], [], [], []
    for k, n in enumerate(names):
        c = world[n]
        for ax in range(3):
            for sg in (-1, 1):
                o = len(P)
                for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                    q = [0, 0, 0]
                    q[ax], q[(ax + 1) % 3], q[(ax + 2) % 3] = sg, u, v
                    P.append([a + b * size for a, b in zip(c, q)])
                    N.append([sg * (i == ax) for i in range(3)])
                    U.append([(k + (u + 1) / 2) / len(names), (v + 1) / 2])
                    J.append([idx[n], 0, 0, 0])
                    W.append([1, 0, 0, 0])
                I += [o, o + 1, o + 2, o, o + 2, o + 3] if sg > 0 else [o, o + 2, o + 1, o, o + 3, o + 2]
    f = lambda a: b"".join(struct.pack("<%df" % len(r), *r) for r in a)
    return {"attributes": {
                "POSITION": accessor(f(P), 5126, "VEC3", len(P), min=[min(c) for c in zip(*P)], max=[max(c) for c in zip(*P)]),
                "NORMAL": accessor(f(N), 5126, "VEC3", len(N)), "TEXCOORD_0": accessor(f(U), 5126, "VEC2", len(U)),
                "JOINTS_0": accessor(b"".join(struct.pack("<4H", *j) for j in J), 5123, "VEC4", len(J)),
                "WEIGHTS_0": accessor(f(W), 5126, "VEC4", len(W))},
            "indices": accessor(struct.pack("<%dI" % len(I), *I), 5125, "SCALAR", len(I)), "material": mat}


names = [b[0] for b in BONES]
prims = [prim(names, .04, 0),
         prim([n for n in names if "Foot" not in n and "Hand" not in n and n not in ("neck", "head")], .05, 1)]
ibm = b"".join(struct.pack("<16f", 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, *(-v for v in world[n]), 1) for n in names)
nodes = []
for n, _, t in BONES:
    kids = [idx[c[0]] for c in BONES if c[1] == n]
    nodes.append({"name": n, "translation": list(t), **({"children": kids} if kids else {})})
nodes.append({"name": "Body", "mesh": 0, "skin": 0})
mat = lambda name, t: {"name": name, "pbrMetallicRoughness": {"baseColorTexture": {"index": t}}}
g = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0, len(BONES)]}], "nodes": nodes,
     "meshes": [{"name": "Body", "primitives": prims}],
     "skins": [{"joints": list(range(len(BONES))), "inverseBindMatrices": accessor(ibm, 5126, "MAT4", len(BONES))}],
     "materials": [mat("N00_000_00_Body_00_SKIN (Instance)", 0), mat("N00_002_01_Tops_01_CLOTH (Instance)", 1)],
     "textures": [{"source": 0, "sampler": 0}, {"source": 1, "sampler": 0}], "samplers": [{}],
     "images": [{"name": n, "mimeType": "image/png", "bufferView": view(png(c))}
                for n, c in (("body", (230, 190, 170)), ("shirt", (60, 90, 200)))],
     "extensionsUsed": ["VRMC_vrm"],
     "extensions": {"VRMC_vrm": {
         "specVersion": "1.0",
         "meta": {"name": "test", "authors": ["test"], "licenseUrl": "https://vrm.dev/licenses/1.0/"},
         "humanoid": {"humanBones": {n: {"node": idx[n]} for n in names}}}}}
blob += bytes(-len(blob) % 4)
g["buffers"], g["bufferViews"], g["accessors"] = [{"byteLength": len(blob)}], views, acc
j = json.dumps(g).encode()
j += b" " * (-len(j) % 4)
with open(sys.argv[1], "wb") as out:
    out.write(struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(j) + 8 + len(blob)))
    out.write(struct.pack("<I4s", len(j), b"JSON") + j + struct.pack("<I4s", len(blob), b"BIN\0") + blob)
