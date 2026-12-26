# Floormarks

**Plan an AI film like a real one: where people stand, who they are and how the camera moves. Then check every clip against the plan.**

[![tests](https://github.com/maheshyogarajan/floormarks/actions/workflows/tests.yml/badge.svg)](https://github.com/maheshyogarajan/floormarks/actions/workflows/tests.yml) ![Python 3.8 or newer](https://img.shields.io/badge/python-3.8%2B-blue) ![No other packages needed](https://img.shields.io/badge/dependencies-none-brightgreen) [![MIT License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

![The same fight, filmed twice. Without Floormarks, the man jumps from her shoulder to her legs at the cut and his raised baton is suddenly down. With Floormarks he stands at her feet with the baton up, before and after the cut](docs/demo/cut.gif)

*Same script, same video model, same character pictures. The camera changes in the middle of a fight, and nobody should have moved.*

AI films are made as short clips that are joined afterwards. Most video models do not know where people were in the clip before. So at the cut somebody jumps to the other side, faces the wrong way, or is suddenly back on their feet. Starting from the last frame of the clip before helps only while the camera stays where it is. With a new camera angle it does not.

On a film set, tape on the floor marks where each actor stands. Floormarks does that for AI video. You, or your AI assistant, describe the place and the people once. It then gives you the start and the end of every clip as pictures, words and numbers for your video tool, and warns you when the plans of two clips do not fit together.

![Three plan pictures above the finished frames of the film. Everybody is in the place the plan gave them](docs/demo/plan_and_film.jpg)

**Watch:** [the comparison, 36 seconds](docs/demo/compare.mp4) · [the film without Floormarks](docs/demo/without-floormarks.mp4) · [the film with Floormarks](docs/demo/with-floormarks.mp4)

The film has two cuts, and we made everything twice. With Floormarks, people kept their places at all four cuts. With the script alone, they did at one of the four. Measured against the plan, the clips scored 97 of 100 with Floormarks and 77 without, but the script alone never saw the plan. It is one story and a small test, made with the full version. [How it was tested, and what went wrong](docs/demo.md).

## Move the camera

Say how the camera should move, and Floormarks films the empty set for you. Give that video to a tool that takes a reference video. It gets the camera from the plan, and does the acting itself.

![On the left the plan: a camera circles an empty roof with a red door. On the right the film: the same camera move, with two people fighting](docs/demo/strike.gif)

```json
"camera": {"shot": "full"},
"beats": [{"t": 2, "camera": {"orbit": 120, "up": 0.5}}, {"t": 4, "camera": {"shot": "close", "on": "kira"}}]
```

- **Shots by name:** `close`, `medium`, `full`, `wide`, `low`, `high`, `over` the shoulder.
- **Moves:** `orbit` circles the action, `distance` comes closer, and each move has its own time.
- **Character cards:** the pictures, the clothes, the voice and what must never change, in one small file. Use it again in the next film.

[Watch The Strike](docs/demo/the-strike.mp4), 27 seconds: one fight, two camera plans.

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

Never use `start.png` as the first frame itself: it is a drawing, and your clip would look like one. If your tool wants a first frame and the camera has not moved, take the real last frame of the clip before. If the camera is new, make a first frame with an image tool, from `start.png` and your character pictures. Depth and pose pictures are there for tools that take them.

If the camera moves, run `pack` with `--guide 24` (full version, needs ffmpeg), and give `guide.mp4` as the reference video as well.

## Three versions, one scene file

| | Light | Mid | Full |
|---|---|---|---|
| Each person is | a circle with an arrow | a few 3D arrows: body, head, legs, and arms where needed | a solid 3D body |
| It keeps | place and direction; standing, sitting or lying | also the pose: a raised arm, a lean, a crouch | also the exact shape from every camera, and the movement |
| Use it for | simple scenes, quick maps | gestures and poses | falls, walks, fights, new camera angles, depth or pose control |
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

This makes the whole plan of the fight above, in a few seconds (on Windows, `python` or `py` instead of `python3`):

```
git clone https://github.com/maheshyogarajan/floormarks
cd floormarks
python3 skills/floormarks-full/scripts/floormarks.py pack examples/red-door.json --out out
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

The scene file is explained in [scene-file.md](skills/floormarks-light/references/scene-file.md). There are five ready scenes in [examples](examples).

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
- **It has been tried with two video models so far**, Seedance 2.6 Flash and HeyGen Video 1, with a few short clips each. A moving camera was tried only with Seedance 2.6 Flash. Others may follow the plan better or worse. [Tell us how yours did](https://github.com/maheshyogarajan/floormarks/issues/new/choose).
- It does not watch your video. You or your assistant look at the finished frames and write down where people are; Floormarks compares that with the plan.
- Faces, clothes, light and scenery are not its job. Keep faces and clothes with your character pictures.
- The figures are plain: no fingers and no expressions. The movement is a guide to place, direction and timing, not finished animation.
- Only people move. A car that drives past or a cup that is picked up belongs in the words of the clip.
- The floor is flat. People can stand on a thing, such as a step or a stage.

## Special shapes

Things are drawn as boxes. The full version can also draw real shapes, such as a car or stairs. They are built by [Sculta](https://github.com/wrong-nebula/sculta), a small separate 3D program with its own licence (GPL-3.0-or-later). It is not included here. If you have it, it is used; if not, `pack --shapes` lets `npx` fetch it, which needs Node.js. Nothing is downloaded unless you say so, and a shape in a scene file cannot read files on your computer. Our plain human figure was made with Sculta too.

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
