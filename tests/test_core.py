"""The shared core: map, camera, joins, wording, pictures. Runs against the light version."""
import json
import math
import os
import random
import shutil
import subprocess
import tempfile
import unittest

from helpers import CAM, load, pixel, read_png, run, text

fm = load("floormarks-light")


def scene(clips, **more):
    data = {"place": {"width": 6, "depth": 5}, "people": {"mara": {"height": 1.7}, "tom": {"height": 1.8}}, "clips": clips}
    data.update(more)
    return data


def two(end=None, start=None, camera2=None, **clip2):
    """Two clips. Mara and Tom stand still unless end or start says otherwise."""
    first = {"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 90}, "tom": {"at": [4, 2], "facing": 270}}, "end": end or {}}
    second = dict({"start": start or {}}, **clip2)
    if camera2:
        second["camera"] = camera2
    return fm.Scene(scene([first, second]))


class CameraTests(unittest.TestCase):
    def test_known_position(self):
        # Lens 18 sees 45 degrees to each side, so one metre right at five metres is a tenth of the frame off centre.
        cam = fm.Camera((0, -5), 1.5, (0, 0, 1.5), 18, (1280, 720))
        x, y, far = cam.frame((1, 0, 1.5))
        self.assertAlmostEqual(x, 0.6)
        self.assertAlmostEqual(y, 0.5)
        self.assertAlmostEqual(far, math.sqrt(26))
        self.assertLess(cam.frame((0, 0, 2.5))[1], 0.5)      # higher in the room is higher in the picture
        self.assertIsNone(cam.frame((0, -6, 1.5)))

    def test_known_directions(self):
        cam = fm.Camera((0, -5), 1.5, (0, 0, 1.5), 35, (1280, 720))
        for facing, seen in ((180, 0), (90, 90), (270, -90), (0, 180), (135, 45), (225, -45)):
            self.assertAlmostEqual(abs(fm.wrap(cam.view_angle((0, 0), facing) - seen)), 0, places=6)

    def test_there_and_back(self):
        rng = random.Random(4)
        for _ in range(400):
            size = rng.choice([(1280, 720), (720, 1280), (1280, 544)])
            cam = fm.Camera((rng.uniform(-5, 5), rng.uniform(-5, 5)), rng.uniform(0.4, 4), (rng.uniform(6, 9), rng.uniform(6, 9), rng.uniform(0, 2)), rng.uniform(16, 85), size)
            p, z = (rng.uniform(-9, 14), rng.uniform(-9, 14)), rng.uniform(0, 0.3)
            seen = cam.frame(p + (z,))
            if not seen or seen[2] > 25 or cam.up < 0.6:
                continue
            q = cam.floor_point(seen[0], seen[1], z)
            self.assertLess(math.dist(p, q), 1e-4)
            facing = rng.uniform(0, 360)
            self.assertAlmostEqual(abs(fm.wrap(cam.facing_from_view(p, cam.view_angle(p, facing)) - facing)), 0, places=6)

    def test_directions_from_above(self):
        """Seen from high up, a step on the map must point the way the words say, for a camera at any angle."""
        rng, high = random.Random(9), 0
        for _ in range(600):
            cam = fm.Camera((rng.uniform(-2, 2), rng.uniform(-2, 2)), rng.uniform(3, 9), (rng.uniform(-2, 2) + 0.1, rng.uniform(-2, 2), 0), 24, (1280, 720))
            p, facing = (rng.uniform(-3, 3), rng.uniform(-3, 3), 0.8), rng.uniform(0, 360)
            a, way = cam.frame(p), fm.heading(facing)
            if not a or not cam.above(p) or not (0 < a[0] < 1 and 0 < a[1] < 1):
                continue
            b, high = cam.frame((p[0] + way[0] * 0.01, p[1] + way[1] * 0.01, 0.8)), high + 1
            right, down = (b[0] - a[0]) * 16, (b[1] - a[1]) * 9
            self.assertAlmostEqual(fm.wrap(cam.view_angle(p, facing) - math.degrees(math.atan2(right, down))), 0, delta=1)
            self.assertAlmostEqual(fm.wrap(cam.facing_from_view(p, cam.view_angle(p, facing)) - facing), 0, places=5)
        self.assertGreater(high, 150)

    def test_nothing_above_the_horizon(self):
        cam = fm.Camera((0, -5), 1.5, (0, 0, 1.5), 35, (1280, 720))
        with self.assertRaises(fm.Problem):
            cam.floor_point(0.5, 0.3)


class CarryTests(unittest.TestCase):
    def test_what_is_not_mentioned_stays(self):
        s = two(end={"mara": {"at": [2.5, 3], "facing": "tom", "pose": "kneel"}})
        a, b = s.clips[0].end["mara"], s.clips[1].start["mara"]
        self.assertEqual((a["at"], a["facing"], a["pose"]), (b["at"], b["facing"], b["pose"]))
        self.assertAlmostEqual(a["facing"], fm.bearing((2.5, 3), (4, 2)))
        self.assertEqual(s.clips[1].start["tom"]["at"], (4, 2))
        self.assertEqual(s.check(), [])

    def test_facing_a_person_does_not_follow_them(self):
        s = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": "tom"}, "tom": {"at": [4, 2], "facing": 0}}, "end": {"tom": {"at": [2, 4]}}}]))
        self.assertEqual(s.clips[0].end["mara"]["facing"], 90)

    def test_facing_a_point(self):
        self.assertAlmostEqual(two(start={"mara": {"facing": [5, 5]}}, jump="x").clips[1].start["mara"]["facing"], 45)

    def test_a_look_does_follow(self):
        s = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 0, "look": "tom"}, "tom": {"at": [4, 2], "facing": 0}}, "end": {"tom": {"at": [2, 4]}}}]))
        self.assertEqual(s.clips[0].start["mara"]["targets"]["head"][:2], (4, 2))
        self.assertEqual(s.clips[0].end["mara"]["targets"]["head"][:2], (2, 4))

    def test_a_look_into_the_camera_does_not_turn_the_head_at_a_cut(self):
        start = {"mara": {"at": [3, 2], "facing": 180, "look": "camera"}}
        side = {"at": [9, 2], "aim": [3, 2]}
        for camera, words in ((dict(CAM, lens=60), "Looking at the camera."), (side, "The face is turned toward frame left.")):
            s = fm.Scene(scene([{"camera": CAM, "start": start}, {"camera": camera}, {}]))
            for i in (1, 2):
                self.assertEqual(s.clips[i].start["mara"]["targets"]["head"], (3.0, -3.0, 1.5))
                self.assertIn(words, fm.prompt(s, i))
        s = fm.Scene(scene([{"camera": CAM, "start": start}, {"camera": side, "end": {"mara": {"facing": "camera"}}}]))
        self.assertEqual(s.clips[1].end["mara"]["arrows"], {})      # turning round frees the head

    def test_leaving_and_coming_in(self):
        s = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 0}, "tom": {"at": [4, 2], "facing": 0}}, "end": {"tom": None}},
                            {"end": {"tom": {"at": [5, 2], "facing": 270}}}]))
        self.assertEqual(sorted(s.clips[0].end), ["mara"])
        self.assertEqual(s.check(), [])
        self.assertIn("Tom has left", fm.prompt(s, 0))
        self.assertIn("Tom is not here yet", fm.prompt(s, 1))

    def test_beats_are_steps_between(self):
        s = fm.Scene(scene([{"seconds": 6, "camera": CAM, "start": {"mara": {"at": [1, 2], "facing": 90}}, "beats": [{"t": 2, "mara": {"at": [2, 2]}}, {"t": 4, "mara": {"pose": "crouch"}}],
                             "end": {"mara": {"at": [3, 2]}}}]))
        self.assertEqual([t for t, _ in s.clips[0].keys], [0, 2, 4, 6])
        self.assertEqual(s.clips[0].end["mara"]["pose"], "crouch")
        self.assertIn("At 2 seconds:", fm.prompt(s, 0))

    def test_sitting_and_lying_find_what_carries_them(self):
        s = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [1, 2], "facing": 90, "pose": "sit"}, "tom": {"at": [5, 2], "head_to": "north", "pose": "lie_back"}}}],
                           things={"sofa": {"at": [1, 2], "size": [1, 2], "height": 0.45}, "bed": {"at": [5, 2], "size": [1.6, 2.2], "height": 0.5}}))
        st = s.clips[0].start
        self.assertEqual((st["mara"]["on"], st["tom"]["on"]), ("sofa", "bed"))
        self.assertEqual(s.rest(st["tom"]), 0.5)
        self.assertEqual(s.check(), [])


    def test_what_carries_people(self):
        """A lamp above a bed carries nobody, a chair may stand on a stage, and on: null means under the table."""
        things = {"lamp": {"at": [1, 1], "base": 2.2, "height": 0.3}, "bed": {"at": [1, 1], "size": [2, 1.4], "height": 0.5}, "stage": {"at": [4, 3], "size": [3, 2], "height": 0.9},
                  "chair": {"at": [4, 3], "size": [0.5, 0.5], "base": 0.9, "height": 0.9, "seat": 0.45}, "seat": {"at": [5, 1], "size": [0.5, 0.5], "height": 0.45}, "table": {"at": [5, 1.2], "size": [1.6, 0.9], "height": 0.75}}
        lying = {"at": [1, 1], "pose": "lie_back", "head_to": "west"}
        for state, on, rest in ((lying, "bed", 0.5), ({"at": [4, 3], "facing": 0, "pose": "sit"}, "chair", 0.9), ({"at": [4, 3], "facing": 0, "pose": "sit", "on": "stage"}, "chair", 0.9), ({"at": [5, 1], "facing": 0, "pose": "sit"}, "seat", 0),
                                (dict(lying, at=[5, 1.3]), "table", 0.75), (dict(lying, at=[5, 1.3], on=None), None, 0), ({"at": [4, 3], "facing": 0}, None, 0), ({"at": [4, 3], "facing": 0, "on": "stage"}, "stage", 0.9)):
            s = fm.Scene(scene([{"camera": CAM, "start": {"mara": state}}], things=things))
            st = s.clips[0].start["mara"]
            self.assertEqual((st["on"], s.rest(st)), (on, rest), state)

    def test_a_new_pose_keeps_the_stage(self):
        s = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [3, 2], "facing": 0, "on": "stage"}}, "end": {"mara": {"pose": "kneel"}}}, {"end": {"mara": {"at": [1, 1]}}}], things={"stage": {"at": [3, 2], "size": [2, 1], "height": 0.8}}))
        self.assertEqual([s.rest(st["mara"]) for st in (s.clips[0].end, s.clips[1].start, s.clips[1].end)], [0.8, 0.8, 0])

    def test_facing_the_camera_while_it_moves(self):
        s = fm.Scene(scene([{"seconds": 4, "camera": {"at": [3, -2], "aim": [3, 3]}, "camera_end": {"at": [8, 3]}, "start": {"mara": {"at": [3, 3], "facing": "camera"}}, "beats": [{"t": 3, "mara": {"facing": "camera"}}], "end": {"mara": {"facing": "camera"}}}]))
        self.assertEqual([round(st["mara"]["facing"]) for _, st in s.clips[0].keys], [180, round(fm.bearing((3, 3), (6.75, 1.75))), 90])

    def test_null_counts_as_left_out(self):
        data = scene([{"id": None, "action": None, "camera": None, "camera_end": None, "beats": None, "seen": None, "start": {"mara": {"at": [2, 2], "facing": 0}}}], things={"box": {"at": [1, 1], "label": None}}, frame=None, place={"name": None, "look": None})
        data["people"]["mara"] = {"name": None, "look": None}
        s = fm.Scene(data)
        self.assertNotIn("None", fm.prompt(s, 0) + fm.short(s, 0) + s.clips[0].id + s.things["box"]["label"])


