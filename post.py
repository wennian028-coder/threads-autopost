"""解題研究室 Threads 每日自動發文。

用法：
  python post.py          發下一篇（已核准、還沒發過的）
  python post.py --dry    只顯示會發哪一篇，不真的發
  python post.py ig       發下一篇到 IG（用 cards/ 裡的圖卡）
  python post.py refresh  延長 access token 的期限（每週跑一次）

需要的環境變數（放在 GitHub 的 Secrets）：
  THREADS_ACCESS_TOKEN  Threads 長效 access token
  IG_ACCESS_TOKEN       （選用）IG 長效 access token，有設定才會發 IG
  GH_PAT                （選用）可寫入 Secrets 的 GitHub token，token 換新時自動存回去
"""
import base64
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://graph.threads.com/v1.0"
REFRESH_URL = "https://graph.threads.com/refresh_access_token"
IG_API = "https://graph.instagram.com"          # Instagram 登入的 token
FB_API = "https://graph.facebook.com/v26.0"     # Unified／Facebook 登入的 token
LINK = "https://portaly.cc/study.notes"
HASHTAGS = {
    "會考數學": "#會考 #會考數學 #國中數學 #國三 #會考倒數 #讀書方法",
    "會考自然": "#會考 #會考自然 #理化 #國三 #會考倒數 #讀書方法",
    "會考英文": "#會考 #會考英文 #英文單字 #國三 #會考倒數 #讀書方法",
    "會考": "#會考 #國中會考 #國三 #會考倒數 #讀書計畫 #讀書方法",
}
EXAM_DAY = dt.date(2027, 5, 15)
TW = dt.timezone(dt.timedelta(hours=8))
PER_DAY = 2  # 每天最多發幾篇
HERE = os.path.dirname(os.path.abspath(__file__))
POSTS = os.path.join(HERE, "posts.json")
STATE = os.path.join(HERE, "state.json")


