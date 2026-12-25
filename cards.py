"""把 cards.json 畫成 IG 用的 1080×1350 JPEG（cards/NN.jpg）。需要 Chrome、fonts-noto-cjk、Pillow。
用法：python cards.py [編號 ...]   不給編號就全部重畫。"""
import html, json, os, re, subprocess, sys, tempfile
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
CSS = """
*{margin:0;padding:0;box-sizing:border-box}
html,body{width:1080px;height:1350px}
body{background:#f7f3ec;font-family:'Noto Sans CJK TC',sans-serif;color:#1f3a68;position:relative}
.bar{height:22px;background:#e85d40}
.label{margin:80px 90px 0;display:inline-block;background:#1f3a68;color:#fff;font-size:34px;padding:10px 26px;border-radius:40px;letter-spacing:2px}
.title{margin:50px 90px 0;font-size:92px;font-weight:700;line-height:1.25;white-space:pre-line}
.rule{margin:50px 90px 40px;height:6px;width:120px;background:#e85d40;border-radius:3px}
.body{margin:0 90px;font-size:50px;line-height:1.7;color:#2b2b2b}
.body div{min-height:30px}
.ok{color:#1f6e43;font-weight:700}.ng{color:#c0392b;font-weight:700}
.foot{position:absolute;left:90px;right:90px;bottom:70px;display:flex;justify-content:space-between;align-items:center;font-size:32px;color:#6b6b6b;border-top:2px solid #d9d2c5;padding-top:28px}
sup{font-size:.6em;vertical-align:.7em;line-height:0}
.brand{color:#1f3a68;font-weight:700;font-size:36px}
"""

SUP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")


def esc(t):
    # 上標字元很多字型缺字，改成 <sup> 才會大小一致
    return re.sub("[⁰¹²³⁴⁵⁶⁷⁸⁹]+", lambda m: "<sup>" + m.group().translate(SUP) + "</sup>",
                  html.escape(t))


def page(c):
    lines = []
    for t in c["body"]:
        cls = "ok" if t.startswith("✓") else "ng" if t.startswith("✗") else ""
        lines.append(f'<div class="{cls}">{esc(t)}</div>')
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body>
<div class="bar"></div><div class="label">{html.escape(c['label'])}</div>
<div class="title">{esc(c['title'])}</div><div class="rule"></div>
<div class="body">{''.join(lines)}</div>
<div class="foot"><span class="brand">解題研究室</span><span>免費題型診斷卷｜連結在主頁</span></div></body></html>"""

def render(key, c, outdir):
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "c.html"); png = os.path.join(tmp, "c.png")
        open(src, "w", encoding="utf-8").write(page(c))
        subprocess.run(["google-chrome", "--headless=new", "--no-sandbox", "--hide-scrollbars",
                        "--force-device-scale-factor=1", "--window-size=1080,1350",
                        f"--screenshot={png}", "file://" + src], check=True, capture_output=True)
        Image.open(png).convert("RGB").save(os.path.join(outdir, f"{int(key):02d}.jpg"), quality=90)

if __name__ == "__main__":
    cards = json.load(open(os.path.join(HERE, "cards.json"), encoding="utf-8"))
    out = os.path.join(HERE, "cards"); os.makedirs(out, exist_ok=True)
    for k in (sys.argv[1:] or cards):
        render(k, cards[k], out); print("ok", k)
