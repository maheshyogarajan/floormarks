# The scene file

One JSON file holds the whole video. `floormarks.py new scene.json` writes a working example to change.

**The map.** Metres. `[x, y]` is x to the right and y up the map. Directions are degrees, clockwise: 0 is up the map, 90 is right, 180 is down, 270 is left. Easiest start: put the first camera at the bottom of the map looking up it. Then left on the map is left in the picture.

**What you do not mention stays as it was**, inside a clip and from one clip to the next. So a later clip normally has no `start` at all.

Misspelt keys are refused. Keys that begin with `_` are notes and are ignored.

```json
{
  "place": {"name": "Kitchen", "look": "small, white tiles, morning light", "width": 5, "depth": 4, "walls": 2.6},
  "frame": "16:9",
  "things": {
    "table": {"at": [4, 2.6], "size": [1.2, 0.8], "height": 0.75, "color": "#a9744f"},
    "window": {"at": [2.5, 3.95], "size": [1.6, 0.1], "base": 1, "height": 1.1}
  },
  "people": {
    "mara": {"name": "Mara", "look": "red coat, short dark hair", "color": "#d1495b", "height": 1.68},
    "tom": {"name": "Tom", "look": "grey suit, glasses", "color": "#2e86ab", "height": 1.82}
  },
  "clips": [
    {"id": "1", "seconds": 4,
     "camera": {"at": [2.5, -2], "up": 1.5, "aim": [2.5, 1.8], "lens": 30},
     "start": {"mara": {"at": [2, 1.8], "facing": "tom"}, "tom": {"at": [3.2, 1.6], "facing": "mara"}},
     "action": "Mara slips and falls backward. Tom drops to a crouch.",
     "end": {"mara": {"at": [1.6, 1.8], "pose": "lie_back"}, "tom": {"pose": "crouch"}}},
    {"id": "2", "seconds": 4,
     "camera": {"at": [0.6, -1.2], "up": 1.5, "aim": [2.2, 1.7], "lens": 35},
     "action": "Tom leans closer. Mara does not move."}
  ]
}
```

## place, frame

| Key | Meaning | If left out |
|---|---|---|
| `place.name`, `place.look` | the place, its light and weather, in a few words. They go into every prompt | nothing is said |
| `place.width`, `place.depth` | size of the map | 6 and 6 |
| `place.walls` | wall height; draws a room. Leave it out for outdoors. A wall the camera looks through from outside is not drawn, nor the window or door in it | no walls |
| `frame` | `"16:9"`, `"9:16"`, `"1:1"` and so on | `"16:9"` |

## things

