# 系統架構

## 概觀

```
┌──────────────┐   HTTP    ┌──────────────────────────────┐        ┌─────────────┐
│  瀏覽器       │ ────────▶ │  FastAPI 應用程式              │ ─────▶ │  SQLite     │
│  index.html  │ ◀──────── │  main.py (路由)               │ ◀───── │ shortener.db│
└──────────────┘           │   ├─ codes.py (短碼)           │        └─────────────┘
                           │   ├─ db.py    (資料存取)        │
┌──────────────┐   HTTP    │   ├─ models.py(資料模型)        │
│  curl / 程式  │ ────────▶ │   └─ config.py(設定)           │
└──────────────┘           └──────────────────────────────┘
```

整個服務是一個 FastAPI 程序，前端頁面也由同一個程序以靜態檔案提供，所以只要啟動一個指令就能使用。

## 模組職責

| 模組 | 職責 | 依賴 |
|---|---|---|
| `config.py` | 從環境變數讀取設定，提供預設值 | 無 |
| `codes.py` | 產生隨機短碼、驗證自訂短碼格式 | 無 |
| `db.py` | 升級資料表、新增、判定狀態、查詢、標記刪除、累計點擊、彙總轉址分析 | `models` |
| `models.py` | 定義請求與回應的 Pydantic 模型 | 無 |
| `main.py` | 定義路由、驗證輸入、分類來源和裝置、組合回應、處理錯誤 | 以上全部 |

`codes.py` 和 `db.py` 彼此不依賴，路由層負責把兩者組合起來，這樣兩者都可以單獨測試。

## 資料模型

### 短網址 `links`

```sql
CREATE TABLE IF NOT EXISTS links (
    code        TEXT PRIMARY KEY,
    url         TEXT NOT NULL,
    clicks      INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    deleted_at  TEXT,
    expires_at  TEXT,
    max_clicks  INTEGER,
    max_clicks_per_minute INTEGER,
    minute_start TEXT,
    minute_clicks INTEGER NOT NULL DEFAULT 0
);
```

| 欄位 | 說明 |
|---|---|
| `code` | 短碼，主鍵，因此天然唯一 |
| `url` | 原網址 |
| `clicks` | 被轉址的次數 |
| `created_at` | 建立時間，ISO 8601 UTC 字串 |
| `deleted_at` | 刪除時間，ISO 8601 UTC 字串；尚未刪除為 `NULL` |
| `expires_at` | 建立時間加上 `ttl_minutes`，UTC 字串，無期限為 `NULL` |
| `max_clicks` | 轉址總上限，無上限為 `NULL` |
| `max_clicks_per_minute` | 短碼每分鐘轉址上限，`NULL` 表示不限流 |
| `minute_start` | 最近一次成功轉址所在分鐘的 UTC 起始時間，初始為 `NULL` |
| `minute_clicks` | 該分鐘的成功轉址次數，初始為 0 |

`status` 由 `db.link_status` 依查詢當下的時間與資料計算，無須背景工作或額外欄位。若次數先用盡，之後到期，狀態會從 `exhausted` 變成 `expired`。詳見 [ADR-0006](adr/0006-link-limits.md)。

刪除採用 soft delete：只把 `deleted_at` 設為刪除時間，資料列本身保留，所以點擊統計在刪除後仍然查得到。因為短碼是主鍵，已刪除的短碼不會再被自動產生或自訂使用，舊的短網址不會意外指向別的網站。見 [ADR-0005](adr/0005-deletion-strategy.md)。

### 每日轉址 `daily_clicks`

| 欄位 | 說明 |
|---|---|
| `code` | 對應 `links.code` |
| `day` | UTC 日期，格式為 `YYYY-MM-DD` |
| `source` | 搜尋、社群、其他或未知 |
| `device` | 行動裝置、電腦、爬蟲或未知 |
| `clicks` | 這組日期、短碼和分類的轉址次數 |

