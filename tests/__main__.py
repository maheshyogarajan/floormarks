"""python tests            runs every test file
python tests core body  runs only these

Each file gets a process of its own, because each one tests its own version of floormarks.py."""
import os
import subprocess
import sys

here = os.path.dirname(os.path.abspath(__file__))
names = ["test_" + k for k in sys.argv[1:]] or sorted(f[:-3] for f in os.listdir(here) if f.startswith("test_") and f.endswith(".py"))
runs = [(k, subprocess.Popen([sys.executable, "-B", "-m", "unittest", k], cwd=here, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)) for k in names]
failed = []
for name, work in runs:
    said = work.communicate()[0].decode("utf-8", "replace")
    print("== %s\n%s" % (name, said.strip()), flush=True)
    if work.returncode:
        failed.append(name)
print("\nFAILED: %s" % ", ".join(failed) if failed else "\nAll fine.")
sys.exit(1 if failed else 0)