class CameraHoldsStillTests(unittest.TestCase):
    def test_a_fall_does_not_tilt_the_camera(self):
        for cam in ({"at": [3, -3]}, {"at": [3, -3], "aim": [3, 2]}):
            s = fm.Scene(scene([{"camera": cam, "start": {"mara": {"at": [2, 2], "facing": 90}}, "end": {"mara": {"at": [4, 2], "pose": "lie_back"}}}, {}]))
            self.assertTrue(s.clips[0].cam_start.same_as(s.clips[0].cam_end))
            self.assertTrue(s.clips[0].cam_end.same_as(s.clips[1].cam_start))

    def test_aimed_at_a_name_follows_them(self):
        s = fm.Scene(scene([{"seconds": 4, "camera": {"at": [3, -3], "aim": "mara"}, "start": {"mara": {"at": [1, 2], "facing": 90}},
                             "beats": [{"t": 1, "mara": {"at": [4, 2]}}], "end": {"mara": {"at": [5, 2]}}}]))
        c = s.clips[0]
        for t, x in ((0, 1), (0.5, 2.5), (1, 4), (4, 5)):
            self.assertAlmostEqual(fm.blend(s, c, t).aim[0], x)

    def test_camera_move(self):
        s = fm.Scene(scene([{"seconds": 4, "camera": CAM, "camera_end": {"at": [1, -3]}, "start": {"mara": {"at": [3, 2], "facing": 90}}}, {}]))
        c = s.clips[0]
        self.assertAlmostEqual(fm.blend(s, c, 2).at[0], 2)
        self.assertIn("The camera moves", fm.prompt(s, 0))
        self.assertEqual(s.clips[1].cam_start.at, (1, -3))


