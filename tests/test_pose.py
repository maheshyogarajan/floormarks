"""The mid version: do the arrows and joints make a real body, and do the words match it?"""
import math
import random
import unittest
from unittest import mock

from helpers import CAM, load

fm = load("floormarks-mid")
import floormarks_pose as fp  # noqa: E402
LYING = ("lie_back", "lie_front", "lie_left", "lie_right")


def one(state, end=None, clips=1, things=None, **person):
    data = {"place": {"width": 6, "depth": 5}, "things": things or {}, "people": {"mara": dict({"height": 1.7}, **person), "tom": {}},
            "clips": [{"camera": CAM, "start": {"mara": dict({"at": [3, 2], "facing": 0}, **state)}, "end": {"mara": end} if end else {}}] + [{}] * (clips - 1)}
    return fm.Scene(data)


def body(state, **more):
    s = one(state, **more)
    return fp.joints(s, "mara", s.clips[0].start["mara"])


def gap(a, b):
    return fp.size(fp.add(a, b, -1))


class BodyTests(unittest.TestCase):
    def test_bones_keep_their_length(self):
        rng, h = random.Random(1), 1.7
        for pose in fm.POSES:
            for n in range(12):
                state = {"pose": pose, "facing": rng.uniform(0, 360)}
                if n:
                    state["arrows"] = {k: [rng.uniform(-1, 1) for _ in range(3)] for k in rng.sample(fm.ARROWS, 3)}
                j = body(state)["joints"]
                for s in ("left_", "right_"):
                    for a, b, share in (("hip", "knee", fp.THIGH), ("knee", "ankle", fp.LEG - fp.THIGH), ("shoulder", "elbow", fp.UPPER), ("elbow", "wrist", fp.ARM - fp.UPPER)):
                        self.assertAlmostEqual(gap(j[s + a], j[s + b]), share * h, places=6, msg=(pose, state, a, b))
                self.assertAlmostEqual(gap(j["hips"], j["neck"]), fp.TORSO * h, places=6)

    def test_nobody_sinks_into_the_floor(self):
        for pose in fm.POSES:
            j = body({"pose": pose})["joints"]
            low = min(p[2] for p in j.values())
            self.assertGreater(low, 0.0, pose)
            self.assertLess(low, 0.09, pose)
        rng = random.Random(3)
        for _ in range(300):
            state = {"pose": rng.choice(list(fm.POSES)), "facing": rng.uniform(0, 360), "arrows": {k: [rng.uniform(-1, 1) for _ in range(3)] for k in ("left_arm", "right_arm")}}
            j = body(state)["joints"]
            for k, p in j.items():
                self.assertGreater(p[2], -0.001, (state, k))

    def test_heights_match_the_light_version(self):
        for pose, share in fm.TOP.items():
            top = body({"pose": pose})["joints"]["head"][2] + 0.068 * 1.7
            self.assertAlmostEqual(top / 1.7, share, delta=0.1, msg=pose)

    def test_left_is_left(self):
        for facing in (0, 90, 200):
            b = body({"facing": facing})
            right = fp.add(b["joints"]["right_shoulder"], b["joints"]["left_shoulder"], -1)
            self.assertAlmostEqual(fm.bearing((0, 0), right), (facing + 90) % 360, places=4)

    def test_lying_down(self):
        """Facing north. On the back the head is south and the face up; on the left side the head is west."""
        for pose, head, face in (("lie_back", 180, (0, 0, 1)), ("lie_front", 0, (0, 0, -1)), ("lie_left", 270, (0, 1, 0)), ("lie_right", 90, (0, 1, 0))):
            b = body({"pose": pose})
            j = b["joints"]
            self.assertAlmostEqual(abs(fm.wrap(fm.bearing(j["hips"], j["neck"]) - head)), 0, places=3, msg=pose)
            self.assertLess(fp.angle(b["chest"], face), 5, pose)
            self.assertLess(fp.angle(b["face"], face), 5, pose)
        left = body({"pose": "lie_left"})["joints"]
        self.assertLess(left["left_shoulder"][2], left["right_shoulder"][2])
        back = body({"pose": "lie_back"})["joints"]     # face up, head south: the right arm is to the east
        self.assertGreater(back["right_shoulder"][0], back["left_shoulder"][0])

    def test_sitting_feet_reach_the_floor(self):
        for height in (0.35, 0.45, 0.6):
            j = body({"pose": "sit"}, things={"chair": {"at": [3, 2], "size": [0.5, 0.5], "height": height}})["joints"]
            self.assertAlmostEqual(j["hips"][2], height + 0.06 * 1.7, places=6)
            if height < 0.5:
                self.assertAlmostEqual(j["left_ankle"][2], fp.FOOT * 1.7, delta=0.03)

    def test_standing_on_something(self):
        j = body({"on": "box"}, things={"box": {"at": [3, 2], "size": [1, 1], "height": 0.5}})["joints"]
        self.assertAlmostEqual(j["left_ankle"][2], 0.5 + fp.FOOT * 1.7, delta=0.03)

    def test_hands_rest_on_a_table(self):
        desk = {"desk": {"at": [3, 2.6], "size": [1.6, 0.8], "height": 0.75}}
        lean = {"at": [3, 2], "facing": 0, "arrows": {"torso": [0, 0.75, 0.65], "left_arm": [0, 0.35, -0.93], "right_arm": [0, 0.35, -0.93]}}
        with_desk, without = body(lean, things=desk)["joints"], body(lean)["joints"]
        for k in ("left_wrist", "right_wrist", "left_hand", "right_hand"):
            self.assertGreaterEqual(with_desk[k][2], 0.75)
            self.assertLess(with_desk[k][2], 0.95)
        self.assertLess(without["left_wrist"][2], 0.75)
        self.assertEqual(body({}, things={"desk": {"at": [3, 3.4], "size": [1.6, 0.8], "height": 0.75}})["joints"], body({})["joints"])     # a desk out of reach changes nothing

    def test_arms_of_somebody_lying_rest_on_the_floor(self):
        for pose in ("lie_back", "lie_front"):
            j = body({"pose": pose})["joints"]
            for k in ("left_elbow", "right_elbow", "left_hand", "right_hand"):
                self.assertLess(j[k][2], 0.2, (pose, k))

    def test_elbows_hang_down_when_a_hand_is_at_the_face(self):
        j = body({"arrows": {"left_arm": [0.18, 0.32, 0.2], "right_arm": [-0.18, 0.32, 0.2]}})["joints"]
        for k in ("left", "right"):
            self.assertLess(j[k + "_elbow"][2], j[k + "_shoulder"][2])
            self.assertGreater(j[k + "_hand"][2], j[k + "_shoulder"][2])
            self.assertLess(gap(j[k + "_hand"], j["head"]), 0.25)

    def test_pointing_at_a_name(self):
        s = one({"facing": 90, "arrows": {"right_arm": "vase", "head": "vase"}}, things={"vase": {"at": [5, 1.4], "size": [0.2, 0.2], "height": 0.2, "base": 0.8}})
        b = fp.joints(s, "mara", s.clips[0].start["mara"])
        j, vase = b["joints"], (5, 1.4, 0.9)
        self.assertLess(fp.angle(fp.add(j["right_wrist"], j["right_shoulder"], -1), fp.add(vase, j["right_shoulder"], -1)), 1)
        self.assertLess(fp.angle(b["face"], fp.add(vase, j["head"], -1)), 8)

    def test_a_neck_only_turns_so_far(self):
        s = one({"facing": 0, "look": "vase"}, things={"vase": {"at": [3, 0.5], "size": [0.2, 0.2]}})
        b = fp.joints(s, "mara", s.clips[0].start["mara"])
        self.assertAlmostEqual(fp.angle(b["face"], b["chest"]), 80, places=3)


