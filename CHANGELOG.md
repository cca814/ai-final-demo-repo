# 變更紀錄

格式參考 [Keep a Changelog](https://keepachangelog.com/zh-TW/1.1.0/)，版本號遵循 [Semantic Versioning](https://semver.org/lang/zh-TW/)。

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
