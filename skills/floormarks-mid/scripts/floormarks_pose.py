"""Floormarks, mid version: every person as a few 3D arrows.

Three arrows carry the pose: torso (hips to neck), head (where the face points) and legs (hips to feet).
Arms and single legs can have their own. An arrow is [right, forward, up] from the person's own point of
view, so [0, 0, 1] is up and [0, 1, 0] is straight ahead. A leg or arm arrow of length 1 is a straight
limb; a shorter one is a bent limb, and the knee or elbow is worked out from it.
"""
import math

import floormarks as fm

PRESET = {
    "stand": dict(torso=(0, 0, 1), head=(0, 1, 0), legs=(0, 0, -1), left_arm=(-0.16, 0.04, -0.96), right_arm=(0.16, 0.04, -0.96)),
    "walk": dict(torso=(0, 0.05, 1), head=(0, 1, 0), left_leg=(0, 0.40, -0.90), right_leg=(0, -0.40, -0.87),
                 left_arm=(-0.14, -0.36, -0.86), right_arm=(0.14, 0.40, -0.80)),
    "run": dict(torso=(0, 0.22, 0.97), head=(0, 1, 0), left_leg=(0, 0.46, -0.44), right_leg=(0, -0.50, -0.82),
                left_arm=(-0.16, -0.42, -0.34), right_arm=(0.10, 0.52, -0.20)),
    "bend": dict(torso=(0, 0.87, 0.5), head=(0, 0.6, -0.8), legs=(0, -0.06, -0.99), left_arm=(-0.05, 0.15, -0.95), right_arm=(0.05, 0.15, -0.95)),
    "sit": dict(torso=(0, -0.05, 1), head=(0, 1, 0), legs=(0, 0.51, -0.49), left_arm=(-0.02, 0.54, -0.74), right_arm=(0.02, 0.54, -0.74)),
    "sit_floor": dict(torso=(0, -0.22, 0.97), head=(0, 1, 0), legs=(0, 0.93, -0.05), left_arm=(-0.30, -0.25, -0.80), right_arm=(0.30, -0.25, -0.80)),
    "kneel": dict(torso=(0, 0, 1), head=(0, 1, 0), legs=(0, -0.49, -0.51), left_arm=(-0.10, 0.32, -0.88), right_arm=(0.10, 0.32, -0.88)),
    "crouch": dict(torso=(0, 0.42, 0.9), head=(0, 1, 0), legs=(0, 0.02, -0.45), left_arm=(-0.08, 0.62, -0.55), right_arm=(0.08, 0.62, -0.55)),
    "lie_back": dict(torso=(0, -1, 0), head=(0, 0, 1), legs=(0, 0.99, 0), left_arm=(-0.30, 0.93, 0), right_arm=(0.30, 0.93, 0)),
    "lie_front": dict(torso=(0, 1, 0), head=(0, 0, -1), legs=(0, -0.99, 0), left_arm=(-0.42, 0.55, 0), right_arm=(0.42, 0.55, 0)),
    "lie_left": dict(torso=(-1, 0, 0), head=(0, 1, 0), legs=(0.88, 0.22, 0), left_arm=(-0.35, 0.72, 0), right_arm=(0.30, 0.72, 0)),
    "lie_right": dict(torso=(1, 0, 0), head=(0, 1, 0), legs=(-0.88, 0.22, 0), left_arm=(-0.30, 0.72, 0), right_arm=(0.35, 0.72, 0)),
}
# Body measures as a share of height.
LEG, THIGH, ARM, UPPER, TORSO, FOOT = 0.48, 0.245, 0.33, 0.175, 0.30, 0.045
BUILD = {"slim": 0.88, "average": 1.0, "broad": 1.16}


# ---------------------------------------------------------------- small vector tools

