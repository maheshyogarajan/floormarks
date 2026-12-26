#!/usr/bin/env python3
"""Floormarks as an MCP server, so that any assistant or video pipeline can use it.

  claude mcp add floormarks -- python3 /path/to/floormarks_mcp.py

It speaks MCP over standard input and output (2026-07-28, and the older versions with a handshake). It needs
Python 3.8 or newer and nothing else, and it never goes online. Files are written only where the caller says.
"""
import base64
import contextlib
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import floormarks as fm             # noqa: E402
import floormarks_io as fio         # noqa: E402

MODERN, OLD = "2026-07-28", ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"]
META = "io.modelcontextprotocol/"
ME = {"name": "floormarks", "title": "Floormarks (%s)" % fio.edition(), "version": fm.VERSION}
HELP = ("Keeps people in the same place, direction and pose from one AI video clip to the next. Order of work: scene_guide, write a scene file, check_scene, "
        "make_pack, view_clip and look at the pictures, make the clip with the video tool, then record_attempt with what the finished clip really shows. "
        "If the clip is kept although it differs, update_scene, so that the next clip starts from there. compare_attempts shows which tool and settings work best.")


# ---------------------------------------------------------------- the tools

def scene_guide(a):
    with open(os.path.join(os.path.dirname(fm.HERE), "references", "scene-file.md"), encoding="utf-8") as f:
        return {"guide": f.read(), "example": fm.STARTER, "edition": fio.edition()}


def check_scene(a):
    scene = fm.load(a["scene_path"])[1]
    found = [{"level": level.lower(), "clip": str(clip), "text": text} for level, clip, text in scene.check()]
    return {"ok": not any(k["level"] == "jump" for k in found), "findings": found,
            "clips": [{"clip": c.id, "starts_with": fm.glance(c.first, c.cam_start, c.start, fm.told(c)), "ends_with": fm.glance(c.last, c.cam_end, c.end, fm.told(c))} for c in scene.clips]}


def make_pack(a):
    args = ["pack", a["scene_path"], "--out", a["out_dir"]] + (["--clip", a["clip"]] if "clip" in a else []) + (["--force"] if a.get("allow_jumps") else [])
    if "motion_fps" in a:
        fm.need(fio.edition() == "full", "motion_fps needs the full version of Floormarks")
        args += ["--motion", str(a["motion_fps"])]
    if "guide_fps" in a:
        fm.need(fio.edition() == "full", "guide_fps needs the full version of Floormarks")
        args += ["--guide", str(a["guide_fps"])]
    said = command(args)
    scene = fm.load(a["scene_path"])[1]
    picked = [scene.clip(a["clip"])] if "clip" in a else scene.clips
    return {"out_dir": os.path.abspath(a["out_dir"]), "notes": said,
            "clips": [{"clip": c.id, "folder": os.path.abspath(os.path.join(a["out_dir"], "clip_" + c.id)), "record": fio.read_clip(a["out_dir"], c.id)} for c in picked]}


def view_clip(a):
    record, shots = fio.read_clip(a["out_dir"], a["clip"]), []
    for key in a.get("pictures") or ["start", "end"]:
        fm.need(key in record["files"], "this clip has no picture called %r. There are: %s" % (key, ", ".join(k for k in record["files"] if not k.endswith("_video"))))
        with open(os.path.join(a["out_dir"], "clip_" + record["clip"], record["files"][key]), "rb") as f:
            shots.append({"type": "image", "data": base64.b64encode(f.read()).decode("ascii"), "mimeType": "image/png"})
    return {"clip": record["clip"], "pictures": a.get("pictures") or ["start", "end"], "expected": record["expected"]}, shots


def record_attempt(a):
    return fio.record(a["out_dir"], a["attempt"])


def compare_attempts(a):
    rows = fio.compare(a["out_dir"], a.get("clip"))
    return {"ways": rows, "enough_tries": bool(rows) and min(r["tries"] for r in rows) >= 5}


