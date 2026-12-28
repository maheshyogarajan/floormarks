#!/usr/bin/env python3
"""Floormarks: people keep the same place, direction and pose from one AI video clip to the next.

One scene file holds the place, the camera and where everyone is. Where people end one clip is where
they start the next. Needs Python 3.8 or newer and nothing else.

  floormarks.py new   scene.json                 make a starter scene file
  floormarks.py check scene.json                 list every jump between clips
  floormarks.py pack  scene.json --out out       pictures, wording and numbers for each clip
  floormarks.py seen  scene.json --clip 1 --who mara --x 0.3 --feet 0.9 --facing frame-left
                                                 record what the finished clip really shows
  floormarks.py join  clip1.mp4 clip2.mp4        last frame beside first frame (needs ffmpeg)
  floormarks.py join  clip1.mp4 out/clip_1/end.png    last frame beside the plan
  floormarks.py record  out attempt.json         score a finished clip against the plan
  floormarks.py compare out                      which tool and settings worked best so far

Other programs: floormarks_io.py holds the standard input and output, floormarks_mcp.py is the MCP server.

The same commands work in the light, mid and full versions. floormarks_pose.py and floormarks_body.py,
when they sit beside this file, add 3D arrows and full bodies.
"""
import argparse
import colorsys
import concurrent.futures
import copy
import functools
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unicodedata
import zlib

VERSION = "0.1.1"
HERE = os.path.dirname(os.path.abspath(__file__))

# How far something may drift across a join before it counts as a jump.
MAX_STEP = 0.3     # metres
MAX_TURN = 20.0    # degrees

POSES = {
    "stand": "standing", "walk": "walking, mid-stride", "run": "running, mid-stride", "bend": "bending forward",
    "sit": "sitting", "sit_floor": "sitting on the floor", "kneel": "kneeling", "crouch": "crouching",
    "lie_back": "lying on the back, face up", "lie_front": "lying face down",
    "lie_left": "lying on the left side", "lie_right": "lying on the right side",
}
# For a lying person: where the head points, in degrees clockwise from the way they face.
HEAD_TURN = {"lie_back": 180.0, "lie_front": 0.0, "lie_left": -90.0, "lie_right": 90.0}
UPRIGHT = ("stand", "walk", "run")      # in these poses, going to another place means walking there
# Height of the top of the head, as a share of standing height.
TOP = {"stand": 1.0, "walk": 0.95, "run": 0.91, "bend": 0.79, "sit": 0.76, "sit_floor": 0.54, "kneel": 0.76,
       "crouch": 0.70, "lie_back": 0.14, "lie_front": 0.14, "lie_left": 0.22, "lie_right": 0.22}
# Points on the body as shares of height, from the hips on the map: half the width, how far forward, how high.
# Two points where left and right differ. Somebody lying down is measured toward the head instead of forward.
PARTS = ("head", "shoulders", "elbows", "waist", "hips", "knees", "feet")
OUTLINE = {
    "stand": ((0, 0, 0.94), (0.11, 0, 0.80), (0.15, -0.03, 0.64), (0, 0, 0.67), (0.05, 0, 0.52), (0.05, 0.01, 0.28), (0.05, 0, 0.04)),
    "walk": ((0, 0.02, 0.89), (0.11, 0.01, 0.76), ((-0.17, -0.09, 0.63), (0.16, 0.02, 0.59)), (0, 0.01, 0.63), (0.05, 0, 0.48), ((-0.05, 0.14, 0.27), (0.05, -0.04, 0.23)), ((-0.05, 0.19, 0.04), (0.05, -0.19, 0.06))),
    "run": ((0, 0.08, 0.84), (0.11, 0.06, 0.71), ((-0.27, 0.03, 0.64), (0.20, 0.11, 0.57)), (0, 0.03, 0.58), (0.05, 0, 0.44), ((-0.05, 0.24, 0.46), (0.05, -0.07, 0.20)), ((-0.05, 0.22, 0.23), (0.05, -0.24, 0.04))),
    "bend": ((0, 0.36, 0.73), (0.11, 0.24, 0.66), (0.16, 0.25, 0.49), (0, 0.13, 0.59), (0.05, 0, 0.52), (0.05, 0.02, 0.28), (0.05, -0.03, 0.05)),
    "sit": ((0, -0.02, 0.69), (0.11, -0.01, 0.56), (0.14, 0.03, 0.39), (0, -0.01, 0.43), (0.05, 0, 0.28), (0.05, 0.24, 0.28), (0.05, 0.24, 0.05)),
    "sit_floor": ((0, -0.08, 0.48), (0.11, -0.06, 0.35), (0.19, -0.17, 0.24), (0, -0.03, 0.22), (0.05, 0, 0.07), (0.05, 0.23, 0.15), (0.05, 0.45, 0.05)),
    "kneel": ((0, 0, 0.70), (0.11, 0, 0.57), (0.15, 0.01, 0.40), (0, 0, 0.44), (0.05, 0, 0.29), (0.05, 0, 0.04), (0.05, -0.24, 0.05)),
    "crouch": ((0, 0.16, 0.64), (0.11, 0.12, 0.51), (0.16, 0.17, 0.36), (0, 0.06, 0.40), (0.05, 0, 0.26), (0.05, 0.22, 0.15), (0.05, 0.01, 0.05)),
    "lie": ((0, 0.41, 0.1), (0.11, 0.28, 0.1), (0.17, 0.14, 0.1), (0, 0.15, 0.1), (0.05, 0, 0.1), (0.05, -0.24, 0.1), (0.05, -0.48, 0.1)),
}
SHARE = (0.1, 0.2, 0.1, 0.18, 0.14, 0.18, 0.1)      # roughly how much of a body each part is
THICK = (0.06, 0.05, 0.035, 0.085, 0.06, 0.045, 0.04)       # and how far it reaches out from its point
SLIVER = 0.05       # less of a body than this does not count as seen
# Where a body touches the floor, as shares of height: how far in front of the hips, and how far to each side.
TOUCH = {"stand": ((0.10, 0.07), (-0.04, 0.07)), "walk": ((0.28, 0.07), (-0.12, 0.07)), "run": ((-0.15, 0.07),), "bend": ((0.08, 0.07), (-0.06, 0.07)), "sit": ((0.34, 0.07), (0.21, 0.07)),
         "sit_floor": ((0.48, 0.07), (-0.08, 0.08), (-0.14, 0.22)), "kneel": ((0.03, 0.08), (-0.37, 0.07)), "crouch": ((0.10, 0.07), (-0.02, 0.07))}
ARROWS = ("torso", "head", "legs", "left_arm", "right_arm", "left_leg", "right_leg")
COMPASS = {"north": 0, "northeast": 45, "east": 90, "southeast": 135, "south": 180, "southwest": 225,
           "west": 270, "northwest": 315}
COLOURS = ("#d1495b", "#2e86ab", "#e09f3e", "#5b8e3e", "#7b4fa3", "#3aa6a0", "#b5651d", "#5c6773")
VIEW_ANGLES = {"camera": 0, "three-quarter-right": 45, "frame-right": 90, "away-right": 135, "away": 180,
               "away-left": -135, "frame-left": -90, "three-quarter-left": -45}


class Problem(Exception):
    """Something in the scene file or the command that the user can put right."""


def need(ok, text):
    if not ok:
        raise Problem(text)


def number(value, where, low=-1e4, high=1e4):
    need(isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value),
         "%s must be a number, not %r" % (where, value))
    need(low <= value <= high, "%s must be between %g and %g, not %g" % (where, low, high, value))
    return float(value)


def point(value, where):
    need(isinstance(value, (list, tuple)) and len(value) == 2, "%s must be [x, y] in metres" % where)
    return (number(value[0], where + "[0]"), number(value[1], where + "[1]"))


def known(raw, allowed, where):
    """Reject misspelt keys: a silent typo here is exactly the kind of mistake this tool exists to stop."""
    need(isinstance(raw, dict), "%s must be a JSON object" % where)
    for key in raw:
        need(key in allowed or key.startswith("_"),
             "%s has an unknown key %r. Allowed: %s" % (where, key, ", ".join(sorted(allowed))))


def wrap(angle):
    """Any angle as -180..180."""
    return (angle + 180.0) % 360.0 - 180.0


def bearing(a, b):
    """Compass direction from a to b on the map: 0 is up the map, 90 is right."""
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360.0


def heading(degrees):
    r = math.radians(degrees)
    return (math.sin(r), math.cos(r))


def rgb(text, where="color"):
    need(isinstance(text, str) and re.match(r"^#[0-9a-fA-F]{6}$", text), "%s must look like #d1495b" % where)
    return tuple(int(text[i:i + 2], 16) for i in (1, 3, 5))


def words_of(raw, key, default=""):
    """A text from the scene file. null counts as left out."""
    return default if raw.get(key) is None else str(raw[key]).strip()


def way_of(value, where):
    """A direction on the map: degrees, or a compass word."""
    if isinstance(value, str):
        need(value in COMPASS, "%s must be degrees or a compass word such as east, not %r" % (where, value))
        return float(COMPASS[value])
    return number(value, where)


def shade(colour, k):
    """k below 1 darkens, above 1 lightens."""
    if k <= 1:
        return tuple(int(c * k) for c in colour)
    return tuple(int(c + (255 - c) * (k - 1)) for c in colour)


@functools.lru_cache(maxsize=None)
def extra(name):
    """Load floormarks_pose or floormarks_body if this version has it."""
    if not os.path.isfile(os.path.join(HERE, name + ".py")):
        return None
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    sys.modules.setdefault("floormarks", sys.modules[__name__])
    return __import__(name)


# ---------------------------------------------------------------- camera

class Camera:
    """A camera on the map. Lens is in 35 mm terms: 24 wide, 35 normal, 50 to 85 close."""

    def __init__(self, at, up, aim, lens, size):
        self.at, self.up, self.aim, self.lens, self.size = at, up, aim, lens, size
        self.pos = (at[0], at[1], up)
        f = [aim[0] - at[0], aim[1] - at[1], aim[2] - up]
        need(math.hypot(f[0], f[1]) > 0.049, "a camera cannot look straight up or down")
        n = math.sqrt(sum(c * c for c in f))
        self.f = tuple(c / n for c in f)
        h = math.hypot(self.f[0], self.f[1])
        self.r = (self.f[1] / h, -self.f[0] / h, 0.0)
        self.u = (self.r[1] * self.f[2], -self.r[0] * self.f[2], self.r[0] * self.f[1] - self.r[1] * self.f[0])
        w, hh = size
        half = 18.0 / lens
        self.tx, self.ty = (half, half * hh / w) if w >= hh else (half * w / hh, half)

    def local(self, p):
        """A map point as seen by the camera: right, up, forward, in metres."""
        d = (p[0] - self.pos[0], p[1] - self.pos[1], p[2] - self.pos[2])
        return tuple(d[0] * a[0] + d[1] * a[1] + d[2] * a[2] for a in (self.r, self.u, self.f))

    def turn(self, v):
        """A direction in camera terms: frame right, frame up, toward the camera."""
        r, u, f = (v[0] * a[0] + v[1] * a[1] + v[2] * a[2] for a in (self.r, self.u, self.f))
        return (r, u, -f)

    def flat(self, q):
        """Camera-side point to pixels."""
        w, h = self.size
        return ((1 + q[0] / q[2] / self.tx) * w / 2, (1 - q[1] / q[2] / self.ty) * h / 2)

    def frame(self, p):
        """Where a map point lands in the picture: x and y from 0 to 1, and its distance. None if behind."""
        q = self.local(p)
        if q[2] < 0.05:
            return None
        x, y = self.flat(q)
        return (x / self.size[0], y / self.size[1], math.dist(p, self.pos))

    def above(self, at):
        """Is this spot seen from so high up that directions run to the top and bottom of the picture, not away from and toward the camera?
        A spot may have its height as a third number."""
        return self.f[2] < -0.77 or self.up - (at[2] if len(at) > 2 else 0.8) > 1.6 * math.dist(self.at, at[:2])

    def drift(self, at):
        """How a step along the map's x and y moves this spot in the picture: (right, down) for each."""
        x, y, z = self.local(at if len(at) > 2 else (at[0], at[1], 0.8))
        return [(self.r[k] * z - x * self.f[k], y * self.f[k] - self.u[k] * z) for k in (0, 1)] if z > 0.05 else None

    def view_angle(self, at, facing):
        """0 faces the camera, 90 faces frame right, 180 has its back to us, -90 faces frame left.
        In a shot from above, 0 is the bottom of the picture and 180 the top."""
        (dx, dy), step = heading(facing), self.drift(at) if self.above(at) else None
        if step:
            return math.degrees(math.atan2(dx * step[0][0] + dy * step[1][0], dx * step[0][1] + dy * step[1][1]))
        wx, wy = at[0] - self.at[0], at[1] - self.at[1]
        return math.degrees(math.atan2(dx * wy - dy * wx, -(dx * wx + dy * wy)))

    def facing_from_view(self, at, angle):
        """The reverse: a direction seen in the picture, turned back into a map direction."""
        step = self.drift(at) if self.above(at) else None
        if step:
            (a, c), (b, d), (r, down) = step[0], step[1], heading(angle)
            k = 1 if a * d - b * c > 0 else -1
            return bearing((0, 0), (k * (r * d - b * down), k * (a * down - r * c)))
        return (bearing(self.at, at) + 180.0 - angle) % 360.0

    def ray(self, x, y):
        """The direction from the camera through a picture position."""
        a, b = (2 * x - 1) * self.tx, (1 - 2 * y) * self.ty
        return [self.f[i] + a * self.r[i] + b * self.u[i] for i in range(3)]

    def floor_point(self, x, y, height=0.0):
        """The map point under picture position x, y, for something at this height above the floor."""
        ray = self.ray(x, y)
        need(abs(ray[2]) > 1e-4, "that picture position is on the horizon, so it has no place on the map")
        t = (height - self.up) / ray[2]
        need(0.04 < t < 500, "that picture position is above the horizon, so it has no place on the map")
        return (self.at[0] + t * ray[0], self.at[1] + t * ray[1])

    def same_as(self, other):
        return (math.dist(self.pos, other.pos) < 0.05 and math.dist(self.f, other.f) < 0.02
                and abs(self.lens - other.lens) < 0.5)


# ---------------------------------------------------------------- scene

CAMERA = {"at", "up", "aim", "aim_up", "lens"}
# How much of the body the picture shows from top to bottom, the height of the camera (None: level with the aim; below 1: above their floor; else above their heads), and the lens.
SHOTS = {"close": (None, None, 50), "medium": (None, None, 40), "full": (1.25, None, 35), "wide": (1.9, None, 28), "low": (1.3, 0.3, 28), "high": (1.5, 1.3, 28), "over": (None, None, 35)}


# What a thing can be without a shape of its own: the size and the height it has if none are given.
FORMS = {"box": ([0.6, 0.6], 1.0), "car": ([1.8, 4.4], 1.45)}


class Clip:
    pass


class Spot(str):
    """Where the camera was before a cut. Somebody who looked into it goes on looking there, so the head does not turn at the join."""

    def __new__(cls, p):
        spot = super().__new__(cls, "%.2f,%.2f,%.2f" % tuple(p))
        spot.point = tuple(p)
        return spot


