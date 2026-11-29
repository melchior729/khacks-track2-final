"""v2 Assembler: real webm footage + events.jsonl -> EN/FR mp4s with caption
cards at stage boundaries.

Input (all produced by video_record.py v2):
  .agent_tmp/video2/raw_video/page@*.webm    full reviewer journey
  .agent_tmp/video2/anon_video/page@*.webm   anonymous passport segment
  .agent_tmp/video2/events.jsonl             stage -> wall-clock timestamps

Timeline mirrors v1's SCREENS/LEAD structure (screen beats + lead cards),
keyed to v2 stage names. Output: .agent_tmp/video_out/amb230_dpp_demo_{en,fr}.mp4
(1920x1080 @ 24 fps, 0.4 s crossfades).
"""
import json
import subprocess
from pathlib import Path

A = Path(r"D:\hackathon\track2\.agent_tmp")
V2 = A / "video2"
CARDS = A / "video_cards"
OUT = A / "video_out"
OUT.mkdir(exist_ok=True)
FPS = 24
XF = 0.4

RAW = sorted((V2 / "raw_video").glob("page@*.webm"))[0]
ANON = sorted((V2 / "anon_video").glob("page@*.webm"))[0]
BOOK = sorted((V2 / "book_video").glob("page@*.webm"))[0]
with (V2 / "events.jsonl").open() as f:
    EV = [json.loads(line) for line in f if line.strip()]
T = {}
for e in EV:
    T.setdefault(e["stage"], e["t"])
t0 = T["VIDEO_START"]
T = {k: v - t0 for k, v in T.items()}


def webm_len(path: Path) -> float:
    r = subprocess.run(["ffmpeg", "-i", str(path)], capture_output=True, text=True)
    for line in r.stderr.splitlines():
        if "Duration:" in line:
            h, m, s = line.split("Duration:")[1].split(",")[0].strip().split(":")
            return int(h) * 3600 + int(m) * 60 + float(s)
    raise RuntimeError(f"no duration found for {path}")


RAW_LEN = webm_len(RAW)
ANON_LEN = webm_len(ANON)
BOOK_LEN = webm_len(BOOK)
with (V2 / "events.jsonl").open() as f:
    EV2 = [json.loads(line) for line in f if line.strip()]
B = {}
for e in EV2:
    if e["stage"].startswith("B"):
        B.setdefault(e["stage"], e["t"])
bt0 = B["B01_login"]
B = {k: v - bt0 for k, v in B.items()}

# (source, stage_key or None, hold secs, explicit start secs)
# stage None -> use explicit start (None+positive off: absolute; negative: tail).
# Events come from events.jsonl (T*) and the bookend events block (B*).
SCREENS = [
    (BOOK, "B01_login", 3.0, 0.0),              # NEW: typing the login
    (BOOK, "B03_dashboard", 3.2, 0.0),          # NEW: reviewer dashboard
    (BOOK, "B05_order_top", 4.2, 0.0),          # NEW: click-through to the PO
    (RAW, "T04_hover_sources", 5.0, 0.0),       # cited sources
    (RAW, "T06_email_review", 5.5, 0.0),        # email requirements
    (RAW, "T06_after_confirm", 4.0, 0.0),       # requirements confirmed
    (RAW, "T08_first_rows", 5.5, 0.0),          # datasheet lot claims
    (RAW, "T09_pool_note", 5.0, 0.0),           # typical-vs-lot note
    (RAW, "T10_pending_look", 5.0, 0.0),        # requirement pending
    (RAW, "T11_after_request", 4.5, 0.0),       # follow-up recorded
    (RAW, "T12_load", 3.5, 0.0),                # evidence panel top
    (RAW, "T13_after_approve", 5.5, 0.0),       # weight approved
    (RAW, "T14_published_view", 5.5, 0.0),      # publish done
    (ANON, None, 4.0, 0.0),                     # anon passport EN (from 0)
    (ANON, None, 3.8, -1.0),                    # anon passport FR (last 3.8 s)
    (BOOK, "B_order_final", 4.0, 0.0),          # NEW: final-state order view
    (BOOK, "B_req_followup", 3.6, 0.0),         # NEW: follow-up + pending
    (BOOK, "B_lots", 3.4, 0.0),                 # NEW: lots table + card tail
]

