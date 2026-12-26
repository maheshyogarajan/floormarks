"""The standard input and output of Floormarks, for other programs.

  scene.json      in      schemas/scene.schema.json      the plan
  clip.json       out     schemas/clip.schema.json       everything a video tool needs for one clip, and what it must show
  attempt.json    back    schemas/attempt.schema.json    how a finished clip was made and what it really shows

record scores an attempt and says what to correct in the next one. attempts.jsonl keeps every attempt, so that
compare can show which tool and which settings worked best.
"""
import datetime
import json
import math
import os
import re

import floormarks as fm

CLIP, ATTEMPT = "floormarks.clip/1", "floormarks.attempt/1"
SCHEMAS = os.path.join(os.path.dirname(fm.HERE), "schemas")
LOG = "attempts.jsonl"
# How far off still counts as right, and how far off scores nothing.
PLACE, FACING = (0.10, 0.30), (45.0, 120.0)
NEAR = [{"stand", "walk", "run"}, {"kneel", "crouch", "bend"}, {"sit", "sit_floor"}]
FILES = {"map.png": "map", "motion.png": "motion", "motion.mp4": "motion_video", "guide.mp4": "guide_video"}
FILES.update({"%s%s.png" % (w, k): w + k for w in ("start", "end") for k in ("", "_depth", "_pose", "_mask")})


# ---------------------------------------------------------------- the schemas

def schema(name):
    with open(os.path.join(SCHEMAS, name + ".schema.json"), encoding="utf-8") as f:
        return json.load(f)


KINDS = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


def is_kind(value, kind):
    if kind in ("number", "integer"):
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and (kind == "number" or value == int(value))
    return isinstance(value, KINDS[kind])


def faults(value, rule, root=None, where=""):
    """What in this value breaks the schema. It knows the parts of JSON Schema that our own schemas use."""
    root, spot, out = root or rule, where or "the input", []
    if "$ref" in rule:
        return faults(value, root["$defs"][rule["$ref"].rsplit("/", 1)[1]], root, where)
    if "anyOf" in rule:
        tries = [faults(value, r, root, where) for r in rule["anyOf"]]
        deep = [t for t in tries if t and not any(k.startswith(spot + " must be ") for k in t)]        # the right kind of value, with a mistake inside: that says more
        return [] if not all(tries) else min(deep, key=len) if deep else ["%s does not fit any allowed form" % spot] if len(tries) > 2 else min(tries, key=len)
    kinds = rule.get("type", [])
    kinds = [kinds] if isinstance(kinds, str) else kinds
    if kinds and not any(is_kind(value, k) for k in kinds):
        return ["%s must be %s" % (spot, " or ".join(kinds))]
    if "const" in rule and value != rule["const"]:
        out.append("%s must be %s" % (spot, json.dumps(rule["const"])))
    if "enum" in rule and value not in rule["enum"]:
        out.append("%s must be one of: %s" % (spot, ", ".join(map(str, rule["enum"]))))
    if isinstance(value, str) and "pattern" in rule and not re.search(rule["pattern"], value):
        out.append("%s has the wrong form" % spot)
    if is_kind(value, "number") and not rule.get("minimum", value) <= value <= rule.get("maximum", value):
        out.append("%s is outside the allowed range" % spot)
    if isinstance(value, list):
        if not rule.get("minItems", 0) <= len(value) <= rule.get("maxItems", len(value)):
            out.append("%s has the wrong number of entries" % spot)
        for i, v in enumerate(value):
            out += faults(v, rule.get("items", {}), root, "%s[%d]" % (where, i))
    if isinstance(value, dict):
        out += ["%s needs %s" % (spot, k) for k in rule.get("required", []) if k not in value]
        for k, v in value.items():
            here, more = (where + "." + k).lstrip("."), rule.get("additionalProperties", True)
            if k in rule.get("properties", {}):
                out += faults(v, rule["properties"][k], root, here)
            elif any(re.search(p, k) for p in rule.get("patternProperties", {})):
                continue
            elif more is False:
                out.append("%s is not known. Use: %s" % (here, ", ".join(rule.get("properties", {})) or "nothing"))
            elif isinstance(more, dict):
                out += faults(v, more, root, here)
    return out


def fits_schema(value, name, what):
    wrong = faults(value, schema(name))
    fm.need(not wrong, "%s: %s" % (what, "; ".join(wrong[:5])))
    return value


# ---------------------------------------------------------------- out: clip.json

def edition():
    return "full" if fm.extra("floormarks_body") else "mid" if fm.extra("floormarks_pose") else "light"


