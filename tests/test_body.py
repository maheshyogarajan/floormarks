"""The full version: pictures from the shot's camera, the control images, movement, .glb files and special shapes."""
import json
import math
import os
import random
import shutil
import tempfile
import unittest
from unittest import mock

from helpers import CAM, EXAMPLES, ROOT, load, pixel, read_png, run

fm = load("floormarks-full")
import floormarks_body as fb  # noqa: E402
import floormarks_pose as fp  # noqa: E402
FALL = {"place": {"width": 6, "depth": 5, "walls": 2.6}, "things": {"table": {"at": [5, 3], "size": [1, 1], "height": 0.75}},
        "people": {"mara": {"color": "#d1495b"}, "tom": {"color": "#2e86ab"}},
        "clips": [{"id": "1", "seconds": 3, "camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 90}, "tom": {"at": [4, 1], "facing": 270}},
                   "beats": [{"t": 1, "mara": {"arrows": {"torso": [0, -0.6, 0.8]}}}], "end": {"mara": {"at": [1.6, 2], "pose": "lie_back"}, "tom": {"at": [2.7, 1], "facing": 315}}}]}


class PackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        cls.path, cls.out = os.path.join(cls.dir, "scene.json"), os.path.join(cls.dir, "out 100%d")       # ffmpeg gives a % in a name a meaning
        with open(cls.path, "w") as f:
            json.dump(FALL, f)
        cls.code, cls.said, cls.err = run("pack", cls.path, "--out", cls.out, "--glb", "--motion", "2")
        cls.scene, cls.folder = fm.load(cls.path)[1], os.path.join(cls.out, "clip_1")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir)

    def test_all_files_are_there(self):
        self.assertEqual(self.code, 0, self.err)
        want = {"map.png", "prompt.txt", "prompt_short.txt", "numbers.json", "clip.json", "motion.png", "motion"} | {w + e for w in ("start", "end") for e in (".png", "_depth.png", "_pose.png", "_mask.png", ".glb")}
        self.assertEqual(set(os.listdir(self.folder)), want | ({"motion.mp4"} if shutil.which("ffmpeg") else set()))
        self.assertEqual(len(os.listdir(os.path.join(self.folder, "motion"))), 6)

    def where(self, who, joint, word="end"):
        c = self.scene.clips[0]
        cam, st = (c.cam_end, c.end) if word == "end" else (c.cam_start, c.start)
        x, y, z = cam.frame(fp.joints(self.scene, who, st[who])["joints"][joint])
        return int(x * self.scene.size[0]), int(y * self.scene.size[1]), z

    def test_mask_has_each_person_in_their_place(self):
        for word in ("start", "end"):
            png = read_png(os.path.join(self.folder, word + "_mask.png"))
            for who in ("mara", "tom"):
                for joint in ("hips", "neck", "left_knee"):
                    x, y, _ = self.where(who, joint, word)
                    self.assertEqual(pixel(png, x, y), self.scene.people[who]["color"], (word, who, joint))
            self.assertEqual(pixel(png, 5, 5), (0, 0, 0))

    def test_depth_is_brighter_when_nearer(self):
        png = read_png(os.path.join(self.folder, "start_depth.png"))
        self.assertEqual(png[2], 1)
        tom, mara = (pixel(png, *self.where(w, "hips", "start")[:2])[0] for w in ("tom", "mara"))
        wall, floor = pixel(png, 640, 200)[0], pixel(png, 640, 715)[0]
        self.assertLess(self.where("tom", "hips", "start")[2], self.where("mara", "hips", "start")[2])
        self.assertTrue(floor > tom > mara > wall, (floor, tom, mara, wall))

    def test_pose_image_knows_left_from_right(self):
        png = read_png(os.path.join(self.folder, "start_pose.png"))
        for who in ("mara", "tom"):
            for joint, n in (("right_wrist", 4), ("left_wrist", 7), ("right_ankle", 10), ("left_ankle", 13)):
                x, y, _ = self.where(who, joint, "start")
                near = [pixel(png, x + dx, y + dy) for dx in range(-9, 10, 3) for dy in range(-9, 10, 3)]
                self.assertIn(fb.RAINBOW[n], near, (who, joint))

    def test_fallen_person_is_on_the_floor_with_the_head_the_right_way(self):
        # Mara faced frame right and fell backward, so her head ends up at frame left.
        head, feet, hips = (self.where("mara", k) for k in ("head", "left_ankle", "hips"))
        self.assertLess(head[0], hips[0] - 100)
        self.assertGreater(feet[0], hips[0] + 100)
        self.assertIn("head pointing toward frame left", fm.prompt(self.scene, 0))

    def test_glb_goes_out_and_comes_back(self):
        parts = fb.read_glb(os.path.join(self.folder, "end.glb"))
        self.assertIn("mara.head", parts)
        head = parts["mara.head"][0]
        middle = [sum(p[k] for p in head) / len(head) for k in range(3)]
        joint = fp.joints(self.scene, "mara", self.scene.clips[0].end["mara"])["joints"]["head"]
        self.assertLess(math.dist(middle, joint), 0.03)
        top = max(p[2] for p in parts["table"][0])
        self.assertAlmostEqual(top, 0.75, places=5)

    def test_glb_with_a_stretched_part(self):
        """Sculta writes two parts of the same form as one mesh, and stretches the second."""
        box = [(x, y, z) for x in (-0.2, 0.2) for y in (-0.2, 0.2) for z in (0.0, 0.03)]
        path = os.path.join(self.folder, "stretched.glb")
        fb.write_glb(path, [("foot", box, [(0.6, 0.0, 0.8)] * 8, [(0, 1, 2)], (9, 9, 9))])
        with open(path, "rb") as f:
            raw = f.read()
        n = int.from_bytes(raw[12:16], "little")
        doc = json.loads(raw[20:20 + n].decode("utf-8"))
        doc["nodes"][0]["scale"] = [0.5, 20, 0.5]        # glTF: the second number is up
        text = json.dumps(doc).encode("utf-8")
        text += b" " * (-len(text) % 4)
        with open(path, "wb") as f:
            f.write(raw[:12] + len(text).to_bytes(4, "little") + raw[16:20] + text + raw[20 + n:])
        pts, nor = fb.read_glb(path)["foot"][:2]
        for k, low, high in ((0, -0.1, 0.1), (1, -0.1, 0.1), (2, 0.0, 0.6)):
            self.assertAlmostEqual(min(p[k] for p in pts), low, places=5)
            self.assertAlmostEqual(max(p[k] for p in pts), high, places=5)
        self.assertGreater(nor[0][0], 0.99)              # a stretched side leans less


