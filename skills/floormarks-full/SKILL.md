---
name: floormarks-full
description: Keeps people in the same place, direction and pose from one AI-generated video clip to the next, with full 3D bodies, cars and moving things seen from each shot's own camera. Writes plan pictures, depth, pose and mask images, a movement strip or guide video, prompt text and numbers for every clip. Use when a video is made of several generated clips and people fall, lie, sit, walk or run across a cut, when a cut comes in the middle of a stunt or a car chase, when someone who has fallen must stay down the right way round from a new angle, or when a video tool takes depth, pose or guide-video control. For places and directions only use floormarks-light; for simple limb arrows use floormarks-mid.
license: MIT. The full terms are in LICENSE.
compatibility: Python 3.8 or newer. Nothing to install. ffmpeg is needed only for join and for motion.mp4. Node.js is needed only for special shapes, which run Sculta through npx when you say so.
---

# Floormarks, full version

AI video is made as short clips that are joined afterwards. The video model does not know how people stood or lay in the clip before, so at the join they jump, turn round, or get up again. Floormarks keeps one scene file with a map of the place and draws every person as a solid 3D figure from each shot's own camera. Where and how people end one clip is where and how they start the next.

If places and directions are enough, floormarks-light is quicker. The scene file is the same in all three versions.

## Steps

`FM` below means `python3 <folder of this skill>/scripts/floormarks.py` (on Windows `python` or `py` instead of `python3`).

1. **Write the scene file.** `FM new scene.json` makes a working example. Read [references/scene-file.md](references/scene-file.md), then replace the example with the user's story: the place, the few fixed things that show where people are, the people, and the clips in order. Use `beats` for the stages of a movement, and `arrows` for a limb that matters. Cars and other things can move, fall or change too: name them in `start`, `beats` and `end`, like people. Give people, and things close to the camera, a `look`.
2. **Check it.** `FM check scene.json` first says who is where in the picture at the start and end of each clip. Compare that with the story. Then it lists:
   - `JUMP`: someone moves, turns, changes pose, swings a limb, appears or vanishes between two clips. Fix the scene file. If the change is meant, add `"jump": "the reason"` to the later clip.
   - `LOOK`: advice, such as somebody hidden behind a table, or the camera crossing to the other side of two people. Fix it, or tell the user why it is fine.