def word_for(angle):
    return min(fm.VIEW_ANGLES, key=lambda k: abs(fm.wrap(fm.VIEW_ANGLES[k] - angle)))


def expected(scene, cam, states, things=()):
    """What the picture must show. Whoever is out of the picture is left out, and so is a car that is."""
    rows = {}
    for key in things:
        t = scene.things.get(key)
        mid = cam.frame(fm.middle_of(t)) if t else None
        if fm.in_frame(mid):
            floor = cam.frame(t["at"] + (t["base"],))
            rows[key] = {"x": round(mid[0], 3), "feet": round(floor[1], 3) if floor else None}
            if t["form"] == "car":
                angle = fm.wrap(cam.view_angle(fm.middle_of(t), t["turn"]))
                rows[key].update(facing=round(angle, 1), facing_word=word_for(angle))
    for who, st in states.items():
        sight = fm.look(scene, cam, who, st, states)
        spot = scene.middle(who, st)
        hips = cam.frame(spot)
        if not hips or sight.seen < fm.SLIVER:
            continue
        floor, top = cam.frame(st["at"] + (scene.level(who, st, 0.0),)), cam.frame(fm.crown(scene, who, st))
        angle = fm.wrap(cam.view_angle(spot, (st["facing"] + (fm.head_turn(st) or 0.0)) % 360.0))
        rows[who] = {"x": round(hips[0], 3), "feet": round(floor[1], 3) if floor else None, "head": round(top[1], 3) if top else None,
                     "facing": round(angle, 1), "facing_word": word_for(angle), "pose": st["pose"], "visible": round(sight.seen, 2)}
    return rows


def character(p, folder):
    """What a character card adds. Files are named from the folder of the clip."""
    def near(k):
        if re.match(r"^https?://", k):
            return k
        try:
            return os.path.relpath(k, folder).replace(os.sep, "/")
        except ValueError:          # another drive on Windows
            return k
    out = {"pictures": [near(k) for k in p["pictures"]]} if p["pictures"] else {}
    return dict(out, **{k: p[k] for k in ("keep", "voice") if p[k]})


def path_of(scene, c, cam):
    """The way of the camera, twice a second."""
    count = max(1, int(math.ceil(c.seconds * 2)))
    return [dict(t=round(c.seconds * n / count, 3), **cam(fm.blend(scene, c, c.seconds * n / count))) for n in range(count + 1)]


def thing_record(scene, c, key):
    """A car, or whatever moves or has changed: how it is at the start and at the end, and its way, four times a second."""
    d, at = scene.props[key], lambda stage: fm.thing_state(stage.things[key]) if key in stage.things else None
    full = lambda stage: dict(at(stage), color="#%02x%02x%02x" % stage.things[key]["color"]) if key in stage.things else None
    out = {"id": key, "label": d["label"], "form": d["form"], "start": full(c.first), "end": full(c.last)}
    if fm.goes(c, key):
        count = max(1, int(math.ceil(c.seconds * 4)))
        way = [(c.seconds * n / count, fm.scene_at(scene, c, c.seconds * n / count)) for n in range(count + 1)]
        out["path"] = [dict(t=round(t, 3), **at(stage)) for t, stage in way if key in stage.things]
    return out


def clip_record(scene, i, folder):
    """The whole of clip.json. The pictures must be in the folder already."""
    c, before, here, props = scene.clips[i], scene.clips[i - 1] if i else None, os.listdir(folder), fm.told(scene.clips[i])
    same = bool(before and before.cam_end.same_as(c.cam_start))
    cam = lambda k: {"at": [round(v, 3) for v in k.at], "up": round(k.up, 3), "aim": [round(v, 3) for v in k.aim], "lens": k.lens}
    return {"format": CLIP, "made_by": {"name": "floormarks", "version": fm.VERSION, "edition": edition()},
            "place": scene.name, "clip": c.id, "order": i + 1, "of": len(scene.clips), "seconds": c.seconds,
            "frame": {"ratio": scene.ratio, "width": scene.size[0], "height": scene.size[1]},
            "prompt": fm.prompt(scene, i), "prompt_short": fm.short(scene, i),
            "files": {key: name for name, key in FILES.items() if name in here},
            "join": {"previous": before.id if before else None, "same_camera": same, "meant_jump": c.jump or None,
                     "first_frame": "free" if not before or c.jump else "last_frame_of_previous" if same else "make_from_start_picture"},
            "people": [{"id": k, "name": p["name"], "look": p["look"], **character(p, folder), "color": "#%02x%02x%02x" % tuple(int(round(v)) for v in p["color"][:3])} for k, p in scene.people.items()],
            **({"things": [thing_record(scene, c, k) for k in props]} if props else {}),
            "camera": dict({"start": cam(c.cam_start), "end": cam(c.cam_end)}, **({"path": path_of(scene, c, cam)} if fm.steered(c) else {})),
            "expected": {"start": expected(c.first, c.cam_start, c.start, props), "end": expected(c.last, c.cam_end, c.end, props)}}


