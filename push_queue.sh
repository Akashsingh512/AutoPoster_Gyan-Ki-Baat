#!/bin/sh
# Upload newly queued videos to GitHub so the cloud poster can post them.
cd "$(dirname "$0")"
git pull -q --rebase origin main
python make_covers.py   # cover.jpg for any new video (set title in queue/<item>/title.txt)
git add queue schedule.json
git commit -qm "Add videos to queue" && git push -q origin main && echo "pushed" || echo "nothing new"
