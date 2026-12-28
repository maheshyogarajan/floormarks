# Floormarks

**Change the camera angle. Keep the action continuous.** Floormarks plans AI video like a film set: who stands where, what moves, and what the camera does at every second.

[![tests](https://github.com/maheshyogarajan/floormarks/actions/workflows/tests.yml/badge.svg)](https://github.com/maheshyogarajan/floormarks/actions/workflows/tests.yml) ![Python 3.8 or newer](https://img.shields.io/badge/python-3.8%2B-blue) ![No other packages needed](https://img.shields.io/badge/dependencies-none-brightgreen) [![MIT License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

![The same cut twice, in slow motion. A man in a white mask stands over a woman with a glowing blue baton raised. The camera changes. Without Floormarks the baton is suddenly down. With Floormarks it is still raised](docs/demo/red-door-cut.gif)

*The director asks: "He stands at her feet with the baton raised. Cut to a camera behind her head." Watch the blue baton. Both sides start from the same first clip, and were given the same words, the same pictures and its last frame.*

**Three tries each. With Floormarks the baton was still raised in 3 of 3. Without Floormarks the cut held in 0 of 3.** [All six tries, and how it was tested](docs/demo.md#the-red-door-one-cut-the-same-first-clip)

AI films are made as short clips that are joined afterwards. Most video models do not know where people were in the clip before. So at the cut somebody jumps to the other side, faces the wrong way, or is suddenly back on their feet. On a film set, tape on the floor marks where each actor stands. Floormarks does that for AI video.

You, or your AI assistant, describe the place, the people and the camera once. Floormarks draws the first and the last frame of every clip, films the moving camera as a guide video, writes the prompt, and warns you when two clips do not fit together. Your own video tool makes the clips.

## What goes in, what comes out

**You write this.** It is the plan of that cut, shortened. The whole file is [red-door-cut.json](examples/red-door-cut.json).

```json
"people": {"kira": {"card": "characters/kira.json"}, "rook": {"card": "characters/rook.json"}},
"things": {"door": {"at": [8.45, 2.0], "size": [0.1, 1.1], "height": 2.1, "label": "red steel door"}},
"clips": [
  {"seconds": 5,
   "camera": {"at": [5.1, -2.9], "up": 1.4, "aim": [5.3, 2.6], "lens": 31},
   "start":  {"kira": {"at": [2.75, 2.4], "pose": "run", "facing": "east"}, "rook": {"at": [6.6, 2.5], "facing": "west"}},
   "end":    {"kira": {"at": [4.2, 2.4], "pose": "lie_back", "head_to": "west"},
              "rook": {"at": [5.6, 2.45], "arrows": {"right_arm": [0.1, 0.1, 0.95]}}}},
  {"seconds": 5,
   "camera": {"at": [1.9, 1.5], "up": 0.55, "aim": [5.4, 2.75], "lens": 28}}
]
```

**Floormarks draws the plan, and your video tool films it.** This is the moment of the cut:

| | Last picture before the cut | First picture after it |
|---|---|---|
| **The plan** | ![Plan: she lies on her back, he stands at her feet with one arm raised](docs/demo/cuts/red-plan-a.jpg) | ![Plan: the same moment from behind her head](docs/demo/cuts/red-plan-b.jpg) |
| **With Floormarks** | ![Film: she lies on the wet roof, he holds the blue baton high](docs/demo/cuts/red-last.jpg) | ![Film: seen from behind her head, the baton is still raised](docs/demo/cuts/red-with-b.jpg) |
| **Without Floormarks** | *the same picture: both sides share the first clip* | ![Film: seen from behind her head, the baton is down at his side](docs/demo/cuts/red-without-b.jpg) |

Two harder cuts, in the middle of the action. In The Leap she jumps from a row of containers onto a moving van. In Stand-off a car is half-way through a spin. Here each side made its own first clip.

| | Last picture before the cut | First picture after it |
|---|---|---|
| **The Leap**, with Floormarks | ![She jumps, arms wide, seen from behind and above, with a white van on the road below](docs/demo/cuts/leap-with-a.jpg) | ![The same jump from the road, in front of the van](docs/demo/cuts/leap-with-b.jpg) |
| Without Floormarks: she is gone | ![She jumps off a container toward a white van](docs/demo/cuts/leap-alone-a.jpg) | ![Only the front of the van in the rain](docs/demo/cuts/leap-alone-b.jpg) |
| **Stand-off**, with Floormarks | ![A red car in the middle of a spin in front of a black one](docs/demo/cuts/standoff-with-a.jpg) | ![The same moment from straight above, the car at the same angle](docs/demo/cuts/standoff-with-b.jpg) |
| Without Floormarks: the camera did not change | ![Two cars in smoke, seen from far away](docs/demo/cuts/standoff-alone-a.jpg) | ![The same view again](docs/demo/cuts/standoff-alone-b.jpg) |

**See the cuts and the plans move:** [floormarks.fly.dev](https://floormarks.fly.dev). **How every film was made, and what went wrong:** [the test films](docs/demo.md).

You do not always need it. We also filmed [a calm scene at a coffee table](docs/demo.md#a-coffee-table-where-floormarks-made-no-difference), and it held without Floormarks too. These are small tests with one video model, made with the full version. Floormarks plans new clips. It does not repair a finished video.

## Move the camera

Say how the camera should move, and Floormarks films the empty set for you. Give that video to a tool that takes a reference video. It gets the camera from the plan, and does the acting itself.

![On the left the plan: a camera circles an empty roof with a red door. On the right the film: the same camera move, with two people fighting](docs/demo/strike.gif)

```json
"camera": {"shot": "full"},
"beats": [{"t": 2, "camera": {"orbit": 120, "up": 0.5}}, {"t": 4, "camera": {"shot": "close", "on": "kira"}}]
```

- **Shots by name:** `close`, `medium`, `full`, `wide`, `low`, `high`, `over` the shoulder.
- **Moves:** `orbit` circles the action, `distance` comes closer, and each move has its own time.
- **Cars, falling things, whoever rides on them:** give them places and seconds, like people.
- **Character cards:** the pictures, the clothes, the voice and what must never change, in one small file. Use it again in the next film.

## Start in one minute

In Claude Code:

```
claude plugin marketplace add maheshyogarajan/floormarks
claude plugin install floormarks-full@floormarks
```

Then tell your assistant the story:

> Use floormarks-full to plan two clips. A kitchen. Mara slips and falls backward, and Tom drops to a crouch. Then a new angle from beside her head: Tom kneels down next to her.

It writes the scene file, checks it, makes the pictures, looks at them, and helps you make each clip and compare it with the plan.

The planning needs only Python 3.8 or newer. For the clips you use your own video tool. Other assistants, MCP and your own pipeline: see [Install](#install).

## Then, in your video tool

For each clip, Floormarks has made a folder. Give your video tool:

1. the text in `prompt.txt`;
2. `start.png` and `end.png` as **reference pictures**, together with your pictures of the characters.

You can add the real last frame of the clip before, for the look of the place. Put it before the plan pictures: when it comes last, some video models end the clip on it.

Never use `start.png` as the first frame itself: it is a drawing, and your clip would look like one. If your tool wants a first frame and the camera has not moved, take the real last frame of the clip before. If the camera is new, make a first frame with an image tool, from `start.png` and your character pictures. Depth and pose pictures are there for tools that take them.

If the camera, a car or anything else moves, run `pack` with `--guide 24` (full version, needs ffmpeg), and give `guide.mp4` as the reference video as well.

## Three versions, one scene file

| | Light | Mid | Full |
|---|---|---|---|
| Each person is | a circle with an arrow | a few 3D arrows: body, head, legs, and arms where needed | a solid 3D body |
| It keeps | place and direction; standing, sitting or lying | also the pose: a raised arm, a lean, a crouch | also the exact shape from every camera, and the movement |
| Use it for | simple scenes, quick maps | gestures and poses | falls, fights, stunts, cars, new camera angles, depth or pose control |
| **Clip 1, last frame** | ![Light: clip 1, last frame](docs/images/light-clip1-end.png) | ![Mid: clip 1, last frame](docs/images/mid-clip1-end.png) | ![Full: clip 1, last frame](docs/images/full-clip1-end.png) |
| **Clip 2, first frame**, new camera | ![Light: clip 2, first frame](docs/images/light-clip2-start.png) | ![Mid: clip 2, first frame](docs/images/mid-clip2-start.png) | ![Full: clip 2, first frame](docs/images/full-clip2-start.png) |

The camera has moved. Mara (red) is still down, with her head at the same end, and Tom (blue) is still at her feet.

Another example, in the full version. Dan trips and falls toward the car. The next clip is filmed near the ground, and the one after that from above. He stays down the same way round in all three:

| Clip 1, last frame | Clip 2, last frame | Clip 3, first frame |
|---|---|---|
| ![Dan lies on his front with his head toward the car](docs/images/street-1.png) | ![Lena kneels beside him, filmed near the ground](docs/images/street-2.png) | ![The same moment from above](docs/images/street-3.png) |

## Install

Pick one version; each works on its own. Not sure? Take full. For the other versions, write `floormarks-light` or `floormarks-mid` instead of `floormarks-full`.

**Claude Code**

```
claude plugin marketplace add maheshyogarajan/floormarks
claude plugin install floormarks-full@floormarks
```

**Codex, Cursor and other assistants that read skills**

```
npx skills add maheshyogarajan/floormarks --skill floormarks-full
```

**Any program that speaks MCP, or a pipeline of your own** (this way needs [uv](https://docs.astral.sh/uv/))

```
claude mcp add floormarks -- uvx --from git+https://github.com/maheshyogarajan/floormarks floormarks-mcp
```

The same command works in the MCP settings of other programs. The formats for input, output and results are documented, with JSON Schemas: [docs/interface.md](docs/interface.md).

**By hand:** copy the folder `skills/floormarks-full` into your assistant's skills folder. For Claude Code that is `~/.claude/skills/`.

## Use it without an assistant

This makes the whole plan of The Red Door, in a few seconds (on Windows, `python` or `py` instead of `python3`):

```
git clone https://github.com/maheshyogarajan/floormarks
cd floormarks
python3 skills/floormarks-full/scripts/floormarks.py pack examples/red-door-cut.json --out out
```

| Command | What it does |
|---|---|
| `new scene.json` | writes a working example to change |
| `check scene.json` | says who is where in each picture, and lists every jump in the plan between clips |
| `pack scene.json` | makes a folder of pictures, words and numbers for each clip |
| `join clip1.mp4 clip2.mp4` | puts the last frame of one clip beside the first frame of the next (needs ffmpeg) |
| `seen scene.json ...` | records where people really ended up, so the next clip starts from there |
| `record out attempt.json` | scores a finished clip against the plan, from what you or your assistant saw in its first and last frame, and says what to add to the next prompt |
| `compare out` | shows which video tool and settings worked best so far |

The scene file is explained in [scene-file.md](skills/floormarks-light/references/scene-file.md). There are ten ready scenes in [examples](examples).

## What you get for each clip

All versions: a map from above, the first and the last frame as the camera sees them, a full and a short prompt, the numbers, and `clip.json`, one record with everything a video tool needs.

<img src="docs/images/map.png" width="330" alt="The map of clip 1 from above">

```
FINAL FRAME
- Mara (red coat, short dark hair): left of centre (31% across from the left), 4.1 m from the camera,
  whole body in frame. Lying on the back, face up, head pointing toward frame left,
  feet pointing toward frame right.
```

The full version adds the movement as a strip, or as a guide video:

![Mara falls and Tom crouches, in six steps](docs/images/motion.png)

and depth, pose and mask pictures, for video tools that take them:

<img src="docs/images/depth.png" width="270" alt="Depth picture"> <img src="docs/images/pose.png" width="270" alt="Pose picture"> <img src="docs/images/mask.png" width="270" alt="Mask picture">

## What it does not do

- It does not make the video, and it cannot force a video model to obey. It gives the model a clear plan, and shows you when a clip has moved away from it.
- **It has been tried with two video models so far**, Seedance 2.6 Flash and HeyGen Video 1, with a few short clips each. A moving camera, cars and stunts were tried only with Seedance 2.6 Flash. Others may follow the plan better or worse. [Tell us how yours did](https://github.com/maheshyogarajan/floormarks/issues/new/choose).
- It does not watch your video. You or your assistant look at the finished frames and write down where people are; Floormarks compares that with the plan.
- Faces, clothes, light and scenery are not its job. Keep faces and clothes with your character pictures.
- The figures are plain: no fingers and no expressions. The movement is a guide to place, direction and timing, not finished animation.
- Fire, smoke, water, crowds and small things in the hand are only told in words. A video model copies what it is shown, and drawn fire looks like a drawing.
- The floor is flat. People can stand on a thing, such as a step or a stage.

## Special shapes

Things are drawn as boxes, and cars as plain cars. The full version can also draw real shapes, such as stairs or a sofa with a back. They are built by [Sculta](https://github.com/wrong-nebula/sculta), a small separate 3D program with its own licence (GPL-3.0-or-later). It is not included here. If you have it, it is used; if not, `pack --shapes` lets `npx` fetch it, which needs Node.js. Nothing is downloaded unless you say so, and a shape in a scene file cannot read files on your computer. Our plain human figure was made with Sculta too.

## Tests

```
python3 tests
```

They run on Linux, Windows and macOS for every change.

## Help and ideas

The most useful thing you can send is a result: which video tool you used, and whether people stayed where the plan put them. [Open an issue](https://github.com/maheshyogarajan/floormarks/issues/new/choose) for that, for a bug or for an idea. **Vote for what comes next** in [Ideas](https://github.com/maheshyogarajan/floormarks/discussions/categories/ideas): we read and answer the ones with the most votes. Code is welcome too: see [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

Floormarks is open source under the [MIT License](LICENSE). Use it for anything, also paid work. Change it, build on it, pass it on. The one condition: keep the copyright line with it. Sculta, which draws the special shapes, is a separate program with its own licence.

Made by [@maheshyogarajan](https://github.com/maheshyogarajan).
