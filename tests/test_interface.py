"""The standard formats and the MCP server."""
import copy
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from helpers import EXAMPLES, ROOT, load, run, text

fm = load("floormarks-light")
fio = fm.extra("floormarks_io")
KITCHEN = os.path.join(ROOT, "examples", "kitchen-fall.json")
VERSIONS = ("floormarks-light", "floormarks-mid", "floormarks-full")
NEW = {"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}}


class Server:
    """The MCP server of one version, as a program of its own."""

    def __init__(self, version, folder):
        self.work = subprocess.Popen([sys.executable, "-B", os.path.join(ROOT, "skills", version, "scripts", "floormarks_mcp.py")], cwd=folder,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def line(self, raw):
        self.work.stdin.write(raw.encode("utf-8") + b"\n")
        self.work.stdin.flush()
        return json.loads(self.work.stdout.readline().decode("utf-8"))

    def ask(self, method, params=None, new=True):
        return self.line(json.dumps({"jsonrpc": "2.0", "id": 7, "method": method, "params": dict(params or {}, **(NEW if new else {}))}))

    def call(self, tool, **given):
        return self.ask("tools/call", {"name": tool, "arguments": given})["result"]

    def close(self):
        self.work.stdin.close()
        code = self.work.wait(20)
        self.work.stdout.close()
        self.work.stderr.close()
        return code


class Folder(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.out = os.path.join(self.dir, "out")


class FormatTests(Folder):
    def pack(self):
        self.assertEqual(run("pack", KITCHEN, "--out", self.out)[0], 0)

    def test_scene_schema_knows_the_same_keys_as_the_program(self):
        rule, source = fio.schema("scene"), text("skills", "floormarks-light", "scripts", "floormarks.py")
        parts = rule["$defs"]
        here = [rule, rule["properties"]["place"], parts["thing"], parts["thing_state"], parts["state"], parts["clip"]]
        there = [set(re.findall(r'"(\w+)"', k)) for k in re.findall(r"known\(\w+, \{([^}]*)\}", source)]
        for part in here:
            self.assertIn(set(part["properties"]), there)
        for keys in there:
            self.assertIn(keys, [set(p["properties"]) for p in here] + [fm.CARD])
        self.assertEqual(parts["thing"]["properties"]["form"]["enum"], list(fm.FORMS))
        self.assertEqual(set(parts["person"]["properties"]), fm.CARD | {"card"})
        self.assertEqual(set(fio.schema("character")["properties"]), fm.CARD | {"format"})
        shot = fm.CAMERA | {"shot", "on", "from", "over", "distance"}
        self.assertEqual(set(parts["clip"]["properties"]["camera"]["properties"]), shot)
        self.assertEqual(set(parts["camera_step"]["properties"]), shot | {"orbit"})
        self.assertEqual(parts["camera_step"]["properties"]["shot"]["enum"], list(fm.SHOTS))
        self.assertEqual(parts["state"]["properties"]["pose"]["enum"], list(fm.POSES))
        self.assertEqual(set(parts["state"]["properties"]["arrows"]["properties"]), set(fm.ARROWS))

    def test_examples_fit_the_scene_schema(self):
        for name in EXAMPLES:
            self.assertEqual(fio.faults(json.loads(text("examples", name)), fio.schema("scene")), [], name)
        cards = os.path.join(ROOT, "examples", "characters")
        for name in [n for n in os.listdir(cards) if n.endswith(".json")]:
            card = json.loads(text("examples", "characters", name))
            self.assertEqual(fio.faults(card, fio.schema("character")), [], name)
            self.assertEqual([k for k in card["pictures"] if not os.path.exists(os.path.join(cards, k))], [], name)
        self.assertEqual(fio.faults(fm.STARTER, fio.schema("scene")), [])

    def test_schema_finds_mistakes(self):
        good = json.loads(text("examples", "kitchen-fall.json"))
        for change, word in ((lambda d: d.pop("people"), "needs people"), (lambda d: d["people"]["mara"].update(hat=1), "hat is not known"), (lambda d: d["clips"][0].update(seconds="4"), "must be number"),
                             (lambda d: d["clips"][0]["end"]["mara"].update(pose="flying"), "one of"), (lambda d: d["place"].update(width=True), "must be number")):
            bad = copy.deepcopy(good)
            change(bad)
            self.assertIn(word, " ".join(fio.faults(bad, fio.schema("scene"))) or "nothing found")

    def test_clip_record(self):
        self.pack()
        one, two = fio.read_clip(self.out, "1"), fio.read_clip(self.out, "2")
        self.assertEqual((one["join"]["first_frame"], two["join"]["first_frame"], two["join"]["previous"]), ("free", "make_from_start_picture", "1"))
        for r in (one, two):
            for name in r["files"].values():
                self.assertTrue(os.path.isfile(os.path.join(self.out, "clip_" + r["clip"], name)))
        self.assertEqual(one["prompt"], open(os.path.join(self.out, "clip_1", "prompt.txt"), encoding="utf-8").read())
        mara = one["expected"]["end"]["mara"]
        self.assertEqual((mara["pose"], mara["facing_word"]), ("lie_back", "frame-left"))      # her head points left, as the prompt says
        self.assertIn("31% across", one["prompt"])
        self.assertAlmostEqual(mara["x"], 0.31, delta=0.01)

    def test_same_camera_asks_for_the_real_last_frame(self):
        data = json.loads(text("examples", "kitchen-fall.json"))
        del data["clips"][1]["camera"]
        path = os.path.join(self.dir, "s.json")
        fm.write_scene(path, data)
        self.assertEqual(run("pack", path, "--out", self.out)[0], 0)
        self.assertEqual(fio.read_clip(self.out, "2")["join"]["first_frame"], "last_frame_of_previous")

    def exact(self, clip):
        plan = fio.read_clip(self.out, clip)["expected"]
        return {m: {w: {"x": e["x"], "feet": e["feet"], "facing": e["facing"], "pose": e["pose"]} for w, e in plan[m].items()} for m in plan}

    def attempt(self, observed, **more):
        return fio.record(self.out, dict({"clip": "1", "tool": "demo", "observed": observed}, **more))

    def test_score(self):
        self.pack()
        best = self.attempt(self.exact("1"))
        self.assertEqual((best["score"], best["fits"], best["corrections"]), (100, True, []))
        self.assertEqual(fio.faults(best, fio.schema("attempt")), [])
        turned = self.exact("1")
        turned["end"]["mara"]["facing"] = "frame-right"
        worse = self.attempt(turned)
        self.assertEqual([m["what"] for m in worse["misses"]], ["facing"])
        self.assertEqual(worse["corrections"], ["In the final frame, Mara's head points toward frame left."])
        turned["end"]["mara"] = {"missing": True}
        turned["end"]["tom"].update(x=0.1, pose="stand")
        worst = self.attempt(turned)
        self.assertEqual([m["what"] for m in worst["misses"]], ["missing", "place", "pose"])
        self.assertTrue(best["score"] > worse["score"] > worst["score"] >= 0)

    def test_every_direction_can_be_named(self):
        self.pack()
        for word in fm.VIEW_ANGLES:
            self.assertRegex(fio.spoken(word), "camera|toward frame (left|right)")
            self.attempt({"end": {"mara": {"facing": word}, "tom": {"facing": word}}})

    def test_small_differences_are_no_miss(self):
        self.pack()
        near = self.exact("1")
        for m in near.values():
            for e in m.values():
                e.update(x=round(e["x"] + 0.08, 3), facing=round(e["facing"] + 30, 1))
        self.assertTrue(self.attempt(near)["fits"])

    def test_bad_attempts_are_refused(self):
        self.pack()
        for observed, word in (({}, "nobody"), ({"end": {"eve": {"x": 0.5}}}, "no person"), ({"end": {"mara": {}}}, "say what"), ({"end": {"mara": {"y": 1}}}, "not known")):
            with self.assertRaisesRegex(fm.Problem, word):
                self.attempt(observed)
        self.assertFalse(os.path.exists(os.path.join(self.out, "attempts.jsonl")))

    def test_compare_puts_the_best_way_first(self):
        self.pack()
        off = {"end": {"mara": {"facing": "frame-right"}}}
        for _ in range(2):
            self.attempt(off, inputs=["prompt"], cost={"amount": 2, "unit": "credits"})
        self.attempt(self.exact("1"), inputs=["start", "prompt"])
        self.attempt(self.exact("1"), inputs=["prompt", "start"])
        rows = fio.compare(self.out)
        self.assertEqual([(r["inputs"], r["tries"], r["fits"]) for r in rows], [(["prompt", "start"], 2, 2), (["prompt"], 2, 0)])
        self.assertEqual(rows[1]["cost"], {"credits": 4})
        code, said, _ = run("compare", self.out)
        self.assertEqual(code, 0)
        self.assertIn("may be luck", said)

    def test_a_new_pack_keeps_the_attempts(self):
        self.pack()
        self.attempt(self.exact("1"))
        self.pack()
        self.assertEqual(len(fio.attempts(self.out)), 1)

    def test_record_command(self):
        self.pack()
        path = os.path.join(self.dir, "a.json")
        with open(path, "w") as f:
            json.dump({"clip": "1", "tool": "demo", "observed": {"end": {"tom": {"facing": "camera"}}}}, f)
        code, said, _ = run("record", self.out, path)
        self.assertEqual(code, 0)
        self.assertIn("Tom faces toward frame left.", said)

    def test_example_in_the_guide(self):
        self.pack()
        example = json.loads(re.findall(r"```json\n(.*?)```", text("docs", "interface.md"), re.S)[1])
        kept = fio.record(self.out, example)
        self.assertIn("In the final frame, Mara's head points toward frame left.", kept["corrections"])


class ServerTests(Folder):
    def test_every_version_through_every_tool(self):
        for version in VERSIONS:
            server, out = Server(version, self.dir), os.path.join(self.dir, version)
            tools = {t["name"]: t for t in server.ask("tools/list")["result"]["tools"]}
            scene = os.path.join(self.dir, version + ".json")
            shutil.copyfile(KITCHEN, scene)

            def good(name, **given):
                back = server.call(name, **given)
                self.assertFalse(back["isError"], back["content"][0].get("text"))
                self.assertEqual(fio.faults(back["structuredContent"], tools[name]["outputSchema"]), [], name)
                self.assertEqual(json.loads(back["content"][0]["text"]), back["structuredContent"])
                return back["structuredContent"], back["content"][1:]
            self.assertEqual(good("scene_guide")[0]["edition"], version.split("-")[1])
            self.assertTrue(good("check_scene", scene_path=scene)[0]["ok"])
            record = good("make_pack", scene_path=scene, out_dir=out)[0]["clips"][0]["record"]
            self.assertEqual("start_depth" in record["files"], version == "floormarks-full")
            self.assertEqual([k["mimeType"] for k in good("view_clip", out_dir=out, clip="1")[1]], ["image/png"] * 2)
            self.assertFalse(good("record_attempt", out_dir=out, attempt={"clip": "1", "tool": "demo", "observed": {"end": {"mara": {"pose": "stand"}}}})[0]["fits"])
            self.assertEqual(good("compare_attempts", out_dir=out)[0]["ways"][0]["tries"], 1)
            good("update_scene", scene_path=scene, clip="1", who="mara", x=0.4, facing="frame-left")
            self.assertIn("seen", json.loads(open(scene, encoding="utf-8").read())["clips"][0])
            if shutil.which("ffmpeg"):
                good("join_frames", first=os.path.join(out, "clip_1", "end.png"), second=os.path.join(out, "clip_2", "start.png"), out_path=os.path.join(out, "j.png"))
            self.assertEqual(server.close(), 0)

    def test_mistakes_are_tool_errors(self):
        server = Server("floormarks-light", self.dir)
        for name, given, word in (("check_scene", {"scene_path": "none.json"}, "does not exist"), ("check_scene", {}, "needs scene_path"), ("make_pack", {"scene_path": KITCHEN, "out_dir": "o", "motion_fps": 12}, "full version"),
                                  ("view_clip", {"out_dir": "o", "clip": "../x"}, "not the id"), ("scene_guide", {"more": 1}, "not known"), ("update_scene", {"scene_path": KITCHEN, "clip": "9", "who": "mara", "gone": True}, "9")):
            back = server.call(name, **given)
            self.assertTrue(back["isError"], name)
            self.assertIn(word, back["content"][0]["text"])
        self.assertEqual(server.close(), 0)

    def test_new_and_old_clients(self):
        server = Server("floormarks-light", self.dir)
        found = server.ask("server/discover")["result"]
        self.assertEqual((found["supportedVersions"], found["resultType"]), (["2026-07-28"], "complete"))
        self.assertIn("ttlMs", server.ask("tools/list")["result"])
        future = {"_meta": {"io.modelcontextprotocol/protocolVersion": "2099-01-01", "io.modelcontextprotocol/clientCapabilities": {}}}
        self.assertEqual(server.ask("tools/list", future, new=False)["error"]["code"], -32022)
        for asked, given in (("2025-06-18", "2025-06-18"), ("2099-01-01", "2025-11-25")):
            self.assertEqual(server.ask("initialize", {"protocolVersion": asked}, new=False)["result"]["protocolVersion"], given)
        old = server.ask("tools/list", new=False)["result"]
        self.assertEqual(set(old), {"tools"})
        self.assertEqual(server.ask("ping", new=False)["result"], {})
        self.assertEqual(server.close(), 0)

    def test_nonsense_does_not_stop_it(self):
        server = Server("floormarks-light", self.dir)
        for raw, code in (("not json", -32700), ("[1]", -32600), ('{"jsonrpc":"2.0","id":1,"method":"x"}', -32601), ('{"jsonrpc":"2.0","id":1,"method":"tools/list","params":[1]}', -32602),
                          ('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":{},"arguments":{}}}', -32602), ('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"scene_guide","arguments":3}}', -32602)):
            self.assertEqual(server.line(raw)["error"]["code"], code, raw)
        self.assertEqual(server.line('{"jsonrpc":"2.0","method":"notifications/initialized"}\n{"jsonrpc":"2.0","id":5,"method":"ping"}')["id"], 5)     # no answer to the first
        self.assertEqual(server.close(), 0)

    def test_plugins_start_it(self):
        for version in VERSIONS:
            args = json.loads(text("skills", version, ".mcp.json"))["mcpServers"]["floormarks"]["args"]
            self.assertTrue(os.path.isfile(args[0].replace("${CLAUDE_PLUGIN_ROOT}", os.path.join(ROOT, "skills", version))))
        self.assertIn('version = "%s"' % fm.VERSION, text("pyproject.toml"))


if __name__ == "__main__":
    unittest.main()