前四欄組成複合主鍵。啟動時自動建立空表，保留既有的 `links.clicks`。查詢按短碼與日期範圍讀取，將同一批資料分別加總成每日、來源和裝置分布。沒有紀錄的日期補零，包含升級前的日期。詳見 [ADR-0002](adr/0002-use-sqlite.md)。

## 短碼產生

- 字元集：Base58，也就是從 `0-9`、`a-z`、`A-Z` 去掉容易看錯的 `0`、`O`、`I`、`l`，共 58 個字元
- 長度：7 碼（可用 `CODE_LENGTH` 修改）
- 使用 Python 的 `secrets` 模組產生，避免短碼可以被預測
- 組合數：58⁷ ≈ 2.2 兆

產生後如果和現有短碼重複，就重新產生，最多重試 5 次。以本專案的規模，撞號機率極低，重試 5 次仍失敗代表系統有問題，會回傳 `500`。產生的短碼如果剛好是保留字（只有 `CODE_LENGTH` 設得很小時才可能發生），也會重新產生。

細節見 [ADR-0003](adr/0003-short-code-generation.md)。

### 自訂短碼規則

- 長度 3 到 32 個字元
- 只能包含 `A-Z`、`a-z`、`0-9`、`-`、`_`
- 不能是保留字：`api`、`docs`、`redoc`、`openapi.json`、`static`（避免和系統路由衝突）

## 主要流程

### 建立短網址

```
POST /api/links
  │
  ├─ 驗證 ttl_minutes、max_clicks、max_clicks_per_minute ── 失敗 → 400 invalid_limits
  ├─ 驗證 url（http/https、長度 ≤ 2048）── 失敗 → 400 invalid_url
  │
  ├─ 有 custom_code？
  │    ├─ 是 → 驗證格式 ── 失敗 → 400 invalid_code
  │    │        └─ 寫入資料庫 ── 主鍵衝突（含已刪除的短碼）→ 409 code_taken
  │    └─ 否 → 產生隨機短碼 → 寫入資料庫（撞號則重試）
  │
  └─ 回傳 201
```

### 轉址

```
GET /{code}
  │
  ├─ BEGIN IMMEDIATE
  ├─ 查資料庫 ── 找不到 → 404 not_found
  ├─ deleted_at 有值？── 是 → 410 gone
  ├─ 現在 ≥ expires_at？── 是 → 410 expired
  ├─ clicks ≥ max_clicks？── 是 → 410 exhausted
  ├─ 同一分鐘且 minute_clicks ≥ max_clicks_per_minute？── 是 → 429 rate_limited
  ├─ 依 Referer 和 User-Agent 分類
  ├─ links.clicks 加一，並以 UPSERT 新增或累加 daily_clicks
  ├─ 一起提交，任一寫入失敗則一起回滾
  └─ 回傳 302，Location = 原網址
```

未設定的限制略過。轉址和刪除在讀取前就取得寫入交易，確保下一個寫入者看到更新後的狀態。取得交易後讀取一次 UTC 時間，供狀態檢查、分鐘計數與每日分析共用。一次 UPDATE 同時增加累計次數和分鐘用量。跨分鐘後，查詢會忽略舊用量，第一次成功轉址才把分鐘用量設為 1。

轉址狀態碼的選擇見 [ADR-0004](adr/0004-redirect-status-code.md)。

## 錯誤處理

路由層遇到錯誤時丟出自訂的 `APIError(status, code, message)`，由一個全域的 exception handler 轉成統一的 JSON 格式（見 [API 規格](api.md#錯誤回應格式)）。FastAPI 內建的請求驗證錯誤也會被轉成同樣的格式。

## 資料庫連線

每個請求開一個新的 SQLite 連線，請求結束就關閉。SQLite 開連線的成本很低，這樣做可以避免多執行緒共用連線的問題。啟動時在同一個寫入交易中建立資料表、用 `PRAGMA table_info(links)` 檢查欄位，再用 `ALTER TABLE` 補上缺少的欄位。升級時既有限制與統計保留，缺少的限制預設為 `NULL`，重複啟動不會重設資料。