def update_scene(a):
    args = ["seen", a["scene_path"], "--clip", a["clip"], "--who", a["who"]]
    for key in ("x", "feet", "head", "facing", "pose", "on"):
        args += ["--%s=%s" % (key, a[key])] if key in a else []
    args += ["--" + key for key in ("gone", "clear") if a.get(key)]
    return {"notes": command(args)}


def join_frames(a):
    return {"picture": os.path.abspath(a["out_path"]), "notes": command(["join", a["first"], a["second"], "--out", a["out_path"]])}


def command(args):
    """Run a command of the program and give back what it says. When it stops, that is the error."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = fm.main(args)
        except SystemExit:          # argparse
            code = 2
    fm.need(code == 0, (err.getvalue() or out.getvalue()).strip().replace("STOP  ", "", 1))
    return out.getvalue().strip().splitlines()


def shape(props=None, need=(), more=False):
    out = {"type": "object", "properties": props or {}, "additionalProperties": more}
    if need:
        out["required"] = list(need)
    return out


def words(about, **more):
    return dict({"type": "string", "description": about}, **more)


def inlined(name):
    """A schema as part of a tool. Its $defs come along, so every $ref must point at the root they end up under."""
    rule = {k: v for k, v in fio.schema(name).items() if k not in ("$schema", "$id")}
    return rule, rule.pop("$defs", {})


CLIP, CLIP_DEFS = inlined("clip")
TRY, TRY_DEFS = inlined("attempt")
SCENE_PATH, OUT_DIR = words("path of the scene file"), words("folder of the pack")
TEXTS, CLIP_ID = {"type": "array", "items": {"type": "string"}}, words("id of the clip")
PICTURES = [k for k in fio.FILES.values() if not k.endswith("_video")]
READS, WRITES, ADDS = ({"readOnlyHint": r, "destructiveHint": d, "idempotentHint": i, "openWorldHint": False} for r, d, i in ((True, False, True), (False, True, True), (False, False, False)))

TOOLS = [
    (scene_guide, "How to write a scene file", "Read this first. Gives the explanation of the scene file and a working example.",
     shape(), shape({"guide": {"type": "string"}, "example": {"type": "object"}, "edition": {"type": "string", "enum": ["light", "mid", "full"]}}, ["guide", "example", "edition"]), READS),
    (check_scene, "Check a scene file", "Says who is where at the start and end of every clip, and lists every jump between clips. Run it after every change to the scene file.",
     shape({"scene_path": SCENE_PATH}, ["scene_path"]),
     shape({"ok": {"type": "boolean", "description": "no jumps"}, "findings": {"type": "array", "items": shape({"level": {"type": "string", "enum": ["jump", "look"]}, "clip": {"type": "string"}, "text": {"type": "string"}}, ["level", "clip", "text"])},
            "clips": {"type": "array", "items": shape({"clip": {"type": "string"}, "starts_with": {"type": "string"}, "ends_with": {"type": "string"}}, ["clip", "starts_with", "ends_with"])}}, ["ok", "findings", "clips"]), READS),
    (make_pack, "Make the clip packs", "Writes a folder for each clip with plan pictures, prompts and clip.json, the standard record that a video tool needs. Replaces its own files of an earlier pack in the same folder.",
     shape({"scene_path": SCENE_PATH, "out_dir": words("folder to write to; made if needed"), "clip": words("only this clip"), "allow_jumps": {"type": "boolean", "description": "write even if there are jumps"},
            "guide_fps": {"type": "number", "minimum": 1, "maximum": 60, "description": "full version only: for a moving camera. Also write the empty set as the camera sees it, as a guide video if ffmpeg is installed. 24 is usual"},
            "motion_fps": {"type": "number", "minimum": 1, "maximum": 60, "description": "full version only: the same with the people drawn in every moment. Exact, but video models copy its stiffness"}}, ["scene_path", "out_dir"]),
     dict(shape({"out_dir": {"type": "string"}, "notes": TEXTS, "clips": {"type": "array", "items": shape({"clip": {"type": "string"}, "folder": {"type": "string"}, "record": CLIP}, ["clip", "folder", "record"])}}, ["out_dir", "notes", "clips"]), **{"$defs": CLIP_DEFS}), WRITES),
    (view_clip, "Look at the plan pictures", "Shows pictures from a clip's pack, with what each person must look like in them. Look at them before any money is spent on clips.",
     shape({"out_dir": OUT_DIR, "clip": CLIP_ID, "pictures": {"type": "array", "items": {"type": "string", "enum": PICTURES}, "minItems": 1, "maxItems": 4, "description": "start and end if left out"}}, ["out_dir", "clip"]),
     dict(shape({"clip": {"type": "string"}, "pictures": TEXTS, "expected": CLIP["properties"]["expected"]}, ["clip", "pictures", "expected"]), **{"$defs": CLIP_DEFS}), READS),
    (record_attempt, "Score a finished clip", "Give what the first and last frame of a finished clip really show. Gives back a score, what is off, and sentences to add to the prompt of the next try, and keeps the result.",
     dict(shape({"out_dir": OUT_DIR, "attempt": TRY}, ["out_dir", "attempt"]), **{"$defs": TRY_DEFS}),
     dict(shape(TRY["properties"], TRY["required"] + ["format", "at", "score", "fits", "misses", "corrections"]), **{"$defs": TRY_DEFS}), ADDS),
    (compare_attempts, "Compare tools and settings", "All recorded attempts, grouped by tool, model, settings and inputs, the best first.",
     shape({"out_dir": OUT_DIR, "clip": words("only this clip")}, ["out_dir"]),
     shape({"enough_tries": {"type": "boolean", "description": "false while a difference may still be luck: fewer than 5 tries for some way"},
            "ways": {"type": "array", "items": shape({"tool": {"type": "string"}, "model": {"type": ["string", "null"]}, "settings": {"type": "object"}, "inputs": TEXTS, "tries": {"type": "integer"}, "clips": TEXTS,
                                                      "score": {"type": "number"}, "fits": {"type": "integer"}, "misses": {"type": "object"}, "cost": {"type": "object"}}, ["tool", "tries", "score", "fits"])}}, ["ways", "enough_tries"]), READS),
    (update_scene, "Keep a clip that differs", "Writes where somebody really is in the last frame of a finished clip into the scene file, so that later clips start from there. Run make_pack again afterwards.",
     shape({"scene_path": SCENE_PATH, "clip": CLIP_ID, "who": words("id of the person"), "x": {"type": "number", "description": "how far across the hips are, 0 left to 1 right"},
            "feet": {"type": "number", "description": "how far down the body touches the floor lowest, 0 top to 1 bottom; for somebody lying down, the hips"}, "head": {"type": "number", "description": "top of the head, if the feet cannot be seen"},
            "facing": words("as seen in the picture; for somebody lying down, where the head points", enum=list(fm.VIEW_ANGLES)), "pose": words("only if it differs", enum=list(fm.POSES)),
            "on": words("the thing they are on now, or floor"), "gone": {"type": "boolean"}, "clear": {"type": "boolean", "description": "forget what was recorded"}}, ["scene_path", "clip", "who"]),
     shape({"notes": TEXTS}, ["notes"]), WRITES),
    (join_frames, "Put two frames side by side", "The last frame of one clip beside the first frame of the next, or beside a plan picture. Needs ffmpeg.",
     shape({"first": words("video or picture"), "second": words("video or picture"), "out_path": words("picture to write, .png or .jpg", pattern=r"\.(png|jpg|jpeg)$")}, ["first", "second", "out_path"]),
     shape({"picture": {"type": "string"}, "notes": TEXTS}, ["picture", "notes"]), WRITES),
]
BY_NAME = {run.__name__: (run, takes) for run, _, _, takes, _, _ in TOOLS}


def tool_list():
    return [{"name": run.__name__, "title": title, "description": about, "inputSchema": takes, "outputSchema": gives, "annotations": hints} for run, title, about, takes, gives, hints in TOOLS]


def call(name, given):
    run, takes = BY_NAME[name]
    try:
        wrong = fio.faults(given, takes)
        fm.need(not wrong, "; ".join(wrong[:5]))
        result, shots = run(given), []
        if isinstance(result, tuple):
            result, shots = result
    except (fm.Problem, OSError) as e:
        return {"content": [{"type": "text", "text": str(e)}], "isError": True}
    return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}] + shots, "structuredContent": result, "isError": False}


# ---------------------------------------------------------------- the protocol

class Refused(Exception):
    def __init__(self, code, text, data=None):
        super().__init__(text)
        self.error = dict({"code": code, "message": text}, **({"data": data} if data else {}))


def answer(method, params):
    """The result for one request. New clients send their version with every request, older ones start with initialize."""
    if not isinstance(params, dict):
        raise Refused(-32602, "params must be an object")
    if method == "initialize":
        asked = params.get("protocolVersion")
        return {"protocolVersion": asked if asked in OLD else OLD[0], "capabilities": {"tools": {}}, "serverInfo": ME, "instructions": HELP}
    meta = params.get("_meta") if isinstance(params.get("_meta"), dict) else {}
    asked = meta.get(META + "protocolVersion")
    new = asked is not None or method == "server/discover"
    if new and asked != MODERN:
        if asked is None:
            raise Refused(-32602, "_meta needs %sprotocolVersion" % META)
        raise Refused(-32022, "Unsupported protocol version", {"supported": [MODERN] + OLD, "requested": asked})
    if new and META + "clientCapabilities" not in meta:
        raise Refused(-32602, "_meta needs %sclientCapabilities" % META)
    lasting = {"ttlMs": 3600000, "cacheScope": "public"} if new else {}
    if method == "server/discover":
        out = dict({"supportedVersions": [MODERN], "capabilities": {"tools": {}}, "instructions": HELP}, **lasting)
    elif method == "tools/list":
        out = dict({"tools": tool_list()}, **lasting)
    elif method == "tools/call":
        name, given = params.get("name"), params.get("arguments", {})
        if not isinstance(name, str) or name not in BY_NAME:
            raise Refused(-32602, "Unknown tool: %s" % name)
        if not isinstance(given, dict):
            raise Refused(-32602, "arguments must be an object")
        out = call(name, given)
    elif method == "ping" and not new:
        out = {}
    else:
        raise Refused(-32601, "Method not found: %s" % method)
    return dict(out, resultType="complete", _meta={META + "serverInfo": ME}) if new else out


def reply(line):
    """One line in, one line out, or None if no answer is due."""
    try:
        ask = json.loads(line)
    except ValueError:
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "This line is not JSON"}}
    if not isinstance(ask, dict) or not isinstance(ask.get("method"), str):
        if isinstance(ask, dict) and ("result" in ask or "error" in ask):
            return None
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "This is not a request"}}
    if "id" not in ask:
        return None
    try:
        return {"jsonrpc": "2.0", "id": ask["id"], "result": answer(ask["method"], ask.get("params") or {})}
    except Refused as e:
        return {"jsonrpc": "2.0", "id": ask["id"], "error": e.error}
    except Exception as e:          # one bad request must not end the server
        print("%s: %s" % (type(e).__name__, e), file=sys.stderr)
        return {"jsonrpc": "2.0", "id": ask["id"], "error": {"code": -32603, "message": "Internal error: %s: %s" % (type(e).__name__, e)}}


def main():
    """Only answers may go to standard output, so everything else that is printed, also by helper programs, goes to the error stream."""
    said, heard = os.fdopen(os.dup(1), "w", encoding="utf-8", newline="\n"), os.fdopen(os.dup(0), "r", encoding="utf-8", errors="replace", newline="\n")
    os.dup2(2, 1)
    with open(os.devnull) as nothing:
        os.dup2(nothing.fileno(), 0)
    for line in heard:
        if line.strip():
            back = reply(line)
            if back is not None:
                said.write(json.dumps(back, ensure_ascii=False) + "\n")
                said.flush()


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, BrokenPipeError):
        pass
