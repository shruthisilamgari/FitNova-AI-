# Exercise videos

Every exercise in the Workout Library can have a demonstration video. Until its file is here, the library shows a placeholder that says the video still has to be added.

## Add a video

1. Save it as `frontend/videos/<category>/<exercise>.mp4`, for example `frontend/videos/chest/push-up.mp4`.
2. Optional: put a still picture beside it with the same name, for example `push-up.jpg`. It becomes the thumbnail. Without one, the first moment of the video is shown.
3. Open the library again. The video appears within a few seconds, with no restart.

This command copies a file to the right place and gives it the right name:

```powershell
python scripts/videos.py add "C:\path\to\my video.mp4" push-up
```

This one lists which exercises have a video and which file names are still missing:

```powershell
python scripts/videos.py
```

## Use another file name

`videos.json` points an exercise to any file in this folder. Paths start from this folder.

```json
{
  "push-up": { "video": "chest/my-recording.mp4", "poster": "chest/my-picture.jpg" },
  "plank": "abs/plank-front-view.mp4"
}
```

## Videos made by someone else

Name the maker with `credit`. It is shown under the player. Until the maker has agreed that you may publish the video, also add `"permission": false`: the video then plays while you build and try the app, but the public app (`APP_ENV=production`) shows the placeholder and refuses the file.

```json
"machine-fly": { "video": "chest/machine-fly.mp4", "credit": "@workit.app (Instagram)", "permission": false }
```

Once you have their permission in writing, change it to `true`. Leave their name or mark in the picture.

## The style to follow

- Vertical, 9:16, for example 1080 × 1920
- A realistic 3D anatomical mannequin with a white, faceless body, in a professional gym with realistic equipment
- One smooth, correct repetition after another, from more than one camera angle where that helps
- The working muscles glow in blue, green or orange
- The video shows this exercise and no other

Only publish videos you made or have the right to use.

## File format and size

Use MP4 with H.264 video, which every browser plays. 5 to 30 seconds and less than about 15 MB starts quickly on a phone. Save the file with "fast start" (also called "web optimised") so it can begin before it has fully arrived.

## Keep the videos on another server

Large collections are better kept in file storage than in the app itself. Set `VIDEO_BASE_URL` to the https address of the folder that holds them, and list every video in `videos.json`. FitNova then loads them from there.
