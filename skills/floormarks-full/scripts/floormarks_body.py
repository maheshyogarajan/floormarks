"""Floormarks, full version: solid 3D bodies seen from the shot's own camera.

For the start and end of each clip it writes the picture, a depth image, a pose image (OpenPose colours)
and a mask with one flat colour per person. Between them it fills in the movement.

The mannequin comes from assets/body_kit.glb. Any other solid (a car, stairs, a bed) can be written as a
"shape" in the scene file, in Sculta's short language. Sculta is a separate program with its own licence;
it is only started when a scene has a shape that has not been built before.
"""
import functools
import hashlib
import json
import math
import os
import re
import shlex
import shutil
import struct
import subprocess
from array import array

import floormarks as fm
import floormarks_pose as fp
from floormarks_pose import add, across, cross, dot, size, unit

SCULTA = "sculta-3d@0.5.0"
KIT = os.path.join(os.path.dirname(fm.HERE), "assets", "body_kit.glb")
LIMBS = ((1, 2), (1, 5), (2, 3), (3, 4), (5, 6), (6, 7), (1, 8), (8, 9), (9, 10), (1, 11), (11, 12), (12, 13), (1, 0), (0, 14), (14, 16), (0, 15), (15, 17))
RAINBOW = ((255, 0, 0), (255, 85, 0), (255, 170, 0), (255, 255, 0), (170, 255, 0), (85, 255, 0), (0, 255, 0), (0, 255, 85), (0, 255, 170),
           (0, 255, 255), (0, 170, 255), (0, 85, 255), (0, 0, 255), (85, 0, 255), (170, 0, 255), (255, 0, 255), (255, 0, 170), (255, 0, 85))
_kit = None


def options(p):
    p.add_argument("--guide", type=float, metavar="FPS", help="for a moving camera: also write the empty set as the camera sees it, as numbered frames and as guide.mp4 if ffmpeg is installed")
    p.add_argument("--motion", type=float, metavar="FPS", help="the same with the people drawn in every moment, as motion.mp4. Exact, but video models copy its stiffness")
    p.add_argument("--glb", action="store_true", help="also write each start and end as a .glb file for other 3D programs")
    p.add_argument("--shapes", action="store_true", help="let npx fetch Sculta from npm (about 3.4 MB, once) to build the special shapes in this scene")


# ---------------------------------------------------------------- 3D files

def read_glb(path):
    """Named parts of a .glb: points, normals, triangles, colour (None if it has none). Turned so that z is up."""
    with open(path, "rb") as f:
        raw = f.read()
    fm.need(raw[:4] == b"glTF", "%s is not a .glb file" % path)
    n = struct.unpack_from("<I", raw, 12)[0]
    doc, data = json.loads(raw[20:20 + n].decode("utf-8")), raw[20 + n + 8:]

    def values(i):
        acc = doc["accessors"][i]
        view = doc["bufferViews"][acc["bufferView"]]
        code, width = {5121: ("B", 1), 5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4)}[acc["componentType"]]
        per = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[acc["type"]]
        at, step = view.get("byteOffset", 0) + acc.get("byteOffset", 0), view.get("byteStride") or width * per
        rows = [struct.unpack_from("<%d%s" % (per, code), data, at + k * step) for k in range(acc["count"])]
        return [r[0] for r in rows] if per == 1 else rows

    parts = {}

    def visit(i, move, big):    # a part that is another one stretched comes with a scale of its own
        node = doc["nodes"][i]
        own = node.get("scale", (1, 1, 1))
        fm.need("matrix" not in node and node.get("rotation", [0, 0, 0, 1])[:3] == [0, 0, 0] and min(own) > 0,
                "%s has turned or mirrored parts, which are not supported here" % path)
        move = tuple(a + s * b for a, s, b in zip(move, big, node.get("translation", (0, 0, 0))))
        big = tuple(a * b for a, b in zip(big, own))
        if "mesh" in node:
            for prim in doc["meshes"][node["mesh"]]["primitives"]:
                pts = [(p[0] * big[0] + move[0], -p[2] * big[2] - move[2], p[1] * big[1] + move[1]) for p in values(prim["attributes"]["POSITION"])]
                idx = values(prim["indices"]) if "indices" in prim else list(range(len(pts)))
                tris = list(zip(idx[0::3], idx[1::3], idx[2::3]))
                if "NORMAL" in prim["attributes"]:
                    nor = [(p[0], -p[2], p[1]) if big == (1, 1, 1) else unit((p[0] / big[0], -p[2] / big[2], p[1] / big[1])) for p in values(prim["attributes"]["NORMAL"])]
                else:
                    pts, nor, tris = flat_normals(pts, tris)
                colour = None
                if "material" in prim:
                    base = doc["materials"][prim["material"]].get("pbrMetallicRoughness", {}).get("baseColorFactor", [1, 1, 1, 1])
                    colour = tuple(int(255 * max(0.0, min(1.0, c)) ** (1 / 2.2) + 0.5) for c in base[:3])
                name = node.get("name") or "part%d" % i
                while name in parts:
                    name += "_"
                parts[name] = (pts, nor, tris, colour)
        for k in node.get("children", ()):
            visit(k, move, big)
    for root in doc["scenes"][doc.get("scene", 0)]["nodes"]:
        visit(root, (0.0, 0.0, 0.0), (1, 1, 1))
    return parts


def flat_normals(pts, tris):
    p2, n2 = [], []
    for a, b, c in tris:
        n = unit(cross(add(pts[b], pts[a], -1), add(pts[c], pts[a], -1)))
        p2 += [pts[a], pts[b], pts[c]]
        n2 += [n] * 3
    return p2, n2, [(i, i + 1, i + 2) for i in range(0, len(p2), 3)]


