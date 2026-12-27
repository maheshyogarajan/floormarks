# The test films

- [Three stunts](#three-stunts-a-cut-in-the-middle-of-the-action): does everything stay in place when the camera changes in mid-air, or in the middle of a spin?
- [The Red Door](#the-red-door-one-script-two-films): do people keep their places when the camera changes? With scores.
- [The Strike](#the-strike-one-fight-two-camera-plans): does the film follow a moving camera?

The films are kept in the [release "films"](https://github.com/maheshyogarajan/floormarks/releases/tag/films), so that the tool itself stays small to download.

## Three stunts: a cut in the middle of the action

Three films of ten seconds. Each is two clips of five seconds, joined without cutting anything out. The cut comes when it is hardest: Kira is in the air, or a car is half-way through a spin. Each film was made twice with the same video model. The only difference is Floormarks.

| | The plan | With Floormarks | Script alone |
|---|---|---|---|
| **Blowout.** The third floor of a factory explodes and throws Kira over a parked car. Cut to the other side of the car. | [blowout.json](../examples/blowout.json) | [film](https://github.com/maheshyogarajan/floormarks/releases/download/films/blowout-with-floormarks.mp4) | [film](https://github.com/maheshyogarajan/floormarks/releases/download/films/blowout-script-alone.mp4) |
| **The Leap.** She sprints along shipping containers and jumps onto a moving van. Cut to the road ahead of the van. | [leap.json](../examples/leap.json) | [film](https://github.com/maheshyogarajan/floormarks/releases/download/films/leap-with-floormarks.mp4) | [film](https://github.com/maheshyogarajan/floormarks/releases/download/films/leap-script-alone.mp4) |
| **Stand-off.** A red car whips round in front of a black one. Cut to a view from straight above. | [standoff.json](../examples/standoff.json) | [film](https://github.com/maheshyogarajan/floormarks/releases/download/films/standoff-with-floormarks.mp4) | [film](https://github.com/maheshyogarajan/floormarks/releases/download/films/standoff-script-alone.mp4) |

### The cuts

| | Last picture before the cut | First picture after it |
|---|---|---|
| **Blowout**, the plan | ![Plan, before the cut](demo/cuts/blowout-plan-a.jpg) | ![Plan, after the cut](demo/cuts/blowout-plan-b.jpg) |
| With Floormarks: she is in the same place above the same car, and the same fireball is now seen from the side. She drops, and the burning slab lands on the roof. | ![Film, before the cut](demo/cuts/blowout-with-a.jpg) | ![Film, after the cut](demo/cuts/blowout-with-b.jpg) |
| Script alone: the camera does not change. The film goes on from the old view, and later the factory is another building. | ![Script alone, before the cut](demo/cuts/blowout-alone-a.jpg) | ![Script alone, after the cut](demo/cuts/blowout-alone-b.jpg) |
| **The Leap**, the plan | ![Plan, before the cut](demo/cuts/leap-plan-a.jpg) | ![Plan, after the cut](demo/cuts/leap-plan-b.jpg) |
| With Floormarks: she is in the same place above the van, arms wide, now seen from the road. She drops, lands and rides off on the roof. | ![Film, before the cut](demo/cuts/leap-with-a.jpg) | ![Film, after the cut](demo/cuts/leap-with-b.jpg) |
| Script alone: the van had come from ahead instead of from behind. After the cut she is missing. Then the old view comes back by itself. | ![Script alone, before the cut](demo/cuts/leap-alone-a.jpg) | ![Script alone, after the cut](demo/cuts/leap-alone-b.jpg) |
| **Stand-off**, the plan | ![Plan, before the cut](demo/cuts/standoff-plan-a.jpg) | ![Plan, after the cut](demo/cuts/standoff-plan-b.jpg) |
| With Floormarks: the red car is at the same angle of its spin, now seen from above, and turns on from there. | ![Film, before the cut](demo/cuts/standoff-with-a.jpg) | ![Film, after the cut](demo/cuts/standoff-with-b.jpg) |
| Script alone: the camera does not change. By the end the red car is another model. | ![Script alone, before the cut](demo/cuts/standoff-alone-a.jpg) | ![Script alone, after the cut](demo/cuts/standoff-alone-b.jpg) |

### How they were made

- Video model: Seedance 2.6 Flash through HeyGen, reference to video, 720p, 16:9. Date: 26 December 2026.
- **Both ways were given** the same story, the same words for the place, the people and the camera, and the same picture of each character. For the second clip both were also given the last frame of the first one, and were told that the camera is new.
- One exception: the script-alone clips of Blowout were made first, and did not yet get the description of the car, "hood down" and "no music".
- **Only the Floormarks way was given** the text of `prompt.txt`, the two plan pictures and the guide video of each clip.
- **Tries.** The Leap: two of each clip, both ways, and the films use the second ones. Stand-off: one of each clip, both ways. Blowout, script alone: two tries of the second clip, made from the first of two tries of the first clip. Blowout, with Floormarks: we changed the plan four times while we learnt how to steer fire and cars, and threw ten clips away. With the final plan the film uses the first try of each clip, not counting one that HeyGen refused because of its sound.
- The wording that Floormarks writes was improved while we made these films, so `pack` now writes a slightly better text than some of the clips were given.
- We judged the cuts by eye, and knew which clip was which. The pictures are above, so please look for yourself.

### What we learnt, and what went wrong

- **Tell fire, do not draw it.** We drew an orange ball, and the model made a glowing ball. We let the windows turn orange, and it made a flat band of fire. Then we drew nothing and wrote "blown out: a gigantic fireball rolls out of them" for second 3.2. That gave an explosion, on the right floor and at the right second.
- **A plain model close to the camera stays plain.** In one try the red car looked like our drawing, with flat panels and white wheels. One line of `look` ("four-door saloon of the 1990s, wet glossy paint, chrome trim") turned it into a real one.
- **What must never change belongs beside the person.** Kira's hood was up in the first try of The Leap, although "hood down" stood at the end of the text. It now stands where she is first named, and in the next try the hood was down. In Stand-off it is up all the same, both ways.
- **The last frame of the clip before can pull the film back.** In the first try of The Leap, both ways, the second clip ended on the picture it had started from, and she was in the air again. Floormarks now says that this view is never shown, and we put that picture before the plan pictures.
- In Blowout, she does not land like a person: she floats over the car and folds up on the road like a doll. The places are right, the weight is not. The blast is slower than in real life too, and the roof of the car is not really crushed.
- In The Leap the light is different after the cut, and the camera ends higher and farther away than planned.
- In Stand-off, the tall thing behind the cars was planned as a harbour crane, but the text did not say so. The model made a concrete pillar, and we changed the plan to match. Floormarks now names things that come into view later.
- The script-alone clips are often the livelier pictures, with a close camera and a bigger fireball. They just do not fit together. A plan can have a close camera too, but you have to plan it.
- The sound comes from the video model and changes at the cut.

## The Red Door: one script, two films

A fight on a roof in the rain, in three clips of six seconds. Kira runs for a red door, and Rook stands in her way. The film was made twice with the same video model. The only difference is Floormarks.

- [The comparison](https://github.com/maheshyogarajan/floormarks/releases/download/films/red-door-compare.mp4), 36 seconds: both films side by side, with the plan
- [Without Floormarks](https://github.com/maheshyogarajan/floormarks/releases/download/films/red-door-script-alone.mp4): the script alone
- [With Floormarks](https://github.com/maheshyogarajan/floormarks/releases/download/films/red-door-with-floormarks.mp4): the same script with the Floormarks plan. 1.5 seconds are cut out of scene 3, see below

![The cut between scene 1 and scene 2. Without Floormarks, he was by her shoulder with the baton up, and is now at her legs with the baton down. With Floormarks, he is at her feet with the baton up in both](demo/cut.jpg)

![Three plan pictures above the finished frames of the film](demo/plan_and_film.jpg)

### What to look for

Each cut goes to a new camera at the same moment. Nobody should have moved.

| Cut | Script alone | With Floormarks |
|---|---|---|
| Scene 1 to 2: Kira is flat on her back, Rook stands at her feet with the baton raised | Broken in both tries. In the film he jumps from her shoulder to her legs, and the baton is suddenly down. With the other try of scene 2 she is suddenly sitting up. | Held in both tries |
| Scene 2 to 3: Rook is on his back at the door, Kira crouches | Held in one of two tries. The film shows the good one. In the other, Rook lies on his back and is then sitting against the door. | Held in both tries. Kira's crouch is a little lower before the cut than after it. |

"Held" means: the two are in the same places, face the same way, and nobody has stood up, sat up or lain down. A knee nearer to the floor was not counted. The tries were joined first with first and second with second, and the film without Floormarks also uses second with first at the first cut. The AI assistant that made the films judged this by eye, and it knew which was which. The frames are in the films, so please look for yourself.

### Scores

The first and last frame of all 12 clips were read by an AI assistant that was not told which film they came from. It wrote down where each person was, the pose and the direction. Floormarks then compared that with the plan. A clip fits when everybody is within 10% of the picture and 45 degrees of the plan, in the same pose.

| | Scene 1 | Scene 2 | Scene 3 | Average | Clips that fit |
|---|---|---|---|---|---|
| Script alone | 87, 51 | 96, 76 | 82, 69 | 77 | 0 of 6 |
| With Floormarks | 100, 100 | 96, 96 | 96, 96 | 97 | 2 of 6 |

The four Floormarks clips that did not fit each had one fault: somebody was read as kneeling instead of crouching in the last frame.

Read this with care. The script-alone clips never saw the plan, so the score shows how closely Floormarks steers the model, not that the other clips are bad pictures. The fair test is the cuts above.

Every reading is in [scores.jsonl](demo/scores.jsonl).

### How it was tested

- Video model: Seedance 2.6 Flash through HeyGen, reference to video, 1080p, 16:9, six seconds a clip. Date: 25 December 2026.
- Three clips, two tries each, both ways: 12 clips. None was made again or left out. Each film shows one try of each clip, picked by eye: in both films the second try of scene 1 and the first try of scenes 2 and 3.
- Both ways were given the same story, the same words for the place, the people and the action, and the same two character pictures. The whole text for the script alone is in [script-alone.txt](demo/script-alone.txt).
- We did not test the common trick of starting a clip from the last frame of the one before. At both cuts the camera is new, so that frame does not fit.
- Only the film with Floormarks was given the Floormarks prompt (`prompt.txt`) and two plan pictures for each clip: the first and the last frame, from the full version.
- The plan is [red-door.json](../examples/red-door.json). `pack` makes the same pictures from it on your computer. The wording of the prompts has been improved a little since.

### What went wrong

- **1.5 seconds were cut out of scene 3** of the film with Floormarks. The two ran past each other too early and then jumped back. In the other try, Rook's white mask turned into a half mask with a black cap: the plain hair of the plan figure had leaked into the picture.
- **The water tank changes shape.** The words said "steel water tank", but the plan drew it as a box. So the model made it a box in scenes 1 and 3, and a round one in scene 2, where the plan camera did not see it. Where a shape matters, give the thing a real `shape` (full version).
- **The stairs change too.** They were not in the plan at all, so the model made them up anew in each scene, in both films.
- Kira's hood is down in scenes 1 and 2 and up in scene 3. The plan knows nothing about clothes. Say such things in the words for the person.
- Floormarks keeps the camera you plan, also when it is a calm one. The script-alone clips are closer and livelier pictures. If you want that, plan a closer camera.
- One story, one video model, two tries of each clip. That is a small test.

### An earlier test

Before this we made a one-minute film with another model, HeyGen Video 1: eight clips, two tries each, both ways. Read in the same way, the clips with Floormarks scored 93 and those from the script alone 55. In two cuts the camera changed while nobody moved. The script alone broke both in every try, and with Floormarks both held in every try. That film and its readings are not published here, so you have to take our word for it.

## The Strike: one fight, two camera plans

[Watch it](https://github.com/maheshyogarajan/floormarks/releases/download/films/the-strike.mp4), 27 seconds. Kira and Rook again, in one unbroken shot of ten seconds. The same fight was filmed with two camera plans: [a circle round it](../examples/strike-circle.json) and [from high above down to the ground](../examples/strike-from-above.json). Both files use the [character cards](../examples/characters) of the two.

![The camera plan and the film](demo/strike.gif)

We first had to find out how to steer such a shot. We tried it with the circle:

| What the video tool was given | Camera | Fight | Tries |
|---|---|---|---|
| First and last picture, and the text | hardly moves | natural | 2 |
| The same, and a video of the plan with drawn people in every moment | follows the plan | exact, but stiff: the model copies the drawings | 2 |
| The same, with people moved by a physics engine | follows the plan | a better fall, still stiff | 1 |
| The camera, marks on the floor and pictures of four moments | starts too close, then follows | lively, but one body loses its shape in the air | 1 |
| **The camera through the empty set, first and last picture, and the text** | **follows the plan** | **natural** | 1 |

So the last way became the standard one: `pack --guide 24`. The two clips in the film were then made with exactly what `pack` writes, one try each.

- Video model: Seedance 2.6 Flash through HeyGen, 26 December 2026. The last three rows were made in 720p, everything else in 1080p.
- We judged this by eye, side by side with the plan, and knew which clip was which. It is one fight and one video model.
- The plan knows only what is in it. The city, the light and the stairs are different in each clip. The model also adds small moves of its own, such as an extra swing.
- Between the first and the last picture the text leaves the movement to the model. Now it also says roughly where people are at each moment of the plan; when these two clips were made it did not. If a pose in the middle must be exact, use `--motion`, and accept the stiffness.

The people in the films are invented and were made by AI.
