"""Things that move: cars, falling slabs, whoever rides on them, and what has changed for good."""
import contextlib
import io
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from helpers import ROOT, load, pixel, read_png, text

fm = load("floormarks-full")
fio, body = fm.extra("floormarks_io"), fm.extra("floormarks_body")
CAM = {"at": [10, -8], "up": 1.5, "aim": [10, 5], "aim_up": 1.0, "lens": 24}


def scene(things=None, clips=None, **first):
    clip = {"id": "1", "seconds": 4, "camera": CAM, "start": {"ann": {"at": [3, 2], "facing": "north"}}}
    clip.update(first)
    return {"place": {"width": 20, "depth": 12}, "people": {"ann": {"color": "#f2c230"}, "ben": {"color": "#2f5fd0"}},
            "things": things or {"car": {"form": "car", "at": [2, 6], "turn": "east", "color": "#c62828", "label": "red car"}}, "clips": [clip] + (clips or [])}


def levels(data, level):
    return [t for k, _, t in fm.Scene(data).check() if k == level]


class Moving(unittest.TestCase):
    def test_a_car_drives_at_an_even_speed_and_goes_on_from_there(self):
        s = fm.Scene(scene(end={"car": {"at": [14, 6]}}, clips=[{"id": "2", "seconds": 4, "camera": dict(CAM, at=[18, -6])}]))
        one, two = s.clips
        for i in range(9):
            self.assertAlmostEqual(fm.scene_at(s, one, i / 2).things["car"]["at"][0], 2 + 1.5 * i, 6)
        self.assertEqual(two.first.things["car"]["at"], (14, 6))
        self.assertEqual(s.things["car"]["at"], (2, 6))                 # the description itself does not change
        self.assertEqual([t for k, _, t in s.check() if k == "JUMP"], [])
        self.assertIn("the red car: same place, direction and condition", fm.prompt(s, 1))

    def test_never_past_a_moment_and_still_when_nothing_changes(self):
        track = [(0, 0.0), (1, 0.0), (2, 10.0), (3, 10.0), (4, 4.0)]
        for i in range(401):
            v = fm.glide(track, i / 100)
            self.assertTrue(-1e-9 <= v <= 10 + 1e-9, (i, v))
        self.assertEqual([round(fm.glide(track, t), 6) for t in (0.5, 1, 2, 2.5, 3, 4)], [0, 0, 10, 10, 10, 4])

    def test_a_spin_goes_the_way_it_is_written(self):
        for turn, half in ((270, 180), (-90, 0)):
            s = fm.Scene(scene(end={"car": {"turn": turn}}))          # it points east, 90
            self.assertAlmostEqual(fm.scene_at(s, s.clips[0], 2).things["car"]["turn"], half, 6)

    def test_something_comes_in_at_its_second_and_changes(self):
        s = fm.Scene(scene({"fire": {"at": [10, 8], "size": [1, 1], "base": 2}}, start={"ann": {"at": [3, 2], "facing": 0}, "fire": None},
                           beats=[{"t": 2, "fire": {}}, {"t": 3, "fire": {"size": [5, 3], "height": 4}}]))
        c = s.clips[0]
        self.assertNotIn("fire", fm.scene_at(s, c, 1.99).things)
        self.assertEqual(fm.scene_at(s, c, 2).things["fire"]["size"], (1, 1))
        self.assertTrue(1 < fm.scene_at(s, c, 2.5).things["fire"]["size"][0] < 5)
        self.assertEqual(c.last.things["fire"]["height"], 4)
        words = fm.prompt(s, 0)
        self.assertIn("At 2 seconds:\n- Fire appears: ", words)
        self.assertLess(words.index("At 2 seconds"), words.index("FINAL FRAME"))
        self.assertNotIn("Fire", words[:words.index("WHAT HAPPENS")])

    def test_a_new_colour_marks_the_second_of_the_blast(self):
        s = fm.Scene(scene({"windows": {"at": [10, 8], "size": [6, 0.1], "base": 6, "color": "#3b4654"}}, beats=[{"t": 3, "windows": {"color": "#ff7a1a", "now": "blown out, burning"}}]))
        c = s.clips[0]
        self.assertEqual([fm.colour_name(fm.scene_at(s, c, t).things["windows"]["color"]) for t in (0, 2.9, 3, 4)], ["blue", "blue", "orange", "orange"])
        words = fm.prompt(s, 0)
        self.assertIn("In it, at 3 seconds the windows turn orange, which stands for this: blown out, burning.", words)
        self.assertIn("At 3 seconds:\n- Windows (blown out, burning): ", words)
        self.assertIn("the plain blue or orange box stands for the windows", words)

    def test_jumps(self):
        nxt = lambda **start: [{"id": "2", "seconds": 4, "camera": CAM, "start": start}]
        self.assertTrue(any("The red car jumps 4.0 m" in t for t in levels(scene(clips=nxt(car={"at": [6, 6]})), "JUMP")))
        self.assertTrue(any("The red car turns 90 degrees" in t for t in levels(scene(clips=nxt(car={"turn": 180})), "JUMP")))
        self.assertTrue(any("The red car vanishes" in t for t in levels(scene(clips=nxt(car=None)), "JUMP")))
        self.assertTrue(any('The red car changes from "nothing special" to "on fire"' in t for t in levels(scene(clips=nxt(car={"now": "on fire"})), "JUMP")))
        self.assertEqual(levels(scene(clips=[dict(nxt(car={"at": [6, 6]})[0], jump="an hour later")]), "JUMP"), [])

    def test_crashes_and_wrong_ways(self):
        data = scene(end={"car": {"at": [16, 6]}})
        data["clips"][0]["start"]["ann"]["at"] = [9, 6]
        self.assertTrue(any("the red car goes through Ann at about 1.4 seconds" in t for t in levels(data, "LOOK")), levels(data, "LOOK"))
        data = scene(end={"car": {"at": [16, 6]}})
        data["things"]["wall"] = {"at": [12, 6], "size": [0.4, 4], "height": 2}
        self.assertTrue(any("goes into the wall" in t for t in levels(data, "LOOK")))
        self.assertTrue(any("km an hour" in t for t in levels(scene(seconds=1, end={"car": {"at": [90, 6]}}), "LOOK")))
        self.assertTrue(any("red car has not turned, but its front points" in t for t in levels(scene(clips=[{"id": "2", "seconds": 4, "camera": dict(CAM, at=[10, 20])}]), "LOOK")))

    def test_mistakes_are_named(self):
        for end, word in (({"car": {"facing": 3}}, "unknown key"), ({"van": {"at": [1, 1]}}, "no person called 'van'"), ({"car": {"turn": "up"}}, "compass word")):
            with self.assertRaisesRegex(fm.Problem, word):
                fm.Scene(scene(end=end))
        with self.assertRaisesRegex(fm.Problem, "form must be one of"):
            fm.Scene(scene({"car": {"form": "tank", "at": [1, 1]}}))


