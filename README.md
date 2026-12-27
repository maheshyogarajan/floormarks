# Floormarks

**Direct AI video like a film set: who stands where, what moves, and what the camera does at every second. Then check every clip against the plan.**

[![tests](https://github.com/maheshyogarajan/floormarks/actions/workflows/tests.yml/badge.svg)](https://github.com/maheshyogarajan/floormarks/actions/workflows/tests.yml) ![Python 3.8 or newer](https://img.shields.io/badge/python-3.8%2B-blue) ![No other packages needed](https://img.shields.io/badge/dependencies-none-brightgreen) [![MIT License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

![Left the plan, right the film. A red car goes into a spin in front of a black one. In the middle of the spin the camera changes to a view from straight above, and both cars are still in the same place](docs/demo/standoff.gif)

*Left, the plan: a text file. Right, the film. The camera changes in the middle of the spin, and everything is still where it was.*

AI films are made as short clips that are joined afterwards. Most video models do not know where people were in the clip before. So at the cut somebody jumps to the other side, faces the wrong way, or is suddenly back on their feet. On a film set, tape on the floor marks where each actor stands. Floormarks does that for AI video.

You, or your AI assistant, describe the place, the people and the camera once. Floormarks draws the first and the last frame of every clip, films the moving camera as a guide video, writes the prompt, and warns you when two clips do not fit together. Your own video tool makes the clips.

## What goes in, what comes out

**You write this.** It is the plan of Blowout, another of our test films, shortened. An explosion throws a woman over a parked car. The whole file is [blowout.json](examples/blowout.json).

```json
"people": {"kira": {"card": "characters/kira.json"}},
"things": {"red_car": {"form": "car", "at": [12.1, 4.4], "turn": "east", "look": "four-door saloon of the 1990s, wet paint, chrome trim"}},
"clips": [
  {"seconds": 5,
   "camera": {"at": [9.3, 15.4], "up": 0.8, "aim": [10, 20], "lens": 24},
   "start":  {"kira": {"at": [10, 20], "facing": "south", "pose": "run"}},
   "beats":  [{"t": 3.2, "floor_3": {"now": "blown out: a gigantic fireball rolls out of them over the yard"}}],
   "end":    {"kira": {"at": [11.4, 4.2], "pose": "lie_front", "lift": 1.9}}},
  {"seconds": 5,
   "camera": {"at": [16.2, -0.9], "up": 0.5, "aim": [12.4, 4.6]}}
]
```

**Floormarks draws the plan, and your video tool films it.** This is the moment of the cut:

| | Last picture before the cut | First picture after it |
|---|---|---|
| **The plan** | ![Plan: she is in the air over the red car, the factory behind her](docs/demo/cuts/blowout-plan-a.jpg) | ![Plan: the same moment from the other side of the car](docs/demo/cuts/blowout-plan-b.jpg) |
| **With Floormarks** | ![Film: she is in the air over the red car, the third floor is burning](docs/demo/cuts/blowout-with-a.jpg) | ![Film: the same moment from the other side of the car](docs/demo/cuts/blowout-with-b.jpg) |
| **The script alone** | ![Script alone: she jumps in front of a fireball](docs/demo/cuts/blowout-alone-a.jpg) | ![Script alone: the same camera again](docs/demo/cuts/blowout-alone-b.jpg) |

Same story, same words, same video model, same pictures of the character. For the clip after the cut, both were given the last frame of the clip before.

Two more, with the cut in the middle of the action. In The Leap she jumps from a row of containers onto a moving van. In Stand-off a car is half-way through a spin.

| | Last picture before the cut | First picture after it |
|---|---|---|
| **The Leap**, with Floormarks | ![She jumps, arms wide, seen from behind and above, with a white van on the road below](docs/demo/cuts/leap-with-a.jpg) | ![The same jump from the road, in front of the van](docs/demo/cuts/leap-with-b.jpg) |
| **Stand-off**, with Floormarks | ![A red car in the middle of a spin in front of a black one](docs/demo/cuts/standoff-with-a.jpg) | ![The same moment from straight above, the car at the same angle](docs/demo/cuts/standoff-with-b.jpg) |

**See the films and the plans move together:** [floormarks.fly.dev](https://floormarks.fly.dev)

**Watch them:** [Blowout](https://github.com/maheshyogarajan/floormarks/releases/download/films/blowout-with-floormarks.mp4) · [The Leap](https://github.com/maheshyogarajan/floormarks/releases/download/films/leap-with-floormarks.mp4) · [Stand-off](https://github.com/maheshyogarajan/floormarks/releases/download/films/standoff-with-floormarks.mp4), ten seconds each. The same three from the script alone, all the cuts side by side, and what went wrong: [how the films were made](docs/demo.md).

In all three, the script alone missed the cut: twice the camera did not change at all, and once she was not in the picture. In an earlier test, a fight in three scenes, everything was made twice. With Floormarks, people kept their places at all four cuts, and with the script alone at one of the four. These are small tests with one video model, made with the full version.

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

This makes the whole plan of Blowout, in a few seconds (on Windows, `python` or `py` instead of `python3`):

```
git clone https://github.com/maheshyogarajan/floormarks
cd floormarks
python3 skills/floormarks-full/scripts/floormarks.py pack examples/blowout.json --out out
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
