# ai-final-demo-repo：短網址服務（URL Shortener）

把很長的網址換成短短的網址，點短網址時會自動轉到原本的網址，並記錄被點了幾次。

後端使用 **FastAPI + SQLite**，前端是一個不需要建置工具的 HTML 頁面。

## 功能

- 把長網址縮成短網址，可以自動產生短碼，也可以自訂短碼
- 開啟短網址時以 **302 Found** 轉址到原網址，每一次點擊都會被計入
- 查詢某個短網址的點擊次數和建立時間
- 刪除短網址（點擊統計會保留；刪除後開啟短網址回傳 **410 Gone**，短碼也不會再被使用）
- 提供一個簡單的網頁介面，也可以直接呼叫 REST API

## 快速開始

需要 Python 3.10 以上。

```bash
# 1. 建立虛擬環境並安裝套件
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. 啟動服務
uvicorn app.main:app --reload

# 3. 開啟瀏覽器
open http://localhost:8000
```

自動產生的 API 互動文件（Swagger UI）在 <http://localhost:8000/docs>。

## 使用範例

```bash
# 建立短網址
curl -X POST http://localhost:8000/api/links \
  -H "Content-Type: application/json" \
  -d '{"url": "https://www.nycu.edu.tw/"}'
# => {"code":"Xk7pQ2m","short_url":"http://localhost:8000/Xk7pQ2m", ...}

# 開啟短網址（-i 顯示回應標頭）
curl -i http://localhost:8000/Xk7pQ2m
# => HTTP/1.1 302 Found
#    location: https://www.nycu.edu.tw/

# 查詢點擊次數
curl http://localhost:8000/api/links/Xk7pQ2m

# 刪除（之後開啟短網址會得到 410 Gone，但仍可查詢統計）
curl -X DELETE http://localhost:8000/api/links/Xk7pQ2m
```

## 設定

透過環境變數設定，全部都有預設值：

| 環境變數 | 預設值 | 說明 |
|---|---|---|
| `BASE_URL` | `http://localhost:8000` | 組出短網址時使用的前綴 |
| `DATABASE_PATH` | `shortener.db` | SQLite 資料庫檔案位置 |
| `CODE_LENGTH` | `7` | 自動產生的短碼長度 |

## 專案結構

```
.
├── app/
│   ├── main.py        # FastAPI 應用程式與路由
│   ├── config.py      # 讀取環境變數
│   ├── db.py          # SQLite 存取
│   ├── codes.py       # 短碼產生與驗證
│   ├── models.py      # 請求與回應的資料模型
│   └── static/
│       └── index.html # 前端頁面
├── tests/             # pytest 測試
├── docs/              # 專案文件
├── requirements.txt
└── README.md
```

## 執行測試

```bash
pytest
```

## 文件

| 文件 | 內容 |
|---|---|
| [docs/plan.md](docs/plan.md) | 開發規劃：範圍、里程碑、工作項目 |
| [docs/api.md](docs/api.md) | REST API 規格 |
| [docs/architecture.md](docs/architecture.md) | 系統架構、資料模型、短碼產生方式 |
| [docs/testing.md](docs/testing.md) | 測試策略與測試案例 |
| [docs/adr/](docs/adr/) | 架構決策紀錄（Architecture Decision Records） |
| [CHANGELOG.md](CHANGELOG.md) | 版本變更紀錄 |
