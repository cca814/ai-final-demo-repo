# ai-final-demo-repo：短網址服務（URL Shortener）

把很長的網址換成短短的網址，點短網址時會自動轉到原本的網址，並記錄被點了幾次。

後端使用 **FastAPI + SQLite**，前端是一個不需要建置工具的 HTML 頁面。

## 功能

- 把長網址縮成短網址，可以自動產生短碼，也可以自訂短碼
- 可設定有效期限、轉址總上限和每分鐘轉址上限。暫時限流時回傳 **429 Too Many Requests**
- 在首頁查看近 7 天或 30 天的每日轉址次數、來源和裝置分布
- 每次成功回傳 **302 Found** 計一次，失效後回傳 **410 Gone**
- 首頁輸入短碼即可查詢狀態、轉址次數、上限和到期時間，也能確認後刪除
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

# 查詢近 7 天的轉址分析
curl "http://localhost:8000/api/links/my-link/analytics?days=7"

# 刪除（之後開啟短網址會得到 410 Gone，但仍可查詢統計）
curl -X DELETE http://localhost:8000/api/links/Xk7pQ2m
```

## 試用限時、限次連結

例如開放一小時的活動報名入口，最多轉址 30 次。在首頁填入有效時間 `60` 和轉址上限 `30`，或執行下列指令。

```bash
curl -X POST http://localhost:8000/api/links \
  -H "Content-Type: application/json" \
  -d '{"url":"https://example.org/signup","custom_code":"event","ttl_minutes":60,"max_clicks":30}'
curl http://localhost:8000/api/links/event
```

三種限制都可留空。輸入短碼按「查詢」就能更新狀態，不消耗次數。連結預覽工具發出的 GET 也可能消耗次數，因此轉址次數不能當成報名人數。

## 試用每分鐘限流

在首頁將「每分鐘轉址上限」設為 1，或執行以下指令。若兩次請求落在同一個 UTC 分鐘，第一次會收到 302，第二次會收到 429。查看回應的 `Retry-After` 即可知道幾秒後能重試。

```bash
curl -X POST http://localhost:8000/api/links \
  -H "Content-Type: application/json" \
  -d '{"url":"https://example.org","custom_code":"flash","max_clicks_per_minute":1}'
curl -i http://localhost:8000/flash
curl -i http://localhost:8000/flash
```

同一短碼的訪客共用額度。每到整分就會恢復分鐘額度，原本的到期時間與總上限仍有效。限流期間可查詢統計，429 不計入轉址次數。升級前建立的短碼預設不限流。

## 查看轉址分析

建立或查詢短碼後，展開「轉址分析」，切換近 7 天或 30 天。日期以 UTC 計算，包含今天。來源與裝置由請求標頭推估，分析表只保存各類別的每日次數，不記錄 IP、完整來源網址或原始 User-Agent。

從舊版升級時，服務會自動建立分析表。原有累計次數保留，升級前的日期在分析中顯示為 0。

**使用範圍**　本機示範服務沒有登入機制。知道短碼的人都能查到原網址、查看分析或刪除連結，即使連結失效，原網址仍可查詢。請勿用於分享機密內容。

**從 1.0 升級**　先停止舊版服務並備份 SQLite 檔案，再使用原本的 `DATABASE_PATH` 啟動新版。啟動時自動補欄位，舊連結不設期限和次數上限，原統計及刪除紀錄保留。舊版程式不會檢查新限制，請避免混用。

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
