# 架構決策紀錄（ADR）

每個 ADR 記錄一個重要的技術決策：當時的背景、做了什麼決定、考慮過哪些替代方案、帶來什麼影響。

| 編號 | 標題 | 狀態 |
|---|---|---|
| [0001](0001-use-fastapi.md) | 使用 FastAPI 作為 Web 框架 | 已採用 |
| [0002](0002-use-sqlite.md) | 使用 SQLite 作為資料庫 | 已採用 |
| [0003](0003-short-code-generation.md) | 短碼產生方式 | 已採用 |
| [0004](0004-redirect-status-code.md) | 轉址使用的 HTTP 狀態碼 | 已採用 |
| [0005](0005-deletion-strategy.md) | 刪除短網址的方式 | 已採用 |
| [0006](0006-link-limits.md) | 在轉址時檢查期限與次數 | 已採用 |

## 格式

```markdown
# ADR-XXXX：標題

- 狀態：提議中 / 已採用 / 已取代
- 日期：YYYY-MM-DD

## 背景
## 決定
## 考慮過的替代方案
## 影響
```
