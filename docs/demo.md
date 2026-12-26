# Two test films

- [The Red Door](#the-red-door-one-script-two-films): do people keep their places when the camera changes?
- [The Strike](#the-strike-one-fight-two-camera-plans): does the film follow a moving camera?

## The Red Door: one script, two films

A fight on a roof in the rain, in three clips of six seconds. Kira runs for a red door, and Rook stands in her way. The film was made twice with the same video model. The only difference is Floormarks.

- [The comparison](demo/compare.mp4), 36 seconds: both films side by side, with the plan
- [Without Floormarks](demo/without-floormarks.mp4): the script alone
- [With Floormarks](demo/with-floormarks.mp4): the same script with the Floormarks plan. 1.5 seconds are cut out of scene 3, see below

![The cut between scene 1 and scene 2. Without Floormarks, he was by her shoulder with the baton up, and is now at her legs with the baton down. With Floormarks, he is at her feet with the baton up in both](demo/cut.jpg)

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
- The plan is [red-door.json](../examples/red-door.json). `pack` makes the same pictures and prompts from it on your computer.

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

[Watch it](demo/the-strike.mp4), 27 seconds. Kira and Rook again, in one unbroken shot of ten seconds. The same fight was filmed with two camera plans: [a circle round it](demo/strike/circle.json) and [from high above down to the ground](demo/strike/from-above.json). Both files use the [character cards](demo/strike/characters) of the two.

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
- Between the first and the last picture you no longer say where people are. If a pose in the middle must be exact, use `--motion`, and accept the stiffness.

The people in the films are invented and were made by AI.