class Riding(unittest.TestCase):
    def test_on_the_roof_and_along(self):
        s = fm.Scene(scene(start={"ann": {"at": [1.6, 6], "facing": "east", "on": "car", "pose": "crouch"}}, end={"car": {"at": [12, 6], "turn": 180}}))
        c = s.clips[0]
        self.assertAlmostEqual(c.first.seat(c.start["ann"]), 1.45, 6)                   # the roof
        self.assertAlmostEqual(c.first.seat(dict(c.start["ann"], at=(3.9, 6))), 0.63 * 1.45, 6)      # the bonnet
        self.assertAlmostEqual(c.end["ann"]["at"][0], 12, 6)                            # the car has turned right by a quarter, and she with it
        self.assertAlmostEqual(c.end["ann"]["at"][1], 6.4, 6)
        self.assertAlmostEqual(c.end["ann"]["facing"], 180, 6)
        for t in (0.5, 1.7, 3.1):
            car, (st, arrows, up) = fm.scene_at(s, c, t).things["car"], body.moment(s, c, t)["ann"]
            x, y, _ = fm.own_axes(car, st["at"])
            self.assertLess(math.hypot(x, y + 0.4), 1e-6)
            self.assertAlmostEqual(up, 1.45, 2)

    def test_somebody_who_sits_in_a_car_can_be_seen(self):
        s = fm.Scene(scene(start={"ann": {"at": [2, 6], "facing": "east", "pose": "sit"}}, camera={"at": [2, 0], "up": 1.4, "aim": [2, 6], "aim_up": 0.9}))
        c = s.clips[0]
        self.assertEqual(c.start["ann"]["on"], "car")
        self.assertGreater(fm.look(c.first, c.cam_start, "ann", c.start["ann"], c.start).parts["head"][1], 0.9)

    def test_who_flies_over_a_car_does_not_lie_on_it(self):
        s = fm.Scene(scene(start={"ann": {"at": [2, 6], "facing": "east", "pose": "lie_front", "lift": 2.2}}))
        c = s.clips[0]
        self.assertIsNone(c.start["ann"]["on"])
        self.assertAlmostEqual(c.first.level("ann", c.start["ann"], 0.0), 2.2, 6)
        self.assertIn("in the air, 2.2 m above the floor", fm.prompt(s, 0))
        self.assertIn("Above the red car.", fm.prompt(s, 0))

    def test_when_the_thing_goes_they_are_on_the_ground(self):
        s = fm.Scene(scene(start={"ann": {"at": [2, 6], "facing": "east", "on": "car"}}, end={"car": None}))
        self.assertIsNone(s.clips[0].end["ann"]["on"])


