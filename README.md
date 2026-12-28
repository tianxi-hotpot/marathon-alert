# 馬拉松報名通知

每天晚上檢查口袋名單的官網，有報名相關的新消息就用 Telegram 通知你。

## 設定（一次就好）

1. **建立 Telegram bot**：在 Telegram 找 `@BotFather`，輸入 `/newbot`，記下 token。
2. **取得 chat id**：先傳一則訊息給你的 bot，再用瀏覽器開
   `https://api.telegram.org/bot<你的token>/getUpdates`，找 `"chat":{"id":數字`。
3. **上傳到 GitHub**：建立新的 repository，把這個資料夾的內容全部上傳（包含隱藏的 `.github` 資料夾）。
4. **填入密鑰**：Settings → Secrets and variables → Actions，新增 `TELEGRAM_TOKEN` 和 `TELEGRAM_CHAT_ID`。
   token 不要寫進任何檔案。
5. **第一次執行**：Actions 頁籤 → daily-check → Run workflow。
   第一次會把各官網現有的報名資訊整批傳給你，之後只傳新的。

本機試跑（不傳訊息、不存檔）：`python -m marathon.main --dry-run`

## 訂閱 Google 日曆

第一次執行後會產生 `docs/calendar.ics`。在電腦版 Google 日曆選
「其他日曆 → 透過網址新增」，貼上該檔案的 raw 網址。
repository 必須是公開的 Google 才讀得到（內容只有公開賽事資訊，但你的口袋名單也會公開）。
不想公開就改為下載檔案手動匯入。

## 調整清單與篩選（`config.json`）

- `regions`：例如 `["北部"]`；`distances`：`["full"]` 或 `["half"]`
- `aims_only`、`min_cutoff_hours`：AIMS 認證、最短關門時間
- 空白代表不篩選；資料不明的賽事一律保留
- 知道確切日期時填入 `reg_open`、`early_bird_end`、`reg_close`、`lottery`（格式 `2027-05-08`）
- 下屆日期公布後，更新 `race_days`

## 目前的限制

- 2026-12-24 實測：國道馬拉松官網回 HTTP 409，讀不到（程式不會嘗試繞過），請自己追蹤。
  伊貝特首頁讀不到賽事名稱，所以沒有放進新賽事偵測。
  GitHub 上的結果可能和這次不同。
- 靠 JavaScript 顯示內容或只發 Facebook/IG 的公告抓不到。
- 只有文字變動才偵測得到，公告做成圖片會漏掉。
- 開放日由程式判讀，可能出錯，請以官網為準。
- 臺南國際、臺中國際尚未找到官網；部分賽事每屆換網址。
- 認證標示是初步整理，未逐場核對。
- 關門時間、爬升、往年氣溫、交通等賽道資訊尚未加入。
- GitHub 排程可能延遲；公開 repository 超過 60 天沒有活動時排程會被停用。

## 賽事總表網頁（排程會同時更新網頁與傳訊息）

`python -m marathon.listing` 會從跑者廣場與 RaceLink 彙整賽事，產生 `docs/index.html`。
要線上看：Settings → Pages → Deploy from a branch → `main`、`/docs`（免費帳號需公開 repository）。
路跑與越野跑：跑者廣場、RaceLink 上有新賽事，或日期、地點、報名文字改變就通知（第一次只建立紀錄）。
鐵人賽：任何來源出現新賽事會通知；`extra.json` 裡有 `reg_close` 的會在截止前 3、1、0 天提醒。
訊息不含已過期、已截止或額滿的公告；第一次只寄寫明未來日期的。
海外賽事用城市關鍵字排除，跨來源的重複用名稱比對，兩者都可能有漏網。
- 網頁分成路跑、鐵人三項、自行車、長泳分頁。自行車來自 ensage 的 2027 行事曆（2028 年要換網址）；長泳是 `extra.json` 人工整理。
- 鐵人三項自動來源很不完整，另外列在 `extra.json`（人工整理，日期與連結可自行修改，不會自動更新）。

## 世界大滿貫與日本全馬分頁
- 大滿貫：人工整理在 extra.json（category: major），日期或抽籤有變動要手動改。
- 日本全馬：每天讀 https://marathon.sports-shirabe.com/dist-full/ ，只收日期已公布的全馬，不保證完整。
- 這兩個分頁只顯示在網頁，不發 Telegram 通知。

## 跑鞋與手錶（docs/gear.html）
- 型號清單在 gear.json，新一代推出後手動修改。
- 新品消息：每天讀 marathon/gear.py 裡的 FEEDS（英文評測網站），有新文章才發 Telegram。

## 歷年賽事（docs/history.html）
- data/history.json 存 2023 年起的紀錄（來自跑者廣場的歷史賽事查詢），每天更新會自動累積。
- 要補抓其他年份：python -m marathon.history 2022
