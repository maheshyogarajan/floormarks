# Using Floormarks in your own pipeline

Floormarks sits between your story and your video tool. It has one format for each direction, so it can be put into a pipeline that already exists.

| Step | Format | Schema |
|---|---|---|
| In: the plan | `scene.json` | [scene.schema.json](../skills/floormarks-light/schemas/scene.schema.json) |
| Out: one record for each clip | `clip.json` | [clip.schema.json](../skills/floormarks-light/schemas/clip.schema.json) |
| In, if you like: one character to use again | a character card | [character.schema.json](../skills/floormarks-light/schemas/character.schema.json) |
| Back: what the finished clip shows | an attempt | [attempt.schema.json](../skills/floormarks-light/schemas/attempt.schema.json) |

The schemas are JSON Schema 2020-12. The light, mid and full versions use the same three formats, so you can change the version without changing your pipeline. The formats have a number of their own (`floormarks.clip/1`). It goes up when a change could break a program that reads them. New optional fields can be added without that, so ignore fields you do not know.

## Three ways in

**1. As an MCP server.** For Claude Code, Codex, Cursor and every other program that speaks MCP. Nothing to install but Python 3.8 or newer:

```
claude mcp add floormarks -- python3 /path/to/skills/floormarks-full/scripts/floormarks_mcp.py
```

With [uv](https://docs.astral.sh/uv/), without copying any files:

```
claude mcp add floormarks -- uvx --from git+https://github.com/maheshyogarajan/floormarks floormarks-mcp
```

Programs with a settings file take the same thing in this form (some call the outer key by another name):

```json
{"mcpServers": {"floormarks": {"command": "uvx", "args": ["--from", "git+https://github.com/maheshyogarajan/floormarks", "floormarks-mcp"]}}}
```

The Claude Code plugins start the server by themselves. They call `python3`. If your computer only has `python` or `py`, as on many Windows computers, use the uv form.

**2. As a command.** `floormarks.py pack scene.json --out out`, then read `out/clip_1/clip.json`. The exit code is 0 when all is well, 1 when there are jumps (then nothing is written, unless you add `--force`), and 2 when something is wrong with the input.

**3. As a skill.** The assistant reads the instructions and runs the commands. See the [README](../README.md).

## The tools of the MCP server

| Tool | What it does |
|---|---|
| `scene_guide` | explains the scene file and gives an example |
| `check_scene` | who is where in each clip, and every jump |
| `make_pack` | writes the pictures, prompts and `clip.json`, and returns the records |
| `view_clip` | returns the plan pictures themselves |
| `record_attempt` | scores a finished clip and says what to correct |
| `compare_attempts` | which tool and settings worked best so far |
| `update_scene` | keeps a clip that differs, and moves the plan to it |
| `join_frames` | two frames side by side (needs ffmpeg) |

Each tool has an input and an output schema, and answers with structured content. A mistake in the input comes back as a tool error with a sentence that says what to change. Floormarks never goes online by itself and never spends anything: making the clip stays with your video tool.

## From clip.json to a video tool

| Your tool wants | Take |
|---|---|
| text | `prompt`, or `prompt_short` if the space is small |
| length and shape | `seconds`, `frame` |
| reference pictures | `files.start` and `files.end`, plus your character pictures |
| a reference video for a moving camera (full version) | `files.guide_video`: the set as the camera sees it, with the things that move, without the people. Make it with `pack --guide 24`, or `guide_fps` in `make_pack` |
| the camera as numbers | `camera.start`, `camera.end`, and `camera.path` when it is moved at beats or in a circle |
| pictures of the characters | `people[].pictures` |
| cars and other things that move or have changed | `things`: how each is at the start and at the end, and its `path`, four times a second |
| depth, pose or mask pictures (full version) | `files.start_depth`, `files.start_pose`, `files.start_mask`, and the same for `end` |
| a first frame | see `join.first_frame` |

`join.first_frame` says how this clip hangs on the one before:

- `free`: nothing to join.
- `last_frame_of_previous`: the camera has not moved. Use the real last frame of the clip before.
- `make_from_start_picture`: the camera is new. Make a first frame with an image tool, from `files.start` for the places and your character pictures for the look.

The plan pictures are diagrams. Give them as references, never as the first frame itself.

## Getting better with every try

Look at the first and the last frame of the finished clip and write down what they show:

```json
{
  "clip": "1",
  "tool": "my-video-tool",
  "model": "v2",
  "settings": {"resolution": "768p"},
  "inputs": ["prompt", "start", "end"],
  "cost": {"amount": 3.5, "unit": "credits"},
  "observed": {
    "end": {
      "mara": {"x": 0.62, "facing": "frame-right", "pose": "lie_back"},
      "tom": {"x": 0.66, "facing": "frame-left", "pose": "crouch"}
    }
  }
}
```

`record_attempt` (or `floormarks.py record out attempt.json`) compares that with `expected` in `clip.json`. It gives back:

- `score`, 0 to 100, and `fits`, true if nothing is off by more than the limits: 10% of the picture for the place, 45 degrees for the direction, and the same pose.
- `misses`, each with the person, the moment and what is wrong.
- `corrections`, sentences for the prompt of the next try, such as "In the final frame, Mara's head points toward frame left."

Every attempt is kept as one line in `attempts.jsonl` in the pack folder. `compare_attempts` (or `floormarks.py compare out`) groups them by tool, model, settings and inputs, with the average score, the number of tries and the cost. With fewer than five tries of each, a difference may be luck, and it says so.

Somebody has to look at the frames: you, or an assistant that can see pictures. Floormarks does not recognise people in a video by itself, and the score is only as good as what was written down.