class Words(unittest.TestCase):
    def test_which_way_the_front_points(self):
        for turn, words in (("east", "toward frame right"), ("west", "toward frame left"), ("south", "toward the camera"), ("north", "away from the camera")):
            s = fm.Scene(scene({"car": {"form": "car", "at": [10, 6], "turn": turn, "label": "red car"}}))
            self.assertIn("- Red car: in the centre (50%% across from the left), 14.0 m from the camera, the front pointing %s." % words, fm.prompt(s, 0))
            self.assertIn("red car in the centre, front %s" % words, fm.short(s, 0))

    def test_what_has_changed_stays_changed(self):
        data = scene(end={"car": {"now": "roof crushed"}, "ann": {"now": "left sleeve torn"}}, clips=[{"id": "2", "seconds": 4, "camera": CAM}, {"id": "3", "seconds": 4, "camera": CAM, "start": {"ann": {"now": ""}}}])
        s = fm.Scene(data)
        self.assertIn("Red car (roof crushed): ", fm.prompt(s, 1))
        self.assertIn("- Ann (now left sleeve torn): ", fm.prompt(s, 1))
        self.assertNotIn("roof crushed", fm.prompt(s, 0)[:fm.prompt(s, 0).index("FINAL FRAME")])
        self.assertTrue(any('Ann changes from "left sleeve torn" to "nothing special" between clip 2 and clip 3' in t for _, _, t in s.check()))

    def test_a_scene_in_which_nothing_moves_reads_as_before(self):
        s = fm.Scene(json.loads(text("examples", "red-door.json")))
        for i, c in enumerate(s.clips):
            self.assertIs(c.first, s)
            self.assertIs(fm.scene_at(s, c, 3), s)
            self.assertEqual(fm.told(c), [])
            self.assertNotIn("guide video", fm.prompt(s, i))

    def test_places_in_between_are_told_and_poses_are_not(self):
        s = fm.Scene(scene(end={"car": {"at": [14, 6]}}, beats=[{"t": 2, "ann": {"at": [9, 3], "pose": "run", "facing": "east", "arrows": {"right_arm": [0, 1, 0]}}}]))
        words = fm.prompt(s, 0)
        self.assertIn("At 2 seconds:\n- Ann by then: running, mid-stride, in the centre, about 11 m from the camera.", words)
        self.assertNotIn("right arm", words[:words.index("FINAL FRAME")])

    def test_a_clip_without_people_does_not_speak_of_them(self):
        s = fm.Scene(scene({"windows": {"at": [10, 8], "size": [6, 0.1], "base": 6}}, start={}, beats=[{"t": 2, "windows": {"now": "blown out, burning"}}], end={}))
        words = fm.prompt(s, 0)
        self.assertIn("- Nobody is in the picture in this clip.", words)
        self.assertIn("the movement is yours: natural and forceful, with real weight, momentum and impact.\n", words)
        self.assertNotIn("people", words)
        self.assertIn("In it, nothing moves. Not drawn in it, so take it from the text: what happens to the windows at 2 seconds.", words)

    def test_looks_are_told_where_a_thing_is_new(self):
        s = fm.Scene(scene({"car": {"form": "car", "at": [4, 6], "turn": "east", "look": "1990s saloon, wet paint"}, "post": {"at": [10, 8], "look": "rusty iron"}}, beats=[{"t": 2, "car": {"at": [9, 6]}}], end={"car": {"at": [12, 6]}}))
        words = fm.prompt(s, 0)
        opening, beat, final = words[:words.index("WHAT HAPPENS")], words[words.index("At 2 seconds:"):words.index("FINAL FRAME")], words[words.index("FINAL FRAME"):]
        self.assertIn("(1990s saloon, wet paint): ", opening)
        self.assertIn("post (rusty iron) ", opening)
        self.assertNotIn("1990s", beat)
        self.assertIn("(1990s saloon, wet paint): ", final)

    def test_things_that_come_into_view_are_named(self):
        s = fm.Scene(scene({"tower": {"at": [2, 9], "size": [1, 1], "height": 4, "label": "water tower"}}, camera={"at": [10, 1], "aim": [14, 9]}, beats=[], camera_end={"aim": [4, 9]}))
        words = fm.prompt(s, 0)
        self.assertNotIn("water tower", words[:words.index("FINAL FRAME")])
        self.assertIn("- In view by now: water tower ", words[words.index("FINAL FRAME"):])

    def test_the_old_view_is_only_for_the_look(self):
        line = "- If the last frame of the clip before is attached: take from it only how"
        new = fm.Scene(scene(clips=[{"id": "2", "seconds": 4, "camera": dict(CAM, at=[2, -6])}]))
        same = fm.Scene(scene(clips=[{"id": "2", "seconds": 4}]))
        self.assertIn(line, fm.prompt(new, 1))
        self.assertNotIn(line, fm.prompt(new, 0) + fm.prompt(same, 1))         # with the same camera it is the right first frame

    def test_the_guide_video_is_explained(self):
        s = fm.Scene(scene(end={"car": {"at": [14, 6]}}))
        self.assertIn("the red car marks the red car at every moment", fm.prompt(s, 0))
        self.assertIn("the movement of the people is yours", fm.prompt(s, 0))


