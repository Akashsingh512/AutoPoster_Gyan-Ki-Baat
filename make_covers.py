"""Make queue/<item>/cover.jpg: a bright frame from the video + big title (fits the 3:4 profile-grid crop).
  python make_covers.py            -> covers for every queued item missing one
  python make_covers.py --force    -> redo all
Title comes from queue/<item>/title.txt, else TITLES below, else the item name."""
import os, subprocess, sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter
HERE = os.path.dirname(os.path.abspath(__file__)); Q = os.path.join(HERE, "queue")
TITLES = {
 "004_haldi": "Haldi har sabzi mein kyun?", "005_leaves": "Patte peele kyun hote hain?",
 "006_gold": "Sona itna kyun chamakta hai?", "007_rakhi": "Rakhi kyun baandhte hain?",
 "008_holi": "Holi pe rang kyun?", "009_goosebumps": "Rongte khade kyun hote hain?",
 "010_upi": "UPI se paise kahan jaate hain?", "011_mehngai": "Samosa mehnga kyun hua?",
 "012_bank": "Bank kyun zaroori hai?", "013_gullak-race": "Gullak race! Kaun jeetega?",
}
FONT = r"C:\Windows\Fonts\segoeuib.ttf"

def wrap(d, text, font, maxw):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= maxw: cur = t
        else: lines.append(cur); cur = w
    return lines + [cur]

def make(name):
    folder = os.path.join(Q, name); out = os.path.join(folder, "cover.jpg"); tmp = out + ".png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "1.5", "-i", os.path.join(folder, "video.mp4"), "-frames:v", "1", tmp], check=True)
    im = Image.open(tmp).convert("RGB"); os.remove(tmp)
    W, H = im.size
    tp = os.path.join(folder, "title.txt")
    title = open(tp, encoding="utf-8").read().strip() if os.path.exists(tp) else TITLES.get(name, name.split("_", 1)[-1])
    d = ImageDraw.Draw(im); font = ImageFont.truetype(FONT, 104)
    lines = wrap(d, title, font, W - 200); lh = 124
    boxh = lh * len(lines) + 70; y0 = int(H * 0.66) - boxh // 2   # lower-middle, inside the 3:4 grid crop
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0)); ImageDraw.Draw(sh).rounded_rectangle((70, y0 + 14, W - 70, y0 + boxh + 14), 40, fill=(0, 0, 0, 140))
    im.paste(sh.filter(ImageFilter.GaussianBlur(12)), (0, 0), sh.filter(ImageFilter.GaussianBlur(12)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((70, y0, W - 70, y0 + boxh), 40, fill=(255, 205, 40), outline=(60, 30, 10), width=8)
    for i, l in enumerate(lines):
        d.text((W // 2, y0 + 35 + i * lh + lh // 2), l, font=font, fill=(45, 20, 5), anchor="mm")
    im.save(out, quality=90); print("cover:", out)

if __name__ == "__main__":
    force = "--force" in sys.argv
    for n in sorted(os.listdir(Q)):
        if os.path.exists(os.path.join(Q, n, "video.mp4")) and (force or not os.path.exists(os.path.join(Q, n, "cover.jpg"))): make(n)
