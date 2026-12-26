"""Shared by the test files."""
import contextlib
import io
import os
import struct
import sys
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLES = sorted(n for n in os.listdir(os.path.join(ROOT, "examples")) if n.endswith(".json"))
CAM = {"at": [3, -3], "up": 1.5, "aim": [3, 2], "aim_up": 0.9, "lens": 28}
sys.dont_write_bytecode = True


def load(version):
    """The program of one version. Each version has its own floormarks.py, so each test file needs a process of its own."""
    assert "floormarks" not in sys.modules, "run the tests with: python tests"
    sys.path.insert(0, os.path.join(ROOT, "skills", version, "scripts"))
    return __import__("floormarks")


def run(*args):
    """One command: its exit code, what it printed and what it complained about."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = sys.modules["floormarks"].main([str(a) for a in args])
    return code, out.getvalue(), err.getvalue()


def text(*path):
    with open(os.path.join(ROOT, *path), encoding="utf-8") as f:
        return f.read()


def read_png(path):
    """Width, height and rows of a PNG this tool wrote, checked chunk by chunk."""
    with open(path, "rb") as f:
        raw = f.read()
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"
    at, body, size = 8, b"", None
    while at < len(raw):
        n, tag = struct.unpack(">I4s", raw[at:at + 8])
        part = raw[at + 8:at + 8 + n]
        assert struct.unpack(">I", raw[at + 8 + n:at + 12 + n])[0] == zlib.crc32(tag + part) & 0xffffffff
        if tag == b"IHDR":
            size = struct.unpack(">IIBBBBB", part)
        if tag == b"IDAT":
            body += part
        at += 12 + n
    w, h, per = size[0], size[1], 3 if size[3] == 2 else 1
    data = zlib.decompress(body)
    assert len(data) == h * (w * per + 1)
    return w, h, per, data


def pixel(png, x, y):
    w, h, per, data = png
    o = y * (w * per + 1) + 1 + x * per
    return tuple(data[o:o + per])
