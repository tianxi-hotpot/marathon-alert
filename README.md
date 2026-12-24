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