def write_clip(scene, i, folder):
    with open(os.path.join(folder, "clip.json"), "w", encoding="utf-8") as f:
        json.dump(clip_record(scene, i, folder), f, indent=1, ensure_ascii=False)


def read_json(path, what):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except FileNotFoundError:
        raise fm.Problem("%s does not exist. %s" % (path, what))
    except (ValueError, OSError) as e:
        raise fm.Problem("%s cannot be read as JSON: %s" % (path, e))


def read_clip(out, clip):
    fm.need(re.match(r"^[A-Za-z0-9_-]{1,40}$", str(clip)), "%r is not the id of a clip" % (clip,))
    return fits_schema(read_json(os.path.join(out, "clip_%s" % clip, "clip.json"), "Run pack first."), "clip", "clip.json")


# ---------------------------------------------------------------- back: attempts

def slope(off, limits):
    """1 when it is right, less the further off it is."""
    good, bad = limits
    return 1.0 if off <= good else max(0.0, 1.0 - (off - good) / (bad - good))


def pose_mark(seen, plan):
    return 1.0 if seen == plan else 0.5 if any(seen in k and plan in k for k in NEAR) else 0.0


def judge(clip, observed):
    """Compare what a finished clip shows with the plan: score, misses, and sentences for the next prompt."""
    names, marks, misses, fixes = {p["id"]: p["name"] for p in clip["people"]}, [], [], []
    names.update({t["id"]: "the " + t["label"] for t in clip.get("things", [])})
    for moment, frame in (("start", "opening frame"), ("end", "final frame")):
        for who, seen in (observed.get(moment) or {}).items():
            fm.need(who in names, "observed.%s: there is no person called %r in this scene, and nothing that moves" % (moment, who))
            plan = clip["expected"][moment].get(who)
            fm.need(plan, "observed.%s: the plan does not show %s in the %s, so there is nothing to compare" % (moment, names[who], frame))
            name, lying, body = names[who], plan.get("pose", "").startswith("lie_"), "pose" in plan
            fm.need(body or "pose" not in seen, "observed.%s.%s: only people have a pose" % (moment, who))
            fm.need("facing" in plan or "facing" not in seen, "observed.%s.%s: this has no front, so leave out facing" % (moment, who))

            def miss(what, text, fix):
                misses.append({"who": who, "moment": moment, "what": what, "text": text})
                fixes.append("In the %s, %s" % (frame, fix))
            if seen.get("missing"):
                marks.append(0.0)
                miss("missing", "%s cannot be seen in the %s" % (name, frame), "%s is in the picture, %d%% across from the left." % (name, round(100 * plan["x"])))
                continue
            now = []
            off = [abs(seen["x"] - plan["x"])] if "x" in seen else []
            off += [abs(seen["feet"] - plan["feet"])] if "feet" in seen and plan["feet"] is not None else []
            if off:
                now.append(slope(max(off), PLACE))
                if max(off) > PLACE[0]:
                    where = "%d%% across from the left%s" % (round(100 * plan["x"]), "" if plan["feet"] is None or "feet" not in seen else " and the floor under %s is %d%% down from the top" % ("the hips" if body else "it", round(100 * plan["feet"])))
                    miss("place", "%s is %d%% of the picture away from the planned place in the %s" % (name, round(100 * max(off)), frame), "%s is %s." % (name, where))
            if "facing" in seen:
                angle = fm.VIEW_ANGLES.get(seen["facing"], seen["facing"])
                turn = abs(fm.wrap(angle - plan["facing"]))
                now.append(slope(turn, FACING))
                if turn > FACING[0]:
                    part = "%s's head points" % name if lying else "%s faces" % name if body else "the front of %s points" % name
                    miss("facing", "%s %s instead of %s in the %s" % (part, spoken(word_for(angle)), spoken(plan["facing_word"]), frame), "%s %s." % (part, spoken(plan["facing_word"])))
            if "pose" in seen:
                now.append(pose_mark(seen["pose"], plan["pose"]))
                if now[-1] < 1:
                    miss("pose", "%s is %s instead of %s in the %s" % (name, fm.POSES[seen["pose"]], fm.POSES[plan["pose"]], frame), "%s is %s." % (name, fm.POSES[plan["pose"]]))
            fm.need(now, "observed.%s.%s: say what the picture shows: x, feet, facing or pose, or missing" % (moment, who))
            marks.append(sum(now) / len(now))
    fm.need(marks, "observed: nobody was described. Give at least one person in start or end")
    return {"score": round(100 * sum(marks) / len(marks), 1), "fits": not misses, "misses": misses, "corrections": fixes}