def write_glb(path, meshes):
    """meshes: (name, points, normals, triangles, colour)."""
    blob, views, accs, mats, nodes, out = bytearray(), [], [], [], [], []

    def put(data, kind, count, comp, target, **more):
        while len(blob) % 4:
            blob.append(0)
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data), "target": target})
        blob.extend(data)
        accs.append(dict(bufferView=len(views) - 1, componentType=comp, count=count, type=kind, **more))
        return len(accs) - 1
    for name, pts, nor, tris, colour in meshes:
        turned = [(p[0], p[2], -p[1]) for p in pts]
        pos = put(b"".join(struct.pack("<3f", *p) for p in turned), "VEC3", len(pts), 5126, 34962,
                  min=[min(p[k] for p in turned) for k in range(3)], max=[max(p[k] for p in turned) for k in range(3)])
        nrm = put(b"".join(struct.pack("<3f", p[0], p[2], -p[1]) for p in nor), "VEC3", len(nor), 5126, 34962)
        idx = put(b"".join(struct.pack("<3I", *t) for t in tris), "SCALAR", len(tris) * 3, 5125, 34963)
        mats.append({"name": name, "pbrMetallicRoughness": {"baseColorFactor": [round((c / 255.0) ** 2.2, 4) for c in colour] + [1], "metallicFactor": 0, "roughnessFactor": 0.8}})
        out.append({"name": name, "primitives": [{"attributes": {"POSITION": pos, "NORMAL": nrm}, "indices": idx, "material": len(mats) - 1}]})
        nodes.append({"name": name, "mesh": len(out) - 1})
    while len(blob) % 4:
        blob.append(0)
    doc = json.dumps({"asset": {"version": "2.0", "generator": "floormarks"}, "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes,
                      "meshes": out, "materials": mats, "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}, separators=(",", ":")).encode()
    doc += b" " * (-len(doc) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(doc) + len(blob)) + struct.pack("<I4s", len(doc), b"JSON") + doc + struct.pack("<I4s", len(blob), b"BIN\0") + bytes(blob))


# ---------------------------------------------------------------- solids

def placed(part, origin, x, y, z, sx, sy, sz):
    """A part put in place: its own x, y, z axes laid along the ones given."""
    pts, nor, tris, colour = part
    ax, ay, az = tuple(c * sx for c in x), tuple(c * sy for c in y), tuple(c * sz for c in z)
    new = [(origin[0] + p[0] * ax[0] + p[1] * ay[0] + p[2] * az[0], origin[1] + p[0] * ax[1] + p[1] * ay[1] + p[2] * az[1],
            origin[2] + p[0] * ax[2] + p[1] * ay[2] + p[2] * az[2]) for p in pts]
    turned = [(n[0] * x[0] + n[1] * y[0] + n[2] * z[0], n[0] * x[1] + n[1] * y[1] + n[2] * z[1], n[0] * x[2] + n[1] * y[2] + n[2] * z[2]) for n in nor]
    return new, turned, tris, colour


def body(scene, who, st, given=None, extra=0.0):
    """One person as solid parts: (part name, points, normals, triangles, colour)."""
    global _kit
    if _kit is None:
        _kit = read_glb(KIT)
    b, colour, out = fp.joints(scene, who, st, given, extra), scene.people[who]["color"], []
    j, h, w, chest, torso, side_ = b["joints"], b["height"], b["wide"], b["chest"], b["torso"], b["side"]
    tint = {"head": 1.62, "neck": 1.55, "hand": 1.55, "hair": 0.38, "foot": 0.5, "thigh": 0.78, "shin": 0.78, "pelvis": 0.78}

    def put(part, name, origin, along, front, thick=w):
        x = unit(cross(front, along))
        c = (24, 26, 30) if part == "eyes" else fm.shade(colour, tint.get(part, 1.0))
        out.append((name,) + placed(_kit[part], origin, x, front, along, h * thick, h * thick, h)[:3] + (c,))
    put("pelvis", "pelvis", j["hips"], torso, chest)
    put("chest", "chest", j["hips"], torso, chest)
    up = unit(add(j["head"], j["neck"], -1))
    put("neck", "neck", j["neck"], up, across(chest, up, side_))
    for part in ("head", "hair", "eyes"):
        put(part, part, j["head"], b["crown"], b["face"], 1.0)
    for k in ("left", "right"):
        for part, a, z in (("upper_arm", "shoulder", "elbow"), ("forearm", "elbow", "wrist"), ("hand", "wrist", "hand"), ("thigh", "hip", "knee"), ("shin", "knee", "ankle")):
            p, along = j[k + "_" + a], unit(add(j[k + "_" + z], j[k + "_" + a], -1))
            put(part, k + "_" + part, p, along, across(chest, along, torso), w if part != "hand" else 1.0)
        shin = unit(add(j[k + "_ankle"], j[k + "_knee"], -1))
        toe = unit(add(add(j[k + "_toe"], j[k + "_ankle"], -1), shin, -0.02 * h))
        put("foot", k + "_foot", j[k + "_ankle"], across(tuple(-c for c in shin), toe, torso), toe, 1.0)
    return out


def box_mesh(t):
    base, z = fm.corners(t), t["base"]
    lo, hi = [p + (z,) for p in base], [p + (z + t["height"],) for p in base]
    pts = lo + hi
    quads = ((3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))
    return flat_normals(pts, [t_ for q in quads for t_ in ((q[0], q[1], q[2]), (q[0], q[2], q[3]))])


def hull(faces):
    """A closed shape from its faces, each a flat ring of points. Every face is turned so that it looks outward."""
    every = [p for f in faces for p in f]
    mid, pts, tris = tuple(sum(p[k] for p in every) / len(every) for k in range(3)), [], []
    for f in faces:
        out, way = cross(add(f[1], f[0], -1), add(f[2], f[0], -1)), add(f[0], mid, -1)
        n, f = len(pts), f if sum(a * b for a, b in zip(out, way)) >= 0 else f[::-1]
        pts += f
        tris += [(n, n + i, n + i + 1) for i in range(1, len(f) - 1)]
    return flat_normals(pts, tris)


def prism(outline, half):
    """The side view of something, (y, z) for each corner, pulled out to both sides. half gives half the width at a corner."""
    a, b = ([(k * half(y, z), y, z) for y, z in outline] for k in (-1, 1))
    n = len(outline)
    return hull([a, b] + [[a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]] for i in range(n)])


def plate(ring, out=0.012):
    """A thin panel, such as a window or a lamp, laid on something that is already there."""
    n = unit(cross(add(ring[1], ring[0], -1), add(ring[2], ring[0], -1)))
    return hull([ring, [add(p, n, out) for p in ring]] + [[ring[i], ring[(i + 1) % len(ring)], add(ring[(i + 1) % len(ring)], n, out), add(ring[i], n, out)] for i in range(len(ring))])