3. **Make the pack.** `FM pack scene.json --out out` writes one folder for each clip. It takes some seconds for each clip. `--clip 2` does only that one.
4. **Look at the pictures yourself.** Open `map.png`, `start.png`, `end.png` and `motion.png` for each clip. Is each person in the right place, facing the right way, in the pose the story says, and does the movement make sense? If not, change the scene file and pack again. Show the user the pictures before any money is spent on clips.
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
     - `--pose` if the pose is another one, `--on sofa` or `--on floor` if they are on something else, `--arrow left_arm=0,0,1` for an arm or leg that differs ([right, forward, up] from the person's own side). `FM seen --help` lists the rest.
     - A second `seen` for the same person adds to the first. `--clear` forgets it, for example after making the clip again.

     Afterwards run `check` again, because the next cameras may not suit the new places.
7. **Look at the join.** `FM join clip1.mp4 clip2.mp4` puts the last frame of one beside the first frame of the next.

The same steps are there as MCP tools, if the Floormarks server is connected: `scene_guide`, `check_scene`, `make_pack`, `view_clip`, `record_attempt`, `compare_attempts`, `update_scene` and `join_frames`. Use either way.

## What is in each clip folder

| File | What it is |
|---|---|
| `map.png` | the place from above. White circle and arrow: start. Solid circle and arrow: end |
| `start.png`, `end.png` | the figures as the camera sees them in the first and last frame |
| `start_depth.png`, `end_depth.png` | depth: near is white, far is black |
| `start_pose.png`, `end_pose.png` | the coloured 18-point figure that OpenPose-style pose control expects. Points that are hidden are left out |
| `start_mask.png`, `end_mask.png` | one flat colour for each person, black everywhere else. Somebody whose `color` is nearly black is dark grey here |
| `motion.png` | six moments of the movement on one sheet, if anything moves |
| `guide/`, `guide.mp4` | with `--guide 24`: the set as the moving camera sees it, with the cars and other things that move, but without the people, at 24 frames a second. The video needs ffmpeg |
| `motion/`, `motion.mp4` | with `--motion 24`: the same with the people drawn in every moment |
| `start.glb`, `end.glb` | with `--glb`: the 3D scene for other 3D programs |
| `prompt.txt`, `prompt_short.txt` | the first frame, the action and the last frame in words, always from the camera's side |
| `numbers.json` | positions, every arrow, where each joint is in the picture, and `visible`, the share of the body that the picture shows |
| `clip.json` | the standard record for other programs: the prompts, the file names, how the clip hangs on the one before, and what the first and last frame must show. Described in [schemas/clip.schema.json](schemas/clip.schema.json) |

## What to give the video tool

| The tool takes | Give it |
|---|---|
| a first frame, and the camera has not changed | the real last frame of the clip before, with `prompt.txt` |
| a first frame, and the camera is new | a first frame made with an image tool from three things: `start.png` for places, directions and poses, the real last frame or the character pictures for how people look, and the OPENING FRAME part of `prompt.txt`. If the image tool takes depth or pose control, use `start_depth.png` or `start_pose.png`. Compare the result with `start.png` before using it |
| a last frame as well | one made the same way from the `end` files |
| a guide or reference video | `guide.mp4`, with `start.png`, `end.png` and the character pictures as reference pictures, and `prompt.txt`. This is the best way to film a moving camera. Use `motion.mp4` instead only when the poses in between must be exact: video models copy its stiffness |
| reference pictures | `start.png`, `motion.png` and the character pictures, with `prompt.txt` |
| text only | `prompt.txt`, or `prompt_short.txt` |

If you also attach the real last frame of the clip before, for the look of the place and the clothes, put it before the plan pictures. When it comes last, some video models end the clip on it.

`start.png` and `end.png` are diagrams. Never use one as the first frame itself: the clip would look like a diagram.

## A moving camera, cars and stunts

Put a `camera` into the `beats`, or use `camera_end`: `orbit` circles the action, `distance` comes closer, `shot` goes to a shot by its name. See [references/scene-file.md](references/scene-file.md). Then `FM pack scene.json --out out --guide 24`.

Plan where people begin and end, and let the video model do the movement in between. We tried it four ways with one fight, and this gave the most natural film. Cars and falling things are different: they are in the guide video at every moment, because a video model follows them closely.

- **Cut in the middle of the action.** End a clip with somebody in the air (`lift`) or a car half-way through a spin. The next clip starts there, from its new camera.
- **Fire, smoke and water are only told.** `"beats": [{"t": 3.2, "windows": {"now": "blown out: a gigantic fireball rolls out of them"}}]`. We first drew an orange ball, and the film showed a glowing ball.
- **Put the camera close.** `check` says how far away everybody is. With `lens` 24, somebody 5 m away fills two fifths of the picture's height, and somebody 12 m away only a sixth.

## Movement

Between the start, the `beats` and the end, the movement is filled in: people turn, walk or run with moving legs, fall, sit down and get up. For a fall, one beat with the body tipping makes it clearer:

```json
"beats": [{"t": 1.5, "mara": {"arrows": {"torso": [0, -0.6, 0.8], "left_arm": [-0.7, 0.4, 0.5], "right_arm": [0.7, 0.4, 0.5]}}}],
"end": {"mara": {"pose": "lie_back"}}
```

It is a guide to place, direction and timing, not finished animation.

## Special shapes

Things are drawn as boxes. Where the shape matters (stairs, a car, a sofa with a back), give the thing a `shape`. [references/shapes.md](references/shapes.md) has examples to copy. Shapes are built by Sculta, a small separate 3D program. Where it is not installed, `pack` draws a box and says so. With `pack --shapes`, `npx` downloads it from npm (about 3.4 MB, once). Ask the user before you do that.

## Habits that help

- Keep the camera on one side of two people who face each other. If it must cross, let viewers see it move.
- Use the same `look` words for a person in the whole video. Name what must not change between clips, such as a hood that stays down or a mask that covers the whole face: the plan figures wear none of it.
- Ask for the natural sounds of the scene and no music, or every clip brings a tune of its own. Add the music when you edit.
- Give each person a different `color`. The wording and the mask use it to say which figure is whom.
- One action for each clip. For more, use `beats` or a second clip.
