# Changes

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