# The side view of each kind of car, as shares of its length and height: the body, the cabin above it, and its windows from front to back.
CARS = {
    "saloon": ([(-0.49, 0.17), (0.485, 0.17), (0.5, 0.25), (0.5, 0.4), (0.47, 0.5), (0.33, 0.585), (0.185, 0.63), (-0.3, 0.665), (-0.46, 0.655), (-0.495, 0.6), (-0.5, 0.3)],
               [(0.185, 0.62), (-0.02, 0.955), (-0.1, 0.995), (-0.22, 0.99), (-0.385, 0.65)], ((0.135, -0.085, 0.0, -0.085), (-0.105, -0.3, -0.105, -0.215))),
    "suv": ([(-0.49, 0.19), (0.485, 0.19), (0.5, 0.27), (0.5, 0.45), (0.475, 0.53), (0.33, 0.575), (0.17, 0.6), (-0.4, 0.625), (-0.49, 0.6), (-0.5, 0.3)],
            [(0.17, 0.59), (0.0, 0.95), (-0.08, 0.995), (-0.4, 0.985), (-0.485, 0.61)], ((0.125, -0.08, 0.02, -0.08), (-0.1, -0.27, -0.1, -0.27), (-0.29, -0.44, -0.29, -0.405))),
    "van": ([(-0.495, 0.12), (0.485, 0.12), (0.5, 0.2), (0.5, 0.32), (0.47, 0.41), (0.34, 0.47), (-0.5, 0.47)],
            [(0.34, 0.465), (0.19, 0.95), (0.13, 1.0), (-0.48, 1.0), (-0.5, 0.96), (-0.5, 0.465)], ((0.275, 0.05, 0.17, 0.05),)),
}


def car_parts(t):
    """A plain car in its own axes, with the front along y. A video model copies the shape it is shown, so it has the lines of a real one.
    Pale lamps are in front and red ones behind."""
    (w, d), h, colour = t["size"], t["height"], t["color"]
    kind, belt, _, _ = fm.car_kind(t)
    low, high, panes = CARS[kind]
    side = lambda pts: [(y * d, z * h) for y, z in pts]
    lean = 0.1 if kind == "van" else 0.2
    half = lambda y, z: w / 2 * (1 - 0.05 * z / h)       # one flat panel on each side
    cabin = lambda y, z: w / 2 * (0.93 - lean * max(0.0, z / h - belt) / (1 - belt))
    dark, seam = (32, 35, 40), tuple(int(c * 0.55) for c in colour)
    out = [("body", prism(side(low), half), colour), ("cabin", prism(side(high), cabin), colour)]
    zb, zt = (belt + 0.035) * h, (0.93 if kind != "van" else 0.88) * h
    on = lambda k, y, z: (k * (cabin(y, z) + 0.002), y, z)
    for k, name in ((-1, "left"), (1, "right")):
        for i, (f0, b0, f1, b1) in enumerate(panes):
            ring = [on(k, f0 * d, zb), on(k, b0 * d, zb), on(k, b1 * d, zt), on(k, f1 * d, zt)]
            out.append(("window_%s_%d" % (name, i), plate(ring if k < 0 else ring[::-1]), fm.GLASS))
        for y in (0.13, -0.095, -0.3) if kind != "van" else (0.28, 0.03):
            ring = [(k * (half(y * d, z * h) + 0.001), (y + e) * d, z * h) for e, z in ((0.0015, 0.24), (-0.0015, 0.24), (-0.0015, belt - 0.02), (0.0015, belt - 0.02))]
            out.append(("seam_%s_%g" % (name, y), plate(ring if k < 0 else ring[::-1], 0.004), seam))
        r = (0.225 if kind != "van" else 0.145) * h
        for y, end in ((0.31 * d, "front"), (-0.29 * d, "back")):
            for part, size_, x0, x1, tint in (("arch", r * 1.16, 0.4 * w, 0.4995 * w, dark), ("wheel", r, 0.38 * w, 0.505 * w, (22, 24, 28)), ("rim", r * 0.62, 0.4 * w, 0.51 * w, (165, 170, 178)), ("hub", r * 0.2, 0.4 * w, 0.514 * w, (90, 94, 100))):
                turn = [(math.cos(i * math.pi / 10), math.sin(i * math.pi / 10)) for i in range(20)]
                a, b = ([(k * x, y + p * size_, max(0.0, r + q * size_)) for p, q in turn] for x in (x0, x1))
                out.append(("%s_%s_%s" % (part, end, name), hull([a, b] + [[a[i], a[(i + 1) % 20], b[(i + 1) % 20], b[i]] for i in range(20)]), tint))
        x0, x1 = k * 0.225 * w, k * 0.42 * w
        for y, z0, z1, end in ((0.5, 0.42, 0.49, "front"), (-0.5, 0.45, 0.56, "back")) if kind != "van" else ((0.5, 0.27, 0.34, "front"), (-0.5, 0.3, 0.42, "back")):
            ring = [(x0, y * d * 1.001, z0 * h), (x1, y * d * 0.997, z0 * h), (x1, y * d * (0.975 if y > 0 else 0.99), z1 * h), (x0, y * d * (0.985 if y > 0 else 0.995), z1 * h)]
            out.append(("lamp_%s_%s" % (end, name), plate(ring if (y > 0) != (k > 0) else ring[::-1], 0.03), fm.LAMPS[1 if y > 0 else -1]))
        if kind != "van" or k:
            y, z = (panes[0][0] - 0.01) * d, zb + 0.03 * h
            out.append(("mirror_" + name, prism([(y - 0.05, z), (y + 0.06, z), (y + 0.06, z + 0.13), (y - 0.05, z + 0.15)], lambda y_, z_: 0.09), colour))
            name_, (p, n, tr, col) = out[-1][0], out[-1][1] + (None,)
            out[-1] = (name_, ([(q[0] + k * (cabin(y, z) + 0.13), q[1], q[2]) for q in p], n, tr), colour)
    (y0, z0), (y1, z1) = side(high)[0], side(high)[1]
    f = lambda y, z, m: (m * cabin(y, z) * 0.93, y, z)
    mix = lambda p, q, k: (p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k)
    a, b = mix((y0, z0), (y1, z1), 0.07), mix((y0, z0), (y1, z1), 0.95)
    out.append(("windscreen", plate([f(*a, -1), f(*a, 1), f(*b, 1), f(*b, -1)][::-1]), fm.GLASS))
    a, b = mix(side(high)[-1], side(high)[-2], 0.12), mix(side(high)[-1], side(high)[-2], 0.9)
    out.append(("back_window", plate([f(*a, -1), f(*a, 1), f(*b, 1), f(*b, -1)] if kind != "van" else [(-0.4 * w, -0.5 * d, 0.55 * h), (0.4 * w, -0.5 * d, 0.55 * h), (0.38 * w, -0.5 * d, 0.88 * h), (-0.38 * w, -0.5 * d, 0.88 * h)]), fm.GLASS))
    zg = (0.3, 0.4) if kind != "van" else (0.2, 0.27)
    out.append(("grille", plate([(-0.3 * w, 0.5 * d, zg[0] * h), (0.3 * w, 0.5 * d, zg[0] * h), (0.3 * w, 0.5 * d, zg[1] * h), (-0.3 * w, 0.5 * d, zg[1] * h)][::-1], 0.015), dark))
    out.append(("number_plate", plate([(-0.26, -0.5 * d, 0.33 * h), (0.26, -0.5 * d, 0.33 * h), (0.26, -0.5 * d, 0.33 * h + 0.11), (-0.26, -0.5 * d, 0.33 * h + 0.11)], 0.012), (225, 226, 220)))
    return out


