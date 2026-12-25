"""解題研究室 Threads 每日自動發文。

用法：
  python post.py          發下一篇（已核准、還沒發過的）
  python post.py --dry    只顯示會發哪一篇，不真的發
  python post.py refresh  延長 access token 的期限（每週跑一次）

需要的環境變數（放在 GitHub 的 Secrets）：
  THREADS_ACCESS_TOKEN  Threads 長效 access token
  GH_PAT                （選用）可寫入 Secrets 的 GitHub token，token 換新時自動存回去
"""
import base64
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://graph.threads.com/v1.0"
REFRESH_URL = "https://graph.threads.com/refresh_access_token"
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
    else:
        post(dry="--dry" in sys.argv)
