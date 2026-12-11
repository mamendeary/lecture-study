---
name: lecture-notes
description: Turn lecture or class videos into study material. Gemini goes through the video (slides, board and speech) through the Antigravity CLI, all parts at the same time, then you write the lecture's study guide. Use for /lecture-notes and whenever the user gives a lecture/class/professor video file, folder of videos or video link, or asks to go through lectures. Never read video frames yourself; always use this. For reviewing, quizzing or course-wide guides, use the study-guide skill instead.
---

# Lecture notes

Gemini goes through the lecture; you write the study material from Gemini's notes. Everything is automatic: the script downloads, cuts the lecture into parts and sends all parts to Gemini at once (one Antigravity request per part, in parallel).

## 0. Which course

The user takes multiple courses. Every lecture belongs in a course folder: `Documents\Lecture Notes\<course>\<lecture>\`.
- List the existing course folders (`ls ~/Documents/"Lecture Notes"`). Use the course the user names, or the one the video title clearly matches.
- If it matches none and the user named none, ask which course (offer the existing folders). Name new folders like `CS-101 Intro to Programming` (code + name when known).
- For a folder of videos, run them one after another in course order.

## 1. Get Gemini's notes

The user wants to SEE progress. Run each video in a visible Terminal tab with `mcp__terminal__run_in_terminal` (title "lecture notes"), then show that tab with `mcp__ccd_view__show_pane` (pane "terminal"):

```
python "${CLAUDE_SKILL_DIR}/lecture.py" "<file or URL>" --course "<course folder name>"
```

Then start a background Bash waiter that notifies you when it ends, instead of polling:

```bash
f=~/Documents/"Lecture Notes"/_last-run.txt; until [ -f "$f" ] && ! grep -q '^running' "$f"; do sleep 15; done; cat "$f"
```

The status file's first line is `done` (second line: the notes folder) or `failed` (second line: the reason). Read the terminal tab for details on failure. Run lectures one after another, never two at once (they share the status file and the quota).

- **Modes** (`--mode`, default `auto`). The user needs about 10 lectures per 5-hour Antigravity window, so default to the cheap modes:
  - `captions`: YouTube captions + one slide screenshot per 40 s. Cheapest: a 71-minute video with screenshots every 10 s cost ~108k tokens and took 3.5 minutes in parallel. `auto` uses it when a `.vtt` sits next to the video.
  - `audio`: audio + one screenshot per 40 s (about 2.5x captions). `auto` falls back to it when there are no captions. YouTube sometimes refuses caption downloads (HTTP 429); then it uses audio by itself.
  - `full`: Gemini watches every second of the video (~2M tokens per 2-hour lecture). Only when the user asks for maximum detail.
- Notes go to `<course>\<video name>\gemini-notes.md`.
- If a URL run fails after downloading, rerun on the downloaded file in `...\<video name>\_work\` instead of downloading again.
- Once every part has notes, the script deletes `_work` (the downloaded video, captions and parts) to save disk space; it is kept after any failure so a rerun can finish. A video file the user gave is never deleted, only the parts cut from it.
- **Number of agents is automatic**: the script picks the part length from the video length so all Gemini agents (one per part, all at once) finish in ~3.5 minutes, and the whole run takes ~5-6: 30-min parts, so a 2-hour lecture gets 4 agents (fewer agents save ~9k tokens of start-up each); at most 12 agents (longer videos get longer parts). It prints its plan and each agent's real time: if real times differ a lot from the estimate, update `AGENT_START_S` / `AGENT_S_PER_MIN` in lecture.py. Cutting all parts takes ~20 s.
- Optional: `--out <folder>`, `--model <model>` (or env `LECTURE_GEMINI_MODEL`), `--minutes N` (force a part length).
- Site needs a sign-in (Panopto, Kaltura, Canvas, Moodle, D2L…): ask the user which browser they are signed in with, then add `--cookies-from-browser chrome` (or `edge`, `firefox`). If yt-dlp still cannot get it, ask the user to download the video and give you the file.
- Gemini runs through the Antigravity CLI (`~\.gemini\bin\agy.exe`), using the user's Antigravity Gemini quota, which they want. Default model `gemini-4-carbon-medium`. List models with `agy models`; check quota with `agy usage` and warn the user before a batch if the Gemini limit is low.
- Resuming keeps finished parts only when part length and mode match, so rerun with the same options. A failed part does not lose the others: rerunning redoes only the missing parts. Lecture 1 ("Server Side Programming - 1") was done in 10-minute full-video parts: finish its last 4 minutes with `--minutes 10 --model gemini-4-carbon-high --mode full`.
- After each run the terminal shows tokens per part; tell the user the cost.
- Quota error (`RESOURCE_EXHAUSTED`, "Individual quota reached ... Resets in Xh"): tell the user the reset time, write the study guide from the parts already done, and rerun the same command after the reset.
- Antigravity auth error: tell the user to open Antigravity and sign in again. You cannot do this for them.
- Gemini says the file is too large: rerun with `--minutes 15`, or set env `LECTURE_MAX_MB` lower.

## 2. Write the lecture's study guide

Read `gemini-notes.md` and write `study-guide.md` in the same folder:

1. **Summary**: one paragraph, then the lecture's structure with timestamps.
2. **Key points and definitions**: everything a student must know, formulas included.
3. **Likely test questions**: 10–20 questions in the styles exams use (definitions, explain, compare, calculate, apply), each with a short answer and the timestamp it comes from. Rank the ones backed by exam signals first.
4. **Hidden hints**: things said in passing, repeated, answered for a student, or flagged as important that are easy to miss in the slides. Quote the professor and give the timestamp.
5. **Logistics**: deadlines, readings, exam dates/format.
6. **Regular practices used**: the lecturer's own methods and logic style, so the student's answers and code match what the professor expects: the steps they follow to solve a problem, how they write and structure code (naming, layout, comments, patterns they always use or warn against), their notation and the exact way they phrase definitions. Show each one the way the lecturer does it, with a short example in their style, and write it the way a human student would in their notes, not like a generic AI summary. Take it from the "Methods and style" section of Gemini's notes.

Only use what is in Gemini's notes; mark anything you infer as such.

Then tell the user where the file is, give a short summary in chat, and say that `/study-guide <course>` updates the course's week and chapter guide.
