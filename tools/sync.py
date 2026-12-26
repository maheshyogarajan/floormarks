#!/usr/bin/env python3
"""Each skill folder must work on its own, so shared files are copied, not linked.

  python tools/sync.py           copy the shared files
  python tools/sync.py --check   only say whether they match (exit 1 if not)

Edit the originals only: floormarks_pose.py in the mid version, LICENSE at the top of the repository, and
everything else that is shared (scripts, schemas, scene-file.md, .mcp.json) in the light version.
"""
import filecmp
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIGHT, MID, FULL = ("skills/floormarks-%s/" % v for v in ("light", "mid", "full"))
COPIES = [(LIGHT + "scripts/floormarks.py", to + "scripts/floormarks.py") for to in (MID, FULL)]
COPIES += [(LIGHT + k, to + k) for to in (MID, FULL) for k in ("scripts/floormarks_io.py", "scripts/floormarks_mcp.py", ".mcp.json", "references/scene-file.md",
                                                               "schemas/scene.schema.json", "schemas/character.schema.json", "schemas/clip.schema.json", "schemas/attempt.schema.json")]
COPIES += [(MID + "scripts/floormarks_pose.py", FULL + "scripts/floormarks_pose.py")]
COPIES += [("LICENSE", to + "LICENSE") for to in (LIGHT, MID, FULL)]


def main():
    wrong = 0
    for source, target in COPIES:
        a, b = os.path.join(ROOT, source), os.path.join(ROOT, target)
        if os.path.isfile(b) and filecmp.cmp(a, b, shallow=False):
            continue
        if "--check" in sys.argv[1:]:
            print("%s differs from %s" % (target, source))
            wrong = 1
        else:
            os.makedirs(os.path.dirname(b), exist_ok=True)
            shutil.copyfile(a, b)
            print("copied to %s" % target)
    return wrong


if __name__ == "__main__":
    sys.exit(main())