def add(a, b, k=1.0):
    return (a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def size(a):
    return math.sqrt(dot(a, a))


def unit(a, spare=(0.0, 0.0, 1.0)):
    n = size(a)
    return (a[0] / n, a[1] / n, a[2] / n) if n > 1e-9 else spare


def across(v, axis, spare):
    """The part of v at right angles to axis."""
    out = add(v, axis, -dot(v, axis))
    return unit(out) if size(out) > 0.05 else unit(add(spare, axis, -dot(spare, axis)), spare)


def swing(v, a, b, spare):
    """Turn v by the shortest turn that takes direction a to direction b."""
    axis, c = cross(a, b), max(-1.0, min(1.0, dot(a, b)))
    s = size(axis)
    if s < 1e-6:
        if c > 0:
            return v
        axis, s, c = spare, 0.0, -1.0
    k = unit(axis, spare)
    out = add(tuple(x * c for x in v), cross(k, v), s)
    return add(out, k, dot(k, v) * (1 - c))


def angle(a, b):
    return math.degrees(math.acos(max(-1.0, min(1.0, dot(unit(a), unit(b))))))


def lay(way, least, spare):
    """Raise a direction so that it points no lower than this. It keeps hands and feet out of the floor."""
    least = max(-1.0, min(1.0, least))
    if way[2] >= least:
        return way
    flat = unit((way[0], way[1], 0.0)) if math.hypot(way[0], way[1]) > 0.3 else unit((spare[0], spare[1], 0.0), (0.0, 1.0, 0.0))
    return add(tuple(c * math.sqrt(1 - least * least) for c in flat), (0.0, 0.0, 1.0), least)


def bend(root, reach, upper, lower, hint):
    """Place the knee or elbow, and the end of the limb, for a limb that reaches this far."""
    d = max(abs(upper - lower) + 0.02 * upper, min(size(reach), (upper + lower) * 0.9995))
    line = unit(reach, (0, 0, -1))
    c = max(-1.0, min(1.0, (upper * upper + d * d - lower * lower) / (2 * upper * d)))
    out = across(hint, line, (0.0, 0.0, 1.0))
    return add(add(root, line, upper * c), out, upper * math.sqrt(1 - c * c)), add(root, line, d)


# ---------------------------------------------------------------- arrows and joints

def arrows(st):
    """All seven arrows, from the pose word plus anything set by hand."""
    a = dict(PRESET[st["pose"]])
    own = {k: v for k, v in st["arrows"].items() if not isinstance(v, str)}
    if "legs" in own:
        a.pop("left_leg", None)
        a.pop("right_leg", None)
    a.update(own)
    legs = a.get("legs")
    for k in ("left_leg", "right_leg"):
        a.setdefault(k, legs)
    a["legs"] = legs or tuple((p + q) / 2 for p, q in zip(a["left_leg"], a["right_leg"]))
    return {k: tuple(float(c) for c in v) for k, v in a.items()}


def joints(scene, who, st, given=None, extra=0.0):
    """Every joint on the map, in metres, with the directions the chest and face point.
    given and extra are for in-between moments: ready-made arrows, and height above the floor."""
    person, a = scene.people[who], given or arrows(st)
    h, wide = person["height"], BUILD[person["build"]]
    fx, fy = fm.heading(st["facing"])
    right, front, up = (fy, -fx, 0.0), (fx, fy, 0.0), (0.0, 0.0, 1.0)
    world = lambda v: add(add(tuple(c * v[0] for c in right), front, v[1]), up, v[2])
    torso = unit(world(a["torso"]))
    chest, side = swing(front, up, torso, right), swing(right, up, torso, right)
    j = {"hips": (0.0, 0.0, 0.0)}
    j["neck"] = tuple(c * TORSO * h for c in torso)
    seated = st["pose"] == "sit" and st["on"] and not ({"legs", "left_leg", "right_leg"} & set(st["arrows"])) and not given
    seat, ground = (scene.seat(st) + 0.06 * h, scene.rest(st)) if seated else (0.0, 0.0)
    for k, s in (("left", -1), ("right", 1)):
        hip = tuple(c * s * 0.052 * h * wide for c in side)
        leg = tuple(c * LEG * h for c in world(a[k + "_leg"]))
        if seated:      # shins down to the floor; on a high seat the thighs slope, and on a bar stool the feet hang
            drop, shin = seat - ground - FOOT * h, (LEG - THIGH) * h
            slope = max(0.0, min(0.35 * THIGH * h, drop - shin))
            leg = add(tuple(c * math.sqrt((THIGH * h) ** 2 - slope ** 2) for c in front), up, -min(drop, shin + slope))
        j[k + "_hip"] = hip
        j[k + "_knee"], j[k + "_ankle"] = bend(hip, leg, THIGH * h, (LEG - THIGH) * h, add(chest, torso, 0.15))
        shoulder = add(add(j["neck"], torso, -0.02 * h), side, s * 0.112 * h * wide)
        j[k + "_shoulder"] = shoulder
    # rest the lowest part of the body on the floor, or on whatever carries it
    low = min([j[k][2] - r * h for k, r in (("hips", 0.075), ("neck", 0.06), ("left_knee", 0.035), ("right_knee", 0.035),
                                            ("left_ankle", FOOT), ("right_ankle", FOOT))] + [j["left_shoulder"][2] - 0.04 * h, j["right_shoulder"][2] - 0.04 * h])
    for k in ("left", "right"):
        shin = unit(add(j[k + "_ankle"], j[k + "_knee"], -1))
        toe = across(chest, shin, tuple(-c for c in torso)) if abs(dot(chest, shin)) < 0.96 else shin
        heel = add(j[k + "_ankle"], shin, 0.02 * h)
        toe = lay(toe, ((ground - seat if seated else low) + 0.015 * h - heel[2]) / (0.11 * h), shin if math.hypot(shin[0], shin[1]) > 0.3 else front)
        j[k + "_toe"] = add(heel, toe, 0.11 * h)
    lift = seat + st["lift"] if seated else (extra if given else scene.rest(st) + st["lift"]) - low
    base = (st["at"][0], st["at"][1], lift)
    j = {k: add(v, base) for k, v in j.items()}
    # face: aimed at a name, or along the head arrow, but never further round than a neck can go
    skull = add(j["neck"], torso, 0.115 * h)
    aim = st["targets"].get("head") if not given else None
    gaze = unit(add(aim, skull, -1)) if aim and size(add(aim, skull, -1)) > 0.05 else unit(world(a["head"]))
    if aim:
        gaze = limit(gaze, chest, 80.0)
    crown = across(torso, gaze, tuple(-c for c in chest))
    j["head"] = add(j["neck"], unit(add(tuple(c * 0.8 for c in torso), crown, 0.35)), 0.115 * h)
    for k, s in (("left", -1), ("right", 1)):
        root, aim = j[k + "_shoulder"], st["targets"].get(k + "_arm") if not given else None
        reach = tuple(c * ARM * h * 0.98 for c in unit(add(aim, root, -1))) if aim else tuple(c * ARM * h for c in world(a[k + "_arm"]))
        flat = abs(chest[2]) > 0.7       # lying on the back or the front: the arms rest on the floor
        if flat and not aim and abs(reach[2]) < 0.15 * size(reach):
            reach = (reach[0], reach[1], -0.3 * size(reach))
        hint = add(tuple(c * s for c in side), torso, -0.4) if flat else add(add(tuple(-0.6 * c for c in chest), side, s * 0.4), torso, -0.8)
        floor, n = (ground + st["lift"] if seated else lift + low) + 0.03 * h, size(reach)
        rest = max(floor, table(scene, st, root, add(root, reach), h))
        reach = tuple(c * n for c in lay(unit(reach), (rest - root[2]) / n, front))
        j[k + "_elbow"], j[k + "_wrist"] = bend(root, reach, UPPER * h, (ARM - UPPER) * h, hint)
        if j[k + "_elbow"][2] < floor:
            j[k + "_elbow"], j[k + "_wrist"] = bend(root, reach, UPPER * h, (ARM - UPPER) * h, up)
        fore = unit(add(j[k + "_wrist"], j[k + "_elbow"], -1))
        j[k + "_hand"] = add(j[k + "_wrist"], lay(fore, (rest - 0.015 * h - j[k + "_wrist"][2]) / (0.075 * h), front), 0.075 * h)
    return {"joints": j, "torso": torso, "chest": chest, "side": side, "face": gaze, "crown": crown, "height": h, "wide": wide, "extra": lift + low}


def outline(scene, who, st):
    """The points that the wording measures with, from the real joints. The order is that of PARTS in floormarks.py."""
    j = joints(scene, who, st)["joints"]
    both = lambda k: [j["left_" + k], j["right_" + k]]
    return [[j["head"]], both("shoulder"), both("elbow"), [tuple((p + q) / 2 for p, q in zip(j["hips"], j["neck"]))], both("hip"), both("knee"), both("ankle")]


def table(scene, st, shoulder, wrist, h):
    """The top of whatever is under a hand: hands rest on a table, they do not go into it."""
    tops = [b["base"] + b["height"] for k, t in scene.things.items() if t["solid"] and k != st["on"] for b in fm.pieces(t) if fm.inside(b, wrist)]
    return max([z + 0.03 * h for z in tops if z < shoulder[2]], default=-1e9)


def limit(v, centre, most):
    """Keep v within this many degrees of centre."""
    a = angle(v, centre)
    if a <= most:
        return v
    out, r = across(v, centre, (0.0, 0.0, 1.0)), math.radians(most)
    return unit(add(tuple(c * math.cos(r) for c in centre), out, math.sin(r)))


def main_arrows(b):
    """The body as arrows on the map: name to (from, to)."""
    j, h = b["joints"], b["height"]
    feet = tuple((p + q) / 2 for p, q in zip(j["left_ankle"], j["right_ankle"]))
    return {"torso": (j["hips"], j["neck"]), "head": (j["head"], add(j["head"], b["face"], 0.22 * h)), "legs": (j["hips"], feet),
            "left_arm": (j["left_shoulder"], j["left_hand"]), "right_arm": (j["right_shoulder"], j["right_hand"]),
            "left_leg": (j["left_hip"], j["left_ankle"]), "right_leg": (j["right_hip"], j["right_ankle"])}


# ---------------------------------------------------------------- checks across a join

def gaps(scene, who, x, y, clip):
    """Arrows that swing between two clips, for a person whose pose word is the same."""
    out, level = [], dict(y, facing=x["facing"], at=x["at"])
    a, b = main_arrows(joints(scene, who, x)), main_arrows(joints(scene, who, level))
    for name in fm.ARROWS:
        if name == "legs":
            continue
        u, v = (add(k[name][1], k[name][0], -1) for k in (a, b))
        if name == "head" and isinstance(x["arrows"].get("head"), str) and x["arrows"].get("head") == y["arrows"].get("head"):
            continue
        turn = angle(u, v)
        if turn > 30:
            out.append("%s by %d degrees" % ({"torso": "tilts the body", "head": "turns the head"}.get(name, "moves the " + name.replace("_", " ")), round(turn)))
    return out


# ---------------------------------------------------------------- wording

def pointing(v):
    """A direction as seen in the picture: (frame right, frame up, toward the camera)."""
    r, u, t = v
    bits = []
    if abs(u) > 0.42:
        bits.append("up" if u > 0 else "down")
    if abs(r) > 0.36:
        bits.append("toward frame %s" % fm.side(r))
    if abs(t) > 0.5:
        bits.append("toward the camera" if t > 0 else "away from the camera")
    return fm.listed(bits or ["toward the camera" if t > 0 else "away from the camera"])


def words(scene, cam, who, st):
    """What the arrows add, each as a sentence and in a few words for the short text."""
    b, own, out = joints(scene, who, st), st["arrows"], []
    lines = main_arrows(b)
    seen = {k: unit(cam.turn(add(q, p, -1))) for k, (p, q) in lines.items()}
    lying = fm.head_turn(st) is not None
    if "torso" in own and not lying:
        lean = angle(b["torso"], (0, 0, 1))
        if lean > 8:
            flat = unit((b["torso"][0], b["torso"][1], 0.0))
            way = "%d degrees %s" % (round(lean), fm.toward(scene, cam, who, st, fm.bearing((0, 0), flat)))
            out.append(("The body leans %s." % way, "leaning " + way))
    look, face = own.get("head"), pointing(seen["head"])
    if isinstance(look, str) and not isinstance(look, fm.Spot):
        out.append(("Looking at %s, so the face points %s." % (fm.target_name(scene, look), face), "looking at " + fm.target_name(scene, look)))
    elif look and (isinstance(look, str) or angle(b["face"], b["chest"]) > 20):
        out.append(("The face points %s." % face, "face pointing " + face))
    for k in ("left_arm", "right_arm", "left_leg", "right_leg"):
        if k in own:
            aim = " at " + fm.target_name(scene, own[k]) if isinstance(own[k], str) and not isinstance(own[k], fm.Spot) else ""
            limb, way, reach = "own " + k.replace("_", " "), " " + pointing(seen[k]), 1.0 if isinstance(own[k], str) else size(own[k])
            shape = "" if k.endswith("leg") and reach > 0.85 else ", held straight" if reach > 0.93 else ", slightly bent" if reach > 0.8 else ", bent"
            out.append(("%s's %s points%s%s%s." % (scene.people[who]["name"], limb, aim and aim + ",", way, shape), "%s pointing%s" % (limb, aim or way)))
    return out


def numbers(scene, cam, who, st):
    b = joints(scene, who, st)
    spots = {}
    for k, p in b["joints"].items():
        q = cam.frame(p)
        spots[k] = [round(q[0], 3), round(q[1], 3), round(q[2], 2)] if q else None      # q[2] is the distance from the lens
    return {"arrows_in_picture": {k: [round(c, 2) for c in unit(cam.turn(add(q, p, -1)))] for k, (p, q) in main_arrows(b).items()},
            "joints_in_picture": spots}


# ---------------------------------------------------------------- drawing

def figure(view, who, st):
    """Arrows in space: thick for the torso, one per arm and leg, and a dark one for where the face points.
    Gives back the strokes from far to near: is it in front of what the person is on, how to paint it, and points along it."""
    b, colour = joints(view.scene, who, st), view.scene.people[who]["color"]
    j, h, far = b["joints"], b["height"], lambda *p: sum(view.cam.local(q)[2] for q in p) / len(p)
    rows, seat = [], fm.pieces(view.scene.things[st["on"]])[0] if st["on"] else None
    eye = fm.own_axes(seat, view.cam.pos) if seat else None
    front = lambda *pts: not seat or fm.ahead(seat, eye, pts) > -0.03

    def limb(p, q, width, tint, arrow=False, bias=0.0):
        rows.append((far(p, q) + bias, front(p, q), lambda: view.line3(p, q, width * h, fm.shade(colour, tint), arrow=arrow, caps=not arrow), (p, tuple((a + b) / 2 for a, b in zip(p, q)), q)))
    limb(j["hips"], j["neck"], 0.115, 1.0, arrow=True)
    limb(j["neck"], j["head"], 0.04, 0.8, bias=far(j["head"]) - far(j["neck"], j["head"]) + 0.002)
    limb(j["left_shoulder"], j["right_shoulder"], 0.045, 0.8)
    limb(j["left_hip"], j["right_hip"], 0.05, 0.8)
    for k, tint in (("left", 1.28), ("right", 0.78)):
        limb(j[k + "_hip"], j[k + "_knee"], 0.055, tint)
        limb(j[k + "_knee"], j[k + "_ankle"], 0.045, tint)
        limb(j[k + "_ankle"], j[k + "_toe"], 0.04, tint, arrow=True)
        limb(j[k + "_shoulder"], j[k + "_elbow"], 0.042, tint)
        limb(j[k + "_elbow"], j[k + "_hand"], 0.036, tint, arrow=True)
    rows.append((far(j["head"]), front(j["head"]), lambda: view.head(j["head"], 0.065 * h, b["face"], colour), (j["head"],)))
    tip = (add(j["head"], b["face"], 0.08 * h), add(j["head"], b["face"], 0.25 * h))
    if abs(view.cam.turn(b["face"])[2]) < 0.94:         # straight at the camera, the eyes say it better. Painted before the head, so it never covers an eye
        limb(tip[0], tip[1], 0.034, 0.4, arrow=True, bias=far(j["head"]) - far(*tip) + 0.001)
    return [r[1:] for r in sorted(rows, key=lambda r: -r[0])]
