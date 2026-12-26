"""The moving camera, shots by name and character cards."""
import contextlib
import io
import json
import math
import os
import re
import shutil
import tempfile
import unittest

from helpers import ROOT, load, text

fm = load("floormarks-full")
fio = fm.extra("floormarks_io")


def scene(camera=None, beats=None, move=None, **more):
    clip = {"id": "1", "seconds": 6, "camera": camera or {"at": [3, -2], "up": 1.5, "aim": [3, 3], "aim_up": 1.0, "lens": 30},
            "start": {"ann": {"at": [2.4, 3], "facing": "ben"}, "ben": {"at": [3.6, 3], "facing": "ann"}}}
    clip.update({k: v for k, v in (("beats", beats), ("camera_end", move)) if v})
    clip.update(more)
    return {"place": {"width": 6, "depth": 6}, "people": {"ann": {"color": "#d1495b"}, "ben": {"color": "#2e86ab"}}, "clips": [clip]}


class MovingCamera(unittest.TestCase):
    def test_a_quarter_circle_to_its_own_right(self):
        s = fm.Scene(scene(move={"orbit": 90}))
        c = s.clips[0]
        self.assertAlmostEqual(c.cam_end.at[0], 8, 3)       # it stood in the south and looked north, so its right is east
        self.assertAlmostEqual(c.cam_end.at[1], 3, 3)
        for i in range(13):
            cam = fm.blend(s, c, i / 2)
            self.assertAlmostEqual(math.dist(cam.at, (3, 3)), 5, 3)       # a circle, not a short cut
        self.assertIn("circles 90 degrees round the action, travelling to its own right", fm.prompt(s, 0))

    def test_a_camera_that_goes_along_says_which_way(self):
        def move(at, aim, more):
            c = {"id": "1", "seconds": 4, "camera": {"at": at, "aim": aim, "aim_up": 1.2, "up": 1.2}, "start": {"ann": {"at": [5, 6], "facing": "south"}},
                 "beats": [{"t": 2, "camera": more}], "end": {}}
            return fm.prompt(fm.Scene({"place": {"width": 12, "depth": 12}, "people": {"ann": {"name": "Ann"}}, "clips": [c]}), 0)
        self.assertIn("From 0 to 2 seconds the camera travels 4.0 m backward and 0.5 m to its own right.", move([5, 2], [5, 6], {"at": [5.5, -2], "aim": [5.5, 2]}))
        self.assertIn("From 0 to 2 seconds the camera travels 2.0 m backward and lets the distance to what it films grow from 4.0 to 5.0 m.", move([5, 2], [5, 6], {"at": [5, 0], "aim": [5, 5]}))
        self.assertIn("From 0 to 2 seconds the camera travels 3.0 m forward.", move([5, 2], [5, 6], {"at": [5, 5], "aim": [5, 9]}))
        self.assertIn("From 0 to 2 seconds the camera moves closer, from 4.0 to 2.0 m.", move([5, 2], [5, 6], {"at": [5, 4]}))

    def test_a_full_circle_is_a_move(self):
        s = fm.Scene(scene(move={"orbit": 360}))
        self.assertTrue(s.clips[0].cam_start.same_as(s.clips[0].cam_end))
        self.assertFalse(fm.holds_still(s.clips[0]))
        self.assertNotIn("The camera does not move", fm.prompt(s, 0))

    def test_the_camera_is_at_each_beat_where_the_beat_says(self):
        s = fm.Scene(scene(beats=[{"t": 2, "camera": {"at": [0, 0], "up": 0.4}}, {"t": 3, "ann": {"pose": "crouch"}}, {"t": 4, "camera": {"distance": 2}}]))
        c = s.clips[0]
        self.assertEqual([t for t, _, _ in c.path], [0, 2, 4, 6])
        self.assertAlmostEqual(math.dist(fm.blend(s, c, 2).at, (0, 0)), 0, 6)
        self.assertAlmostEqual(math.dist(fm.blend(s, c, 4).at, (3, 3)), 2, 6)
        self.assertTrue(c.cam_end.same_as(fm.blend(s, c, 4)))      # nothing said for the end: it stays
        self.assertIn("From 4 to 6 seconds the camera holds still.", fm.prompt(s, 0))

    def test_somebody_who_looks_into_a_circling_camera(self):
        s = fm.Scene(scene(move={"orbit": 90}, end={"ann": {"facing": "camera"}}))
        ann = s.clips[0].end["ann"]
        self.assertAlmostEqual(abs(fm.wrap(ann["facing"] - fm.bearing(ann["at"], s.clips[0].cam_end.at))), 0, 3)

    def test_the_next_clip_keeps_the_last_camera(self):
        data = scene(move={"orbit": 90})
        data["clips"].append({"id": "2", "seconds": 5})
        s = fm.Scene(data)
        self.assertTrue(s.clips[1].cam_start.same_as(s.clips[0].cam_end))

    def test_a_camera_that_runs_into_somebody_or_something(self):
        data = scene(move={"at": [2.4, 8], "up": 1.4}, camera={"at": [2.4, -2], "up": 1.4, "aim": [2.5, 3.5], "aim_up": 1})
        self.assertTrue(any("runs into Ann" in t for _, _, t in fm.Scene(data).check()))
        data = scene(move={"orbit": 90})
        data["things"] = {"van": {"at": [6.5, -0.5], "size": [2, 2], "height": 2.5}}
        self.assertTrue(any("goes through the van" in t for _, _, t in fm.Scene(data).check()))

    def test_mistakes_are_named(self):
        for end, word in (({"orbit": 90, "at": [1, 1]}, "leave out at"), ({"orbit": 9000}, "between"), ({"on": "ann"}, "go with shot"), ({"shot": "closeup"}, "must be one of")):
            with self.assertRaisesRegex(fm.Problem, word):
                fm.Scene(scene(move=end))
        with self.assertRaisesRegex(fm.Problem, "unknown key"):
            fm.Scene(scene(camera={"at": [3, -2], "orbit": 90}))