class Scene:
    def __init__(self, data):
        known(data, {"floormarks", "place", "frame", "things", "people", "clips"}, "the scene file")
        place = data.get("place") or {}
        known(place, {"name", "look", "width", "depth", "walls"}, "place")
        self.name = ": ".join(t.rstrip(".") for t in (words_of(place, "name"), words_of(place, "look")) if t)
        self.width = number(place.get("width", 6), "place.width", 0.5, 1000)
        self.depth = number(place.get("depth", 6), "place.depth", 0.5, 1000)
        self.walls = number(place.get("walls", 0), "place.walls", 0, 500)
        self.ratio = words_of(data, "frame", "16:9")
        m = re.match(r"^(\d+(?:\.\d+)?):(\d+(?:\.\d+)?)$", self.ratio)
        need(m and float(m.group(1)) > 0 and float(m.group(2)) > 0, 'frame must look like "16:9" or "9:16"')
        a, b = float(m.group(1)), float(m.group(2))
        need(0.2 <= a / b <= 5, "frame is too narrow or too wide")
        long = 1280
        self.size = (long, int(round(long * b / a / 2)) * 2) if a >= b else (int(round(long * a / b / 2)) * 2, long)
        self.props = self.things = {k: self._thing(k, v) for k, v in self._table(data, "things")}      # props stays as it is; things is how they are at one moment
        self.people = {k: self._person(k, v, i) for i, (k, v) in enumerate(self._table(data, "people"))}
        need(self.people, "the scene file needs at least one person under people")
        both = set(self.things) & set(self.people)
        need(not both, "%s is both a thing and a person; rename one" % ", ".join(sorted(both)))
        for word in list(self.things) + list(self.people):
            need(word not in COMPASS and word != "camera" and word != "t", "%r is a reserved word; use another name" % word)
        self.empty, self.looks = {}, {}
        clips = data.get("clips")
        need(isinstance(clips, list) and clips, "the scene file needs a list of clips")
        self.clips = []
        for i, raw in enumerate(clips):
            self.clips.append(self._clip(i, raw))

    @staticmethod
    def _table(data, key):
        table = data.get(key) or {}
        need(isinstance(table, dict), "%s must be a JSON object of name: details" % key)
        rows = [(k, v) for k, v in table.items() if not k.startswith("_")]
        for k, _ in rows:
            need(re.match(r"^\w[\w -]{0,60}$", k), "%s: %r cannot be used as a name. Use letters, digits, spaces, - and _" % (key, k))
        return rows

    @staticmethod
    def _thing(key, raw):
        where = "things.%s" % key
        known(raw, {"at", "size", "height", "seat", "base", "turn", "label", "solid", "color", "shape", "form", "look", "now"}, where)
        need("at" in raw, "%s needs at: [x, y]" % where)
        form = raw.get("form", "box")
        need(isinstance(form, str) and form in FORMS, "%s.form must be one of: %s" % (where, ", ".join(FORMS)))
        size = point(raw.get("size", FORMS[form][0]), where + ".size")
        need(min(size) > 0, "%s.size must be above zero" % where)
        height, shape = number(raw.get("height", FORMS[form][1]), where + ".height", 0.01, 500), raw.get("shape")
        need(shape is None or isinstance(shape, str) or (isinstance(shape, list) and all(isinstance(k, str) for k in shape)), "%s.shape must be text, or a list of lines" % where)
        need(isinstance(raw.get("solid", True), bool), "%s.solid must be true or false" % where)
        return {"at": point(raw["at"], where + ".at"), "size": size,
                "height": height, "seat": number(raw.get("seat", height * 0.32 if form == "car" else height), where + ".seat", 0.01, height),
                "base": number(raw.get("base", 0), where + ".base", 0, 500),
                "turn": way_of(raw.get("turn", 0), where + ".turn"), "form": form, "look": words_of(raw, "look").rstrip("."), "now": words_of(raw, "now").rstrip("."),
                "label": words_of(raw, "label", key.replace("_", " ")),
                "solid": bool(raw.get("solid", min(size) >= 0.3 and height >= 0.15)),
                "color": rgb(raw.get("color", "#9aa5b1"), where + ".color"), "shape": shape}

    @staticmethod
    def _person(key, raw, i):
        where = "people.%s" % key
        known(raw, {"name", "look", "color", "height", "build", "pictures", "keep", "voice"}, where)
        shown = raw.get("pictures") or []
        need(isinstance(shown, list) and all(isinstance(k, str) and k.strip() for k in shown), "%s.pictures must be a list of files or web addresses" % where)
        build = raw.get("build", "average")
        need(isinstance(build, str) and build in ("slim", "average", "broad"), "%s.build must be slim, average or broad" % where)
        return {"name": words_of(raw, "name", key.replace("_", " ").title()), "look": words_of(raw, "look"),
                "color": rgb(raw.get("color", COLOURS[i % len(COLOURS)]), where + ".color"),
                "height": number(raw.get("height", 1.7), where + ".height", 0.4, 3), "build": build,
                "pictures": list(shown), "keep": words_of(raw, "keep").rstrip("."), "voice": words_of(raw, "voice").rstrip(".")}

    # -- one moment in time

    def then(self, things):
        """The same scene at a moment when its things are like this."""
        if things == self.things:
            return self
        other = copy.copy(self)
        other.things, other.looks, other.solids, other.kept = things, {}, None, None
        return other

    def split(self, changes, where):
        """The people and the things that some changes name."""
        need(isinstance(changes, dict), "%s must be a JSON object of name: state" % where)
        return {k: v for k, v in changes.items() if k not in self.props}, {k: v for k, v in changes.items() if k in self.props}

    def moved(self, changes, where):
        """The scene after its things have changed. What is not mentioned stays as it is, null takes a thing away, and {} brings it in as it was described."""
        out = dict(self.things)
        for key, raw in changes.items():
            spot = "%s.%s" % (where, key)
            if raw is None:
                out.pop(key, None)
                continue
            known(raw, {"at", "turn", "base", "size", "height", "color", "now"}, spot)
            t = dict(out.get(key) or self.props[key])
            plain = t["seat"] >= t["height"]
            if "at" in raw:
                t["at"] = point(raw["at"], spot + ".at")
            if "turn" in raw:
                t["turn"] = way_of(raw["turn"], spot + ".turn")
            if "base" in raw:
                t["base"] = number(raw["base"], spot + ".base", 0, 500)
            if "size" in raw:
                t["size"] = point(raw["size"], spot + ".size")
                need(min(t["size"]) > 0, "%s.size must be above zero" % spot)
            if "height" in raw:
                t["height"] = number(raw["height"], spot + ".height", 0.01, 500)
                t["seat"] = t["height"] if plain else min(t["seat"], t["height"])
            if "color" in raw:
                t["color"] = rgb(raw["color"], spot + ".color")
            if "now" in raw:
                t["now"] = words_of(raw, "now").rstrip(".")
            out[key] = t
        return self.then({k: out[k] for k in self.props if k in out})

    def riding(self, states, was):
        """Whoever is on a thing that has moved since then goes along with it."""
        out = dict(states)
        for who, st in states.items():
            a, b = was.things.get(st["on"]), self.things.get(st["on"])
            if st["ground"] and st["ground"] not in self.things:
                st = out[who] = dict(st, ground=None)
            if a and b and (a["at"] != b["at"] or a["turn"] != b["turn"]):
                out[who] = dict(st, at=on_board(a, b, st["at"]), facing=(st["facing"] + b["turn"] - a["turn"]) % 360.0)
        return out

    def _direction(self, value, here, states, cam_at, where):
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return number(value, where) % 360.0
        need(isinstance(value, (str, list)), "%s must be degrees, a name or a point [x, y], not %r" % (where, value))
        if isinstance(value, list):
            target = point(value, where)
        elif value in COMPASS:
            return float(COMPASS[value])
        elif value == "camera":
            target = cam_at
        elif value in self.things:
            target = self.things[value]["at"]
        elif value in states:
            target = states[value]["at"]
        else:
            raise Problem("%s: %r is not a direction. Use degrees (0 is up the map, 90 is right), camera, or one of: %s"
                          % (where, value, ", ".join(list(self.things) + list(states))))
        need(math.dist(here, target) > 0.05, "%s: %r is at the same spot, so it gives no direction" % (where, value))
        return bearing(here, target)

    def states(self, changes, before, cam, where):
        """Everyone's state after these changes. What is not mentioned does not change."""
        need(isinstance(changes, dict), "%s must be a JSON object of person: state" % where)
        cam_at = cam[:2]
        now = {k: dict(v, arrows=dict(v["arrows"])) for k, v in before.items()}
        turning = []
        for who, raw in changes.items():
            if who.startswith("_"):
                continue
            spot = "%s.%s" % (where, who)
            need(who in self.people, "%s: there is no person called %r under people, and no thing either" % (where, who))
            if raw is None:
                now.pop(who, None)
                continue
            known(raw, {"at", "facing", "pose", "head_to", "look", "arrows", "on", "lift", "keep_facing", "now"}, spot)
            fresh = who not in now
            st = now.get(who) or {"at": None, "facing": 0.0, "pose": "stand", "arrows": {}, "ground": None, "lift": 0.0, "now": ""}
            if fresh:
                need("at" in raw, "%s appears for the first time, so it needs at: [x, y]" % spot)
                need("facing" in raw or "head_to" in raw, "%s appears for the first time, so it needs a facing" % spot)
            if "at" in raw:
                st["at"] = point(raw["at"], spot + ".at")
                if not st["ground"] or not inside(self.things[st["ground"]], st["at"]):
                    st["ground"] = None
            if "pose" in raw:
                need(isinstance(raw["pose"], str) and raw["pose"] in POSES, "%s.pose %r is not known. Use one of: %s" % (spot, raw["pose"], ", ".join(POSES)))
                if raw["pose"] != st["pose"]:
                    look = st["arrows"].get("head")
                    st["arrows"] = {"head": look} if isinstance(look, str) else {}
                st["pose"] = raw["pose"]
            if {"at", "facing", "head_to", "pose"} & set(raw):
                st["arrows"] = {k: v for k, v in st["arrows"].items() if not isinstance(v, Spot)}
            need(isinstance(raw.get("arrows") or {}, dict), "%s.arrows must be a JSON object, like {\"right_arm\": [0, 1, 0]}" % spot)
            changed = dict(raw.get("arrows") or {})
            if "look" in raw:
                changed["head"] = raw["look"]
            for name, v in changed.items():
                need(name in ARROWS, "%s.arrows.%s is not known. Use: %s" % (spot, name, ", ".join(ARROWS)))
                if v is None:
                    st["arrows"].pop(name, None)
                    continue
                if isinstance(v, str):
                    need(name in ("head", "left_arm", "right_arm"), "%s.arrows.%s must be [right, forward, up]" % (spot, name))
                    need(v == "camera" or v in self.things or v in self.people, "%s: %s cannot aim at %r; use camera, a thing or a person" % (spot, name, v))
                    need(v != who, "%s: nobody can look or point at themselves" % spot)
                    st["arrows"][name] = v
                    continue
                need(isinstance(v, (list, tuple)) and len(v) == 3, "%s.arrows.%s must be [right, forward, up]" % (spot, name))
                v = [number(c, "%s.arrows.%s" % (spot, name), -1.5, 1.5) for c in v]
                need(math.sqrt(sum(c * c for c in v)) > 0.05, "%s.arrows.%s has no length" % (spot, name))
                st["arrows"][name] = v
            if "on" in raw:
                need(raw["on"] is None or (isinstance(raw["on"], str) and raw["on"] in self.things), "%s.on must name a thing" % spot)
                st["ground"] = raw["on"] or ""
            if "lift" in raw:
                st["lift"] = number(raw["lift"], spot + ".lift", 0, 100)
            if "now" in raw:
                st["now"] = words_of(raw, "now").rstrip(".")
            st["keep_facing"] = bool(raw.get("keep_facing", False))
            now[who] = st
            turning.append((who, raw, spot, changed))
        for who, raw, spot, changed in turning:
            st = now[who]
            for name, v in changed.items():
                need(not isinstance(v, str) or v not in self.people or v in now, "%s: %s aims at %r, who is not in the scene at that moment" % (spot, name, v))
            need(not ("facing" in raw and "head_to" in raw), "%s: give facing or head_to, not both" % spot)
            if "facing" in raw:
                st["facing"] = self._direction(raw["facing"], st["at"], now, cam_at, spot + ".facing")
            elif "head_to" in raw:
                turn = head_turn(st)
                need(turn is not None, "%s.head_to only works for someone lying down; use facing" % spot)
                st["facing"] = (self._direction(raw["head_to"], st["at"], now, cam_at, spot + ".head_to") - turn) % 360.0
        for st in now.values():
            st["on"] = self.support(st)
        self.aim_arrows(now, cam)
        return now

    def support(self, st):
        """What carries somebody: the thing named with on. For a person who sits or lies, also the chair or bed at that spot, and the stage that stands on."""
        if not resting(st) or st["ground"] == "" or (st["lift"] > 0.3 and not st["ground"]):       # "" is an on: null in the scene file, for somebody under a table. Who flies over a car does not lie on it
            return st["ground"] or None
        key = st["ground"]
        while True:
            level, tops = self.seat({"on": key}), []
            for k, t in self.things.items():
                up = t["base"] + t["seat"] - level
                if k != key and t["solid"] and -0.1 <= t["base"] - level < 0.6 and 0.02 < up < 1.6 and inside(t, st["at"]):
                    tops.append(((t["seat"] < t["height"], -abs(up - 0.45)) if st["pose"] == "sit" else (up,), k))
            if not tops:
                return key
            key = max(tops)[1]

    def aim_arrows(self, states, cam):
        """Work out where each look or point aimed at a name goes, now that everyone has a place."""
        for who, st in states.items():
            st["targets"] = {}
            for name, v in list(st["arrows"].items()):
                if isinstance(v, str):
                    if isinstance(v, Spot):
                        st["targets"][name] = v.point
                    elif v == "camera":
                        st["targets"][name] = tuple(cam)
                    elif v in self.things:
                        t = self.things[v]
                        st["targets"][name] = t["at"] + (t["base"] + t["height"] / 2,)
                    elif v in states:
                        st["targets"][name] = states[v]["at"] + (self.level(v, states[v], 0.94),)     # their eyes
                    else:
                        del st["arrows"][name]      # that person has left

    def level(self, who, st, share):
        """Height above the floor of a share of someone's body, from the lowest point (0) to the top of the head (1), in the pose they are in."""
        h, low = self.people[who]["height"], self.rest(st)
        top = low + h * TOP[st["pose"]]
        if st["pose"] == "sit" and st["on"]:        # on a high seat the feet hang
            low, top = max(low, self.seat(st) - 0.305 * h), self.seat(st) + 0.545 * h
        return low + (top - low) * share + st["lift"]

    def middle(self, who, st):
        """The middle of the body, straight above the hips' place on the map."""
        return st["at"] + (self.level(who, st, 0.55),)

    def camera(self, raw, states, where):
        known(raw, CAMERA, where)
        need("at" in raw, "%s needs at: [x, y]" % where)
        at = point(raw["at"], where + ".at")
        up = number(raw.get("up", 1.5), where + ".up", 0.05, 500)
        aim, high = raw.get("aim"), 1.0
        if isinstance(aim, str) and aim in states:
            aim, high = states[aim]["at"], self.level(aim, states[aim], 0.7)
        elif isinstance(aim, str) and aim in self.things:
            t = self.things[aim]
            aim, high = t["at"], t["base"] + t["height"] / 2
        elif isinstance(aim, str) and (aim in self.people or aim in self.props):
            raise Problem("%s.aim: %s is not in the scene at that moment" % (where, aim))
        else:
            need(not isinstance(aim, str), "%s.aim: there is no thing or person called %r" % (where, aim))
            aim = point(aim, where + ".aim")
        high = number(raw.get("aim_up", high), where + ".aim_up", 0, 500)
        need(math.dist(at, aim) > 0.05, "%s looks straight up or down, or at its own place. Move it a little, or change its aim" % where)
        return Camera(at, up, (aim[0], aim[1], high), number(raw.get("lens", 35), where + ".lens", 8, 400), self.size)

    def named_shot(self, raw, states, before, where):
        """A shot given by its name, as a place, a height, an aim and a lens. What is given besides the name wins."""
        name = raw["shot"]
        need(isinstance(name, str) and name in SHOTS, "%s.shot must be one of: %s" % (where, ", ".join(SHOTS)))
        need("at" not in raw, "%s: give shot or at, not both" % where)
        on = raw.get("on")
        need(on is None or isinstance(on, str) or (isinstance(on, list) and on and all(isinstance(k, str) for k in on)), "%s.on must be a person, or a list of people" % where)
        crowd = [on] if isinstance(on, str) else list(on or states)
        for who in crowd + ([raw["over"]] if "over" in raw else []):
            need(isinstance(who, str) and (who in states or (who in self.things and name != "over")), "%s: %r is not in the scene at that moment" % (where, who))
        cars, crowd = [self.things[w] for w in crowd if w in self.things], [w for w in crowd if w in states]
        need(crowd or cars, "%s: nobody is in the scene at that moment, so give the camera a place (at)" % where)
        share, up, lens = SHOTS[name]
        lens = number(raw.get("lens", lens), where + ".lens", 8, 400)
        eye = before.at if before else (self.width / 2, -max(2.5, self.depth * 0.7))        # stay on the side where the camera was: left and right must not swap
        out = {"lens": lens}
        if name == "over":
            need("over" in raw and len(crowd) == 1 and raw["over"] != crowd[0], '%s: say whose shoulder and at whom, like {"shot": "over", "over": "a", "on": "b"}' % where)
            a, b = states[raw["over"]], states[crowd[0]]
            need(math.dist(a["at"], b["at"]) > 0.3, "%s: they stand too close together for a shot over the shoulder" % where)
            (dx, dy), tall = heading(bearing(b["at"], a["at"])), self.people[raw["over"]]["height"]
            side_ = 1 if (eye[0] - a["at"][0]) * dy - (eye[1] - a["at"][1]) * dx > 0 else -1
            wide = side_ * (0.35 if self.size[0] < self.size[1] else 0.5)
            out.update(at=[a["at"][0] + dx * 0.9 + dy * wide, a["at"][1] + dy * 0.9 - dx * wide], up=max(0.3, self.level(raw["over"], a, 1.0) - 0.08 * tall), aim=crowd[0])
        else:
            need("over" not in raw, '%s.over goes with "shot": "over"' % where)
            half = Camera((0, 0), 1.0, (0, 1, 1.0), lens, self.size)
            spots = [states[w]["at"] for w in crowd] + [q for t in cars for q in corners(t)]
            x, y = (sum(p[i] for p in [states[w]["at"] for w in crowd] + [t["at"] for t in cars]) / (len(crowd) + len(cars)) for i in (0, 1))
            low, top = min([self.level(w, states[w], 0.0) for w in crowd] + [t["base"] for t in cars]), max([self.level(w, states[w], 1.0) for w in crowd] + [t["base"] + t["height"] for t in cars])
            flat = [w for w in crowd if head_turn(states[w]) is not None]
            tall = max([self.people[w]["height"] for w in crowd] + [t["height"] for t in cars])
            way = self._shot_from(raw.get("from"), crowd, states, (x, y), eye, where + ".from", cars)
            if name == "close" and len(crowd) == 1 and not cars:
                x, y, top = crown(self, crowd[0], states[crowd[0]])
                high, aim_up = 0.42 * tall, top - 0.10 * tall if not flat else top
            elif name == "medium":
                high, aim_up = max(0.75 * tall, 0.5), max(top - 0.32 * tall, low + 0.2)
            else:
                high, aim_up = max(share * (top - low), 0.9), (low + top) / 2
            dx, dy = heading(way)
            across_ = max(abs(p[0] * dy - p[1] * dx - (x * dy - y * dx)) for p in spots) * 2 + (0.5 if name == "close" else 1.0) + (0.8 * tall if flat and name != "close" else 0)
            near = max((p[0] - x) * dx + (p[1] - y) * dy for p in spots)
            far = max(high / (2 * half.ty), across_ / (2 * half.tx) if len(crowd) > 1 or cars or (flat and name != "close") else 0) + max(near, 0)
            far = number(raw.get("distance", max(far, 0.6)), where + ".distance", 0.2, 500)
            out.update(at=[x + dx * far, y + dy * far], up=aim_up + 0.05 if up is None else low + up if up < 1 else top + up, aim_up=aim_up,
                       aim=crowd[0] if len(crowd) == 1 and not flat and not cars else [x, y])
        return dict(out, **{k: raw[k] for k in ("up", "aim", "aim_up") if k in raw})

    def _shot_from(self, value, crowd, states, middle, eye, where, cars=()):
        """The compass direction in which the camera stands, seen from the people it films."""
        sides = ("front", "front-right", "right", "back-right", "back", "back-left", "left", "front-left")
        spots = [states[w] for w in crowd] + [dict(t, facing=t["turn"]) for t in cars]
        st = spots[0]
        if value is None:
            if len(spots) > 1:          # across the line between them
                line = bearing(st["at"], spots[-1]["at"])
                ways = (line + 90, line - 90)
            else:
                ways = (st["facing"] + 35, st["facing"] - 35)
            return min(ways, key=lambda w: abs(wrap(w - bearing(middle, eye)))) % 360
        if isinstance(value, str) and value in sides:
            need(len(spots) == 1, "%s: %r needs one person. For several people use degrees or a compass word, such as south" % (where, value))
            return (st["facing"] + 45 * sides.index(value)) % 360
        need(value in COMPASS if isinstance(value, str) else True, "%s must be degrees, a compass word, or one of: %s" % (where, ", ".join(sides)))
        return float(COMPASS[value]) if isinstance(value, str) else number(value, where) % 360

    def camera_step(self, old, change, states, where):
        """The camera after a change: (what stands in the scene file, the camera, how far it circles on the way there)."""
        known(change, CAMERA | {"shot", "on", "from", "over", "distance", "orbit"}, where)
        raw_, cam = old
        if "shot" in change:
            need("orbit" not in change, "%s: give shot or orbit, not both" % where)
            raw = self.named_shot(change, states, cam, where)
            return raw, self.camera(raw, states, where), 0.0
        need(not {"on", "from", "over"} & set(change), "%s: on, from and over go with shot" % where)
        raw = dict(raw_, **{k: v for k, v in change.items() if k in CAMERA})
        if isinstance(change.get("aim"), str) and "aim_up" not in change:
            raw.pop("aim_up", None)
        turn = number(change.get("orbit") or 0, where + ".orbit", -1440, 1440)
        if turn or "distance" in change:
            need("at" not in change, "%s: orbit and distance say where the camera goes, so leave out at" % where)
            goal = self.camera(dict(raw, at=[cam.at[0] + (500 if cam.at[0] < 9000 else -500), cam.at[1]]), states, where).aim        # only to find the aim
            dx, dy = cam.at[0] - cam.aim[0], cam.at[1] - cam.aim[1]
            far = number(change.get("distance", math.hypot(dx, dy)), where + ".distance", 0.2, 500)
            way = heading(bearing((0, 0), (dx, dy)) - turn)
            raw["at"] = [goal[0] + way[0] * far, goal[1] + way[1] * far]
        return raw, self.camera(raw, states, where), turn

    def shown(self, cam):
        """The things this camera sees. A wall it looks through from outside is left out, and so are the window and the door in it."""
        gone = [(k, edge) for k, edge, out in ((0, 0.0, cam.at[0] < 0), (0, self.width, cam.at[0] > self.width), (1, 0.0, cam.at[1] < 0), (1, self.depth, cam.at[1] > self.depth))
                if out and self.walls]
        return {key: t for key, t in self.things.items() if not any(all(abs(p[k] - edge) < 0.3 for p in corners(t)) for k, edge in gone)}

    def rest(self, st):
        """Height of the surface under a person who is lying, kneeling or standing on something. A sitter's feet stay on the floor, or on the stage the chair is on."""
        if st["pose"] != "sit" or not st["on"]:
            return self.seat(st)
        base = self.things[st["on"]]["base"] + 0.05
        return max([t["base"] + t["height"] for t in self.things.values() if t["solid"] and 0.05 < t["base"] + t["height"] <= base and inside(t, st["at"])], default=0.0)

    def seat(self, st):
        """Height of what carries somebody. In a car that is the seat for a sitter, and for anybody else the bonnet or the roof."""
        if not st["on"]:
            return 0.0
        t = self.things[st["on"]]
        if t["form"] == "car" and st.get("pose", "sit") != "sit":
            return max(b["base"] + b["height"] for i, b in enumerate(pieces(t)) if i == 0 or inside(b, st["at"]))
        return t["base"] + t["seat"]

    # -- clips

    def _clip(self, i, raw):
        where = "clips[%d]" % i
        known(raw, {"id", "seconds", "camera", "camera_end", "start", "beats", "end", "action", "jump", "seen"}, where)
        c, before = Clip(), self.clips[-1] if self.clips else None
        c.id = words_of(raw, "id", str(i + 1))
        need(re.match(r"^[A-Za-z0-9_-]{1,40}$", c.id), "%s.id may only use letters, digits, - and _" % where)
        need(c.id.lower() not in [k.id.lower() for k in self.clips], "%s.id %r is used twice" % (where, c.id))
        where = "clip %s" % c.id
        c.seconds = number(raw.get("seconds", 5), where + ".seconds", 0.2, 600)
        c.action, c.jump = words_of(raw, "action"), raw.get("jump")
        need(c.jump is None or (isinstance(c.jump, str) and c.jump.strip()), '%s.jump must say why, for example "next morning"' % where)
        c.guessed_camera = not raw.get("camera") and before is None
        cam, home = raw.get("camera") or (before.cam_raw if before else {}), (self.width / 2, -max(2.5, self.depth * 0.7))
        beats, last_raw = raw.get("beats") or [], raw.get("camera_end") or {}
        known(cam, CAMERA | {"shot", "on", "from", "over", "distance"}, where + ".camera")
        known(last_raw, CAMERA | {"shot", "on", "from", "over", "distance", "orbit"}, where + ".camera_end")
        need(isinstance(beats, list), "%s.beats must be a list, like [{\"t\": 1.5, ...}]" % where)
        for j, beat in enumerate(beats):
            need(isinstance(beat, dict) and "t" in beat, "%s.beats[%d] needs t, in seconds" % (where, j))
        steps = [b.get("camera") or {} for b in beats] + [last_raw]
        if c.guessed_camera:
            cam = {"at": list(home)}
        need("at" in cam or "shot" in cam, "%s.camera needs at: [x, y], or a shot" % where)
        need("distance" not in cam or "shot" in cam, "%s.camera.distance goes with a shot. Otherwise at says it" % where)
        place_of = lambda k: point(k["at"], where + ".camera.at") + (number(k.get("up", 1.5), where + ".camera.up", 0.05, 500),)
        free = "shot" in cam or any(steps[:-1]) or {"shot", "orbit", "distance"} & set(last_raw)       # then the places of the camera depend on the people
        guess = before.cam_end.pos if before else home + (1.5,)
        first = guess if "shot" in cam else place_of(cam)
        final = first if free else place_of(dict(cam, **last_raw))
        spot_at = lambda t: tuple(p + (q - p) * t / c.seconds for p, q in zip(first, final))
        self._people_of(c, raw, before, spot_at, where)
        self._camera_of(c, dict(cam), steps, before, where)
        if free:        # now it is known where the camera is, so whoever looks or turns to it can do that
            spots = {t: blend(self, c, t).pos for t, _ in c.keys}
            self._people_of(c, raw, before, spots.get, where)
            self._camera_of(c, dict(cam), steps, before, where)
        who, what = self.split(raw.get("seen") or {}, where + ".seen")
        c.after = c.last.moved(what, where + ".seen")
        c.leaves = c.after.states(who, c.after.riding(c.end, c.last), c.cam_end.pos, where + ".seen")
        c.seen = sorted(raw.get("seen") or {})
        return c

    def _people_of(self, c, raw, before, camera_spot, where):
        """Where everybody is at the start, at each beat and at the end. c.stages is the scene with its things as they are at those moments."""
        c.carried, cam_at, was = before.leaves if before else {}, camera_spot(0.0), before.after if before else self
        if before and math.dist(before.cam_end.pos, cam_at) > 0.05:
            eye = Spot(before.cam_end.pos)
            c.carried = {w: dict(s, arrows={k: eye if v == "camera" else v for k, v in s["arrows"].items()}) for w, s in c.carried.items()}
        who, what = self.split(raw.get("start") or {}, where + ".start")
        stage = was.moved(what, where + ".start")
        start = stage.states(who, stage.riding(c.carried, was), cam_at, where + ".start")
        c.keys, c.stages, last = [(0.0, start)], [(0.0, stage)], start
        beats, c.notes = raw.get("beats") or [], []
        for j, beat in enumerate(beats):
            spot = "%s.beats[%d]" % (where, j)
            t = number(beat["t"], spot + ".t", 0, c.seconds)
            need(c.keys[-1][0] < t < c.seconds, "%s.t must come after the one before and before the clip ends" % spot)
            who, what = self.split({k: v for k, v in beat.items() if k not in ("t", "camera")}, spot)
            now = self.on_the_way(last, who, beats[j + 1] if j + 1 < len(beats) else raw.get("end"), spot)
            was, stage = stage, stage.moved(what, spot)
            before_, last = last, stage.states(now, stage.riding(last, was), camera_spot(t), spot)
            c.notes += self.forgotten(before_, now, last, "at %g seconds" % t)
            c.keys.append((t, last))
            c.stages.append((t, stage))
        who, what = self.split(raw.get("end") or {}, where + ".end")
        was, stage = stage, stage.moved(what, where + ".end")
        end = stage.states(who, stage.riding(last, was), camera_spot(c.seconds), where + ".end")
        c.notes += self.forgotten(last, who, end, "at the end")
        c.keys.append((c.seconds, end))
        c.stages.append((c.seconds, stage))
        c.start, c.end, c.first, c.last = start, end, c.stages[0][1], stage

    def _camera_of(self, c, cam, steps, before, where):
        """Where the camera is at the start, at each beat that moves it and at the end."""
        start, end = c.start, c.end
        if "shot" in cam:
            cam = c.first.named_shot(cam, start or end, before.cam_end if before else None, where + ".camera")
        if not isinstance(cam.get("aim"), str):      # worked out once for the whole clip, so the camera holds still
            crowd = [(stage, k, s) for (_, stage), (_, st) in zip(c.stages, c.keys) for k, s in st.items()]
            if cam.get("aim") is None:
                cam["aim"] = [sum(s["at"][i] for _, _, s in crowd) / len(crowd) for i in (0, 1)] if crowd else [self.width / 2, self.depth / 2]
            if "aim_up" not in cam:
                cam["aim_up"] = sum(stage.level(k, s, 0.6) for stage, k, s in crowd) / len(crowd) if crowd else 1.0
        now = (cam, c.first.camera(cam, start or end, where + ".camera"))
        c.path, aims = [(0.0, now[1], 0.0)], [cam["aim"]]
        for i, ((t, st), (_, stage), change) in enumerate(zip(c.keys[1:], c.stages[1:], steps)):
            final = i == len(steps) - 1
            if change or final:
                spot = where + (".camera_end" if final else ".beats[%d].camera" % i)
                raw, k, turn = stage.camera_step(now, change, st or start or end, spot)
                now = (raw, k)
                c.path.append((t, k, turn))
                aims.append(raw["aim"])
        c.cam_raw, c.cam_start, c.cam_end = now[0], c.path[0][1], c.path[-1][1]
        one = aims[0] if isinstance(aims[0], str) and all(a == aims[0] for a in aims) else None
        c.follow = one if one in self.people else None
        c.tracks = one if one in self.props and len({stage.things[one]["at"] if one in stage.things else None for _, stage in c.stages}) > 1 else None      # a car it stays on

    def on_the_way(self, last, now, later, where):
        """A beat may only say where somebody is in the middle of a walk. Then they face the way they go on."""
        out = dict(now)
        for who, raw in now.items():
            then = later.get(who) if isinstance(later, dict) else None
            if who in last and isinstance(raw, dict) and isinstance(then, dict) and "at" in raw and "at" in then and not {"facing", "head_to", "keep_facing"} & set(raw) and not then.get("keep_facing"):
                p, q, r = last[who]["at"], point(raw["at"], "%s.%s.at" % (where, who)), point(then["at"], "%s.at, after %s" % (who, where))
                poses = [last[who]["pose"], raw.get("pose", last[who]["pose"])]
                if min(math.dist(p, q), math.dist(q, r)) > 0.5 and all(k in UPRIGHT for k in poses + [then.get("pose", poses[1])] if isinstance(k, str)):
                    out[who] = dict(raw, facing=bearing(q, r))
        return out

    def forgotten(self, last, now, states, when):
        """What somebody very likely forgot to say, because it stays as it was: the direction after a walk, and the landing after a jump."""
        out = []
        for who, raw in now.items():
            if who.startswith("_") or not isinstance(raw, dict) or who not in last:
                continue
            x, y, name = last[who], states[who], self.people[who]["name"]
            far = math.dist(x["at"], y["at"])
            if far > 0.5 and x["pose"] in UPRIGHT and y["pose"] in UPRIGHT and not {"facing", "head_to", "keep_facing"} & set(raw) and abs(wrap(bearing(x["at"], y["at"]) - y["facing"])) > 60:
                out.append("%s goes %.1f m, but still faces the old way %s, because no facing is given. Give the facing. For somebody who walks backwards or sideways add \"keep_facing\": true." % (name, far, when))
            if y["lift"] > 0.1 and x["lift"] == y["lift"] and "lift" not in raw and ("pose" in raw or far > 0.3):
                out.append("%s is still %.1f m in the air %s, because lift stays until it is changed. Give \"lift\": 0 if they are down again." % (name, y["lift"], when))
        return out

    def clip(self, key):
        for c in self.clips:
            if c.id == str(key):
                return c
        raise Problem("there is no clip %r. Clips: %s" % (key, ", ".join(c.id for c in self.clips)))

    # -- checks

    def check(self):
        """Every problem found, as (level, clip id, text). Level is JUMP or LOOK."""
        out, worn = [], {}
        for who, person in self.people.items():
            worn.setdefault(colour_name(person["color"]), []).append(person["name"])
        out += [("LOOK", self.clips[0].id, "%s are both %s in the plan pictures. Give one of them another color." % (listed(names[:2]), word)) for word, names in worn.items() if len(names) > 1]
        for i, c in enumerate(self.clips):
            if i:
                b = self.clips[i - 1]
                if not c.jump:
                    out += [("JUMP", c.id, t) for t in self._gaps(b, c) + self._leaps(b, c)]
                    out += [("LOOK", c.id, t) for t in self._flips(b, c)]
            out += [("LOOK", c.id, t) for t in self._oddities(c)]
        return out

    def _gaps(self, b, c):
        return [text for who in sorted(set(c.carried) | set(c.start)) for text in self.gap(b, c, who)]

    def _leaps(self, b, c):
        """What jumps between two clips although it is not a person."""
        out, join = [], "between clip %s and clip %s" % (b.id, c.id)
        for key, d in self.props.items():
            x, y, name = b.after.things.get(key), c.first.things.get(key), "the " + d["label"]
            if not x or not y:
                if x and shows(c.cam_start, x):
                    out.append("%s vanishes %s. Let it go during clip %s: \"%s\": null." % (name, join, b.id, key))
                if y and shows(b.cam_end, y):
                    out.append("%s appears from nowhere %s. Let it come in during a clip, or take it away at the start of the first clip with \"%s\": null." % (name, join, key))
                continue
            d_, turn, up = math.dist(x["at"], y["at"]), abs(wrap(x["turn"] - y["turn"])), y["base"] - x["base"]
            if d_ > MAX_STEP:
                out.append("%s jumps %.1f m %s." % (name, d_, join))
            if turn > MAX_TURN:
                out.append("%s turns %d degrees %s." % (name, round(turn), join))
            if abs(up) > MAX_STEP:
                out.append("%s is suddenly %.1f m %s %s." % (name, abs(up), "higher" if up > 0 else "lower", join))
            if x["now"] != y["now"]:
                out.append("%s changes from \"%s\" to \"%s\" %s." % (name, x["now"] or "nothing special", y["now"] or "nothing special", join))
        return [t[0].upper() + t[1:] for t in out]

    def gap(self, b, c, who):
        """What jumps for one person between two clips."""
        out, pose, name, x, y = [], extra("floormarks_pose"), self.people[who]["name"], c.carried.get(who), c.start.get(who)
        join = "between clip %s and clip %s" % (b.id, c.id)
        if x is None:       # nobody notices a new person at a place that the last picture did not show
            return [] if look(b.after, b.cam_end, who, dict(y, on=y["on"] if y["on"] in b.after.things else None), b.leaves).seen < SLIVER else [
                "%s appears from nowhere %s: the last picture of clip %s shows that place without them. If they were there all along, name them in clip %s too. If not, let them come in during a clip." % (name, join, b.id, b.id)]
        if y is None:
            return [] if look(c.first, c.cam_start, who, dict(x, on=x["on"] if x["on"] in c.first.things else None), c.start).seen < SLIVER else [
                "%s vanishes %s: the first picture of clip %s shows their place without them. Let them leave at the end of clip %s: \"%s\": null." % (name, join, c.id, b.id, who)]
        d, turn, up = math.dist(x["at"], y["at"]), turned(x, y), c.first.seat(y) + y["lift"] - b.after.seat(x) - x["lift"]
        if d > MAX_STEP:
            out.append("%s jumps %.1f m %s." % (name, d, join))
        if abs(up) > MAX_STEP and (x["pose"] == y["pose"] or abs(x["lift"] - y["lift"]) > MAX_STEP):
            out.append("%s is suddenly %.1f m %s %s." % (name, abs(up), "higher" if up > 0 else "lower", join))
        if turn > MAX_TURN:
            out.append("%s turns %d degrees %s." % (name, round(turn), join))
        if x["pose"] != y["pose"]:
            out.append("%s changes from %s to %s %s." % (name, POSES[x["pose"]], POSES[y["pose"]], join))
        elif pose:
            out += ["%s %s %s." % (name, t, join) for t in pose.gaps(c.first, who, dict(x, on=x["on"] if x["on"] in c.first.things else None), y, c)]
        elif x["arrows"].get("head") != y["arrows"].get("head") and head_turn(y) is None and abs(wrap(looks_to(x) - looks_to(y))) > 30:
            out.append("%s turns the head by %d degrees %s." % (name, round(abs(wrap(looks_to(x) - looks_to(y)))), join))
        if x.get("now", "") != y.get("now", ""):
            out.append("%s changes from \"%s\" to \"%s\" %s." % (name, x.get("now") or "nothing special", y.get("now") or "nothing special", join))
        return out

    def _flips(self, b, c):
        """The people have not moved, but the camera has crossed to the other side of them."""
        out, seen = [], {}
        for who in c.start:
            if who not in c.carried:
                continue
            x, y = c.carried[who], c.start[who]
            p, q = b.cam_end.frame(x["at"] + (0.8,)), c.cam_start.frame(y["at"] + (0.8,))
            if not (p and q and 0 <= p[0] <= 1 and 0 <= q[0] <= 1):
                continue
            seen[who] = (p[0], q[0])
            m, n = (math.sin(math.radians(cam.view_angle(stage.middle(who, s), s["facing"] + (head_turn(s) or 0.0)))) for stage, cam, s in ((b.after, b.cam_end, x), (c.first, c.cam_start, y)))
            if m * n < 0 and min(abs(m), abs(n)) > 0.4 and turned(x, y) <= MAX_TURN:
                out.append("%s has not turned, but %s frame %s at the end of clip %s and frame %s at the start of clip %s, because the "
                           "camera is now on the other side. Viewers read that as a mistake. Keep the camera on one side, or show it moving across."
                           % (self.people[who]["name"], "faces" if head_turn(y) is None else "the head points to", side(m), b.id, side(n), c.id))
        for key, d in self.props.items():
            x, y = b.after.things.get(key), c.first.things.get(key)
            if d["form"] == "car" and x and y and shows(b.cam_end, x) and shows(c.cam_start, y) and abs(wrap(x["turn"] - y["turn"])) <= MAX_TURN:
                m, n = (math.sin(math.radians(cam.view_angle(middle_of(t), t["turn"]))) for cam, t in ((b.cam_end, x), (c.cam_start, y)))
                if m * n < 0 and min(abs(m), abs(n)) > 0.4:
                    out.append("the %s has not turned, but its front points to frame %s at the end of clip %s and to frame %s at the start of clip %s, because the "
                               "camera is now on the other side. Viewers read that as driving back. Keep the camera on one side, or show it moving across." % (d["label"], side(m), b.id, side(n), c.id))
        names = sorted(seen)
        for i, k in enumerate(names):
            for j in names[i + 1:]:
                m, n = seen[k][0] - seen[j][0], seen[k][1] - seen[j][1]
                if m * n < 0 and min(abs(m), abs(n)) > 0.08:
                    out.append("%s and %s swap sides of the frame between clip %s and clip %s, because the camera has crossed the line between them."
                               % (self.people[k]["name"], self.people[j]["name"], b.id, c.id))
        return out

    def _crashes(self, c):
        """Where something that moves goes through somebody or something else, and what else looks wrong about its way."""
        out, told = [], set()
        steps = [c.seconds * i / 60 for i in range(61)]
        for when, stage in [(t, scene_at(self, c, t)) for t in steps]:
            i = max(n for n in range(len(c.keys) - 1) if c.keys[n][0] <= when)
            (t0, a), (t1, b) = c.keys[i], c.keys[i + 1]
            k = ease((when - t0) / (t1 - t0))
            for key, t in stage.things.items():
                if not t["solid"] or c.first.things.get(key) == c.last.things.get(key) == t:
                    continue
                for who in a:
                    if who in b and (who, key) not in told and key not in (a[who]["on"], b[who]["on"]):
                        spot = tuple(p + (q - p) * k for p, q in zip(a[who]["at"], b[who]["at"]))
                        low = a[who]["lift"] + (b[who]["lift"] - a[who]["lift"]) * k + (self.seat(dict(a[who], on=None)))
                        if inside(t, spot, -0.05) and t["base"] < low + 1.0 and t["base"] + t["height"] > low + 0.1:
                            told.add((who, key))
                            out.append("the %s goes through %s at about %.1f seconds. Change the way of one of them, or say on: %r." % (t["label"], self.people[who]["name"], when, key))
                for other, u in stage.things.items():
                    if other != key and u["solid"] and frozenset((key, other)) not in told and min(t["base"] + t["height"], u["base"] + u["height"]) - max(t["base"], u["base"]) > 0.1:
                        if any(inside(u, q, -0.1) for q in corners(t)) or any(inside(t, q, -0.1) for q in corners(u)):
                            told.add(frozenset((key, other)))
                            out.append("the %s goes into the %s at about %.1f seconds. If they should not touch, change the way." % (t["label"], u["label"], when))
        for (t0, m), (t1, n) in zip(c.stages, c.stages[1:]):
            for key, t in n.things.items():
                was = m.things.get(key)
                if was and math.dist(was["at"], t["at"]) / (t1 - t0) > 45:
                    out.append("the %s covers %.0f m in %.1f seconds, which is %.0f km an hour. Allow more time or less distance." % (t["label"], math.dist(was["at"], t["at"]), t1 - t0, 3.6 * math.dist(was["at"], t["at"]) / (t1 - t0)))
        return out

    def _frame(self, word, st, cam):
        """What looks wrong in the first or the last frame, with the things as they are at that moment."""
        out = []
        for who, s in st.items():
            name = self.people[who]["name"]
            if not (-0.01 <= s["at"][0] <= self.width + 0.01 and -0.01 <= s["at"][1] <= self.depth + 0.01):
                out.append("%s is outside the place at the %s." % (name, word))
            floor = self.rest(s) + s["lift"]
            for k, t in self.things.items():
                if t["solid"] and s["on"] != k and s["ground"] != "" and t["base"] < floor + 1.0 and t["base"] + t["height"] > floor + 0.1 and inside(t, s["at"], -0.05):
                    out.append("%s is inside the %s at the %s. Move them, or say on: %r." % (name, t["label"], word, k))
            on = self.things.get(s["on"])
            if on and gap_to(on, s["at"]) > 0.1:
                out.append("%s is said to be on the %s at the %s, but the place given is %.1f m beside it." % (name, on["label"], word, gap_to(on, s["at"])))
            if on and s["pose"] == "sit" and on["seat"] == on["height"] and self.seat(s) - self.rest(s) > 1.1:
                out.append("%s sits on top of the %s at the %s, %.1f m up. If they should sit in it, give it a seat: the height of its seats." % (name, on["label"], word, self.seat(s)))
            if on and s["pose"] == "sit" and on["height"] - on["seat"] < 0.7 and not {"legs", "left_leg", "right_leg"} & set(s["arrows"]):       # in a car the legs may be inside it
                dx, dy = heading(s["facing"])
                if inside(on, (s["at"][0] + dx * 0.24 * self.people[who]["height"], s["at"][1] + dy * 0.24 * self.people[who]["height"]), -0.15):
                    out.append("%s sits so far back on the %s at the %s that the legs are inside it. Put them at its edge, facing outward, or use sit_floor to sit on top of it." % (name, on["label"], word))
            if s["pose"] == "sit" and not s["on"]:
                near = sorted((gap_to(t, s["at"]), t["label"]) for t in self.things.values() if t["solid"] and 0.25 <= t["seat"] <= 1.0 and gap_to(t, s["at"]) < 0.6)
                if near:
                    out.append("%s sits beside the %s at the %s, not on it. Give them its place: at is where the hips are." % (name, near[0][1], word))
            v = look(self, cam, who, s, st)
            if not v.lying and not v.high and v.parts["head"][0] < 1 and v.past["top"] > 0.02 and v.inside > 0.3:
                out.append("the top of the frame cuts off %s's head at the %s. Raise the camera aim (aim_up) or move back." % (name, word))
            if v.seen >= SLIVER and v.mostly_out and v.glimpse().startswith("edge"):
                out.append("only the edge of %s shows in the picture at the %s. Move the person or the camera a little, so that they are clearly in or out." % (name, word))
            if v.seen < SLIVER and v.inside > 0.3:
                out.append("%s cannot be seen at the %s: %s. Move the camera or the person, if that is not meant." % (name, word, v.cover()))
            aim = s["targets"].get("head")
            if aim and head_turn(s) is None and math.dist(aim[:2], s["at"]) > 0.05 and abs(wrap(bearing(s["at"], aim) - s["facing"])) > 110:
                out.append("%s faces away from %s at the %s, so cannot look there without turning." % (name, target_name(self, s["arrows"]["head"]), word))
        ids = sorted(st)
        for i, k in enumerate(ids):
            for j in ids[i + 1:]:
                if apart(self, k, st[k], j, st[j]) < 0.25:
                    out.append("%s and %s overlap at the %s. Move one of them." % (self.people[k]["name"], self.people[j]["name"], word))
        return out

    def _oddities(self, c):
        out = []
        if c.guessed_camera:
            out.append("no camera is given, so one was placed below the bottom of the map, looking up it.")
        out += c.notes
        if not extra("floormarks_pose"):        # said once for each person
            bent = lambda clip: {w for _, st in clip.keys for w, s in st.items() if any(not isinstance(v, str) for v in s["arrows"].values())}
            told = set().union(*(bent(b) for b in self.clips[:self.clips.index(c)]))
            out += ["%s has arrows. They are used in the mid and full versions only; here only the pose word counts." % self.people[w]["name"] for w in sorted(bent(c) - told)]
        for word, cam, stage in (("start", c.cam_start, c.first), ("end", c.cam_end, c.last)):
            out += ["the camera is inside the %s at the %s. Move it." % (t["label"], word) for t in stage.things.values()
                    if t["solid"] and any(inside(b, cam.at) and b["base"] < cam.up < b["base"] + b["height"] for b in pieces(t))]       # above the seats of a car there is room for it
        for (t0, a), (t1, b), (_, m), (_, n) in zip(c.keys, c.keys[1:], c.stages, c.stages[1:]):
            still = {k: t for k, t in m.things.items() if n.things.get(k) == t}
            for who in b:
                if who in a:
                    speed = math.dist(a[who]["at"], b[who]["at"]) / (t1 - t0)
                    if speed > (6 if "run" in (a[who]["pose"], b[who]["pose"]) else 2.5) and max(a[who]["lift"], b[who]["lift"]) < 0.3 and not (a[who]["on"] and a[who]["on"] == b[who]["on"] and a[who]["on"] not in still):
                        out.append("%s has to cover %.1f m in %.1f seconds (%.1f m a second; a walk is about 1.4, a run about 4). Allow more time or less distance."
                                   % (self.people[who]["name"], math.dist(a[who]["at"], b[who]["at"]), t1 - t0, speed))
                    if math.dist(a[who]["at"], b[who]["at"]) > 0.3:
                        for k, t in still.items():
                            p, q = (s["at"] + (t["base"] + t["height"] / 2,) for s in (a[who], b[who]))
                            floor = min(stage.rest(s) + s["lift"] for stage, s in ((m, a[who]), (n, b[who])))
                            if t["solid"] and t["base"] < floor + 1.0 and t["base"] + t["height"] > floor + 0.1 and not inside(t, p) and not inside(t, q) and blocks(t, p, q):
                                out.append("%s goes straight through the %s between %g and %g seconds. Add a beat that leads round it." % (self.people[who]["name"], t["label"], t0, t1))
        if rolls(c):
            out += self._crashes(c)
        for word, st, cam, stage in (("start", c.start, c.cam_start, c.first), ("end", c.end, c.cam_end, c.last)):
            out += stage._frame(word, st, cam)
        if travels(c):
            way = [(t, blend(self, c, t)) for t in (c.seconds * i / 40 for i in range(1, 40))]
            hit = {t["label"]: when for when, cam in reversed(way) for t in scene_at(self, c, when).things.values() if t["solid"] and any(inside(b, cam.at) and b["base"] < cam.up < b["base"] + b["height"] for b in pieces(t))}
            out += ["the camera goes through the %s at about %.1f seconds. Change its way." % row for row in sorted(hit.items())]
            for who in c.start:
                for when, cam in way:
                    (t0, a), (t1, b) = next(((p, q) for p, q in zip(c.keys, c.keys[1:]) if p[0] <= when <= q[0]))
                    if who in a and who in b:
                        k = ease((when - t0) / (t1 - t0))
                        x, y = (p + (q - p) * k for p, q in zip(a[who]["at"], b[who]["at"]))
                        if math.dist((x, y), cam.at) < 0.4 and cam.up < self.level(who, a[who], 1.0) + 0.2:
                            out.append("the camera runs into %s at about %.1f seconds. Keep it further away." % (self.people[who]["name"], when))
                            break
        views = ((c.first, c.cam_start, c.start), (c.last, c.cam_end, c.end))
        if any(st for _, _, st in views) and all(look(stage, cam, w, s, st).inside < SLIVER for stage, cam, st in views for w, s in st.items()):
            out.append("the camera sees nobody at the start or the end. Check where it stands (at) and where it points (aim).")
        return out


