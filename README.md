# Gyan Ki Baat auto-poster

GitHub Actions runs `poster.py run` every 30 minutes. When a slot in `schedule.json` (India time) is due,
the oldest folder in `queue/` (video.mp4 + caption.txt) is posted as a Reel to Instagram @gyankiii.baat
and the Gyan Ki Baat Facebook Page, then moved to `posted/` (video file removed to keep the repo small).
Daily stats go to `analytics.csv`; every action is written to `log.txt`.

Secrets (Settings → Secrets → Actions): IG_ACCESS_TOKEN, IG_USER_ID, FB_PAGE_ID, FB_PAGE_TOKEN.