class ShotsByName(unittest.TestCase):
    def test_each_shot_shows_what_it_says(self):
        for frame in ("16:9", "9:16", "1:1"):
            for shot, low, high in (("full", 0.55, 0.97), ("wide", 0.35, 0.7), ("low", 0.5, 0.97), ("high", 0.3, 0.97)):
                data = dict(scene(camera={"shot": shot, "on": "ann"}), frame=frame)
                s = fm.Scene(data)
                c = s.clips[0]
                sight = fm.look(s, c.cam_start, "ann", c.start["ann"])
                self.assertGreater(sight.inside, 0.97, (frame, shot))
                head, feet = c.cam_start.frame(fm.crown(s, "ann", c.start["ann"])), c.cam_start.frame((2.4, 3, 0))
                self.assertTrue(low < feet[1] - head[1] < high, (frame, shot, feet[1] - head[1]))
            for shot in ("close", "medium"):
                s = fm.Scene(dict(scene(camera={"shot": shot, "on": "ann"}), frame=frame))
                c = s.clips[0]
                self.assertTrue(0 < c.cam_start.frame(fm.crown(s, "ann", c.start["ann"]))[1] < 0.3, (frame, shot))
                self.assertGreater(c.cam_start.frame((2.4, 3, 0))[1], 1, (frame, shot))

    def test_two_people_and_somebody_on_the_floor(self):
        for ann in ({"pose": "stand"}, {"pose": "lie_back"}):
            data = scene(camera={"shot": "full"})
            data["clips"][0]["start"]["ann"].update(ann)
            s = fm.Scene(data)
            c = s.clips[0]
            for who in ("ann", "ben"):
                self.assertGreater(fm.look(s, c.cam_start, who, c.start[who]).inside, 0.95, (ann, who))

    def test_over_the_shoulder_keeps_left_and_right(self):
        data = scene()
        data["clips"] += [{"id": "2", "seconds": 5, "camera": {"shot": "over", "over": "ann", "on": "ben"}}, {"id": "3", "seconds": 5, "camera": {"shot": "over", "over": "ben", "on": "ann"}},
                          {"id": "4", "seconds": 5, "camera": {"shot": "close", "on": "ann"}}, {"id": "5", "seconds": 5, "camera": {"shot": "medium", "on": "ben"}}]
        s = fm.Scene(data)
        self.assertEqual([t for _, _, t in s.check() if "swap" in t or "has not turned" in t], [])
        for c, near, far in ((s.clips[1], "ann", "ben"), (s.clips[2], "ben", "ann")):
            a, b = (c.cam_start.frame(c.start[w]["at"] + (1.4,)) for w in (near, far))
            self.assertLess(a[2], b[2])
            self.assertTrue(0.3 < b[0] < 0.7)

    def test_from(self):
        s = fm.Scene(scene(camera={"shot": "full", "on": "ann", "from": "back", "distance": 3}))
        cam = s.clips[0].cam_start        # Ann looks east, so behind her is west
        self.assertAlmostEqual(cam.at[0], 2.4 - 3, 3)
        self.assertAlmostEqual(cam.at[1], 3, 3)
        with self.assertRaisesRegex(fm.Problem, "needs one person"):
            fm.Scene(scene(camera={"shot": "full", "from": "back"}))