def head_turn(st):
    """Where a lying person's head points, relative to the way they face. None if they are not lying: a deep bow is not lying down."""
    own = st["arrows"] if extra("floormarks_pose") else {}
    flat = lambda v: bool(v) and math.hypot(v[0], v[1]) > 2 * abs(v[2])
    t = own.get("torso")
    if st["pose"] not in HEAD_TURN and not (flat(t) and (st["pose"] == "sit_floor" or flat(own.get("legs")))):
        return None
    if t:
        return math.degrees(math.atan2(t[0], t[1])) if flat(t) else None
    return HEAD_TURN[st["pose"]]


def resting(st):
    """Does this pose need something underneath: a seat, a bed or the floor?"""
    return st["pose"] == "sit" or st["pose"] in HEAD_TURN


def looks_to(st):
    """Where the head points on the map, for the light version: at what they look at, or straight ahead."""
    aim = st["targets"].get("head")
    return bearing(st["at"], aim) if aim and math.dist(aim[:2], st["at"]) > 0.05 else st["facing"]


def turned(x, y):
    """How far somebody has turned between two moments. For two lying poses it is the head end that counts."""
    a, b = head_turn(x), head_turn(y)
    both = a is not None and b is not None
    return abs(wrap(x["facing"] - y["facing"] + (a - b if both else 0.0)))