def spoken(word):
    if word in ("camera", "away"):
        return "toward the camera" if word == "camera" else "away from the camera"
    kind, side = word.rsplit("-", 1)
    return {"frame": "toward frame %s", "away": "half away, toward frame %s", "three-quarter": "half to the camera, toward frame %s"}[kind] % side


def record(out, attempt):
    """Score one attempt and keep it. Gives back the whole line that was kept."""
    fits_schema(attempt, "attempt", "attempt")
    kept = {k: v for k, v in attempt.items() if k not in ("score", "fits", "misses", "corrections", "at", "format")}
    kept = dict({"format": ATTEMPT, "at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}, **kept)
    kept.update(judge(read_clip(out, attempt["clip"]), attempt["observed"]))
    with open(os.path.join(out, LOG), "a", encoding="utf-8") as f:
        f.write(json.dumps(kept, ensure_ascii=False) + "\n")
    return kept


def attempts(out):
    path, rows = os.path.join(out, LOG), []
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                try:
                    rows += [json.loads(line)] if line.strip() else []
                except ValueError:
                    raise fm.Problem("%s, line %d cannot be read" % (path, n))
    return rows


def compare(out, clip=None):
    """Every way of making clips that was tried, the best first. Few tries prove little, so the number of tries is always shown."""
    ways = {}
    for r in attempts(out):
        if clip is None or r["clip"] == clip:
            key = json.dumps([r["tool"], r.get("model"), r.get("settings") or {}, sorted(r.get("inputs") or [])], sort_keys=True)
            ways.setdefault(key, []).append(r)
    rows = []
    for key, tries in ways.items():
        tool, model, settings, inputs = json.loads(key)
        cost = {}
        for r in tries:
            if r.get("cost"):
                cost[r["cost"]["unit"]] = round(cost.get(r["cost"]["unit"], 0) + r["cost"]["amount"], 4)
        often = {}
        for r in tries:
            for m in r["misses"]:
                often[m["what"]] = often.get(m["what"], 0) + 1
        rows.append({"tool": tool, "model": model, "settings": settings, "inputs": inputs, "tries": len(tries), "clips": sorted(set(r["clip"] for r in tries)),
                     "score": round(sum(r["score"] for r in tries) / len(tries), 1), "fits": sum(1 for r in tries if r["fits"]), "misses": often, "cost": cost})
    return sorted(rows, key=lambda r: (-r["score"], -r["tries"]))


# ---------------------------------------------------------------- commands

def options(sub):
    p = sub.add_parser("record", help="score a finished clip against the plan and keep the result")
    p.add_argument("out", help="the folder that pack made")
    p.add_argument("attempt", help="a JSON file, see schemas/attempt.schema.json")
    p.set_defaults(run=cmd_record)
    p = sub.add_parser("compare", help="which tool and settings worked best so far")
    p.add_argument("out")
    p.add_argument("--clip")
    p.set_defaults(run=cmd_compare)


def cmd_record(a):
    r = record(a.out, read_json(a.attempt, "Write what the finished clip shows into it first."))
    print("Clip %s: %g of 100%s" % (r["clip"], r["score"], ", everything fits the plan." if r["fits"] else "."))
    for m in r["misses"]:
        print("MISS  %s." % m["text"])
    if r["corrections"]:
        print("Add to the prompt of the next try:\n  " + "\n  ".join(r["corrections"]))
    return 0


def cmd_compare(a):
    rows = compare(a.out, a.clip)
    for r in rows:
        what = ", ".join([r["tool"]] + ([r["model"]] if r["model"] else []) + ["%s=%s" % k for k in sorted(r["settings"].items())])
        cost = ", ".join("%g %s" % (v, k) for k, v in sorted(r["cost"].items()))
        print("%5.1f  %d of %d fit  %s; given: %s%s" % (r["score"], r["fits"], r["tries"], what, ", ".join(r["inputs"]) or "not noted", "; cost " + cost if cost else ""))
    if not rows:
        print("No attempts are recorded yet.")
    elif min(r["tries"] for r in rows) < 5:
        print("With fewer than 5 tries each, a difference may be luck.")
    return 0