class JumpTests(unittest.TestCase):
    def words(self, s, level="JUMP"):
        return " | ".join(t for kind, _, t in s.check() if kind == level)

    def test_each_kind_of_jump(self):
        for start, word in (({"mara": {"at": [2.6, 2]}}, "Mara jumps 0.6 m"), ({"mara": {"facing": 180}}, "Mara turns 90 degrees"),
                            ({"mara": {"pose": "sit_floor"}}, "changes from standing to sitting on the floor"), ({"tom": None}, "Tom vanishes")):
            s = two(start=start)
            self.assertIn(word, self.words(s))
            self.assertEqual(len([k for k in s.check() if k[0] == "JUMP"]), 1)
            self.assertEqual(self.words(two(start=start, jump="next morning")), "")
        s = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 0}}}, {"start": {"tom": {"at": [4, 2], "facing": 0}}}]))
        self.assertIn("Tom appears from nowhere", self.words(s))
        rolled = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [2, 2], "pose": "lie_front", "head_to": "east"}}}, {"start": {"mara": {"pose": "lie_back", "head_to": "east"}}}]))
        self.assertEqual(self.words(rolled), "Mara changes from lying face down to lying on the back, face up between clip 1 and clip 2.")     # the head is still at the same end

    def test_a_jump_in_height(self):
        up = {"mara": {"lift": 1.5}}
        self.assertIn("Mara is suddenly 1.5 m lower", " ".join(t for _, _, t in two(end=up, start={"mara": {"lift": 0}}).check()))
        self.assertEqual([t for _, _, t in two(end=up).check() if "suddenly" in t], [])
        hop = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 90}}, "beats": [{"t": 1, "mara": {"lift": 0.8}}], "end": {"mara": {"lift": 0}}}]))
        self.assertIn("in the air, 0.8 m above the floor", fm.prompt(hop, 0))
        self.assertIn("They move from the opening frame, through the moments below, to the final frame.", fm.prompt(hop, 0))
        self.assertFalse(fm.same_states(hop.clips[0].keys[0][1], hop.clips[0].keys[1][1]))
        self.assertEqual(hop.clips[0].end["mara"]["lift"], 0)

    def test_somebody_new_at_a_cut(self):
        """Nobody misses a person at a place that the last picture did not show. In plain sight, they come from nowhere."""
        for at, camera2, word in (([8, 2], None, ""), ([4, 2], None, "Tom appears from nowhere"), ([4, -4], {"at": [3, 4], "up": 1.5, "aim": [3, -3]}, "")):
            second = dict({"start": {"tom": {"at": at, "facing": 270}}}, **({"camera": camera2} if camera2 else {}))
            s = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 0}}}, second], place={"width": 9, "depth": 9}))
            self.assertEqual(self.words(s)[:len(word) or None], word)
        away = {"at": [2, -3], "up": 1.5, "aim": [-3, 2], "lens": 50}
        self.assertEqual(self.words(two(start={"tom": None}, camera2=away)), "")       # and nobody misses Tom where the new picture does not look
        self.assertIn("Tom vanishes between clip 1 and clip 2: the first picture of clip 2 shows their place without them.", self.words(two(start={"tom": None})))

    def test_a_beat_in_the_middle_of_a_walk(self):
        """Only the place is given: they face the way they go on, and do not spin back to where they looked before."""
        def walk(beat, end=(5, 3), **more):
            return fm.Scene(scene([{"seconds": 6, "camera": CAM, "start": {"mara": {"at": [1, 3], "facing": 270}}, "beats": [{"t": 3, "mara": beat}], "end": {"mara": dict({"at": list(end)}, **more)}}]))
        for beat, facing in (({"at": [3, 1]}, 45), ({"at": [3, 1], "facing": 10}, 10), ({"at": [3, 1], "keep_facing": True}, 270), ({"pose": "crouch"}, 270), ({"at": [1.2, 3]}, 270)):
            self.assertAlmostEqual(walk(beat).clips[0].keys[1][1]["mara"]["facing"], facing, msg=beat)
        self.assertEqual(walk({"at": [3, 1]}, facing=90).check(), [])
        forgot = self.words(fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [1, 3], "facing": 270}}, "end": {"mara": {"at": [5, 3]}}}])), "LOOK")
        self.assertIn("Mara goes 4.0 m, but still faces the old way at the end, because no facing is given.", forgot)
        for given in ({"facing": 90}, {"keep_facing": True}, {"at": [1.2, 3]}, {"pose": "lie_back"}):
            s = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [1, 3], "facing": 270}}, "end": {"mara": dict({"at": [5, 3]}, **given)}}]))
            self.assertNotIn("the old way", self.words(s, "LOOK"), given)

    def test_lift_stays_until_it_is_changed(self):
        s = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 90, "lift": 1.2}}, "end": {"mara": {"pose": "crouch"}}}, {"end": {"mara": {"lift": 0}}}]))
        self.assertEqual([c.end["mara"]["lift"] for c in s.clips], [1.2, 0])
        self.assertIn("Mara is still 1.2 m in the air at the end, because lift stays", self.words(s, "LOOK"))

    def test_a_look_that_changes_at_a_cut(self):
        for look, jumps in (("tom", False), ("door", True), (None, True)):
            s = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 0, "look": "tom"}, "tom": {"at": [4, 2], "facing": 270}}}, {"start": {"mara": {"look": look}}}], things={"door": {"at": [0.2, 2]}}))
            self.assertEqual("Mara turns the head by" in self.words(s), jumps, look)

    def test_only_those_who_did_not_jump_are_said_to_be_the_same(self):
        s = two(start={"mara": {"at": [3.5, 2]}})
        self.assertIn("In the opening frame, Tom: same place", fm.prompt(s, 1))
        self.assertIn("In the opening frame, Mara and Tom: same place", fm.prompt(two(), 1))
        new = {"at": [2, -3], "aim": [3, 2]}
        self.assertIn("The camera angle is new, but Tom has not moved or turned since that frame.", fm.prompt(two(start={"mara": {"at": [3.5, 2]}}, camera2=new), 1))
        self.assertIn("Only the camera angle is new. Nobody has moved or turned since that frame.", fm.prompt(two(camera2=new), 1))

    def test_small_drift_is_fine(self):
        self.assertEqual(self.words(two(start={"mara": {"at": [2.25, 2], "facing": 105}})), "")
        self.assertIn("jumps", self.words(two(start={"mara": {"at": [2.35, 2]}})))
        self.assertIn("turns", self.words(two(start={"mara": {"facing": 112}})))
        self.assertEqual(self.words(fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 355}}}, {"start": {"mara": {"facing": 5}}}]))), "")

    def test_camera_on_the_other_side(self):
        text = self.words(two(camera2=dict(CAM, at=[3, 7])), "LOOK")
        self.assertIn("Mara and Tom swap sides", text)
        self.assertIn("Mara has not turned, but faces frame right at the end of clip 1 and frame left", text)
        self.assertEqual(self.words(two(camera2=dict(CAM, at=[1.5, -3])), "LOOK"), "")
        lying = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [3, 2], "pose": "lie_back", "head_to": "west"}}}, {"camera": dict(CAM, at=[3, 7])}]))
        self.assertIn("Mara has not turned, but the head points to frame left at the end of clip 1 and frame right", self.words(lying, "LOOK"))

    def test_advice(self):
        far = fm.Scene(scene([{"seconds": 1, "camera": CAM, "start": {"mara": {"at": [0.5, 2], "facing": 90}}, "end": {"mara": {"at": [5.5, 2]}}}]))
        self.assertIn("has to cover 5.0 m in 1.0 seconds", self.words(far, "LOOK"))
        lying = {"mara": {"at": [2, 2], "pose": "lie_back", "head_to": "west"}, "tom": {"at": [2.7, 2.05], "facing": 270, "pose": "kneel"}}
        self.assertIn("Mara and Tom overlap", self.words(fm.Scene(scene([{"camera": CAM, "start": lying}])), "LOOK"))
        lying["tom"]["at"] = [2, 1.5]
        self.assertNotIn("overlap", self.words(fm.Scene(scene([{"camera": CAM, "start": lying}])), "LOOK"))
        nobody = fm.Scene(scene([{"camera": dict(CAM, aim=[3, -9]), "start": {"mara": {"at": [2, 2], "facing": 0}}}]))
        self.assertIn("the camera sees nobody", self.words(nobody, "LOOK"))
        close = fm.Scene(scene([{"camera": {"at": [2, 0.8], "up": 1.55, "aim": "mara", "aim_up": 1.6, "lens": 50}, "start": {"mara": {"at": [2, 2], "facing": 180}}}]))
        self.assertEqual(self.words(close, "LOOK"), "")
        legs = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [-0.4, 2], "pose": "lie_back", "facing": 90}}}], place={"width": 9}))
        self.assertNotIn("sees nobody", self.words(legs, "LOOK"))
        twins = fm.Scene(scene([{"camera": CAM, "start": lying}], people={"mara": {"color": "#d1495b"}, "tom": {"color": "#cc3344"}}))
        self.assertIn("Mara and Tom are both red", self.words(twins, "LOOK"))
        inside = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [3, 3], "facing": 0}}}], things={"table": {"at": [3, 3], "size": [1, 1]}}))
        self.assertIn("inside the table", self.words(inside, "LOOK"))
        neck = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 270, "look": "tom"}, "tom": {"at": [4, 2], "facing": 270}}}]))
        self.assertIn("Mara faces away from Tom", self.words(neck, "LOOK"))
        for seat, stuck in (({}, True), ({"seat": 0.6}, False)):       # with seats there is room inside the van, for people and for a camera
            van = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [3, 3], "facing": 0}}}], things={"van": dict({"at": [3, -3], "size": [2, 4], "height": 2}, **seat)}))
            self.assertEqual("the camera is inside the van at the start. Move it." in self.words(van, "LOOK"), stuck)
        bed = {"bed": {"at": [3, 3], "size": [2, 1.8], "height": 0.5}}
        for state, far_back in (({"at": [3, 3], "facing": 180, "pose": "sit"}, True), ({"at": [3, 2.3], "facing": 180, "pose": "sit"}, False), ({"at": [3, 3], "facing": 180, "pose": "sit_floor"}, False)):
            self.assertEqual("that the legs are inside it" in self.words(fm.Scene(scene([{"camera": CAM, "start": {"mara": state}}], things=bed)), "LOOK"), far_back)
        arrows = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [3, 3], "facing": 0, "arrows": {"left_arm": [0, 1, 0]}}}}, {}, {}]))
        self.assertEqual([(i, "has arrows" in t) for _, i, t in arrows.check()], [("1", True)])      # said once, not for every clip
        table = {"table": {"at": [3, 2.5], "size": [1, 1]}}
        for end, through in (([5, 2.5], True), ([1, 4], False), ([2, 2.5], False)):
            s = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [1, 2.5], "facing": 90}}, "end": {"mara": {"at": end}}}], things=table))
            self.assertEqual("Mara goes straight through the table" in self.words(s, "LOOK"), through)
        for pose, hidden in (("stand", False), ("sit_floor", True)):
            s = fm.Scene(scene([{"camera": dict(CAM, up=1.1), "start": {"mara": {"at": [3, 3.5], "facing": 180, "pose": pose}}}], things=table))
            self.assertEqual("Mara cannot be seen at the start: hidden behind the table" in self.words(s, "LOOK"), hidden)


