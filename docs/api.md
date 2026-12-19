# API 規格

- Base URL：`http://localhost:8000`（可用環境變數 `BASE_URL` 修改）
- 請求與回應的格式都是 JSON（轉址除外）
- 時間一律使用 ISO 8601 格式的 UTC 時間，例如 `2026-12-14T08:30:00Z`

## 端點總覽

| 方法 | 路徑 | 說明 |
|---|---|---|
| `POST` | `/api/links` | 建立短網址 |
| `GET` | `/{code}` | 轉址到原網址 |
| `GET` | `/api/links/{code}` | 查詢短網址資訊與點擊次數 |
| `GET` | `/api/links/{code}/analytics` | 查詢轉址分析 |
| `DELETE` | `/api/links/{code}` | 刪除短網址 |

---

## `POST /api/links`

建立一個新的短網址。每次呼叫都會建立一筆新的紀錄，即使網址和之前送過的一樣。

### 請求

```json
{
  "url": "https://www.nycu.edu.tw/",
  "custom_code": "nycu",
  "ttl_minutes": 60,
  "max_clicks": 50,
  "max_clicks_per_minute": 5
}
```

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `url` | string | 是 | 原網址，只接受 `http://` 或 `https://` 開頭，最長 2048 字元 |
| `custom_code` | string | 否 | 自訂短碼，3 到 32 個字元，只能包含英文字母、數字、`-`、`_` |
| `ttl_minutes` | integer | 否 | 自建立起有效 1 至 525600 分鐘 |
| `max_clicks` | integer | 否 | 允許成功轉址 1 至 1000000 次 |
| `max_clicks_per_minute` | integer | 否 | 同一短碼每個 UTC 分鐘可成功轉址 1 至 1000000 次 |

三個限制可單獨或同時設定，省略或傳 `null` 表示該項不限制。只接受 JSON 整數，字串、浮點數與布林值都會被拒絕。

沒有給 `custom_code` 時，系統會自動產生 7 碼的短碼，只使用 Base58 字元（不含容易看錯的 `0`、`O`、`I`、`l`）。

### 回應

`201 Created`

```json
{
  "code": "nycu",
  "short_url": "http://localhost:8000/nycu",
  "url": "https://www.nycu.edu.tw/",
  "clicks": 0,
  "created_at": "2026-12-14T08:30:00Z",
  "deleted_at": null,
  "expires_at": "2026-12-14T09:30:00Z",
  "max_clicks": 50,
  "max_clicks_per_minute": 5,
  "retry_after_seconds": null,
  "status": "active"
}
```

| 欄位 | 說明 |
|---|---|
| `code` | 短碼 |
| `short_url` | 完整的短網址 |
| `url` | 原網址 |
| `clicks` | 被轉址的次數 |
| `created_at` | 建立時間 |
| `deleted_at` | 刪除時間；尚未刪除時為 `null` |
| `expires_at` | UTC 到期時間，無期限為 `null` |
| `max_clicks` | 轉址次數上限，無上限為 `null` |
| `max_clicks_per_minute` | 每分鐘上限，無上限為 `null` |
| `retry_after_seconds` | 暫時限流時距下一個整分的秒數（向上取整），其他情況為 `null` |
| `status` | 依序判定為 `deleted`（已刪除）、`expired`（已到期）、`exhausted`（總次數用盡）、`rate_limited`（暫時限流）或 `active`（可轉址） |

### 錯誤

| 狀態碼 | `error.code` | 情況 |
|---|---|---|
| `400` | `invalid_limits` | 有效時間、轉址總上限或每分鐘上限的型別或範圍錯誤 |
| `400` | `invalid_url` | 網址格式錯誤、不是 http/https、或超過 2048 字元 |
| `400` | `invalid_code` | 自訂短碼格式不符 |
| `409` | `code_taken` | 自訂短碼已經被使用，包含已到期、次數用盡和已刪除的短碼 |

---

## `GET /{code}`

只有 `active` 才會轉址並計數。最後一次總額度仍回傳 302，下一次起回傳 410。到期時間一到就停止轉址。失敗的請求不計次。

所有訪客共用短碼的分鐘額度。例如每分鐘上限為 2，若 12:04:40 前已成功轉址兩次，12:04:40 的請求會收到以下回應。12:05:00 起重新計算，仍須符合期限及總上限。查詢資訊或分析不受此限制。

```http
HTTP/1.1 429 Too Many Requests
Retry-After: 20
Cache-Control: no-store
Content-Type: application/json

{"error":{"code":"rate_limited","message":"This link has reached its minute limit."}}
```

### 回應