def sculta_command():
    """How to start Sculta on this computer, or None."""
    if os.environ.get("FLOORMARKS_SCULTA"):
        return shlex.split(os.environ["FLOORMARKS_SCULTA"], posix=os.name != "nt")
    if shutil.which("sculta"):
        return [shutil.which("sculta")]
    return [shutil.which("npx"), "-y", SCULTA] if shutil.which("npx") else None


def names_a_file(text):
    """Sculta can read files (load, import, a texture, a font). Every one of those needs a file name between quotes,
    so plain words are the only thing allowed between quotes: any quote mark that is left without them, comments aside, is refused."""
    code = re.sub(r"#[^\n]*", "", text)
    return re.search(r"\b(load|import|include)", text) or re.search("[\"'`]", re.sub(r"\"[\w +\-]*\"|'[\w +\-]*'", "", code))


def shape_parts(key, t, folder, say, fetch):
    """Build a thing's own shape with Sculta. The result is kept, so it is only built once.
    Scene files are passed from person to person, so nothing is fetched from the internet unless fetch says so."""
    text = "\n".join(t["shape"]) if isinstance(t["shape"], list) else str(t["shape"])
    if not any(line.split("#")[0].strip()[:1] != "_" and "=" in line.split("(")[0] for line in text.splitlines()):
        text = "thing = " + text
    fm.need(not names_a_file(text), "things.%s.shape: a shape may not read files, because scene files are passed from person to person. "
            "Leave out load, import and include, and use only letters, digits, spaces, - and _ between quotes." % key)
    os.makedirs(folder, exist_ok=True)
    stem = os.path.join(folder, "%s_%s" % (key, hashlib.sha256((SCULTA + text).encode()).hexdigest()[:12]))
    if not os.path.isfile(stem + ".glb"):
        command = sculta_command()
        if not command:
            say("LOOK  the %s is drawn as a plain box: its shape needs Sculta, which needs Node.js (https://nodejs.org)." % t["label"])
            return None
        if "-y" in command and not fetch:
            say("LOOK  the %s is drawn as a plain box: its shape needs Sculta, a separate free program that is not installed. "
                "To let npx fetch it from npm (about 3.4 MB, once), run pack again with --shapes." % t["label"])
            return None
        say("Building the %s with Sculta%s." % (t["label"], ", which npx fetches the first time" if "-y" in command else ""))
        with open(stem + ".sculta", "w", encoding="utf-8") as f:
            f.write(text + "\n")
        name = os.path.basename(stem)
        try:
            done = subprocess.run(command + ["eval", "--strict", "--scene", "--out", name + ".glb", name + ".sculta"], cwd=folder, capture_output=True, encoding="utf-8", errors="replace", timeout=180)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise fm.Problem("Sculta could not build the %s: %s" % (t["label"], e))
        fm.need(done.returncode == 0 and os.path.isfile(stem + ".glb"), "Sculta could not build the %s. It said: %s" % (t["label"], (done.stderr + done.stdout).strip()[-500:]))
    return kept_glb(stem + ".glb")


@functools.lru_cache(maxsize=64)
def kept_glb(path):
    return read_glb(path)


def prepare(scene, a):
    """Build the special shapes before any clip is drawn."""
    for name in ("guide", "motion"):
        if getattr(a, name) is not None:
            fm.number(getattr(a, name), "--" + name, 1, 60)
    thing_meshes(scene, os.path.join(a.out, "shapes"), print, a.shapes)


def thing_meshes(scene, folder, say=lambda text: None, fetch=False):
    """Every thing as solid parts, worked out once for the moment this scene stands for."""
    if getattr(scene, "solids", None) is None:
        scene.solids = []
        for key, t in scene.things.items():
            parts = shape_parts(key, t, folder, say, fetch) if t["shape"] else None
            s, c = fm.heading(t["turn"])
            if not parts and t["form"] == "car":
                for name, mesh, colour in car_parts(t):
                    scene.solids.append((key + "." + name,) + placed(mesh + (colour,), t["at"] + (t["base"],), (c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0), 1, 1, 1))
                continue
            if not parts:
                scene.solids += [(key if i == 0 else key + ".back",) + box_mesh(b) + (t["color"],) for i, b in enumerate(fm.pieces(t))]
                continue
            every = [p for part in parts.values() for p in part[0]]
            real = [max(p[k] for p in every) - min(p[k] for p in every) for k in range(3)]
            said = [t["size"][0], t["size"][1], t["height"]]
            if any(abs(r - m) > max(0.15, 0.25 * m) for r, m in zip(real, said)):
                say("LOOK  the %s is %.2f x %.2f x %.2f m as built, but the scene file says %.2f x %.2f x %.2f. Make size and height match." % tuple([t["label"]] + real + said))
            for name, part in parts.items():
                mesh = placed(part, t["at"] + (t["base"],), (c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0), 1, 1, 1)
                scene.solids.append((key + "." + name,) + mesh[:3] + (mesh[3] or t["color"],))
    return scene.solids


