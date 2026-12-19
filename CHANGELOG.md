# 變更紀錄

格式參考 [Keep a Changelog](https://keepachangelog.com/zh-TW/1.1.0/)，版本號遵循 [Semantic Versioning](https://semver.org/lang/zh-TW/)。

## [未發布]

### 新增

- 支援每個短碼的 `max_clicks_per_minute`。超額時回傳 `429 rate_limited` 和 `Retry-After`，首頁顯示重試時間。舊短碼預設不限流。
- 新增 `GET /api/links/{code}/analytics` 和首頁轉址分析面板，可比較每日流量、來源及裝置。
- SQLite 自動建立 `daily_clicks`，與累計點擊一起寫入。分析資料從升級後開始累計。

- 建立時可指定 `ttl_minutes` 和 `max_clicks`，建立與查詢回應新增 `expires_at`、`max_clicks`、`status`。
- 已到期與次數用盡分別回傳 `410 expired` 和 `410 exhausted`，保留統計與短碼。
- 首頁新增限制設定、短碼查詢與確認刪除。

### 變更

- 啟動時自動補齊舊資料表欄位。轉址與刪除使用 SQLite 寫入交易，302 回應加入 `Cache-Control: no-store`。

## [1.0.0] - 2026-12-14

### 新增

- `POST /api/links`：建立短網址，支援自動產生 7 碼 Base58 短碼（不含 `0`、`O`、`I`、`l`）或自訂短碼
- `GET /{code}`：以 302 轉址到原網址並累計點擊次數，已刪除的短網址回傳 410
- `GET /api/links/{code}`：查詢短網址資訊與點擊次數，已刪除的短網址也查得到
- `DELETE /api/links/{code}`：刪除短網址（soft delete，保留點擊統計，短碼不會再被使用）
- 統一的 JSON 錯誤格式
- 單頁前端介面
- pytest 單元測試與整合測試
- 專案文件：README、開發規劃、API 規格、架構文件、測試計畫、ADR