def call(method, url, params):
    data = urllib.parse.urlencode(params).encode()
    if method == "GET":
        req = urllib.request.Request(url + "?" + data.decode())
    else:
        req = urllib.request.Request(url, data=data, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        raise SystemExit(f"Threads API 錯誤 {e.code}：{body}")


def load_state():
    if os.path.exists(STATE):
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    return {"posted": []}


def save_state(state):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
        f.write("\n")


def render(text, today):
    return text.replace("{days}", str((EXAM_DAY - today).days))


def threads_length(text):
    # Threads 上限 500 字；emoji 以 UTF-8 位元組數計算，這裡保守估計。
    n = 0
    for c in text:
        o = ord(c)
        n += len(c.encode()) if (o > 0xFFFF or 0x2190 <= o <= 0x2BFF) else 1
    return n


def publish(params, token):
    container = call("POST", f"{API}/me/threads", params)["id"]
    time.sleep(30)  # 官方建議建立後等一下再發布
    for attempt in range(3):
        try:
            return call("POST", f"{API}/me/threads_publish",
                        {"creation_id": container, "access_token": token})
        except SystemExit:
            if attempt == 2:
                raise
            time.sleep(30)


def post(dry=False):
    with open(POSTS, encoding="utf-8") as f:
        data = json.load(f)
    posts = data["posts"]
    state = load_state()
    today = dt.datetime.now(TW).date()
    done = {p["id"] for p in state["posted"]}

    start = data.get("start_date")
    if start and today < dt.date.fromisoformat(start):
        print(f"還沒到開始日期 {start}，今天不發。")
        return

    if sum(p.get("date") == today.isoformat() for p in state["posted"]) >= PER_DAY:
        print(f"{today} 已經發了 {PER_DAY} 篇，今天不再發。")
        return

    queue = [p for p in posts if p.get("approved") and p["id"] not in done]
    if not queue:
        print("::warning::沒有已核准、還沒發的貼文了，請在 posts.json 加新貼文。")
        return

    p = queue[0]
    text = render(p["text"], today)
    reply = render(p["reply"], today) if p.get("reply") else None
    for part in filter(None, [text, reply]):
        length = threads_length(part)
        if length > 500:
            raise SystemExit(f"第 {p['id']} 篇太長（約 {length} 字，上限 500）。")

    print(f"今天要發第 {p['id']} 篇（主題標籤：{p.get('topic')}）：\n{text}\n")
    if reply:
        print(f"自己留言：\n{reply}\n")
    if dry:
        print("（試跑模式，沒有真的發出）")
        return

    token = os.environ["THREADS_ACCESS_TOKEN"]
    params = {"media_type": "TEXT", "text": text, "access_token": token}
    if p.get("topic"):
        params["topic_tag"] = p["topic"]
    res = publish(params, token)

    state["posted"].append({"id": p["id"], "date": today.isoformat(),
                            "threads_id": res.get("id")})
    save_state(state)
    if reply:
        try:
            publish({"media_type": "TEXT", "text": reply,
                     "reply_to_id": res["id"], "access_token": token}, token)
            print("已在貼文底下留言（附連結）。")
        except SystemExit as e:
            print(f"::warning::主文已發，但留言失敗：{e}")
    save_state(state)
    left = len(queue) - 1
    print(f"已發布，Threads 貼文 id：{res.get('id')}。剩 {left} 篇待發。")
    if left <= 3:
        print(f"::warning::只剩 {left} 篇已核准的貼文，記得補新的。")


def ig_caption(p, today):
    parts = [p["text"]] + ([p["reply"]] if p.get("reply") else [])
    text = "\n\n".join(render(t, today) for t in parts)
    text = text.replace("（免費的題型診斷卷放在留言）", "（免費的題型診斷卷在主頁連結）")
    text = re.sub(r"\s*[👇👉]?\s*" + re.escape(LINK), " 👉 連結在主頁", text)
    return text + "\n\n" + HASHTAGS.get(p.get("topic") or "會考", HASHTAGS["會考"])


def ig_base(token):
    """找出 IG 帳號的 API 位址。Unified 登入的 token 要用 IG 帳號 ID；Instagram 登入的用 /me。"""
    ig_id = os.environ.get("IG_USER_ID")
    if ig_id:
        return f"{FB_API}/{ig_id}"
    try:
        accts = call("GET", f"{FB_API}/me/assigned_instagram_accounts",
                     {"fields": "id,username", "access_token": token}).get("data", [])
        if accts:
            print(f"IG 帳號：{accts[0].get('username')}（{accts[0]['id']}）")
            return f"{FB_API}/{accts[0]['id']}"
    except SystemExit as e:
        print(f"（用 Facebook 端點找不到 IG 帳號，改用 Instagram 端點：{e}）")
    me = call("GET", f"{IG_API}/me", {"fields": "user_id,username", "access_token": token})
    print(f"IG 帳號：{me.get('username')}")
    return f"{IG_API}/me"


def ig_images(pid):
    """有 cards/NN/ 資料夾就發輪播（1.jpg、2.jpg…），否則發單張 cards/NN.jpg。"""
    folder = os.path.join(HERE, "cards", f"{pid:02d}")
    if os.path.isdir(folder):
        files = sorted((f for f in os.listdir(folder) if f.endswith(".jpg")), key=lambda f: int(f[:-4]))
        if files:
            return [f"{pid:02d}/{f}" for f in files[:10]]
    if os.path.exists(os.path.join(HERE, "cards", f"{pid:02d}.jpg")):
        return [f"{pid:02d}.jpg"]
    return []


def ig_post(dry=False):
    """IG 有自己的進度：照順序把有圖卡的已核准貼文發到 IG，每次一篇。"""
    token = os.environ.get("IG_ACCESS_TOKEN")
    if not token:
        print("沒有設定 IG_ACCESS_TOKEN，跳過 IG。")
        return
    base = ig_base(token)
    with open(POSTS, encoding="utf-8") as f:
        posts = json.load(f)["posts"]
    state = load_state()
    ig = state.setdefault("ig_posted", [])
    today = dt.datetime.now(TW).date()
    if sum(x.get("date") == today.isoformat() for x in ig) >= PER_DAY:
        print(f"IG 今天已經發了 {PER_DAY} 篇。")
        return
    done = {x["id"] for x in ig}
    queue = [p for p in posts if p.get("approved") and p["id"] not in done and ig_images(p["id"])]
    if not queue:
        print("::warning::IG 沒有待發的貼文（需要已核准＋有圖卡）。")
        return
    p = queue[0]
    repo = os.environ.get("GITHUB_REPOSITORY", "wennian028-coder/threads-autopost")
    raw = f"https://raw.githubusercontent.com/{repo}/main/cards/"
    images = [raw + x for x in ig_images(p["id"])]
    caption = ig_caption(p, today)
    print(f"IG 要發第 {p['id']} 篇，{len(images)} 張圖：\n" + "\n".join(images) + f"\n\n{caption}\n")
    if dry:
        print("（試跑模式，IG 沒有真的發出）")
        return
    host = base.rsplit("/", 1)[0]
    if len(images) == 1:
        c = call("POST", f"{base}/media",
                 {"image_url": images[0], "caption": caption, "access_token": token})["id"]
    else:
        kids = [call("POST", f"{base}/media", {"image_url": u, "is_carousel_item": "true",
                                                "access_token": token})["id"] for u in images]
        c = call("POST", f"{base}/media", {"media_type": "CAROUSEL", "children": ",".join(kids),
                                           "caption": caption, "access_token": token})["id"]
    for _ in range(10):
        time.sleep(30)
        st = call("GET", f"{host}/{c}", {"fields": "status_code", "access_token": token})
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            raise SystemExit(f"IG 處理圖片失敗：{st}")
    res = call("POST", f"{base}/media_publish", {"creation_id": c, "access_token": token})
    ig.append({"id": p["id"], "date": today.isoformat(), "ig_id": res.get("id")})
    save_state(state)
    print(f"IG 已發布，id：{res.get('id')}")


def refresh_ig():
    token = os.environ.get("IG_ACCESS_TOKEN")
    if not token:
        return
    try:
        res = call("GET", f"{IG_API}/refresh_access_token",
                   {"grant_type": "ig_refresh_token", "access_token": token})
    except SystemExit as e:
        # Unified 登入的 token 不能用這個方式續期；到期時發文會失敗，GitHub 會寄信。
        print(f"::warning::IG token 無法自動續期（Unified 登入的 token 不適用）：{e}")
        return
    print(f"IG token 已延長，還有約 {res.get('expires_in', 0) // 86400} 天到期。")
    if res["access_token"] != token:
        if os.environ.get("GH_PAT"):
            update_github_secret("IG_ACCESS_TOKEN", res["access_token"])
        else:
            raise SystemExit("IG 給了新的 token，請手動更新 IG_ACCESS_TOKEN。")


def update_github_secret(name, value):
    from nacl import encoding, public  # pip install pynacl

    repo = os.environ["GITHUB_REPOSITORY"]
    headers = {"Authorization": f"Bearer {os.environ['GH_PAT']}",
               "Accept": "application/vnd.github+json"}
    base = f"https://api.github.com/repos/{repo}/actions/secrets"
    req = urllib.request.Request(f"{base}/public-key", headers=headers)
    with urllib.request.urlopen(req) as r:
        key = json.load(r)
    box = public.SealedBox(public.PublicKey(key["key"].encode(), encoding.Base64Encoder()))
    sealed = base64.b64encode(box.encrypt(value.encode())).decode()
    body = json.dumps({"encrypted_value": sealed, "key_id": key["key_id"]}).encode()
    req = urllib.request.Request(f"{base}/{name}", data=body, method="PUT",
                                 headers={**headers, "Content-Type": "application/json"})
    urllib.request.urlopen(req).close()


def refresh():
    old = os.environ["THREADS_ACCESS_TOKEN"]
    res = call("GET", REFRESH_URL, {"grant_type": "th_refresh_token", "access_token": old})
    days = res.get("expires_in", 0) // 86400
    print(f"Token 已延長，還有約 {days} 天到期。")
    new = res["access_token"]
    if new != old:
        if os.environ.get("GH_PAT"):
            update_github_secret("THREADS_ACCESS_TOKEN", new)
            print("新的 token 已自動存回 GitHub Secrets。")
        else:
            raise SystemExit("Threads 給了新的 token，但沒有設定 GH_PAT，"
                             "請手動把新 token 更新到 THREADS_ACCESS_TOKEN。")


if __name__ == "__main__":
    if sys.argv[1:] == ["refresh"]:
        refresh()
        refresh_ig()
    elif sys.argv[1:2] == ["ig"]:
        ig_post(dry="--dry" in sys.argv)
    else:
        post(dry="--dry" in sys.argv)