def own_axes(t, p):
    """A map point measured from the middle of a thing, along the thing's own sides."""
    dx, dy = p[0] - t["at"][0], p[1] - t["at"][1]
    s, c = heading(t["turn"])
    return (dx * c - dy * s, dx * s + dy * c, (p[2] if len(p) > 2 else 0.0) - t["base"] - t["height"] / 2)


def car_kind(t):
    """A car is drawn as a saloon, an SUV or a van, whichever its size and height fit. As shares of its height: the lower edge of the windows.
    As shares of its length, from the middle, with the front above 0: where the cabin begins and ends, and the roof."""
    k = t["height"] / t["size"][1]
    return ("saloon", 0.63, (-0.385, 0.185), (-0.25, -0.02)) if k < 0.34 else ("suv", 0.60, (-0.485, 0.17), (-0.42, -0.02)) if k < 0.40 else ("van", 0.47, (-0.5, 0.34), (-0.49, 0.17))


def middle_of(t):
    return t["at"] + (t["base"] + t["height"] / 2,)


def on_board(a, b, p):
    """Where a spot on a thing is after the thing has gone from a to b."""
    (x, y, _), (s, c) = own_axes(a, p), heading(b["turn"])
    return (b["at"][0] + x * c + y * s, b["at"][1] - x * s + y * c)


def shows(cam, t):
    """Is any part of a thing in the picture? What stands in front of it does not count."""
    return in_frame(cam.frame(middle_of(t))) or any(in_frame(cam.frame(p + (t["base"] + t["height"] * k,))) for p in corners(t) for k in (0, 0.5, 1))


def pieces(t):
    """A thing as plain boxes: one, or a seat and the back behind it, or the body and the cabin of a car."""
    if t["form"] == "car":
        (w, d), h, (s, c), (kind, belt, (a, b), roof) = t["size"], t["height"], heading(t["turn"]), car_kind(t)
        spot = lambda a, b: (t["at"][0] + s * (a + b) / 2 * d, t["at"][1] + c * (a + b) / 2 * d)
        return [dict(t, height=belt * h, seat=belt * h, part="body"),
                dict(t, at=spot(a, b), size=(w * 0.88, d * (b - a)), base=t["base"] + belt * h, height=(1 - belt) * h, seat=(1 - belt) * h, part="cabin", kind=kind, roof=dict(at=spot(*roof), size=(w * 0.76, d * (roof[1] - roof[0]))))]
    if t["seat"] >= t["height"]:
        return [t]
    (w, d), (s, c) = t["size"], heading(t["turn"])
    thick = min(0.18, d * 0.25)
    move = lambda k: (t["at"][0] + s * k, t["at"][1] + c * k)
    return [dict(t, at=move(thick / 2), size=(w, d - thick), height=t["seat"]), dict(t, at=move((thick - d) / 2), size=(w, thick))]


def inside(thing, p, grow=0.0):
    """Is a map point on this thing's footprint?"""
    x, y, _ = own_axes(thing, p)
    return abs(x) <= thing["size"][0] / 2 + grow and abs(y) <= thing["size"][1] / 2 + grow


def blocks(t, a, b):
    """Does the straight line from a to b pass through this thing?"""
    p, q, low, high = own_axes(t, a), own_axes(t, b), 0.0, 1.0
    for k, half in enumerate((t["size"][0] / 2, t["size"][1] / 2, t["height"] / 2)):
        half, d = half - min(0.02, half / 4), q[k] - p[k]
        if abs(d) < 1e-9:
            if abs(p[k]) >= half:
                return False
            continue
        m, n = sorted(((-half - p[k]) / d, (half - p[k]) / d))
        low, high = max(low, m), min(high, n)
    return low < high


def apart(scene, a, x, b, y):
    """How far apart two bodies are on the map. Someone well above the other does not count."""
    if abs(scene.seat(x) + x["lift"] - scene.seat(y) - y["lift"]) > 0.6:
        return 99.0
    lines = []
    for who, st in ((a, x), (b, y)):
        p, q = ends(scene, who, st) if head_turn(st) is not None else (st["at"], st["at"])
        lines.append([(p[0] + (q[0] - p[0]) * i / 12, p[1] + (q[1] - p[1]) * i / 12) for i in range(13)])
    return min(math.dist(m, n) for m in lines[0] for n in lines[1])


def ahead(box, eye, pts):
    """How far all these points are on the outer side of one face of a box, a face that can be seen from eye (given in the box's own axes).
    If it is not below zero, the box cannot hide any of them."""
    half, own = (box["size"][0] / 2, box["size"][1] / 2, box["height"] / 2), [own_axes(box, p) for p in pts]
    return max([min(sign * p[k] for p in own) - half[k] for k in range(3) for sign in (1, -1) if sign * eye[k] > half[k]], default=-99.0)


def paint_order(cam, boxes):
    """Far to near: anything that another box stands in front of is painted before that box. The box of a person also has the points of the figure.
    The strokes of somebody who is on a thing come in two boxes: (who, "behind") goes before that thing and (who, "front") after it."""
    hull = {k: [p + (z,) for p in corners(b) for z in (b["base"], b["base"] + b["height"])] for k, b in boxes.items()}
    pts = {k: b.get("pts") or hull[k] for k, b in boxes.items()}
    eye, room = {k: own_axes(b, cam.pos) for k, b in boxes.items()}, {}
    for k, ps in hull.items():       # the part of the picture each one covers
        qs = [cam.local(p) for p in ps]
        flat = [(q[0] / q[2], q[1] / q[2]) for q in qs if q[2] > 0.08]
        room[k] = (min(p[0] for p in flat), max(p[0] for p in flat), min(p[1] for p in flat), max(p[1] for p in flat)) if len(flat) == len(qs) else (-1e9, 1e9, -1e9, 1e9)

    rides = lambda a, b: None if boxes[a].get("rides") != b else b if a[1] == "front" else a

    def peer(who, thing):
        """A person and a thing that are too close to be told apart as boxes: is the thing in front of most of the figure's points, or behind them?"""
        box, votes, thick = boxes[thing], 0, boxes[who]["thick"]
        for p in pts[who]:
            for k in (-thick, 0.0, thick):
                q = tuple(a + r * k for a, r in zip(p, cam.r))
                votes += 1 if blocks(box, cam.pos, q) else -1 if blocks(box, q, tuple(21 * a - 20 * b for a, b in zip(q, cam.pos))) else 0
        return who if votes > 0 else thing if votes < 0 else None
    keys, far = list(boxes), {k: cam.local(b["at"] + (b["base"] + b["height"] / 2,))[2] for k, b in boxes.items()}
    waits, then = dict.fromkeys(keys, 0), {k: [] for k in keys}     # how many must be painted before this one, and which come after it
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            p, q = room[a], room[b]
            if p[0] > q[1] or q[0] > p[1] or p[2] > q[3] or q[2] > p[3]:
                continue        # nowhere near each other in the picture
            first = rides(a, b) or rides(b, a)
            if first is None:
                m, n = ahead(boxes[b], eye[b], pts[a]) > -0.03, ahead(boxes[a], eye[a], pts[b]) > -0.03
                if m != n:
                    first = b if m else a
                elif not m and ("pts" in boxes[a]) != ("pts" in boxes[b]):
                    first = peer(a, b) if "pts" in boxes[a] else peer(b, a)
            if first is not None:
                last = a if first == b else b
                waits[last] += 1
                then[first].append(last)
    out = []
    while waits:
        key = max([k for k in waits if waits[k] <= 0] or waits, key=lambda k: far[k])
        out.append(key)
        del waits[key]
        for k in then[key]:
            if k in waits:
                waits[k] -= 1
    return out


def settle(thing, p):
    """The nearest point that is properly on top of a thing."""
    x, y, _ = own_axes(thing, p)
    x, y = (max(-n / 2 * 0.9, min(n / 2 * 0.9, v)) for v, n in zip((x, y), thing["size"]))
    s, c = heading(thing["turn"])
    return (thing["at"][0] + x * c + y * s, thing["at"][1] - x * s + y * c)


def corners(thing):
    s, c = heading(thing["turn"])
    w, d = thing["size"][0] / 2, thing["size"][1] / 2
    return [(thing["at"][0] + x * c + y * s, thing["at"][1] - x * s + y * c) for x, y in ((-w, -d), (w, -d), (w, d), (-w, d))]


def gap_to(thing, p):
    """Distance from a map point to the edge of a thing."""
    x, y, _ = own_axes(thing, p)
    return math.hypot(max(abs(x) - thing["size"][0] / 2, 0), max(abs(y) - thing["size"][1] / 2, 0))


# ---------------------------------------------------------------- wording, always from the camera's side

def side(value):
    return "right" if value > 0 else "left"


def across(x):
    if x < 0 or x > 1:
        return "out of frame to the %s" % side(x - 0.5)
    word = ("far left", "left of centre", "centre", "right of centre", "far right")[min(4, int(x * 5))]
    return "%s of frame" % word if word.startswith("far") else ("in the centre" if word == "centre" else word)


def edge_words(angle):
    """A direction in a shot from above."""
    a, s = abs(angle), side(angle)
    if 67 <= a <= 113:
        return "frame %s" % s
    half = "bottom" if a < 67 else "top"
    return "the %s of the picture" % (half if a <= 22 or a >= 158 else half + " " + s)


def facing_words(angle, high=False):
    a, s = abs(angle), side(angle)
    if high:
        return "seen from above, facing " + edge_words(angle)
    if a <= 20:
        return "facing the camera"
    if a >= 160:
        return "back to the camera"
    if a < 65:
        return "in three-quarter view, turned toward frame %s" % s
    if a <= 115:
        return "in profile, facing frame %s" % s
    return "seen from behind at an angle, facing away toward frame %s" % s


def toward_words(angle, high=False):
    a, s = abs(angle), side(angle)
    if high:
        return "toward " + edge_words(angle)
    if a <= 25:
        return "toward the camera"
    if a >= 155:
        return "away from the camera"
    if a < 65:
        return "toward the camera and frame %s" % s
    if a <= 115:
        return "toward frame %s" % s
    return "away from the camera and toward frame %s" % s


def toward(scene, cam, who, st, direction):
    """A map direction, seen from where somebody is, in picture words."""
    spot = scene.middle(who, st)
    return toward_words(cam.view_angle(spot, direction), cam.above(spot))


def turned_words(scene, cam, who, st):
    """Which way somebody is turned, in a few picture words. For a lying person that is where the head points."""
    spot, turn = scene.middle(who, st), head_turn(st)
    return "head " + toward(scene, cam, who, st, st["facing"] + turn) if turn is not None else facing_words(cam.view_angle(spot, st["facing"]), cam.above(spot))


def outline(scene, who, st):
    """The body as points on the map, in the order of PARTS. Pairs have two points."""
    pose = extra("floormarks_pose")
    if pose:
        return pose.outline(scene, who, st)
    h, turn = scene.people[who]["height"], head_turn(st)
    (dx, dy), (x, y), low, out = heading(st["facing"] + (turn or 0.0)), st["at"], scene.rest(st) + st["lift"], []
    hips = (scene.seat(st) - scene.rest(st)) / h + 0.06 if st["pose"] == "sit" and st["on"] else 0.28
    on_side = st["pose"] in ("lie_left", "lie_right")
    for name, row in zip(PARTS, OUTLINE["lie" if turn is not None else st["pose"]]):
        pts = []
        for wide, ahead, up in row if isinstance(row[0], tuple) else ((-row[0],) + row[1:], row) if row[0] else (row,):
            if st["pose"] == "sit":     # the seat sets how high the body is, and the shins hang from it
                up = max(up, hips - 0.09) if name == "knees" else max(up, hips - 0.32) if name == "feet" else up + hips - 0.28
            if on_side:
                wide, up = 0.0, 0.15 + wide
            pts.append((x + (dx * ahead + dy * wide) * h, y + (dy * ahead - dx * wide) * h, low + up * h))
        out.append(pts)
    return out


def limbs(scene, who, st):
    """The body as thick lines: (from, to, half the thickness)."""
    h, (head, shoulders, elbows, waist, hips, knees, feet) = scene.people[who]["height"], outline(scene, who, st)
    chest = tuple((a + b) / 2 for a, b in zip(*shoulders))
    out = [(head[0], head[0], 0.07 * h), (chest, waist[0], 0.075 * h), (shoulders[0], shoulders[1], 0.045 * h)]
    for a, b, r in ((shoulders, hips, 0.05), (shoulders, elbows, 0.035), (hips, knees, 0.05), (knees, feet, 0.04)):
        out += [(p, q, r * h) for p, q in zip(a, b)]
    return out


def line_gap(p, d, a, b):
    """The shortest distance between a line of sight (from p along d) and a limb (from a to b)."""
    e, w = (b[0] - a[0], b[1] - a[1], b[2] - a[2]), (p[0] - a[0], p[1] - a[1], p[2] - a[2])
    dd, ee, de = d[0] * d[0] + d[1] * d[1] + d[2] * d[2], e[0] * e[0] + e[1] * e[1] + e[2] * e[2], d[0] * e[0] + d[1] * e[1] + d[2] * e[2]
    dw, ew = d[0] * w[0] + d[1] * w[1] + d[2] * w[2], e[0] * w[0] + e[1] * w[1] + e[2] * w[2]
    n = dd * ee - de * de
    t = max(0.0, min(1.0, (de * ew - ee * dw) / n)) if n > 1e-9 else 0.0
    k = max(0.0, min(1.0, (de * t + ew) / ee)) if ee > 1e-9 else 0.0
    t = max(0.0, min(1.0, (de * k - dw) / dd))
    return math.sqrt(sum((w[i] + d[i] * t - e[i] * k) ** 2 for i in range(3)))


def look(scene, cam, who, st, crowd=None):
    """A Sight, kept, because the check, the words and the numbers all ask for the same one."""
    key = (cam.pos, cam.f, cam.lens, who, id(st), id(crowd))
    if key not in scene.looks:
        scene.looks[key] = (st, crowd, Sight(scene, cam, who, st, crowd))       # holding on to st and crowd keeps their ids from being used again
    return scene.looks[key][2]


class Sight:
    """What one camera sees of one person: how much of the body is in the picture, hidden, or past an edge.
    crowd is everybody at that moment, because people hide people."""

    def __init__(self, scene, cam, who, st, crowd=None):
        h, spot = scene.people[who]["height"], scene.middle(who, st)
        self.lying, self.high, self.far = head_turn(st) is not None, cam.above(spot), math.dist(cam.pos, spot)
        self.inside = self.seen = 0.0
        self.past, self.behind, self.parts, self.upright = dict.fromkeys(("left", "right", "top", "bottom", "back"), 0.0), {}, {}, {}
        rims = [tuple((a * k + b * m) * h for a, b in zip(cam.r, cam.u)) for k, m in ((1, 0), (-1, 0), (0, 1), (0, -1))]
        (things, people), xs = between_us(scene, cam, who, st, crowd), []
        for name, share, thick, pts in zip(PARTS, SHARE, THICK, outline(scene, who, st)):
            one, held, shown, level = 1.0 / (4 * len(pts)), 0, 0, 0
            for p in pts:
                for rim in rims:
                    q = (p[0] + rim[0] * thick, p[1] + rim[1] * thick, p[2] + rim[2] * thick)
                    f = cam.frame(q)
                    level += bool(f) and 0 <= f[1] <= 1
                    if not in_frame(f):
                        edge = "back" if not f else "left" if f[0] < 0 else "right" if f[0] > 1 else "top" if f[1] < 0 else "bottom"
                        self.past[edge] += one * share
                        continue
                    held += 1
                    d = (q[0] - cam.pos[0], q[1] - cam.pos[1], q[2] - cam.pos[2])
                    hit = next((label for label, b in things if blocks(b, cam.pos, q)), None) or next((label for label, b, parts in people if blocks(b, cam.pos, q) and any(line_gap(cam.pos, d, *k[:2]) < k[2] for k in parts)), None)
                    if hit:
                        self.behind[hit] = self.behind.get(hit, 0.0) + one * share
                    else:
                        shown += 1
                        xs.append(f[0])
            self.parts[name], self.upright[name] = (held * one, shown * one), level * one > 0.45
            self.inside += held * one * share
            self.seen += shown * one * share
        self.mostly_out = self.inside < 0.4 and (self.lying or self.parts["head"][1] < 0.4)      # an upright person whose head is in the picture is in a close shot, not out of it
        mid = cam.frame(spot)
        self.x = mid[0] if in_frame(mid) and self.seen > 0.5 * self.inside else sum(xs) / len(xs) if xs else mid[0] if mid else None

    def where(self):
        """Where somebody is who is out of the picture."""
        edge = max(self.past, key=lambda k: self.past[k])
        return {"back": "behind the camera", "top": "above the frame", "bottom": "below the frame"}.get(edge, "out of frame to the %s" % edge)

    def glimpse(self):
        """What shows of somebody who is mostly out of the picture."""
        see = {k for k, (_, shown) in self.parts.items() if shown >= 0.4}
        if self.seen < SLIVER:
            return ""
        for some, words in (({"feet"}, "feet"), ({"knees", "feet"}, "lower legs"), ({"hips", "knees", "feet"}, "legs")):
            if see and see <= some:
                return words
        if "head" in see and not see & {"waist", "hips", "knees", "feet"}:
            return "head and shoulders" if "shoulders" in see else "head"
        return "edge of the body"

    def crop(self):
        """What the edges of the picture cut off."""
        out, sides = [], [k for k in ("left", "right") if self.past[k] > 0.06]
        if self.lying:
            head, feet = (self.parts[k][0] > 0.4 for k in ("head", "feet"))
            if not (head and feet):
                return "legs out of frame" if head else "head out of frame" if feet else "head and feet out of frame"
        else:
            low = next((k for k in ("feet", "knees", "hips", "waist", "shoulders", "head") if self.upright[k]), None)
            cut = {"feet": "", "knees": "cut off at the shins", "hips": "cut off at the thighs", "waist": "cut off at the waist", "shoulders": "head and shoulders only",
                   "head": "only the head in frame", None: "only part of the body in frame"}[low]
            if low and not self.upright["head"]:
                cut = "only the middle of the body in frame, head cut off" if cut else "head cut off by the %s of the frame" % ("bottom" if self.past["bottom"] > self.past["top"] else "top")
            if low and self.upright["head"] and self.parts["head"][0] < 1 and self.past["top"] > 0:
                cut += (", " if cut else "") + "top of the head cut off"
            out += [cut] if cut else []
        if not out and not sides and self.inside < 0.93:
            sides = [max(("left", "right", "top", "bottom"), key=lambda k: self.past[k])]
        out += ["%s cut off by the %s edge" % ("half" if self.past[k] > 0.35 else "partly", k) for k in sides]
        return ", ".join(out) or "whole body in frame"

    def cover(self):
        """What hides the part that is in the picture."""
        lost = 1 - self.seen / self.inside if self.inside else 0.0
        if lost < 0.08:
            return ""
        top = sorted(self.behind, key=lambda k: -self.behind[k])
        name = " and ".join(k for k in top[:2] if self.behind[k] > 0.15 * sum(self.behind.values()))
        if self.seen < SLIVER or lost > 0.97:
            return "hidden behind %s" % name
        held = [k for k in ("feet", "knees", "hips", "waist", "shoulders", "head") if self.parts[k][0] > 0]
        gone = [self.parts[k][1] < 0.35 * self.parts[k][0] for k in held]
        clear = [self.parts[k][1] > 0.65 * self.parts[k][0] for k in held]
        n = gone.index(False) if False in gone else 0
        if n and not self.lying and all(clear[n:]) and self.upright["feet"]:
            return {"feet": "feet", "knees": "legs", "hips": "body from the waist down", "waist": "body from the chest down", "shoulders": "all but the head"}[held[n - 1]] + " hidden behind %s" % name
        return "%s hidden behind %s" % ("partly" if lost < 0.6 else "mostly", name)

    def words(self):
        """Cut off and hidden, together."""
        crop, cover = self.crop(), self.cover()
        return cover if cover and crop.startswith("whole") else crop + (", " + cover if cover else "")


def between_us(scene, cam, who, st, crowd):
    """Everything near the line between the camera and somebody: things as (label, box), people as (name, box around them, limbs)."""
    (x, y), (dx, dy), h = cam.at, (st["at"][0] - cam.at[0], st["at"][1] - cam.at[1]), scene.people[who]["height"]
    n, things, people = max(math.hypot(dx, dy), 1e-6), [], []

    def close(at, r):
        px, py = at[0] - x, at[1] - y
        return abs(px * dy - py * dx) / n < r and -r < (px * dx + py * dy) / n < n + r
    for k, t in scene.shown(cam).items():
        if close(t["at"], math.hypot(*t["size"]) / 2 + 0.9 * h):       # a sitter's legs may be drawn inside a deep sofa, so its seat does not count as hiding them
            own = k == st["on"] and st["pose"] == "sit"
            parts = pieces(t)
            things += [("the " + t["label"], b) for b in (parts[:1] if own and t["form"] == "car" else parts[1:] if own else parts)]       # through the windows of a car a sitter can be seen
    for k, s in (crowd or {}).items():
        tall = scene.people[k]["height"]
        if k != who and close(s["at"], 0.9 * (h + tall)):
            low, top = scene.level(k, s, 0.0), scene.level(k, s, 1.0)
            people.append((scene.people[k]["name"], {"at": s["at"], "size": (1.4 * tall, 1.4 * tall), "turn": 0.0, "base": low - 0.05, "height": top - low + 0.2 * tall}, limbs(scene, k, s)))
    return things, people