class JoinTests(unittest.TestCase):
    def test_pose_is_carried(self):
        s = one({}, end={"pose": "lie_back", "head_to": "west", "arrows": {"left_arm": [0, 0, 1]}}, clips=2)
        a, b = (fp.joints(s, "mara", c)["joints"] for c in (s.clips[0].end["mara"], s.clips[1].start["mara"]))
        self.assertEqual(a, b)
        self.assertEqual(s.check(), [])

    def test_a_limb_that_jumps_is_caught(self):
        for arrows, words in (({"right_arm": [0, 1, 0]}, "moves the right arm by"), ({"torso": [0, 0.8, 0.6]}, "tilts the body by"), ({"head": [1, 0, 0]}, "turns the head by 90 degrees")):
            data = {"people": {"mara": {}}, "clips": [{"camera": CAM, "start": {"mara": {"at": [3, 2], "facing": 0}}}, {"start": {"mara": {"arrows": arrows}}}]}
            found = [t for kind, _, t in fm.Scene(data).check() if kind == "JUMP"]
            self.assertTrue(any(words in t for t in found), found)
            data["clips"][1]["jump"] = "time passes"
            self.assertFalse([t for kind, _, t in fm.Scene(data).check() if kind == "JUMP"])

    def test_new_pose_word_clears_the_old_arrows(self):
        s = one({"arrows": {"right_arm": [0, 1, 0]}, "look": "tree"}, end={"pose": "sit_floor"}, things={"tree": {"at": [1, 4]}})
        self.assertEqual(s.clips[0].end["mara"]["arrows"], {"head": "tree"})