class Cards(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        os.makedirs(os.path.join(self.dir, "cards"))
        shutil.copyfile(os.path.join(ROOT, "docs", "images", "map.png"), os.path.join(self.dir, "cards", "ann.png"))
        self.card = {"format": "floormarks.character/1", "name": "Ann", "look": "yellow coat", "height": 1.6, "pictures": ["ann.png"], "keep": "hood down", "voice": "low"}
        self.write("cards/ann.json", self.card)
        data = scene(move={"orbit": 45})
        data["people"]["ann"] = {"card": "cards/ann.json", "color": "#f2c230", "height": 1.7}
        self.path = self.write("scene.json", data)

    def write(self, name, data):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        return path

    def run_it(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = fm.main(list(args))
        return code, out.getvalue() + err.getvalue()

    def pack(self):
        out = os.path.join(self.dir, "out")
        self.assertEqual(self.run_it("pack", self.path, "--out", out)[0], 0)
        return out

    def test_a_card_fills_the_person(self):
        data, s = fm.load(self.path)
        self.assertEqual((s.people["ann"]["look"], s.people["ann"]["height"]), ("yellow coat", 1.7))       # the scene file wins
        self.assertEqual(set(data["people"]["ann"]), {"card", "color", "height"})         # and is not changed
        self.assertEqual(fio.faults(self.card, fio.schema("character")), [])
        self.assertEqual(fio.faults(data, fio.schema("scene")), [])
        record = fio.read_clip(self.pack(), "1")
        ann = next(p for p in record["people"] if p["id"] == "ann")
        self.assertTrue(os.path.isfile(os.path.join(self.dir, "out", "clip_1", ann["pictures"][0])))
        self.assertIn("- Ann: always hood down. Voice: low.", record["prompt"])
        self.assertEqual(len(record["camera"]["path"]), 13)
        self.assertEqual(fio.faults(record, fio.schema("clip")), [])

    def test_guide_and_exact(self):
        """The guide video shows the empty set, and then the text leaves the movement open. With --motion the people are drawn and every beat is told in full."""
        with open(self.path, encoding="utf-8") as f:
            data = json.load(f)
        data["clips"][0].update(seconds=1, beats=[{"t": 0.5, "ann": {"pose": "crouch"}}])
        self.write("scene.json", data)
        out = os.path.join(self.dir, "out")
        folder = os.path.join(out, "clip_1")
        shots = {}
        for flag in ("--guide", "--motion"):
            code, said = self.run_it("pack", self.path, "--out", out, flag, "4")
            self.assertEqual(code, 0, said)
            name = flag[2:]
            self.assertEqual(len(os.listdir(os.path.join(folder, name))), 4)
            with open(os.path.join(folder, name, "frame_0002.png"), "rb") as f:
                shots[name] = f.read()
            words = text(os.path.join(folder, "prompt.txt"))
            self.assertIn("At 0.5 seconds:", words)
            self.assertEqual("- Ann by then: crouching, " in words, name == "guide")       # the place and one word, and the rest is the model's
            self.assertEqual("the movement of the people is yours" in words, name == "guide")
            self.assertEqual("it is the empty set" in words, name == "guide")
            self.assertEqual((name + "_video") in fio.read_clip(out, "1")["files"], shutil.which("ffmpeg") is not None)
        self.assertNotEqual(shots["guide"], shots["motion"])
        self.assertFalse(os.path.exists(os.path.join(folder, "guide")))       # nothing old is left

    def test_seen_keeps_the_card(self):
        code, said = self.run_it("seen", self.path, "--clip", "1", "--who", "ann", "--gone")
        self.assertEqual(code, 0, said)
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["people"]["ann"]["card"], "cards/ann.json")

    def test_a_missing_card_or_picture(self):
        os.remove(os.path.join(self.dir, "cards", "ann.png"))
        with self.assertRaisesRegex(fm.Problem, "ann.png does not exist"):
            fm.load(self.path)
        os.remove(os.path.join(self.dir, "cards", "ann.json"))
        with self.assertRaisesRegex(fm.Problem, "cannot be read"):
            fm.load(self.path)

    def test_nothing_goes_online(self):
        for name in sorted(os.listdir(os.path.join(ROOT, "skills", "floormarks-light", "scripts"))):
            self.assertIsNone(re.search(r"^\s*(import|from) (urllib|http|socket|requests)", text("skills", "floormarks-light", "scripts", name), re.M), name)


if __name__ == "__main__":
    unittest.main()
