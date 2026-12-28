# Changes

## 0.1.1

- Special shapes: a shape with two parts of the same form, such as a table top and its foot, stopped with "turned or scaled parts". It now works.
- The prompt for a clip with moving things no longer says that nobody holds a pose, when the story says that somebody does.
- New test films, tested more strictly: both sides start from the same first clip, with three tries each. Two new examples, `red-door-cut.json` and `coffee.json`, and two new characters.

## 0.1.0

First version.

- Three skills that share one scene file: `floormarks-light` (a map and arrows), `floormarks-mid` (a few 3D arrows for each person) and `floormarks-full` (solid 3D bodies, movement, depth, pose and mask pictures).
- `check` finds every jump between two clips before you spend money on them.
- `pack` writes pictures, prompts and one standard record for each clip.
- A moving camera: moves at any second, circles, and shots by name. `pack --guide 24` films the empty set as a reference video.
- Things that move: cars, falling slabs, and whoever rides on them. `now` says what has changed for good, such as a crushed roof, and `look` says what a thing really looks like. `check` finds cars that jump between clips or drive through somebody.
- Character cards, to use the same people again.
- `record` and `compare` score finished clips against the plan, and give sentences for the next prompt.
- An MCP server with eight tools, and JSON Schemas for every format.
