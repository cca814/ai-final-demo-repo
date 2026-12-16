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
| `DELETE` | `/api/links/{code}` | 刪除短網址 |

---

## `POST /api/links`

建立一個新的短網址。每次呼叫都會建立一筆新的紀錄，即使網址和之前送過的一樣。

### 請求

```json
{
  "url": "https://www.nycu.edu.tw/",
  "custom_code": "nycu"
}
```

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `url` | string | 是 | 原網址，只接受 `http://` 或 `https://` 開頭，最長 2048 字元 |
| `custom_code` | string | 否 | 自訂短碼，3 到 32 個字元，只能包含英文字母、數字、`-`、`_` |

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
  "deleted_at": null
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

### 錯誤

| 狀態碼 | `error.code` | 情況 |
|---|---|---|
| `400` | `invalid_url` | 網址格式錯誤、不是 http/https、或超過 2048 字元 |
| `400` | `invalid_code` | 自訂短碼格式不符 |
| `409` | `code_taken` | 自訂短碼已經被使用，包含已經被刪除的短碼 |

---

## `GET /{code}`

轉址到短碼對應的原網址，並把點擊次數加 1。

### 回應

`302 Found`，`Location` 標頭為原網址。

```
HTTP/1.1 302 Found
location: https://www.nycu.edu.tw/
```

使用 302 而不是 301，是因為瀏覽器會快取 301，之後的點擊就不會經過伺服器，點擊次數會少算。見 [ADR-0004](adr/0004-redirect-status-code.md)。

### 錯誤

| 狀態碼 | `error.code` | 情況 |
|---|---|---|
| `404` | `not_found` | 短碼不存在 |
| `410` | `gone` | 短網址已被刪除 |

---

## `GET /api/links/{code}`

查詢短網址的資訊。查詢本身不會增加點擊次數。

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
  "deleted_at": null
}
```

### 錯誤

| 狀態碼 | `error.code` | 情況 |
|---|---|---|
| `404` | `not_found` | 短碼不存在 |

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