# ---------------------------------------------------------------- turning solids into pixels

class Raster:
    """Keeps the nearest surface at every pixel."""

    def __init__(self, cam):
        self.cam, (self.w, self.h) = cam, cam.size
        self.near = array("f", bytes(4 * self.w * self.h))      # 1 / distance, so bigger is nearer
        self.code = array("I", [0]) * (self.w * self.h)         # which solid, and how brightly lit
        self.colours, self.owner = [(0, 0, 0)], [None]          # owner is a person's key, or None for a thing
        light = unit((-0.45, 0.75, 0.6))
        self.light = tuple(light[0] * cam.r[k] + light[1] * cam.u[k] - light[2] * cam.f[k] for k in range(3))

    def solid(self, pts, nor, tris, colour, owner):
        cam, one, w2, h2 = self.cam, 0.06, self.w / 2.0, self.h / 2.0
        if (colour, owner) not in zip(self.colours, self.owner):
            self.colours.append(colour)
            self.owner.append(owner)
        tag = next(i for i, k in enumerate(zip(self.colours, self.owner)) if k == (colour, owner)) * 128
        lx, ly, lz = self.light
        ready = []
        for p, n in zip(pts, nor):
            q = cam.local(p)
            lit = 0.42 + 0.58 * max(0.0, 0.25 + 0.75 * (n[0] * lx + n[1] * ly + n[2] * lz))
            ready.append((q[0], q[1], q[2], min(127.0, lit * 118.0)))
        for t in tris:
            tri = [ready[i] for i in t]
            behind = sum(1 for v in tri if v[2] < one)
            if behind == 3:
                continue
            if behind:
                cut = []
                for a, b in zip(tri, tri[1:] + tri[:1]):
                    if a[2] >= one:
                        cut.append(a)
                    if (a[2] >= one) != (b[2] >= one):
                        k = (one - a[2]) / (b[2] - a[2])
                        cut.append(tuple(x + (y - x) * k for x, y in zip(a, b)))
                tri = cut
            spots = [((1 + v[0] / v[2] / cam.tx) * w2, (1 - v[1] / v[2] / cam.ty) * h2, 1.0 / v[2], v[3]) for v in tri]
            for i in range(1, len(spots) - 1):
                self.triangle(spots[0], spots[i], spots[i + 1], tag)

    def triangle(self, a, b, c, tag, both=False):
        area = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if (area >= 0 and not both) or abs(area) < 1e-9:       # seen from behind, or edge on
            return
        w, near, code = self.w, self.near, self.code
        dzx = ((b[2] - a[2]) * (c[1] - a[1]) - (c[2] - a[2]) * (b[1] - a[1])) / area
        dsx = ((b[3] - a[3]) * (c[1] - a[1]) - (c[3] - a[3]) * (b[1] - a[1])) / area
        dzy = ((c[2] - a[2]) * (b[0] - a[0]) - (b[2] - a[2]) * (c[0] - a[0])) / area
        dsy = ((c[3] - a[3]) * (b[0] - a[0]) - (b[3] - a[3]) * (c[0] - a[0])) / area
        edges = [(p, q) if p[1] < q[1] else (q, p) for p, q in ((a, b), (b, c), (c, a)) if p[1] != q[1]]
        for y in range(max(0, int(math.ceil(min(a[1], b[1], c[1]) - 0.5))), min(self.h - 1, int(math.ceil(max(a[1], b[1], c[1]) - 0.5)) - 1) + 1):
            yy = y + 0.5
            xs = [p[0] + (yy - p[1]) * (q[0] - p[0]) / (q[1] - p[1]) for p, q in edges if p[1] <= yy < q[1]]
            if len(xs) < 2:
                continue
            x0, x1 = max(0, int(math.ceil(min(xs) - 0.5))), min(w, int(math.ceil(max(xs) - 0.5)))
            z = a[2] + (x0 + 0.5 - a[0]) * dzx + (yy - a[1]) * dzy
            if tag is None:
                for o in range(y * w + x0, y * w + x1):
                    if z > near[o]:
                        near[o] = z
                    z += dzx
                continue
            s = a[3] + (x0 + 0.5 - a[0]) * dsx + (yy - a[1]) * dsy
            for o in range(y * w + x0, y * w + x1):
                if z > near[o]:
                    near[o] = z
                    code[o] = tag + (int(s) if 0 < s < 127 else 0 if s <= 0 else 127)
                z += dzx
                s += dsx

    def paint(self, cv):
        """Lay the solids over a picture of the empty place, softening the edges."""
        w, code, buf = self.w, self.code, cv.b
        lut = [bytes(min(255, int(c * s / 100.0)) for c in colour) for colour in self.colours for s in range(128)]
        for y in range(self.h):
            row = code[y * w:(y + 1) * w]
            raw, n = row.tobytes(), row.itemsize
            if not raw.strip(b"\0"):
                continue
            first, last, o = (len(raw) - len(raw.lstrip(b"\0"))) // n, (len(raw.rstrip(b"\0")) + n - 1) // n, y * w * 3
            back = bytes(buf[o:o + w * 3])
            buf[o + first * 3:o + last * 3] = b"".join([lut[k] if k else back[x * 3:x * 3 + 3] for x, k in enumerate(row[first:last], first)])
        edge = []
        for y in range(1, self.h - 1):
            o = y * w
            row, up = code[o:o + w], code[o - w:o]
            if not any(row) and not any(up):
                continue
            for x in range(1, w):
                k = row[x] >> 7
                if k != row[x - 1] >> 7:
                    edge += [(o + x, o + x - 1), (o + x - 1, o + x)]
                if k != up[x] >> 7:
                    edge += [(o + x, o + x - w), (o + x - w, o + x)]
        old = bytes(buf)
        for p, q in edge:
            for c in range(3):
                buf[p * 3 + c] = (3 * buf[p * 3 + c] + old[q * 3 + c]) >> 2
        return cv

    def shows(self, who, q, skin=None):
        """Can this point of somebody's body be seen? q is a point as cam.local gives it. Their own body does not count as hiding it,
        unless skin says how many metres of it may be in front."""
        x, y = self.cam.flat(q)
        if not (0 <= x < self.w and 0 <= y < self.h):
            return skin is None
        o = int(y) * self.w + int(x)
        front = q[2] - 1 / self.near[o] if self.near[o] else -1.0      # how far the drawn surface is in front of the point
        return front <= (0.01 if self.owner[self.code[o] >> 7] != who else 99.0 if skin is None else skin)

    def mask(self, people):
        """One flat colour for each person, black everywhere else. Somebody in nearly black gets a dark grey, so that they do not vanish."""
        flat = {k: bytes(v + 64 if max(p["color"]) < 48 else v for v in p["color"]) for k, p in people.items()}
        lut = [flat[k] if k else b"\0\0\0" for k in self.owner for _ in range(128)]
        return fm.png_bytes(self.w, self.h, 2, 8, rows(b"".join(map(lut.__getitem__, self.code)), self.w * 3))

    def depth(self, scene):
        """Near is white and far is black, floor and walls included."""
        cam, w = self.cam, self.w
        for y in range(self.h):
            slope = cam.f[2] + (1 - 2 * (y + 0.5) / self.h) * cam.ty * cam.u[2]
            if slope < -1e-6:
                z = -slope / cam.up
                self.near[y * w:(y + 1) * w] = array("f", [v if v > z else z for v in self.near[y * w:(y + 1) * w]])
        if scene.walls:
            box = [(0, 0), (scene.width, 0), (scene.width, scene.depth), (0, scene.depth)]
            for p, q in zip(box, box[1:] + box[:1]):
                if (q[0] - p[0]) * (cam.at[1] - p[1]) - (q[1] - p[1]) * (cam.at[0] - p[0]) > 0:
                    pts = [p + (0,), q + (0,), q + (scene.walls,), p + (scene.walls,)]
                    self.wall(pts)
        seen = [v for v in self.near if v > 0]
        low, high = (max(min(seen), 1 / 60.0), max(seen)) if seen else (0.0, 1.0)
        k = 255.0 / max(high - low, 1e-6)
        grey = bytes([0 if v <= low else 255 if v >= high else int((v - low) * k) for v in self.near])
        return fm.png_bytes(self.w, self.h, 0, 8, rows(grey, self.w))

    def wall(self, pts):
        """A wall only matters for depth."""
        q = [self.cam.local(p) for p in pts]
        cut = []
        for a, b in zip(q, q[1:] + q[:1]):
            if a[2] >= 0.06:
                cut.append(a)
            if (a[2] >= 0.06) != (b[2] >= 0.06):
                k = (0.06 - a[2]) / (b[2] - a[2])
                cut.append(tuple(x + (y - x) * k for x, y in zip(a, b)))
        spots = [self.cam.flat(v) + (1.0 / v[2], 0.0) for v in cut]
        for i in range(1, len(spots) - 1):
            self.triangle(spots[0], spots[i], spots[i + 1], None, both=True)