# screen beat index -> caption cards preceding it (card key, secs)
LEAD = {
    0: [("t1", 4.0)],      # "Sign in as the reviewer" before login footage
    3: [("t2", 4.0)],      # "Order with its cited evidence" before sources view
    4: [("replay", 7.0), ("t3", 4.0)],   # replay disclosure + email import card
    6: [("t4", 4.0)],      # "Import the French supplier datasheet"
    8: [("t5", 4.5)],      # "Missing link: order to material lot"
    11: [("tw1", 5.0)],    # "Product weight: two sources disagree"
    12: [("t7", 4.0)],     # "Publish a versioned snapshot" before publish done
    13: [("t8", 5.0)],     # "The public passport, signed out"
    15: [("t2", 4.0)],     # cited-evidence card again over the final order view
}


def norm_card(path: Path, secs: float, dst: Path) -> None:
    cmd = ["ffmpeg", "-y", "-loop", "1", "-i", str(path),
           "-t", str(secs), "-r", str(FPS),
           "-vf", "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", str(dst)]
    subprocess.run(cmd, check=True, capture_output=True)


def norm_clip(src: Path, start: float, secs: float, dst: Path) -> None:
    cmd = ["ffmpeg", "-y", "-ss", f"{start:.2f}", "-i", str(src),
           "-t", str(secs), "-r", str(FPS),
           "-vf", "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1",
           "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(dst)]
    subprocess.run(cmd, check=True, capture_output=True)


def build(lang: str) -> None:
    items = []  # (kind, path, start, secs)
    items.append(("card", CARDS / lang / "title.png", 0.0, 5.0))
    for i, (src, stage, hold, off) in enumerate(SCREENS):
        for ckey, csecs in LEAD.get(i, []):
            items.append(("card", CARDS / lang / f"{ckey}.png", 0.0, csecs))
        total = {"R": RAW_LEN, "A": ANON_LEN, "B": BOOK_LEN}[
            "R" if src == RAW else "A" if src == ANON else "B"]
        start = off if stage is None else (
            T[stage] if stage.startswith("T") else B[stage])
        if start < 0:            # anchor to the clip's tail
            start = max(0.0, total + start)
        start = min(start, max(0.0, total - hold - 0.1))
        items.append(("vid", src, start, hold))

    norm = []
    for j, (kind, path, start, secs) in enumerate(items):
        dst = OUT / f"{lang}_c{j:02d}.mp4"
        if kind == "card":
            norm_card(path, secs, dst)
        else:
            norm_clip(path, start, secs, dst)
        norm.append(dst)

    durs = [it[3] for it in items]
    n = len(norm)
    inputs = []
    for c in norm:
        inputs += ["-i", str(c)]
    filters = []
    last = "[0:v]"
    offset = durs[0] - XF
    for j in range(1, n):
        label = f"[v{j}]"
        filters.append(
            f"{last}[{j}:v]xfade=transition=fade:duration={XF}:offset={offset:.3f}{label}")
        last = label
        if j < n - 1:
            offset += durs[j] - XF
    filters.append(f"{last}format=yuv420p[vout]")
    ff = ["ffmpeg", "-y"] + inputs + [
        "-filter_complex", ";".join(filters),
        "-map", "[vout]", "-r", str(FPS),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an",
        str(OUT / f"amb230_dpp_demo_{lang}.mp4")]
    r = subprocess.run(ff, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"assemble failed for {lang}:\n{r.stderr[-2000:]}")
    for c in norm:
        c.unlink()
    print(lang, "done")


build("en")
build("fr")
print("both cuts done ->", OUT)