class PictureTests(unittest.TestCase):
    def small(self, clip, things=None, width=480, **people):
        """One moment, drawn small: the scene, its first camera, and the picture."""
        s = fm.Scene({"place": {"width": 6, "depth": 5}, "things": things or {}, "people": people or {"mara": {}}, "clips": [clip]})
        c = s.clips[0]
        cam = fb.small(c.cam_start, width)
        return s, cam, fb.render(s, cam, {w: (st, None, 0.0) for w, st in c.start.items()}, "")[0]

    def test_words_fit_the_pixels(self):
        """What the prompt says is in the picture, cut off or hidden must be what the picture shows."""
        rng, checked = random.Random(5), {"gone": 0, "whole": 0, "part": 0}
        for _ in range(26):
            people = {k: {"height": h} for k, h in (("ana", 1.7), ("ben", 1.85))}
            state = lambda: {"at": [rng.uniform(0.3, 5.7), rng.uniform(0.3, 4.7)], "facing": rng.uniform(0, 360), "pose": rng.choice(list(fm.POSES))}
            clip = {"camera": {"at": [rng.uniform(0, 6), -rng.uniform(1, 3)], "up": rng.choice([0.5, 1.5, 3, 5]), "aim": [rng.uniform(1, 5), 2.5], "aim_up": rng.uniform(0.2, 1.4), "lens": rng.choice([24, 35, 60])}, "start": {k: state() for k in people}}
            s, cam, r = self.small(clip, {"counter": {"at": [3, 1.5], "size": [1.6, 0.5], "height": 1.05}}, 240, **people)
            st = s.clips[0].start
            for who in people:
                alone = fb.Raster(fm.Camera(cam.at, cam.up, cam.aim, cam.lens * 0.4, (480, cam.size[1] * 2)))       # the whole body, with room around it
                for _, pts, nor, tris, colour in fb.body(s, who, st[who]):
                    alone.solid(pts, nor, tris, colour, who)
                full = sum(1 for k in alone.code if k) * (2.5 / 2) ** 2
                q = alone.cam.frame(s.middle(who, st[who]))
                if not full or not q or not (0.1 < q[0] < 0.9 and 0.1 < q[1] < 0.9):
                    continue
                share, v = sum(1 for k in r.code if r.owner[k >> 7] == who) / full, fm.look(s, s.clips[0].cam_start, who, st[who], st)
                if not v.glimpse():
                    checked["gone"] += 1
                    self.assertLess(share, 0.12, (clip, who))
                elif v.words().startswith("whole"):
                    checked["whole"] += 1
                    self.assertGreater(share, 0.8, (clip, who))
                else:
                    checked["part"] += 1
                    self.assertGreater(share, 0.005, (clip, who))
                self.assertAlmostEqual(share, v.seen, delta=0.3, msg=(clip, who))
        self.assertGreater(min(checked.values()), 3, checked)

    def pose_colours(self, s, cam, r):
        cv = fb.pose_image(s, cam, {w: (st, None, 0.0) for w, st in s.clips[0].start.items()}, r)
        rows, count = bytes(cv.b), {}
        for i in range(0, len(rows), 3):
            count[rows[i:i + 3]] = count.get(rows[i:i + 3], 0) + 1
        return {k for k, n in count.items() if n > 9}       # fewer than that can be two colours that blend at an edge

    def test_the_pose_picture_leaves_out_what_cannot_be_seen(self):
        points = [bytes(c) for c in fb.RAINBOW]
        nose, wrist, knee, ankle, eyes, ears = points[0], points[4], (points[9], points[12]), (points[10], points[13]), points[14:16], points[16:18]
        for facing, there, gone in ((180, [nose, *eyes, *ears], []), (0, ears, [nose, *eyes]), (90, [nose, eyes[0], ears[0]], [ears[1]]), (270, [nose, eyes[1], ears[1]], [ears[0]])):
            s, cam, r = self.small({"camera": dict(CAM, at=[3, -0.9]), "start": {"mara": {"at": [3, 2], "facing": facing}}}, width=640)
            seen = self.pose_colours(s, cam, r)
            self.assertEqual(([k for k in there if k not in seen], [k for k in gone if k in seen]), ([], []), facing)
            self.assertTrue(set(knee + ankle) <= seen)
        s, cam, r = self.small({"camera": CAM, "start": {"mara": {"at": [3, 2.4], "facing": 180}}}, {"counter": {"at": [3, 1.6], "size": [2, 0.5], "height": 1.05}}, 640)
        seen = self.pose_colours(s, cam, r)
        self.assertFalse(set(knee + ankle) & seen)
        self.assertIn(nose, seen)

    def test_more_people_than_a_small_number_can_count(self):
        r, square = fb.Raster(fm.Camera((0, -5), 1.5, (0, 0, 1.5), 35, (64, 36))), [(0, 1, 2), (0, 2, 3)]
        for i in range(700):
            y = 2 - i * 0.002
            r.solid([(-1, y, 1), (1, y, 1), (1, y, 2), (-1, y, 2)], [(0, -1, 0)] * 4, square, (i % 251, i // 251, 9), "p%d" % i)
        self.assertEqual(r.owner[r.code[18 * 64 + 32] >> 7], "p699")
        png = r.mask({"p%d" % i: {"color": (i % 251, i // 251, 9)} for i in range(700)})
        self.assertIsInstance(png, bytes)


class MaskTests(unittest.TestCase):
    def test_somebody_in_black_does_not_vanish(self):
        s = fm.Scene({"people": {"mara": {"color": "#000000"}, "tom": {"color": "#101010"}, "eve": {"color": "#d1495b"}}, "clips": [{"camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 0}, "tom": {"at": [3, 2], "facing": 0}, "eve": {"at": [4, 2], "facing": 0}}}]})
        c = s.clips[0]
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "mask.png")
            with open(path, "wb") as f:
                f.write(fb.render(s, c.cam_start, {w: (st, None, 0.0) for w, st in c.start.items()}, folder)[0].mask(s.people))
            png = read_png(path)
        spots = [c.cam_start.frame((x, 2, 1.0)) for x in (2, 3, 4)]
        self.assertEqual([pixel(png, int(x * png[0]), int(y * png[1])) for x, y, _ in spots], [(64, 64, 64), (80, 80, 80), (209, 73, 91)])


class MovementTests(unittest.TestCase):
    def test_a_camera_aimed_at_a_person_stays_on_them(self):
        """Also when they come back to where they began."""
        for end in ([7, 3], [1, 3]):
            s = fm.Scene({"place": {"width": 8, "depth": 6}, "people": {"mara": {}}, "clips": [{"seconds": 4, "camera": {"at": [4, -4], "up": 1.5, "aim": "mara", "lens": 50}, "start": {"mara": {"at": [1, 3], "facing": 90}},
                          "beats": [{"t": 2, "mara": {"at": [6, 3]}}], "end": {"mara": {"at": end, "facing": 90}}}]})
            c = s.clips[0]
            for n in range(17):
                st = fb.moment(s, c, n / 4.0)["mara"][0]
                self.assertAlmostEqual(fb.camera_at(s, c, n / 4.0).frame(st["at"] + (1.0,))[0], 0.5, delta=0.01, msg=(end, n / 4.0))
            self.assertIn("The camera moves", fm.prompt(s, 0))

    def test_a_person_followed_by_name_walks_under_the_camera(self):
        s = fm.Scene({"place": {"width": 8, "depth": 6}, "people": {"mara": {}}, "clips": [{"seconds": 4, "camera": {"at": [4, 3], "up": 4, "aim": "mara", "lens": 24}, "start": {"mara": {"at": [1, 3], "facing": 90}},
                      "end": {"mara": {"at": [7, 3]}}}]})
        for n in range(41):
            cam = fb.camera_at(s, s.clips[0], n / 10.0)
            self.assertAlmostEqual(cam.frame(fb.moment(s, s.clips[0], n / 10.0)["mara"][0]["at"] + (1.0,))[0], 0.5, delta=0.02)

    def scene(self, start, end, seconds=3, beats=(), **more):
        return fm.Scene({"people": {"mara": {"height": 1.7}, "tom": {}}, "things": more.get("things", {}),
                         "clips": [{"seconds": seconds, "camera": CAM, "start": {"mara": start}, "beats": list(beats), "end": {"mara": end}}]})

    def track(self, s, n=60):
        c = s.clips[0]
        out = []
        for i in range(n + 1):
            st, arrows, up = fb.moment(s, c, c.seconds * i / n)["mara"]
            out.append((st, fp.joints(s, "mara", st, arrows, up)))
        return out

    def test_movement_begins_and_ends_exactly_on_the_stills(self):
        chair = {"chair": {"at": [4, 2], "size": [0.5, 0.5], "height": 0.45}}
        for start, end in (({"at": [2, 2], "facing": 90}, {"at": [3.5, 3], "facing": 0}), ({"at": [2, 2], "facing": 90}, {"at": [1.7, 2], "pose": "lie_back"}),
                           ({"at": [2, 2], "facing": 0, "pose": "lie_left"}, {"pose": "stand"}), ({"at": [3.2, 2], "facing": 270}, {"at": [4, 2], "facing": 270, "pose": "sit"}),
                           ({"at": [2, 2], "facing": 10, "pose": "walk"}, {"at": [2, 4], "facing": 350, "pose": "run"})):
            s = self.scene(start, end, things=chair)
            path, c = self.track(s), s.clips[0]
            for got, want in ((path[0], c.start), (path[-1], c.end)):
                a, b = got[1]["joints"], fp.joints(s, "mara", want["mara"])["joints"]
                for k in ("hips", "neck", "head", "left_knee", "right_ankle", "left_wrist", "right_elbow"):
                    self.assertLess(math.dist(a[k], b[k]), 0.035, (start, end, k))

    def test_nothing_teleports(self):
        """No joint may move faster than a sprinter's foot, or change speed from one frame to the next as if cut."""
        for start, end, beats in (({"at": [1, 2], "facing": 90}, {"at": [4, 2], "facing": 270}, []), ({"at": [2, 2], "facing": 90}, {"at": [1.6, 2], "pose": "lie_back"}, [{"t": 1, "mara": {"arrows": {"torso": [0, -0.6, 0.8]}}}]),
                                  ({"at": [2, 2], "facing": 90, "pose": "lie_front"}, {"pose": "lie_back"}, []), ({"at": [2, 2], "facing": 0}, {"arrows": {"right_arm": [0, 0, 1]}}, []),
                                  ({"at": [2, 2], "facing": 0, "pose": "lie_back"}, {"pose": "sit_floor"}, [])):
            path = self.track(self.scene(start, end, beats=beats), 90)
            for k in path[0][1]["joints"]:
                steps = [math.dist(a[1]["joints"][k], b[1]["joints"][k]) for a, b in zip(path, path[1:])]
                self.assertLess(max(steps) * 30, 9, (start, end, k))

    def test_walking_looks_like_walking(self):
        path = self.track(self.scene({"at": [0.5, 2], "facing": 90}, {"at": [5, 2], "facing": 90}, seconds=4), 80)
        apart = [b["joints"]["left_ankle"][0] - b["joints"]["right_ankle"][0] for _, b in path]
        swaps = sum(1 for a, b in zip(apart, apart[1:]) if a * b < 0)
        self.assertGreaterEqual(swaps, 4)
        for _, b in path:
            self.assertLess(min(b["joints"]["left_ankle"][2], b["joints"]["right_ankle"][2]), 0.12)      # one foot is always down

    def test_running_is_not_walking(self):
        lift = []
        for pose in ("walk", "run"):
            path = self.track(self.scene({"at": [0.5, 2], "facing": 90, "pose": pose}, {"at": [5, 2], "facing": 90, "pose": pose}), 80)
            lift.append(max(b["joints"][k][2] for _, b in path[8:-8] for k in ("left_ankle", "right_ankle")))
        self.assertGreater(lift[1], lift[0] + 0.05)

    def test_a_hop(self):
        s = self.scene({"at": [2, 2], "facing": 90}, {"lift": 0}, seconds=2, beats=[{"t": 1, "mara": {"lift": 0.8}}])
        up = [min(b["joints"][k][2] for k in ("left_ankle", "right_ankle")) for _, b in self.track(s, 40)]
        self.assertAlmostEqual(max(up) - up[0], 0.8, delta=0.02)
        self.assertAlmostEqual(up[0], up[-1], delta=0.01)
        folder = tempfile.mkdtemp()
        try:
            path = os.path.join(folder, "scene.json")
            with open(path, "w") as f:
                json.dump({"people": {"mara": {}}, "clips": [{"seconds": 2, "camera": CAM, "start": {"mara": {"at": [2, 2], "facing": 90}}, "beats": [{"t": 1, "mara": {"lift": 0.8}}], "end": {"mara": {"lift": 0}}}]}, f)
            self.assertEqual(run("pack", path, "--out", os.path.join(folder, "out"))[0], 0)
            self.assertIn("motion.png", os.listdir(os.path.join(folder, "out", "clip_1")))
            code, _, err = run("pack", path, "--out", os.path.join(folder, "other"), "--motion", "0")
            self.assertEqual((code, "--motion must be between 1 and 60" in err, os.path.exists(os.path.join(folder, "other"))), (2, True, False))
        finally:
            shutil.rmtree(folder)

    def test_people_turn_into_the_walk(self):
        path = self.track(self.scene({"at": [1, 2], "facing": 0}, {"at": [5, 2], "facing": 0}), 60)
        self.assertAlmostEqual(path[30][0]["facing"], 90, delta=1)
        path = self.track(self.scene({"at": [1, 2], "facing": 0}, {"at": [5, 2], "keep_facing": True}), 60)
        self.assertAlmostEqual(path[30][0]["facing"], 0, delta=1)


@unittest.skipUnless(shutil.which("sculta"), "Sculta is not installed")
class ShapeTests(unittest.TestCase):
    def test_a_special_shape_is_built_once_and_drawn(self):
        folder = tempfile.mkdtemp()
        try:
            path = os.path.join(folder, "scene.json")
            data = json.loads(json.dumps(FALL))
            data["things"] = {"lamp": {"at": [3, 2], "size": [0.5, 0.5], "height": 1.6, "color": "#ffcc00",
                                       "shape": "cyl(0.03, 1.4, at=(0, 0, 0.7)) | add(cyl(0.2, 0.05, at=(0, 0, 0.025))) | add(cone(0.25, 0.12, 0.3, at=(0, 0, 1.45)))"}}
            with open(path, "w") as f:
                json.dump(data, f)
            code, said, err = run("pack", path, "--out", os.path.join(folder, "out"))
            self.assertEqual(code, 0, err + said)
            self.assertIn("Building the lamp with Sculta", said)
            built = os.listdir(os.path.join(folder, "out", "shapes"))
            self.assertEqual(sorted(n.split(".")[1] for n in built), ["glb", "sculta"])
            self.assertNotIn("Building", run("pack", path, "--out", os.path.join(folder, "out"))[1])
            data["things"]["lamp"]["shape"] = "cyl(0.03"
            with open(path, "w") as f:
                json.dump(data, f)
            code, said, err = run("pack", path, "--out", os.path.join(folder, "out"))
            self.assertEqual(code, 2)
            self.assertIn("Sculta could not build the lamp", err)
        finally:
            shutil.rmtree(folder)


class WithoutScultaTests(unittest.TestCase):
    def test_a_shape_may_not_read_files(self):
        """Scene files are passed around, so a shape must not be a way to read somebody's computer."""
        empty = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, empty)
        for shape in ('load("/etc/hosts")', ["a = box(1, 1, 1)", 'b = load_scene("x.glb")'], 'box(1, 1, 1) | add(load ("x.obj"))', 'import("x.obj")', 'include("x")',
                      'box(1, 1, 1) | mat("m", texture="photo.png")', "text3d('T', font='/usr/share/a')", 'text3d("T", font="..")', 'box(1, 1, 1) | mat("a\\b")',
                      'box(1, 1, 1) | mat("m", map="\nsecret.txt")', ['a = mat("m", map="', 'secret.txt")'], 'mat("""secret.txt""")', 'mat("a#b") | mat("x.png")', "mat('it\"s.png')", "mat(`a.png`)"):
            data, folder = json.loads(json.dumps(FALL)), os.path.join(empty, "shapes")
            data["things"]["table"]["shape"] = shape
            with self.assertRaises(fm.Problem) as e:
                fb.thing_meshes(fm.Scene(data), folder)
            self.assertIn("may not read files", str(e.exception), shape)
            self.assertFalse(os.path.exists(folder))
        for shape in ('box(1, 1, 1) | mat("wet glass_2 - a")', "a = box(1, 1, 1)  # the table's own top\nb = mat('x')"):
            self.assertFalse(fb.names_a_file(shape), shape)
        for name in EXAMPLES:
            with open(os.path.join(ROOT, "examples", name), encoding="utf-8") as f:
                things = json.load(f).get("things", {})
            for t in things.values():
                self.assertFalse(fb.names_a_file("\n".join(t["shape"]) if isinstance(t.get("shape"), list) else str(t.get("shape", ""))), name)

    def test_nothing_is_fetched_without_a_yes(self):
        """npx would download Sculta. That only happens with --shapes; a Sculta that is installed already is simply used."""
        data, folder, calls = json.loads(json.dumps(FALL)), tempfile.mkdtemp(), []
        data["things"]["table"]["shape"] = "box(1, 1, 0.75)"

        def build(command, cwd, **more):
            calls.append(command)
            shutil.copyfile(fb.KIT, os.path.join(cwd, command[command.index("--out") + 1]))
            return mock.Mock(returncode=0, stdout="", stderr="")
        try:
            for command, fetch, runs in ((["npx", "-y", fb.SCULTA], False, 0), (["npx", "-y", fb.SCULTA], True, 1), (["sculta"], False, 1)):
                said = []
                with mock.patch.object(fb, "sculta_command", lambda: command), mock.patch.object(fb.subprocess, "run", build):
                    fb.thing_meshes(fm.Scene(data), os.path.join(folder, "%s_%s" % (command[0], fetch)), said.append, fetch)
                self.assertEqual(len(calls), runs, (command, fetch))
                self.assertEqual("run pack again with --shapes" in said[0], not runs)
                calls.clear()
        finally:
            shutil.rmtree(folder)

    def test_plain_box_and_a_clear_note(self):
        data = json.loads(json.dumps(FALL))
        data["things"]["table"]["shape"] = "box(1, 1, 0.75)"
        s, said, old, folder = fm.Scene(data), [], os.environ.get("PATH", ""), tempfile.mkdtemp()
        try:
            os.environ["PATH"] = folder
            fb.thing_meshes(s, os.path.join(folder, "shapes"), said.append)
        finally:
            os.environ["PATH"] = old
            shutil.rmtree(folder)
        self.assertIn("drawn as a plain box", said[0])
        self.assertEqual(len(s.solids), 1)


if __name__ == "__main__":
    unittest.main()
