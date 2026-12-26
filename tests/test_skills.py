"""Is each skill folder complete on its own, and do the instructions match the program?"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from helpers import EXAMPLES, ROOT, load, text

fm = load("floormarks-light")
SKILLS = ("floormarks-light", "floormarks-mid", "floormarks-full")


class SkillTests(unittest.TestCase):
    def test_front_matter(self):
        for name in SKILLS:
            head = re.match(r"^---\n(.*?)\n---\n", text("skills", name, "SKILL.md"), re.S).group(1)
            rows = dict(line.split(": ", 1) for line in head.splitlines())
            self.assertEqual(rows["name"], name)
            self.assertLessEqual(len(rows["description"]), 1024)
            self.assertLessEqual(len(rows["compatibility"]), 500)
            for value in rows.values():         # plain YAML text must not hold ": " or " #"
                self.assertNotRegex(value, r": | #")

    def test_links_and_files(self):
        for name in SKILLS:
            for link in re.findall(r"\]\(([^)h][^)]*)\)", text("skills", name, "SKILL.md")):
                self.assertTrue(os.path.isfile(os.path.join(ROOT, "skills", name, link)), (name, link))

    def test_copies_are_the_same(self):
        self.assertEqual(subprocess.run([sys.executable, os.path.join(ROOT, "tools", "sync.py"), "--check"]).returncode, 0)

    def test_every_key_is_explained(self):
        guide, source = text("skills", "floormarks-light", "references", "scene-file.md"), text("skills", "floormarks-light", "scripts", "floormarks.py")
        for keys in re.findall(r"known\([^{]*\{([^}]*)\}", source):
            for key in re.findall(r'"(\w+)"', keys):
                if key not in ("floormarks", "seen"):
                    self.assertRegex(guide, r"[`.\"]%s[`\"]" % key)
        for word in list(fm.POSES) + list(fm.ARROWS) + list(fm.SHOTS) + list(fm.FORMS):
            self.assertIn("`%s`" % word, guide)

    def test_examples_in_the_instructions_work(self):
        for path in (("skills", "floormarks-light", "references", "scene-file.md"), ("skills", "floormarks-mid", "SKILL.md"), ("skills", "floormarks-full", "SKILL.md"), ("skills", "floormarks-full", "references", "shapes.md")):
            blocks = re.findall(r"```json\n(.*?)```", text(*path), re.S)
            self.assertTrue(blocks, path)
            for block in blocks:
                data = json.loads(block if block.lstrip().startswith("{") else "{%s}" % block)
                if "clips" not in data:         # a part of a scene: put it into the kitchen example
                    whole = json.loads(text("examples", "kitchen-fall.json"))
                    whole["things"]["door"] = {"at": [4.9, 1]}
                    if "people" in data:
                        whole["people"].update(data["people"])
                    elif "things" in data:
                        whole["things"].update(data["things"])
                        clip = whole["clips"][0]
                        whole["clips"] = [dict(clip, beats=data.get("beats", []), end=data.get("end", {}), start=dict(clip["start"], **data.get("start", {})))]
                    elif "end" in data or "beats" in data:
                        whole["clips"] = [dict(whole["clips"][0], **data)]
                    else:
                        whole["things"].update(data)
                    data = whole
                fm.Scene(data)

    def test_examples_have_no_jumps(self):
        for name in EXAMPLES:
            self.assertEqual([t for kind, _, t in fm.load(os.path.join(ROOT, "examples", name))[1].check() if "has arrows. They are used in the mid" not in t], [], name)

    def test_each_folder_works_alone(self):
        """Copy one skill folder somewhere else, as an installer does, and use it there."""
        for name in SKILLS:
            folder = tempfile.mkdtemp()
            try:
                shutil.copytree(os.path.join(ROOT, "skills", name), os.path.join(folder, name))
                tool = [sys.executable, "-B", os.path.join(folder, name, "scripts", "floormarks.py")]
                for args in (["new", "scene.json"], ["pack", "scene.json", "--clip", "1", "--out", "out"]):
                    done = subprocess.run(tool + args, cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                    self.assertEqual(done.returncode, 0, (name, done.stderr))
                self.assertEqual("start_depth.png" in os.listdir(os.path.join(folder, "out", "clip_1")), name == "floormarks-full")
            finally:
                shutil.rmtree(folder)

    def test_versions_agree(self):
        market = json.loads(text(".claude-plugin", "marketplace.json"))
        self.assertEqual([p["name"] for p in market["plugins"]], list(SKILLS))
        for p in market["plugins"]:
            self.assertEqual(p["version"], fm.VERSION)
            self.assertTrue(os.path.isfile(os.path.join(ROOT, p["source"], "SKILL.md")))


if __name__ == "__main__":
    unittest.main()
