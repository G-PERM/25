"""Adds the latest full episodes from the OFFICIAL TMKOC YouTube channel to episodes.json.
Uses the YouTube Data API v3 (standard library only)."""
import datetime as dt
import json
import logging
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
JSON_PATH = BASE / "episodes.json"
LOG_PATH = BASE / "update.log"
KEY_FILE = BASE / "youtube_api_key.txt"

CHANNEL_ID = "UCnSFZ-olBoLGLRUS_3RI2Aw"          # official TMKOC channel only
UPLOADS_PLAYLIST = "UU" + CHANNEL_ID[2:]         # the channel's own uploads playlist
CHANNEL_NAME = "Taarak Mehta Ka Ooltah Chashmah"
API = "https://www.googleapis.com/youtube/v3"
SCAN_LATEST = 300      # how many of the newest uploads to look through
MIN_DURATION = 900     # 15 minutes
MAX_DURATION = 3000    # 50 minutes (keeps hour-long compilations out)
MAX_JUMP = 50          # episode number may be at most this far above current latest

EXCLUDE = re.compile(
    r"movie|special|film|rewind|compilation|marathon|best of|weekly|mega|highlights|"
    r"collection|non-?stop|promo|trailer|teaser|behind the scenes|\bbts\b", re.I)
EP_NUM = re.compile(r"\b(?:episode|ep)\.?\s*!?\s*(\d{3,5})\b", re.I)
RANGE = re.compile(
    r"(\d{3,5})\s*(?:-|\u2013|\u2014|to|&|,|\+)\s*(?:ep(?:isode)?s?\.?\s*)?(\d{3,5})", re.I)
FULL = re.compile(r"^\s*full\s+episode", re.I)
ISO_DUR = re.compile(r"^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")

logging.basicConfig(filename=LOG_PATH, encoding="utf-8", level=logging.INFO,
                    format="%(asctime)s  %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
log = logging.info


def get_key():
    key = os.environ.get("YT_API_KEY", "").strip()
    if not key and KEY_FILE.exists():
        key = KEY_FILE.read_text(encoding="utf-8-sig").strip()
    if not key:
        raise RuntimeError(f"No API key found. Put it in {KEY_FILE} or set YT_API_KEY.")
    return key


def api_get(endpoint, key, **params):
    url = f"{API}/{endpoint}?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"X-Goog-Api-Key": key})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"YouTube API '{endpoint}' failed: HTTP {exc.code} {detail}") from None


def latest_uploads(key):
    items, token = [], None
    while len(items) < SCAN_LATEST:
        params = dict(part="snippet", playlistId=UPLOADS_PLAYLIST, maxResults=50)
        if token:
            params["pageToken"] = token
        resp = api_get("playlistItems", key, **params)
        for it in resp.get("items", []):
            snip = it["snippet"]
            items.append((snip["resourceId"]["videoId"], snip.get("title", "")))
        token = resp.get("nextPageToken")
        if not token:
            break
    return items


def video_details(key, ids):
    out = {}
    for i in range(0, len(ids), 50):
        resp = api_get("videos", key, part="snippet,contentDetails", id=",".join(ids[i:i + 50]))
        for v in resp.get("items", []):
            out[v["id"]] = v
    return out


def duration_seconds(iso):
    m = ISO_DUR.match(iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def is_range(title):
    return any(0 < int(b) - int(a) <= 100 for a, b in RANGE.findall(title))


def main():
    key = get_key()
    raw = JSON_PATH.read_text(encoding="utf-8")
    data = json.loads(raw)
    nums = {int(k) for k in data}
    max_num = max(nums)
    known_ids = {v["video_id"] for v in data.values()}

    cands = []
    for vid, title in latest_uploads(key):
        m = EP_NUM.search(title)
        if not m:
            continue
        n = int(m.group(1))
        if not (max_num < n <= max_num + MAX_JUMP) or n in nums or vid in known_ids:
            continue
        if is_range(title):
            log(f"skip {n}: range title")
            continue
        if EXCLUDE.search(title):
            log(f"skip {n}: excluded word in title")
            continue
        cands.append((n, vid))

    details = video_details(key, [vid for _, vid in cands])
    found = {}
    for n, vid in cands:
        v = details.get(vid)
        if not v:
            log(f"skip {n}: video details unavailable")
            continue
        snip = v["snippet"]
        dur = duration_seconds(v["contentDetails"].get("duration"))
        if snip.get("channelId") != CHANNEL_ID:
            log(f"skip {n}: not the TMKOC channel")
        elif snip.get("liveBroadcastContent", "none") != "none":
            log(f"skip {n}: upcoming or live, not a finished upload")
        elif dur < MIN_DURATION:
            log(f"skip {n}: under 15 min ({dur}s)")
        elif dur > MAX_DURATION:
            log(f"skip {n}: too long ({dur}s)")
        else:
            found.setdefault(n, []).append(
                {"full": bool(FULL.search(snip["title"])), "dur": dur, "id": vid, "snip": snip})

    # one video per episode number: prefer "FULL EPISODE" titles, then the longest
    new = []
    for n in sorted(found):
        best = max(found[n], key=lambda c: (c["full"], c["dur"]))
        snip = best["snip"]
        published = dt.datetime.fromisoformat(snip["publishedAt"].replace("Z", "+00:00"))
        new.append((n, {
            "title": snip["title"],
            "url": f"https://youtu.be/{best['id']}",
            "video_id": best["id"],
            "published_at": published.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "duration_s": best["dur"],
            "channel": CHANNEL_NAME,
        }))

    if not new:
        log(f"No new episodes (latest = {max_num})")
        return

    # append as text so the rest of the file stays byte-for-byte identical
    chunk = ""
    for n, entry in new:
        lines = json.dumps(entry, indent=2, ensure_ascii=False).split("\n")
        body = "\n".join([lines[0]] + ["  " + ln for ln in lines[1:]])
        chunk += f',\n  "{n}": {body}'
    text = raw[: raw.rstrip().rfind("}")].rstrip() + chunk + "\n}\n"

    # validate before replacing the real file
    if len(json.loads(text)) != len(data) + len(new):
        raise RuntimeError("validation failed - file not changed")

    (BASE / "episodes.json.bak").write_text(raw, encoding="utf-8", newline="\n")
    tmp = BASE / "episodes.json.tmp"
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, JSON_PATH)

    log(f"Added {len(new)} episode(s): {', '.join(str(n) for n, _ in new)}")
    if new[0][0] != max_num + 1:
        log(f"WARNING: gap between {max_num} and {new[0][0]}")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        logging.exception("ERROR"); raise SystemExit(1)