The things that show where people are: a sofa, a door, a car. `at` is the middle. Most of them stand still. For a car that drives or a wall that is blown out, see [things that move](#things-that-move). A cup that is picked up belongs in `action`.

The plan pictures draw a thing as a plain box, and a video model may copy the box: in our test a round water tank came out square. If the shape matters, give the thing a `shape` (full version), or leave it out here and describe it in the `look` of the place.

| Key | Meaning | If left out |
|---|---|---|
| `at` | `[x, y]` | needed |
| `size` | `[width, depth]` | 0.6 by 0.6 |
| `height`, `base` | how tall; how far off the floor (a window, a chair on a stage, or only the top of a table, so that somebody under it can be seen) | 1 and 0 |
| `seat` | for a sofa, a chair, a bed with a back or a car: the height people sit or lie at | the full height, no back |
| `turn` | which way its front faces: degrees like `facing`, or a compass word | 0 |
| `label`, `color` | name in the wording; `"#rrggbb"` | the key; grey |
| `solid` | `false` if people can walk through it (a doorway, a rug) | worked out from the size |
| `form` | `box` or `car`. A `car` has pale lamps in front and red ones behind, and its `size` is `[width, length]` | `box`; a car is 1.8 by 4.4 m and 1.45 m high |
| `look` | what it really looks like: `"1990s saloon, wet paint, chrome trim, alloy wheels"`. It goes into the prompt. Give one to every car and to whatever is close to the camera, or the film may show the plain model of the plan pictures | nothing |
| `now` | what is special about it: `"roof crushed"`. It stays until you change it | nothing |
| `shape` | a real shape of its own (full version only) | its `form` |

## people

`name`; `look` (a short description that goes into every prompt, so keep it fixed); `color` (of the figure in the plan pictures, different for each person); `height` in metres; `build`: `slim`, `average` or `broad`.

Three more keys keep a character the same from clip to clip: `pictures`, a list of files or web addresses; `keep`, what must never change, such as `"hood down, hair showing"`; `voice`, how they sound.

**Character cards.** To use somebody again in other scenes, put these keys into a file of their own and name it: `"kira": {"card": "characters/kira.json"}`. A card may also say `"format": "floormarks.character/1"`. Pictures in a card are named from the card. What you write in the scene file wins over the card.

```json
{"people": {"mara": {"name": "Mara", "look": "red coat, short dark hair", "keep": "coat closed, no hat", "voice": "low and calm"}}}
```

## clips

| Key | Meaning |
|---|---|
| `id`, `seconds` | name and length of the clip |
| `camera` | leave it out to keep the camera of the clip before |
| `camera_end` | only what changes, if the camera moves during the clip. For more than one move, put a `camera` into the `beats` |
| `start` | who is where. Needed in the first clip. After that, only for people and things that are new |
| `beats` | steps between: `[{"t": 1.5, "mara": {...}}]`, with t in seconds. Whoever a beat does not name is still where they were at that second, and moves only after it. Somebody who is only given a new `at`, in the middle of a walk, faces the way they go on |
| `end` | what has changed by the last frame |
| `action` | what happens, in one or two plain sentences |
| `jump` | the reason, when a change between clips is meant: `"next morning"` |
| `seen` | where people really were in the last frame of the finished clip, if that differs from `end`. The `seen` command writes it. Later clips start from it; this clip's own files keep showing the plan |

### camera

`at` `[x, y]`; `up`, its height (1.5); `aim`, a point `[x, y]` or the name of a thing or person; `aim_up`, the height it points at; `lens` (24 wide, 35 normal, 50 to 85 close). A camera aimed at a person's name follows that person.

What fits: at a distance of d metres, the long side of the picture shows d x 36 / lens metres. At 4 m that is 6 m with a 24 lens, 4.1 m with 35 and 2.9 m with 50. The short side of 16:9 or 9:16 shows a little over half of that. A standing person needs about 2 m from top to bottom.

**Shots by name.** Instead of `at`, give a `shot`, and the place is worked out:

| `shot` | Shows |
|---|---|
| `close` | face and shoulders |
| `medium` | from the hips up |
| `full`, `wide` | the whole body; the whole body with room around it |
| `low`, `high` | the whole body, from near the floor; from above their heads |
| `over` | over somebody's shoulder: `{"shot": "over", "over": "tom", "on": "mara"}` |

`on` says whom: a name or a list. Left out, it is everybody. `from` says where the camera stands: a compass word or degrees, or for one person `front`, `front-left`, `left`, `back-left`, `back`, `back-right`, `right`, `front-right` (their own sides). Left out, the camera stays on the side where it was, so that left and right do not swap. `distance` in metres, `lens`, `up`, `aim` and `aim_up` change the rest.

**A moving camera.** A beat can move the camera, with only what changes by then. `orbit` sends it in a circle round what it aims at: `90` is a quarter circle to its own right, `-90` to its own left. `distance` brings it closer or further away.

```json
"beats": [{"t": 2, "camera": {"orbit": 120, "up": 0.5}}, {"t": 3.5, "camera": {"distance": 2.2}}]
```

This needs a video tool that takes a reference video. The full version makes one with `pack --guide 24`: the set as the moving camera sees it, with the things that move, but without the people. The tool gets the camera from it, and the people from `start.png`, `end.png` and the text. For the beats of the people the text then says only where they are and one word, such as "running", because a video model moves people better by itself. When a pose in the middle must be exact, use `pack --motion 24`: it draws the people in every moment, and the film will look stiffer.

By hand, for two people A and B who face each other:

| Shot | Camera |
|---|---|
| both, from the side | level with the point between them, 5 m to the side of the line from A to B, `lens` 28 |
| over A's shoulder at B | 0.9 m behind A on the line from B through A, then 0.5 m sideways (0.35 m for 9:16), `up` 1.6, `aim` B, `lens` 35 |
| close on B | between them, 1.5 m from B and 0.5 m sideways, `up` 1.6, `aim` B, `aim_up` 1.45, `lens` 50 |
| from above | 2 m to the side, `up` 3.6, `aim_up` 0.6, `lens` 24. The wording then speaks of the top and the bottom of the picture |
| near the ground | 3.5 m to the side, `up` 0.4, `aim_up` 0.95, `lens` 28 |

Go sideways to the same side of the line from A to B in every clip. On the other side, left and right change places.

## Things that move

Name a thing in `start`, `beats`, `end` or `seen`, with only what changes: `at`, `turn`, `base` (how far off the ground), `size`, `height`, `color` and `now`. `null` takes it away. `{}` brings it in, as it is described under `things`.

```json
"things": {"van": {"form": "car", "at": [-4, 3], "turn": "east", "color": "#e8e8e8", "label": "white van"},
           "window": {"at": [1, 6], "size": [2, 0.1], "base": 3, "height": 1.2},
           "slab": {"at": [1, 3], "size": [1.2, 1], "base": 6, "height": 0.3, "label": "concrete slab"}},
"start": {"slab": null},
"beats": [{"t": 1, "window": {"now": "blown out, flames bursting through"}}, {"t": 2, "slab": {}}, {"t": 2.6, "slab": {"base": 1.5}}],
"end": {"van": {"at": [1, 3], "now": "windscreen cracked"}}
```

- A thing with only a start and an end goes at an even speed, and is still moving at the cut. If it should stand first, or stop, give a beat with the same place.
- Where a car ends one clip is where it starts the next, like a person. `check` finds a car that jumps, one that turns, and one that drives through somebody.
- Whoever is `on` it rides along. On a `car`, somebody who sits is on its seat, and everybody else is on the bonnet or on the roof, whichever is at that place.
- A camera whose `aim` is the name of a thing stays on it, and a `shot` can be `on` a thing.
- **Do not draw fire, smoke or water.** Say it in `now`, at its second and on the thing where it happens: `{"t": 3.2, "window": {"now": "blown out: a fireball rolls out of it"}}`. A video model copies the shape it is shown. We drew an orange ball, and got a glowing ball. We let the windows turn orange, and got a flat band of fire. We drew nothing, and got an explosion, on the right floor and at the right second.
- `now` works for people too: `"kira": {"now": "soaked, left sleeve torn"}`. It goes into every prompt after that, also in the next clips, until you change it.
- For a clip in which something moves, make the guide video, also when the camera stands still: `pack --guide 24` (full version).

## A person's state (in `start`, `beats`, `end` and `seen`)

| Key | Meaning |
|---|---|
| `at` | `[x, y]` of the hips |
| `facing` | degrees, `"north"` (up the map), `"east"`, ..., `"camera"`, a point `[x, y]`, or the name of a thing or person. Worked out once: it does not follow someone who moves later. Give it again at the end of a walk, or they turn back to the old direction |
| `pose` | `stand`, `walk`, `run`, `bend`, `sit`, `sit_floor`, `kneel`, `crouch`, `lie_back`, `lie_front`, `lie_left`, `lie_right` |
| `head_to` | for someone lying down, instead of `facing`: where the head points |
| `look` | the name of a thing or person, or `"camera"`. The head keeps following it. At a cut to another camera the head stays as it was; give `"look": "camera"` again if they should turn to the new one |
| `on` | the thing they stand on. Not needed for sitting or lying: that is found from `at`. `null` means on the floor all the same, for somebody under a table |
| `lift` | metres off the ground, for a jump or a hanging pose. It stays until you change it, also with a new `pose`, so a jump ends with `"lift": 0` |
| `keep_facing` | `true` to walk backwards or sideways (full version) |
| `now` | what is special about them from now on: `"soot on the face"` |
| `arrows` | see below |

`"tom": null` means Tom has left. To bring someone in, name them in an `end`: they come in during that clip. Or name them in a `start`, at a place that the last picture of the clip before does not show.

**Sitting.** `at` is the hips. On the edge of a bed, a table or a stage, put `at` near the edge and let them face outward. In the middle of it, use `sit_floor`.

**Falling.** Change only the `pose`. `lie_back` puts the head behind the way they were facing, and `lie_front` puts it in front. `lie_left` and `lie_right` mean lying on that side of the body.

## Arrows (mid and full versions)

The light version reads them too, but only an arm that points at a name gets into its wording.

`"arrows": {"right_arm": [0, 1, 0.2], "torso": [0, 0.5, 0.85]}`

Each arrow is `[right, forward, up]` from the person's own point of view: `[0, 0, 1]` is straight up, `[0, 1, 0]` straight ahead, `[1, 0, 0]` to their own right. For somebody lying down, up is still the sky, and forward is still `facing`: toward the head for `lie_front`, toward the feet for `lie_back`.

| Arrow | From and to |
|---|---|
| `torso` | hips to neck |
| `head` | where the face points |
| `legs`, or `left_leg` and `right_leg` | hips to feet |
| `left_arm`, `right_arm` | shoulder to wrist |

For arms and legs, length 1 is a straight limb and a shorter arrow is a bent one. Elbows and knees, and hands on a table or on the floor, are worked out. `head` and the arms can also be a name: `"right_arm": "door"` points at the door. `null` goes back to the pose's own arrow. A new `pose` clears the arrows, except a look at a name.

| Arms | `left_arm` | `right_arm` |
|---|---|---|
| hands on hips | `[0, 0, -0.65]` | `[0, 0, -0.65]` |
| crossed | `[0.33, 0.36, -0.45]` | `[-0.33, 0.36, -0.35]` |
| both hands up | `[0, 0, 1]` | `[0, 0, 1]` |
| carrying something | `[0.1, 0.6, -0.35]` | `[-0.1, 0.6, -0.35]` |
| behind the back | `[0.3, -0.35, -0.75]` | `[-0.3, -0.35, -0.75]` |
| behind the head | `[0.1, -0.12, 0.42]` | `[-0.1, -0.12, 0.42]` |
| at the face (one hand: a phone) | `[0.18, 0.32, 0.2]` | `[-0.18, 0.32, 0.2]` |
| waving | | `[0.35, 0.15, 0.5]` |

The wording calls such an arm "bent" and says where it points, so name the gesture in `action` too.