class WordingTests(unittest.TestCase):
    def test_all_directions(self):
        s = two()
        cam = fm.Camera((2, -4), 1.5, (2, 2, 1), 35, (1280, 720))
        for facing, words in ((180, "facing the camera"), (90, "in profile, facing frame right"), (270, "in profile, facing frame left"), (0, "back to the camera"),
                              (135, "three-quarter view, turned toward frame right"), (315, "facing away toward frame left")):
            text = fm.describe(s, cam, "mara", dict(s.clips[0].start["mara"], facing=facing))
            self.assertIn(words, text)
            self.assertIn("4.0 m from the camera" if facing == 180 else words, fm.describe(s, fm.Camera((2, -2), 1.5, (2, 2, 1), 24, (1280, 720)), "mara", dict(s.clips[0].start["mara"], facing=facing)))
        self.assertIn("The right side of the body is toward the camera", fm.describe(s, cam, "mara", dict(s.clips[0].start["mara"], facing=90)))

    def test_from_above(self):
        """The camera hangs over the middle. Mara stands below the middle of the picture, where a plain compass sum would swap left and right."""
        cam = {"at": [3, 2.8], "up": 5, "aim": [3, 3], "aim_up": 0, "lens": 28}
        for state, words in (({"at": [3, 2], "facing": "east"}, "seen from above, facing frame right."), ({"at": [3, 4], "facing": "east"}, "seen from above, facing frame right."), ({"at": [3, 2], "facing": "south"}, "facing the bottom of the picture."),
                             ({"at": [3, 4], "facing": "northwest"}, "facing the top left of the picture."), ({"at": [3, 2], "pose": "lie_back", "head_to": "east"}, "head pointing toward frame right, feet pointing toward frame left.")):
            s = fm.Scene(scene([{"camera": cam, "start": {"mara": state}}]))
            self.assertIn(words, fm.prompt(s, 0))
            self.assertNotIn("side of the body is toward the camera", fm.prompt(s, 0))

    def test_lying_down_from_two_cameras(self):
        clips = [{"camera": CAM, "start": {"mara": {"at": [3, 2], "pose": "lie_back", "head_to": "west"}}}, {"camera": {"at": [-3, 2], "aim": [3, 2]}}]
        s = fm.Scene(scene(clips))
        self.assertIn("Lying on the back, face up, head pointing toward frame left, feet pointing toward frame right", fm.prompt(s, 0))
        self.assertIn("head pointing toward the camera, feet pointing away from the camera", fm.prompt(s, 1))
        self.assertIn("Only the camera angle is new", fm.prompt(s, 1))

    def test_hidden_parts(self):
        def at(y, **more):
            s = fm.Scene(scene([{"camera": CAM, "start": {"mara": dict({"at": [3, y], "facing": 180}, **more)}}], things={"counter": {"at": [3, 3], "size": [4, 0.5], "height": 1.0}}))
            return fm.describe(s, s.clips[0].cam_start, "mara", s.clips[0].start["mara"])
        self.assertIn("body from the waist down hidden behind the counter", at(3.8))
        self.assertIn("whole body in frame", at(2.2))
        self.assertIn("hidden behind the counter", at(3.8, pose="lie_back"))

    def test_a_sofa_back_hides_from_behind_only(self):
        sofa = {"sofa": {"at": [3, 2.5], "size": [2, 0.9], "height": 0.95, "seat": 0.45, "turn": 180}}
        for y, hidden in ((-3, False), (7, True)):
            s = fm.Scene(scene([{"camera": dict(CAM, at=[3, y]), "start": {"mara": {"at": [3, 2.4], "facing": 180, "pose": "sit"}}}], things=sofa))
            c = s.clips[0]
            self.assertEqual(s.seat(c.start["mara"]), 0.45)
            self.assertEqual("hidden behind the sofa" in fm.prompt(s, 0).split("FINAL")[0], hidden)
            cv, (x, yy, _) = fm.draw_view(s, c.cam_start, c.start), c.cam_start.frame((3, 2.4, 0.7))
            o = (int(yy * s.size[1]) * s.size[0] + int(x * s.size[0])) * 3
            self.assertEqual(tuple(cv.b[o:o + 3]) == s.people["mara"]["color"], not hidden)

    def test_a_window_the_camera_looks_through_is_left_out(self):
        window, start = {"window": {"at": [3, 0.05], "size": [2, 0.1], "base": 0.5, "height": 1.6}}, {"mara": {"at": [3, 2], "facing": 180}}
        for walls, in_the_way in ((2.6, False), (0, True)):
            s = fm.Scene(scene([{"camera": CAM, "start": start}], things=window, place={"width": 6, "depth": 5, "walls": walls}))
            c = s.clips[0]
            self.assertEqual("window" in fm.prompt(s, 0), in_the_way)
            cv, (x, y, _) = fm.draw_view(s, c.cam_start, c.start), c.cam_start.frame((3, 2, 0.9))
            o = (int(y * s.size[1]) * s.size[0] + int(x * s.size[0])) * 3
            self.assertEqual(tuple(cv.b[o:o + 3]) != s.people["mara"]["color"], in_the_way)

    def test_people_hide_people(self):
        for tom, hidden, words in (([3, 0], True, "- Mara: hidden behind Tom. Do not show Mara."), ([3, 1.6], False, "mostly hidden behind Tom"), ([3.9, 1.6], False, "whole body in frame")):
            s = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [3, 3.4], "facing": 0}, "tom": {"at": tom, "facing": 0}}}]))
            self.assertIn(words, fm.prompt(s, 0).split("- Tom")[0])
            self.assertEqual("Mara is hidden behind Tom" in fm.short(s, 0), hidden)
            self.assertEqual(any("Mara cannot be seen at the start: hidden behind Tom" in t for _, _, t in s.check()), hidden)
            self.assertNotIn("hidden behind Mara", fm.prompt(s, 0))

    def test_the_place_is_in_every_prompt(self):
        s = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [3, 2], "facing": 0}}}, {}], place={"name": "Street", "look": "night, wet asphalt."}))
        for i in (0, 1):
            self.assertIn("\nStreet: night, wet asphalt.\n", fm.prompt(s, i))
            self.assertTrue(fm.short(s, i).startswith("Street: night, wet asphalt.\n"))
        self.assertNotIn("Place", fm.prompt(two(), 0))

    def test_cut_off_at_the_sides(self):
        cam = fm.Camera((3, -3), 1.5, (3, 2, 0.9), 28, (1280, 720))
        s = two()
        for x, words in ((3, "whole body in frame"), (-0.05, "partly cut off by the left edge"), (6.05, "partly cut off by the right edge")):
            self.assertEqual(fm.look(s, cam, "mara", dict(s.clips[0].start["mara"], at=(x, 2.0), facing=180)).crop(), words)
        half = 4 * 18 / 28 * 9 / 16        # a level camera 4 m away shows this much above and below its own height
        for low, words in ((-0.2, "whole body in frame"), (0.2, "cut off at the shins"), (0.7, "cut off at the thighs"), (1.0, "cut off at the waist"), (1.25, "head and shoulders only"), (1.5, "only the head in frame")):
            cam = fm.Camera((2, -2), low + half, (2, 2, low + half), 28, (1280, 720))
            self.assertEqual(fm.look(s, cam, "mara", s.clips[0].start["mara"]).crop(), words, low)
        lying = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [0.3, 2], "pose": "lie_back", "head_to": "west"}}}]))
        self.assertIn("head out of frame", fm.prompt(lying, 0))

    def test_only_a_part_is_in_the_picture(self):
        lying = lambda facing: fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [-0.4 if facing == 90 else -0.75, 2], "pose": "lie_back", "facing": facing}}}]))
        for facing, part in ((90, "lower legs"), (270, "head and shoulders")):
            text = fm.prompt(lying(facing), 0)
            self.assertIn("mostly out of frame to the left. Only the %s can be seen. Lying on the back" % part, text)
            self.assertNotIn("Do not show", text)
            self.assertIn("mostly out of frame, only the %s showing" % part, fm.short(lying(facing), 0))
        s = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [3, 2], "facing": 0}, "tom": {"at": [6.32, 2], "facing": 270}}}], place={"width": 9}))
        self.assertEqual([t for _, _, t in s.check()], ["only the edge of Tom shows in the picture at the %s. Move the person or the camera a little, so that they are clearly in or out." % w for w in ("start", "end")])
        s = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [3, 2], "facing": 0}, "tom": {"at": [7, 2], "facing": 270}}}], place={"width": 9}))
        self.assertEqual(s.check(), [])
        self.assertIn("Do not show Tom.", fm.prompt(s, 0))

    def test_over_the_shoulder_in_an_upright_picture(self):
        """Close to the camera and cut off by the frame, but nobody would call this mostly out of the picture."""
        s = fm.Scene(scene([{"camera": {"at": [3.35, -0.9], "up": 1.6, "aim": "tom", "lens": 35}, "start": {"mara": {"at": [3, 0], "facing": 0}, "tom": {"at": [3, 2.2], "facing": 180}}}], frame="9:16"))
        self.assertRegex(fm.prompt(s, 0), r"- Mara: .* of (frame|centre) \(\d+% across from the left\), 1\.\d m from the camera, cut off at the waist, half cut off by the left edge\. Standing")
        self.assertNotIn("mostly out", fm.prompt(s, 0) + fm.short(s, 0) + str(s.check()))

    def test_on_under_in_and_next_to(self):
        things = {"rug": {"at": [1.5, 2], "size": [2, 2], "height": 0.02}, "door": {"at": [3.6, 2], "size": [0.9, 0.2], "height": 2.1, "solid": False}, "lamp": {"at": [1.5, 4], "size": [0.6, 0.6], "base": 2.2, "height": 0.3},
                  "table": {"at": [5, 4], "size": [2, 1.6], "base": 0.7, "height": 0.05}}
        for state, words in (({"at": [1.5, 2]}, "On the rug."), ({"at": [1.5, 0.6]}, "Next to the rug."), ({"at": [3.6, 2]}, "In the door."), ({"at": [1.5, 4]}, "Under the lamp."), ({"at": [5, 4], "pose": "lie_back", "on": None}, "Under the table."), ({"at": [5, 3]}, "Next to the table.")):
            s = fm.Scene(scene([{"camera": dict(CAM, up=0.6, aim_up=0.6), "start": {"mara": dict({"facing": 90}, **state)}}], things=things))
            self.assertIn(" " + words, fm.describe(s, s.clips[0].cam_start, "mara", s.clips[0].start["mara"]))
        rug = {"rug": dict(things["rug"], at=[5, 4]), "table": things["table"]}
        s = fm.Scene(scene([{"camera": dict(CAM, up=3), "start": {"mara": {"at": [5, 4], "facing": 90, "on": "table"}}}], things=rug))
        self.assertNotIn("rug", fm.describe(s, s.clips[0].cam_start, "mara", s.clips[0].start["mara"]))      # she is on the table, not on the rug under it

    def test_an_arm_that_points_at_a_name(self):
        s = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 90, "look": "tom", "arrows": {"right_arm": "tom"}}, "tom": {"at": [4, 2], "facing": 270}}}]))
        self.assertIn("Looking at Tom. Mara's own right arm points at Tom.", fm.prompt(s, 0).replace("Mara's own right arm points at Tom. Looking at Tom.", "Looking at Tom. Mara's own right arm points at Tom."))
        self.assertIn("own right arm pointing at Tom", fm.short(s, 0))
        self.assertEqual(s.check(), [])

    def test_out_of_frame(self):
        s = fm.Scene(scene([{"camera": dict(CAM, lens=85), "start": {"mara": {"at": [0.2, 2], "facing": 0}, "tom": {"at": [3, 2], "facing": 0}}}]))
        self.assertIn("Mara: out of frame to the left. Do not show Mara.", fm.prompt(s, 0))
        self.assertIn("Mara is out of frame", fm.short(s, 0))

    def test_long_and_short_agree(self):
        """Somebody who is not in the picture is in none of the lists."""
        s = fm.Scene(scene([{"camera": dict(CAM, at=[3, -1], up=1.4, aim=[3, 3], lens=35), "start": {"mara": {"at": [3, 1], "pose": "lie_back", "head_to": "north"}, "tom": {"at": [3.6, 3], "facing": 180}}}]))
        self.assertIn("Do not show Mara.", fm.prompt(s, 0))
        self.assertIn("Mara is out of frame", fm.short(s, 0))
        self.assertNotIn("Nearest", fm.prompt(s, 0))

    def test_distance_is_the_real_distance(self):
        """Wide lens, Mara far to the side: she is farther away than Tom, although not farther along the camera's axis."""
        s = fm.Scene(scene([{"camera": {"at": [3, 0], "aim": [3, 3], "aim_up": 1, "lens": 14}, "start": {"mara": {"at": [6.2, 3], "facing": 0}, "tom": {"at": [3, 3.6], "facing": 0}}}], place={"width": 8, "depth": 5}))
        self.assertIn("Nearest to the camera first: Tom, Mara.", fm.prompt(s, 0))
        self.assertAlmostEqual(fm.numbers(s, 0)["start"]["mara"]["metres_from_camera"], 4.4, delta=0.1)

    def test_high_seats(self):
        """On a bar stool the head is where the seat puts it, in the numbers and in the picture."""
        for height in (0.45, 0.8, 1.2):
            s = fm.Scene(scene([{"camera": dict(CAM, aim_up=1.2), "start": {"mara": {"at": [3, 2], "facing": 180, "pose": "sit"}}}], things={"stool": {"at": [3, 2], "size": [0.4, 0.4], "height": height}}))
            c = s.clips[0]
            _, y, _ = c.cam_start.frame((3, 2, height + 0.52 * 1.7))
            self.assertAlmostEqual(fm.numbers(s, 0)["start"]["mara"]["head_top"][1], y, delta=0.015)
            cv, face = fm.draw_view(s, c.cam_start, c.start), c.cam_start.frame((3, 2, height + 0.545 * 1.7 - 0.115))
            o = (int(face[1] * s.size[1]) * s.size[0] + int(face[0] * s.size[0])) * 3
            self.assertGreater(cv.b[o], 200)        # her face, not the wall and not her red body

    def test_colour_names_are_all_different(self):
        names = [fm.colour_name(fm.rgb(c)) for c in fm.COLOURS]
        self.assertEqual(len(set(names)), len(names), names)

    def test_short_text_is_short(self):
        s = fm.Scene(fm.STARTER)
        for i in (0, 1):
            self.assertLess(len(fm.short(s, i)), 500)


