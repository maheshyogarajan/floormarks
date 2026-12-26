# Special shapes

A thing in the scene file can have a `shape` instead of being a plain box. It is written in the short language of [Sculta](https://github.com/wrong-nebula/sculta), a small separate 3D program with its own licence (GPL-3.0-or-later). Floormarks uses it if it is installed. If not, the thing is drawn as a box and a note says so. `pack --shapes` lets `npx` download it from npm (about 3.4 MB, once; that needs Node.js). Ask the user first. What has been built is kept in `out/shapes`.

- Metres. x is the thing's width, y its depth, z is up. `(0, 0, 0)` is the middle of the thing, on the floor.
- The front of the thing is its +y side. With `turn` 0 it faces up the map.
- `size` and `height` must match the shape. They are still used for the map and the checks. People sit, lie or stand at the full height, or at `seat` if you give one.
- `shape` is one expression, or a list of lines that each name a part. A part without `mat` gets the thing's `color`.
- A shape may not read files: no `load`, `import`, textures or fonts. Use only letters, digits, spaces, `-` and `_` between quotes.

```json
"sofa": {"at": [2, 6.5], "size": [2, 0.9], "height": 0.85, "seat": 0.42, "turn": 180, "color": "#8d5a4a",
  "shape": "box(2, 0.9, 0.42, at=(0, 0, 0.21)) | add(box(2, 0.22, 0.45, at=(0, -0.34, 0.625))) | add(box(0.2, 0.9, 0.2, at=[(-0.9, 0, 0.52), (0.9, 0, 0.52)]))"}
```

```json
"stairs": {"at": [7.6, 6.4], "size": [1.2, 1.5], "height": 0.9,
  "shape": "box(1.2, 0.3, 0.18, at=[(0, -0.6, 0.09), (0, -0.3, 0.27), (0, 0, 0.45), (0, 0.3, 0.63), (0, 0.6, 0.81)])"}
```

```json
"car": {"at": [5, 3.4], "size": [1.86, 4.2], "height": 1.45, "turn": 70, "color": "#c0392b",
  "shape": [
    "body = box(1.8, 4.2, 0.6, at=(0, 0, 0.6)) | bevel(\"all\", 0.12)",
    "cabin = loft([(0.9, rect2d(1.6, 2.4)), (1.42, rect2d(1.3, 1.5))]) | move(0, -0.3, 0) | mat(\"glass\", color=(0.12, 0.16, 0.2))",
    "roof = box(1.34, 1.54, 0.06, at=(0, -0.3, 1.42)) | bevel(\"all\", 0.02)",
    "pillars = box(1.52, 0.1, 0.5, at=(0, -0.3, 1.17))",
    "wheels = cyl(0.33, 0.22, axis=\"x\", at=[(-0.82, 1.3, 0.33), (0.82, 1.3, 0.33), (-0.82, -1.3, 0.33), (0.82, -1.3, 0.33)]) | mat(\"tyre\", color=(0.02, 0.02, 0.02))",
    "front_lamps = box(0.35, 0.06, 0.14, at=[(-0.6, 2.1, 0.68), (0.6, 2.1, 0.68)]) | mat(\"lamp\", color=(1, 0.95, 0.7))",
    "rear_lamps = box(0.35, 0.06, 0.14, at=[(-0.6, -2.1, 0.68), (0.6, -2.1, 0.68)]) | mat(\"rear\", color=(0.5, 0, 0))"]}
```

| Piece | Meaning |
|---|---|
| `box(w, d, h, at=(x, y, z))` | a box around that middle point. A list of points makes copies |
| `cyl(r, h)`, `cone(r0, r1, h)`, `sphere(r)` | round shapes. `axis="x"` lays a cylinder on its side |
| `loft([(z, rect2d(w, d)), ...])` | a solid that changes size as it goes up |
| `| add(...)`, `| cut(...)` | join a second shape, or take it away |
| `| bevel("all", 0.05)` | soften the edges |
| `| rot(x, y, z)`, `| move(x, y, z)` | turn in degrees, move in metres |
| `| mat("name", color=(r, g, b))` | a colour, each part from 0 to 1 |

`npx -y sculta-3d@0.5.0 spec` prints the whole language. If a shape has a mistake, `pack` stops and shows Sculta's message.
