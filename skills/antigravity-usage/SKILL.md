---
name: antigravity-usage
description: Show how much of the user's Antigravity quota is left (Gemini models, and Claude and GPT models; 5-hour and weekly limits) and when each resets. Use for /antigravity-usage and whenever the user asks about their Antigravity or Gemini usage, quota or limits, or how many lectures they can still run.
---

# Antigravity usage

Run this with Bash (no other tool, no sign-in needed):

```bash
~/.gemini/bin/agy.exe usage
```

Each output line is tab-separated: `<model group>  <limit name>  <% remaining>  <reset time in UTC>` (a meter at 100% may have no reset time).

Show the user a small table, one row per model group:

| Models | 5-hour left | Resets | Weekly left | Resets |
|---|---|---|---|---|

- Convert reset times to the user's local time with the day and time (for example "Fri 5:20 AM"), and add "in 2 h 10 min" for resets less than a day away. Get the local timezone from the system (`date`), not from guessing.
- Under the table, one line on what it means for lectures: /lecture-notes uses the **Gemini models** meter. Measured so far: a 71-minute video in captions mode (screenshots every 10 s, ~108k tokens) used about 15% of the 5-hour Gemini limit and 4% of the weekly one; a 2-hour lecture in full video mode used the whole 5-hour limit and about 25% of the weekly one. Audio mode costs about 2.5x captions mode. If a lecture has been run since the last check, say what it cost in percentage points.
- If the Gemini 5-hour limit is at 0%, say when it is back.
- If the command fails with a sign-in or auth error, tell the user to open Antigravity and sign in; you cannot do it for them. If `agy.exe` is missing, say the Antigravity CLI is not installed at that path.