class PictureTests(unittest.TestCase):
    """Do the pictures show what the numbers say?"""

    def test_people_are_where_the_numbers_say(self):
        rng = random.Random(8)
        for frame in ("16:9", "9:16", "1:1"):
            for _ in range(4):
                who = {"mara": {"at": [rng.uniform(1.5, 2.6), rng.uniform(1, 4)], "facing": rng.uniform(0, 360)}, "tom": {"at": [rng.uniform(3.4, 4.5), rng.uniform(1, 4)], "facing": rng.uniform(0, 360)}}
                s = fm.Scene(scene([{"camera": dict(CAM, at=[3, -5]), "start": who}], frame=frame))
                c = s.clips[0]
                cv = fm.draw_view(s, c.cam_start, c.start)
                w, h = s.size
                for k, st in c.start.items():
                    x, y, _ = c.cam_start.frame(st["at"] + (0.8,))
                    o = (int(y * h) * w + int(x * w)) * 3
                    self.assertEqual(tuple(cv.b[o:o + 3]), s.people[k]["color"], (frame, k))

    def test_a_low_camera_does_not_see_the_top_of_a_stage(self):
        """Somebody stands or lies on a stage that is higher than the camera: its front hides their feet and the mark on the floor."""
        stage = {"stage": {"at": [3, 3], "size": [4, 2], "height": 0.9, "color": "#808080"}}
        for pose in ("stand", "lie_back"):
            s = fm.Scene(scene([{"camera": dict(CAM, up=0.4), "start": {"mara": {"at": [3, 3], "facing": 90, "pose": pose, "on": "stage"}}}], things=stage))
            c = s.clips[0]
            with_her, empty = fm.draw_view(s, c.cam_start, c.start), fm.draw_view(s, c.cam_start, {})
            edge = int(c.cam_start.frame((3, 2, 0.9))[1] * s.size[1])
            row = lambda y: slice(y * s.size[0] * 3, (y + 1) * s.size[0] * 3)
            self.assertEqual([y for y in range(edge + 2, s.size[1]) if with_her.b[row(y)] != empty.b[row(y)]], [])
            self.assertNotEqual(with_her.b[row(edge - 6)], empty.b[row(edge - 6)])

    def test_somebody_right_beside_a_bed(self):
        """The bed does not cover the legs of somebody who stands or kneels right in front of it, and does cover them behind it."""
        bed = {"bed": {"at": [3, 3], "size": [2.4, 1.6], "height": 0.6}}
        for pose, camera in ((p, k) for p in ("stand", "kneel", "bend") for k in ([0, 0.5], [3, -3], [6, 0.5])):
            for y, seen in ((2.05, True), (2.12, True), (3.95, False)):
                for x in (2.2, 3.8):
                    s = fm.Scene(scene([{"camera": {"at": camera, "up": 1.3, "aim": [3, 2.6], "aim_up": 0.5, "lens": 28}, "start": {"mara": {"at": [x, y], "facing": 90, "pose": pose}}}], things=bed))
                    s.size = (320, 180)
                    c = fm.Scene.clip(s, "1")
                    c.cam_start = fm.Camera(c.cam_start.at, c.cam_start.up, c.cam_start.aim, c.cam_start.lens, s.size)
                    cv, spot = fm.draw_view(s, c.cam_start, c.start), c.cam_start.frame((x, y, 0.28))
                    o = (int(spot[1] * s.size[1]) * s.size[0] + int(spot[0] * s.size[0])) * 3
                    self.assertEqual(tuple(cv.b[o:o + 3]) == s.people["mara"]["color"], seen, (pose, camera, x, y))

    def test_front_and_back_look_different(self):
        s = two()
        cam = fm.Camera((2, -3), 1.5, (2, 2, 1), 50, (640, 360))
        def head(facing):
            cv = fm.draw_view(s, cam, {"mara": dict(s.clips[0].start["mara"], facing=facing)})
            x, y, _ = cam.frame((2, 2, 1.585))
            o = (int(y * 360 + 2) * 640 + int(x * 640)) * 3
            return sum(cv.b[o:o + 3])
        self.assertGreater(head(180), 2 * head(0))

    def test_the_nose_never_covers_an_eye(self):
        s, cam = two(), fm.Camera((2, -1.5), 1.5, (2, 2, 1.45), 50, (640, 360))
        dark = lambda cv: [o for o in range(0, len(cv.b), 3) if cv.b[o:o + 3] == b"\x14\x16\x1a"]
        for facing in (130, 150, 170, 205, 235):
            alone = fm.View(s, cam)
            alone.head((2, 2, 1.585), 0.115, fm.heading(facing) + (0.0,), s.people["mara"]["color"])
            self.assertTrue(dark(alone.cv))
            self.assertEqual(dark(alone.cv), dark(fm.draw_view(s, cam, {"mara": dict(s.clips[0].start["mara"], facing=float(facing))})), facing)

    def test_the_map_shows_both_arrows_and_no_name_covers_them(self):
        """Somebody turns round on the spot: the arrow of the start and the arrow of the end can both be seen, in any colour and any direction."""
        for colour in ("#d1495b", "#ffffff", "#f2d16b"):
            for facing in (0, 90, 200):
                sc = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [3, 3], "facing": facing}}, "end": {"mara": {"facing": facing + 180}}}], people={"mara": {"name": "Mara", "color": colour}}))
                cv, dark = fm.draw_map(sc, sc.clips[0]), fm.shade(sc.people["mara"]["color"], 0.7)
                dot = lambda x, y: tuple(cv.b[(int(round(y)) * cv.w + int(round(x))) * 3:][:3])
                k = min(1000 / 7.2, 860 / (5 + 3 + 1.2))       # the scale of this map: 6 by 5 metres, with the camera 3 m below it
                r, x, y = min(max(0.24 * k, 13), 34), (cv.w - 7.2 * k) / 2 + 3.6 * k, 46 + 2.6 * k
                for turn, solid in ((facing + 180, True), (facing, False)):
                    d = fm.heading(turn)
                    ahead, side = (d[0], -d[1]), (d[1], d[0])
                    row = [dot(x + ahead[0] * r * 1.85 + side[0] * n / 2.0, y + ahead[1] * r * 1.85 + side[1] * n / 2.0) for n in range(-40, 41)]        # across the head of the arrow
                    dim = [math.dist(c, dark) < 50 for c in row]
                    self.assertEqual((any(dim[:36]), any(dim[45:]), dim[40]), (True, True, solid), (colour, facing, solid))       # both edges, and dark or white between them

    def test_names_stay_on_the_map(self):
        """Somebody at the edge of the map with a long name: the name moves inward and is not cut off."""
        who = {"p%d" % n: {"at": at, "facing": 0} for n, at in enumerate(([0, 0], [6, 0], [0, 5], [6, 5], [3, 5]))}
        people = {k: {"name": "Bartholomew the Third"} for k in who}
        sc = fm.Scene(scene([{"camera": {"at": [3, 2], "up": 1.5, "aim": [3, 3]}, "start": who}], people=people))
        put, real = [], fm.Canvas.text
        try:
            fm.Canvas.text = lambda cv, x, y, words, size=14, colour=None, anchor="left", halo=None: put.append((x, y, words, size, cv.w, cv.h))
            fm.draw_map(sc, sc.clips[0])
        finally:
            fm.Canvas.text = real
        names = [n for n in put if n[2].startswith("Barth")]
        self.assertEqual(len(names), 5)
        for x, y, words, size, w, h in names:
            half = (size / 6.0 * 5.6 * len(words)) / 2
            self.assertTrue(half <= x <= w - half and 40 < y < h - 34, (x, y, w, h))

    def test_the_floor_arrow_does_not_come_out_behind_a_wall(self):
        for height, drawn in ((0.9, False), (0.1, True)):
            s = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [3, 2.6], "facing": 180}}}], things={"wall": {"at": [3, 2.1], "size": [3, 0.2], "height": height}}))
            view, (x, y, _) = fm.View(s, s.clips[0].cam_start), s.clips[0].cam_start.frame((3, 1.85, 0))
            view.floor_mark("mara", s.clips[0].start["mara"])
            o = (int(y * s.size[1]) * s.size[0] + int(x * s.size[0])) * 3
            self.assertEqual(tuple(view.cv.b[o:o + 3]) == fm.shade(s.people["mara"]["color"], 0.7), drawn)

    def test_nearer_thing_hides_farther_person(self):
        table = {"table": {"at": [3, 3], "size": [3, 0.5], "height": 1.2, "color": "#a9744f"}}
        for y, hidden in ((4, True), (2, False)):
            s = fm.Scene(scene([{"camera": CAM, "start": {"mara": {"at": [3, y], "facing": 0}}}], things=table))
            c = s.clips[0]
            cv = fm.draw_view(s, c.cam_start, c.start)
            x, yy, _ = c.cam_start.frame((3, y, 0.5))
            o = (int(yy * s.size[1]) * s.size[0] + int(x * s.size[0])) * 3
            self.assertEqual(tuple(cv.b[o:o + 3]) != s.people["mara"]["color"], hidden)

    def test_paint_order_round_a_long_table(self):
        # Tom is farther than the middle of the table, but on the camera's side of it.
        table = {"at": (0, 0), "size": (0.6, 6), "turn": 0, "base": 0, "height": 1}
        person = {"at": (0.8, 2.5), "size": (0.4, 0.4), "turn": 0, "base": 0, "height": 1.7}
        cam = fm.Camera((6, -3), 1.5, (0, 0, 1), 28, (1280, 720))
        self.assertEqual(fm.paint_order(cam, {"person": person, "table": table}), ["table", "person"])
        self.assertEqual(fm.paint_order(cam, {"person": dict(person, at=(-0.8, 2.5)), "table": table}), ["person", "table"])


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "scene.json")

    def tearDown(self):
        shutil.rmtree(self.dir)

    def save(self, data):
        with open(self.path, "w") as f:
            json.dump(data, f)

    def test_new_check_pack(self):
        self.assertEqual(run("new", self.path)[0], 0)
        before = text(self.path)
        code, _, err = run("new", self.path)
        self.assertEqual((code, text(self.path)), (2, before))
        self.assertIn("already exists", err)
        code, out, _ = run("check", self.path)
        self.assertEqual(code, 0)
        self.assertIn("No jumps", out)
        self.assertRegex(out, r"clip 1 starts with Mara \d+%, [^;]+; Tom \d+%, [^;]+\.\n +ends with +Mara \d+%")
        code, out, _ = run("pack", self.path, "--out", os.path.join(self.dir, "out"))
        self.assertEqual(code, 0)
        for clip in ("clip_1", "clip_2"):
            folder = os.path.join(self.dir, "out", clip)
            self.assertEqual(sorted(os.listdir(folder)), ["clip.json", "end.png", "map.png", "numbers.json", "prompt.txt", "prompt_short.txt", "start.png"])
            self.assertEqual(read_png(os.path.join(folder, "start.png"))[:3], (1280, 720, 3))
            read_png(os.path.join(folder, "map.png"))
            facts = json.loads(text(os.path.join(folder, "numbers.json")))
            self.assertEqual(sorted(facts["start"]), ["mara", "tom"])
        self.assertFalse(facts["same_camera_as_last_clip"])

    def test_a_jump_stops_the_pack(self):
        self.save(scene([{"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 90}}}, {"start": {"mara": {"at": [4, 2]}}}]))
        out = os.path.join(self.dir, "out")
        code, said, _ = run("pack", self.path, "--out", out)
        self.assertEqual((code, os.path.exists(out)), (1, False))
        self.assertIn("1 jump to fix", said)
        self.assertEqual(run("check", self.path)[0], 1)
        self.assertEqual(run("pack", self.path, "--out", out, "--force", "--clip", "2")[0], 0)
        self.assertEqual(os.listdir(out), ["clip_2"])

    def read(self, state, things=None, plan=None, camera=CAM, x=None, slip=0.0, *more):
        """Pretend the finished clip ended with this state: read the hips and the lowest point off the picture, record them, and return where the next clip starts."""
        data = lambda st: scene([{"camera": camera, "start": {"mara": st}}, {}], things=things or {}, place={"width": 9, "depth": 9})
        true = fm.Scene(data(state))
        cam, st = true.clips[0].cam_end, true.clips[0].end["mara"]
        lying, way, low = fm.head_turn(st) is not None, fm.heading(st["facing"]), true.level("mara", st, 0.0)
        # toes, heels, knees and hands as this test knows them: ahead of the hips, to the side
        marks = {"stand": ((0.17, 0.12), (-0.07, 0.12)), "kneel": ((0.05, 0.13), (-0.63, 0.12)), "sit_floor": ((0.82, 0.12), (-0.24, 0.37), (-0.14, 0.13)), "sit": ((0.58, 0.12), (0.36, 0.12))}
        ground = max(cam.frame((st["at"][0] + way[0] * a + way[1] * b * k, st["at"][1] + way[1] * a - way[0] * b * k, low))[1] for a, b in marks[st["pose"]] for k in (1, -1)) if not lying else None
        hips = cam.frame(true.middle("mara", st) if not lying else st["at"] + (low + (0.255 if st["pose"] in ("lie_left", "lie_right") else 0.128),))
        self.save(data(plan or {"at": [4, 3], "facing": 90}))
        code, out, err = run("seen", self.path, "--clip", "1", "--who", "mara", "--x", hips[0] + slip, "--feet", (hips[1] if lying else ground) + slip,
                             "--facing", cam.view_angle(true.middle("mara", st), st["facing"] + (fm.head_turn(st) or 0)), "--pose", st["pose"], *more)
        self.assertEqual(code, 0, err)
        got = fm.load(self.path)[1].clips[1].start["mara"]
        self.assertLess(abs(fm.wrap(got["facing"] - st["facing"])), 1)
        self.assertEqual(got["pose"], st["pose"])
        return got, math.dist(got["at"], st["at"]), out

    def test_seen_brings_the_real_last_frame_back_to_the_map(self):
        rng = random.Random(2)
        for _ in range(40):
            pose = rng.choice(["stand", "kneel", "sit_floor", "lie_back", "lie_left"])
            got, off, _ = self.read({"at": [rng.uniform(1.5, 4.5), rng.uniform(1, 4)], "facing": rng.uniform(0, 360), "pose": pose}, camera=dict(CAM, up=rng.choice([1.5, 2.5, 5]), lens=24))
            self.assertLess(off, 0.08, got)

    def test_seen_from_right_above(self):
        for facing in (0, 80, 200):
            _, off, _ = self.read({"at": [2.6, 1.7], "facing": facing, "pose": "lie_back"}, camera={"at": [3, 2.8], "up": 6, "aim": [3, 3], "aim_up": 0, "lens": 24})
            self.assertLess(off, 0.05)

    def test_seen_knows_what_people_are_on(self):
        bed, chair = {"bed": {"at": [3, 2.5], "size": [2.1, 1.6], "height": 0.55}}, {"chair": {"at": [2.6, 2.2], "size": [0.5, 0.5], "height": 0.9, "seat": 0.45}}
        stage = {"stage": {"at": [3, 2.5], "size": [2.4, 2], "height": 0.9}}
        lying, sitting, standing = {"at": [3, 2.5], "facing": 90, "pose": "lie_back"}, {"at": [2.6, 2.2], "facing": 160, "pose": "sit"}, {"at": [3.6, 2.8], "facing": 180, "on": "stage"}
        for true, things, plan, on in ((lying, bed, {"at": [3, 2.5], "facing": 180, "pose": "sit"}, "bed"), (lying, bed, {"at": [3, 1.3], "facing": 0}, "bed"), (dict(lying, at=[3, 1.2]), bed, {"at": [3, 1.3], "facing": 0}, None),
                                       (sitting, chair, {"at": [2.6, 1.5], "facing": 180}, "chair"), ({"at": [2.6, 1.4], "facing": 180}, chair, sitting, None), (standing, stage, {"at": [3, 2.5], "facing": 180, "on": "stage"}, "stage"),
                                       ({"at": [3, 0.8], "facing": 180}, stage, {"at": [3, 2.5], "facing": 180, "on": "stage"}, None)):
            got, off, _ = self.read(true, things, plan, dict(CAM, up=2))
            self.assertEqual(got["on"], on, (true, plan, got["at"]))
            self.assertLess(off, 0.1)
        got, off, _ = self.read(standing, stage, {"at": [4.6, 1], "facing": 180}, dict(CAM, up=2), None, 0.0, "--on", "stage")
        self.assertEqual((got["on"], off < 0.1), ("stage", True))
        self.assertEqual(run("seen", self.path, "--clip", "1", "--who", "mara", "--on", "floor")[0], 0)
        self.assertIsNone(fm.load(self.path)[1].clips[1].start["mara"]["on"])

    def test_seen_does_not_lift_people_onto_the_table_in_front_of_them(self):
        """Somebody lies on the floor behind a low table, as planned. In the picture that is the same spot as lying on the table."""
        table = {"low table": {"at": [3, 1.7], "size": [1.2, 0.7], "height": 0.4}}
        for y in (2.9, 3.3, 3.8):
            state = {"at": [3, y], "pose": "lie_back", "head_to": "west"}
            got, off, _ = self.read(state, table, state, {"at": [3, -1.8], "up": 1.6, "aim": [3, 3], "lens": 30})
            self.assertIsNone(got["on"], (y, got["at"]))
            self.assertLess(off, 0.1)

    def test_seen_says_what_somebody_is_taken_to_be_on(self):
        bed, stands = {"bed": {"at": [3, 2.5], "size": [2.1, 1.6], "height": 0.55}}, {"at": [3, 1.3], "facing": 0}
        self.read({"at": [3, 2.5], "facing": 90, "pose": "lie_back"}, bed, stands, dict(CAM, up=2))
        self.save(scene([{"camera": dict(CAM, up=2), "start": {"mara": stands}}, {}], things=bed))
        spot = fm.load(self.path)[1].clips[0].cam_end.frame((3, 2.5, 0.68))
        args = ["seen", self.path, "--clip", "1", "--who", "mara", "--x", spot[0], "--feet", spot[1], "--pose", "lie_back", "--facing", "frame-left"]
        self.assertIn("Mara is taken to be on the bed. If that is wrong, add --on floor.", run(*args)[1])
        self.assertNotIn("is taken to be on", run(*args + ["--on", "bed"])[1])

    def test_seen_says_when_nothing_was_recorded(self):
        self.save(scene([{"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 90}, "tom": {"at": [4, 2], "facing": 270}}}, {"end": {"mara": {"look": "tom"}}}]))
        before = text(self.path)
        code, _, err = run("seen", self.path, "--clip", "1", "--who", "tom", "--gone")
        self.assertEqual((code, text(self.path)), (2, before))
        self.assertIn("nothing was recorded, because the scene would not work with it", err)

    def test_seen_does_not_trust_a_reading_that_cannot_be_good(self):
        """From a camera as high as the head, or nearly on the floor, one percent of the picture is metres on the map. Then the plan's distance is kept."""
        for camera, args in ((dict(CAM, up=1.65), ["--head", 0.41]), (dict(CAM, up=0.3, aim_up=0.8), ["--feet", 0.62])):
            self.save(scene([{"camera": camera, "start": {"mara": {"at": [3, 2], "facing": 180, "pose": "stand"}}}, {}]))
            code, out, err = run("seen", self.path, "--clip", "1", "--who", "mara", "--x", 0.4, *args)
            self.assertEqual(code, 0, err)
            self.assertIn("was kept as far from the camera as planned", out)
            got = fm.load(self.path)[1].clips[1].start["mara"]["at"]
            self.assertAlmostEqual(math.dist(got, (3, -3)), 5, delta=0.02)
            self.assertAlmostEqual(fm.load(self.path)[1].clips[0].cam_end.frame(tuple(got) + (0.9,))[0], 0.4, delta=0.01)
        self.save(scene([{"camera": dict(CAM, up=3), "start": {"mara": {"at": [3, 2], "facing": 180}}}, {}]))        # from here the head does tell the distance
        x, y, _ = fm.load(self.path)[1].clips[0].cam_end.frame((3.4, 3, 1.7))
        self.assertNotIn("kept", run("seen", self.path, "--clip", "1", "--who", "mara", "--x", x, "--head", y)[1])
        self.assertLess(math.dist(fm.load(self.path)[1].clips[1].start["mara"]["at"], (3.4, 3)), 0.03)

    def test_seen_twice_adds_up(self):
        self.save(scene([{"camera": CAM, "start": {"mara": {"at": [3, 2], "facing": 180}}}, {}]))
        seen = lambda *args: (run("seen", self.path, "--clip", "1", "--who", "mara", *args)[0], json.loads(text(self.path))["clips"][0].get("seen"))
        code, first = seen("--x", 0.3)
        self.assertEqual((code, list(first["mara"])), (0, ["at"]))
        code, both = seen("--facing", "frame-left", "--arrow", "left_arm=0,0,1")
        self.assertEqual((code, both["mara"]["at"], sorted(both["mara"])), (0, first["mara"]["at"], ["arrows", "at", "facing"]))
        self.assertEqual(sorted(seen("--arrow", "right_arm=0,1,0")[1]["mara"]["arrows"]), ["left_arm", "right_arm"])
        self.assertEqual(sorted(seen("--pose", "sit_floor")[1]["mara"]), ["at", "facing", "pose"])       # arrows belong to a pose
        self.assertEqual(seen("--gone")[1], {"mara": None})
        self.assertEqual(seen("--clear"), (0, None))
        self.assertEqual(seen("--clear")[0], 2)

    def test_seen_keeps_a_sitter_on_the_chair(self):
        rng = random.Random(6)
        chair = {"chair": {"at": [2.6, 2.2], "size": [0.5, 0.5], "height": 0.45, "turn": 20}}
        for n in range(12):
            self.save(scene([{"camera": CAM, "start": {"mara": {"at": [2.6, 2.2], "facing": 90, "pose": "sit"}}}, {}], things=chair))
            cam, facing = fm.load(self.path)[1].clips[0].cam_end, rng.uniform(0, 360)
            way = fm.heading(facing)
            feet = cam.frame((2.6 + way[0] * 0.245 * 1.7, 2.2 + way[1] * 0.245 * 1.7, 0.0))
            wobble = rng.uniform(-0.01, 0.01)       # nobody reads a picture perfectly
            code, _, err = run("seen", self.path, "--clip", "1", "--who", "mara", "--x", feet[0] + wobble, "--feet", feet[1] + wobble, "--facing", cam.view_angle((2.6, 2.2), facing))
            self.assertEqual(code, 0, err)
            got = fm.load(self.path)[1].clips[1].start["mara"]
            self.assertEqual((got["pose"], got["on"]), ("sit", "chair"))
            self.assertLess(math.dist(got["at"], (2.6, 2.2)), 0.33)
            self.assertLess(abs(fm.wrap(got["facing"] - facing)), 5)

    def test_seen_arrows(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "s.json")
            fm.write_scene(path, scene([{"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 180, "arrows": {"right_arm": [0, 1, 0]}}, "tom": {"at": [4, 2], "facing": 270}}}, {}]))
            self.assertEqual(run("seen", path, "--clip", "1", "--who", "mara", "--arrow", "left_arm=0,0,1", "--arrow", "right_arm=normal", "--arrow", "head=tom")[0], 0)
            self.assertEqual(fm.Scene(json.loads(text(path))).clips[1].start["mara"]["arrows"], {"left_arm": [0.0, 0.0, 1.0], "head": "tom"})
            for bad in ("left_arm", "nose=0,0,1", "left_arm=0,1", "left_arm=0,x,1", "left_arm=nobody"):
                code, _, err = run("seen", path, "--clip", "1", "--who", "mara", "--arrow", bad)
                self.assertEqual((code, err[:4]), (2, "STOP"), bad)

    def test_seen_says_what_it_found(self):
        self.save(scene([{"camera": CAM, "start": {"mara": {"at": [3, 2], "pose": "lie_front", "head_to": "east", "arrows": {"left_arm": [0, 1, 0]}}}}, {}]))
        code, out, _ = run("seen", self.path, "--clip", "1", "--who", "mara", "--pose", "lie_back", "--facing", "frame-right")
        self.assertEqual(code, 0)
        self.assertIn("0.0 m from the plan, turned 0 degrees from the plan, and lying on the back", out)      # rolled over, but the head is at the same end
        self.assertIn("the planned arrows of Mara are dropped", out)
        self.assertNotIn("That is far", out)
        self.assertIn("That is far. Measure --feet again", run("seen", self.path, "--clip", "1", "--who", "mara", "--x", "0.5", "--feet", "0.5")[1])

    def test_seen_in_words_and_gone(self):
        self.save(scene([{"camera": CAM, "start": {"mara": {"at": [3, 2], "facing": 90}, "tom": {"at": [4, 2], "facing": 0}}}, {}]))
        code, out, _ = run("seen", self.path, "--clip", "1", "--who", "mara", "--facing", "frame-left")
        self.assertEqual(code, 0)
        self.assertIn("turned 180 degrees from the plan", out)
        self.assertAlmostEqual(fm.load(self.path)[1].clips[1].start["mara"]["facing"], 270, delta=1)
        self.assertEqual(run("seen", self.path, "--clip", "1", "--who", "tom", "--gone")[0], 0)
        self.assertEqual(sorted(fm.load(self.path)[1].clips[1].start), ["mara"])
        self.assertEqual(run("check", self.path)[0], 0)

    def test_seen_refuses_half_an_answer(self):
        self.save(scene([{"camera": CAM, "start": {"mara": {"at": [3, 2], "facing": 90}}}]))
        for args in ([], ["--on", "roof"], ["--feet", 0.9], ["--x", 0.5, "--feet", 0.9, "--head", 0.1], ["--facing", "sideways"], ["--facing", "inf"], ["--pose", "floating"], ["--x", 0.5, "--feet", 0.05]):
            before = text(self.path)
            self.assertEqual(run("seen", self.path, "--clip", "1", "--who", "mara", *args)[0], 2, args)
            self.assertEqual(text(self.path), before)

    def test_seen_does_not_take_the_edge_of_the_picture_for_the_feet(self):
        """Somebody cut off by the picture has no feet to measure: a silent answer would put them a step too far away."""
        self.save(scene([{"camera": CAM, "start": {"mara": {"at": [3, 2], "facing": 180}}}, {}]))
        before = text(self.path)
        for part, value, words in (("--feet", 0.99, "lower edge of the picture"), ("--feet", 1.2, "lower edge of the picture"), ("--head", 0.01, "upper edge of the picture"), ("--head", -0.1, "upper edge of the picture")):
            code, out, err = run("seen", self.path, "--clip", "1", "--who", "mara", "--x", 0.5, part, value)
            self.assertEqual((code, text(self.path) == before), (2, True), (part, value))
            self.assertIn(words, err)
        self.assertEqual(run("seen", self.path, "--clip", "1", "--who", "mara", "--x", 0.5, "--feet", 0.9)[0], 0)

    def test_packing_again_leaves_nothing_old(self):
        """Files of an earlier pack go, files of the user stay, and a clip that is no longer in the scene is named."""
        self.save(scene([{"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 90}}}, {}]))
        out = os.path.join(self.dir, "out")
        run("pack", self.path, "--out", out)
        folder = os.path.join(out, "clip_1")
        os.makedirs(os.path.join(folder, "motion"))
        for name in ("motion.png", "motion.mp4", "start.glb", "end_depth.png", "final.mp4", os.path.join("motion", "frame_0000.png")):
            open(os.path.join(folder, name), "w").close()
        self.save(scene([{"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 90}}}]))
        code, said, _ = run("pack", self.path, "--out", out)
        self.assertEqual((code, sorted(os.listdir(folder))), (0, ["clip.json", "end.png", "final.mp4", "map.png", "numbers.json", "prompt.txt", "prompt_short.txt", "start.png"]))
        self.assertIn("not in this scene any more: clip_2", said)

    def test_a_mark_at_the_start_of_the_file(self):
        with open(self.path, "wb") as f:
            f.write(b"\xef\xbb\xbf" + json.dumps(scene([{"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 90}}}])).encode())
        self.assertEqual(run("check", self.path)[0], 0)

    def test_folders_that_cannot_be_used(self):
        self.save(scene([{"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 90}}}]))
        for args in (["pack", self.path, "--out", self.path], ["new", os.path.join(self.dir, "sub", "scene.json")], ["check", self.dir]):
            code, _, err = run(*args)
            self.assertEqual((code, err[:4]), (2, "STOP"), args)

    def test_mistakes_are_explained(self):
        good = {"mara": {"at": [2, 2], "facing": 0}}
        for clip, words in (({"camera": CAM, "start": {"mara": {"at": [2, 2], "facng": 0}}}, "unknown key 'facng'"), ({"camera": CAM, "start": {"marra": good["mara"]}}, "no person called 'marra'"),
                            ({"camera": {"aim": [1, 1]}, "start": good}, "camera needs at"), ({"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": "sofa"}}}, "'sofa' is not a direction"),
                            ({"camera": CAM, "start": {"mara": {"at": [2, 2]}}}, "needs a facing"), ({"camera": CAM, "start": {"mara": {"at": [2], "facing": 0}}}, "must be [x, y]"),
                            ({"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 0, "pose": "floating"}}}, "pose 'floating' is not known"),
                            ({"camera": CAM, "start": good, "beats": [{"t": 9, "mara": {}}]}, "between 0 and 5"), ({"camera": dict(CAM, aim=[3, -3]), "start": good}, "clip 1.camera looks straight up or down, or at its own place"),
                            ({"camera": dict(CAM, aim="tom"), "start": good}, "tom is not in the scene"), ({"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 0, "head_to": 3}}}, "not both"),
                            ({"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": {"x": 1}}}}, "must be degrees, a name or a point"), ({"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 0, "pose": ["sit"]}}}, "is not known"),
                            ({"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 0, "on": ["x"]}}}, "must name a thing"), ({"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 0, "arrows": [1]}}}, "must be a JSON object"),
                            ({"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 0, "arrows": "raised"}}}, "must be a JSON object"), ({"camera": "front", "start": good}, "camera must be a JSON object"), ({"camera": [3, -3], "start": good}, "camera must be a JSON object"),
                            ({"camera": CAM, "start": good, "beats": 3}, "beats must be a list"), ({"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": [3, 4, 5]}}}, "must be [x, y]"), ({"camera": CAM, "start": ["mara"]}, "must be a JSON object"),
                            ({"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 0, "look": "tom"}}, "end": {"tom": {"at": [3, 3], "facing": 0}}}, "who is not in the scene at that moment"),
                            ({"id": "../x", "camera": CAM, "start": good}, "id may only use"), ({"camera": CAM, "start": good, "jump": ""}, "must say why")):
            self.save(scene([clip]))
            code, out, err = run("pack", self.path, "--out", os.path.join(self.dir, "out"))
            self.assertEqual(code, 2, words)
            self.assertIn(words, err)
            self.assertFalse(os.path.exists(os.path.join(self.dir, "out")))
        for thing, words in (({"at": [1, 1], "shape": [1, 2]}, "shape must be text"), ({"at": [1, 1], "solid": "no"}, "must be true or false"), ({"at": "here"}, "must be [x, y]"), (3, "must be a JSON object")):
            self.save(scene([{"camera": CAM, "start": good}], things={"box": thing}))
            self.assertIn(words, run("check", self.path)[2])
        for name in ("../up", "a/b", ""):
            self.save(scene([{"camera": CAM, "start": good}], things={name: {"at": [1, 1]}}))
            self.assertIn("cannot be used as a name", run("check", self.path)[2])
        with open(self.path, "w") as f:
            f.write("{oops")
        self.assertIn("cannot be read as JSON", run("check", self.path)[2])
        self.assertIn("does not exist", run("check", self.path + "x")[2])

    def test_notes_and_other_languages(self):
        data = scene([{"_note": "x", "camera": CAM, "start": {"_why": "x", "mara": {"at": [2, 2], "facing": 0}}}])
        data["people"] = {"_note": "x", "mara": {"name": "\u0db8\u0dcf\u0dbb\u0dcf"}}
        self.save(data)
        code, _, err = run("pack", self.path, "--out", os.path.join(self.dir, "out"))
        self.assertEqual(code, 0, err)
        self.assertIn("\u0db8\u0dcf\u0dbb\u0dcf", text(os.path.join(self.dir, "out", "clip_1", "prompt.txt")))

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
    def test_join_when_the_sound_goes_on_and_a_name_has_a_percent_sign(self):
        clip, out = os.path.join(self.dir, "a 100%d.mp4"), os.path.join(self.dir, "50%05d join.png")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=red:s=320x180:r=10:d=1", "-t", "4", "-f", "lavfi", "-i", "anullsrc", "-c:v", "libx264", "-c:a", "aac", "made.mp4"], check=True, cwd=self.dir)
        os.rename(os.path.join(self.dir, "made.mp4"), clip)
        self.assertEqual(run("join", clip, clip, "--out", out)[0], 0)
        self.assertGreater(os.path.getsize(out), 500)
        with open(clip, "w") as f:
            f.write("no film")
        code, _, err = run("join", clip, out, "--out", out)
        self.assertEqual((code, "ffmpeg failed" in err), (2, True))

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
    def test_join_picks_the_last_and_first_frames(self):
        make = lambda name, first, last: subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=%s:s=320x180:r=10:d=1.9" % first, "-f", "lavfi", "-i", "color=%s:s=320x180:r=10:d=0.1" % last,
                                                         "-filter_complex", "concat=n=2", "-pix_fmt", "yuv444p", "-c:v", "libx264", "-qp", "0", os.path.join(self.dir, name)], check=True, cwd=self.dir)
        make("a.mp4", "red", "lime")
        make("b.mp4", "blue", "red")
        out = os.path.join(self.dir, "join.png")
        self.assertEqual(run("join", os.path.join(self.dir, "a.mp4"), os.path.join(self.dir, "b.mp4"), "--out", out)[0], 0)
        self.assertEqual(sorted(os.listdir(self.dir)), ["a.mp4", "b.mp4", "join.png"])
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", out, "-f", "rawvideo", "-pix_fmt", "rgb24", os.path.join(self.dir, "raw")], check=True, cwd=self.dir)
        with open(os.path.join(self.dir, "raw"), "rb") as f:
            raw = f.read()
        w = len(raw) // 3 // 540
        spot = lambda x: raw[(270 * w + x) * 3:(270 * w + x) * 3 + 3]
        left, right = spot(w // 4), spot(3 * w // 4)
        self.assertTrue(left[1] > 200 and left[0] < 60, left)          # green: the very last frame of a
        self.assertTrue(right[2] > 200 and right[0] < 60, right)       # blue: the very first frame of b
        code, said, _ = run("join", out, os.path.join(self.dir, "b.mp4"), "--out", os.path.join(self.dir, "two.png"))
        self.assertEqual(code, 0)
        self.assertNotIn("last frame", said)        # a picture can stand in for a clip


if __name__ == "__main__":
    unittest.main()
