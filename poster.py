"""Gyan Ki Baat auto-poster (runs on GitHub Actions; also works locally with a .env file).
  python poster.py run        -> post if a schedule slot is due (IST), daily analytics
  python poster.py check      -> read-only connection test
  python poster.py insights   -> append stats to analytics.csv
Secrets (env vars): IG_ACCESS_TOKEN, IG_USER_ID, FB_PAGE_ID, FB_PAGE_TOKEN
"""
import csv, datetime, json, os, shutil, sys, time
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
ENV = dict(os.environ)
if os.path.exists(os.path.join(HERE, ".env")):
    for l in open(os.path.join(HERE, ".env"), encoding="utf-8"):
        if "=" in l and not l.startswith("#"):
            k, v = l.strip().split("=", 1); ENV.setdefault(k, v)
TOKEN, UID = ENV["IG_ACCESS_TOKEN"], ENV["IG_USER_ID"]
API = "https://graph.facebook.com/v23.0"
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
QUEUE, POSTED = os.path.join(HERE, "queue"), os.path.join(HERE, "posted")
LOG = os.path.join(HERE, "log.txt")

def now(): return datetime.datetime.now(IST).replace(tzinfo=None)

def log(msg):
    line = f"{now():%Y-%m-%d %H:%M} {msg}"
    print(line); open(LOG, "a", encoding="utf-8").write(line + "\n")

def api(method, path, token=None, **params):
    params["access_token"] = token or TOKEN
    j = requests.request(method, f"{API}/{path}", params=params, timeout=120).json()
    if "error" in j: raise RuntimeError(j["error"].get("message", j["error"]))
    return j

def items():
    os.makedirs(QUEUE, exist_ok=True)
    return sorted(d for d in os.listdir(QUEUE) if os.path.isfile(os.path.join(QUEUE, d, "video.mp4")))

def public_url(video):
    """Raw GitHub link to this exact file (repo is public) - Meta fetches it itself."""
    repo, sha = ENV.get("GITHUB_REPOSITORY"), ENV.get("GITHUB_SHA")
    if not (repo and sha): return None
    rel = os.path.relpath(video, HERE).replace(os.sep, "/")
    return f"https://raw.githubusercontent.com/{repo}/{sha}/{rel}"

def upload(uri, video, token, tries=3):
    url = public_url(video)
    if url:  # direct byte uploads from GitHub runners get ProcessingFailedError since 2026-11-29
        for i in range(tries):
            r = requests.post(uri, headers={"Authorization": f"OAuth {token}", "file_url": url}, timeout=600)
            if r.status_code == 200: return
            print(f"url-upload try {i+1} failed {r.status_code}: {r.text[:300]}")
            time.sleep(20)
        print("url upload failed, trying direct bytes")
    body = open(video, "rb").read()  # send as bytes (fixed Content-Length, no streaming)
    for i in range(tries):
        r = requests.post(uri, data=body, headers={"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(len(body)),
                                                   "Content-Type": "application/octet-stream"}, timeout=600)
        if r.status_code == 200: return
        print(f"upload try {i+1} failed {r.status_code}: {r.text[:300]} | sent {len(body)} bytes, requests {requests.__version__}")
        time.sleep(20)
    raise RuntimeError(f"upload failed {r.status_code}: {r.text[:300]}")

def ig_post(folder):
    video = os.path.join(folder, "video.mp4")
    caption = open(os.path.join(folder, "caption.txt"), encoding="utf-8").read().strip()
    extra = {"thumb_offset": "1500"}  # fallback: frame at 1.5s (frame 0 is a dark fade-in)
    cover = os.path.join(folder, "cover.jpg")
    if os.path.exists(cover) and public_url(cover): extra = {"cover_url": public_url(cover)}
    c = api("POST", f"{UID}/media", media_type="REELS", upload_type="resumable", caption=caption, share_to_feed="true", **extra)
    upload(c["uri"], video, TOKEN)
    for _ in range(60):
        st = api("GET", c["id"], fields="status_code,status")
        if st.get("status_code") == "FINISHED": break
        if st.get("status_code") == "ERROR": raise RuntimeError(f"IG processing error: {st}")
        time.sleep(10)
    else: raise RuntimeError("IG processing timed out")
    return api("POST", f"{UID}/media_publish", creation_id=c["id"])["id"]

