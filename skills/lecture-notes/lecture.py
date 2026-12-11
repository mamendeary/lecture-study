"""Hand a lecture to Gemini (through the Antigravity CLI) and save its timestamped notes.

Usage: python lecture.py <file-or-URL> [--mode auto|captions|audio|full] [--minutes N] [--model M]
                         [--out DIR] [--cookies-from-browser B] [--dry-run]
Downloads URLs (with captions) via yt-dlp, cuts the lecture into parts and gives Gemini either
captions + slide screenshots, audio + slide screenshots (both ~10x cheaper), or the full video.
Writes <out>/gemini-notes.md.
"""
import argparse, json, os, re, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

MAX_PART_MB = float(os.environ.get("LECTURE_MAX_MB", 40))  # shortcut: untested above ~12 MB with agy; lower it if big parts fail to load

# How many Gemini agents (one per part, all running at once) so the Gemini step stays under GEMINI_TARGET_S.
# An agent's time ~ AGENT_START_S to start and load files + AGENT_S_PER_MIN per minute of lecture.
# shortcut: fitted from one 3-agent run (25-min parts took 164-210 s); refit after timing real lectures.
AGENT_START_S, AGENT_S_PER_MIN = 90, 4
GEMINI_TARGET_S = 210  # gives 30-min parts (4 agents for a 2-hour lecture): half the agents, ~3.5 min Gemini step
MAX_AGENTS = 12        # past this, extra agents save seconds but each costs ~10k tokens of setup


PROGRESS = Path.home() / "Documents" / "Lecture Notes" / "_progress.json"  # read by the lecture-band bar


def progress(fresh=False, **kw):
    """Record the run's live state (phase, agents, parts, ETA) for the bar above the prompt."""
    state = {} if fresh or not PROGRESS.exists() else json.loads(PROGRESS.read_text(encoding="utf-8") or "{}")
    state.update(kw, updated=time.time())
    tmp = PROGRESS.with_suffix(".tmp")
    tmp.write_text(json.dumps(state), encoding="utf-8")
    os.replace(tmp, PROGRESS)  # whole file at once, so the bar never reads half of it


