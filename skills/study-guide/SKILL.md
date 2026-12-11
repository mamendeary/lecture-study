---
name: study-guide
description: Course study guides and live review from lecture notes made by /lecture-notes. Use for /study-guide, and whenever the user asks to review or study a chapter, topic or week, to be quizzed or tested, to prepare for an exam, or what a course has covered so far, for the courses in Documents\Lecture Notes. Works only from saved notes; never runs Gemini.
---

# Study guide

Courses live in `~/Documents/Lecture Notes/<course>/`. Each lecture folder there holds `gemini-notes.md` (Gemini's detailed, timestamped notes) and `study-guide.md` (the lecture's guide). Work only from these files: never invent facts the notes do not contain, and say so when the notes are unclear.

## A. Build the course guide: `/study-guide <course>`

1. Find the course. No course given or no clear match: list the course folders and ask which (or do all when the user says "all").
2. Read every lecture's `study-guide.md`, and its `gemini-notes.md` where you need detail. Put lectures in teaching order (week number or date in the title/notes; otherwise folder dates).
3. Write `<course>/course-guide.md`:
   - **Header**: course name, the lectures included, the date built.
   - **## Weeks**: `### Week N: <lecture title>` for each lecture, 3–6 bullets on what was taught, and a link to that lecture's `study-guide.md`.
   - **## Chapters**: the material grouped by TOPIC across lectures (one topic can span several weeks), numbered in the order topics first appeared: `### Chapter 1: <topic>`. For each: the weeks and timestamps it comes from, key points, definitions, what the professor stressed (exam signals, quoted), hidden hints said in passing, and how the professor does it (their methods and style for this topic, from each lecture's "Regular practices used").
   - **## Deadlines and exams**: every date, deadline and exam format announced, with its source lecture.
   Keep chapter numbers stable when rebuilding: an existing chapter keeps its number, and new topics go at the end.
4. Show in chat: the week list (one line each) and the chapter list (one line each, with the weeks it covers), plus upcoming deadlines. End with: "Say *review chapter 2* (or a week or a topic) to study it."

Rebuild automatically before reviewing when a lecture folder is newer than `course-guide.md`, or no guide exists yet.

## B. Review and quiz: "review chapter 1", "quiz me on security", "review week 3"

1. Read the chapter or week in `course-guide.md`, the lecture notes it comes from, and `<course>/progress.md` if it exists. If the course is ambiguous, ask.
2. **Review first**: the chapter's key points in a short, readable form: definitions, what the professor stressed and the hidden hints, each with its week and timestamp. Keep it to what fits on one screen.
3. **Then a live quiz, one question at a time.** Ask a question and stop; wait for the user's answer before saying anything else. 6–10 questions per chapter, mixed like a real exam: multiple choice (4 options), short answer, and "explain why" or "what would happen if". Weight the questions toward what the professor flagged as important, and toward concepts listed as missed in `progress.md` (start with one or two of those when there are any).
4. After each answer: say whether it is correct, partly correct or wrong, give the right answer briefly with why, and cite the week and timestamp. Then ask the next question.
5. At the end: the score, the concepts missed, and what to review next. If the user stops early, end there and save what was answered.
6. Update `<course>/progress.md`: one row per quiz in a table (date, chapter or week, score, concepts missed), plus a **Weak concepts** list kept current (add the missed ones; remove a concept once the user answers it right in a later quiz).

## C. Other requests

Cheat sheets, flashcards, a mock exam for "midterm, weeks 1–6" and so on: build them from the same files, save them in the course folder, and rank by exam signals.