class Camera(unittest.TestCase):
    def test_it_stays_on_a_car(self):
        s = fm.Scene(scene(camera=dict(CAM, aim="car"), beats=[{"t": 1, "car": {"at": [3, 6]}}], end={"car": {"at": [16, 7]}}))
        c = s.clips[0]
        self.assertFalse(fm.holds_still(c))
        for i in range(17):
            car = fm.scene_at(s, c, i / 4).things["car"]
            self.assertAlmostEqual(fm.blend(s, c, i / 4).frame(fm.middle_of(car))[0], 0.5, 6)

    def test_a_shot_of_a_car(self):
        for frame in ("16:9", "9:16"):
            s = fm.Scene(dict(scene(camera={"shot": "full", "on": ["ann", "car"]}), frame=frame))
            c = s.clips[0]
            self.assertTrue(all(fm.in_frame(c.cam_start.frame(p + (z,))) for p in fm.corners(s.things["car"]) for z in (0, 1.45)), frame)
            self.assertGreater(fm.look(s, c.cam_start, "ann", c.start["ann"]).inside, 0.95)


class Files(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)

    def pack(self, data, *more, version="floormarks-full"):
        path = os.path.join(self.dir, "scene.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        out = os.path.join(self.dir, version)
        tool = os.path.join(ROOT, "skills", version, "scripts", "floormarks.py")
        done = subprocess.run([sys.executable, "-B", tool, "pack", path, "--out", out] + list(more), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(done.returncode, 0, done.stderr)
        return out

    def test_a_still_camera_and_a_car_that_drives_need_a_guide_video_too(self):
        out = self.pack(scene(seconds=1, end={"car": {"at": [12, 6]}}), "--guide", "3")
        shots = set()
        for i in range(3):
            with open(os.path.join(out, "clip_1", "guide", "frame_%04d.png" % i), "rb") as f:
                shots.add(f.read())
        self.assertEqual(len(shots), 3)
        record = fio.read_clip(out, "1")                 # it also checks the record against its schema
        car = record["things"][0]
        self.assertEqual((car["id"], car["start"]["at"], car["end"]["at"], len(car["path"])), ("car", [2, 6], [12, 6], 5))
        self.assertEqual(record["expected"]["end"]["car"]["facing_word"], "frame-right")
        self.assertEqual(fio.faults(json.loads(text(self.dir, "scene.json")), fio.schema("scene")), [])
        good = {"clip": "1", "tool": "x", "observed": {"end": {"car": {"x": record["expected"]["end"]["car"]["x"], "facing": "frame-left"}}}}
        kept = fio.record(out, good)
        self.assertEqual([m["what"] for m in kept["misses"]], ["facing"])
        self.assertIn("the front of the red car points toward frame right", kept["corrections"][0])
        with self.assertRaisesRegex(fm.Problem, "only people have a pose"):
            fio.record(out, dict(good, observed={"end": {"car": {"pose": "stand"}}}))

    def test_front_and_back_of_a_car_look_different_in_every_version(self):
        for version in ("floormarks-light", "floormarks-mid", "floormarks-full"):
            for turn, pale in (("south", True), ("north", False)):
                data = scene({"car": {"form": "car", "at": [10, 6], "turn": turn, "color": "#2255aa"}}, camera={"at": [10, 0], "up": 0.9, "aim": [10, 6], "aim_up": 0.9, "lens": 50})
                png = read_png(os.path.join(self.pack(data, version=version), "clip_1", "start.png"))
                spots = [pixel(png, x, y) for x in range(0, png[0], 6) for y in range(0, png[1], 6)]
                lamps = [sum(1 for r, g, b in spots if r > 200 and g > 190 and 100 < b < 215 and r - b > 25), sum(1 for r, g, b in spots if r > 130 and g < 60 and b < 60)]
                self.assertTrue(lamps[0] > 3 and not lamps[1] if pale else lamps[1] > 3 and not lamps[0], (version, turn, lamps))

    def test_the_answer_of_check_names_the_car(self):
        out = io.StringIO()
        path = os.path.join(self.dir, "scene.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(scene(end={"car": {"at": [16, 6]}}), f)
        with contextlib.redirect_stdout(out):
            fm.main(["check", path])
        self.assertRegex(out.getvalue(), r"red car \d+%, front toward frame right")


if __name__ == "__main__":
    unittest.main()
