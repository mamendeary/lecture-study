# lecture-study

A Claude Code plugin that turns lecture videos into study material.

- **`/lecture-study:lecture-notes <video file, folder or link>`**: Gemini goes through the lecture (slides, board and speech) through the Antigravity CLI, with one Gemini agent per part, all at once. Claude then writes a study guide: summary, key points, likely test questions with answers, things said in passing that could be tested, the lecturer's own methods, and to-dos.
- **`/lecture-study:study-guide <course>`**: a course guide by week and by topic, then "review chapter 2" gives a review and a live quiz, and tracks weak topics between sessions.
- **`/lecture-study:antigravity-usage`**: how much of your Antigravity limits is left and when they reset.
- **A bar above the prompt**: Antigravity usage, agents working, ETA and the current lecture.
- **`/ui`**: hides the bar, or brings it back. The choice is remembered in every session.

## What it looks like

![lecture-study running on a 2-hour lecture](docs/screenshot.png)

1. **One command** starts it, with a video link, a file or a folder.
2. **Course folders:** each lecture is filed under its course; for a new course it asks for the name.
3. **Live progress** in a terminal tab beside the chat: download, cutting, then Gemini.
4. **Automatic agent count:** one Gemini agent per 30 minutes of lecture (4 for a 2-hour lecture), all at once. The screenshot shows an older run with 8 agents x 15 minutes.
5. **The bar above the prompt:** Antigravity limits left (5-hour and weekly), agents working, ETA and the lecture in progress.

## Needs

- **Windows** (the script uses a Windows font and the Antigravity `.exe`)
- **Python 3.10+**
- **ffmpeg** (cuts lectures into parts, takes slide screenshots, pulls out audio) and **yt-dlp** (downloads videos and captions)
- **The Antigravity CLI** (`~/.gemini/bin/agy.exe`), signed in with a Google AI plan

Install Python, ffmpeg and yt-dlp with winget in PowerShell, then close and reopen PowerShell (or restart Claude) so the new commands are found:

```powershell
winget install Python.Python.3.12
winget install Gyan.FFmpeg
winget install yt-dlp.yt-dlp
```

Notes are saved in `Documents\Lecture Notes\<course>\<lecture>\`. Downloaded videos are deleted once every part has been analysed.

## Install

```
/plugin marketplace add mamendeary/lecture-study
/plugin install lecture-study@lecture-study
```

## Problems we hit and how we fixed them

| Problem | What we did |
|---|---|
| Gemini CLI turned out to share the Antigravity quota on a Google AI Pro plan, and wasn't signed in | Switched to the Antigravity CLI (`agy`), which was already signed in and offers stronger models |
| OmniRoute could not carry video (no file-upload route) | Dropped the proxy idea; Gemini is called directly through Google's own CLI |
| First full run saved blank notes: the agent tried a shell command, which is blocked without approval, and gave up | The prompt now says to load files with its file tool only; the script checks how many tokens Gemini actually read and retries, then fails loudly instead of saving empty notes |
| Parts came out 1–14 minutes long and the audio started ~22 s late | Each part is cut with an exact start and length (`-ss`/`-t`) instead of the segment muxer |
| `fps=1/30` repeated the first frames, so screenshot times were wrong | Time-based frame selection with the real lecture time stamped on each screenshot |
| One 2-hour lecture used the whole 5-hour Gemini limit (~2M tokens in full-video mode) | Cheaper modes: captions + a screenshot every 40 s (default), audio + screenshots as fallback; full video only on request |
| YouTube sometimes refuses caption downloads (HTTP 429) | The download keeps going and the lecture falls back to audio + screenshots |
| Gemini parts ran one after another, ~10–15 min per lecture | All parts go to Gemini at once; the number of agents is worked out from the video length (one per 30 minutes, max 12) |
| Cutting parts on the PC took ~2¾ min because every frame was decoded | Parts are cut in parallel and only keyframes are decoded: 17 s for a 2-hour lecture |
| A hung request could block a run forever | A 15-minute limit per part, and a rerun redoes only the parts that are missing |
| No way to see progress | The script writes progress to a file; the run shows in a terminal tab and the bar above the prompt counts down |
| The bar only showed in the session that built it | Moved it from a session-only test mod into the plugin so every session loads it |
| Downloaded videos (often 200 MB+) piled up on disk, and a rerun could leave a download in a stray `lecture` folder | Once every part has notes, the downloaded video, captions and parts are deleted; after a failure they are kept so a rerun can finish. Downloads use a unique temporary folder and are moved into the lecture folder. A video you supply yourself is never deleted |
| Two loose skill folders were hard to manage | Packaged everything as one plugin with a local marketplace |