def fb_post(folder):
    pid, ptok = ENV.get("FB_PAGE_ID"), ENV.get("FB_PAGE_TOKEN")
    if not (pid and ptok): return None
    caption = open(os.path.join(folder, "caption.txt"), encoding="utf-8").read().strip()
    st = api("POST", f"{pid}/video_reels", ptok, upload_phase="start")
    upload(st["upload_url"], os.path.join(folder, "video.mp4"), ptok)
    fin = api("POST", f"{pid}/video_reels", ptok, upload_phase="finish", video_id=st["video_id"], video_state="PUBLISHED", description=caption)
    if not fin.get("success"): raise RuntimeError(f"FB finish: {fin}")
    cover = os.path.join(folder, "cover.jpg")
    if os.path.exists(cover):
        try:
            r = requests.post(f"{API}/{st['video_id']}/thumbnails", data={"is_preferred": "true", "access_token": ptok},
                              files={"source": ("cover.jpg", open(cover, "rb"), "image/jpeg")}, timeout=120).json()
            if "error" in r: log(f"FB cover ERROR: {r['error'].get('message')}")
        except Exception as e: log(f"FB cover ERROR: {e}")
    return st["video_id"]

def post_next():
    q = items()
    if not q: log("queue empty - nothing posted"); return False
    name = q[0]; folder = os.path.join(QUEUE, name)
    info = {"name": name, "posted": now().isoformat(timespec="minutes")}
    info["ig_media_id"] = ig_post(folder); log(f"IG POSTED {name} -> {info['ig_media_id']}")
    try:
        info["fb_video_id"] = fb_post(folder); log(f"FB POSTED {name} -> {info['fb_video_id']}")
    except Exception as e:
        log(f"FB ERROR {name}: {e}")
    json.dump(info, open(os.path.join(folder, "posted.json"), "w"), indent=1)
    os.remove(os.path.join(folder, "video.mp4"))  # keep repo small; video stays on Instagram/Facebook
    os.makedirs(POSTED, exist_ok=True); shutil.move(folder, os.path.join(POSTED, name))
    return True

METRICS = ["views", "reach", "likes", "comments", "shares", "saved", "total_interactions", "ig_reels_avg_watch_time", "ig_reels_video_view_total_time"]

def insights():
    media = api("GET", f"{UID}/media", fields="id,caption,timestamp,permalink", limit=100).get("data", [])
    acct = api("GET", UID, fields="followers_count,media_count")
    path = os.path.join(HERE, "analytics.csv"); new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        if new: w.writerow(["checked", "followers", "media_id", "posted", "title", "permalink"] + METRICS)
        for m in media:
            vals = {}
            for k in METRICS:
                try: vals[k] = api("GET", f"{m['id']}/insights", metric=k)["data"][0]["values"][0]["value"]
                except Exception: vals[k] = ""
            w.writerow([f"{now():%Y-%m-%d %H:%M}", acct.get("followers_count"), m["id"], m["timestamp"][:16], (m.get("caption") or "").split("\n")[0][:80], m.get("permalink")] + [vals[k] for k in METRICS])
    log(f"insights saved for {len(media)} posts, followers={acct.get('followers_count')}")

def run():
    sp = os.path.join(HERE, "schedule.json"); sched = json.load(open(sp, encoding="utf-8"))
    t = now()
    for s in sched:
        at = datetime.datetime.strptime(s["at"], "%Y-%m-%d %H:%M")
        if not s.get("done") and at <= t:
            if at + datetime.timedelta(hours=2) < t: log(f"slot {s['at']} is late - posting now as catch-up")
            s["done"] = (t.strftime("%Y-%m-%d %H:%M") if post_next() else "skipped-empty")
            json.dump(sched, open(sp, "w", encoding="utf-8"), indent=1)
            break
    stamp = os.path.join(HERE, ".last_insights")
    last = open(stamp).read().strip() if os.path.exists(stamp) else ""
    if last != t.strftime("%Y-%m-%d") and t.hour >= 22:
        try: insights()
        except Exception as e: log(f"insights ERROR: {e}")
        open(stamp, "w").write(t.strftime("%Y-%m-%d"))

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    try:
        if cmd == "check": print(api("GET", UID, fields="username,followers_count,media_count"))
        elif cmd == "run": run()
        elif cmd == "insights": insights()
        elif cmd == "uptest":  # upload only, never publishes
            for name in items()[:2]:
                cv = public_url(os.path.join(QUEUE, name, "cover.jpg")); print(name, "cover", cv)
                c = api("POST", f"{UID}/media", media_type="REELS", upload_type="resumable", caption="test", **({"cover_url": cv} if cv else {}))
                try:
                    upload(c["uri"], os.path.join(QUEUE, name, "video.mp4"), TOKEN, tries=1); print(name, "UPLOAD OK")
                    for _ in range(30):
                        st = api("GET", c["id"], fields="status_code,status"); print(name, st.get("status_code"))
                        if st.get("status_code") in ("FINISHED", "ERROR"): break
                        time.sleep(10)
                except Exception as e: print(name, "FAIL", e)
    except Exception as e:
        log(f"ERROR {cmd}: {e}"); sys.exit(1)