def plan_parts(total_sec):
    """Part length in minutes so every agent finishes within GEMINI_TARGET_S (at most MAX_AGENTS agents)."""
    minutes = max(5, min(30, (GEMINI_TARGET_S - AGENT_START_S) // AGENT_S_PER_MIN))  # 30 with the numbers above
    if total_sec / (minutes * 60) > MAX_AGENTS:  # very long video: fewer, longer parts
        minutes = int(-(-total_sec // (60 * MAX_AGENTS)))
    return minutes


def estimate(total_sec, minutes):
    agents = int(-(-total_sec // (minutes * 60)))
    return agents, AGENT_START_S + AGENT_S_PER_MIN * min(minutes, total_sec / 60)

SLIDE_EVERY = 40  # seconds of lecture per slide frame in the cheap modes

# What Gemini gets per mode, and how its timestamps map to the full lecture.
INPUTS = {
    "full": "video.mp4: the lecture video with sound. Its time 0:00 is {offset} in the full lecture, so add {offset} to every time.",
    "audio": ("slides.mp4: a slideshow of the screen and board, ONE frame per 40 seconds of lecture; the real lecture "
              "time is printed in the top-left corner of every frame.\n- audio.mp3: the full sound of this part. Its time "
              "0:00 is {offset} in the full lecture, so add {offset} to times you take from it."),
    "captions": ("slides.mp4: a slideshow of the screen and board, ONE frame per 40 seconds of lecture; the real lecture "
                 "time is printed in the top-left corner of every frame.\n- transcript.txt: auto-generated captions of "
                 "everything said, with real lecture times. Captions can mishear technical words: use the slides to fix them."),
}

PROMPT = """This is part {n} of {total} of a university lecture, starting at {offset}. Give every timestamp as time in the FULL lecture.

Go through all of it: slides, board and speech. Write detailed Markdown notes:

## Topics covered
Each topic with its timestamp and a thorough explanation of what was taught, including formulas, definitions, examples and diagrams (describe them).

## Exam signals
Every moment the professor signals importance: says it is important, will be on the test/exam/quiz, "know this", "remember", repeats a point, slows down, writes it twice, comes back to it later, or says "this is a common mistake". Quote their words and give the timestamp.

## Said in passing
Side remarks, asides, anecdotes, answers to student questions, and things mentioned briefly but not on the slides that could still be tested.

## Methods and style
How the professor works, so a student can copy it: the steps they follow to solve problems, how they write and structure code or worked examples (naming, layout, comments, patterns they always use or warn against), their notation, and the exact wording of their definitions. Quote or copy their examples with timestamps.

## Slide and board text
Key text, equations and lists shown on screen, with timestamps.

## Assignments and logistics
Deadlines, readings, exam dates or format, and anything else announced.

Be complete rather than brief. Do not invent content that is not in the lecture."""


def run(cmd, live=False, **kw):
    """live=True shows the tool's own progress in the terminal instead of capturing it."""
    if live:
        if subprocess.run(cmd, **kw).returncode:
            sys.exit(f"[lecture] {Path(cmd[0]).name} failed (see its output above)")
        return ""
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)
    if r.returncode:
        sys.exit(f"[lecture] {Path(cmd[0]).name} failed:\n{(r.stderr or r.stdout)[-2000:]}")
    return r.stdout


def step(n, text):
    print(f"\n=== Step {n}/3: {text} ===", flush=True)


def refresh_path():
    """Pick up tools installed after this terminal or app was opened."""
    import winreg
    parts = []
    for root, key in [(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                      (winreg.HKEY_CURRENT_USER, "Environment")]:
        try:
            with winreg.OpenKey(root, key) as k:
                parts.append(os.path.expandvars(winreg.QueryValueEx(k, "Path")[0]))
        except OSError:
            pass
    os.environ["PATH"] = os.pathsep.join(parts + [os.environ.get("PATH", "")])


def tool(name):
    path = shutil.which(name)
    if not path:
        sys.exit(f"[lecture] {name} is not installed or not on PATH (open a new terminal after installing).")
    return path


def hms(seconds):
    s = int(seconds)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


def download(url, work, cookies):
    cmd = [tool("yt-dlp"), "-f", "bv*[height<=720]+ba/b[height<=720]/b", "--merge-output-format", "mp4",
           "-o", str(work / "%(title).80B.%(ext)s"), "--no-playlist",
           "--write-subs", "--write-auto-subs", "--sub-langs", "en.*,en", "--sub-format", "vtt",
           "--ignore-errors",  # missing captions must not stop the download
           "--print-to-file", "after_move:filepath", str(work / "_path.txt"), url]
    if cookies:
        cmd[1:1] = ["--cookies-from-browser", cookies]
    path_file = work / "_path.txt"
    path_file.unlink(missing_ok=True)
    code = subprocess.run(cmd).returncode  # nonzero also when only the captions failed (e.g. YouTube 429)
    if not path_file.exists():
        sys.exit(f"[lecture] yt-dlp could not download the video (exit {code}, see its output above)")
    if code:
        print("[lecture] captions could not be downloaded; using audio + slides instead", flush=True)
    return Path(path_file.read_text(encoding="utf-8").strip().splitlines()[-1])


def load_captions(video):
    """(seconds, line) pairs from a .vtt next to the video, with YouTube's rolling repeats removed."""
    vtts = sorted(video.parent.glob(glob_escape(video.stem) + "*.vtt"))
    if not vtts:
        return []
    lines, last, t = [], None, 0
    for raw in vtts[0].read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"(?:(\d+):)?(\d\d):(\d\d)\.\d+ -->", raw)
        if m:
            t = int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
            continue
        text = re.sub(r"<[^>]+>", "", raw).strip()
        if text and text != last and not text.startswith(("WEBVTT", "Kind:", "Language:")):
            lines.append((t, text))
            last = text
    return lines


def glob_escape(s):
    return re.sub(r"([\[\]*?])", r"[\1]", s)


def transcript(captions, start, end):
    """Captions between start and end, one line per 30 s, each starting with the real lecture time."""
    buckets = {}
    for t, text in captions:
        if start <= t < end:
            buckets.setdefault(t // 30 * 30, []).append(text)
    return "\n".join(f"[{hms(b)}] {' '.join(words)}" for b, words in sorted(buckets.items()))


def duration(video):
    out = run([tool("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "json", str(video)])
    return float(json.loads(out)["format"]["duration"])


def make_parts(video, work, minutes, total_sec, mode, captions):
    """Cut the lecture into folders part_000, part_001... of exactly `minutes`, holding what Gemini gets.
    Each part is cut on its own (ffmpeg's segment muxer cuts only at keyframes and put the audio 22 s
    out of sync), so part i starts at exactly i * minutes. All parts are cut at the same time.
    Full mode halves the length until parts fit."""
    ffmpeg = [tool("ffmpeg"), "-y", "-v", "error"]
    while True:
        for old in work.glob("part_*"):
            shutil.rmtree(old) if old.is_dir() else old.unlink()
        seg = minutes * 60
        count = int(-(-total_sec // seg))
        parts = [work / f"part_{i:03d}" for i in range(count)]
        print(f"[lecture] cutting {count} parts of {minutes} min at the same time ({mode})...", flush=True)
        started = time.time()

        def cut_part(i):
            start, d = i * seg, parts[i]
            d.mkdir()
            cut = ["-ss", str(start), "-t", str(seg), "-i", str(video)]
            if mode == "full":
                run(cmd=ffmpeg + cut + ["-vf", "fps=1,scale=-2:'min(720,ih)'", "-c:v", "libx264",
                     "-preset", "veryfast", "-crf", "30", "-c:a", "aac", "-b:a", "32k", "-ac", "1", str(d / "video.mp4")])
            else:
                # one frame per SLIDE_EVERY s, stamped with the real lecture time, played back at 1 frame/s
                stamp = (f"drawtext=fontfile='C\\:/Windows/Fonts/arial.ttf':text='%{{pts\\:hms\\:{start}}}':"
                         "x=10:y=10:fontsize=32:fontcolor=yellow:box=1:boxcolor=black@0.7")
                # select by real time: the fps filter padded the start with repeated frames after -ss
                pick = f"select='isnan(prev_selected_t)+gte(t-prev_selected_t\\,{SLIDE_EVERY})'"
                # decode keyframes only: ~10x faster, and frames land within a few s of every SLIDE_EVERY
                run(cmd=ffmpeg + ["-skip_frame", "nokey"] + cut + ["-vf", f"{pick},scale=-2:'min(720,ih)',{stamp},setpts=N/TB",
                     "-r", "1", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "28", str(d / "slides.mp4")])
                if mode == "audio":
                    run(cmd=ffmpeg + cut + ["-vn", "-ac", "1", "-c:a", "libmp3lame", "-b:a", "32k",
                         str(d / "audio.mp3")])
                else:
                    (d / "transcript.txt").write_text(transcript(captions, start, start + seg) or "(no speech captioned)",
                                                      encoding="utf-8")
            print(f"      part {i + 1}/{count} ready ({time.time() - started:.0f}s)", flush=True)

        with ThreadPoolExecutor(min(count, os.cpu_count() or 4)) as pool:
            list(pool.map(cut_part, range(count)))  # list() re-raises the first failure
        biggest = max(f.stat().st_size for p in parts for f in p.iterdir()) / 1e6
        if mode != "full" or biggest <= MAX_PART_MB or minutes <= 5:
            return parts, minutes
        print(f"[lecture] parts up to {biggest:.0f} MB at {minutes} min; too big for Gemini, retrying shorter", flush=True)
        minutes = max(5, minutes // 2)


def cleanup(work, parts, delete_video):
    """Free disk space once Gemini's notes are saved. A downloaded video goes with the rest of _work;
    a video the user gave us lives outside _work and is never touched."""
    targets = [work] if delete_video else parts
    size = sum(f.stat().st_size for t in targets if t.exists() for f in t.rglob("*") if f.is_file())
    for t in targets:
        shutil.rmtree(t, ignore_errors=True)
    return size


def expected_tokens(part, mode):
    """Rough tokens Gemini should read if it really loaded the files (258 per frame, 32 per s of audio)."""
    if mode == "full":
        return 290 * duration(part / "video.mp4")
    tokens = 258 * duration(part / "slides.mp4")  # 1 frame per second of slideshow
    if mode == "audio":
        tokens += 32 * duration(part / "audio.mp3")
    else:
        tokens += len((part / "transcript.txt").read_text(encoding="utf-8")) / 4
    return tokens


AGY = Path.home() / ".gemini" / "bin" / "agy.exe"  # Antigravity CLI: uses the user's Antigravity quota


def ask_gemini(part, n, total, offset, model, mode):
    if not AGY.exists():
        sys.exit(f"[lecture] Antigravity CLI not found at {AGY}")
    prompt = ("First load EVERY file listed below from the current folder with your read_file tool (it supports "
              "video, audio and text), and go through all of each. Do NOT run shell commands or use any other tool. "
              "Then answer in text.\n\n- " + INPUTS[mode].format(offset=hms(offset)) + "\n\n"
              + PROMPT.format(n=n, total=total, offset=hms(offset)))
    need = 9000 + 0.5 * expected_tokens(part, mode)  # ~9k is what a call costs without loading anything
    for attempt in (1, 2):
        out = run([str(AGY), "-p", prompt, "--model", model, "--output-format", "json",
                   "--print-timeout", "900s"], cwd=part)  # never hang forever on one part
        result = json.loads(out)
        usage = result.get("usage") or {}
        seen = (usage.get("input_tokens") or 0) + (usage.get("cache_read_tokens") or 0)
        if result.get("response", "").strip() and seen >= need:
            return result["response"], seen
        print(f"      Gemini did not load the files (attempt {attempt}; {seen} tokens read, expected {need:.0f}+; "
              f"blocked: {result.get('denied_actions')})", flush=True)
    sys.exit(f"[lecture] Antigravity did not take in part {n}: {result.get('response', '')[:500]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source")
    ap.add_argument("--course", help="Course folder name, e.g. 'CS-101 Intro to Programming'")
    ap.add_argument("--out", help="Folder for the notes (default: Documents/Lecture Notes/<course>/<video name>)")
    ap.add_argument("--model", default=os.environ.get("LECTURE_GEMINI_MODEL", "gemini-4-carbon-medium"),
                    help="Antigravity model id (list them with: agy models)")
    ap.add_argument("--cookies-from-browser", help="e.g. chrome, edge: for sites that need your sign-in")
    ap.add_argument("--minutes", type=int, help="Part length; default: worked out from the video length")
    ap.add_argument("--mode", choices=["auto", "captions", "audio", "full"], default="auto",
                    help="auto = captions + slides if the video has captions, else audio + slides (both ~10x cheaper "
                         "than full); full = Gemini watches the whole video")
    ap.add_argument("--dry-run", action="store_true", help="Download and split only; skip Gemini")
    a = ap.parse_args()

    is_url = re.match(r"https?://", a.source)
    name = f"_downloading-{os.getpid()}" if is_url else Path(a.source).stem  # unique until the real title is known
    out = Path(a.out) if a.out else Path.home() / "Documents" / "Lecture Notes" / (a.course or "") / name
    work = out / "_work"
    work.mkdir(parents=True, exist_ok=True)

    progress(fresh=True, task="lecture", title=name if not is_url else "downloading...", phase="download",
             agents_total=0, agents_running=0, parts_done=0, parts_total=0, eta=None, started=time.time())
    step(1, "download" if is_url else "find video")
    video = download(a.source, work, a.cookies_from_browser) if is_url else Path(a.source)
    if not video.exists():
        sys.exit(f"[lecture] no such file: {video}")
    if is_url and not a.out:  # name the folder after the real title
        final = out.parent / video.stem
        if final.exists():  # rerun of a lecture: move the fresh download into its folder
            (final / "_work").mkdir(exist_ok=True)
            for f in work.iterdir():
                os.replace(f, final / "_work" / f.name)
            shutil.rmtree(out)
        else:
            out.rename(final)
        out, work = final, final / "_work"
        video = work / video.name

    total_sec = duration(video)
    captions = load_captions(video)
    mode = a.mode if a.mode != "auto" else ("captions" if captions else "audio")
    if mode == "captions" and not captions:
        sys.exit("[lecture] no captions (.vtt) found next to the video; use --mode audio")
    step(2, f"prepare {mode} parts ({hms(total_sec)} of video" + (", captions found)" if captions else ")"))
    minutes = a.minutes or plan_parts(total_sec)
    agents, secs = estimate(total_sec, minutes)
    print(f"[lecture] plan: {hms(total_sec)} of video -> {agents} Gemini agent(s) x {minutes} min, "
          f"Gemini step ~{secs / 60:.1f} min (estimate)", flush=True)
    progress(title=video.stem, phase="cutting", parts_total=agents, eta=time.time() + 20 + secs)
    parts, minutes = make_parts(video, work, minutes, total_sec, mode, captions)
    print(f"[lecture] {video.name}: {hms(total_sec)} in {len(parts)} part(s) of {minutes} min, mode {mode}", flush=True)
    if a.dry_run:
        progress(phase="done", eta=None)
        for p in parts:
            print(f"{p.name}: " + ", ".join(f"{f.name} {f.stat().st_size / 1e6:.1f} MB" for f in sorted(p.iterdir())))
        return out

    tag = f"of {minutes} min" + ("" if mode == "full" else f", {mode}")
    header = f"# Gemini notes: {video.stem}\n\nLength {hms(total_sec)}, {len(parts)} part(s), mode {mode}.\n"
    notes_file = out / "gemini-notes.md"
    # resume: keep parts already done in an earlier run with the same part length and mode
    earlier = notes_file.read_text(encoding="utf-8").split("\n---\n\n# Part ")[1:] if notes_file.exists() else []
    done = {int(s.split(" ", 1)[0]): s for s in earlier if len(s.strip()) > 200 and s.split("\n", 1)[0].endswith(tag + ")")}
    todo = [(i, p) for i, p in enumerate(parts, 1) if i not in done]
    step(3, f"Gemini goes through {len(todo)} part(s) AT THE SAME TIME" + (f" ({len(done)} already done)" if done else ""))
    print(f"[{'#' * len(done)}{'-' * len(todo)}] usually 3-5 minutes in all; the bar moves as each part finishes...", flush=True)

    def save():  # parts finish in any order; keep the file in lecture order
        notes_file.write_text(header + "".join("\n---\n\n# Part " + done[i] for i in sorted(done)), encoding="utf-8")

    started, total_tokens, failed = time.time(), 0, []
    progress(phase="gemini", agents_total=len(todo), agents_running=len(todo), parts_done=len(done),
             parts_total=len(parts), eta=started + estimate(total_sec, minutes)[1] if todo else None)
    with ThreadPoolExecutor(max(1, len(todo))) as pool:
        jobs = {pool.submit(ask_gemini, p, i, len(parts), (i - 1) * minutes * 60, a.model, mode): i for i, p in todo}
        for finished, job in enumerate(as_completed(jobs), 1):
            i = jobs[job]
            progress(agents_running=len(todo) - finished)
            try:
                notes, tokens = job.result()
            except SystemExit as e:  # one failed part must not lose the others
                failed.append(f"part {i}: {e}")
                print(f"      part {i} FAILED: {e}", flush=True)
                continue
            total_tokens += tokens
            done[i] = f"{i} (from {hms((i - 1) * minutes * 60)}, {tag})\n\n{notes.strip()}\n"
            save()
            progress(parts_done=len(done), tokens=total_tokens)
            print(f"[{'#' * len(done)}{'-' * (len(parts) - len(done))}] part {i} done after "
                  f"{time.time() - started:.0f}s ({tokens:,} tokens)", flush=True)
    print(f"[lecture] Gemini read {total_tokens:,} tokens in this run", flush=True)
    if failed:
        sys.exit("[lecture] some parts failed; finished parts are saved, so rerunning the same command "
                 "redoes only these:\n" + "\n".join(failed))
    if len(done) != len(parts):  # never free space before every part has notes
        sys.exit(f"[lecture] only {len(done)} of {len(parts)} parts have notes; working files kept, rerun to finish")
    ours = bool(is_url) or work.resolve() in video.resolve().parents  # our download, even when rerun by path
    freed = cleanup(work, parts, delete_video=ours)
    print(f"[lecture] every part analysed; deleted working files ({freed / 1e6:.0f} MB freed)"
          + ("" if ours else "; your own video file was kept"), flush=True)
    progress(phase="done", agents_running=0, eta=None, finished=time.time())
    print(f"\n[{'#' * len(parts)}] ALL DONE. Notes: {out / 'gemini-notes.md'}", flush=True)
    return out


if __name__ == "__main__":
    refresh_path()
    status = Path.home() / "Documents" / "Lecture Notes" / "_last-run.txt"
    status.parent.mkdir(parents=True, exist_ok=True)
    status.write_text("running\n", encoding="utf-8")
    try:
        status.write_text(f"done\n{main()}\n", encoding="utf-8")
    except BaseException as e:  # tells Claude, which is waiting on this file, how it ended
        reason = str(e) if isinstance(e, SystemExit) else repr(e)
        status.write_text(f"failed\n{reason}\n", encoding="utf-8")
        progress(phase="failed", agents_running=0, eta=None, reason=reason[:200])
        raise
