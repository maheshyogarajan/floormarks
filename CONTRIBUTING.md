# Helping with Floormarks

## Tell us how your video tool did

This helps the most. Floormarks has been tried with only a few video models. Make a clip, compare it with the plan, and [open an issue](https://github.com/maheshyogarajan/floormarks/issues/new/choose) with the tool, the model and what happened. If you used `record`, add the line it wrote to `attempts.jsonl`.

## Report a bug

Send the scene file, the command and what it printed. A small scene file that shows the problem is best. Please leave out private names and pictures.

## Send code

1. Python 3.8 or newer, and only the standard library. People should never have to install anything.
2. Each skill folder must work on its own, so shared files are copied. Edit the originals only (`tools/sync.py` says which they are), then run `python3 tools/sync.py`.
3. Add a test for what you change, and run `python3 tests`. One group at a time also works: `python3 tests core`. The groups are `core`, `pose`, `body`, `skills`, `interface`, `camera` and `things`.
4. Say in plain words what was wrong and what is better now.

For a big change, open an issue first, so that we can agree on it before you spend time.

By sending code you agree that it is published under the [MIT License](LICENSE) of this project.
