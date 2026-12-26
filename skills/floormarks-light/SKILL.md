---
name: floormarks-light
description: Keeps people in the same place and facing the same way from one AI-generated video clip to the next. A top-view map with a circle and an arrow for each person becomes plan pictures, prompt text and numbers for every clip. Use when planning, prompting or checking a video made of several generated clips, when characters jump, turn round or swap sides at a cut, or when someone asks for a floor plan, blocking plan or shot continuity. For arms, legs and leaning bodies use floormarks-mid; for full 3D bodies, movement, depth and pose images use floormarks-full.
license: MIT. The full terms are in LICENSE.
compatibility: Python 3.8 or newer. Nothing to install. ffmpeg is needed only for the join command.
---

# Floormarks, light version

AI video is made as short clips that are joined afterwards. The video model does not know where people stood in the clip before, so at the join they jump, turn round or swap sides. Floormarks keeps one scene file with a map of the place. Each person is a circle with an arrow. Where people end one clip is where they start the next.

This version knows where people are, which way they face, and whether they stand, sit or lie. For limbs use floormarks-mid, and for full bodies and movement use floormarks-full. The scene file is the same in all three.

## Steps

`FM` below means `python3 <folder of this skill>/scripts/floormarks.py` (on Windows `python` or `py` instead of `python3`).

1. **Write the scene file.** `FM new scene.json` makes a working example. Read [references/scene-file.md](references/scene-file.md), then replace the example with the user's story: the place, the few fixed things that show where people are, the people, and the clips in order. Cars and other things can move, fall or change too: name them in `start`, `beats` and `end`, like people. Give people, and things close to the camera, a `look`.
2. **Check it.** `FM check scene.json` first says who is where in the picture at the start and end of each clip. Compare that with the story. Then it lists:
   - `JUMP`: someone moves, turns, changes pose, appears or vanishes between two clips. Fix the scene file. If the change is meant, add `"jump": "the reason"` to the later clip.
   - `LOOK`: advice, such as somebody hidden behind a table, or the camera crossing to the other side of two people. Fix it, or tell the user why it is fine.
3. **Make the pack.** `FM pack scene.json --out out` writes one folder for each clip.
4. **Look at the pictures yourself.** Open `map.png`, `start.png` and `end.png` for each clip. Is each person on the right side, facing the right way, nearer or farther as the story says? If not, change the scene file and pack again. Show the user the pictures before any money is spent on clips.
5. **Make the clip** with the user's video tool. See the table below.
6. **Compare the real last frame with the plan.** `FM join clip1.mp4 out/clip_1/end.png --out compare.png` puts them side by side. Look at it.
   - Write down what the first and last frame show, as in [schemas/attempt.schema.json](schemas/attempt.schema.json), and run `FM record out attempt.json`. It scores the clip and gives sentences to add to the next prompt. `FM compare out` shows which tool and settings worked best so far.
   - Wrong: make the clip again, with those sentences in the prompt.
   - Different, but worth keeping: record what viewers really see, then pack again, so the next clip starts from there.
     `FM seen scene.json --clip 1 --who mara --x 0.31 --feet 0.92 --facing frame-left`
     - `--x`: how far across the picture the hips are (0 left, 1 right).
     - `--feet`: how far down the picture the body touches the floor lowest: the shoes, or the knees of somebody kneeling (0 top, 1 bottom). Measure with care: a little down the picture can be a long way on the floor. If it is hidden or cut off, give `--head`, the top of the head, or `--x` alone, which keeps the planned distance.
     - `--facing`: what the picture shows: `camera`, `frame-left`, `frame-right`, `away`, `three-quarter-left` and so on. In a shot from above, `camera` is the bottom of the picture and `away` is the top.
     - Somebody lying down: the hips for `--x` and `--feet`, and where the head points for `--facing`.
     - `--pose` if the pose is another one, `--on sofa` or `--on floor` if they are on something else. `FM seen --help` lists the rest.
     - A second `seen` for the same person adds to the first. `--clear` forgets it, for example after making the clip again.

     Afterwards run `check` again, because the next cameras may not suit the new places.
7. **Look at the join.** `FM join clip1.mp4 clip2.mp4` puts the last frame of one beside the first frame of the next.

The same steps are there as MCP tools, if the Floormarks server is connected: `scene_guide`, `check_scene`, `make_pack`, `view_clip`, `record_attempt`, `compare_attempts`, `update_scene` and `join_frames`. Use either way.

## What is in each clip folder

| File | What it is |
|---|---|
| `map.png` | the place from above. White circle and arrow: start. Solid circle and arrow: end |
| `start.png`, `end.png` | what the camera sees in the first and last frame, as a plain diagram |
| `prompt.txt` | the first frame, the action and the last frame in words, always from the camera's side |
| `prompt_short.txt` | the same in a few lines, for tools with a small text limit |
| `numbers.json` | the same facts as numbers, for tools and scripts that take positions. `visible` is the share of the body that the picture shows |
| `clip.json` | the standard record for other programs: the prompts, the file names, how the clip hangs on the one before, and what the first and last frame must show. Described in [schemas/clip.schema.json](schemas/clip.schema.json) |

## What to give the video tool

| The tool takes | Give it |
|---|---|
| a first frame, and the camera has not changed | the real last frame of the clip before, with `prompt.txt` |
| a first frame, and the camera is new | a first frame made with an image tool from three things: `start.png` for places and directions, the real last frame or the character pictures for how people look, and the OPENING FRAME part of `prompt.txt`. Compare it with `start.png` before using it |
| a last frame as well | one made the same way from `end.png` |
| reference pictures | `start.png`, `map.png` and the character pictures, with `prompt.txt` |
| text only | `prompt.txt`, or `prompt_short.txt` |

If you also attach the real last frame of the clip before, for the look of the place and the clothes, put it before the plan pictures. When it comes last, some video models end the clip on it.

`start.png` and `end.png` are diagrams. Never use one as the first frame itself: the clip would look like a diagram.

## Habits that help

- Keep the camera on one side of two people who face each other. If it must cross, let viewers see it move.
- Use the same `look` words for a person in the whole video. Name what must not change between clips, such as a hood that stays down or a mask that covers the whole face: the plan figures wear none of it.
- Say fire, smoke, water and crowds in words (`now`, `action`) and draw nothing for them: a video model copies the shape it is shown.
- Give each person a different `color`. The wording uses it to say which figure is whom.
- One action for each clip. For more, use `beats` or a second clip.