class WordingTests(unittest.TestCase):
    def words(self, state, **more):
        s = one(state, **more)
        return fm.prompt(s, 0)

    def test_arms_in_picture_terms(self):
        # Facing the camera, her own right arm held out to her right points to the left of the picture.
        text = self.words({"facing": 180, "arrows": {"right_arm": [1, 0, 0]}})
        self.assertIn("Mara's own right arm points toward frame left, held straight.", text)
        text = self.words({"facing": 0, "arrows": {"right_arm": [1, 0, 0]}})
        self.assertIn("Mara's own right arm points toward frame right, held straight.", text)
        text = self.words({"facing": 180, "arrows": {"left_arm": [0, 0.45, 0.45]}})
        self.assertIn("Mara's own left arm points up and toward the camera, bent.", text)

    def test_arms_that_are_nearly_straight(self):
        for arrow, words in (([0, 1, 0], "held straight"), ([-0.3, -0.35, -0.75], "slightly bent"), ([-0.1, 0.6, -0.35], "bent")):       # the second is behind the back
            self.assertRegex(self.words({"facing": 90, "arrows": {"right_arm": arrow}}), "own right arm points [^.]*, %s[.]" % words)

    def test_the_short_text_has_the_arrows(self):
        s = one({"facing": 90, "look": "vase", "arrows": {"right_arm": [0, 0, 1], "torso": [0, 0.7, 0.7]}}, end={"arrows": {"right_arm": "vase"}}, things={"vase": {"at": [5, 2]}})
        first, last = fm.short(s, 0).split("Ends with")
        for words in ("leaning 45 degrees toward frame right", "looking at the vase", "own right arm pointing up"):
            self.assertIn(words, first)
        self.assertIn("own right arm pointing at the vase", last)

    def test_leaning(self):
        self.assertIn("The body leans 45 degrees toward frame right.", self.words({"facing": 90, "arrows": {"torso": [0, 0.7, 0.7]}}))

    def test_numbers_agree_with_the_words(self):
        s = one({"facing": 180, "arrows": {"right_arm": [1, 0, 0]}})
        row = fm.numbers(s, 0)["start"]["mara"]
        self.assertLess(row["arrows_in_picture"]["right_arm"][0], -0.95)
        self.assertLess(row["joints_in_picture"]["right_hand"][0], row["joints_in_picture"]["left_hand"][0])
        self.assertAlmostEqual(row["joints_in_picture"]["hips"][0], row["floor_spot"][0], delta=0.01)

    def test_a_stage_hides_what_is_behind_its_edge(self):
        """The camera is lower than the top of the stage: nothing of the figure is painted over the front of it."""
        stage = {"stage": {"at": [3, 3], "size": [4, 2], "height": 0.9}}
        for pose in ("stand", "kneel", "lie_back"):
            s = one({"at": [3, 3], "facing": 90, "pose": pose, "on": "stage"}, things=stage)
            cam = fm.Camera((3, -3), 0.4, (3, 2, 0.9), 28, s.size)
            with_her, empty, edge = fm.draw_view(s, cam, s.clips[0].start), fm.draw_view(s, cam, {}), int(cam.frame((3, 2, 0.9))[1] * s.size[1])
            row = lambda y: slice(y * s.size[0] * 3, (y + 1) * s.size[0] * 3)
            self.assertEqual([y for y in range(edge + 2, s.size[1]) if with_her.b[row(y)] != empty.b[row(y)]], [], pose)
            self.assertNotEqual(with_her.b[row(edge - 4)], empty.b[row(edge - 4)], pose)

    def test_legs_hang_in_front_of_a_bed(self):
        """On the edge of a bed, facing the camera, the legs are in front of it. From behind they are hidden by it."""
        s = one({"at": [3, 2.3], "facing": 180, "pose": "sit"}, things={"bed": {"at": [3, 3], "size": [2, 1.8], "height": 0.5}})
        st = s.clips[0].start
        knee = fp.joints(s, "mara", st["mara"])["joints"]["left_knee"]
        shin = tuple((a + b) / 2 for a, b in zip(knee, fp.joints(s, "mara", st["mara"])["joints"]["left_ankle"]))
        for y, seen in ((-3, True), (9, False)):
            cam = fm.Camera((3, y), 1.5, (3, 3, 0.6), 35, s.size)
            a, b, spot = fm.draw_view(s, cam, st), fm.draw_view(s, cam, {}), cam.frame(shin)
            o = (int(spot[1] * s.size[1]) * s.size[0] + int(spot[0] * s.size[0])) * 3
            self.assertEqual(a.b[o:o + 3] != b.b[o:o + 3], seen)

    def test_figure_is_drawn_where_the_joints_are(self):
        for pose in fm.POSES:
            s = one({"pose": pose, "facing": 150})
            c = s.clips[0]
            cv, j = fm.draw_view(s, c.cam_start, c.start), fp.joints(s, "mara", c.start["mara"])["joints"]
            back = fm.View(s, c.cam_start).cv
            for k in ("hips", "neck", "left_knee", "right_knee", "left_elbow", "right_elbow"):
                x, y, _ = c.cam_start.frame(j[k])
                o = (int(y * s.size[1]) * s.size[0] + int(x * s.size[0])) * 3
                self.assertNotEqual(cv.b[o:o + 3], back.b[o:o + 3], (pose, k))