def box_round(pts, turn, more):
    """The smallest upright box round these points, with one side along turn, and a little more on every side."""
    s, c = heading(turn)
    own = [(p[0] * c - p[1] * s, p[0] * s + p[1] * c, p[2]) for p in pts]
    low, high = ([pick(p[k] for p in own) + k_ for k in range(3)] for pick, k_ in ((min, -more), (max, more)))
    x, y = (low[0] + high[0]) / 2, (low[1] + high[1]) / 2
    return {"at": (x * c + y * s, y * c - x * s), "size": (high[0] - low[0], high[1] - low[1]), "turn": turn, "base": low[2], "height": high[2] - low[2]}


def in_frame(p):
    return bool(p) and 0 <= p[0] <= 1 and 0 <= p[1] <= 1


def crown(scene, who, st):
    """The top of the head on the map."""
    x, y, z = outline(scene, who, st)[0][0]
    return (x, y, z + 0.06 * scene.people[who]["height"])


def ends(scene, who, st):
    """Head end and feet end of a lying person, on the map."""
    dx, dy = heading(st["facing"] + head_turn(st))
    h, z = scene.people[who]["height"], st["lift"] + scene.rest(st) + 0.12
    return ((st["at"][0] + dx * h * 0.42, st["at"][1] + dy * h * 0.42, z), (st["at"][0] - dx * h * 0.5, st["at"][1] - dy * h * 0.5, z))


def describe(scene, cam, who, st, pose=None, crowd=None):
    """One person, in words a video model can follow. crowd is everybody at that moment, because people hide people."""
    person, v, on = scene.people[who], look(scene, cam, who, st, crowd), scene.things.get(st["on"])
    about = "; ".join([person["look"]] * bool(person["look"]) + ["always " + person["keep"]] * bool(person["keep"]) + ["now " + st["now"]] * bool(st.get("now")))
    label, part = person["name"] + (" (%s)" % about if about else ""), v.glimpse()
    if not part:
        return "%s: %s. Do not show %s." % (label, v.where() if v.inside < SLIVER else v.cover(), person["name"])
    if v.mostly_out:
        bits = ["%s: mostly %s. Only the %s can be seen." % (label, v.where(), part)]
    else:
        bits = ["%s: %s (%d%% across from the left), %.1f m from the camera, %s." % (label, across(v.x), round(100 * v.x), v.far, v.words())]
    turn, word = head_turn(st), POSES[st["pose"]]
    word = word[0].upper() + word[1:] + (" on the %s" % on["label"] if on else "")
    if st["lift"] > 0.1:
        word += ", in the air, %.1f m above the %s" % (st["lift"], on["label"] if on else "floor")
    if turn is not None:
        bits.append("%s, head pointing %s, feet pointing %s." % ((word,) + tuple(toward(scene, cam, who, st, st["facing"] + turn + k) for k in (0, 180))))
        if st["pose"] in ("lie_left", "lie_right"):
            bits.append("The front of the body faces %s." % toward(scene, cam, who, st, st["facing"]))
    else:
        a = cam.view_angle(scene.middle(who, st), st["facing"])
        bits.append("%s, %s." % (word, facing_words(a, v.high)))
        if 20 < abs(a) < 160 and not v.high:
            bits.append("The %s side of the body is toward the camera." % side(a))
    bits += [full for full, _ in arrow_words(scene, cam, who, st)]
    return " ".join(bits + place_words(scene, cam, st))


def by_then(scene, cam, who, st, crowd):
    """Where somebody is at a moment in between, for a clip whose movement is left to the video model: the place and one word, without arms and legs."""
    v, name = look(scene, cam, who, st, crowd), scene.people[who]["name"]
    if not v.glimpse():
        return "- %s by then: %s." % (name, "out of the picture" if v.inside < SLIVER else v.cover())
    on = " on the %s" % scene.things[st["on"]]["label"] if st["on"] else ""
    return "- %s by then: %s%s%s, %s, about %.0f m from the camera." % (name, POSES[st["pose"]], on, ", in the air" if st["lift"] > 0.3 else "", across(v.x), v.far)


def told(c):
    """The things that the text describes one by one: cars, and whatever moves, has changed or comes and goes. All others are named in one line."""
    return [k for k, d in c.first.props.items() if d["form"] != "box" or d["now"] or any(stage.things.get(k) != d for _, stage in c.stages)]


def goes(c, key):
    """Does this thing change its place or its size in the clip, or come, or go?"""
    return len({str(dict(stage.things[key], now="", color="")) if key in stage.things else "" for _, stage in c.stages}) > 1


def thing_words(cam, t, does="", new=True):
    """One such thing, in words a video model can follow. What it looks like is told where it is new."""
    seen, name = shows(cam, t), t["label"][0].upper() + t["label"][1:]
    about = "; ".join([t["look"]] * bool(t["look"] and new and seen) + [t["now"]] * bool(t["now"]))
    name, p = name + (" (%s)" % about if about else "") + does, cam.frame(middle_of(t))
    if not seen:
        return "%s: not in the picture." % name
    whole = all(in_frame(cam.frame(q + (t["base"] + t["height"] * k,))) for q in corners(t) for k in (0, 1))
    bits = ["%s (%d%% across from the left), %.1f m from the camera" % (across(p[0]), round(100 * p[0]), p[2]) if in_frame(p) else "at the edge of the picture"]
    bits += [] if whole or not in_frame(p) else ["partly out of the picture"]
    if t["form"] == "car":
        bits.append("the front pointing %s" % toward_words(cam.view_angle(middle_of(t), t["turn"]), cam.above(middle_of(t))))
    if t["base"] > 0.3:
        bits.append("%.1f m above the ground" % t["base"])
    return "%s: %s." % (name, ", ".join(bits))


def thing_lines(stage, cam, keys, was=None):
    """Those things at one moment. With was, only what is different from then."""
    out = []
    for k in keys:
        t = stage.things.get(k)
        if was and k in was.things and not t:
            out.append("- The %s is gone." % was.things[k]["label"])
        elif t and (not was or (was.things.get(k) != t and (k in was.things or shows(cam, t)))):       # what comes in outside the picture is told when it can be seen
            out.append("- " + thing_words(cam, t, " appears" if was and k not in was.things else "", not was or k not in was.things))
    return out


def place_words(scene, cam, st):
    """What somebody is on, under, in or next to, apart from what their pose already names."""
    found, floor = {}, scene.things[st["on"]]["base"] if st["on"] else 0.0
    for k, t in scene.shown(cam).items():
        top, here = t["base"] + t["height"], inside(t, st["at"])
        if k == st["on"] or gap_to(t, st["at"]) >= 0.9 or (st["on"] and here and top < 0.15) or (not here and t["base"] > floor + st["lift"] + 2):       # not the rug under the bed, nor the windows a floor higher up
            continue
        word = "above" if floor + st["lift"] > top + 0.2 else "next to" if not here else "on" if top <= floor + 0.05 else "under" if t["base"] > floor + 0.5 or (t["solid"] and st["ground"] == "") else "in" if not t["solid"] else "next to"
        found.setdefault(word, []).append("the " + t["label"])
    return ["%s %s." % (word[0].upper() + word[1:], " and ".join(found[word][:2])) for word in ("above", "on", "under", "in", "next to") if word in found]


def arrow_words(scene, cam, who, st):
    """What the arrows and the look add, each as a sentence and in a few words for the short text."""
    pose, out = extra("floormarks_pose"), []
    if pose:
        return pose.words(scene, cam, who, st)
    for k, v in st["arrows"].items():
        if isinstance(v, str):      # the light version knows whom somebody looks or points at, but not how
            aim = toward(scene, cam, who, st, bearing(st["at"], st["targets"][k])) if isinstance(v, Spot) else "at " + target_name(scene, v)
            limb = "own " + k.replace("_", " ")
            out.append(("%s's %s points %s." % (scene.people[who]["name"], limb, aim), "%s pointing %s" % (limb, aim)) if k != "head" else
                       ("The face is turned %s." % aim, "face turned " + aim) if isinstance(v, Spot) else ("Looking %s." % aim, "looking " + aim))
    return out


def target_name(scene, key):
    if key == "camera":
        return "the camera"
    if isinstance(key, Spot):
        return "the place where the camera was"
    return scene.people[key]["name"] if key in scene.people else "the " + scene.things[key]["label"]


def prompt(scene, i):
    """The text for one clip."""
    c, pose = scene.clips[i], extra("floormarks_pose")
    before, props = scene.clips[i - 1] if i else None, told(c)
    still = holds_still(c)
    out = ["%g seconds, %s frame. %s" % (c.seconds, scene.ratio, "The camera does not move." if still else "The camera moves from the opening view to the final view."),
           "Left and right mean the left and right of the picture, not of the person."] + (["Place: %s." % scene.name if ": " not in scene.name else scene.name + "."] if scene.name else [])
    out += ["", "OPENING FRAME"]
    out += ["- " + describe(c.first, c.cam_start, w, s, pose, c.start) for w, s in c.start.items()] or ["- Nobody is in frame yet." if any(st for _, st in c.keys) else "- Nobody is in the picture in this clip."]
    out += thing_lines(c.first, c.cam_start, props)
    known_by_now = fixed(c.first, c.cam_start, props)
    out += depth_order(c.first, c.cam_start, c.start) + things_line(known_by_now)
    known_by_now = set(known_by_now) | set(props)
    late = [w for w in c.end if w not in c.start]
    out += ["- %s is not here yet and comes in during the clip." % scene.people[w]["name"] for w in late]
    calm = all(same_states(c.start, st) for _, st in c.keys)
    if steered(c):
        out += camera_words(scene, c)
    out += ["", "WHAT HAPPENS", c.action or ("Nobody changes place, direction or pose." if calm else "They move from the opening frame%s to the final frame." % (", through the moments below," if len(c.keys) > 2 else ""))]
    crowd = any(st for _, st in c.keys)
    loose = (steered(c) or rolls(c)) and not getattr(scene, "exact", False)      # a video model moves people better when it is only told where they begin and end
    if loose:
        out.append("Between the opening frame and the final frame the movement%s is yours: natural and forceful, with real weight, momentum and impact.%s" % ((" of the people", " Nobody holds a pose unless the story says so.") if crowd else ("", "")))
    for (t, st), (_, stage), (_, was), (_, old) in zip(c.keys[1:-1], c.stages[1:-1], c.stages, c.keys):
        cam = c.cam_start if still else blend(scene, c, t)
        lines = ([by_then(stage, cam, w, s, st) for w, s in st.items() if w not in old or old[w]["pose"] != s["pose"] or math.dist(old[w]["at"], s["at"]) > 0.3] if loose else
                 ["- " + describe(stage, cam, w, s, pose, st) for w, s in st.items()]) + (thing_lines(stage, cam, props, was) if stage is not was else [])
        if not still:           # the camera has come round to things that were not in the picture before
            new = fixed(stage, cam, known_by_now)
            known_by_now |= set(new)
            lines += things_line(new, False)
        out += ["At %g seconds:" % t] + lines if lines or not loose else []
    out += ["", "FINAL FRAME"]
    out += ["- " + describe(c.last, c.cam_end, w, s, pose, c.end) for w, s in c.end.items()] + thing_lines(c.last, c.cam_end, props)
    out += ["- %s has left and is not in the picture." % scene.people[w]["name"] for w in c.start if w not in c.end]
    out += depth_order(c.last, c.cam_end, c.end) + ([] if still else things_line(fixed(c.last, c.cam_end, known_by_now), False))
    keep = [scene.people[w]["name"] for w in c.start if w in c.carried and not scene.gap(before, c, w)]
    same = ["the " + c.first.things[k]["label"] for k in props if before and k in c.first.things and before.after.things.get(k) == c.first.things[k]]
    if before and keep and not c.jump:
        out += ["", "KEEP", "- In the opening frame, %s: same place, direction and pose as in the last frame of the clip before this one." % listed(keep)]
        if not before.cam_end.same_as(c.cam_start):
            out.append("- Only the camera angle is new. Nobody has moved or turned since that frame." if len(keep) == len(c.start) else
                       "- The camera angle is new, but %s not moved or turned since that frame." % ("they have" if len(keep) > 1 else keep[0] + " has"))
    if same and not c.jump:
        out += ([] if keep else ["", "KEEP"]) + ["- In the opening frame, %s: same place, direction and condition as in the last frame of the clip before this one." % listed(same)]
    out += ["", "PLAN PICTURE", "- If a plan picture is attached: %s. Follow it for place, direction, pose and camera angle only. Do not copy its colours, surfaces or plain look: it is a rough model, and in the film everything has its real shape, material and detail."
            % listed(["the %s figure is %s" % (colour_name(scene.people[w]["color"]), scene.people[w]["name"]) for w in scene.people if w in c.start or w in c.end] + ["the plain %s %s stands for the %s" % (" or ".join(dict.fromkeys(colour_name(stage.things[k]["color"]) for _, stage in c.stages if k in stage.things)), scene.props[k]["form"], scene.props[k]["label"]) for k in props if any(k in stage.things for _, stage in c.stages)] or ["nobody is in it"])]
    turns = ["at %g seconds the %s turn%s %s, which stands for this: %s" % (t, n["label"], "" if n["label"].endswith("s") else "s", colour_name(n["color"]), n["now"] or "see above")
             for (_, was), (t, stage) in zip(c.stages, c.stages[1:]) for m, n in ((was.things.get(k), stage.things.get(k)) for k in props) if m and n and m["color"] != n["color"]]
    bare = ["to the %s at %g seconds" % (n["label"], t)
            for (_, was), (t, stage) in zip(c.stages, c.stages[1:]) for m, n in ((was.things.get(k), stage.things.get(k)) for k in props) if m and n and n["now"] != m["now"] and dict(m, now="") == dict(n, now="")]
    if steered(c) or rolls(c):
        out.append("- If a guide video of the plan is attached: follow its camera move, its timing and the places and poses of the people in every moment. Do not copy its look." if not loose else
                   "- If a guide video is attached: it is the empty set, filmed with the camera move to use. Follow its camera move and timing exactly%s. Do not copy its look." % (", and put the people into it" if crowd else "") if not rolls(c) else
                   "- If a guide video is attached: it is the set%s, filmed with the camera to use. In it, %s.%s Follow its camera, those places and the timing exactly%s. Do not copy its look."
                   % (" without the people" if crowd else "", listed(["the %s %s marks the %s at every moment" % (colour_name(scene.props[k]["color"]), scene.props[k]["form"], scene.props[k]["label"]) for k in props if goes(c, k)] + turns or ["nothing moves"]),
                      " Not drawn in it, so take it from the text: what happens %s." % listed(bare) if bare else "", ", and put the people into it" if crowd else ""))
    if before and not c.jump and not before.cam_end.same_as(c.cam_start):       # some models end the clip on such a picture
        out.append("- If the last frame of the clip before is attached: take from it only how the place, the things, the light and the clothes look. It was seen by the old camera, and this clip never shows that view.")
    cast = [p for w, p in scene.people.items() if any(w in st for _, st in c.keys) and (p["keep"] or p["voice"] or p["pictures"])]
    if cast:
        out += ["", "CHARACTERS"]
        for p in cast:
            out.append("- %s: %s" % (p["name"], " ".join((["always %s." % p["keep"]] if p["keep"] else []) + (["Voice: %s." % p["voice"]] if p["voice"] else [])
                                                          + (["If pictures of %s are attached, take the face, the hair and the clothes from them." % p["name"]] if p["pictures"] else []))))
    return "\n".join(out) + "\n"


def short(scene, i):
    """The same in a few lines, for video tools with a small text limit."""
    c, name, props = scene.clips[i], lambda w: scene.people[w]["name"], told(scene.clips[i])

    def prop(stage, cam):
        rows = [(stage.things[k], cam.frame(middle_of(stage.things[k]))) for k in props if k in stage.things and shows(cam, stage.things[k])]
        return ["%s%s %s%s" % (t["label"], " (%s)" % t["now"] if t["now"] else "", across(p[0]) if in_frame(p) else "at the edge",
                               ", front " + toward_words(cam.view_angle(middle_of(t), t["turn"]), cam.above(middle_of(t))) if t["form"] == "car" else "") for t, p in rows]

    def one(scene, cam, who, st, crowd):
        v, on = look(scene, cam, who, st, crowd), scene.things.get(st["on"])
        part = v.glimpse()
        if not part:
            return "%s is %s" % (name(who), "out of frame" if v.inside < SLIVER else v.cover())
        spot = "mostly out of frame, only the %s showing" % part if v.mostly_out else across(v.x)
        pose = POSES[st["pose"]] + (" on the " + on["label"] if on else "") + (", in the air" if st["lift"] > 0.1 else "")
        return ", ".join(["%s %s" % (name(who), spot), pose, turned_words(scene, cam, who, st)] + [few for _, few in arrow_words(scene, cam, who, st)])
    still = holds_still(c)
    moved = [w for w in c.end if w not in c.start or not still or not same_states({0: c.start[w]}, {0: c.end[w]})]
    same = [name(w) for w in c.end if w not in moved]
    out = [scene.name[0].upper() + scene.name[1:] + "."] if scene.name else []
    out += ["Camera %s. Left and right are those of the picture." % ("fixed" if still else "moves")]
    out += [" ".join(k[2:] for k in camera_words(scene, c)[2:])] if steered(c) else []
    opens = [one(c.first, c.cam_start, w, s, c.start) for w, s in c.start.items()] + prop(c.first, c.cam_start)
    out += ["Opens with: %s." % "; ".join(opens)] if opens else []
    out += [c.action] if c.action else []
    closes = [one(c.last, c.cam_end, w, c.end[w], c.end) for w in moved] + (["%s unchanged" % listed(same)] if same else []) + (prop(c.last, c.cam_end) if not still or rolls(c) else [])
    out += ["Ends with: %s." % "; ".join(closes)] if closes else []
    return "\n".join(out) + "\n"