`302 Found`，`Location` 標頭為原網址。

```
HTTP/1.1 302 Found
location: https://www.nycu.edu.tw/
cache-control: no-store
```

使用 302 而不是 301，是因為瀏覽器會快取 301，之後的點擊就不會經過伺服器，點擊次數會少算。見 [ADR-0004](adr/0004-redirect-status-code.md)。

### 錯誤

| 狀態碼 | `error.code` | 情況 |
|---|---|---|
| `404` | `not_found` | 短碼不存在 |
| `410` | `gone` | 短網址已被刪除 |
| `410` | `expired` | 目前時間已達或超過到期時間 |
| `410` | `exhausted` | 已達轉址總上限 |
| `429` | `rate_limited` | 本分鐘額度用盡，`Retry-After` 為建議等待秒數 |

---

## `GET /api/links/{code}`

查詢短網址的資訊。查詢本身不會增加點擊次數。已到期或次數用盡仍回傳 200，包含原網址和統計，也可以繼續執行刪除。

已刪除的短網址仍然可以查詢，回應中的 `deleted_at` 會是刪除時間，`clicks` 保留刪除前的數字。

### 回應

`200 OK`，欄位同 [`POST /api/links` 的回應](#回應)。

```json
{
  "code": "nycu",
  "short_url": "http://localhost:8000/nycu",
  "url": "https://www.nycu.edu.tw/",
  "clicks": 42,
  "created_at": "2026-12-14T08:30:00Z",
  "deleted_at": null,
  "expires_at": "2026-12-14T09:30:00Z",
  "max_clicks": 50,
  "max_clicks_per_minute": 5,
  "retry_after_seconds": null,
  "status": "active"
}
```

### 錯誤

| 狀態碼 | `error.code` | 情況 |
|---|---|---|
| `404` | `not_found` | 短碼不存在 |

---

## `GET /api/links/{code}/analytics`

`days` 預設為 7，接受 1 到 30 的整數，包含 UTC 今天。查詢不消耗額度，已到期、用盡或刪除的連結仍可查詢。未知短碼回傳 `404 not_found`，天數無效回傳 `400 invalid_days`。

假設今天是 2026-12-19，呼叫 `GET /api/links/event/analytics?days=2` 可得到以下 `200 OK` 回應。

```json
{
  "code": "event",
  "total": 3,
  "daily": {"2026-12-18": 0, "2026-12-19": 3},
  "sources": {"search": 2, "social": 0, "other": 0, "unknown": 1},
  "devices": {"mobile": 2, "desktop": 0, "bot": 1, "unknown": 0}
}
```

`total` 是期間內記錄到的成功轉址次數。`daily`、`sources`、`devices` 各自加總都等於 `total`。沒有紀錄的日期和類別為 0。升級前的點擊只計入短網址的累計 `clicks`。

- `sources` 依 HTTP(S) `Referer` 主機名及其子網域分類。Google（google.com、google.com.tw）、Bing、DuckDuckGo 歸入 `search`，Facebook、Instagram、X、t.co、LinkedIn 歸入 `social`。其餘可辨識的主機歸入 `other`，缺少或無法解析時歸入 `unknown`。
- `devices` 依 `User-Agent` 依序判斷爬蟲與預覽、行動裝置、電腦，無法判斷時歸入 `unknown`。標頭可能被省略或偽造，分類僅供估算。

---

## `DELETE /api/links/{code}`

刪除短網址。資料不會從資料庫移除，而是記錄刪除時間（soft delete）。刪除後：

- 開啟短網址回傳 `410 gone`
- 仍然可以用 `GET /api/links/{code}` 查詢統計
- 該短碼不能再被使用，用它建立新短網址會得到 `409 code_taken`

### 回應

`204 No Content`，沒有回應內容。

### 錯誤

| 狀態碼 | `error.code` | 情況 |
|---|---|---|
| `404` | `not_found` | 短碼不存在 |
| `410` | `gone` | 短網址已經被刪除過 |

---

## 錯誤回應格式

所有錯誤都使用同樣的格式：

```json
{
  "error": {
    "code": "not_found",
    "message": "Short code 'abc123' does not exist."
  }
}
```

| 欄位 | 說明 |
|---|---|
| `error.code` | 機器可讀的錯誤代碼，程式應該用這個欄位判斷錯誤種類 |
| `error.message` | 給人看的英文說明，內容可能會改變，程式不應依賴 |

### 所有端點共用的錯誤

| 狀態碼 | `error.code` | 情況 |
|---|---|---|
| `400` | `invalid_request` | 請求內容不是合法 JSON、缺少必填欄位、或欄位型別錯誤 |