class SameInAllVersionsTests(unittest.TestCase):
    """The core has short tables of where a body is. They must fit the real joints, or the versions tell different stories."""

    SEATS = {"stool": {"at": [3, 2], "size": [0.5, 0.5], "height": 0.45}}

    def test_the_light_outline_fits_the_joints(self):
        for pose in fm.POSES:
            s = one({"pose": pose, "facing": 30}, things=self.SEATS if pose == "sit" else None)
            st, real = s.clips[0].start["mara"], fp.outline(s, "mara", s.clips[0].start["mara"])
            with mock.patch.object(fm, "extra", lambda name: None):
                quick = fm.outline(s, "mara", st)
            for name, a, b in zip(fm.PARTS, quick, real):
                if fm.head_turn(st) is None or name in ("head", "shoulders", "waist", "hips"):      # lying down, the light version is a straight bar
                    self.assertLess(max(min(math.dist(p, q) for q in b) for p in a), 0.12, (pose, name))

    def test_heights_fit_the_joints(self):
        """The top of the head and the lowest point, in every pose and on low and high seats."""
        for pose in fm.POSES:
            for height in (0.45, 0.8, 1.2) if pose == "sit" else (None,):
                s = one({"pose": pose}, things={"stool": dict(self.SEATS["stool"], height=height)} if height else None)
                st = s.clips[0].start["mara"]
                b = fp.joints(s, "mara", st)["joints"]
                self.assertAlmostEqual(s.level("mara", st, 1.0), b["head"][2] + 0.06 * 1.7, delta=0.04, msg=(pose, height))
                self.assertAlmostEqual(s.level("mara", st, 0.0), min(p[2] for p in b.values()), delta=0.08, msg=(pose, height))

    def test_the_lowest_points_fit_the_joints(self):
        """Where seen looks for the feet: some table point must be close to the joint that is nearest to a camera on any side."""
        for pose, marks in fm.TOUCH.items():
            s = one({"pose": pose, "facing": 0}, things=self.SEATS if pose == "sit" else None)
            b = fp.joints(s, "mara", s.clips[0].start["mara"])["joints"]
            floor = min(p[2] for p in b.values())
            real = [((p[0] - 3) / 1.7, (p[1] - 2) / 1.7) for k, p in b.items() if p[2] < floor + 0.1]
            table = [(m * side, k) for k, m in marks for side in (1, -1)]
            for turn in range(0, 360, 15):
                way = fm.heading(turn)
                far = lambda pts: max(p[0] * way[0] + p[1] * way[1] for p in pts)
                self.assertAlmostEqual(far(real), far(table), delta=0.13, msg=(pose, turn))

    def test_a_chair_on_a_stage(self):
        things = {"stage": {"at": [3, 2], "size": [3, 2], "height": 0.9}, "chair": {"at": [3, 2], "size": [0.5, 0.5], "base": 0.9, "height": 0.9, "seat": 0.45}}
        for more in ({}, {"on": "stage"}, {"on": "chair"}):
            s = one(dict({"pose": "sit"}, **more), things=things)
            b = fp.joints(s, "mara", s.clips[0].start["mara"])["joints"]
            self.assertAlmostEqual(min(b["left_ankle"][2], b["right_ankle"][2]), 0.9 + fp.FOOT * 1.7, delta=0.02)
            self.assertAlmostEqual(b["hips"][2], 0.9 + 0.45 + 0.06 * 1.7, delta=0.02)

    def test_a_deep_bow_is_not_lying_down(self):
        for state, lying in (({"arrows": {"torso": [0, 1, 0]}}, False), ({"pose": "kneel", "arrows": {"torso": [0, 1, 0.1]}}, False), ({"pose": "bend"}, False),
                             ({"pose": "sit_floor", "arrows": {"torso": [0, -1, 0]}}, True), ({"arrows": {"torso": [0, -1, 0], "legs": [0, 1, 0]}}, True)):
            s = one(dict({"facing": 90}, **state))
            text = fm.prompt(s, 0)
            self.assertEqual("head pointing toward frame" in text, lying, state)
            if not lying:
                self.assertIn("in profile, facing frame right", text)
        self.assertIn("The body leans 90 degrees toward frame right.", fm.prompt(one({"facing": 90, "arrows": {"torso": [0, 1, 0]}}), 0))


if __name__ == "__main__":
    unittest.main()