def listed(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def colour_name(c):
    """A plain word for a colour, so the wording can say which figure is whom."""
    h, l, s = colorsys.rgb_to_hls(*(v / 255.0 for v in c))
    if l < 0.12 or l > 0.92 or s < 0.16:
        return "black" if l < 0.2 else "white" if l > 0.85 else "grey"
    if 15 / 360 <= h < 45 / 360 and l < 0.42:
        return "brown"
    return next(word for top, word in ((12, "red"), (45, "orange"), (68, "yellow"), (160, "green"), (190, "teal"), (250, "blue"), (290, "purple"), (335, "pink"), (361, "red")) if h * 360 < top)


def ease(k):
    """People and what follows them start and stop gently."""
    return k * k * (3 - 2 * k)


def glide(track, t):
    """A smooth way through (time, value) pairs that never swings past them. What drives in at speed keeps it, and what stands still from one moment to the next stands still."""
    if len(track) == 1 or t <= track[0][0]:
        return track[0][1]
    if t >= track[-1][0]:
        return track[-1][1]
    step = [(q[0] - p[0], (q[1] - p[1]) / (q[0] - p[0])) for p, q in zip(track, track[1:])]

    def slope(n):
        if len(step) == 1:
            return step[0][1]
        if 0 < n < len(step):
            (h, d), (h1, d1) = step[n - 1], step[n]
            return 3 * (h + h1) / ((2 * h1 + h) / d + (h1 + 2 * h) / d1) if d * d1 > 0 else 0.0
        (h, d), (h1, d1) = (step[0], step[1]) if n == 0 else (step[-1], step[-2])
        v = ((2 * h + h1) * d - h * d1) / (h + h1)
        return 0.0 if v * d <= 0 else 3 * d if d * d1 <= 0 and abs(v) > 3 * abs(d) else v
    i = max(n for n in range(len(step)) if track[n][0] <= t)
    h, k = step[i][0], (t - track[i][0]) / step[i][0]
    return track[i][1] * (1 + 2 * k) * (1 - k) ** 2 + track[i + 1][1] * k * k * (3 - 2 * k) + h * (slope(i) * k * (1 - k) ** 2 - slope(i + 1) * k * k * (1 - k))


def rolls(c):
    """Does any thing move, change, come or go during the clip?"""
    return any(stage is not c.first for _, stage in c.stages)


def scene_at(scene, c, t):
    """The scene part-way through a clip, with everything that moves where it is at that second."""
    if not rolls(c):
        return c.first
    i, here = max(n for n in range(len(c.stages)) if c.stages[n][0] <= t + 1e-9), {}
    for key, now in c.stages[i][1].things.items():
        a, b = i, i
        while a > 0 and key in c.stages[a - 1][1].things:
            a -= 1
        while b < len(c.stages) - 1 and key in c.stages[b + 1][1].things:
            b += 1
        run = [(when, stage.things[key]) for when, stage in c.stages[a:b + 1]]
        if all(k == now for _, k in run):
            here[key] = now
            continue
        turns = [run[0][1]["turn"]]
        for (_, p), (_, q) in zip(run, run[1:]):        # as written up to half a circle, else the short way
            turns.append(turns[-1] + (q["turn"] - p["turn"] if abs(q["turn"] - p["turn"]) <= 180 else wrap(q["turn"] - p["turn"])))
        way = lambda pick: glide([(when, pick(k)) for when, k in run], t)
        high = way(lambda k: k["height"])
        here[key] = dict(now, at=(way(lambda k: k["at"][0]), way(lambda k: k["at"][1])), size=(way(lambda k: k["size"][0]), way(lambda k: k["size"][1])), base=way(lambda k: k["base"]),
                         height=high, seat=high if now["seat"] >= now["height"] else min(now["seat"], high), turn=glide([(when, k) for (when, _), k in zip(run, turns)], t))
    return c.first.then(here)


def travels(c):
    """Does the camera change its place, aim or lens during the clip?"""
    return any(turn or not c.path[0][1].same_as(k) for _, k, turn in c.path[1:])


def steered(c):
    """Is the camera moved at beats or in a circle? Then its way is more than a line from the first view to the last."""
    return travels(c) and (len(c.path) > 2 or any(turn for _, _, turn in c.path))


def holds_still(c):
    """Does the camera stay as it is for the whole clip? One that is aimed at a person turns with them, also when they come back in the end."""
    places = [st[c.follow]["at"] for _, st in c.keys if c.follow in st] if c.follow else []
    return not travels(c) and all(math.dist(p, places[0]) < 0.05 for p in places)


def blend(scene, c, t):
    """The camera part-way through a clip."""
    n = max(n for n in range(len(c.path) - 1) if c.path[n][0] <= t)
    (s0, a, _), (s1, b, turn) = c.path[n], c.path[n + 1]
    k = min(1.0, (t - s0) / (s1 - s0))
    mix = lambda p, q, k: tuple(x + (y - x) * k for x, y in zip(p, q))
    aim, i = mix(a.aim, b.aim, k), max(n for n in range(len(c.keys) - 1) if c.keys[n][0] <= t)
    (t0, x), (t1, y) = c.keys[i], c.keys[i + 1]
    if c.follow and c.follow in x and c.follow in y:        # aimed at a person by name: stay on them
        spots = [st[c.follow]["at"] + (aim[2] if "aim_up" in c.cam_raw else scene.level(c.follow, st[c.follow], 0.7),) for st in (x, y)]
        aim = mix(spots[0], spots[1], ease((t - t0) / (t1 - t0)))
    if c.tracks:                            # aimed at a car by name: stay on it
        car = scene_at(scene, c, t).things.get(c.tracks)
        aim = car["at"] + (aim[2],) if car else aim
    at, flat = mix(a.at, b.at, k), math.hypot(a.f[0], a.f[1])
    if turn:                                # in a circle round what it aims at
        (dx, dy), far = (a.at[0] - a.aim[0], a.at[1] - a.aim[1]), math.dist(b.at, b.aim[:2])
        near = math.hypot(dx, dy)
        way, r = heading(bearing((0, 0), (dx, dy)) - turn * k), near + (far - near) * k
        at = (aim[0] + way[0] * r, aim[1] + way[1] * r)
    if math.dist(aim[:2], at) < 0.06:       # for a moment right below or above the camera: keep the way it looked at first
        aim = (at[0] + 0.06 * a.f[0] / flat, at[1] + 0.06 * a.f[1] / flat, aim[2])
    return Camera(at, a.up + (b.up - a.up) * k, aim, a.lens + (b.lens - a.lens) * k, scene.size)


def camera_words(scene, c):
    """The way of a camera that is moved at beats or in a circle, one line for each part."""
    out = ["", "CAMERA MOVE", "- One unbroken shot, no cuts."]
    for (t0, a, _), (t1, b, turn) in zip(c.path, c.path[1:]):
        near, far, bits = math.dist(a.at, a.aim[:2]), math.dist(b.at, b.aim[:2]), []
        along = math.dist(a.aim[:2], b.aim[:2]) > 0.5       # it films something that moves, and goes with it
        if turn:
            bits.append("circles %d degrees round the action, travelling to its own %s" % (round(abs(turn)), "right" if turn > 0 else "left"))
        elif math.dist(a.at, b.at) > 0.15:
            go = tuple(q - p for p, q in zip(a.at, b.at))
            right, ahead = go[0] * a.r[0] + go[1] * a.r[1], (go[0] * a.f[0] + go[1] * a.f[1]) / math.hypot(a.f[0], a.f[1])
            ways = (["%.1f m %s" % (abs(ahead), "forward" if ahead > 0 else "backward")] if along and abs(ahead) > 0.3 else []) + (["%.1f m to its own %s" % (abs(right), side(right))] if abs(right) > 0.3 else [])
            if ways:
                bits.append("travels " + " and ".join(ways))
        if abs(far - near) > 0.25:
            bits.append("lets the distance to what it films %s from %.1f to %.1f m" % ("shrink" if far < near else "grow", near, far) if along and not turn else
                        "moves %s, from %.1f to %.1f m" % ("closer" if far < near else "back", near, far))
        if abs(b.up - a.up) > 0.15:
            bits.append("%s from %.1f to %.1f m above the floor" % ("rises" if b.up > a.up else "sinks", a.up, b.up))
        if abs(b.lens - a.lens) > 3:
            bits.append("zooms %s" % ("in" if b.lens > a.lens else "out"))
        if not bits and not a.same_as(b):
            bits.append("turns to a new aim without moving")
        out.append("- From %g to %g seconds the camera %s." % (t0, t1, listed(bits) if bits else "holds still"))
    return out


def same_states(a, b):
    return set(a) == set(b) and all(math.dist(a[k]["at"], b[k]["at"]) < 0.05 and abs(wrap(a[k]["facing"] - b[k]["facing"])) < 3
                                    and a[k]["pose"] == b[k]["pose"] and a[k]["arrows"] == b[k]["arrows"]
                                    and a[k]["on"] == b[k]["on"] and a[k].get("now", "") == b[k].get("now", "") and abs(a[k]["lift"] - b[k]["lift"]) < 0.05 for k in a)


def depth_order(scene, cam, states):
    rows = sorted((v.far, scene.people[who]["name"]) for who, v in ((w, look(scene, cam, w, s, states)) for w, s in states.items()) if v.seen >= SLIVER)
    if len(rows) < 2 or rows[-1][0] - rows[0][0] < 0.3:
        return []
    return ["- Nearest to the camera first: %s." % ", ".join(n for _, n in rows)]


def fixed(scene, cam, but=()):
    """The things in the picture that neither move nor change, each with its words. but names the ones that have been told."""
    rows = {}
    for key, t in scene.shown(cam).items():
        if key in but:
            continue
        p, name = cam.frame(t["at"] + (t["base"] + t["height"] / 2,)), t["label"] + (" (%s)" % t["look"] if t["look"] else "")
        if p and 0 <= p[0] <= 1 and -0.2 <= p[1] <= 1.2:
            rows[key] = "%s %s, %.1f m away" % (name, across(p[0]), p[2])
        elif any(in_frame(cam.frame(q + (t["base"] + t["height"] * k,))) for q in corners(t) for k in (0, 0.5, 1)):
            rows[key] = "%s partly in the picture, at the %s edge" % (name, side(cam.local(t["at"] + (0,))[0]))
    return rows


def things_line(rows, first=True):
    return ["- %s: %s." % ("Fixed things" if first else "In view by now", "; ".join(rows.values()))] if rows else []


def numbers(scene, i):
    """The same facts as numbers, for tools that take them."""
    c, pose = scene.clips[i], extra("floormarks_pose")
    before, props = scene.clips[i - 1] if i else None, told(scene.clips[i])

    def moment(scene, cam, states):
        rows = {}
        for who, st in states.items():
            spot, v = scene.middle(who, st), look(scene, cam, who, st, states)
            row = {"map": {"at": [round(k, 3) for k in st["at"]], "facing": round(st["facing"], 1), "pose": st["pose"]},
                   "facing_in_picture": round(cam.view_angle(spot, st["facing"]), 1)}
            for key, p in (("floor_spot", cam.frame(st["at"] + (scene.level(who, st, 0.0),))), ("head_top", cam.frame(crown(scene, who, st)))):
                row[key] = [round(p[0], 3), round(p[1], 3)] if p else None
            row.update(metres_from_camera=round(v.far, 2), visible=round(v.seen, 2))
            if pose:
                row.update(pose.numbers(scene, cam, who, st))
            rows[who] = row
        return rows
    cam = lambda k: {"at": [round(v, 3) for v in k.pos], "aim": [round(v, 3) for v in k.aim], "lens": k.lens}
    out = {"clip": c.id, "seconds": c.seconds, "frame": list(scene.size),
            "about": "Picture positions run from 0,0 (top left) to 1,1. floor_spot is the floor under the hips. facing_in_picture: 0 faces the camera, 90 faces frame right, "
                     "-90 frame left, 180 away; in a shot from above 0 is the bottom of the picture and 180 the top. visible is the share of the body that can be seen, 0 to 1. "
                     "On the map, facing 0 is up the map and 90 is right. arrows_in_picture are [frame right, frame up, toward the camera]. "
                     "joints_in_picture are [x, y, metres from the camera].",
            "same_camera_as_last_clip": bool(before and before.cam_end.same_as(c.cam_start)),
            "camera": {"start": cam(c.cam_start), "end": cam(c.cam_end)},
            "start": moment(c.first, c.cam_start, c.start), "end": moment(c.last, c.cam_end, c.end),
            "beats": [dict(t=t, people=moment(stage, blend(scene, c, t), st)) for (t, st), (_, stage) in zip(c.keys[1:-1], c.stages[1:-1])]}
    if props:
        out["things"] = [dict(t=t, **{k: thing_state(stage.things[k]) for k in props if k in stage.things}) for t, stage in c.stages]
    return out


def thing_state(t):
    """Where a thing is and how it is, as in the scene file."""
    return dict({"at": [round(k, 3) for k in t["at"]], "turn": round(t["turn"], 1), "base": round(t["base"], 3), "size": [round(k, 3) for k in t["size"]], "height": round(t["height"], 3)},
                **({"now": t["now"]} if t["now"] else {}))


# ---------------------------------------------------------------- drawing

@functools.lru_cache(maxsize=4096)
def _table(c, a):
    return bytes(int(v + (c - v) * a / 64.0 + 0.5) for v in range(256))


# A small stroke font drawn for this file: each glyph is lines through points on a 4 by 6 grid.
FONT = dict(p.split("=") for p in (
    "A=002640_1333 B=00063645443303_3342413000 C=4536160501103041 D=00062644422000 E=46060040_0333 F=460600_0333 "
    "G=45361605011030414323 H=0600_4640_0343 I=2620_1636_1030 J=4641301001 K=0600_4602_1340 L=060040 M=0006234640 N=00064046 "
    "O=100105163645413010 P=00063645443303 Q=100105163645413010_2240 R=00063645443303_2340 S=453616050413334241301001 T=0646_2620 "
    "U=060110304146 V=062046 W=0610233046 X=0640_0046 Y=062346_2320 Z=06460040 0=100105163645413010 1=152620_1030 2=05163645440040 "
    "3=0516364544334241301001_1333 4=30360242 5=460603334241301001 6=4536160501103041423303 7=064610 8=13040516364544331302011030414233 "
    "9=4313040516364541301001 .=2021 ,=2110 -=1333 +=0343_2521 /=0046 (=36252130 )=16252110 '=2624 !=2622_2021 ?=05163645442322_2021 "
    "#=1016_3036_0242_0444 %=0046_1516_3130 &=0242_2521 _=0040 :=2122_2425").split(" "))


class Canvas:
    def __init__(self, w, h, back=(255, 255, 255)):
        self.w, self.h = w, h
        self.b = bytearray(bytes(back) * (w * h))

    def run(self, y, x0, x1, colour, a=1.0):
        o, e = (y * self.w + x0) * 3, (y * self.w + x1) * 3
        if a >= 0.995:
            self.b[o:e] = bytes(colour) * (x1 - x0)
        else:
            k = int(a * 64 + 0.5)
            for c in range(3):
                self.b[o + c:e:3] = self.b[o + c:e:3].translate(_table(colour[c], k))

    def poly(self, pts, colour, a=1.0):
        """Fill a polygon with smooth edges."""
        ys = [p[1] for p in pts]
        if not all(math.isfinite(v) for p in pts for v in p):
            return
        edges = []
        for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
            if y1 > y2:
                x1, y1, x2, y2 = x2, y2, x1, y1
            if y1 != y2:
                edges.append((y1, y2, x1, (x2 - x1) / (y2 - y1)))
        w, buf, (red, green, blue) = float(self.w), self.b, colour
        if max(p[0] for p in pts) <= 0 or min(p[0] for p in pts) >= w:
            return
        for y in range(max(0, int(math.floor(min(ys)))), min(self.h - 1, int(math.floor(max(ys)))) + 1):
            runs = []
            for s in (0.125, 0.375, 0.625, 0.875):
                yy = y + s
                xs = sorted(x + (yy - ya) * k for ya, yb, x, k in edges if ya <= yy < yb)
                for i in range(0, len(xs) - 1, 2):
                    left, right = max(0.0, xs[i]), min(w, xs[i + 1])
                    if right > left:
                        runs.append((left, right))
            if not runs:
                continue
            m0 = m1 = 0
            if len(runs) == 4:
                m0, m1 = int(math.ceil(max(r[0] for r in runs))), int(min(r[1] for r in runs))
                if m1 > m0:
                    self.run(y, m0, m1, colour, a)
                else:
                    m0 = m1 = 0
            cover = {}
            for left, right in runs:
                first, last = int(left), min(self.w, int(math.ceil(right)))
                spans = ((first, min(last, m0)), (max(first, m1), last)) if m1 > m0 else ((first, last),)
                for p, q in spans:
                    for x in range(p, q):
                        cover[x] = cover.get(x, 0.0) + (min(right, x + 1) - max(left, x)) * 0.25
            for x, k in cover.items():
                if k > 0.01:
                    o, k = (y * self.w + x) * 3, min(k, 1.0) * a
                    buf[o] += int((red - buf[o]) * k)
                    buf[o + 1] += int((green - buf[o + 1]) * k)
                    buf[o + 2] += int((blue - buf[o + 2]) * k)

    def circle(self, x, y, r, colour, a=1.0):
        n = max(12, min(64, int(r * 2)))
        self.poly([(x + r * math.cos(2 * math.pi * i / n), y + r * math.sin(2 * math.pi * i / n)) for i in range(n)], colour, a)

    def line(self, p, q, width, colour, a=1.0, dash=None, caps=False):
        dx, dy = q[0] - p[0], q[1] - p[1]
        n = math.hypot(dx, dy)
        if n < 1e-6:
            return
        if dash:
            step, t = dash, 0.0
            while t < n:
                e = min(n, t + step * 0.55)
                self.line((p[0] + dx * t / n, p[1] + dy * t / n), (p[0] + dx * e / n, p[1] + dy * e / n), width, colour, a)
                t += step
            return
        ox, oy = -dy / n * width / 2, dx / n * width / 2
        self.poly([(p[0] + ox, p[1] + oy), (q[0] + ox, q[1] + oy), (q[0] - ox, q[1] - oy), (p[0] - ox, p[1] - oy)], colour, a)
        if caps:
            self.circle(p[0], p[1], width / 2, colour, a)
            self.circle(q[0], q[1], width / 2, colour, a)

    def arrow(self, p, q, width, colour, a=1.0, inside=None):
        """With a colour inside, the first colour is only the outline."""
        dx, dy = q[0] - p[0], q[1] - p[1]
        n = math.hypot(dx, dy)
        if n < 1e-6:
            return
        dx, dy, head = dx / n, dy / n, min(n * 0.6, width * 3.2)
        s = (q[0] - dx * head, q[1] - dy * head)
        self.line(p, s, width, colour, a)
        self.poly([q, (s[0] - dy * head * 0.6, s[1] + dx * head * 0.6), (s[0] + dy * head * 0.6, s[1] - dx * head * 0.6)], colour, a)
        if inside:
            rim, q = 2.0, (q[0] - dx * 3.9, q[1] - dy * 3.9)
            s, head = (s[0] + dx * rim, s[1] + dy * rim), head - 5.9
            self.line(p, s, width - 2 * rim, inside, a)
            self.poly([q, (s[0] - dy * head * 0.6, s[1] + dx * head * 0.6), (s[0] + dy * head * 0.6, s[1] - dx * head * 0.6)], inside, a)

    def text(self, x, y, words, size=14, colour=(40, 48, 60), anchor="left", halo=None):
        """Capital letters, with x, y at the middle of the line."""
        words = plain(words).upper()
        k, step = size / 6.0, size / 6.0 * 5.6
        width = step * len(words) - k * 1.6
        x -= width / 2 if anchor == "middle" else width if anchor == "right" else 0
        for colour_, w in ([(halo, size * 0.55)] if halo else []) + [(colour, max(1.3, size * 0.14))]:
            for i, ch in enumerate(words):
                self.stamp(int(round(x + i * step)), int(round(y - size / 2)), colour_, *glyph(ch, size, w))
        return width

    def stamp(self, x, y, colour, edge, dots):
        """Put down a letter that was drawn before."""
        buf, w, h = self.b, self.w, self.h
        for u, v, k in dots:
            u, v = u + x - edge, v + y - edge
            if 0 <= u < w and 0 <= v < h:
                o = (v * w + u) * 3
                buf[o] += (colour[0] - buf[o]) * k // 255
                buf[o + 1] += (colour[1] - buf[o + 1]) * k // 255
                buf[o + 2] += (colour[2] - buf[o + 2]) * k // 255

    def png(self):
        raw, n = bytearray(), self.w * 3
        for y in range(self.h):
            raw.append(0)
            raw += self.b[y * n:(y + 1) * n]
        return png_bytes(self.w, self.h, 2, 8, bytes(raw))

    def save(self, path):
        with open(path, "wb") as f:
            f.write(self.png())


@functools.lru_cache(maxsize=1024)
def glyph(ch, size, pen):
    """One letter, drawn once: the margin round it, and its dots as (x, y, strength)."""
    k, edge = size / 6.0, int(pen / 2) + 2
    cv = Canvas(int(size) + 2 * edge, int(size) + 2 * edge + 1, (0, 0, 0))
    for stroke in FONT.get(ch, "" if ch == " " else "1016363010").split("_"):
        pts = [(edge + int(stroke[j]) * k, edge + size - int(stroke[j + 1]) * k) for j in range(0, len(stroke), 2)]
        for p, q in zip(pts, pts[1:]):
            cv.line(p, q, pen, (255, 255, 255), caps=pen > 3)
    return edge, [(i % cv.w, i // cv.w, v) for i, v in enumerate(cv.b[::3]) if v]


def png_bytes(w, h, kind, bits, raw):
    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, bits, kind, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def plain(text):
    return "".join(c for c in unicodedata.normalize("NFKD", str(text)) if not unicodedata.combining(c))


def label_for(scene, who):
    """The drawn font only has Latin letters, so other scripts fall back to the id or a number."""
    for text in (scene.people[who]["name"], who):
        if all(c == " " or c in FONT for c in plain(text).upper()):
            return text
    return "P%d" % (list(scene.people).index(who) + 1)


def draw_map(scene, c):
    """Top view: a circle and an arrow for each person. White is the start, solid is the end."""
    xs, ys = [0, scene.width], [0, scene.depth]
    scene, was, moving = c.last, c.first.things, [k for k in c.first.props if goes(c, k)]
    ways = {key: [stage.things[key]["at"] for stage in (scene_at(scene, c, c.seconds * i / 48) for i in range(49)) if key in stage.things] for key in moving}
    for t in [t for k in moving for t in (was.get(k), scene.things.get(k)) if t]:
        xs += [q[0] for q in corners(t)]
        ys += [q[1] for q in corners(t)]
    way = [blend(scene, c, c.seconds * i / 48).at for i in range(49)] if steered(c) else []
    for spot in [c.cam_start.at, c.cam_end.at] + way:
        xs.append(spot[0])
        ys.append(spot[1])
    for _, st in c.keys:
        xs += [s["at"][0] for s in st.values()]
        ys += [s["at"][1] for s in st.values()]
    x0, x1, y0, y1 = min(xs) - 0.6, max(xs) + 0.6, min(ys) - 0.6, max(ys) + 0.6
    k = min(1000 / (x1 - x0), 860 / (y1 - y0))
    head, foot = 46, 34
    w, h = max(560, int((x1 - x0) * k)), int((y1 - y0) * k) + head + foot
    off = (w - (x1 - x0) * k) / 2
    at = lambda p: (off + (p[0] - x0) * k, head + (y1 - p[1]) * k)
    cv = Canvas(w, h, (246, 247, 249))
    cv.poly([at(p) for p in ((0, 0), (scene.width, 0), (scene.width, scene.depth), (0, scene.depth))], (255, 255, 255))
    step = max(1, int(max(scene.width, scene.depth) / 12))
    for i in range(0, int(scene.width) + 1, step):
        cv.line(at((i, 0)), at((i, scene.depth)), 1, (226, 230, 235))
    for i in range(0, int(scene.depth) + 1, step):
        cv.line(at((0, i)), at((scene.width, i)), 1, (226, 230, 235))
    box = [at(p) for p in ((0, 0), (scene.width, 0), (scene.width, scene.depth), (0, scene.depth))]
    for p, q in zip(box, box[1:] + box[:1]):
        cv.line(p, q, 3, (70, 80, 95), caps=True)
    moved = travels(c)
    for cam, a in ([(c.cam_start, 0.5)] if moved else []) + [(c.cam_end if moved else c.cam_start, 1.0)]:
        reach, mid = max(scene.width, scene.depth) * 0.9, bearing(cam.at, cam.aim)
        spread = math.degrees(math.atan(cam.tx))
        rim = [(cam.at[0] + heading(mid + d)[0] * reach, cam.at[1] + heading(mid + d)[1] * reach) for d in (-spread, -spread / 2, 0, spread / 2, spread)]
        cv.poly([at(cam.at)] + [at(p) for p in rim], (70, 130, 220), 0.13 * a)
        for p in (rim[0], rim[-1]):
            cv.line(at(cam.at), at(p), 1.5, (70, 130, 220), 0.6 * a)
    for p, q in zip(way, way[1:]):
        cv.line(at(p), at(q), 2.5, (35, 75, 150), 0.8, dash=7)
    for key in moving:
        for p, q in zip(ways[key], ways[key][1:]):
            cv.line(at(p), at(q), 3, scene.props[key]["color"], 0.8, dash=9)
    for t, ghost in [(was[key], True) for key in moving if key in was] + [(t, False) for t in scene.things.values()]:
        pts = [at(p) for p in corners(t)]
        cv.poly(pts, (255, 255, 255) if ghost else shade(t["color"], 1.45))
        for b in [b for b in pieces(t)[1:] if not ghost]:
            cv.poly([at(p) for p in corners(b)], shade(t["color"], 0.9))
        for p, q in zip(pts, pts[1:] + pts[:1]):
            cv.line(p, q, 2, shade(t["color"], 0.75), caps=True)
        if t["form"] == "car":          # an arrow out of its front
            (x, y), d = t["at"], heading(t["turn"])
            cv.arrow(at((x + d[0] * t["size"][1] * 0.42, y + d[1] * t["size"][1] * 0.42)), at((x + d[0] * t["size"][1] * 0.78, y + d[1] * t["size"][1] * 0.78)), 5, shade(t["color"], 0.75), inside=(255, 255, 255) if ghost else None)
    r, full = min(max(0.24 * k, 13), 34), []
    for who in [w for w in scene.people if any(w in st for _, st in c.keys)]:
        colour = scene.people[who]["color"]
        path = [(t, st[who]) for t, st in c.keys if who in st]
        for (_, a), (_, b) in zip(path, path[1:]):
            cv.line(at(a["at"]), at(b["at"]), 3, colour, 0.75, dash=11)
        last = path[-1][1]
        covered = lambda s: math.dist(s["at"], last["at"]) < 0.05 and turned(s, last) < 3 and (head_turn(s) is None) == (head_turn(last) is None)
        for i, (_, s) in enumerate(path):
            if i == len(path) - 1 or not covered(s):
                full += mark(cv, at, scene, who, s, r, colour, solid=i == len(path) - 1 and who in c.end)
    for cam, a in ([(c.cam_start, 0.45)] if moved else []) + [(c.cam_end if moved else c.cam_start, 1.0)]:
        p, d = at(cam.at), heading(bearing(cam.at, cam.aim))
        d = (d[0], -d[1])
        turn = lambda u, v: (p[0] + d[0] * u - d[1] * v, p[1] + d[1] * u + d[0] * v)
        cv.poly([turn(-13, -9), turn(7, -9), turn(7, 9), turn(-13, 9)], (35, 75, 150), a)
        cv.poly([turn(7, -4), turn(17, -10), turn(17, 10), turn(7, 4)], (35, 75, 150), a)
        full.append((p[0] - 15, p[1] - 15, p[0] + 15, p[1] + 15))

    names = []

    def name(words, size, colour, spots):
        """It goes to the first of these spots that covers the least of what is there already."""
        half = len(plain(words)) * size * 0.47 + 2
        box = lambda p: (p[0] - half, p[1] - size / 2 - 3, p[0] + half, p[1] + size / 2 + 3)
        spots = [(max(min(p[0] + side * half, w - half - 4), half + 4), max(min(p[1], h - 42), 48)) for p, side in spots]
        near = [b for b in full if b[0] < max(p[0] for p in spots) + half and b[2] > min(p[0] for p in spots) - half and b[1] < max(p[1] for p in spots) + size and b[3] > min(p[1] for p in spots) - size]
        over = lambda p, q: (min(p[2], q[2]) - max(p[0], q[0])) * (min(p[3], q[3]) - max(p[1], q[1])) if p[0] < q[2] and q[0] < p[2] and p[1] < q[3] and q[1] < p[3] else 0.0
        best = min(spots, key=lambda p: sum(over(box(p), b) for b in near))
        full.append(box(best))
        names.append((best[0], best[1], words, size, colour, "middle", (255, 255, 255)))

    around = lambda x, y, gap: [((x, y + gap), 0), ((x, y - gap), 0), ((x + gap - 6, y), 1), ((x - gap + 6, y), -1)]
    x, y = at((c.cam_end if moved else c.cam_start).at)
    name("camera", 12, (35, 75, 150), [((x + 18, y), 1), ((x - 18, y), -1)] + around(x, y, 26))
    for who in scene.people:
        s = c.end.get(who) or c.start.get(who)
        if s:
            x, y = at(s["at"])
            name(label_for(scene, who), 14, shade(scene.people[who]["color"], 0.7), around(x, y, r + 15) + around(x, y, r * 2.5 + 15))
    for t in scene.things.values():
        x, y = at(t["at"])
        ends_y = [at(p)[1] for p in corners(t)]
        name(t["label"], 12, (60, 68, 80), [((x, v), 0) for v in (y, min(ends_y) + 13, max(ends_y) - 13, min(ends_y) - 13, max(ends_y) + 13)])
    for n in reversed(names):       # people last, so that nothing is written over them
        cv.text(*n)
    cv.text(14, 23, "clip %s - top view" % c.id, 16)
    cv.text(14, h - 17, "white: start   solid: end   square: %g m" % step, 11, (95, 104, 118))
    return cv


def mark(cv, at, scene, who, s, r, colour, solid):
    """The floor mark: a circle with an arrow, or a bar with a head if the person is lying down. Gives back the boxes it fills."""
    x, y = at(s["at"])
    turn = head_turn(s)
    if turn is not None:
        a, b = (at(p) for p in ends(scene, who, s))
        cv.line(a, b, r * 1.25, colour, caps=True)
        if not solid:
            cv.line(a, b, r * 0.8, (255, 255, 255), caps=True)
        cv.circle(a[0], a[1], r * 0.82, shade(colour, 0.7))
        cv.circle(a[0], a[1], r * 0.6, colour if solid else (255, 255, 255))
        dots, size = [(a[0] + (b[0] - a[0]) * i / 12.0, a[1] + (b[1] - a[1]) * i / 12.0) for i in range(13)], r * 0.65
    else:
        d, wide = heading(s["facing"]), max(4.5, r * 0.32)
        dots, size = [(x + d[0] * r * i, y - d[1] * r * i) for i in (1.3, 1.6, 1.9, 2.2, 2.5)], r * 0.3
        cv.arrow((x, y), dots[-1], wide if solid else wide + 1.5, shade(colour, 0.7), inside=None if solid else (255, 255, 255))      # somebody who turns on the spot shows both arrows
        cv.circle(x, y, r, shade(colour, 0.7))
        cv.circle(x, y, r - 3, colour if solid else (255, 255, 255))
    return [(p[0] - n, p[1] - n, p[0] + n, p[1] + n) for p, n in [(p, size) for p in dots] + ([] if turn is not None else [((x, y), r)])]


GLASS, LAMPS = (62, 74, 88), {1: (255, 246, 205), -1: (196, 28, 28)}


class View:
    """The picture from the camera. Things and people are painted far to near."""

    SKY, FLOOR, GRID = (226, 231, 237), (205, 210, 216), (184, 190, 198)

    def __init__(self, scene, cam, bare=False):
        self.scene, self.cam = scene, cam
        self.cv = Canvas(cam.size[0], cam.size[1], (0, 0, 0) if bare else self.SKY)
        key = (cam.pos, cam.f, cam.lens, cam.size)
        if bare:
            return
        if key in scene.empty:
            self.cv.b[:] = scene.empty[key]
            return
        self.room(scene, cam)
        if len(scene.empty) > 1:
            scene.empty.clear()
        scene.empty[key] = bytes(self.cv.b)

    def room(self, scene, cam):
        """The place with nobody and nothing in it. Kept, because many pictures share it."""
        w, h = cam.size
        self.horizon = h / 2 * (1 + cam.f[2] / math.hypot(cam.f[0], cam.f[1]) / cam.ty)
        if self.horizon < h:
            self.cv.poly([(0, max(0, self.horizon)), (w, max(0, self.horizon)), (w, h), (0, h)], self.FLOOR)
        box = [(0, 0), (scene.width, 0), (scene.width, scene.depth), (0, scene.depth)]
        if scene.walls:
            self.poly3([p + (0,) for p in box], shade(self.FLOOR, 1.25))
            for p, q, light in zip(box, box[1:] + box[:1], (0.93, 0.97, 1.0, 0.97)):
                if (q[0] - p[0]) * (cam.at[1] - p[1]) - (q[1] - p[1]) * (cam.at[0] - p[0]) > 0:     # only walls we see from inside
                    self.poly3([p + (0,), q + (0,), q + (scene.walls,), p + (scene.walls,)], shade((238, 236, 231), light))
        step = max(1, int(max(scene.width, scene.depth) / 12))
        for i in range(0, int(scene.width) + 1, step):
            self.line3((i, 0, 0), (i, scene.depth, 0), 0.012, self.GRID)
        for i in range(0, int(scene.depth) + 1, step):
            self.line3((0, i, 0), (scene.width, i, 0), 0.012, self.GRID)

    def clip(self, pts):
        """Cut off whatever is behind the camera."""
        near, out = 0.08, []
        for p, q in zip(pts, pts[1:] + pts[:1]):
            if p[2] >= near:
                out.append(p)
            if (p[2] >= near) != (q[2] >= near):
                k = (near - p[2]) / (q[2] - p[2])
                out.append(tuple(a + (b - a) * k for a, b in zip(p, q)))
        return out

    def poly3(self, pts, colour, a=1.0):
        q = self.clip([self.cam.local(p) for p in pts])
        if len(q) >= 3:
            self.cv.poly([self.cam.flat(p) for p in q], colour, a)

    def scale(self, p):
        """Pixels for one metre at this point."""
        z = self.cam.local(p)[2]
        return self.cv.w / 2 / self.cam.tx / max(z, 0.08)

    def line3(self, p, q, width, colour, a=1.0, arrow=False, caps=False):
        """A line with real thickness in metres."""
        m, n = self.cam.local(p), self.cam.local(q)
        if m[2] < 0.08 and n[2] < 0.08:
            return
        if min(m[2], n[2]) < 0.08:
            k = (0.08 - m[2]) / (n[2] - m[2])
            cut = tuple(a_ + (b_ - a_) * k for a_, b_ in zip(m, n))
            m, n = (cut, n) if m[2] < 0.08 else (m, cut)
        one = self.cv.w / 2 / self.cam.tx
        (x1, y1), (x2, y2) = self.cam.flat(m), self.cam.flat(n)
        w1, w2 = max(1.0, width * one / m[2]), max(1.0, width * one / n[2])
        if arrow:
            self.cv.arrow((x1, y1), (x2, y2), (w1 + w2) / 2, colour, a)
            return
        d = math.hypot(x2 - x1, y2 - y1)
        if d > 1e-6:
            ox, oy = -(y2 - y1) / d / 2, (x2 - x1) / d / 2
            self.cv.poly([(x1 + ox * w1, y1 + oy * w1), (x2 + ox * w2, y2 + oy * w2), (x2 - ox * w2, y2 - oy * w2), (x1 - ox * w1, y1 - oy * w1)], colour, a)
        if caps:
            self.cv.circle(x1, y1, w1 / 2, colour, a)
            self.cv.circle(x2, y2, w2 / 2, colour, a)

    def ball(self, p, r, colour, a=1.0):
        q = self.cam.local(p)
        if q[2] > 0.08:
            x, y = self.cam.flat(q)
            self.cv.circle(x, y, max(1.0, r * self.scale(p)), colour, a)

    def head(self, p, r, face, colour):
        """Dark at the back, light at the front, with eyes: front and back can never be confused."""
        eye = lambda k: sum(d * (e - c) for d, e, c in zip(face, self.cam.pos, k)) > 0
        out = lambda f, s, u: (p[0] + face[0] * f + face[1] * s, p[1] + face[1] * f - face[0] * s, p[2] + face[2] * f + u)
        balls = [(p, r, 0.42), (out(r * 0.4, 0, 0), r * 0.84, 1.62)]
        for q, size, tint in balls if eye(p) else balls[::-1]:
            self.ball(q, size, shade(colour, tint))
        for s in (-0.36, 0.36):
            spot = out(r * 1.12, s * r, r * 0.12)
            if eye(spot) and (s * self.cam.turn((face[1], -face[0], 0.0))[2] > 0 or eye(out(r * 3, 0, 0))):
                self.ball(spot, r * 0.13, (20, 22, 26))

    def thing(self, t):
        part = t.get("part")
        if part == "body":
            return self.car(t)
        base, z = corners(t), t["base"]
        top, lid = z + t["height"], corners(dict(t, **t["roof"])) if part == "cabin" else base
        faces = [[p + (z,) for p in base], [p + (top,) for p in lid]]
        faces += [[base[i] + (z,), base[(i + 1) % 4] + (z,), lid[(i + 1) % 4] + (top,), lid[i] + (top,)] for i in range(4)]
        middle = t["at"] + ((z + top) / 2,)
        for i, f in enumerate(faces):
            c = tuple(sum(p[k] for p in f) / 4 for k in range(3))
            out = tuple(c[k] - middle[k] for k in range(3))
            if sum(out[k] * (self.cam.pos[k] - c[k]) for k in range(3)) > 0:
                self.poly3(f, shade(GLASS if part == "cabin" and i != 1 and (t["kind"] != "van" or i == 4) else t["color"], (0.6, 1.35, 0.92, 1.1, 0.92, 1.1)[i]))

    def car(self, t):
        """The body of a car on its wheels. Pale lamps are in front and red ones behind, so front and back can never be confused."""
        (w, d), h, z, (s, c) = t["size"], t["height"], t["base"], heading(t["turn"])
        at = lambda x, y, up: (t["at"][0] + x * c + y * s, t["at"][1] - x * s + y * c, z + up)
        self.thing(dict(t, base=z + 0.22 * h, height=0.78 * h, part=None))
        eye = own_axes(t, self.cam.pos)
        for k in (1, -1):
            if k * eye[0] > w / 2:
                for y in (0.31 * d, -0.31 * d):
                    for r, colour in ((0.36 * h, (30, 33, 38)), (0.18 * h, (150, 156, 164))):
                        self.poly3([at(k * (w / 2 + 0.01), y + r * math.cos(a), 0.36 * h + r * math.sin(a)) for a in (i * math.pi / 8 for i in range(16))], colour)
            if k * eye[1] > d / 2:
                for x in (0.33 * w, -0.33 * w):
                    self.poly3([at(x + m * 0.11 * w, k * (d / 2 + 0.01), n * h) for m, n in ((-1, 0.52), (1, 0.52), (1, 0.74), (-1, 0.74))], LAMPS[k])

    def floor_mark(self, who, s, a=1.0):
        """The circle and arrow lying on the floor, in perspective."""
        colour, z = self.scene.people[who]["color"], self.scene.seat(s) + 0.005
        x, y = s["at"]
        ring = lambda r: [(x + r * math.cos(i * math.pi / 16), y + r * math.sin(i * math.pi / 16), z) for i in range(32)]
        self.poly3(ring(0.30), shade(colour, 0.7), a)
        self.poly3(ring(0.25), shade(colour, 1.55), a)
        dx, dy = heading(s["facing"])
        at = lambda u, v: (x + dx * u + dy * v, y + dy * u - dx * v, z)
        if any(t["height"] > 0.15 and k != s["on"] and t["base"] < 0.1 and blocks(t, at(0, 0)[:2] + (z + 0.03,), at(0.9, 0)[:2] + (z + 0.03,)) for k, t in self.scene.things.items()):
            return      # it would come out on the other side
        self.poly3([at(0.28, -0.055), at(0.62, -0.055), at(0.62, 0.055), at(0.28, 0.055)], shade(colour, 0.7), a)
        self.poly3([at(0.60, -0.16), at(0.90, 0), at(0.60, 0.16)], shade(colour, 0.7), a)

    def spine(self, who, s):
        """Points along the middle of the light version's figure."""
        if head_turn(s) is not None:
            a, b = ends(self.scene, who, s)
        else:
            a, b = (s["at"] + (self.scene.level(who, s, 1.0) - 0.115,), s["at"] + (self.scene.seat(s) + s["lift"] + 0.13,))
        return [tuple(p + (q - p) * i / 8 for p, q in zip(a, b)) for i in range(9)]

    def pawn(self, who, s):
        """The light version of a person: a plain upright marker, or a bar if lying down."""
        person, z = self.scene.people[who], self.scene.seat(s) + s["lift"]
        colour, h = person["color"], person["height"]
        if head_turn(s) is not None:
            a, b = ends(self.scene, who, s)
            face = {"lie_back": (0.0, 0.0, 1.0), "lie_front": (0.0, 0.0, -1.0)}.get(s["pose"], heading(s["facing"]) + (0.0,))
            self.line3(b, a, 0.26, shade(colour, 0.85), caps=True)
            self.head(a, 0.13, face, colour)
            return
        top = self.scene.level(who, s, 1.0)
        self.line3(s["at"] + (z + 0.13,), s["at"] + (max(z + 0.14, top - 0.36),), 0.26, colour, caps=True)
        head, d, aim = s["at"] + (top - 0.115,), heading(s["facing"]) + (0.0,), s["targets"].get("head")
        if aim and math.dist(aim, head) > 0.05:
            d = tuple((a - b) / math.dist(aim, head) for a, b in zip(aim, head))
        nose = lambda: self.line3(tuple(h_ + c * 0.13 for h_, c in zip(head, d)), tuple(h_ + c * 0.44 for h_, c in zip(head, d)), 0.06, shade(colour, 0.55), arrow=True)
        if abs(self.cam.turn(d)[2]) < 0.94:     # straight at the camera, the eyes say it better
            nose()
        self.head(head, 0.115, d, colour)

    def draw(self, states, person=None):
        """person gives the strokes of one figure from far to near, each as (is it in front of what they are on, how to paint it, its points)."""
        boxes = {(k, i): b for k, t in self.scene.shown(self.cam).items() for i, b in enumerate(pieces(t))}
        for who, s in states.items():
            mark, over = head_turn(s) is None, not s["on"] or self.cam.up > self.scene.seat(s)      # a camera lower than a stage does not see its top
            if mark and not s["on"]:
                self.floor_mark(who, s)
            strokes = person(who, s) if person else [(over, functools.partial(self.pawn, who, s), self.spine(who, s))]
            for part, name in ((False, "behind"), (True, "front")):
                mine = [k for k in strokes if k[0] == part]
                if mine:
                    pts, thick = [p for k in mine for p in k[2]], 0.05 if person else 0.12
                    boxes[who, name] = dict(box_round(pts, s["facing"], thick), pts=pts, thick=thick, paint=[k[1] for k in mine], rides=s["on"] and (s["on"], 0))
                    if part and mark and s["on"] and over:
                        boxes[who, name]["paint"].insert(0, functools.partial(self.floor_mark, who, s))
        for key in paint_order(self.cam, boxes):
            for paint in boxes[key].get("paint") or [functools.partial(self.thing, boxes[key])]:
                paint()
        return self.cv


def draw_view(scene, cam, states):
    view, pose = View(scene, cam), extra("floormarks_pose")
    return view.draw(states, (lambda who, s: pose.figure(view, who, s)) if pose else None)


# ---------------------------------------------------------------- commands

STARTER = {
    "floormarks": 1,
    "place": {"name": "Living room", "width": 6, "depth": 5, "walls": 2.6},
    "frame": "16:9",
    "things": {
        "window": {"at": [3, 4.95], "size": [1.8, 0.1], "base": 0.9, "height": 1.2, "color": "#7fb3d5"},
        "door": {"at": [5.95, 1.5], "size": [0.1, 0.9], "height": 2.0, "color": "#a9744f"},
        "sofa": {"at": [0.7, 2.6], "size": [2.0, 0.9], "height": 0.85, "seat": 0.45, "turn": 90, "color": "#8d99ae"}},
    "people": {
        "mara": {"name": "Mara", "look": "red coat, short dark hair", "color": "#d1495b", "height": 1.68},
        "tom": {"name": "Tom", "look": "grey suit, glasses", "color": "#2e86ab", "height": 1.82}},
    "clips": [
        {"id": "1", "seconds": 6, "camera": {"at": [3, -2.2], "up": 1.5, "aim": [3, 2.6], "lens": 28},
         "start": {"mara": {"at": [4.9, 1.5], "facing": "window"}, "tom": {"at": [0.8, 2.6], "facing": "east", "pose": "sit"}},
         "action": "Mara walks in from the door to the window and looks out. Tom stays on the sofa.",
         "end": {"mara": {"at": [3, 4.2], "facing": "window"}}},
        {"id": "2", "seconds": 5, "camera": {"at": [4.6, 0.4], "up": 1.5, "aim": [2.4, 3.4], "lens": 35},
         "action": "Mara turns round to face Tom.",
         "end": {"mara": {"facing": "tom"}}}],
}


def load(path):
    try:
        with open(path, encoding="utf-8-sig") as f:     # some Windows editors put a mark at the start
            data = json.load(f)
    except FileNotFoundError:
        raise Problem("%s does not exist. Make a starter file with: floormarks.py new %s" % (path, path))
    except (ValueError, OSError) as e:
        raise Problem("%s cannot be read as JSON: %s" % (path, e))
    return data, Scene(with_cards(data, os.path.dirname(os.path.abspath(path))))


CARD = {"name", "look", "color", "height", "build", "pictures", "keep", "voice"}


def with_cards(data, folder):
    """The scene with every character card filled in. The scene file itself keeps only the name of the card."""
    people = data.get("people") if isinstance(data, dict) else None
    if not isinstance(people, dict):
        return data
    out = {}
    for who, raw in people.items():
        if isinstance(raw, dict) and not who.startswith("_"):
            where, card, home = "people.%s" % who, raw.get("card"), folder
            raw = {k: v for k, v in raw.items() if k != "card"}
            raw["pictures"] = local(raw.get("pictures"), folder, where)
            if card is not None:
                need(isinstance(card, str), "%s.card must be the name of a file" % where)
                path = os.path.join(folder, card)
                try:
                    with open(path, encoding="utf-8-sig") as f:
                        kept = json.load(f)
                except (ValueError, OSError) as e:
                    raise Problem("%s.card: %s cannot be read as JSON: %s" % (where, card, e))
                known(kept, CARD | {"format"}, "the character card %s" % card)
                need(kept.get("format", "floormarks.character/1") == "floormarks.character/1", "%s has a format this version does not know" % card)
                kept["pictures"] = local(kept.get("pictures"), os.path.dirname(path), "the character card %s" % card)
                raw = dict({k: v for k, v in kept.items() if k != "format"}, **{k: v for k, v in raw.items() if k != "pictures" or v})
            if not raw["pictures"]:
                del raw["pictures"]
        out[who] = raw
    return dict(data, people=out)


def local(pictures, folder, where):
    """Pictures are named from the file they stand in. Web addresses stay as they are."""
    need(pictures is None or (isinstance(pictures, list) and all(isinstance(k, str) and k.strip() for k in pictures)), "%s.pictures must be a list of files or web addresses" % where)
    out = []
    for k in pictures or []:
        if not re.match(r"^https?://", k):
            k = os.path.normpath(os.path.join(folder, k))
            need(os.path.isfile(k), "%s.pictures: %s does not exist" % (where, k))
        out.append(k)
    return out


def write_scene(path, data):
    """Short lists stay on one line, so people can read and edit the file."""
    text = json.dumps(data, indent=2, ensure_ascii=False)
    text = re.sub(r"\[\s+(-?[\d.eE+-]+(?:,\s+-?[\d.eE+-]+)*)\s+\]", lambda m: "[" + re.sub(r"\s+", " ", m.group(1)) + "]", text)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write(text + "\n")
    os.replace(path + ".tmp", path)


def glance(scene, cam, states, things=()):
    """Everyone's place in the picture on one line, and the place of these things."""
    out = []
    for who, st in states.items():
        v, name = look(scene, cam, who, st, states), scene.people[who]["name"]
        part = v.glimpse()
        if not part:
            out.append("%s %s" % (name, "not in the picture" if v.inside < SLIVER else v.cover()))
        elif v.mostly_out:
            out.append("%s mostly out of the picture, only the %s showing" % (name, part))
        else:
            words = v.words()
            out.append(", ".join(["%s %d%%" % (name, round(100 * v.x)), turned_words(scene, cam, who, st)] + ([] if words.startswith("whole") else [words])))
    for t in [scene.things[k] for k in things if k in scene.things]:
        p = cam.frame(middle_of(t))
        out.append("%s %s%s" % (t["label"], "%d%%" % round(100 * p[0]) if in_frame(p) else "at the edge" if shows(cam, t) else "not in the picture",
                                ", front %s" % toward_words(cam.view_angle(middle_of(t), t["turn"]), cam.above(middle_of(t))) if t["form"] == "car" and shows(cam, t) else ""))
    return "; ".join(out) or "nobody"


def report(scene):
    print("Who is where, from 0% (left edge of the picture) to 100% (right edge):")
    for c in scene.clips:
        first, last = glance(c.first, c.cam_start, c.start, told(c)), glance(c.last, c.cam_end, c.end, told(c))
        print("  clip %s starts with %s.%s" % (c.id, first, "" if last == first else "\n  %s ends with   %s." % (" " * len("clip " + c.id), last)))
    found = scene.check()
    for level, clip, text in found:
        print("%s  clip %s: %s" % (level, clip, text))
    jumps = sum(1 for f in found if f[0] == "JUMP")
    if jumps:
        print("\n%d jump%s to fix. If one is meant, add \"jump\": \"the reason\" to that clip." % (jumps, "" if jumps == 1 else "s"))
    elif len(scene.clips) > 1:
        print("No jumps: every clip starts where the one before it ends.")
    else:
        print("One clip, nothing to join yet.")
    return jumps


def cmd_new(a):
    need(not os.path.exists(a.scene), "%s already exists; it was not touched" % a.scene)
    write_scene(a.scene, STARTER)
    print("Made %s" % a.scene)
    return 0


def cmd_check(a):
    return 1 if report(load(a.scene)[1]) else 0


def cmd_pack(a):
    scene = load(a.scene)[1]
    jumps = report(scene)
    if jumps and not a.force:
        print("Nothing was written. Fix the jumps first, or use --force.")
        return 1
    picked = [scene.clips.index(scene.clip(a.clip))] if a.clip else range(len(scene.clips))
    body = extra("floormarks_body")
    if body:
        body.prepare(scene, a)
    os.makedirs(a.out, exist_ok=True)
    for text in side_by_side(pack_clip, [(a, i) for i in picked]):
        print(text)
    old = sorted(set(k[5:] for k in os.listdir(a.out) if k.startswith("clip_") and os.path.isfile(os.path.join(a.out, k, "numbers.json"))) - {c.id for c in scene.clips})
    if old:
        print("Still there from an earlier pack, and not in this scene any more: %s." % ", ".join("clip_" + k for k in old))
    return 0


OWN = re.compile(r"^(map|motion|(start|end)(_depth|_pose|_mask)?)\.png$|^(start|end)\.glb$|^(motion|guide)\.mp4$|^prompt(_short)?\.txt$|^(numbers|clip)\.json$")


def tidy(folder):
    """Take away what an earlier pack wrote here, so that old and new never get mixed. Other files are not touched."""
    for name in [k for k in os.listdir(folder) if OWN.match(k)]:
        os.remove(os.path.join(folder, name))
    for frames in [f for f in (os.path.join(folder, k) for k in ("motion", "guide")) if os.path.isdir(f)]:
        for name in [k for k in os.listdir(frames) if re.match(r"^frame_\d+\.png$", k)]:
            os.remove(os.path.join(frames, name))
        if not os.listdir(frames):
            os.rmdir(frames)


def side_by_side(work, jobs):
    """Use several processors where the computer allows it."""
    count = min(4, os.cpu_count() or 1, len(jobs))
    if count > 1:
        try:
            with concurrent.futures.ProcessPoolExecutor(count) as pool:
                return list(pool.map(work, jobs))
        except (OSError, ImportError, NotImplementedError, concurrent.futures.BrokenExecutor):
            pass        # some sandboxes allow one process only
    return [work(j) for j in jobs]


def pack_clip(job):
    a, i = job
    scene, body = load(a.scene)[1], extra("floormarks_body")
    scene.exact = bool(getattr(a, "motion", None))
    c, folder = scene.clips[i], os.path.join(a.out, "clip_" + scene.clips[i].id)
    os.makedirs(folder, exist_ok=True)
    tidy(folder)
    draw_map(scene, c).save(os.path.join(folder, "map.png"))
    for word, stage, cam, st in (("start", c.first, c.cam_start, c.start), ("end", c.last, c.cam_end, c.end)):
        if body:
            body.still(stage, cam, st, os.path.join(folder, word), a)
        else:
            draw_view(stage, cam, st).save(os.path.join(folder, word + ".png"))
    if body:
        body.extras(scene, c, folder, a)
    for name, text in (("prompt.txt", prompt(scene, i)), ("prompt_short.txt", short(scene, i))):
        with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
            f.write(text)
    with open(os.path.join(folder, "numbers.json"), "w", encoding="utf-8") as f:
        json.dump(numbers(scene, i), f, indent=1, ensure_ascii=False)
    extra("floormarks_io").write_clip(scene, i, folder)
    note = "clip %s: %s" % (c.id, folder)
    if i and scene.clips[i - 1].cam_end.same_as(c.cam_start) and not c.jump:
        note += "\n        same camera as the end of clip %s: use the real last frame of that clip as the first frame here." % scene.clips[i - 1].id
    return note


def find_spot(scene, cam, who, st, facing, x, feet=None, head=None, more=0.0):
    """Where on the map somebody is whose hips are x across the picture, with their lowest point at feet or the top of the head at head.
    With neither, they stay as far from the camera as they were. facing gives the direction for a spot, because it depends a little on where they are.
    more is for trying out what a slightly different height would mean."""
    h, lying = scene.people[who]["height"], head_turn(st) is not None
    thick = 0.0 if not lying else 0.15 * h if st["pose"] in ("lie_left", "lie_right") else 0.075 * h       # for a lying person the hips are measured, not the floor
    base = lambda at: scene.level(who, dict(st, at=at), 0.0) + thick + more
    at, reach = st["at"], ((0.0, 0.0),) if lying or st["pose"] not in TOUCH else TOUCH[st["pose"]]
    if feet is not None:
        at = cam.floor_point(x, feet, base(at or (0.0, 0.0)))
    elif head is not None:
        at = cam.floor_point(x, head, scene.level(who, dict(st, at=at or (0.0, 0.0)), 1.0) + more)
    far = math.dist(cam.at, at)
    for _ in range(30):
        now = dict(st, at=at, facing=facing(at))
        hips = cam.frame(scene.middle(who, now))
        need(hips, "that puts the person behind the camera; check --x and --feet")
        if feet is None and head is None:
            way = cam.ray(x, hips[1])
            n = math.hypot(way[0], way[1])
            new = (cam.at[0] + way[0] / n * far, cam.at[1] + way[1] / n * far)
        else:
            way, top = heading(now["facing"]), crown(scene, who, now)
            marks = [(top[0], top[1], top[2] + more)] if feet is None else [(at[0] + (way[0] * k + way[1] * m) * h, at[1] + (way[1] * k - way[0] * m) * h, base(at)) for k, n in reach for m in (n, -n)]
            shown = [(cam.frame(p), p) for p in marks]
            need(all(f for f, _ in shown), "that puts the person partly behind the camera; check --x and --feet")
            f, p = max(shown, key=lambda k: k[0][1])       # the lowest in the picture is what was measured
            q = cam.floor_point(x + f[0] - hips[0], head if feet is None else feet, p[2])
            new = (at[0] + q[0] - p[0], at[1] + q[1] - p[1])
        if math.dist(new, at) < 0.002:
            break
        at = new
    return at


def read_off(scene, cam, who, st, facing, a, name):
    """The spot that --x with --feet or --head gives. Nobody reads a picture perfectly, so it also tries 1% off and a few centimetres of height.
    Where that moves the spot a lot, as from a camera at eye level, the distance in the plan is worth more."""
    kept = lambda now: find_spot(scene, cam, who, now, facing, a.x)
    if a.feet is None and a.head is None:
        need(not cam.above(scene.middle(who, st)), "in a shot from above, give --feet as well")
        return carried_by(scene, cam, who, st, kept)
    key, value, off = ("feet", a.feet, 0.04 if head_turn(st) is not None else 0.02) if a.head is None else ("head", a.head, 0.05)
    spot = lambda now, k=0.0, more=0.0: find_spot(scene, cam, who, now, facing, a.x, more=more, **{key: value + k})
    at, wide = None, 99.0
    try:
        at = carried_by(scene, cam, who, st, spot)
        now = dict(st, on=scene.support(dict(st, at=at)))
        wide = max(math.dist(spot(now), spot(now, *k)) for k in ((-0.01,), (0.01,), (0.0, -off), (0.0, off)))
    except Problem:
        if at is None and key == "feet" and cam.up > scene.level(who, dict(st, at=st["at"] or cam.at), 0.0) + 0.3:
            spot(st, 0.02)      # stops here if the number is wrong, and not just a little too high up
    if not st["at"]:
        need(at and wide < 3, "from this camera, --%s cannot tell how far away %s is. Write the place into the scene file by hand" % (key, name))
        return at
    off_plan = abs(math.dist(cam.at, at) - math.dist(cam.at, st["at"])) if at else 0.0
    if at and (wide < 0.4 or (wide < 1.5 and off_plan > wide)):
        return at
    print("From this camera a small slip in --%s is %s, so %s was kept as far from the camera as planned.%s"
          % (key, "%.1f m on the floor" % wide if wide < 50 else "many metres on the floor", name, "" if key == "feet" else " If the feet can be seen, give --feet."))
    return carried_by(scene, cam, who, st, kept)


def carried_by(scene, cam, who, st, spot):
    """Find the spot again for each thing that may carry somebody. What the plan says comes first, as long as it fits.
    Otherwise it is a bed or a seat that is really there, or the floor, if the camera can see the floor there: whichever is nearer to the plan."""
    def on(key):
        now = dict(st, on=key)
        return now, spot(now)
    if st["on"]:
        now, at = on(st["on"])
        if gap_to(scene.things[st["on"]], at) < 0.5:
            return settle(scene.things[st["on"]], at)
    fault, floor, near = None, None, []
    try:
        floor = on(None)[1]
    except Problem as e:        # from a camera lower than a bed, somebody on it is above the horizon
        fault = e
    if not resting(st) or st["ground"] == "":
        if fault:
            raise fault
        return floor
    for key, t in scene.things.items():
        if t["solid"] and 0.2 <= t["base"] + t["seat"] <= 1.4 and key != st["on"]:
            try:
                at = on(key)[1]
            except Problem:
                continue
            gap = gap_to(t, at)
            if gap < (0.35 if st["pose"] == "sit" else 0.05):
                near.append((round(gap, 2), -t["base"] - t["seat"], settle(t, at) if gap else at))
    if fault and not near:
        raise fault
    best = min(near)[2] if near else floor
    if floor and near and st["at"] and st["pose"] != "sit" and math.dist(floor, st["at"]) < math.dist(best, st["at"]):
        top = floor + (scene.level(who, dict(st, at=floor, on=None), 1.0),)
        if not any(blocks(b, cam.pos, top) for t in scene.shown(cam).values() for b in pieces(t)):
            return floor
    return best


def spotted(scene, c, a):
    """What the last frame shows, as a change to the plan."""
    cam, plan, name, height = c.cam_end, c.leaves.get(a.who) or c.end.get(a.who), scene.people[a.who]["name"], scene.people[a.who]["height"]
    need(plan or (a.x is not None and a.feet is not None and a.facing), "%s is not in the plan at the end of this clip, so give --x, --feet and --facing" % a.who)
    st, change = dict(plan or {"at": None, "facing": 0.0, "pose": "stand", "arrows": {}, "ground": None, "on": None, "lift": 0.0, "targets": {}}), {}
    if a.pose:
        need(a.pose in POSES, "--pose must be one of: %s" % ", ".join(POSES))
        if a.pose != st["pose"]:
            if any(not isinstance(v, str) for v in st["arrows"].values()) and not a.arrow:
                print("The pose is new, so the planned arrows of %s are dropped. Use --arrow for an arm or leg that matters." % name)
            if st["lift"]:
                change["lift"] = 0.0
            st.update(lift=0.0, arrows={}, targets={}, pose=a.pose)
        change["pose"] = a.pose
    if a.on:
        need(a.on == "floor" or a.on in scene.things, "--on must be floor or one of: %s" % ", ".join(scene.things))
        st["ground"] = "" if a.on == "floor" else a.on
        change["on"] = st["ground"] or None
    st["on"] = st["ground"] if a.on else scene.support(st) if st["at"] else None
    angle = VIEW_ANGLES.get(a.facing)
    if a.facing and angle is None:
        try:
            angle = number(float(a.facing), "--facing")
        except ValueError:
            raise Problem("--facing must be degrees or one of: %s" % ", ".join(VIEW_ANGLES))
    facing = lambda at: st["facing"] if angle is None else (cam.facing_from_view(at + (scene.level(a.who, dict(st, at=at), 0.55),), angle) - (head_turn(st) or 0.0)) % 360.0
    at = st["at"]
    if a.x is not None or a.feet is not None or a.head is not None:
        need(a.x is not None and (a.feet is None or a.head is None), "give --x, with --feet if the feet can be seen, or else with --head")
        need(a.feet is None or a.feet < 0.985, "--feet %g is the lower edge of the picture, so the feet are probably cut off there. Give --head instead, or --x alone" % (a.feet or 0))
        need(a.head is None or a.head > 0.015, "--head %g is the upper edge of the picture, so the head is probably cut off there. Give --x alone" % (a.head or 0))
        at = read_off(scene, cam, a.who, st, facing, a, name)
        change["at"] = [round(v, 2) for v in at]
    if angle is not None:
        change["facing"] = round(facing(tuple(at)), 1)
    for text in a.arrow or []:
        key, _, v = text.partition("=")
        need(key in ARROWS and v, "--arrow must look like left_arm=0,0,1 or left_arm=door or left_arm=normal. Arrows: %s" % ", ".join(ARROWS))
        try:
            change.setdefault("arrows", {})[key] = None if v == "normal" else [float(k) for k in v.split(",")] if "," in v else v
        except ValueError:
            raise Problem("--arrow %s: give three numbers, right,forward,up" % text)
    need(change, "say what the last frame shows: --x with --feet or --head, --facing, --pose, --arrow, --on, or --gone")
    return change


def cmd_seen(a):
    data, scene = load(a.scene)
    c = scene.clip(a.clip)
    need(a.who in scene.people, "there is no person called %r" % a.who)
    name, raw = scene.people[a.who]["name"], data["clips"][scene.clips.index(c)]
    seen = dict(raw.get("seen") or {})
    if a.clear:
        need(a.who in seen, "nothing was recorded for %s at the end of clip %s" % (name, c.id))
        del seen[a.who]
    elif a.gone:
        seen[a.who] = None
    else:
        new, old = spotted(c.last, c, a), dict(seen.get(a.who) or {})        # a second look at the same frame adds to the first
        if new.get("pose", c.leaves.get(a.who, {}).get("pose")) != c.leaves.get(a.who, {}).get("pose"):
            old = {k: v for k, v in old.items() if k not in ("arrows", "look", "lift")}
        if "facing" in new:
            old.pop("head_to", None)
        arrows = dict(old.get("arrows") or {}, **new.get("arrows", {}))
        seen[a.who] = dict(old, **new)
        if arrows:
            seen[a.who]["arrows"] = arrows
    raw["seen"] = seen
    if not seen:
        del raw["seen"]
    try:
        fresh = Scene(with_cards(data, os.path.dirname(os.path.abspath(a.scene))))
    except Problem as e:
        raise Problem("nothing was recorded, because the scene would not work with it: %s. Change that part of the scene file first" % e)
    write_scene(a.scene, data)
    now, was = fresh.clip(a.clip).leaves.get(a.who), c.end.get(a.who)
    if a.clear:
        print("%s: what was recorded at the end of clip %s is gone, so the plan counts again." % (name, c.id))
    elif now and was:
        print("%s ended clip %s %.1f m from the plan, turned %d degrees from the plan%s." %
              (name, c.id, math.dist(now["at"], was["at"]), round(turned(now, was)),
               "" if now["pose"] == was["pose"] else ", and %s instead of %s" % (POSES[now["pose"]], POSES[was["pose"]])))
    else:
        print("%s: recorded as %s at the end of clip %s." % (name, "present" if now else "gone", c.id))
    if now and not a.on and a.x is not None and now["on"] != (was or {}).get("on"):
        print("%s is taken to be on the %s. If that is wrong, add %s." % (name, *((scene.things[now["on"]]["label"], "--on floor") if now["on"] else ("floor", "--on and the name of the thing"))))
    if now and was and math.dist(now["at"], was["at"]) > 1 and a.feet is not None:
        print("That is far. Measure --feet again if they cannot really have moved so much: far from the camera, a little down the picture is a long way on the floor.")
    print("Later clips now start from what was seen. Run pack again before making the next clip, or remake clip %s to match the plan." % c.id)
    return 0


def cmd_join(a):
    tool = shutil.which("ffmpeg")
    need(tool, "join needs ffmpeg, which is not installed. Save the last frame of one clip and the first of the next by hand instead.")
    for p in (a.first, a.second):
        need(os.path.isfile(p), "%s does not exist" % p)
    still = lambda p: p.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))
    with tempfile.TemporaryDirectory() as tmp:      # plain names in a folder of our own: ffmpeg gives % in a name a meaning
        def frame(source, name, *how):
            source = os.path.abspath(source)
            if still(source):
                source, how = shutil.copyfile(source, os.path.join(tmp, name + "_in" + os.path.splitext(source)[1].lower())), ()
            before, after = [k for k in how if k != "last"], ["-update", "1"] if "last" in how else ["-frames:v", "1"]
            done = subprocess.run([tool, "-v", "error", "-y"] + before + ["-i", source] + after + [name + ".png"], cwd=tmp, capture_output=True, encoding="utf-8", errors="replace")
            return "" if done.returncode == 0 and os.path.isfile(os.path.join(tmp, name + ".png")) else done.stderr.strip()[-300:] or "it found no picture in %s" % source
        fault = frame(a.first, "last", "-sseof", "-1", "last") and frame(a.first, "last", "last")       # the sound can go on after the picture, so then read it all
        fault = fault or frame(a.second, "first")
        need(not fault, "ffmpeg failed: %s" % fault)
        end = os.path.splitext(a.out)[1] or ".png"
        done = subprocess.run([tool, "-v", "error", "-y", "-i", "last.png", "-i", "first.png", "-filter_complex",
                               "[0]scale=-2:540[a];[1]scale=-2:540[b];[a]pad=iw+12:ih:0:0:white[c];[c][b]hstack", "-frames:v", "1", "join" + end], cwd=tmp, capture_output=True, encoding="utf-8", errors="replace")
        need(done.returncode == 0, "ffmpeg failed: %s" % done.stderr.strip()[-300:])
        shutil.copyfile(os.path.join(tmp, "join" + end), a.out)
    print("%s: left is %s%s, right is %s%s" % (a.out, "" if still(a.first) else "the last frame of ", a.first, "" if still(a.second) else "the first frame of ", a.second))
    return 0


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="floormarks.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=VERSION)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("new", help="make a starter scene file")
    p.add_argument("scene")
    p.set_defaults(run=cmd_new)
    p = sub.add_parser("check", help="list every jump between clips")
    p.add_argument("scene")
    p.set_defaults(run=cmd_check)
    p = sub.add_parser("pack", help="write pictures, wording and numbers for each clip")
    p.add_argument("scene")
    p.add_argument("--out", default="floormarks_out")
    p.add_argument("--clip", help="only this clip")
    p.add_argument("--force", action="store_true", help="write even if there are jumps")
    body = extra("floormarks_body")
    if body:
        body.options(p)
    p.set_defaults(run=cmd_pack)
    p = sub.add_parser("seen", help="record what the last frame of a finished clip really shows")
    p.add_argument("scene")
    p.add_argument("--clip", required=True)
    p.add_argument("--who", required=True)
    p.add_argument("--x", type=float, help="how far across the picture the hips are, 0 left to 1 right. Alone, it keeps the distance from the camera")
    p.add_argument("--feet", type=float, help="how far down the picture the body touches the floor lowest: shoes or knees, 0 top to 1 bottom. For someone lying down, the hips")
    p.add_argument("--head", type=float, help="how far down the top of the head is, if the feet are out of frame")
    p.add_argument("--facing", help="as seen in the picture: %s. For someone lying down, where the head points. In a shot from above, camera is the bottom of the picture and away the top" % ", ".join(VIEW_ANGLES))
    p.add_argument("--pose", help="only if it differs from the plan")
    p.add_argument("--on", metavar="THING", help="only if they are now on another thing, or on the floor")
    p.add_argument("--arrow", action="append", metavar="NAME=VALUE", help="an arm, leg or other arrow that differs, from the person's own side: left_arm=0,0,1 is straight up, "
                   "left_arm=door points at the door, left_arm=normal clears it. Can be given more than once")
    p.add_argument("--gone", action="store_true", help="the person is not there any more")
    p.add_argument("--clear", action="store_true", help="forget what was recorded, for example after making the clip again")
    p.set_defaults(run=cmd_seen)
    p = sub.add_parser("join", help="last frame of one clip beside the first frame of the next, or beside a plan picture")
    p.add_argument("first")
    p.add_argument("second")
    p.add_argument("--out", default="join.png")
    p.set_defaults(run=cmd_join)
    extra("floormarks_io").options(sub)
    a = ap.parse_args(argv)
    try:
        return a.run(a)
    except (Problem, OSError) as e:
        print("STOP  %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
