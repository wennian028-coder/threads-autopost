"""IG 輪播圖卡：carousel.json → cards/NN/1.jpg, 2.jpg …（1080×1350）。
需要 Chrome、jf open 粉圓（fonts/ 或系統字型）、fonts-noto-cjk、Pillow。
用法：python carousel.py [編號 ...]"""
import base64, html, json, os, re, subprocess, sys, tempfile
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
SUP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")
QR = base64.b64encode(open(os.path.join(HERE, "cards_qr.png"), "rb").read()).decode()

CSS = """
*{margin:0;padding:0;box-sizing:border-box}
html,body{width:1080px;height:1350px}
body{font-family:'jf-openhuninn-2.1','jf open 粉圓 2.1','Noto Sans CJK TC',sans-serif;color:#1f3a68;position:relative;
 background:#fbf8f1;background-image:linear-gradient(#ece5d6 1.5px,transparent 1.5px),linear-gradient(90deg,#ece5d6 1.5px,transparent 1.5px);
 background-size:54px 54px;background-position:-1px -1px}
.bar{position:absolute;top:0;left:0;right:0;height:24px;background:#e85d40}
.label{position:absolute;top:88px;left:84px;background:#1f3a68;color:#fff;font-size:36px;padding:10px 28px;border-radius:40px;letter-spacing:2px}
.page{position:absolute;top:96px;right:84px;font-size:34px;color:#9a8f7c}
.wrap{position:absolute;left:84px;right:84px;top:290px}
.cover .title{font-size:136px;line-height:1.25;white-space:pre-line;margin-top:230px}
.cover .sub{margin-top:90px;font-size:52px;color:#e85d40}
.h{font-size:84px;line-height:1.3;white-space:pre-line}
.rule{margin:44px 0 46px;height:8px;width:130px;background:#e85d40;border-radius:4px}
.lines div{font-size:64px;line-height:1.65;color:#2b2b2b;min-height:40px}
.ok{color:#1f6e43!important}.ng{color:#c0392b!important}
mark{background:linear-gradient(transparent 55%,#ffe27a 55%);color:inherit;padding:0 4px}
.foot{position:absolute;left:84px;right:84px;bottom:64px;display:flex;justify-content:space-between;align-items:center;font-size:34px;color:#8a8070}
.brand{color:#1f3a68;font-size:40px}
.swipe{color:#e85d40}
.cta .h{font-size:84px}
.cta .box{margin-top:30px;background:#fff;border:4px solid #1f3a68;border-radius:36px;padding:44px 50px;font-size:52px;line-height:1.6;color:#2b2b2b}
.cta .row{display:flex;align-items:center;gap:50px;margin-top:56px;font-size:46px;line-height:1.5}
.cta img{width:250px;height:250px;border-radius:16px;background:#fff;padding:12px}
"""

def fmt(t):
    t = html.escape(t)
    t = re.sub("[⁰¹²³⁴⁵⁶⁷⁸⁹]+", lambda m: "<sup style='font-size:.6em;vertical-align:.7em;line-height:0'>" + m.group().translate(SUP) + "</sup>", t)
    return re.sub(r"\*\*(.+?)\*\*", r"<mark>\1</mark>", t)

def line(t):
    cls = "ok" if t.startswith("✓") else "ng" if t.startswith("✗") else ""
    return f'<div class="{cls}">{fmt(t)}</div>'

def slide(c, i, n):
    s = c["slides"][i]
    head = f'<div class="bar"></div><div class="label">{fmt(c["label"])}</div><div class="page">{i+1} / {n}</div>'
    if i == 0:
        plain = re.sub("[⁰¹²³⁴⁵⁶⁷⁸⁹]", "", c["title"])
        w = max(sum(0.6 if ord(ch) < 0x2E80 else 1 for ch in ln) for ln in plain.split("\n"))
        size = int(min(136, 880 / max(w, 1)))
        body = f'<div class="wrap cover"><div class="title" style="font-size:{size}px">{fmt(c["title"])}</div><div class="sub">{fmt(s.get("sub","往右滑看解法 →"))}</div></div>'
        foot = '<div class="foot"><span class="brand">解題研究室</span><span class="swipe">往右滑 →</span></div>'
    elif s.get("cta"):
        body = (f'<div class="wrap cta"><div class="h">{fmt(s["h"])}</div><div class="rule"></div>'
                f'<div class="box">{"".join(line(x) for x in s["lines"])}</div>'
                f'<div class="row"><img src="data:image/png;base64,{QR}"><div>連結在主頁<br>或掃 QR Code 免費領取</div></div></div>')
        foot = '<div class="foot"><span class="brand">解題研究室</span><span>@studynotes028</span></div>'
    else:
        body = f'<div class="wrap"><div class="h">{fmt(s["h"])}</div><div class="rule"></div><div class="lines">{"".join(line(x) for x in s["lines"])}</div></div>'
        foot = '<div class="foot"><span class="brand">解題研究室</span><span class="swipe">往右滑 →</span></div>'
    return f'<!DOCTYPE html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body>{head}{body}{foot}</body></html>'

def render(key, c):
    out = os.path.join(HERE, "cards", f"{int(key):02d}")
    os.makedirs(out, exist_ok=True)
    for f in os.listdir(out):
        os.remove(os.path.join(out, f))
    n = len(c["slides"])
    for i in range(n):
        with tempfile.TemporaryDirectory() as tmp:
            src, png = os.path.join(tmp, "s.html"), os.path.join(tmp, "s.png")
            open(src, "w", encoding="utf-8").write(slide(c, i, n))
            subprocess.run(["google-chrome", "--headless=new", "--no-sandbox", "--hide-scrollbars",
                            "--force-device-scale-factor=1", "--window-size=1080,1350",
                            f"--screenshot={png}", "file://" + src], check=True, capture_output=True)
            Image.open(png).convert("RGB").save(os.path.join(out, f"{i+1}.jpg"), quality=90)

if __name__ == "__main__":
    data = json.load(open(os.path.join(HERE, "carousel.json"), encoding="utf-8"))
    for k in (sys.argv[1:] or data):
        render(k, data[k]); print("ok", k, len(data[k]["slides"]))
