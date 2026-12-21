# 解題研究室 Threads 每日自動發文

- `posts.json`：貼文排程。`approved: true` 才會發；`{days}` 自動換成距 2027/5/15 會考的天數。
- `post.py`：發文程式（只用 Python 標準函式庫；token 續期存回 Secrets 時需要 pynacl）。
- `.github/workflows/daily-post.yml`：每天台灣時間 20:00 發一篇，發完把紀錄寫進 `state.json`。
- `.github/workflows/refresh-token.yml`：每週一延長 Threads access token。

需要的 GitHub Secrets：`THREADS_ACCESS_TOKEN`（必要）、`GH_PAT`（選用，可寫 Secrets 的 fine-grained token）。
設定步驟見 Claude Doc「Threads 每日自動發文：設定步驟與第一批貼文」。