def rows(data, width):
    return b"".join(b"\0" + data[i:i + width] for i in range(0, len(data), width))


def shadows(scene, cam, cv, bodies):
    """A soft patch on the floor right under each body and thing, so that nothing seems to float."""
    k = 4
    view = fm.View(scene, fm.Camera(cam.at, cam.up, cam.aim, cam.lens, (cam.size[0] // k, cam.size[1] // k)), bare=True)
    soft = view.cv
    pads = [(0.6, [p + (0.004,) for p in fm.corners(dict(t, size=(t["size"][0] + 0.1, t["size"][1] + 0.1)))]) for t in scene.shown(cam).values()
            if t["base"] < 0.2 and t["height"] > 0.1]
    for b, floor in bodies:
        j, h = b["joints"], b["height"]
        lines = [("hips", "neck", 0.10), ("neck", "head", 0.065)] + [(s + p, s + q, r) for s in ("left_", "right_") for p, q, r in (
            ("hip", "knee", 0.055), ("knee", "ankle", 0.045), ("ankle", "toe", 0.045), ("shoulder", "elbow", 0.035), ("elbow", "hand", 0.03))]
        for p, q, r in lines:
            m, n, z = j[p], j[q], floor + 0.004
            way = math.atan2(n[1] - m[1], n[0] - m[0])
            ring = [(c[0] + r * h * math.cos(way + a), c[1] + r * h * math.sin(way + a), z) for c, turn in ((n, -90), (m, 90)) for a in (math.radians(turn + 30 * i) for i in range(7))]
            pads.append((max(0.25, 1 - max(0.0, (m[2] + n[2]) / 2 - floor) / (0.7 * h)), ring))
    for dark, ring in sorted(pads, key=lambda p: p[0]):
        view.poly3(ring, (int(255 * dark),) * 3)
    w, h = soft.w, soft.h
    grid = [list(soft.b[y * w * 3:(y + 1) * w * 3:3]) for y in range(h)]
    busy = [y for y in range(h) if any(grid[y])]
    if not busy:
        return
    y0, y1 = max(1, busy[0] - 2), min(h - 1, busy[-1] + 3)
    for _ in range(2):
        old = [row[:] for row in grid]
        for y in range(y0, y1):
            a, b, c = old[y - 1], old[y], old[y + 1]
            if any(a) or any(b) or any(c):
                grid[y] = [b[0]] + [(a[x - 1] + a[x] + a[x + 1] + b[x - 1] + b[x] + b[x + 1] + c[x - 1] + c[x] + c[x + 1]) // 9 for x in range(1, w - 1)] + [b[-1]]
    buf, dim = cv.b, [bytes(int(v * (1 - 0.42 * s / 255.0)) for v in range(256)) for s in range(256)]
    for y in range(max(0, y0 - 1) * k, min(cv.h, (y1 + 1) * k)):
        v = (y + 0.5) / k - 0.5
        i = max(0, min(h - 2, int(v)))
        f = max(0.0, min(1.0, v - i))
        a, b = grid[i], grid[i + 1]
        if not any(a) and not any(b):
            continue
        row = [p + (q - p) * f for p, q in zip(a, b)]
        for x in range(w - 1):
            p, q = row[x], row[x + 1]
            if p or q:
                for n in range(k):
                    o = (y * cv.w + x * k + k // 2 + n) * 3
                    buf[o:o + 3] = buf[o:o + 3].translate(dim[int(p + (q - p) * (n + 0.5) / k)])


def render(scene, cam, crowd, folder):
    """crowd: person to (state, arrows or None, height above the floor)."""
    view, r, key = fm.View(scene, cam), Raster(cam), (cam.pos, cam.f, cam.lens, cam.size)
    shadows(scene, cam, view.cv, [(fp.joints(scene, w, s, g, e), scene.rest(s)) for w, (s, g, e) in crowd.items() if not s["on"]])
    kept = getattr(scene, "kept", None)
    if kept and kept[0] == key:         # same camera as last time: the fixed things look the same
        r.near, r.code, r.colours, r.owner = kept[1][:], kept[2][:], kept[3][:], kept[4][:]
    else:
        there = scene.shown(cam)
        for name, pts, nor, tris, colour in thing_meshes(scene, folder):
            if name.split(".")[0] in there:
                r.solid(pts, nor, tris, colour, None)
        scene.kept = (key, r.near[:], r.code[:], r.colours[:], r.owner[:])
    for who, (s, g, e) in crowd.items():
        for name, pts, nor, tris, colour in body(scene, who, s, g, e):
            r.solid(pts, nor, tris, colour, who)
    return r, r.paint(view.cv)


# ---------------------------------------------------------------- pose image

def pose_image(scene, cam, crowd, r):
    """The 18-point figure that pose-guided models are trained on. Points that are hidden, or on the far side of the face, are left out."""
    cv = fm.Canvas(cam.size[0], cam.size[1], (0, 0, 0))
    k = max(cam.size) / 512.0 * 0.9
    far = sorted(crowd.items(), key=lambda i: -cam.local(i[1][0]["at"] + (0.8,))[2])
    for who, (s, g, e) in far:
        b = fp.joints(scene, who, s, g, e)
        j, h, face, crown = b["joints"], b["height"], b["face"], b["crown"]
        ear = cross(face, crown)
        at = lambda f, u, r: add(add(add(j["head"], face, f * h), crown, u * h), ear, r * h)
        spots = [at(0.08, -0.008, 0), j["neck"], j["right_shoulder"], j["right_elbow"], j["right_wrist"], j["left_shoulder"], j["left_elbow"], j["left_wrist"],
                 j["right_hip"], j["right_knee"], j["right_ankle"], j["left_hip"], j["left_knee"], j["left_ankle"],
                 at(0.054, 0.012, 0.02), at(0.054, 0.012, -0.02), at(-0.002, 0, 0.05), at(-0.002, 0, -0.05)]
        px = []
        for i, p in enumerate(spots):
            q = cam.local(p)
            px.append(cam.flat(q) if q[2] > 0.08 and r.shows(who, q, {0: 0.035, 14: 0.035, 15: 0.035, 16: 0.06, 17: 0.06}.get(i)) else None)
        for (a, c), colour in zip(LIMBS, RAINBOW):
            if px[a] and px[c]:
                cv.line(px[a], px[c], 7 * k, fm.shade(colour, 0.6), caps=True)
        for p, colour in zip(px, RAINBOW):
            if p:
                cv.circle(p[0], p[1], 4 * k, colour)
    return cv


# ---------------------------------------------------------------- movement

def solved(scene, who, st):
    """The arrows a body really ends up with, once seats and looks are taken into account."""
    b, h = fp.joints(scene, who, st), scene.people[who]["height"]
    fx, fy = fm.heading(st["facing"])
    own = lambda v: (v[0] * fy - v[1] * fx, v[0] * fx + v[1] * fy, v[2])
    j, a = b["joints"], {"torso": own(b["torso"]), "head": own(b["face"])}
    for k in ("left", "right"):
        a[k + "_leg"] = tuple(c / (fp.LEG * h) for c in own(add(j[k + "_ankle"], j[k + "_hip"], -1)))
        a[k + "_arm"] = tuple(c / (fp.ARM * h) for c in own(add(j[k + "_wrist"], j[k + "_shoulder"], -1)))
    return a, b["extra"]


def between(a, b, k):
    """Part-way from one arrow to another, swinging rather than shrinking."""
    m, n = size(a), size(b)
    u, v = unit(a), unit(b)
    t = math.acos(max(-1.0, min(1.0, dot(u, v))))
    if t < 1e-3:
        way = u
    elif t > 3.1:       # exact opposites: swing round through the front
        way = add(tuple(c * math.cos(k * t) for c in u), across((0.0, 1.0, 0.0), u, (1.0, 0.0, 0.0)), math.sin(k * t))
    else:
        way = tuple((math.sin((1 - k) * t) * x + math.sin(k * t) * y) / math.sin(t) for x, y in zip(u, v))
    return tuple(c * (m + (n - m) * k) for c in way)


def moment(scene, c, t):
    """Everyone's state at a time inside the clip, as a crowd for render()."""
    i = max(k for k in range(len(c.keys) - 1) if c.keys[k][0] <= t)
    (t0, a), (t1, b), (_, was), (_, then) = c.keys[i], c.keys[i + 1], c.stages[i], c.stages[i + 1]
    k = min(1.0, max(0.0, (t - t0) / (t1 - t0)))
    out, here = {}, fm.scene_at(scene, c, t)
    for who in list(a) + [w for w in b if w not in a]:
        if who not in a or who not in b:
            if (who in a) == (k < 0.5):
                out[who] = (a.get(who) or b.get(who), None, 0.0)
            continue
        x, y, e = a[who], b[who], fm.ease(k)
        far, h = math.dist(x["at"], y["at"]), scene.people[who]["height"]
        st = dict(y if k > 0.5 else x, at=tuple(p + (q - p) * e for p, q in zip(x["at"], y["at"])), facing=(x["facing"] + fm.wrap(y["facing"] - x["facing"]) * e) % 360)
        carrier = here.things.get(x["on"]) if x["on"] and x["on"] == y["on"] and was.things.get(x["on"]) != then.things.get(x["on"]) else None
        if carrier:         # on something that moves: the way over it counts, not the way over the ground
            m, n = was.things[x["on"]], then.things[x["on"]]
            (u, v, _), (u1, v1, _), (s, co) = fm.own_axes(m, x["at"]), fm.own_axes(n, y["at"]), fm.heading(carrier["turn"])
            far, u, v = math.dist((u, v), (u1, v1)), u + (u1 - u) * e, v + (v1 - v) * e
            off = x["facing"] - m["turn"]
            st["at"] = (carrier["at"][0] + u * co + v * s, carrier["at"][1] - u * s + v * co)
            st["facing"] = (carrier["turn"] + off + fm.wrap(y["facing"] - n["turn"] - off) * e) % 360
        elif fm.same_states({0: x}, {0: y}) and not x["targets"]:
            out[who] = (x, None, 0.0)
            continue
        (p, up0), (q, up1) = solved(was, who, x), solved(then, who, y)
        arrows = {n: between(p[n], q[n], e) for n in p}
        if far > 0.5 and x["pose"] in fm.UPRIGHT and y["pose"] in fm.UPRIGHT:
            speed = far / (t1 - t0)
            run = speed > 2.2 or (speed > 0.6 and "run" in (x["pose"], y["pose"]))
            done, stride, wide = far * e, h * (1.35 if run else 0.82), math.radians(36 if run else 25)
            strength = max(0.0, min(1.0, done / 0.35, (far - done) / 0.35))
            for n, sign in (("left", 1), ("right", -1)):
                beat = 2 * math.pi * done / stride
                swing, lifting = sign * math.sin(beat), sign * math.cos(beat) > 0
                leg, arm = wide * swing, -wide * swing
                long = (0.72 if run else 0.90) if lifting else 0.985
                side_ = -0.12 if n == "left" else 0.12
                arrows[n + "_leg"] = between(arrows[n + "_leg"], (0.0, math.sin(leg) * long, -math.cos(leg) * long), strength)
                if not isinstance(y["arrows"].get(n + "_arm"), (list, str)) and not isinstance(x["arrows"].get(n + "_arm"), (list, str)):
                    arrows[n + "_arm"] = between(arrows[n + "_arm"], (side_, math.sin(arm) * 0.95, -math.cos(arm) * 0.95), strength)
            if not y.get("keep_facing") and not carrier:        # people walk forwards: turn into the walk, then out of it
                way, rim = fm.bearing(x["at"], y["at"]), 0.18
                if k < rim:
                    st["facing"] = (x["facing"] + fm.wrap(way - x["facing"]) * k / rim) % 360
                elif k > 1 - rim:
                    st["facing"] = (y["facing"] + fm.wrap(way - y["facing"]) * (1 - k) / rim) % 360
                else:
                    st["facing"] = way
        st["on"] = x["on"] if x["on"] == y["on"] else None
        out[who] = (st, arrows, up0 + (up1 - up0) * e)
    return out


def small(cam, width):
    w, h = cam.size
    k = width / float(max(w, h))
    return fm.Camera(cam.at, cam.up, cam.aim, cam.lens, (int(w * k / 2) * 2, int(h * k / 2) * 2))


def camera_at(scene, c, t):
    return c.cam_start if fm.holds_still(c) else fm.blend(scene, c, t)


# ---------------------------------------------------------------- called by pack

def still(scene, cam, states, stem, a):
    crowd = {w: (s, None, 0.0) for w, s in states.items()}
    shapes = os.path.join(a.out, "shapes")
    r, cv = render(scene, cam, crowd, shapes)
    cv.save(stem + ".png")
    for name, data in (("mask", r.mask(scene.people)), ("pose", pose_image(scene, cam, crowd, r).png()), ("depth", r.depth(scene))):      # depth last: it adds floor and walls
        with open("%s_%s.png" % (stem, name), "wb") as f:
            f.write(data)
    if a.glb:
        meshes = list(thing_meshes(scene, shapes))
        for who, s in states.items():
            meshes += [(who + "." + m[0],) + m[1:] for m in body(scene, who, s)]
        write_glb(stem + ".glb", meshes)


def extras(scene, c, folder, a):
    moving = fm.travels(c) or fm.rolls(c) or any(not fm.same_states(p[1], q[1]) for p, q in zip(c.keys, c.keys[1:]))
    if not moving:
        return
    shapes, count = os.path.join(a.out, "shapes"), 6
    tiles = []
    for i in range(count):
        t = c.seconds * i / (count - 1)
        cv = render(fm.scene_at(scene, c, t), small(camera_at(scene, c, t), 480), moment(scene, c, t), shapes)[1]
        cv.text(10, 16, "%.1f s" % t, 13, (30, 36, 46), halo=(255, 255, 255))
        tiles.append(cv)
    w, h, gap = tiles[0].w, tiles[0].h, 6
    across_ = 3 if w >= h else 6
    down = count // across_
    sheet = fm.Canvas(across_ * w + (across_ - 1) * gap, down * h + (down - 1) * gap)
    for i, cv in enumerate(tiles):
        x, y = (i % across_) * (w + gap), (i // across_) * (h + gap)
        for r in range(h):
            o = ((y + r) * sheet.w + x) * 3
            sheet.b[o:o + w * 3] = cv.b[r * w * 3:(r + 1) * w * 3]
    sheet.save(os.path.join(folder, "motion.png"))
    for name, fps in (("guide", a.guide if fm.travels(c) or fm.rolls(c) else None), ("motion", a.motion)):
        if not fps:
            continue
        frames = os.path.join(folder, name)
        os.makedirs(frames, exist_ok=True)
        total = max(2, int(round(c.seconds * fps)))
        for i in range(total):
            t = c.seconds * i / (total - 1)
            render(fm.scene_at(scene, c, t), small(camera_at(scene, c, t), 832), moment(scene, c, t) if name == "motion" else {}, shapes)[1].save(os.path.join(frames, "frame_%04d.png" % i))
        tool = shutil.which("ffmpeg")
        if tool:
            done = subprocess.run([tool, "-v", "error", "-y", "-framerate", "%g" % fps, "-i", "frame_%04d.png", "-pix_fmt", "yuv420p", os.path.join("..", name + ".mp4")],
                                  cwd=frames, capture_output=True, encoding="utf-8", errors="replace")
            fm.need(done.returncode == 0, "ffmpeg failed: %s" % done.stderr.strip()[-300:])
