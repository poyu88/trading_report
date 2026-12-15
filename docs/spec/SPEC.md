# SPEC.md — 股票交易正規化／SQLite／FIFO／明細報表技術規格

> 專案：`trading_report`
>
> 文件版本：v2.0（全新 Database-first 設計）
>
> 日期：2026-11-20
>
> 依據：同版 `PRD.md` 與來源檔 `Statement (2).xls`、欄位參考 `股票對帳單.xlsx`
>
> 狀態：**P0 契約生效且已實作／驗證**（見 `docs/test/TDD_STATUS.md`、程式 `backend/`）。Milestone D（統計／UI）仍為 P1 未實作。本檔為技術／財務契約權威，非綠地設計草稿。

## 1. 架構與邊界

```text
[input: .csv / .xls / .xlsx]
          │
          ▼
   FileDetector + Parsers   ← 券商 configs/profiles/*.json
          │
          ▼
   RawRow → Normalizer → Validator
             │       └───────> import_errors
             ▼
        SQLite (本機)
   ┌─────────┼───────────────────────────────┐
   │         │                               │
 raw_rows   trades + accounts       import_batches
             │
             ▼
      FIFO Matcher (純業務邏輯)
             │
             ▼
      allocation_runs + allocations + exceptions
             │
             ▼
     Report Projector → Detail XLSX Writer ──> detail.xlsx
                        │                     (僅表頭 + 明細列)
                        └──────────────────> audit.json / exceptions.csv

     [P1] Stats Projector ───────────────────> stats.xlsx（另一個檔案）
```

**關鍵不變條件**：`trades` 永遠表示未拆的券商交易，`allocations` 記錄拆出的 FIFO 關係；Excel 為可重建的投影。不得以 Excel 做交易狀態管理，也不在 Detail XLSX 內產生統計／加總資料列。

## 2. 免費技術棧

| 元件 | 技術 | 角色 | 是否必需 |
|---|---|---|---|
| Runtime | Python 3.11+ | 跨平台核心程式 | P0 |
| 套件與鎖定 | `uv`、`pyproject.toml`、`uv.lock` | 管理虛擬環境、可重現安裝 | P0 |
| DB | **SQLite 3**（本機檔案） | 原始、正規化、配對、稽核資料 | P0 |
| ORM | `SQLAlchemy` 2.x | ORM／交易／SQLite 封裝 | P0 |
| Migration | `Alembic` | Schema 版本升級 | P0 |
| CSV | Python `csv` | CSV 解析 | P0 |
| 真 Excel | `python-calamine` | 讀 `.xls` 與 `.xlsx` | P0 |
| HTML 偽 XLS | `beautifulsoup4` | 讀 HTML table | P0 |
| Excel 輸出 | `openpyxl` | 生成全新的 `.xlsx`，不依賴 Excel 軟體 | P0 |
| Decimal & FIFO | `decimal` / `collections.deque` | 精確金額／FIFO 序列 | P0 |
| 日期／雜湊／CLI | `datetime` / `hashlib` / `argparse` / `json` | 標準函式庫 | P0 |
| 測試／檢查 | `pytest` / `ruff` | 單元、整合、靜態檢查 | 開發 P0 |
| 介面 | `streamlit` | 本機瀏覽器操作介面 | P1 |

- 核心依賴優先免費開源；不用收費 API、Office COM、自架伺服器或第三方資料庫服務。
- SQLite 是單機資料庫檔，SQLite 同時間只能有一個寫入交易；CLI 本機單使用者工作量足夠。未來多人協作才考慮 PostgreSQL。
- SQLite `NUMERIC` 可能觸發浮點轉換；**價格／金額儲存為規範化十進位字串 `TEXT`**，在 Python 使用 `Decimal` 進行運算；不使用 SQLite `SUM()` 聚合這些 TEXT 金額，也不使用 SQLite REAL 儲存資金。
- `quantity` 使用整數 `INTEGER`（本版台股股數），含比例等非整數數值在 Python `Decimal` 計算；可在日後增加金額整數最小單位策略。
- 來源 profile 第一版採 `JSON`（標準函式庫）而非額外引入 YAML 依賴；檔案放在 `configs/profiles/*.json`。

### 2.1 Windows / Cursor Terminal 初始化

**既有專案（現行）**：先切換到儲存庫根目錄（含 `pyproject.toml`），執行環境安裝與檢查。勿再跑 `uv init` 覆寫設定。

**A. 環境安裝（安全預設；不寫入交易 DB）**

```powershell
# 於專案根目錄
uv sync
uv run pytest
uv run ruff check .
```

**B. Schema／正式 DB（非日常預設；需明確意圖）**

- `uv run alembic upgrade head`、對 **正式 reserved** `data/trading.db` 的 `import`／`match`／`report` 等會寫入資料庫的指令，**不得**當成一般環境初始化步驟。
- 一般開發請用預設隔離庫（台股 `data/uat/tw_dev.db`；複委託 `data/uat/complex_brokerage/cb_dev.db`）或明示其他 UAT 路徑；`workflow menu` 無 `--db` 時即走開發預設。
- 僅在使用者明確授權、且已備份／知情時，才對正式 reserved 路徑執行 migration 或業務寫入；日後正式庫應為全新建立，不沿用舊庫。
- Agent／文件示例**不**預設對正式 reserved 路徑執行 migration。
- Owner 正式日常操作使用根參數 `--production`（置於子命令之前），並設定環境變數 `TRADING_REPORT_PRIVATE_ROOT` 為可用正式資料外部根。台股正式模式僅允許該根下 `data/trading.db`；複委託僅允許該根下 `data/complex_brokerage.db`。外部根未設定／無效／不可用時**禁止**靜默回退開發工作區。未加 `--production` 時，正式路徑寫入仍拒絕。台股與複委託不得跨產品讀寫。

**C. 隔離 UAT**

- 驗收請用隔離副本（`data/uat/...`）與 `output/uat_<主題>/`；路徑與禁寫正式庫見 [`docs/DEVELOPMENT_WORKFLOW.md`](../DEVELOPMENT_WORKFLOW.md) §2.8。
- UAT 用的 `--db` 必須事先以**一致性快照**建立並備妥測試資料（見 §10.2／§11；細節亦見 README §2.1）。

> 僅在**尚無** `pyproject.toml` 的綠地才考慮 `uv init --python 3.11` 與 `uv add …`；已有專案禁止盲目覆寫。Dependencies 的版本由 `uv.lock` 鎖定，不依賴 `latest` 浮動版本。

## 3. 專案目錄

```text
trading_report/
├── .cursor/                    # 使用者已建立的 Cursor Rules／Hooks，可另審查
├── hooks/
├── docs/
│   ├── prd/
│   │   └── PRD.md
│   ├── spec/
│   │   └── SPEC.md              # 本檔
│   ├── CODING_STANDARDS.md      # Python 風格唯一權威
│   ├── DEVELOPMENT_WORKFLOW.md
│   ├── audit/
│   └── test/
├── configs/
│   └── profiles/
│       ├── statement_html_v1.json
│       └── esun_xlsx_v1.json
├── backend/
│   ├── __init__.py
│   ├── cli.py                   # python -m backend.cli
│   ├── config.py
│   ├── domain/
│   │   ├── models.py            # Decimal, Trade, Lot, Allocation
│   │   └── exceptions.py
│   ├── ingest/
│   │   ├── detector.py
│   │   ├── csv_parser.py
│   │   ├── excel_parser.py
│   │   ├── esun_xlsx_parser.py  # 玉山 XLSX 結構重塑
│   │   ├── html_parser.py
│   │   ├── mapping.py
│   │   ├── normalizer.py
│   │   └── validator.py
│   ├── db/
│   │   ├── models.py            # SQLAlchemy ORM
│   │   ├── session.py
│   │   └── repositories.py
│   ├── services/
│   │   ├── import_service.py
│   │   ├── fifo_matcher.py
│   │   ├── allocation_service.py
│   │   ├── reconciliation.py
│   │   ├── report_finance.py    # TRUNC／價金守恆／收入公式
│   │   ├── report_service.py
│   │   └── backup_service.py
│   └── reports/
│       ├── detail_projector.py
│       ├── detail_writer.py
│       ├── field_schema.py
│       ├── audit_writer.py
│       ├── fifo_trace_writer.py
│       └── conservation_writer.py
├── alembic/
│   └── versions/
├── tests/
│   ├── fixtures/               # 合成資料；不得提交真實對帳單
│   ├── test_detector.py
│   ├── test_normalizer.py
│   ├── test_import_idempotency.py
│   ├── test_fifo.py
│   ├── test_fee_once.py
│   ├── test_opening_lots.py
│   ├── test_report_schema.py
│   ├── test_report_no_totals.py
│   ├── test_end_to_end.py
│   └── …（其餘見 git；含 day_trade／esun／TRUNC／UAT 守恆等）
├── data/                        # 私有，不納入 Git
│   ├── trading.db
│   ├── source_archive/
│   └── backups/
├── input/                       # 私有，不納入 Git
├── output/                      # 私有，不納入 Git
├── pyproject.toml
├── uv.lock
├── .gitignore
└── README.md
```

## 4. 來源辨識與解析

### 4.1 檔案型態偵測優先序

| 實際型態 | 偵測條件 | 解析器 |
|---|---|---|
| 真二進位 XLS | OLE magic `D0 CF 11 E0 A1 B1 1A E1` | `python-calamine` |
| XLSX | ZIP signature + 必要 Excel 內部路徑 | `python-calamine` |
| HTML 偽 XLS | 解碼後存在可解析的 `<table>` | `BeautifulSoup` |
| CSV | 可用候選編碼解碼、分隔符及欄位驗證通過 | `csv` |
| 未知/破損 | 以上均無法確認 | 拒絕，記錄原因 |

- 檔案副檔名僅作參考；拒絕可疑超大檔案或檔案中執行內容，不載入外部連結／巨集。
- CSV 解碼優先 `utf-8-sig`、`utf-8`，再以設定／人工選擇 `cp950` 或 `big5`；有多個看似可解碼的結果時以欄名驗證，不能用 `errors="ignore"`。
- 保留來源列號：HTML 的 table row index、CSV 實際 record number、Excel sheet+row；來源工作表由 profile 指定或要求選擇。
- `python-calamine` 讀取日期可能得到日期物件、序號或字串；正規化器要依欄位型別與 workbook 日期系統處理，不能把不明數值自行當日期。

### 4.2 本次來源實例及 Mapping Profile

來源 `Statement (2).xls`：實際 HTML 表格 18 欄，65 筆現股交易。示範 profile：

```json
{
  "profile_id": "statement_html_v1",
  "version": 1,
  "source_format": "html_table",
  "table_index": 0,
  "required_headers": ["商品", "成交日", "買賣別", "成交股數"],
  "column_map": {
    "商品": "symbol_and_name",
    "成交日": "trade_date",
    "買賣別": "side_raw",
    "幣別": "currency_raw",
    "成交價": "unit_price",
    "成交股數": "quantity",
    "成交金額": "gross_amount",
    "手續費": "commission",
    "交易稅": "tax",
    "淨收付": "net_settlement",
    "利息": "interest",
    "融資金額/ 擔保價款": "margin_amount",
    "下單來源別": "order_channel"
  },
  "exclude_row_prefixes": ["總合("]
}
```

*備註：HTML 表頭的空白與 `<br>` 必須先正規化成統一字串；profile 的 key 用解析後的標準化表頭比對，且要明確回報未匹配欄。正式 profile 需涵蓋其餘 18 欄原始欄位的留存。*

### 4.2.1 玉山真 XLSX（`esun_xlsx_v1`）

來源 `玉山.xlsx`：真 XLSX，資料區表頭非第 1 列。結構規則：

| 列類型 | 特徵 | 處理 |
|---|---|---|
| 日期列 | 僅成交日（date／可解析日期字串），其餘業務欄空白 | 更新「目前日期」；本身不產生交易 |
| 來源交易候選列（已支援） | 交易類別為四種之一，含名稱／股數／單價／價金／費用 | 繼承目前日期；下一列應為代號列；計入 `recognized_*`／來源核對；正規化成功後可入 `trades` |
| 來源交易候選列（未支援） | 交易類別非四種之一（如融資／融券／配股）且非結構列 | 仍輸出扁平列供 `normalize`；列 `UNSUPPORTED_TRADE_TYPE`，**不得靜默丟棄**；寫入 `raw_rows` error；**不入** `trades`；**不計入**來源核對 |
| 代號列 | 交易類別空白，股票名稱欄為數值代號（可能為負） | 與上一成交候選列合併；代號正規化為正整數字串 |
| 小計列 | 儲存格含「小計」 | 排除，不入庫、不進候選列 |
| 頁尾／說明 | 「資料筆數」「說明」等 | 排除；頁尾「資料筆數／價金／費／稅」供來源核對基準 |

**語意對照**：來源交易候選列 ⊇ 已正規化交易 ∪ 未支援交易；來源核對只比較「已支援四類型合計」與頁尾，故頁尾若含未支援列則 `matched=false` 為預期訊號，不是把未支援列改計入核對。

示範 profile（欄名以正規化後比對）：

```json
{
  "profile_id": "esun_xlsx_v1",
  "version": 1,
  "source_format": "esun_xlsx",
  "required_headers": ["交易類別", "股票名稱", "成交股數", "成交單價", "成交價金"],
  "column_map": {
    "交易類別": "side_raw",
    "股票名稱": "name",
    "成交股數": "quantity",
    "成交單價": "unit_price",
    "成交價金": "gross_amount",
    "手續費": "commission",
    "交易稅": "tax",
    "利息": "interest",
    "淨收付金額": "net_settlement",
    "成交日": "trade_date",
    "股票代號": "symbol"
  },
  "exclude_row_prefixes": ["資料筆數", "說明"],
  "side_map": {
    "現股買進": "BUY",
    "現股賣出": "SELL",
    "現沖買進": "BUY",
    "現沖賣出": "SELL"
  },
  "trade_type_map": {
    "現股買進": "CASH",
    "現股賣出": "CASH",
    "現沖買進": "DAY_TRADE",
    "現沖賣出": "DAY_TRADE"
  },
  "unsupported_sides": {},
  "default_currency": "TWD",
  "date_formats": ["%Y/%m/%d", "%Y-%m-%d"],
  "gross_tolerance": "1"
}
```

**現沖與一般現股 FIFO 邊界**：`現股*` → BUY／SELL、`trade_type=CASH`；`現沖*` → BUY／SELL、`trade_type=DAY_TRADE`；皆可入庫。DAY_TRADE 與 CASH 為獨立 lot pool。同日無序現沖**必須**與當日對應買賣相互 FIFO（當日 BUY 建 lot → 當日 SELL FIFO，含先賣後買），**不得**因缺 time／sequence 標 `ORDER_AMBIGUITY` 而跳過；lot 不跨日、不消耗 CASH。未配平進 `reconciliation_issues`，不是解析錯誤。缺日期繼承或缺次列代號 → 列級驗證錯誤。profile／結構失敗 → apply 整批不寫入並 rollback。

### 4.3 Canonical Trade 模型

```python
@dataclass(frozen=True)
class Trade:
    trade_id: str
    account_id: str
    source_row_id: str
    symbol: str                 # 股票代號，文字，不得 int 化
    name: str | None
    trade_date: date
    trade_time: time | None
    trade_sequence: int | None # 真實或人工核准的順序；不可自行虛構
    side: Literal["BUY", "SELL"]
    trade_type: Literal["CASH", "DAY_TRADE", "MARGIN"]
    currency: str               # 預設 TWD，僅來源/設定有證據時
    quantity: int
    unit_price: Decimal
    gross_amount: Decimal
    commission: Decimal
    tax: Decimal
    interest: Decimal
    net_settlement: Decimal | None
```

`trade_id` 可使用 UUID；來源紀錄 ID 及可疑重複 fingerprint 應分開，不以 fingerprint 直接當交易唯一鍵。

### 4.4 正規化規則

- `symbol_and_name` 拆為股票代碼及名稱；股票代碼始終為字串。
- `現股買進/賣出`、`現沖買進/賣出`、`融資買進/賣出`（已映射 Profile）經 `side_map` → BUY／SELL；`trade_type_map` → CASH／DAY_TRADE／MARGIN；其他語意一律先列未支援例外（`unsupported_sides`／`UNSUPPORTED_TRADE_TYPE`）。融券等未授權標籤不得猜測映射。
- 標準 CSV（`standard_trade_csv_v1`）`trade_type` 欄可為 `CASH`／`DAY_TRADE`／`MARGIN`；MARGIN 保留來源成交價金、淨收付、費稅、利息，不得改寫為 CASH。
- 玉山次列代號：來源數值取絕對值後轉整數字串（如 `-4971.0` → `4971`）；禁止以 float 科學記號或帶小數點字串入庫。
- 現沖股數、單價、成交金額、手續費、交易稅採與現股相同正規化；費用用來源值，不重算不分攤。
- `臺幣`／`TWD` 標準化為 `TWD`；未知幣別不得推定。無幣別欄時僅在 profile 明示 `default_currency` 時使用。
- 小數、逗號、負號採明確 parser；`Decimal(text.replace(',', ''))`；不得用 `float()` 做金額計算。
- 日期從 `YYYY/MM/DD` 等已確認格式轉為 `date`，禁止不明格式的月份／日期猜測；玉山成交列繼承日期列。
- `quantity` 必須是正整數；單價、成交金額、費用不得為負（若出現應透過交易類別規則核實）；淨收付可為負（買進流出）。
- 交易原始 JSON 完整保留，包括其他稅費／利息／融資欄位，即使 V1 不做對應交易類型處理。
- 對來源帳戶及證券別沒有充分資訊時，由使用者指定並寫入批次，不能偷偷使用另一券商帳戶。

## 5. SQLite Schema（供 Alembic 建表）

**ORM 以此表格為準；所有主鍵、外鍵、唯一鍵、檢查限制由 migrations 管理。**

| 表名 | 主鍵 / 核心欄位 | 唯一與關聯／責任 |
|---|---|---|
| `brokers` | `id`, `name` | 券商主檔 |
| `accounts` | `id`, `broker_id`, `account_label` | 券商＋帳戶唯一；防止跨帳戶 FIFO |
| `import_batches` | `id`, `account_id`, `file_sha256`, `filename`, `profile_id`, `profile_version`, `imported_at_utc`, `status` | 同帳戶來源重複管制；保留 reprocess 版本與狀態 |
| `raw_rows` | `id`, `batch_id`, `sheet_name`, `row_index`, `raw_json`, `row_sha256`, `parse_status`, `error_code` | 原始列與解析結果；`UNIQUE(batch_id, sheet_name, row_index)` |
| `trades` | `id`, `raw_row_id`, `account_id`, `symbol`, `trade_date`, `trade_time`, `sequence`, `side`, `trade_type`, `currency`, `quantity`, `unit_price_txt`, `gross_amount_txt`, `commission_txt`, `tax_txt`, `interest_txt`, `net_settlement_txt`, `external_trade_id` | `UNIQUE(raw_row_id)`；經驗證正規化交易，原值不因 FIFO 改變 |
| `opening_lots` | `id`, `account_id`, `symbol`, `currency`, `buy_date`, `quantity`, `unit_cost_txt`, `approval_note`, `source_reference`, `status` | 使用者核准的期初持倉；不能憑空建立成本 |
| `allocation_runs` | `id`, `algorithm_version`, `input_fingerprint`, `started_at_utc`, `finished_at_utc`, `status`, `config_json` | 每次配對版本；不可覆蓋舊版本。現行 Two-Pass 政策之 `algorithm_version`＝`fifo_v3_two_pass_same_day_reconcile`；`config_json` 應含 `cash_same_day_policy=prior_inventory_then_same_day_reconcile`（舊 run 可仍為 v2／`prior_inventory_first`） |
| `fifo_allocations` | `id`, `run_id`, `buy_trade_id`, `opening_lot_id`, `sell_trade_id`, `allocated_quantity`, `sequence_no`, `match_type` | 買進來源二選一；一筆賣出可對多筆買進；`allocated_quantity > 0`；`match_type`∈{`STANDARD_FIFO`,`SAME_DAY_RECONCILED`,`DAY_TRADE_FIFO`}，預設 `STANDARD_FIFO` 相容舊列 |
| `reconciliation_issues` | `id`, `run_id`, `batch_id`, `trade_id`, `issue_code`, `severity`, `detail_json`, `resolved_at_utc` | 待處理例外；指向資料來源 |
| `report_runs` | `id`, `allocation_run_id`, `report_type`, `file_path`, `file_sha256`, `created_at_utc`, `status`, `schema_version` | 報表版本、輸出追溯 |

### 5.1 核心 SQL 約束示意

```sql
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS trades (
    id TEXT PRIMARY KEY,
    raw_row_id TEXT NOT NULL UNIQUE REFERENCES raw_rows(id),
    account_id TEXT NOT NULL REFERENCES accounts(id),
    symbol TEXT NOT NULL,
    trade_date TEXT NOT NULL,       -- ISO YYYY-MM-DD
    trade_time TEXT,                -- 可空；原始有值才填
    trade_sequence INTEGER,         -- 無可信順序時 NULL
    side TEXT NOT NULL CHECK (side IN ('BUY','SELL')),
    trade_type TEXT NOT NULL CHECK (trade_type IN ('CASH', 'DAY_TRADE', 'MARGIN')),
    currency TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price_txt TEXT NOT NULL,
    gross_amount_txt TEXT NOT NULL,
    commission_txt TEXT NOT NULL,
    tax_txt TEXT NOT NULL,
    interest_txt TEXT NOT NULL DEFAULT '0',
    net_settlement_txt TEXT,
    external_trade_id TEXT
);
CREATE INDEX IF NOT EXISTS ix_trades_fifo
ON trades(account_id, symbol, currency, trade_date, trade_time);
```

> 上面是部分示例 DDL，不是完整 migration；不應與 Alembic 自動產生的正式 schema 重複執行。正式 migration 仍應額外驗證 decimal 字串格式、FK、唯一約束、單側 opening lot 欄位以及批次狀態轉移。

### 5.2 Decimal 精度契約

- SQLite 持久化：`Decimal` 轉成規範化十進位字串（例如 `"172.00"`）；讀取時轉回 `Decimal`。
- 欄位驗證：價格 `> 0`，成交價金 `>= 0`，費用 `>= 0`；各幣別允許的小數位與四捨五入政策由設定控制。
- 運算：絕不使用 Python `float`、SQLite `REAL` 或 SQL `SUM(CAST(text AS REAL))` 計算財務結果。
- 預設台幣金額輸出至小數 2 位（保留來源實際精度作為 DB 原值），實際券商整元舍入可透過 profile 定義；不可推定所有券商相同。

### 5.3 批次與交易去重

- 同帳戶、同檔案內容雜湊、同一來源處理版本：重複匯入返回已有批次，不新增交易。
- 同一檔內 `raw_rows` 有唯一座標；可能相同的兩筆實際成交（同日同價同量）仍可分開留存。
- 跨檔可能重疊：若提供可靠 `external_trade_id`，使用券商＋帳戶＋外部 ID 確認；否則建立 `POTENTIAL_DUPLICATE` 例外供人工確認，暫不自動抹除。
- Profile 更新後重新解析來源，需明確 `reprocess` 流程與版本、審計事件；避免同一交易重複產生多筆 active 記錄。
- 檔案封存可使用 `data/source_archive/<sha256>.<ext>`，目錄與交易 DB 都不能納入 Git。

## 6. FIFO 演算法規格

### 6.1 Scope 與排序

分組鍵：`account_id, symbol, currency, trade_type`；CASH、DAY_TRADE、MARGIN 為獨立 pool。
- **MARGIN（FR-15）**：獨立 pool（不與 CASH／DAY_TRADE 混合）。Stage 2 起：`run_fifo` 重用 `_run_cash_group` Two-Pass 配對（本金不介入股數決策；`ALGORITHM_VERSION` 不變）。本金／交割投影見 §9.4.2／`margin_finance`。財務報表（§9.4.3）：Stage 3 起重用有效融資投影輸出 Detail／Annual／Stock；無效投影／Run 狀態不符仍拒絕，**不得**以 `--allow-partial` 繞過（取代暫時 `MARGIN_FINANCE_NOT_IMPLEMENTED`）。Stage 1 略過＋`MARGIN_EXCLUDED_FROM_FIFO` 史保留於 TDD_STATUS。

- **CASH（Two-Pass）**：按交易日處理。
  - **Pass 1（不變）**：每日先以**開盤前可用庫存**（含期初 lot 與先前日期買進剩餘）沖減當日全部 SELL，再將當日 BUY 入庫；Pass 1 **不**用當日 BUY 解套當日 SELL。即使來源有 `trade_time`／`trade_sequence`，亦不依真實成交時間穿插買賣。同側決定性會計穩定鍵 `_cash_day_sort_key`＝`(trade_time or "", trade_sequence or INF, source_order, trade_id)`：有 time／seq 時僅用於**同側**排序；`source_order`／CSV 列號**不得**宣稱＝真實成交時間。同日缺序**不再**標 `ORDER_AMBIGUITY`。Pass 1 配對之 `match_type=STANDARD_FIFO`。
  - **Pass 2（同日補沖銷）**：僅針對該日仍有 `unmatched_quantity` 的 CASH SELL，與**該日尚未消耗**的相容 CASH BUY lot，依既有 FIFO 穩定序補沖銷；`match_type=SAME_DAY_RECONCILED`。**禁止跨日**自動補沖銷；禁止造負庫存；不得自動改 DAY_TRADE。Pass 2 後仍不足 → 保留 `INSUFFICIENT_PRIOR_BUYS`。
  - 明確較早日期的 BUY 可配對較晚日期的 SELL；不得配對未來買進（跨日）。
- **DAY_TRADE**：僅同日配對。同日無序現沖**不得**標 `ORDER_AMBIGUITY` 而跳過；對每個交易日先將當日全部 DAY_TRADE BUY 建成 lot，再以 FIFO 將當日 DAY_TRADE SELL 配入（含檔內先賣後買）。lot **不跨日**、**不消耗 CASH**。配對之 `match_type=DAY_TRADE_FIFO`（僅稽核／trace；不改配對邏輯）。未配平剩餘進 `reconciliation_issues`。
- **Independent Day-Trade Annotation（Layer 3）**：以 trades＋allocations 唯讀產出稽核註記（audit／exceptions）；**不得**寫回 match 結果或改寫財務欄位。稅規則表版本 `tw_sec_tax_v3`：僅適用 `currency=TWD`、`trade_type=CASH`、`gross_amount>0`、商品分類 `INFERRED_TW_COMMON_STOCK`（四碼非 `00xx` 之**啟發式推論**，≠ 商品主檔已確認普通股；ETF／未知 → `INSUFFICIENT_EVIDENCE`）。期間須分開：`_TAX_RULES_VALID_THROUGH=2026-12-31` 為**程式保守核實期限**（非法令日落日；次日／未來未知 → `INSUFFICIENT_EVIDENCE`）；**一般稅**於核實期限內可比對；**減半稅**另須 `trade_date >= _HALF_RATE_EFFECTIVE_FROM=2017-04-28`。取整 `ROUND_HALF_UP`、容差 1 元為**輔助分析假設**（券商列印／取整差異），非完整官方法定取整引用。若同時落入半稅與全稅容差 → `AMBIGUOUS_TAX_EVIDENCE`（優先於 `HALF_RATE`；組含 AMBIGUOUS 不得標 `SUSPECTED_DAY_TRADE`）。同組賣出商品分類證據衝突 → 組級 `MIXED_INSTRUMENT_EVIDENCE`（不得任取第一筆），組級不得標 `SUSPECTED_DAY_TRADE`。`suspected_support_qty = min(buy_qty, half_rate_sell_qty)`（非整組 `sell_qty`）。audit 候選須含 `instrument_class`／`classification_basis`，並區分 `same_day_sell_trade_ids`／`half_rate_sell_trade_ids` 與逐筆 `sell_tax_evidences`。手續費不得驅動判定。Annotation 專用資料準備／分析／serialization 全包例外邊界；OFF 時不得執行；失敗僅寫 `status=FAILED`＋`ANNOTATION_FAILED` warnings，不中斷報表、不得將零值解讀為成功。Annotation ON／OFF 時財務欄位與 Excel A–W 須全等。本層**不**影響 Matching Engine。
- 買賣同股票但不同帳戶不得直接相互抵銷。
- `opening_lots` 必須由核准的真實成本與數量建立，並僅參與 **CASH** FIFO。
- **數量守恆（audit）**：供給＝`approved opening_lots.quantity + BUY qty`；`supply = sold_from_buys + sold_from_openings + unsold`；`sell_qty = allocated_sell + unmatched`；每筆 BUY／opening lot／SELL 不得超配；僅統計**當次 run** 的 allocations。未核准 lot 不計入供給。
- **`input_fingerprint`**：須納入影響配對結果之欄位，至少含 trades 的 `account_id`／`source_order`／time／seq／價量側別類型，以及 lots 的 `account_id`／`currency`；並標記 `algorithm_version` 與 `cash_same_day_policy`。同輸入重跑可重現業務鍵；舊 run 列不可覆寫。

### 6.2 Python 型別與偽程式碼

```python
@dataclass(frozen=True)
class Allocation:
    run_id: str
    buy_trade_id: str | None
    opening_lot_id: str | None
    sell_trade_id: str
    quantity: int
    order: int
    match_type: str  # STANDARD_FIFO | SAME_DAY_RECONCILED | DAY_TRADE_FIFO

@dataclass
class LotRemaining:
    buy_trade_id: str | None
    opening_lot_id: str | None
    available: int
    trade_date: date

# CASH Two-Pass：Pass1 開盤前庫存優先；Pass2 同日未用 BUY 補沖未配 SELL
fifo = deque(opening_lots)  # 依 (buy_date, lot_id)
for day in sorted(by_day):
    # Pass 1
    for sell in sorted(day_sells[day], key=cash_day_sort_key):
        sell_left = sell.quantity
        while sell_left > 0 and fifo and fifo[0].trade_date <= sell.trade_date:
            lot = fifo[0]
            matched = min(lot.available, sell_left)
            save_allocation(buy=lot, sell=sell, quantity=matched, match_type='STANDARD_FIFO')
            lot.available -= matched
            sell_left -= matched
            if lot.available == 0:
                fifo.popleft()
        if sell_left > 0:
            record_issue('INSUFFICIENT_PRIOR_BUYS', sell.id, sell_left)
    for buy in sorted(day_buys[day], key=cash_day_sort_key):
        fifo.append(LotRemaining(buy.id, None, buy.quantity, buy.trade_date))
    # Pass 2：僅同日剩餘 BUY lot 補沖當日未配 SELL；禁止跨日
    for sell_id, unmatched in pending_unmatched_sells(day):
        while unmatched > 0 and fifo and fifo[0].trade_date == day and fifo[0].buy_trade_id:
            lot = fifo[0]
            matched = min(lot.available, unmatched)
            save_allocation(buy=lot, sell=sell_id, quantity=matched, match_type='SAME_DAY_RECONCILED')
            lot.available -= matched
            unmatched -= matched
            if lot.available == 0:
                fifo.popleft()
        update_or_clear_issue(sell_id, unmatched)

# fifo 尚存股數即未售；跨日未配對賣出不可硬配到未來買進。
```

> 此為核心示意，正式實作須把 `opening_lots` 初始佇列、同日排序判定、交易驗證、run 原子性與取消重算納入。FIFO matcher 不應直接讀取或寫入 Excel／SQLite；由 service 負責輸入／存回。

### 6.3 配對不變條件

對每個買進 `b`：`sum(allocation.qty where buy=b) <= buy.quantity`。

對每個核准期初 lot `o`：`sum(allocation.qty where opening_lot=o) <= o.quantity`。

對每個賣出 `s`：`sum(allocation.qty where sell=s) <= sell.quantity`。

每筆 allocation：`qty > 0`，同帳戶、同股票、同幣別；買進日期不大於賣出日期（CASH Pass 1 僅開盤前庫存；Pass 2 允許同日 BUY→SELL 補沖，`match_type=SAME_DAY_RECONCILED`）。

核對指標：`buy_qty = sold_allocated_qty + unsold_qty`；`sell_qty = allocated_sell_qty + unmatched_sell_qty`。

重新執行相同演算法版與同一批有效交易，得到同樣順序／數量／配對 ID 映射（忽略 run UUID）。

### 6.4 期初庫存與未匹配

- V1 **不把 `股票對帳單.xlsx` 當成交易事實**。附件只是欄位模板。
- 如果需要已存在的股票庫存，使用者另行提供有成本、日期、帳戶、股票與數量的經核准期初 lot（CSV 或手動資料）。沒有成本不得產生假損益。
- `INSUFFICIENT_PRIOR_BUYS` 阻擋正式完成狀態。`report detail --allow-partial` 產 `DRAFT` 並附例外；主明細僅包含可信已配對／未售買進，未配對賣出獨立報告。

## 7. 費用不拆分規則與報表分段投影

### 7.1 不修改原始交易

- `trades.commission_txt`、`trades.tax_txt` 永遠記來源實際數字。
- `fifo_allocations` 僅記配對數量、買／賣連結，不攜帶被拆算的費用。
- 明細列由 `detail_projector` 在匯出時組裝，不能把拆段結果反寫為假交易。

### 7.2 第一片段費用落點

對**同一買進來源**所有報表片段按排序鍵（有明確出售日期先排配對片段、其餘未售尾數最後；同日再依已確認成交順序與 allocation sequence）排序：第 1 列帶入完整買進手續費／相關一次性費用；其餘列 `0`。

對**同一賣出來源**的所有配對片段按 FIFO allocation sequence 排序：第 1 列帶入完整賣出手續費、交易稅與利息（若適用）；其餘列 `0`。未配對賣出殘量不另複製一筆費用；費用落點仍以「第一個已配對片段」為準（若該賣出完全無配對，費用僅留在資料庫／例外／配套未配對明細的費用說明，不假稱主明細 A～W 已納入）。

如果一筆交易因阻擋性例外完全不能映射進主明細，費用應保留在資料庫與例外核對紀錄，不能假稱主報表費用已守恆。稽核需同時區分「來源全部費用」和「已納入主報表交易的費用」。

### 7.3 價金與成本計算

1. 買賣股數只按 `allocation.quantity` 拆（主明細已配對列）；單價、日期、代號及來源 ID 不變。原始 `trades` 的 `gross_amount`／`unit_price`／`quantity` **不得**因拆片段而被改寫。
2. 片段成交價金在 Python 用 `Decimal` 計算（**禁用 float**）。對每一筆來源交易（買／賣各自、依 `trade_id` 分組），將該交易的所有片段股數（買：已配對＋未售殘量；賣：**已配對＋未配對殘量**，殘量必須納入 `pieces`）依 **FIFO 配對／殘量順序**排列後，以下列演算法分配價金（**廢止**「按原始價金比例拆＋尾差預先歸最後片段／餘額法」）：
   - 對每個片段 `i`：`truncated_i = TRUNC(fragment_qty_i × original_unit_price)`（朝零截斷為整數 `Decimal`；**含最後片段**，不得對最後片段改用餘額法略過截斷）。
   - `calculated_total = Σ truncated_i`；`difference = original_gross_amount − calculated_total`。
   - 若 `difference == 0`：不調整。
   - 若 `|difference| ≤ 1`（容許差 `Decimal("1")`）：最後片段 `+= difference`，並於 audit／守恆表記錄調整額與原因；補差後必須 `Σ最終價金 == original_gross_amount`。
   - 若 `|difference| > 1`：**不**自動補差；保留截斷結果；發出 `AMOUNT_CONSERVATION_OUT_OF_TOLERANCE`（必填：`trade_id`、原始價金、截斷合計、`difference`、各片段 qty／truncated／最終價金）；該筆價金守恆失敗，`conservation_ok` 不得因該筆變為 true。
   - **第一／最後片段**定義依 FIFO 配對／殘量順序，**不得**被 Excel 顯示排序改寫。
   - **禁止** `gross × qty / total_qty` 比例分配；**禁止**最後片段用 `total − allocated` 取代先做 `TRUNC(qty×price)`。
   - **不得把原始手續費／稅費／利息依比例分攤**。
3. 公式（P／Q／R 以截斷並經容許內補差後的片段價金為基礎；整數 `Decimal` 路徑，禁用 float）：
   - `cost`／成本 = `buy_gross + buy_commission`（買費僅第一買進片段）
   - `income`／收入 = `sell_gross - sell_commission - sell_tax - sell_interest`（賣費／稅／息僅第一賣出費用片段）
   - `profit`／損益 = `income - cost`（僅已配對且有成本來源）
4. 利息三態：來源有值 → 採用；確認不適用 → `0`；應有卻缺漏 → 驗證異常（不得默默當 0）。明確字串 `"0"` 視為已知 0。
5. 注意：若某一買進的一次性買費放在尚未賣出的片段（特殊排序情況），單筆已實現損益與經濟學攤提成本不同；本版遵照**使用者指定不分攤費用**的報表呈現規則，另以 audit 說明。不得偷偷換成加權分攤。
6. 未賣出的片段：賣價、賣量、賣費、賣稅、利息、收入、已實現損益、獲利率皆為 `None`／Excel 空白；成本可保留買入片段價金與首次買費。
7. 未配對賣出殘量：**不**插入虛構買進承載於主明細 A～W；**不**計算完整已實現損益（成本／損益不得以 `0` 冒充）。殘量股數、價金與費用落點說明見配套明細與 exceptions／audit。
8. `實際報酬率`、`大盤連動性` 未知定義時保持空白；不得自行複製另一欄位結果。
9. A～W 欄名義／順序／型別不變（見 §8.1）；F／I 保留來源單價小數；G／J 為本列片段股數；P／Q／R 為依本節計算之金額。

## 8. Excel 明細輸出契約（最重要）

### 8.1 23 欄 schema 與型別

| 欄位 | 名稱 | 型別 | 值的來源 |
|---|---|---|---|
| A | 買入日期 | Excel 日期 | BUY trade 日期／Opening lot 日期 |
| B | 賣出日期 | Excel 日期或空 | SELL trade 日期 |
| C | 股票代號 | 字串（`@`） | `symbol`，保留前導零 |
| D | 商品名稱 | 字串或空 | `name` |
| E | 類別 | 字串 | `現股`（CASH）或 `現沖`（DAY_TRADE） |
| F | 買價 | 數值 | BUY unit price |
| G | 股數（買） | 正整數 | allocation quantity／open remaining |
| H | 手續費（買） | 數值 | 該來源買進費用僅第一列填入 |
| I | 賣價 | 數值或空 | SELL unit price |
| J | 股數（賣） | 正整數或空 | allocation quantity |
| K | 手續費（賣） | 數值或空 | 該來源賣費僅第一列填入 |
| L | 交易稅 | 數值或空 | 該來源賣稅僅第一列填入 |
| M | 利息 | 數值或空 | 賣出利息（若適用）落於第一賣出費用片段；見 §7.2–7.3 |
| N | 融資金額 | 數值或空 | V1 現股無則空白 |
| O | 融資年息 | 數值或空 | V1 現股無則空白 |
| P | 成本 | 數值 | 本列買入片段價金（§7.3 截斷±容許補差後）＋一次性買費 |
| Q | 收入 | 數值或空 | 本列賣出片段價金（§7.3 截斷±容許補差後）－一次性賣費／稅／利息 |
| R | 損益 | 數值或空 | Q − P（已售）；未配對不得以 0 冒充 |
| S | 獲利率 | 數值或空 | R / P（P > 0） |
| T | 實際報酬率 | 數值或空 | 未定義前空白 |
| U | 券商 | 字串 | broker.name |
| V | 大盤連動性 | 數值或空 | 未定義前空白 |
| W | 備註 | 字串或空 | 可顯示原始備註；部分配對賣出之第一片段須註記費用全額落點與殘量（非合計） |

- 標題列只放**一次**在 `A1:W1`；每個 `A2:Wn` 都是同一個 `DetailRow` schema。
- **禁止** `SUM(...)` 合計列、`總合` 文字列、跨欄標題列、空白分隔列、結尾說明列或嵌入 KPI。
- 無資料時只有表頭，不輸出 `查無資料` 作為資料列。
- 為保持相容，A～W 欄名的文字可沿用附件的原始顯示（有些帶空格），但程式內部使用固定 canonical key。
- **不要以舊工作表作為要寫入的目標範本**；由程式新建工作簿、設定相似版式與欄序，避免繼承既有第 143、144 列統計公式及表格資料。
- 交易 ID、配對 ID、FIFO 批次 ID 存在 `..._audit.json`／`..._detail_index.csv`（如有必要），不塞入 A～W 混淆原有欄位。

### 8.2 資料列產生方法

```python
@dataclass(frozen=True)
class DetailRow:
    buy_date: date
    sell_date: date | None
    symbol: str
    name: str | None
    trade_type_label: str
    buy_price: Decimal
    buy_qty: int
    buy_commission: Decimal
    sell_price: Decimal | None
    sell_qty: int | None
    sell_commission: Decimal | None
    sell_tax: Decimal | None
    interest: Decimal | None
    margin_amount: Decimal | None
    margin_annual_rate: Decimal | None
    cost: Decimal
    income: Decimal | None
    profit: Decimal | None
    profit_rate: Decimal | None
    actual_return_rate: Decimal | None
    broker: str
    market_correlation: Decimal | None
    note: str | None
```

- 每筆已配對 allocation 形成一列；每筆買進尚有餘額形成一列；完全未配對的賣出不形成偽造的已售列（不插入虛構買進）。
- 部分配對賣出：主明細已配對列之賣出價金僅反映片段股數；第一片段 W 備註應含「費用全額落點；尚有未配對殘量；本列損益非完整原始交易損益」。
- 決定性排序建議 `account, symbol, buy_date, buy_provenance_order, sell_date nulls_last, allocation.sequence_no`，可預覽／設定但不得改變 FIFO 結果。
- 輸出前先在記憶體驗證 `DetailRow` schema；失敗不能繼續寫 XLSX。

### 8.2.1 配套報表：FIFO 配對及未配對明細

另產時間戳檔（建議檔名含「FIFO配對及未配對明細」），與主明細 A～W **欄義分離**：

| 要求 | 說明 |
|---|---|
| 列語意 | 每一片段一列，明確標示 `MATCHED`／`UNSOLD_BUY`／`UNMATCHED_SELL` |
| 未配對列 | 保留股數、成交價金、手續費／稅／利息（依費用一次規則與落點說明）、來源 `sell_trade_id` |
| 禁止 | 未配對列不得填成本／已實現損益為 `0` 冒充已實現；不得把整筆原始價金重複記入已配對與未配對 |
| 守恆 | 對每筆來源賣出：已配對片段價金合計＋未配對殘量價金＝原始 `gross_amount` |

### 8.2.2 例外與 audit 金額守恆欄

`exceptions.csv`／`audit.json` 對 `INSUFFICIENT_PRIOR_BUYS`（及其他賣出殘量）應可追溯：`unmatched_quantity`、`unmatched_gross`、`matched_quantity`、`matched_gross`，以及費用落點說明（例如費用是否已落在主明細第一片段）。

### 8.3 格式與型別維護

- `openpyxl.Workbook()` 建立新的 Excel，不讀舊統計工作表作為輸出底稿。
- 文字欄：`C, D, E, U, W` 設文字型別／顯示格式，避免股票代號被當數字或公式。
- 日期欄 `A, B` 寫入 Python `date` 或 `datetime`，數字格式 `yyyy-mm-dd`。
- 股數欄 `G, J` 為整數數值；價格／金額／比例為數值；`Decimal` 在序列化到 Excel 前要按欄位精度確定性轉換，原始精確 Decimal 仍保留於資料庫與 audit。
- 未賣欄寫 `None`，絕對不寫 `"-"`、`"未賣出"`、`"N/A"` 這種文字進數值欄。
- 若來源文字以 `=`, `+`, `-`, `@` 等可能被 Excel 解讀為公式的符號起頭，強制當純文字處理；禁止任何來源輸入變成可執行 Excel 公式。
- 預設 A1:W1 篩選／凍結首列、簡單字型和合理欄寬；不需要原 Excel 的底部 summary。
- 檔名：`交易明細_2026-11-20_17-50-00.xlsx` 這類秒級時間戳（格式示意；實際執行時取系統本地時間）。若同秒重名附加 `_01` 等，不覆蓋。
- 完成前重開輸出的 `.xlsx` 驗證：工作表、欄序、資料列數、欄位型別、公式數量（V1 應為 0）、總計列數（必為 0）、保留前導零的股票代號。

### 8.4 計算欄預設採值，不依賴舊公式

- `P/Q/R/S` 用 Python 在報表投影時算好，寫數值以便不依賴 Excel 自動重算。
- 若日後追加 Excel 原生計算公式模式，需專門版本與測試，**不得複製舊版底部 SUM 或不安全的共享公式**。
- `R=Q−P`、`S=R/P` 的公式定義僅作業務意義解釋；V1 存進 Excel 的是經驗證的數值，不是公式字串。

## 9. 統計報表與明細分離

- V1 `report detail` 輸出主明細 `.xlsx`、`_audit.json`、`_exceptions.csv`，並依 §8.2.1 另產「FIFO 配對及未配對明細」與「價金費用守恆」配套檔（見 `report_service`）。
- P1 才加入 `report stats`，讀取 `trades / allocations` 並輸出另一個 Excel `交易統計_時間.xlsx`（尚未實作）。
- 統計維度：期間、帳戶、券商、股票代號與幣別。已實現損益、未實現持股數與費用應清楚定義；不能拿各個分段報表列的金額做隱含加總來代替正式的交易稽核。
- 不跨幣別無匯率加總；統計報表可以有合計列，**但明細報表嚴格沒有**。
- **FR-12 年度 FIFO 交易明細**（§9.1）屬 P0 明細系譜：依**已歸檔**配對做截止日投影後再依買入年過濾；**不是** P1 `report stats`，亦**不得**改寫 §8 明細無底部合計契約。
- **FR-13 個股全歷史交易報表**（§9.2）屬 P0 明細系譜：以**股票代號／名稱識別**為主軸整合全歷史；**不是** FR-12 年度簿冊，亦**不是** P1 `report stats`／獨立庫存報表。
- **FR-14 複委託交易管理**（§9.3）屬**獨立產品線**（獨立 DB、專屬八費／財務）；共用 FIFO 核心；**不是**台股 `trades` 擴充，亦**不是** P1 stats。

### 9.1 年度 FIFO 交易明細報表（FR-12；Contract Frozen；Stage 1 CLOSED WITH NOTES）

> **狀態（2026-12-02）**：業務契約 J-01～J-13／ANN-01～ANN-21 **Contract Frozen**。Stage 1＝**CLOSED WITH NOTES**（PR #24／`06ea676`；Candidate `ad3c681`）。Stage 2＝**CLOSED WITH NOTES**（Owner UAT PASS；Candidate `e58d994`；PR [#25](https://github.com/poyu88/trading_report/pull/25)／Merge `fd59c6e`；見 `TDD_STATUS` §1.51）。FR-12 母功能＝**CLOSED WITH NOTES**。完整歷史 all-accounts／Two-Pass＝**PENDING**（非阻擋）。正式 DB Incident **OPEN**；VP-TR-005 **PAUSED**／工程 **PENDING**。Closeout ≠ 完整歷史驗收通過或正式 DB 恢復安全。

產品責任分離：`match fifo` 負責寫入版本化配對；`report annual` 只做**查詢與投影匯出**。報表路徑**禁止**呼叫 `run_fifo`／`match_fifo_for_account`（含唯讀重算或失敗後自動重算）。

#### 9.1.1 截止日與歸屬

> **FR-17 增量（2026-12-15）**：共同報表截止日取代「各買入年年底限制賣出」。細節權威見 **§9.6**；本表為對齊後摘要。

| 規則 | 契約 |
|---|---|
| 截止日政策 | **共同固定 as-of**（同一次執行／多年度批次共用；非「回填最新結清進買入年」） |
| 預設 as_of | **今天**（執行日；含當日交易） |
| 允許 | 指定 ≤ today 之較早共同 `as_of`（**可**跨出單一 `report_year`） |
| 禁止 | 未來 `as_of`；未來 `report_year`；以各買入年 `YYYY-12-31` 作為賣出截止 |
| 年度歸屬 | 原始 BUY（或 opening lot）之買入日曆年；**不得**依 SELL／匯入／配對／檔案日 |

#### 9.1.2 有效 AllocationRun 與資料快照

對每一選定帳戶：

1. 只取該帳戶**最新** `AllocationRun`（`started_at_utc` 降序第一筆）；**禁止**回退較舊 run。
2. 於**同一讀取快照**內完成：載入 run、其 `FifoAllocation`、相關 `TradeRow`／`OpeningLotRow`（approved）、`ReconciliationIssueRow`，並以**同一批** trades／opening 重算 `input_fingerprint` 與 run 內存指紋比對。
3. 阻擋條件（拒絕匯出、說明原因、建議手動 `match fifo`，**不**自動執行）：run 缺失；fingerprint 不一致（過期）；`algorithm_version` 與現行 `ALGORITHM_VERSION` 不符；真正數量守恆／結構損壞（超配等）。
4. Blocking 適用性：不得把截止日**之後**才發生之問題無條件算成歷史年度缺陷。若既有資料無法可靠判定 issue 的歷史適用範圍 → **保守阻擋**並說明，不得冒充完整報表。
5. **完整模式**（預設）：存在**對該截止日視角適用**之 blocking issues → 拒絕正式匯出。**部分模式**（`report annual --allow-partial`）：語意對齊 `report detail --allow-partial`——仍驗證 run／指紋／版本／真正守恆；允許 `completed_with_issues` 等有效 run；主明細僅含已配對／未售買進；未配對賣出進「FIFO例外明細」；檔名標 `DRAFT`；摘要標資料不完整。不得以 force／ignore-errors 繞過缺失／過期／版本不符／真正守恆失敗／隔離閘門。既有 `report detail` DRAFT 契約**不變**。

#### 9.1.3 截止日投影步驟（不得替換）

1. 取得並驗證有效最新 run（§9.1.2）。
2. `alloc_asof`＝該 run 中 SELL.`trade_date` ≤ `as_of` 之 `FifoAllocation`。
3. 僅納 `buy_date`／BUY.`trade_date` ≤ `as_of` 之 opening／BUY，以與 `_compute_unsold` **相同語意**重建 `unsold_asof`（扣減僅計 `alloc_asof`）。
4. 呼叫既有 `project_detail_rows`／`report_finance`（費用落點與公式不變）。
5. **最後**保留 `buy_date.year == report_year` 之明細列。
6. 產生年度摘要工作表並寫入 XLSX。

**禁止**：先依買入年篩選原始交易再（或未）配對；**禁止**對全歷史已完成投影的 DetailRow 僅做年度過濾以取代步驟 2–4；**禁止**新增 LotRemaining／年度快照表或 Migration。

部分結清：截止日內已配對片段計算收入／損益／獲利率；未結清片段保留成本，賣出資訊／收入／損益／獲利率／實際報酬率依 §7.3／§8 **真正留白**。已結清 vs 未結清依**配對狀態**（截止日內是否存在對應 allocation 片段），**不得**僅以 `profit is None` 推斷。

#### 9.1.4 多帳戶、摘要、輸出與副作用

| 規則 | 契約 |
|---|---|
| 範圍 | Stage 1：單一帳戶、指定券商下帳戶、或全部帳戶；各帳戶**獨立**驗證 run 與投影；**不**跨戶配對 |
| 合併報表 | 允許單一 XLSX；帳戶追溯放在**年度摘要**工作表及／或檔案層中繼資訊；**不**新增 A～W 第 24 欄、不改 canonical 欄義 |
| 明細 sheet | 沿用 §8.1／`DETAIL_FIELDS` 23 欄；**無**底部合計列（REP-02） |
| 摘要 sheet | 同一活頁簿獨立工作表；重用既有成本／收入／費用落點；區分買入總成本、已結清成本、未結清成本、已結清收入、已實現損益、已結清整體獲利率、費用；**按幣別分別**合計，禁止無匯率跨幣別直加；未結清成本**不得**計為虧損 |
| 配套檔 | 同一 XLSX 含年度明細、年度摘要、FIFO例外明細；不強制另附 detail 全套 trace／audit／conservation；輸出須能辨識配對 `run_id`、演算法版本、`as_of`、報表年與完整性／DRAFT 結論 |
| DB 寫入 | **完全零寫入**：不寫 trades、allocations、allocation_runs、reconciliation_issues、`ReportRun` |
| Schema | 不改 DB Schema；不 Migration |

### 9.2 個股全歷史交易報表（FR-13；Stage 1～5 契約）

> **狀態（2026-12-05）**：Stage 1／2／3／4／5 Candidate **LOCKED**＠`e27e421`／`d73f932`／`89d193a`／`86c7cb1`／`6f12fb9`。Stage 6＝**CLOSED WITH NOTES**。FR-13＝**CLOSED WITH NOTES**（Final Acceptance **ACCEPT**；Accepted Candidate＠`ada6891`；PR #27 Merge `ea16138`；見 TDD_STATUS §1.72～1.73）。K 線 Future **DEFERRED**。正式 DB Incident **OPEN**；VP-TR-005 **PAUSED**／**PENDING**。Formal DB Migration **NOT AUTHORIZED**。

產品責任分離：匯入與 `match fifo` 寫入版本化配對；FR-13 Stage 1 **只做唯讀關聯查詢**；Stage 3 **只做唯讀財務投影**（重用 FR-12 驗證／投影／`report_finance`）。查詢與報表路徑**禁止**呼叫 `run_fifo`／`match_fifo_for_account`；**禁止**任何交易 DB 寫入。

#### 9.2.1 Stage 1 查詢契約

| 規則 | 契約 |
|---|---|
| 主軸 | 以 `trades.symbol`（字串）為股票識別；預設涵蓋**全部歷史年度**；與 FR-12「買入年分類」不同 |
| 代號查詢 | 精確字串比對；保留前導零（如 `0050`、`006208`）；不得 `int` 化 |
| 名稱查詢 | 以既有 `trades.name` 做不區分大小寫之包含比對；多個代號命中須標 **ambiguous**；不得把名稱當主鍵 |
| 範圍 | 跨券商／跨帳戶**顯示整合**；仍以帳戶追溯欄位區分；**不**跨帳戶重新 FIFO |
| 資料粒度 | **分離集合**：原始交易列、FIFO 配對連結列、相關 reconciliation issues、所用 `AllocationRun` 追溯；禁止單一扁平 JOIN 造成交易／費用／股數重複累加 |
| FIFO 連結 | 以各帳戶**最新** `AllocationRun` 之 `FifoAllocation`，依 `buy_trade_id`／`sell_trade_id`／同代號 `opening_lot_id` 關聯；不重算 FIFO |
| Run 追溯 | 回傳所用 run 之 `run_id`／`account_id`／`algorithm_version`／`input_fingerprint`／`status`；**不**於 Stage 1 驗證 fingerprint／版本／完整性；**不得**將查詢結果冒充已通過 FR-12 等級驗證之正式財務報表 |
| 無 FIFO 連結 | 欄位 `trades_without_fifo_link_ids`：**中性**標示「未出現在任何回傳 FIFO 連結」之原始交易 ID。**不等於**未結清；部分結清 BUY 可有連結仍有剩餘；無連結 SELL 可能為缺歷史買進等例外，**不是**一般未結清多頭。剩餘股數／成本／部分結清屬 Stage 3 |
| 缺漏／例外 | 回傳與選定代號相關且具 `trade_id` 之 issues；無 `trade_id` 之帳戶級 issue Stage 1 略過（避免跨股噪音；後續 Stage 另定） |
| 排序 | 交易：`symbol, trade_date, trade_sequence nulls_last, trade_id`；配對：`symbol, account_id, sequence_no, allocation_id` |
| 空結果 | 無符合代號／名稱時回傳空集合，不造假列 |
| Schema | Stage 1：**不**新增主檔。Stage 2：見 §9.2.4（`stock_master`；Formal Migration 另授權） |
| 財務 | Stage 1／2 **不**重算損益／費用落點；僅暴露既有交易與配對識別欄位供後續 Stage 重用 `report_finance` |

#### 9.2.2 股票主檔現況

- Stage 1 結論：當時**無**獨立股票主檔；代號／名稱分散於 `trades`。
- Stage 2：建立 `stock_master`（§9.2.4）；`stock_id`＝`trades.symbol`；歷史 `trades.name` **永不覆寫**；產業無可靠來源則留白，不得虛構。
- Owner（2026-12-02／03）核准並授權實作：以 **`stock_id`（TEXT＝既有 `symbol`）為自然主鍵**；**拒絕** `security_id`／UUID／無必要代理主鍵。

#### 9.2.3 後續 Stage（摘要）

Stage 3 報表核心（§9.2.5；Candidate LOCKED）→ Stage 4 Excel（§9.2.6；Candidate LOCKED＠`86c7cb1`）→ Stage 5 CLI（§9.2.7；Candidate LOCKED＠`6f12fb9`）→ Stage 6（CLOSED WITH NOTES；最終 Candidate＠`ada6891`；UI Delta `dc6b66a`）→ **Final Acceptance ACCEPT／Merge `ea16138`**（§1.72～1.73）。Future：K 線關聯、逐日損益、標記與視覺化＝**DEFERRED**。

#### 9.2.4 Stage 2 股票主檔契約（Owner APPROVED；實作授權 2026-12-03）

| 項目 | 方案 |
|---|---|
| 表名 | `stock_master`（對齊既有 snake_case） |
| 自然主鍵 | `stock_id TEXT NOT NULL PRIMARY KEY`＝既有 `trades.symbol` 字串；保留前導零；**禁止** int 化；空白禁止（`ck_stock_master_id_nonempty`） |
| 核心欄 | `stock_name TEXT`（目前顯示名；可空）、`industry TEXT`（可空） |
| 不採用 | `security_id`、UUID、流水代理鍵、市場／商品複合主鍵、實體 FK、逐股交易表 |
| 關聯 | 邏輯關聯 `trades.symbol = stock_master.stock_id`；**不建實體 FK**。報表／查詢用 OUTER／LEFT 語意，主檔缺漏不得吞交易 |
| 名稱規則 | `trades.name` 永不覆寫；主檔 `stock_name`＝顯示名。初始：同 `stock_id` 取**最晚** `trade_date` 之非空白 name；同日多券商／多名 → 取字典序最小非空白（確定性，**不**宣稱官方最新名）。空白／缺漏 → `stock_name` 留空 |
| 名稱搜尋 | 主檔顯示名 ∪ 歷史 `trades.name`（重用 `resolve_symbols_by_name`）；同名多代號維持 ambiguous；同代號多名依 `stock_id` 整合。可命中「僅主檔、無交易」之 `stock_id`（識別用途，**≠**交易歷史）；具交易歷史清單以 `list_distinct_symbols`／`query_stock_history` 為準 |
| 初始／更新 | 獨立 `sync_stock_master_from_trades` Upsert；空白來源不清除既有有效名稱；既有有效 industry 不被同步清空；**不**在報表查詢時寫主檔；**不**重構券商匯入為主檔同步 |
| 查詢擴充 | `StockHistoryQueryResult.stock_profiles`（可空）；零寫入／不觸發 FIFO |
| Migration | Alembic revision `c3d4e5f6a7b8`＋Disposable DB 驗證；**Formal DB Migration＝NOT AUTHORIZED／NOT RUN** |
| Future K 線 | 概念鍵 `(stock_id, trade_date)`；本輪不建表 |

**唯一性確認範圍／限制**：合成／契約測與既有券商匯入均以 TEXT `symbol` 跨帳戶共用同一代號字串；產品範圍為台股現股／現沖／ETF 啟發式，**無**期貨／跨市場衝突之具體案例登錄。**不得**宣稱正式歷史 DB 已驗證無衝突（Incident OPEN，禁止存取）。若日後出現實際衝突，提交案例與最小方案供 Owner 決策，不得自行擴大識別架構。

#### 9.2.5 Stage 3 個股財務報表核心（Owner 授權實作 2026-12-03）

| 規則 | 契約 |
|---|---|
| 主軸 | 以 `stock_id`／`trades.symbol` 為中心之**全歷史**財務投影；**不**依買入年先篩；與 FR-12 年度簿冊分離 |
| 範圍 | 單股、多股、或全部「有交易紀錄」之代號；跨年度／跨券商／跨帳戶**顯示整合**；各帳戶**獨立**驗證最新 run 與投影；**不**跨帳戶重新 FIFO |
| 截止日 | 預設 `as_of=today`；允許 ≤ today 之較早截止日；**禁止**未來日。全歷史＝投影至 `as_of` 之全部買入年列（無 year filter） |
| Run 驗證 | **重用 FR-12** `load_valid_allocation_snapshot`：最新 run、`algorithm_version`、`input_fingerprint`、數量守恆、適用 blocking；**不**回退舊 run；**不**自動 `match fifo` |
| 投影 | 帳戶級：as-of 過濾 allocation → `_compute_unsold` → `project_detail_rows`／`report_finance`；再依請求代號過濾。已結清＝有賣出配對片段；未結清＝剩餘買進／opening；損益欄：已結清顯示已實現損益；未結清**真正留白**（保留股數／成本） |
| 顯示名稱 | 回退：主檔有效 `stock_name` → Stage 2 `derive_display_name_from_trades` → `stock_id`。保留列上原始交易名稱與 trade／allocation／run／opening lot 識別 |
| 摘要 | 個股摘要（依 `stock_id`＋幣別）＋依幣別分組財務摘要；**禁止**無匯率跨幣別直加；未結清成本不得計為虧損 |
| Allow Partial | 對齊 FR-12／`report detail`：完整模式擋適用 blocking；`--allow-partial` 語意產 DRAFT 結果＋例外明細（未配對賣出不虛構買入成本／損益）；缺失／過期／版本不符／真正守恆失敗即使 partial 仍拒 |
| 副作用 | **完全零 DB 寫入**；不寫主檔；不呼叫 FIFO；不另建平行財務引擎；**本 Stage 不** Excel／CLI |
| 主檔缺漏 | LEFT 語意；不得吞交易；僅主檔無交易之代號 → 空明細（不造假） |

#### 9.2.6 Stage 4 個股 Excel 匯出（Owner 授權實作 2026-12-04）

| 規則 | 契約 |
|---|---|
| 責任 | **僅呈現** Stage 3 `build_stock_report` 與 Stage 1 `query_stock_history` 結果；**禁止**重跑 FIFO、重算財務、比例分攤、改 A～W／費用落點公式 |
| 範圍 | 單股／多股／全部有交易代號；與 Stage 3 相同 run 驗證／Allow Partial 語意 |
| 布局 `per_stock`（預設） | **每股一本** XLSX；工作表：`個股摘要`、`原始交易`、`已結清明細`、`未結清明細`、`FIFO例外明細` |
| 布局 `merged` | **合併一本**；工作表：`彙總摘要`、每股票一張代號 Sheet（該股 A～W 明細＝已結清∪未結清）、`原始交易`、`FIFO例外明細` |
| 明細欄 | 已結清／未結清／合併明細重用 `write_detail_row_cells`／`DETAIL_FIELDS`（A～W）；未結清賣出／損益／報酬率為 Excel **真正空白**（非 0／字串）；代號欄文字格式保留前導零；商品名稱欄用 Stage 3 `display_name` |
| 摘要 | 重用 Stage 3 個股／幣別摘要數值；含 meta（as_of、完整性／DRAFT、run 追溯）；帳戶追溯列於摘要（不新增 A～W 第 24 欄） |
| 原始交易 | Stage 1 分離集合欄位（含券商／帳戶／原始名稱）；**不**因 FIFO 展開而重複 |
| 檔名／Sheet | 合法化非法字元；Sheet 名 ≤31 且不重複；檔名 `unique_output_path` 防覆寫；DRAFT 時檔名含 `DRAFT` |
| 副作用 | 完全零 DB 寫入；不寫主檔；不呼叫 FIFO；**本 Stage 不** CLI |

#### 9.2.7 Stage 5 個股 CLI／選單（Owner 授權實作 2026-12-04）

| 規則 | 契約 |
|---|---|
| 責任 | **僅編排**選股、參數與呼叫 Stage 4 `export_stock_report_xlsx`；**禁止**重跑 FIFO、重算財務、改已接受 Excel 布局、另建平行匯出引擎 |
| CLI | `report stock`：擇一 `--symbol`（可重複多代號）、`--name`、`--all-symbols`；`--layout per_stock|merged`（預設 `per_stock`）；`--allow-partial`；`--as-of`；`--output-dir` |
| 名稱 | 重用 `resolve_symbols_by_name`；無命中→明確錯誤／查無資料；多代號歧義→CLI 非互動拒絕並列出命中代號（請改用 `--symbol`）；選單可列示命中供選擇或取消 |
| 代號 | 字串保留前導零（如 `0050`）；歷史名稱可經 `--name`／選單名稱模式命中 |
| 全部 | `--all-symbols`／選單「全部有交易紀錄股票」→ `symbols=None` 交給 Stage 4（僅有交易代號；主檔-only 不造假） |
| 模式 | 完整模式：適用 blocking 仍擋；Allow Partial：DRAFT 檔名／例外呈現語意對齊 Stage 3／4；須清楚顯示結果路徑與 DRAFT／例外狀態 |
| 選單 | 於既有 `workflow menu` **新增選項 10**（保留既有 0～9）；互動：選股→布局→完整／Allow Partial→輸出目錄→嚴格 y/Y／n/N 確認；支援取消；錯誤輸入提示；**不得**暗中切換 Allow Partial 或執行 FIFO |
| 安全閘 | 重用 `assert_isolated_db_path`；正式 DB 路徑拒絕；匯出路徑 rollback（零交易 DB 寫入） |
| 非範圍 | 不改 Stage 1～4 Candidate；不改 FR-12 annual／detail／既有選單 1～9；Formal Migration **未授權**（Stage 6／Owner UAT 嗣後見 §9.2 狀態／TDD_STATUS §1.71；Final Acceptance 仍待授權） |

### 9.3 複委託交易管理（FR-14；Stage 1 Product Contract LOCKED）

> **狀態（2026-12-08）**：FR-14 母功能＝**CLOSED WITH NOTES**（Accepted **`6e41b15`**；PR [#28](https://github.com/poyu88/trading_report/pull/28) Merge **`c844a13`**；master CI **`47964396375` SUCCESS**；TDD_STATUS §1.102）。Stage 1＝**LOCKED**（§1.74）。Stage 2～6＝**CLOSED WITH NOTES**（Accepted **`763f8c6`**／**`55a15bc`**／**`bb79782`**／**`3298041`**／**`6e41b15`**；Failed／原 Stage 6 **`d5c036d`**／**`692e876`** 史保留）。FR-14 結案時正式 Migration／正式 CB DB 啟用 **仍未**授權。其後 Owner 以 Production Readiness CB Extension 授權：正式空庫 `data/complex_brokerage.db` 僅在明示 `--production` 時允許寫入；開發模式仍拒絕該路徑。台股 DB Incident **CLOSED WITH NOTES**（Owner 裁示；見 `INCIDENT_20261129…`；VP-TR-008＝PASS）。**禁止**修改台股 §6～§8／§9.1／§9.2 財務、整數 TRUNC、fingerprint 或 FIFO 演算法契約。

產品線與台股（FR-01～FR-13）**隔離**：獨立產品 DB（提案路徑 `data/complex_brokerage.db`；UAT 依 Workflow §2.8：`data/uat/complex_brokerage/`、`output/uat_complex_brokerage/`）。**共用** `run_fifo`／CASH Two-Pass／`input_fingerprint` 實作；海外一律 `trade_type=CASH`；**不**另建海外 FIFO；**不**套用 `tw_sec_tax_v3`／DAY_TRADE 池。

#### 9.3.1 已鎖定原則（摘要）

| 主題 | 契約 |
|---|---|
| 符號 | 來源「市場」全文（含 `.US`／`.SEHK`、前導零）；name 可 null |
| 八費 | 手續費／交易稅／印花稅／交所稅／匯費／管理費／服務費／交易徵費 **獨立 TEXT 保存**；`fee_total` 僅衍生；**禁止**冒充台股 `interest` |
| 財務 | `buy_cost = gross + fee_total`；`sell_income = gross − fee_total`；`pnl = income − cost`（幣別內；無 FX） |
| 費用歸屬 | 集中歸屬第一片段完整 `fee_total`；**禁止**比例分攤；八費**不**參與價金尾差分攤 |
| 單片段價金 | 直接採用來源 `gross`；不走系統拆分捨入 |
| 純費稅變更 | 投影讀當前八費；**不**因純費稅變更要求重跑 FIFO；**不**影響台股 fingerprint |
| `source_order` | 同日穩定排序鍵；**不代表**實際成交時間 |
| Sample 捨入觀察 | 永豐樣本 36 筆：`ROUND_HALF_UP(量×均價, 0.01)`＝來源價金 **36／36**；TRUNC **32／36**。樣本**無**恰好 0.005 案例 → **無法**證實券商半分子規則；此為 **Sample 觀察**，**不得**逕升為所有來源之強制等式；產品多片段政策見 §9.3.2；來源驗證見 §9.3.3 |

#### 9.3.2 多片段捨入與尾差（LOCKED）

對同一原始交易之**完整分配集合**（已配 ∪ 未結清 ∪ 未配對殘量；`N`＝片段數），全程 **`Decimal`**（禁止 float 計算／比較）：

```text
exact_i   = qty_i × unit_price
rounded_i = exact_i.quantize(0.01, rounding=ROUND_HALF_UP)
e_i       = exact_i − rounded_i
E         = Σ e_i
C         = source_gross − Σ rounded_i    # 實際校正額（與 E、來源差分離）
```

| 門檻 | 條件 | 說明 |
|---|---|---|
| **H1** | 每一片段 `abs(e_i) ≤ 0.005` | `abs(e_i) = 0.005` 為合法捨入邊界 |
| **H2** | `abs(E) ≤ N × 0.005` | 此為**理論累積上限**。驗收時**必須逐片段核對實際 `e_i`（含符號與是否達 0.005）**並驗證加總為 `E`；**禁止**只檢查 `|E|` 未超過上限就推定資料正確 |

固定警示 `W = 0.05`。**僅當** `abs(E) > 0.05` 時啟動階梯式管理上限：

```text
L(N) = N × 0.005                         , N ≤ 10
L(N) = 0.05 + 0.005 × ceil((N − 10) / 2)  , N > 10
```

（N>10：每兩筆片段共用 0.005 新增額度。）`L(N)` 為風險控制上限，**非**數學必然上限（數學必然上限仍為 `N×0.005`）。

**三者分離（強制）**：來源差 `source_gross − (整筆 qty×unit_price)`、系統淨尾差 `E`、實際校正 `C`（可選持久化 `rounding_delta`）**不得**混為同一數值。禁止跨交易／商品／帳戶／幣別／報表執行次數累積或抵銷尾差。不採用尾差遞延或非必要分攤演算法。合理 `C` 由**最後片段**承接，使 `Σ final_i = source_gross`（差額須為 0）。**不得**反向修改原始交易。

#### 9.3.3 四態放行與匯出（LOCKED）

| 判定 | 條件 | 處置 |
|---|---|---|
| PASS | H1／H2 與來源驗證通過；`abs(E) ≤ 0.05` | 可正常匯出 |
| PASS WITH WARNING | `0.05 < abs(E) ≤ L(N)` 且可由實際 `e_i` 解釋 | 可匯出＋CLI／audit 短警示；**不**標 DRAFT |
| **REVIEW REQUIRED** | `L(N) < abs(E) ≤ N×0.005`；**或**無法確認來源均價精度／捨入方式 | 須進一步人工／流程確認。**確認完成前不得正常匯出**；**不得**以 `--allow-partial`／Allow Partial／強制補差／人工強制放行繞過；**不得**靜默套用最後片段 `C` |
| BLOCKING | 違反 H1／H2、來源差異超過適用 `L_S`、數量不守恆、校正後不合理負價金等 | 阻擋；**不得** Allow Partial 繞過；**不得**靜默套用 `C` |

**來源驗證政策（Owner 2026-12-07 方案 B；產品政策，不冒稱券商已證實細則）**：

```text
S   = source_gross − quantity × unit_price
L_S = quantity × 10^(-p) / 2 + 0.005
```

1. **S 與 E 分別驗證**（見 §9.3.2 三者分離）；恒等式 `C = S + E` 必須成立。
2. 若 `source_gross == ROUND_HALF_UP(quantity × unit_price, 0.01)` → 來源金額一致性**通過**（Sample 觀察可走此捷徑；**非**強制所有來源必須如此）。
3. 若已確認該來源採**最接近值捨入**、均價精度為整數 `p`、價金精度 `0.01`：當存在來源差時，若 `abs(S) ≤ L_S` → 來源驗證通過；若 `abs(S) > L_S` → **BLOCKING**。
4. 若**無法確認**來源精度 `p` 或捨入方式 → **不**猜測精度、**不**補差 → **REVIEW REQUIRED**。
5. `p`／捨入確認須來自已鎖定 Profile／來源政策；現行 `sinopac_complex_brokerage_xlsx_v1` **尚未**登錄 `p`（僅有 `gross_tolerance`）；未登錄前不得由均價字串推斷 `p`。
6. 單片段仍**直接採用**來源 `gross` 作為最終價金；來源驗證失敗時仍標 REVIEW／BLOCKING，**不得**覆寫原始價金。

**最後片段尾差政策（Owner 2026-12-07 確認；解除 Stage 1 待決）**：

1. 經來源驗證、數學門檻（H1／H2）及管理門檻（`W`／`L(N)`）確認**合理**之尾差，由**最後片段**承接 `C`，使 `Σ final_i = source_gross`（僅 PASS／PASS WITH WARNING）。
2. 接受因此造成之**局部**成本／收入／損益／利潤率差異；以**整體**財務正確性與完全守恆為準。
3. **不**另設最後片段校正金額或相對變動百分比限制；最後片段局部差異**本身不構成** REVIEW REQUIRED 或 BLOCKING。
4. 校正後不得產生不合理負價金；真正來源異常、無法解釋尾差、守恆失敗仍須 BLOCKING。
5. REVIEW REQUIRED 沿用上表；**不**新增人工強制放行；**禁止** Allow Partial 繞過；REVIEW／BLOCKING **禁止**靜默套用 `C`。
6. **不**引入尾差遞延、比例分攤或其他補償演算法。

尾差為系統內部衍生資訊，**不**顯示於一般 Excel；不新建尾差表；最多可選一個帶正負號、完整精度之 `rounding_delta`（對應配對／投影／as-of，非不可變原始屬性）。`e_i`／`E`／`N`／`L(N)` 驗證時推導。

#### 9.3.4 合成驗收骨架（公開 CI；非私人樣本）

| ID | 預期（契約） |
|---|---|
| CB-FRAG-01 | 單片段＝來源價金；不計拆分 `E` |
| CB-FRAG-02／03 | 多片段正／負尾差；H1／H2；最後片段承接 `C`；`Σ final=gross` |
| CB-FRAG-04 | `abs(e_i)=0.005` 合法 |
| CB-FRAG-05 | 正負抵銷使 `abs(E)` 小 → PASS（不假設必然抵銷） |
| CB-FRAG-06 | 同股數近零尾差 |
| CB-FRAG-07 | 不同股數、同方向近極值；逐片段可解釋 |
| **CB-FRAG-08** | **低片段數 N** 卻出現**無法由 HALF_UP／來源政策解釋**的偏大 `|E|`／`|C|`／`|S|`（`abs(S)>L_S`→BLOCKING；精度未確認→REVIEW），或違反 H1 → **BLOCKING**／**REVIEW**；**禁止**靜默補差或改寫來源 `gross` |
| CB-FRAG-09～13 | `W`／`L(N)` 階梯（含 N=10／11／12／13／14）、WARNING／REVIEW／理論上限突破 |
| CB-FRAG-14 | 來源差、`E`、`C` 三值分離斷言 |
| CB-FRAG-15／16 | 未結清／as-of／跨年；重複投影一致、不累積前次報表尾差 |
| CB-FRAG-17 | 最後片段承接合理 `C` 後：局部損益率差異**不**因相對％誤判；僅不合理負價金／無法解釋／守恆失敗 → BLOCKING（§9.3.3 Owner 裁示） |
| **CB-FRAG-18** | **分兩類、不得混測**：（A）**正數金額**上 HALF_UP 實際產生之半分尾差（例如 `exact` 使 `e_i = +0.005` 或因進位得 `e_i = −0.005` 的真實乘積案例）；（B）**純門檻函式**對邊界值 `±0.005`、`±0.05`、`L(N)` 的比較／分類測試（不依賴具体成交均價）。兩者皆須 `Decimal`，禁用 float |
| CB-FEE-01～08 | 八費、成本／收入、集中歸屬、幣別、Two-Pass／`source_order`、純費稅不重跑 FIFO |
| CB-NET-01／02 | 淨收付恒等式 |

#### 9.3.5 Stage Roadmap 與禁止事項

| Stage | 狀態 |
|---|---|
| 1 Product Contract | **LOCKED**（本節） |
| 2 Ingest | **CLOSED WITH NOTES**（Accepted **`763f8c6`**；Failed `403f787`／`decfa66` 史保留；§1.83） |
| 3 FIFO adapter | **CLOSED WITH NOTES**（Accepted **`55a15bc`**；§9.3.7；TDD_STATUS §1.86） |
| 4 Finance projection | **CLOSED WITH NOTES**（Accepted **`bb79782`**；§9.3.8；CR-B01 **CLOSED**；§1.93；Failed `692e876` 史保留） |
| 5 Excel 報表 | **CLOSED WITH NOTES**（Accepted **`3298041`**；§9.3.9；TDD_STATUS §1.96） |
| 6 CLI／Product Integration | **CLOSED WITH NOTES**（Accepted **`6e41b15`**；原 **`d5c036d`** 史保留；§9.3.10；TDD_STATUS §1.101） |
| 母功能 | **CLOSED WITH NOTES**（Merge **`c844a13`**／PR #28；§1.102；正式 Migration 另案） |
| 6+ 正式 Migration／交付 | 待另案 |

#### 9.3.6 Stage 2 Ingest 契約（CLOSED WITH NOTES）

| 項目 | 契約 |
|---|---|
| Profile | `sinopac_complex_brokerage_xlsx_v1`（19 欄） |
| Schema | 獨立 `CbBase`：`brokers`／`accounts`／`import_batches`／`raw_rows`／`cb_trades`（八費＋交割欄） |
| Migration | `alembic_cb` 自 revision `c1b2d3e4f5a6` 起；`upgrade head` 最新為 `d2e3f4a5b6c7`。拒絕檔名 `trading.db`；開發模式拒絕正式 `complex_brokerage.db` 並維持 disposable／UAT；正式 `--production` 僅允許該正式路徑。合法隔離＝路徑分段精確 `uat` 或檔名 `uat_*.db`（**禁止**裸 `uat` 子字串） |
| 產品識別 | Migration／DDL／匯入／歸檔**前**識別 empty／cb／tw／mixed／unknown；拒絕台股、混合、未知；空庫僅允許授權之複委託隔離初始化 |
| 入口閘 | `upgrade_cb_db`／`create_cb_engine`／`apply_cb_import` Session bind／`alembic_cb/env.py` 共用 `db_guard`（不平行另建） |
| Migration URL | 明確指定目標優先，**不得**被 `COMPLEX_BROKERAGE_DB_PATH` 覆寫；與 env 解析目標不一致 → 任何連線／DDL／檔案建立前拒絕；最終 URL＝已驗證目標；裸 Alembic 仍走同一閘 |
| 匯入 API | `preview_cb_import`／`apply_cb_import`（本 Stage **無**完整 CLI） |
| 淨收付 | 買 `-(gross+fee_total)`；賣 `gross-fee_total`；不符 → `NET_SETTLEMENT_MISMATCH` |
| 非範圍 | FIFO adapter、尾差／片段、Excel 報表、完整 CLI、台股契約變更 |

路徑與私人測資**僅**引用 Workflow §2.2.1／§2.8 與既有 Private Fixture Gate；不另訂重複規範。

#### 9.3.7 Stage 3 FIFO Adapter 契約（CLOSED WITH NOTES；Accepted＠`55a15bc`）

| 項目 | 契約 |
|---|---|
| 核心重用 | **直接**呼叫 `run_fifo`／`MatchInputTrade`／`input_fingerprint`／CASH Two-Pass；**不**另建海外 FIFO；不改 `ALGORITHM_VERSION` |
| 轉接 | `CbTradeRow`→`MatchInputTrade`（`trade_type=CASH`；完整 `symbol`；`source_order` 僅穩定鍵） |
| 持久化 | CB DB：`allocation_runs`／`fifo_allocations`／`reconciliation_issues`（Alembic `d2e3f4a5b6c7`）；舊 run 不覆寫 |
| 有效性 | 現行版本＋fingerprint；八費純變更**不**使 fingerprint 失效；配對輸入變更則失效 |
| 隔離 | 帳戶／商品代號／幣別分組；重用 Stage 2 `db_guard`（Session bind／產品識別） |
| Opening Lots | 本 Stage **不**新增 CB `opening_lots` 表；`run_fifo` 以空 lots 呼叫（仍支援引擎能力）。核准期初 lot 產品化＝**後續 Stage／另案**（非本輪必要） |
| 非範圍 | 八費財務投影、價金拆分、HALF_UP 尾差、Excel、完整 CLI、CB opening lots 產品表、台股契約變更、正式 Migration |

#### 9.3.8 Stage 4 Finance Projection 契約（CLOSED WITH NOTES；Accepted＠`bb79782`；CR-B01 CLOSED）

| 項目 | 契約 |
|---|---|
| 財務公式 | `buy_cost = gross + fee_total`；`sell_income = gross − fee_total`；`pnl = income − cost`（幣別內；無 FX） |
| 八費 | 獨立 TEXT；完整納入計算；**第一片段**集中歸屬完整 `fee_total`；不比例分攤；不參與價金尾差 |
| 價金拆分 | 單片段＝來源 `gross`；多片段 `ROUND_HALF_UP(qty×price, 0.01)`＋H1／H2／`W`／`L(N)`／四態；`C` 僅於 PASS／WARNING 由最後片段承接（§9.3.2～9.3.3） |
| 來源驗證 | 方案 B：`L_S`；HALF_UP 一致可通過；未確認 `p`→REVIEW；**不**將 Sample 觀察升強制等式 |
| 三者分離 | 來源差、`E`、`C`（可選 `rounding_delta`）不得混用；`C＝S＋E` |
| 投影 | 已結清／未結清／未配對殘量；as-of／跨年；重複投影一致；**唯讀**（不寫 DB、不重跑 FIFO） |
| 純費稅 | 讀當前八費；**不**要求重跑 FIFO |
| 重用 | Stage 3 Allocation／Validity；`Decimal` only |
| 匯出閘（Stage 5 必須） | REVIEW／BLOCKING **確認完成前不得正常匯出**；**禁止** `--allow-partial`／Allow Partial／強制補差繞過（§9.3.3）；本 Stage 投影傳遞 `overall_verdict`／notes；正式匯出閘見 §9.3.9 |
| 非範圍 | 正式 Excel Writer、完整 CLI、Stage 5 匯出實作、台股財務契約變更、正式 Migration |

#### 9.3.9 Stage 5 Excel 報表契約（CLOSED WITH NOTES；Accepted＠`3298041`）

| 項目 | 契約 |
|---|---|
| 模式 | **年度交易報表**（對齊 FR-12 簿冊語意）＋**個股全歷史報表**（對齊 FR-13 `per_stock`／可選合併） |
| 資料 | **直接**使用 Stage 4 `project_cb_finance_for_account`；Writer／匯出層**禁止**重算 FIFO、成本、收入、損益、尾差或改寫原始交易 |
| 欄位 | CB 原生明細（非台股 A～W 覆寫）：完整商品代號、帳戶、幣別、八費獨立欄、成本／收入／損益；**不**輸出 `rounding_delta` |
| 彙總 | 依**幣別**分別；**禁止**無匯率跨幣別加總；**禁止** FX |
| 匯出安全閘 | `overall_verdict`∈{`REVIEW_REQUIRED`,`BLOCKING`} → **拒絕**寫入正式／DRAFT 檔；**禁止** Allow Partial／`--allow-partial`／強制匯出繞過 |
| PASS WITH WARNING | 可正常匯出；meta／摘要標警示；**不**標 DRAFT、**不**因 WARNING 改檔名 |
| 重用 | `unique_output_path`、Sheet 名合法化、openpyxl 新建簿、凍結／篩選慣例；**不**呼叫台股 `write_detail_row_cells` 冒充八費 |
| 副作用 | 零 CB／TW DB 寫入；不呼叫 `match_cb_fifo` 持久化 |
| 非範圍 | 完整 CLI／選單、正式 Migration、台股 Writer／財務契約變更、Allow Partial 放行 REVIEW／BLOCKING |

#### 9.3.10 Stage 6 CLI／Product Integration（CLOSED WITH NOTES；Accepted＠`6e41b15`）

| 項目 | 契約 |
|---|---|
| 狀態 | **CLOSED WITH NOTES**（TDD_STATUS §1.101）；Owner Final Acceptance **ACCEPTED**；原 Candidate **`d5c036d`**／首次 UAT BLOCKED／Independent CR／Delta CR 史保留 |
| 產品隔離 | 台股與複委託產品、DB、財務政策隔離；CLI／選單不得把 CB 寫入台股 `--db`／`trading.db`，亦不得把台股寫入 CB DB |
| 產品選擇 | `workflow menu` 進入後先選產品線：`1` 台股、`2` 複委託、`0` 離開。**互動主選單編號以 FR-18（§10.7）為準**（Owner 核准重新編號；既有功能能力與非互動 CLI **不弱化**）。歷史「台股 0～10」文案僅作結案史，不再作為現行契約 |
| 複委託 DB | 開發模式一律 `--cb-db` 或 `COMPLEX_BROKERAGE_DB_PATH`；經 `assert_cb_isolated_db_path`；**拒絕**正式 TW／CB DB。正式模式僅允許 `data/complex_brokerage.db`，並拒絕台股正式路徑。Stage 6 當時不授權正式 Migration；其後正式空庫啟用見 §9.3 現行說明 |
| 非互動 CLI | 頂層 `cb`：`db init`、`import preview`／`apply`、`match fifo`、`report finance`／`annual`／`stock`；券商／帳戶以 `--broker`＋`--account`（或既有帳戶列表）正確傳至服務層 |
| 匯入 | 預覽＝`preview_cb_import`（零 DB 寫入）；套用＝確認後 `apply_cb_import`；取消／拒絕確認不入庫；選單須提示格式／Profile，並支援手動路徑或本機私人 Sample Gate 選項 |
| FIFO／財務 | 重用 `match_cb_fifo_for_account`／`project_cb_finance_for_account`；CLI **不**重算 FIFO／成本／損益／尾差 |
| Excel | 重用 `export_cb_annual_xlsx`／`export_cb_stock_xlsx`（`per_stock`／`merged`）；匯出前呈現／傳遞 `overall_verdict`；選單須顯示檔數與完整絕對路徑 |
| 匯出閘 | `REVIEW_REQUIRED`／`BLOCKING` **不得**匯出；**禁止** Allow Partial／`--allow-partial` 繞過；`PASS_WITH_WARNING` 可匯出且**不**標 DRAFT |
| 選單 UX | 複委託子選單：預覽／確認匯入、FIFO、財務四態預覽、年度 Excel、個股分檔／合併 Excel；支援取消、錯誤輸入提示、服務失敗呈現；確認採嚴格 y/Y／n/N；**成功／失敗／空資料／取消／錯誤皆須停留待按鍵確認後才返回選單** |
| 非範圍 | 正式 Migration、正式 CB／TW DB 存取、Push／PR／Merge、改寫 Stage 2～5 Accepted Candidate、台股財務／FIFO／Allow Partial 語意變更 |

### 9.4 融資 MARGIN（FR-15）

> **狀態（2026-12-10）**：Stage 1＝**CLOSED WITH NOTES**（Accepted＠`12b350b`；Merge `332803c`；§1.110）。Stage 2＝**CLOSED WITH NOTES**（Accepted＠`e17fefa`；Freeze `15e6f19`；Merge `241d485`／PR #31；§1.114）。Stage 3＝**CLOSED WITH NOTES**（Accepted＠`71484e8`；財務修正 Candidate＠`8f4bc6f`；Freeze `00e83a4`；Merge `ba30456`／PR #32；§1.119）。Stage 4＝**CLOSED WITH NOTES**（Accepted＠`02f5dfe`；Freeze `7e1b658`；Merge `99ab467`／PR #33；§1.122）。**FR-15 母功能＝CLOSED WITH NOTES**（§1.123）。正式 DB Migration **未授權／未執行**。歷史 Candidate／FAIL／Delta Evidence **保留**。VP-TR-009／永豐未知縮寫／融券＝另案。

#### 9.4.1 Stage 1 — Product Contract／Data Model／Ingest（CLOSED WITH NOTES）

| 項目 | 契約 |
|---|---|
| Stage ID | `fr15_stage1_margin_ingest` |
| Schema | `trade_type IN ('CASH','DAY_TRADE','MARGIN')`；Alembic `d4e5f6a7b8c9`（開發／UAT／Disposable） |
| 標準 CSV | `standard_trade_csv_v1` v2；ADD 可含 `MARGIN`；18 欄原值保留；空白帳戶→既有 default |
| 券商 Profile | 明確映射 `融資買進`／`融資賣出`→BUY／SELL＋MARGIN：`esun_xlsx_v1`／`fubon_csv_v1`／`capital_csv_v1`／`statement_html_v1`／`sinopac_xlsx_v1`（v2）。**不**猜測 `資買`／`資賣`／融券標籤 |
| FIFO（Stage 1 當時） | MARGIN 略過＋`MARGIN_EXCLUDED_FROM_FIFO` Warning（史保留；Stage 2 起改為實際配對） |
| 報表閘 | 帳戶／代號範圍含 MARGIN 時，detail／annual／stock 財務報表拒絕（`MARGIN_FINANCE_NOT_IMPLEMENTED`；**不得**以 Allow Partial 繞過；Stage 2 **仍保留**） |
| 非範圍（Stage 1） | MARGIN FIFO Adapter、Finance Projection、融資財務報表、正式 Migration、UPDATE／DELETE、VP-TR-009 |

#### 9.4.2 Stage 2 — FIFO Adapter／MARGIN Finance Projection

| 項目 | 契約 |
|---|---|
| Stage ID | `fr15_stage2_margin_fifo_finance` |
| FIFO Adapter | `run_fifo` 對 MARGIN 組呼叫同一 `_run_cash_group` Two-Pass；**不**建第二套演算法；不與 CASH／DAY_TRADE 混合；本金不介入股數配對；`ALGORITHM_VERSION` 不變 |
| 排除 Warning | 正常配對路徑**不再**寫入 `MARGIN_EXCLUDED_FROM_FIFO` |
| 本金公式 | 買入交割本金＝交割投入－買入費用；融資本金＝成交價金－交割本金；賣出償還本金＝成交價金－費稅利息－**實際交割淨收入**；**不**對負號交割取絕對值掩蓋（不以 `abs` 平帳） |
| 賣出負交割（Owner 裁示 2026-12-09） | 合法負數賣出交割＝實際額外支付，**保留正負號、不直接視為異常**；已實現損益＝實際交割淨收入－實際買入投入；負交割 **≠** 負融資本金；本金異常／來源不明／不守恆仍拒絕；禁止固定成數／本金比例 |
| 本金分配 | 依 Allocation 順序；完整消耗買入批次承接剩餘本金；同一賣出最後片段以償還本金反推；片段交割本金＝片段買入成交價金－片段融資本金；禁止比例／固定成數／本金 ROUND_HALF_UP；成交價金分割重用既有 TRUNC／`split_sell_gross_with_residual`（**必須納入剩餘庫存／未配對殘量股數**；禁止本金比例分配） |
| 逐片段交割損益 | 對可唯一確定本金之有效片段：買入投入＝片段交割本金＋第一片段買入費用；賣出回收＝片段賣出成交價金－片段償還本金－第一片段賣出費稅利息；損益＝回收－投入；自有資金報酬率分母不合法時不虛構；**不**將整筆賣出淨收付誤作第一片段淨收付；財務計算於 Finance Projection 完成（不留給 Stage 3 Writer） |
| 驗證／異常 | 兩類本金餘額、完全／部分未配對賣出、來源不一致、股數及 unsold 交叉驗證（`unsold=None` 略過；明確 `[]`／清單須核對 0 股與缺 lot）；無法唯一確定本金 → 明確 Issue，不猜測／不比例／不強制平帳；Blocking 診斷**不得**冒充有效財務成果（清空 fragments；remaining 標 `diagnostic_only`） |
| Run 狀態閘 | 僅 `completed`／`completed_with_warnings` 可供投影；`completed_with_issues`／`running` 等 → `MARGIN_RUN_STATUS_NOT_USABLE` |
| Stage 1 舊 Run | 含 `MARGIN_EXCLUDED_FROM_FIFO` 之歷史 Run **不得**視為 Stage 2 有效完整配對 → `MARGIN_STAGE1_EXCLUSION_RUN_REQUIRES_REMATCH`；要求重配；**不**刪除歷史 Evidence |
| 服務整合 | `margin_finance_service.project_margin_finance_for_account`：共用、唯讀、可由實際 DB＋有效 Allocation 產生 Projection（供後續報表重用）；指紋／版本閘與 annual／allocation 一致（`source_order`＝`RawRow.row_index`） |
| Preview UX | `format_preview_summary_block`／`label_trade_type` 顯示融資筆數 |
| 報表閘 | Stage 2 當時拒絕完整財務報表；**Stage 3 起**改為有效投影可輸出、無效投影仍擋 |
| 非範圍 | Excel 報表整合（屬 Stage 3）、特殊融資交易、永豐未知縮寫、正式 Migration |

#### 9.4.3 Stage 3 — Excel Report Integration（CLOSED WITH NOTES）

| 項目 | 契約 |
|---|---|
| 狀態 | **CLOSED WITH NOTES**（Accepted＠`71484e8`；財務修正 Candidate＠`8f4bc6f`；PR [#32](https://github.com/poyu88/trading_report/pull/32) Merge **`ba30456`**；TDD_STATUS §1.119） |
| Stage ID | `fr15_stage3_margin_excel_reports` |
| 報表範圍 | Detail／Annual／Stock（含個股分檔與合併）；CASH／DAY_TRADE／MARGIN **共用**既有 A～W；**不**建融資專屬報表；**不**改標準 CSV／空白模板 |
| 財務來源 | 重用 Stage 2 `project_margin_finance`／`project_margin_finance_for_account`；**Writer 禁止**重算本金／費用分配／逐片段損益 |
| 已結清映射（Owner UAT Delta 2026-12-10） | E＝融資；M＝原始利息（第一片段）；N＝`margin_principal_fragment`；O＝利息÷N÷計息天數×365（計息天數＝賣出日−買入日−1；非法分母留白）；P＝買入片段成交價金＋買費；Q＝賣出片段成交價金−賣出費稅利息；R＝Q−P；S＝R÷P；T＝R÷(P−N)；費稅息不重分配 |
| 交叉驗證 | R＝Stage 2 `settlement_pnl`；P−N＝`buy_input`；Q−N＝`sell_recovery`；真正異常**不得**強制平帳 |
| CASH／DAY_TRADE | N 視為 0 → S＝T；既有成交價金±費用口徑 |
| 未結清映射 | 庫存成本＝成交價金（＋既有買費政策）；損益／賣出欄留白；N＝剩餘融資本金（若有）；O 空白 |
| 摘要 | 已結清整體獲利率＝`Σprofit/Σsettled_cost`（成交價金成本基礎之欄位語意）；不與實際投入基礎混用；不平均個別報酬率；分母≤0 不虛構 |
| 閘門 | 有 MARGIN 須有效投影；無效／blocking → 拒絕輸出；**不得** Allow Partial 繞過；解除暫時「未實作」整戶拒絕 |
| Run 狀態閘 | Detail／Annual／Stock **皆**重用 Stage 2 `assert_run_usable_for_margin_finance`（含 status／fingerprint／版本／Stage1 舊 Run）；`running`／`completed_with_issues` 等不得進入融資有效財務投影；過濾後純投影**不得**略過此閘 |
| CASH／DAY_TRADE | 既有成交價金±費用結果與來源實際交割金額等價時**沿用**既有計算（不另建計算器）；MARGIN 仍用 Stage 2 交割投影 |
| as-of／個股 | Annual 對過濾後 Allocation＋unsold 呼叫純投影（先過 Run 閘）；Stock 依代號過濾片段／剩餘 |
| 非範圍 | Stage 4、正式 Migration、全面 CLI 重構、融資專屬工作表、新增使用者欄位 |

#### 9.4.4 Stage 4 — CLI Integration／End-to-End Validation（CLOSED WITH NOTES）

| 項目 | 契約 |
|---|---|
| 狀態 | **CLOSED WITH NOTES**（Accepted＠`02f5dfe`；Freeze `7e1b658`；PR [#33](https://github.com/poyu88/trading_report/pull/33) Merge **`99ab467`**；TDD_STATUS §1.122）；母功能見 §1.123 |
| Stage ID | `fr15_stage4_cli_e2e` |
| 目標 | 以一般使用者 CLI（互動／非互動）完成匯入→FIFO→Finance Projection→Detail／Annual／Stock 端到端；重啟後交易、設定與有效 Run 保留 |
| 重用 | 完整重用既有 FIFO、Stage 2 Finance Projection、Stage 3 報表服務；**不**新建平行計算模組；**不**新增主選單功能；**不**全面重構 CLI |
| Preview | 須完整顯示現股／現沖／融資分類（繁中標籤）；互動與非互動語意一致 |
| FIFO 提示 | 非互動 `match fifo`：**stdout 僅完整 JSON**（可直接 `json.loads`）；中文說明僅 stderr／互動選單。有 MARGIN 且未排除時可於 stderr 說明「本帳戶融資已納入」；**無** MARGIN 交易時不得誤稱已完成融資配對。互動摘要僅在實際存在歷史 `MARGIN_EXCLUDED_FROM_FIFO` 時顯示排除說明 |
| Schema 閘 | 既有開發／隔離 DB 若 trades CHECK 不含 `MARGIN` → 明確 `TW_SCHEMA_INCOMPATIBLE` 提示；**禁止**擅自 Migration／刪除／重建；正式 Migration 另授權 |
| 報表／閘門 | 延用 §9.4.3；無效融資投影 **不得** Allow Partial 繞過 |
| 標準 CSV／空白表單／CB | **不變** |
| 非範圍（結案時） | VP-TR-009、永豐未知縮寫、融券、正式 Migration（另案） |

**後續另案**：正式 Migration、VP-TR-009、永豐 `資買`／`資賣` GAP、融券；成數僅輔助分析。

### 9.5 同日融資 FIFO 順序自動解析（FR-16）

> **狀態（2026-12-15）**：Stage 1＝契約＋純函式 Resolver（`fr16_stage1_margin_order_resolver`）。Stage 2＝FIFO Run 接入（`fr16_stage2_fifo_run_integration`）。Stage 3＝CLI／選單診斷＋報表閘核對＋Candidate Freeze（`fr16_stage3_cli_candidate_freeze`）。**不重開 FR-15**。無 Schema／Migration。**不**提前 FR-17／18／19。

| 項目 | 契約 |
|---|---|
| Stage ID | `fr16_stage1_margin_order_resolver`（Stage 2 接入見下表） |
| 目的 | 同日 MARGIN 缺明確 `trade_time`／`trade_sequence` 時，依股數配對＋FR-15 財務守恆解析可動交易之**虛擬排序**；避免僅依 `source_order`（列號）造成本金失敗 |
| 可動交易 | 同帳戶／標的／幣別／`MARGIN`／同日，且 `trade_time` 與 `trade_sequence` **皆缺** |
| 固定交易 | 具明確 `trade_time` 或 `trade_sequence` → **不得**推定覆寫；其相對序保留於既有 `_cash_day_sort_key` |
| 跨日 | **保留** FIFO Pass1（開盤前／前日庫存優先）；**禁止**將同日買入優先於前日庫存 |
| 虛擬序 | 僅以記憶體中之虛擬 `source_order`（或等價排序鍵）評估候選；**禁止**修改持久化之 time／seq／source_order／價金／費稅息／淨收付 |
| 相依搜尋 | 同一隔離鍵 `(account_id, symbol, currency)` 之 MARGIN 序列視為庫存相依；多日可動時取各日排列之笛卡兒積；**禁止**分日提前鎖定局部解 |
| 實質歧義 | 相依元件內至少一日之可動筆數 ≥ 2 時，即使原始列序財務 valid，仍須完成候選唯一性判斷 |
| 唯一性 | 同時核對：(1) 買賣配對 `(buy_id, sell_id, qty)` 多重集；(2) 片段融資本金／交割本金；(3) 剩餘本金；(4) **逐片段**財務投影（含費用／成本／收入／損益等）。依交易身分與配對片段排序正規化。完整逐片段財務結果相同 → 同一經濟解。**N-01／方案 A**：個別片段財務不同即不同經濟解；**不得**以合計損益一致取代逐片段一致 |
| 上限 | 單日可動 ≤ **8**；相依搜尋候選 ≤ **10000**。超限 → `MARGIN_SAME_DAY_ORDER_SEARCH_LIMIT`；停止且**不**採用部分結果；**不得**未搜完即稱唯一解 |
| 結果碼 | 唯一經濟解 → 可回傳虛擬序（須附財務契約推定聲明）；多解 → `MARGIN_SAME_DAY_ORDER_AMBIGUOUS`；搜完零解 → `MARGIN_SAME_DAY_ORDER_UNRESOLVED`；明確序與財務衝突 → 維持既有 FR-15 blocking（不覆寫明確序） |
| 重用 | `fifo_matcher.run_fifo`＋`margin_finance.project_margin_finance`；**不**新本金公式 |
| 副作用 | 搜尋過程**禁止** DB 寫入與持久副作用 |
| Stage 1 非範圍 | 接入 `match_fifo_for_account`／CLI／報表、Schema／Migration、CASH／DAY_TRADE 同日政策變更、融券、正式私人資料驗收 |
| 模組 | `backend/services/margin_same_day_order.py`（純函式） |

#### 9.5.1 Stage 2 — FIFO Run Integration

| 項目 | 契約 |
|---|---|
| Stage ID | `fr16_stage2_fifo_run_integration` |
| 接入點 | `allocation_service.match_fifo_for_account`：載入後先 `resolve_margin_same_day_orders`，再 `run_fifo` |
| 套用 | 僅 MARGIN；唯一解以**記憶體**虛擬 `source_order` 配對；CASH／DAY_TRADE 行為不變；跨日 Pass1 不變 |
| 失敗 | `AMBIGUOUS`／`UNRESOLVED`／`SEARCH_LIMIT` → blocking issue；Run `completed_with_issues`；**不**套用虛擬序；**不得**供正式融資報表；Allow Partial 不可繞過 |
| 稽核 | `AllocationRun.config_json.fr16_margin_same_day_order`：version／disclaimer／groups（status、候選數、虛擬序） |
| Fingerprint | `input_fingerprint(..., extra=FR-16 金額＋解析摘要)`；`ALGORITHM_VERSION` **不變**；無 extra 之舊 Run → `MARGIN_RUN_STALE_FINGERPRINT` |
| 持久化 | **禁止**改 trades 之 time／seq／價金／費稅息／淨收付；**無** Schema／Migration |
| Stage 2 非範圍 | CLI 使用者文案／完整 UX（Stage 3）、正式私人驗收 |

#### 9.5.2 Stage 3 — CLI Integration & Candidate Freeze

| 項目 | 契約 |
|---|---|
| Stage ID | `fr16_stage3_cli_candidate_freeze` |
| 呈現模組 | `backend/services/margin_same_day_order_presentation.py`（僅格式化；不重算財務） |
| 非互動 `match fifo` | stdout＝既有 JSON＋`fr16_order_status`／`fr16_issue_codes`（英文鍵）；繁中診斷／推定說明僅 stderr；Exit Code 語意不變 |
| 互動選單 | `format_fifo_match_account_line` 摘要＋`format_fifo_match_fr16_followup_blocks`；無推定／無 FR-16 issue 不輸出多餘區塊 |
| 成功推定文案 | 股票代號、交易日、財務推定結果、候選搜尋摘要、推定依據與限制；明確為財務契約推定、**非**已證實真實成交時間順序 |
| Blocking 診斷 | `AMBIGUOUS`＝多組不同有效經濟解；`UNRESOLVED`＝找不到符合財務契約之配對；`SEARCH_LIMIT`＝超過核准搜尋上限未完成唯一性判定。須含股票／交易日、本金差額（可取得時）、原因、下一步；**禁止**要求使用者直接改 SQL |
| 報表閘 | 年度／個股／財務投影／CLI／選單／Service：含 FR-16 Blocking 之 Run（含 `completed_with_issues`）**不得**為有效報表來源；Allow Partial 不可繞過；不得自動退回舊 Run 掩蓋；不得將無效配對計入正式財務；不放寬 FR-15；不重寫 Excel 規格 |
| Candidate Freeze | Stage 1～3 合成品質閘通過後本機 Commit 凍結；待 Independent CR |
| Stage 3 非範圍 | FR-17／18／19、Schema／Migration、正式私人驗收、Push／PR／Merge |

### 9.6 跨年度完整交易報表（FR-17）

> **狀態（2026-12-15）**：Stage 1＝契約＋共同截止日投影（`fr17_stage1_cross_year_projection`）。Stage 2＝入口整合＋合成驗收＋Candidate Freeze（`fr17_stage2_integration_candidate_freeze`）。適用 TW＋CB。**不**改 FIFO／財務公式；**無** Schema／Migration；**不**提前 FR-18／19。

| 項目 | 契約 |
|---|---|
| Stage ID | `fr17_stage1_cross_year_projection`／`fr17_stage2_integration_candidate_freeze` |
| 歸屬 | 原始買入年（BUY／opening）；跨年賣出仍歸原買入年 |
| 共同 as_of | 同一次執行與多年度批次共用；預設＝today（含當日）；允許 ≤ today；**禁止**各買入年 12-31 賣出截止；批次僅解析一次 |
| 投影順序 | 驗證有效最新持久化 Run → as_of 裁切配對／重建 unsold → 財務／費用投影 → **最後**依買入年過濾明細 |
| 財務閘 | 在年度篩選**前**完成；不得以日期／年篩隱藏 Blocking；Allow Partial 契約不放寬；FR-16 Blocking 不可繞過 |
| 例外 | 可歸屬買入年 → 隨該年呈現；無法歸屬 →【未歸屬】；批次僅掛第一個成功年度（不重複計入多年統計；整批不得遺失） |
| Run | TW／CB 皆須最新適用有效**持久化** Run；報表路徑**禁止** `run_fifo`／`match_fifo`；CB **禁止**記憶體重算替代；不回退舊 Run |
| 隔離／副作用 | 帳戶／商品／產品／幣別隔離；不跨帳戶配對；不直接加總異幣；報表零 DB 寫入 |
| 入口 | TW／CB CLI `--as-of`；互動選單共同截止日提示；`execute_annual_reports_for_years(..., as_of=)` |
| 重用 | 優先重用既有 annual／stock／CB 投影與 writer；不另建 FIFO／財務引擎；不改 Excel 欄位規格 |
| Stage 2 非範圍 | Excel 欄位改版（FR-19）、CLI 架構重整（FR-18）、Schema／Migration、正式私人 UAT、Push／PR／Merge |

驗證矩陣：Stage 1 見 `tests/test_fr17_stage1_cross_year_projection.py`；Stage 2 見 `tests/test_fr17_stage2_integration_freeze.py`。合成樣本：`output/uat_fr17_stage2/`。

**工程結案（2026-12-15）**：FR-17 **CLOSED WITH NOTES**（PR [#43](https://github.com/poyu88/trading_report/pull/43)；Merge **`4935b12`**）。Excel 欄位改版改由 §9.7 FR-19 承接。

### 9.7 TW／CB Excel 報表規格整合（FR-19）

| 項目 | 契約 |
|---|---|
| Stage ID | `fr19_stage1_excel_report_implementation`／`fr19_stage2_integration_candidate_freeze`（Stage 0 契約核准＠2026-12-15） |
| 版本 | **L2**：`legacy`（預設；A～W／原 CB）／`v2`（核准欄序）；CLI `--report-version`；互動選單 `prompt_report_version` |
| TW v2 明細 | 移除大盤連動性；新增列類型／帳戶／幣別／買賣成交價金；保留類別／費稅息／融資／成本收入損益／獲利率／實際報酬率／備註 |
| CB v2 明細 | 無融資欄；八費獨立；手續費（買）／（賣）／（未區分）；獲利率；交割日／淨收付可空 |
| 實際報酬率 | 沿用 §9.4.3：S＝R/P；MARGIN T＝R/(P−N)；CASH／DAY_TRADE N 視為 0 → S＝T；未結清／非法分母留白 |
| 摘要 | 券商／帳戶／幣別；成本拆分；已結清整體獲利率＝Σ損益÷Σ已結清成本（非平均）；分幣別；零成本空；費用合計 |
| FR-19.5 | per_stock v2＝統計摘要＋FIFO 交易明細＋原始交易資料；merged v2＝FIFO／原始**兩本**；原始不得 FIFO 拆分／重複／遺漏／修改 |
| 安全 | 保留 FR-15／16／17；Blocking 不可 Allow Partial 繞過；報表零 DB 寫入；不重跑 FIFO |
| Stage 2 | 選單版本入口；legacy 相容；v2 A–F 讀回；merged 雙簿原子性；Candidate Freeze |
| 非範圍（Stage 1～2） | FR-18、Schema／Migration、正式私人 UAT、Push／PR／Merge |

驗證：`tests/test_fr19_stage1_excel_report_v2.py`／`tests/test_fr19_stage2_integration_freeze.py`。權威欄序亦見 `backend/reports/field_schema_v2.py`／`backend/complex_brokerage/reports/field_schema_v2.py`。

## 10. CLI 介面約定

以下為**現行已實作**之 CLI 契約（參數細節以 `uv run python -m backend.cli --help` 為準）。財務／配對規則仍見本檔 §6–§8；本節不變更業務契約。

### 10.1 一般／開發預設庫操作（契約示意）

> **狀態（2026-12-08）**：開發預設 DB 政策／CLI UX＝**CLOSED WITH NOTES**（Accepted **`8e10129`**；PR [#29](https://github.com/poyu88/trading_report/pull/29) Merge **`d5797d4`**；TDD_STATUS §1.103～1.106）。Incident **CLOSED WITH NOTES**；VP-TR-008＝**PASS**。正式 DB 新建 **另案**。

開發預設：台股 `data/uat/tw_dev.db`；複委託 `data/uat/complex_brokerage/cb_dev.db`。正式相對布局：台股 `data/trading.db`、複委託 `data/complex_brokerage.db`、`input/`、`output/`、`data/backups/`（僅 `--production` 允許寫入正式庫；開發模式閘門拒絕）。**正式模式**須設定 `TRADING_REPORT_PRIVATE_ROOT`（絕對路徑；不得與開發工作區重疊）；上述相對路徑解析於該外部根之下；未設定／無效／不可用 → 失敗，禁止回退 repo 工作區。開發模式即使已設定外部根，操作預設（input／output／backups／source_archive／settings）仍固定專案內；`reserved_*` 僅供閘門身分比對；開發模式不得操作正式根內任何路徑（含 Backup 來源／目的，以及位於正式根內之 UAT 命名 DB）。正式 DB 嚴格限定；Settings／Source Archive 預設在正式根，Owner 可明示合法覆寫（含外部根外），但不得指向開發 Repository 工作區。正式產品選單依所選產品檢查各自正式庫；台股正式庫缺失不阻止進入複委託。正式複委託選單預設輸出至外部根 `output/`，且不提供私人測試 Sample 快捷匯入。台股選單的 `0` 離開程式；複委託選單的 `0` 返回產品選擇。詳見 [`docs/SECURITY_POLICY.md`](../SECURITY_POLICY.md) §3。

```powershell
# 互動選單（無 --db 即用開發預設）
uv run python -m backend.cli workflow menu

# 資料庫初始化（預設寫入 tw_dev.db；缺檔才建立）
uv run python -m backend.cli db init

# 預覽檔案與欄位映射（不入庫）
uv run python -m backend.cli import preview --file "input/Statement (2).xls" --profile statement_html_v1

# 玉山真 XLSX 預覽（不入庫；現股＋現沖皆應通過類型驗證）
uv run python -m backend.cli import preview --file "input/玉山.xlsx" --profile esun_xlsx_v1

# 入庫：每批指定券商與帳戶（預設 tw_dev.db）
uv run python -m backend.cli import apply --file "input/Statement (2).xls" --broker "群益" --account "main" --profile statement_html_v1

# 執行 FIFO，將配對版本保存 SQLite
uv run python -m backend.cli match fifo --account "main"

# 產生純交易明細，不包含底部總計
uv run python -m backend.cli report detail --account "main" --output-dir output

# 有 blocking 時才允許以 --allow-partial 產生 DRAFT（無 blocking 時仍為正式檔名）
uv run python -m backend.cli report detail --account "main" --allow-partial --output-dir output

# 稽核與本機備份（明示路徑）
uv run python -m backend.cli audit --account "main"
uv run python -m backend.cli db backup --output-dir data/backups
```

### 10.2 UAT／Agent 驗收（必須隔離 `--db`）

UAT／Agent 驗收**禁止**對正式 `data/trading.db` 寫入。路徑見 [`docs/DEVELOPMENT_WORKFLOW.md`](../DEVELOPMENT_WORKFLOW.md) §2.8。下列指令一律顯式指定隔離 `--db`。

隔離資料庫應**優先**使用 SQLite Backup API（`sqlite3.Connection.backup()`、`VACUUM INTO`，或 `db backup` CLI）建立一致性快照。資料庫正在使用 **WAL** 模式時，**不得**直接複製單一 `.db` 檔作為可靠備份（與 §11 一致）。完成備份並確認完整性（如 `PRAGMA integrity_check`）後，再於隔離副本執行 UAT。勿在此預設對正式庫 `db init`／migration。

```powershell
# 前置：已用 Backup API 產出隔離 DB，並通過 integrity check
# 玉山入庫至隔離 DB（現股 CASH＋現沖 DAY_TRADE）
uv run python -m backend.cli import apply --file "input/玉山.xlsx" --broker "玉山" --account "main" --profile esun_xlsx_v1 --db data/uat/esun/tmp.db

# 隔離副本上配對
uv run python -m backend.cli match fifo --account "main" --db data/uat/esun/tmp.db

# 隔離輸出；--allow-partial 僅在存在 blocking 時產 DRAFT 檔名
uv run python -m backend.cli report detail --account "main" --allow-partial --output-dir output/uat_esun --db data/uat/esun/tmp.db

# 隔離稽核
uv run python -m backend.cli audit --account "main" --db data/uat/esun/tmp.db
```

### 10.3 標準交易 CSV 匯出／模板／重新匯入（B3）

Profile：`standard_trade_csv_v1`（`source_kind=manual_template`）。交換欄位順序固定：

`row_action,broker,account,trade_date,trade_time,symbol,name,side,trade_type,quantity,unit_price,gross_amount,commission,tax,interest,net_settlement,currency,external_trade_id`

| 規則 | 契約 |
|---|---|
| 編碼 | UTF-8-SIG；`csv` 正確 quoting；Decimal 字串，禁止 float |
| 空值 | `net_settlement` 等可空欄以空字串表示「無值」；不得把缺值無條件改寫成零後再冒充來源原值 |
| `row_action` | 匯出既有＝`REFERENCE`；人工新增＝`ADD`；`UPDATE`／`DELETE` → `UNSUPPORTED_ROW_ACTION`；缺值＋交易特徵 → `MISSING_ROW_ACTION` |
| ADD 必填先驗 | `trade_date`／`symbol`／`side`／`trade_type`／`quantity`／`unit_price`／`gross_amount`／`currency` 缺值（含空白）即 `VALIDATION_ERROR`；不得 fallback `CASH`／`TWD` 或數值 0 |
| Preview | `trade_count`／`reference_count`／`excluded_count`／`error_count`；財務合計**僅**計入 ADD／ok |
| Apply | 僅 ADD 入 `trades`；REFERENCE 寫 `raw_rows`（`parse_status=reference`）不入帳；同檔去重沿用 account＋file_sha256＋profile；若列內 `broker`／`account` 與 CLI 指定不一致則拒絕入帳（`BROKER_MISMATCH`／`ACCOUNT_MISMATCH`） |
| 過濾匯出 | `--broker`／`--account`／`--symbol`／`--trade-type`／`--date-from`／`--date-to`；排序固定可重現 |
| Excel | 建議「資料 → 從文字／CSV」開啟，代號欄設文字以保留前導零；勿直接雙擊讓 Excel 自動轉型 |

```powershell
# 空白模板（不需 DB）
uv run python -m backend.cli export template --output output/uat_example/standard_template.csv

# 自隔離 DB 匯出（唯讀 trades；不寫入 DB）
uv run python -m backend.cli --db data/uat/example/copy.db export trades --account "main" --output output/uat_example/trades.csv

# Preview／Apply 標準模板（Apply 的 --broker／--account 為入庫帳戶權威）
uv run python -m backend.cli import preview --file output/uat_example/filled.csv --profile standard_trade_csv_v1
uv run python -m backend.cli --db data/uat/example/target.db import apply --file output/uat_example/filled.csv --broker "人工" --account "main" --profile standard_trade_csv_v1
uv run python -m backend.cli --db data/uat/example/target.db import trace --batch-id "<batch_id>"
```

**風險（明示）**：修改後模板若仍含已成功匯入之 ADD 列，檔案雜湊變更後再次 Apply **可能重複入帳**；VP-TR-009 未完成前不得視為可安全反覆同步機制。

設計約定：`--db` 可由環境變數 `TRADING_DB_PATH` 替代，但程式不得直接寫死使用者的 Windows 帳戶資料夾；任何會修改 DB 的 CLI 命令都要顯示異動摘要。

### 10.4 批次工作流與使用者檔案歸檔（B1-A）

| 規則 | 契約 |
|---|---|
| 命令 | `workflow menu`／`workflow scan`／`workflow apply-batch`；既有非互動 CLI 契約不變 |
| 掃描 | 預設非遞迴；排除 `imported`／`review`／`failed`／`TEST_ONLY`；副檔名限 `.csv`／`.xls`／`.xlsx`／`.html`／`.htm`（遞迴同規則） |
| 辨識 | **內容**＋Profile Preview 可行性；不以檔名／檔名關鍵字作為券商、Profile 或產品最終依據；單一明確匹配才自動選；歧義／未知／跨產品不相容須明示原因，不得猜測 |
| 產品隔離 | 台股與複委託可共用 `input/`；台股流程排除複委託 Profile；複委託匯入拒絕台股內容；禁止跨產品錯誤寫入 |
| 券商／帳戶 | Profile 契約 → 建議券商；帳戶＝各券商 `default_accounts`（已設定者不得靜默覆寫）；未設定時使用字面帳戶標籤 `default`（各券商獨立）；`--broker`+`--account` 僅覆寫該券商；混合券商禁止無範圍全域 `--account` |
| 選檔 | 選單 `a`＝清單內全部檔案（不靜默排除未就緒項）；預覽／確認後才寫入 |
| Preview／Apply | 先 Preview；確認 `YES` 後才寫入；`--yes` 仍執行 Preview 與安全閘門 |
| DB 安全 | 拒絕正式 reserved `data/trading.db`；CLI 無 `--db`／無 `TRADING_DB_PATH` 時預設 `data/uat/tw_dev.db`；複委託預設 `data/uat/complex_brokerage/cb_dev.db`；`--production` 須 `TRADING_REPORT_PRIVATE_ROOT`；UAT／歸檔建議另設 `TRADING_SOURCE_ARCHIVE_DIR` |
| 選單 UX | 台股／複委託互動選單：執行結果、錯誤、取消、空資料訊息均須等待 Enter 後才返回上層（清屏前可閱讀）；自然繁體中文 |
| 歸檔 | 使用者層：`imported`／`review`／`failed`；預設依券商、不依年月；移動前驗證 Archive 實體 SHA；不覆寫同名 |
| Exit Code | 取消＝0；`auto_move_success=false`→`SKIPPED_BY_SETTING` 且可 Exit 0；真正 `move_error`／`error_count>0`／被跳過＝1；交易成功不因歸檔失敗回滾 |
| 設定 | `data/user_workflow_settings.json` 或 `TRADING_WORKFLOW_SETTINGS_PATH`（私人；勿提交） |

```powershell
# 一般啟動（使用開發預設測試 DB）
uv run python -m backend.cli workflow menu

# 明示其他隔離 DB
uv run python -m backend.cli --db data\uat\b1a\trading.db workflow menu
uv run python -m backend.cli workflow scan --input-dir input --json
$env:TRADING_SOURCE_ARCHIVE_DIR = "data\uat\b1a\archive"
uv run python -m backend.cli --db data\uat\b1a\trading.db workflow apply-batch --input-dir data\uat\b1a\input
```

### 10.5 年度 FIFO 交易明細（FR-12 Stage 1；CLOSED WITH NOTES；見 §9.1／TDD_STATUS §1.49）

| 規則 | 契約 |
|---|---|
| 命令 | `report annual`（隸屬既有 `report` 子命令；**不**改變 `report detail` 行為） |
| 必要 | `--year YYYY`；帳戶範圍（單一 `--account`，或指定 `--broker`，或全部帳戶之明確旗標／約定，實作時與本表一致） |
| 可選 | `--as-of YYYY-MM-DD`（須符合 §9.1.1）；`--output-dir`；`--allow-partial`（DRAFT；對齊 detail） |
| 禁止 | 報表路徑執行 FIFO；寫入任何業務表／`ReportRun`；通用 force／ignore-errors |
| 失敗 | 缺失／過期／版本不符／真正守恆失敗／完整模式下適用 blocking／非法截止日／範圍互斥 → Exit ≠ 0，訊息含原因與建議 |
| 成功 | 寫入 XLSX（明細＋摘要＋例外）；有適用 blocking 且 `--allow-partial` 時檔名含 `DRAFT`；防覆寫；stdout 顯示完整路徑 |

```powershell
# 契約示意（隔離 DB；實作後以 --help 為準）
uv run python -m backend.cli --db data/uat/example/copy.db report annual --year 2025 --account "main" --output-dir output/uat_example
uv run python -m backend.cli --db data/uat/example/copy.db report annual --year 2025 --as-of 2025-06-30 --account "main" --output-dir output/uat_example
uv run python -m backend.cli --db data/uat/example/copy.db report annual --year 2025 --all-accounts --allow-partial --output-dir output/uat_example
```

**Stage 2（CLOSED WITH NOTES；見 §1.51）**：歷史曾於台股子選單新增選項 8／9；**現行**互動編號以 §10.7（FR-18）為準（FIFO＝5、年度＝9）。重用 `match_fifo_for_account`／`generate_annual_detail_report`；支援範圍 Preview＋嚴格 y/Y／n/N 確認、多年度批次、完整／Allow Partial、輸出資料夾與防覆寫。選單層**不**重實作投影／財務／FIFO／Writer。業務阻擋可續跑；全域／未知停止。不得靜默切換 Allow Partial；不得暗中執行 FIFO。

### 10.6 個股全歷史報表（FR-13 Stage 5；見 §9.2.7）

| 項目 | 契約 |
|---|---|
| 指令 | `report stock`（隔離 DB）；參數見 §9.2.7 |
| 選單 | `workflow menu` 共通編號 **10**（FR-18 §10.7；歷史曾為台股子選單 10）；重用 Stage 4 匯出 API；不重實作財務／FIFO／Writer |
| 失敗 | 選股互斥／非法 layout／無效 as_of／名稱無命中或歧義（CLI）／隔離閘／完整模式 blocking → Exit ≠ 0 |
| 成功 | 寫出 XLSX；stdout 列出路徑；Allow Partial 時可辨識 DRAFT；零 DB 寫入 |

```powershell
# 契約示意（隔離 DB；以 --help 為準）
uv run python -m backend.cli --db data/uat/example/copy.db report stock --symbol 2330 --output-dir output/uat_example
uv run python -m backend.cli --db data/uat/example/copy.db report stock --symbol 0050 --symbol 2330 --layout merged --output-dir output/uat_example
uv run python -m backend.cli --db data/uat/example/copy.db report stock --name 台積 --allow-partial --output-dir output/uat_example
uv run python -m backend.cli --db data/uat/example/copy.db report stock --all-symbols --layout per_stock --output-dir output/uat_example
```

### 10.7 統一 CLI Shell／單層主選單（FR-18 Stage 1）

> **狀態（2026-12-15）**：Stage 1＝共用 Shell／Catalog／TW·CB Adapter（`fr18_stage1_unified_cli_shell`）。Stage 2＝CB 批次／UX 對齊（`fr18_stage2_cb_batch_ux`）。Stage 3＝D-04／D-05／D-09 契約落地＋Candidate Freeze（`fr18_stage3_contract_freeze`）。**不**改變非互動 CLI JSON／Exit；**不**重寫 FIFO／財務；**不**開發 VP-TR-009；**不**標 FR-18 Final Acceptance。

| 項目 | 契約 |
|---|---|
| 架構 | 共用 CLI Shell＋共用選單定義＋產品 Adapter；**禁止**再維護兩套平行主選單 |
| 權威選單定義 | `backend/cli_shell/menu_catalog.py`（編號／標題／區塊） |
| 產品選擇 | `1` 台股、`2` 複委託、`0` **離開程式** |
| 產品主選單 0 | **返回產品選擇**（TW／CB 相同；D-02） |
| 呈現 | 單層；三大分類僅區塊標題／分隔／留白；直接輸入 0～13 |
| 共通編號 | 1 批次匯入；2 單一預覽；3 交易模板；4 匯入來源；5 FIFO；6 財務投影；7 對帳異常；8 匯出交易；9 年度報表；10 個股報表；11 設定；12 完整路徑；13 備份；0 返回產品選擇 |
| N/A | 僅無核准產品契約時明示（例：CB 模板／標準 CSV）；**不得**將尚待實作誤標 N/A；**不得**以 TW 模板冒充 CB |
| CB Stage 2 | 批次掃描／多選／Preview／原件移置（`imported/<券商>/`）；內部 archive（copy）與移置（move）分列；移置失敗不回滾入帳；FIFO freshness＝current／stale／missing；多年年報共用 as_of；個股選股；對帳異常唯讀；完整路徑 |
| Stage 3（D-04／05／09） | TW #6／#7＝重用 `project_margin_finance_for_account`／`build_audit` 唯讀入口；TW／CB #13＝`backup_database` 產品備份（明示 ≠ 工程永久封存／BACKUP_INDEX）；設定檔共用＋`cb.` 前綴＋未知鍵保留；TW 既有鍵語意不變 |
| 匯出路徑 | `ensure_output_dir`：路徑安全閘**先於** mkdir（D-08）；保留 FR-19 雙簿安全契約 |
| 非互動 | `workflow scan`／`apply-batch`、`cb import` 等 JSON stdout／Exit Code **凍結** |
| 正式模式 | 不得提供私人 Sample／TEST_ONLY 快捷入口 |

## 11. ACID、備份與資料保護

- 啟動每個 SQLite connection 設 `PRAGMA foreign_keys = ON`；開啟 WAL（若檔案系統相容），設定合理的 `busy_timeout`。
- 匯入批次採單個 transaction 或明確多階段狀態機；未完整驗證不得顯示成功入庫。
- 配對 run 一次版本化寫入，所有 allocations／issues 一致提交，錯誤回滾，不能覆蓋舊 run。
- 報表先寫暫存檔，驗證完才命名成正式 Excel；阻擋性例外僅可產生 `DRAFT`。
- 對 SQLite 使用 `sqlite3.Connection.backup()` 或 `VACUUM INTO` 做一致性備份；WAL 模式使用中不要把單純複製 `.db` 當成可靠備份方法。
- `.gitignore` 至少包含：`data/`、`input/`、`output/`、`*.db`、`*.db-wal`、`*.db-shm`、`.env`、`*.xlsx` 真實資料（若要提交測試小樣本須放專用去識別 fixtures 並例外明示）。
- 對個人交易資料、帳戶資訊、來源附件，預設只在本機存放，不上傳任何外部服務。

## 12. 驗證矩陣／測試案例

| Test ID | 測試條件 | 預期結果 |
|---|---|---|
| ING-01 | 參考檔是 HTML 內容但副檔名 `.xls` | 以 HTML parser 處理；65 筆、22 買、43 賣 |
| ING-02 | 兩筆「總合」列 | 排除，不當作交易 |
| ING-03 | UTF-8 BOM／CP950 的 CSV | 正確解析；未知編碼報錯 |
| ING-04 | 真正的 XLS、XLSX | 成功讀取並映射同一 canonical schema |
| ING-05 | 玉山 XLSX：非首列表頭＋四種交易類型 | 結構重塑成功；現股／現沖皆可辨識 |
| ING-06 | 玉山：日期列繼承＋次列代號 | 成交列取得正確日期；代號為正整數字串 |
| ING-07 | 玉山：小計／頁尾／說明列 | 排除，不當作可入庫現股交易 |
| ING-08 | 玉山：來源核對（`recognized_*` vs 頁尾） | **僅**四種已支援類型（含現沖）計入筆數／價金／手續費／交易稅；與頁尾一致則 `matched=true`。未支援候選列不計入；頁尾含未支援時 `matched=false`（預期，非整批失敗） |
| NORM-01 | 股票代碼有前導零 | DB、XLSX 均保留文字原樣 |
| NORM-02 | 千分位、Decimal 金額、小數價 | 不透過 float 計算 |
| NORM-03 | 未支援交易類型、日期錯誤 | 進例外而非默默納入 FIFO |
| NORM-04 | 玉山次列負數代號（如 `-4971.0`） | 正規化為文字 `4971`，無科學記號／小數點殘留 |
| NORM-05 | 現沖買／賣正規化 | `trade_type=DAY_TRADE`；side BUY／SELL；手續費／稅保留來源值 |
| DB-01 | 同帳戶同檔重匯入 | 第二次新增 0 筆交易 |
| DB-02 | 相同條件真實兩筆成交 | 不因欄位相同就誤刪 |
| DB-03 | 非法寫入、交易中途故障 | 交易回滾；既有資料完整 |
| FIFO-01 | BUY 1000，SELL 400 | 配對 400、剩餘 600 |
| FIFO-02 | BUY 1000+500，SELL 1200 | 配對 1000+200、剩餘 300 |
| FIFO-03 | 買進早於多次賣出 | 依順序配對、不超賣 |
| FIFO-04 | SELL 在所有可用 BUY 前 | 未匹配例外，不配對未來 BUY |
| FIFO-05 | 同日 CASH 買賣（含缺 time／seq） | Pass 1：開盤前庫存優先，不當日買穿插解套；Pass 2：同日未用 BUY 可補沖未配 SELL（`SAME_DAY_RECONCILED`）；仍不足 → `INSUFFICIENT_PRIOR_BUYS`；**不**標 `ORDER_AMBIGUITY`；不得自動 DAY_TRADE；不得跨日補沖 |
| FIFO-09 | 2236 合成兩 Pass | Pass 1 matched 3600＋未配 400；Pass 2 `SAME_DAY_RECONCILED` 400；期末庫存 0、未配賣出 0 |
| AUD-DT-01 | Independent day-trade annotation | 僅稽核附掛；ON／OFF 財務欄位全等；TWD／CASH 稅規則＋AMBIGUOUS；`suspected_support_qty=min(buy, half_rate_sell)`；失敗隔離；不驅動配對 |
| FIFO-06 | 不同帳戶、股票、幣別 | 絕不跨組配對 |
| FIFO-07 | 同日無序 DAY_TRADE（含先賣後買） | 當日相互 FIFO 配平；股數守恆；不標 ORDER_AMBIGUITY |
| FIFO-08 | DAY_TRADE 與跨日／同日 CASH 並存 | 現沖不消耗 CASH lot；CASH 不消耗 DAY_TRADE lot |
| MO-01 | 同日兩買兩賣不同融資本金；列序錯 | 股數可配；財務失敗之列序經 Resolver 得唯一經濟解（虛擬序）；附推定聲明 |
| MO-02 | 同日同成數兩買兩賣 | `MARGIN_SAME_DAY_ORDER_AMBIGUOUS`（原始列序亦可能 valid） |
| MO-03 | repay 無匹配 | `MARGIN_SAME_DAY_ORDER_UNRESOLVED` |
| MO-04 | 單日可動 >8 或相依候選 >10000 | `MARGIN_SAME_DAY_ORDER_SEARCH_LIMIT`；無部分解 |
| MO-05 | 明確 seq／time 與財務衝突 | 不覆寫明確序；維持 FR-15 blocking |
| MO-06 | 跨日 Pass1 前日庫存 | 不將同日買優先於前日 lot |
| MO-07 | 跨日可動相依 | 不得分日提前鎖定局部解；聯合搜尋 |
| MO-08 | 帳戶／標的／幣別 | 互不交叉；搜尋無 DB 寫入 |
| MO-09 | 一買兩賣（買佣落點）；合計損益同、個別片段損益異（N-01／方案 A） | `MARGIN_SAME_DAY_ORDER_AMBIGUOUS`；不得以合計損益合併為唯一解 |
| FEE-01 | 一筆 BUY 被拆 3 段 | 該 BUY 的費用只在第一段 |
| FEE-02 | 一筆 SELL 配對 2 個 BUY | 該 SELL 手續費與交易稅只出現一次 |
| FEE-03 | source gross 與 price×qty 有合法尾差（`|diff|≤1`） | 各片段先 `TRUNC(qty×unit_price)`；容許內調最後片段後合計＝來源總額；不動費用；禁止比例／餘額法 |
| FEE-04 | 部分配對賣出（含殘量） | 已配對價金＋未配對殘量價金＝原始價金（經 §7.3）；主明細已配對列不得吃下全額 |
| FEE-05 | 收入含利息 | `income = sell_gross − commission − tax − interest`；息僅第一賣出費用片段 |
| FEE-06 | `|difference| > 1` | 不自動補差；保留截斷結果；`AMOUNT_CONSERVATION_OUT_OF_TOLERANCE`；該筆守恆失敗 |
| REP-01 | 明細輸出 A～W | 23 欄名、欄型別正確 |
| REP-02 | 有 10 筆片段 | 恰好 1 列標題 + 10 列明細；沒有第 12 列總計 |
| REP-03 | 無資料 | 只有表頭；沒有 `查無資料` 資料列 |
| REP-04 | 尚未賣出 | 賣方欄與損益均空白，而不是文字 `-` |
| REP-05 | 不含 Excel | Python 可獨立輸出、數值已計算 |
| REP-06 | 來源有可疑公式文字 | 當純文字，不插入可執行 Excel 公式 |
| REP-07 | 檔案同秒輸出 | 不覆寫既有檔案，附加唯一流水號 |
| AUD-01 | 阻擋性例外 | 正式版不可成功；`--allow-partial` DRAFT+例外 |
| AUD-02 | SQLite 備份與還原 | 可 `integrity_check` 並核對交易筆數／配對結果 |
| AUD-03 | 重新執行同版本 FIFO | 配對結果可重現、舊 run 不遭覆寫；新 run 寫入 `fifo_v3_two_pass_same_day_reconcile` 且 fingerprint 含 source_order／帳戶等 |
| AUD-04 | 未配對賣出殘量 | 配套明細標 `UNMATCHED_SELL`；exceptions／audit 含 matched/unmatched qty／gross；未配對無虛構損益 |
| AUD-05 | 部分配對 W 備註 | 第一片段註記費用全額落點與殘量；本列損益非完整原始交易損益 |
| AUD-06 | 價金超容許差 | exceptions／audit 含 `AMOUNT_CONSERVATION_OUT_OF_TOLERANCE` 必填欄；守恆表輸出原始／截斷合計／difference／調整／最終／逐筆結果 |
| ANN-01 | 歸屬年＝BUY 年 | 列之買入日曆年＝`--year`；不受 SELL 年單獨決定歸屬 |
| ANN-02 | 截止日投影 | 2025 買、部分 2025 賣、其餘 2026 賣 → `as_of=2025-12-31` 僅見已結清片段＋未結清；2026 賣不視為 2025 年底已結清 |
| ANN-03 | 禁止先篩再配 | 測試／實作不得以「先濾買入年交易再 FIFO」產生年報 |
| ANN-04 | 歸檔投影≡截止日 FIFO | TEST_ONLY 隔離：as-of 過濾歸檔 allocation 之投影，與「僅用 ≤as_of 交易執行 FIFO」結果等價；**僅測試可跑 FIFO**，正式 `report annual` 路徑不得呼叫 FIFO |
| ANN-05 | 跨年 SELL 費用落點 | as-of 片段集合下買／賣費用落點符合 §7；與全歷史投影後年過濾之差異須被測試鎖定為截止日語意 |
| ANN-06 | 年底未售數量／成本 | unsold 股數與成本守恆可獨立核對 |
| ANN-07 | 同日 Two-Pass | 年報列不改變 `SAME_DAY_RECONCILED`／Pass 語意 |
| ANN-08 | 多帳戶隔離 | 兩帳戶同代號不互相消耗；合併輸出可追溯帳戶 |
| ANN-09 | 多幣別摘要 | 各幣別分開合計；無匯率不得跨幣別加總 |
| ANN-10 | 過期／缺失 run | fingerprint 不符或無 run → 拒絕；訊息含建議配對更新 |
| ANN-11 | 不回退舊 run | 最新 run 無效時不得改用較舊 run 出表 |
| ANN-12 | blocking 截止日語意 | 截止日後問題不無條件汙染歷史年；無法判定則保守阻擋；**完整模式**擋適用 blocking |
| ANN-13 | 讀取一致性 | 指紋檢查與投影使用同一資料快照 |
| ANN-14 | 不呼叫 FIFO 引擎 | 年報程式路徑不得 import／呼叫 `run_fifo`／`match_fifo_for_account`（契約測／靜態或注入哨兵） |
| ANN-15 | 零 DB 寫入 | 匯出前後 trades／allocations／runs／issues／report_runs 計數與指紋不變 |
| ANN-16 | 重複匯出 | 兩次成功匯出不新增 `AllocationRun` |
| ANN-17 | `report detail` 回歸 | 既有 detail 行為與 DRAFT 契約不被年報改動 |
| ANN-18 | 未結清儲存格留白 | 賣方／損益／報酬率為 Excel 真正空白，非 0／字串 |
| ANN-19 | 無該年列 | 僅明細表頭（可加空摘要）；不造假資料列 |
| ANN-20 | 非法 as_of／未來年 | 拒絕匯出 |
| ANN-21 | 年報 `--allow-partial` | 完整模式仍擋適用 blocking；部分模式產 DRAFT＋FIFO例外明細、保留正常配對／未售；未配對 SELL 不虛構買入年；過期／缺失 run 仍拒；零寫入／不呼叫 FIFO |
| SH-01 | 單股單筆買賣 | 指定代號回傳該買賣交易；可關聯 FIFO allocation |
| SH-05 | 跨年度 | 同代號跨年交易皆回傳（不依買入年先篩） |
| SH-06 | 跨券商 | 同代號不同券商帳戶交易皆回傳且可追溯 broker |
| SH-07 | 跨帳戶 | 同代號多帳戶整合顯示；不合併為跨戶配對 |
| SH-16 | 前導零 | `0050` 等代號字串完整保留 |
| SH-17 | 名稱搜尋 | 以 name 子字串命中對應代號 |
| SH-18 | 同名歧義 | 多名對應多代號時 `is_ambiguous=True` |
| SH-20 | 去重 | 交易集合內 `trade_id` 唯一；不因 FIFO 一對多而重複 |
| SH-29 | 空資料 | 無符合代號／名稱 → 空結果 |
| SH-31 | 不重跑 FIFO | 查詢路徑不呼叫 `run_fifo`／`match_fifo_for_account` |
| SH-32 | 零寫入 | 查詢前後 trades／allocations／runs／issues 計數與指紋不變 |
| SH-02 | 單股多次／跨年買賣 | 全歷史明細含跨年已結清與未結清；不依買入年先篩 |
| SH-03 | 一買多賣 | 買費僅首片段；各賣片段損益可核對 |
| SH-04 | 多買一賣 | 賣費／稅僅賣出首片段；剩餘買進未結清留白 |
| SH-08 | 部分結清剩餘成本 | 已配對片段有損益；剩餘片段保留成本、損益留白 |
| SH-09 | Opening Lot | 經核准 opening 可進入已結清／未結清明細並可追溯 lot id |
| SH-10 | 未配對賣出／Allow Partial | 完整模式擋；partial 產 DRAFT＋例外；不虛構買入成本 |
| SH-11 | 財務一致性 | 股數／成本／收入／費用／損益與投影公式一致 |
| SH-12 | Run 有效性 | 缺 run／過期 fingerprint／版本不符 → 拒絕（即使 partial） |
| SH-13 | 多幣別摘要 | 各幣別分開合計；無匯率不得跨幣別加總 |
| SH-14 | 跨帳戶隔離 | 同代號兩帳戶不互相消耗；合併顯示可追溯帳戶 |
| SH-15 | 摘要≡明細 | 個股／幣別摘要可由明細重算一致 |
| SH-19 | 顯示名稱回退 | 主檔有效名 → 交易推導名 → 代號 |
| SH-21 | allocation_runs 追溯 | 結果含 `run_id`／`account_id`／`status`／版本／指紋（IDCR-N01） |
| SH-22 | 非空 issues 正向 | allow-partial 路徑可回傳非空例外（IDCR-N02） |
| SH-23 | Stage3 不呼叫 FIFO | 報表核心路徑不呼叫 `run_fifo`／`match_fifo_for_account` |
| SH-24 | Stage3 零寫入 | 報表前後內容指紋不變 |
| SH-25 | 多股／全部有交易 | 可查多股或全部有交易代號；主檔-only 無交易不造假列（IDCR-S2-N04） |
| SH-26 | per_stock 分檔 | 預設每股一本；工作表含摘要／原始／已結清／未結清／例外 |
| SH-27 | merged 分 Sheet | 合併一本；每股票一 Sheet＋彙總／原始／例外；不遺漏代號 |
| SH-28 | Excel≡Stage3 | 明細成本／收入／損益與 `build_stock_report` 一致 |
| SH-30 | 未結清留白 | 損益／收入／賣出欄 `data_type` 為空，不得為 0 |
| SH-33 | Allow Partial DRAFT | 檔名含 DRAFT；例外 Sheet 有列；完整模式仍擋 |
| SH-34 | 前導零文字 | Excel 代號欄為文字且保留 `0050` |
| SH-35 | 防覆寫 | 同目錄連續匯出不覆蓋舊檔 |
| SH-36 | 匯出零寫入／不 FIFO | 匯出路徑不呼叫 FIFO；DB 指紋不變 |
| SH-37 | 多幣別呈現 | 摘要分幣別列；不得出現跨幣別合計列 |
| SH-38 | CLI 代號選股 | `report stock --symbol` 單／多股匯出；保留前導零 |
| SH-39 | CLI 名稱／歧義／空 | `--name` 唯一命中可匯出；歧義拒絕並列代號；無命中明確錯誤 |
| SH-40 | CLI 全部有交易 | `--all-symbols` 匯出全部有交易代號 |
| SH-41 | CLI 雙布局 | 預設 `per_stock`；`--layout merged` 合併一本 |
| SH-42 | CLI Allow Partial | `--allow-partial` 產 DRAFT；完整模式仍擋適用 blocking |
| SH-43 | 選單選項 10 | workflow menu 新增 10；保留 0～9；取消／錯誤輸入可退回 |
| SH-44 | CLI 隔離閘 | 正式 reserved `trading.db` 路徑拒絕；開發預設為 `data/uat/tw_dev.db` |
| SH-45 | CLI 零寫入／不 FIFO | 匯出路徑不呼叫 FIFO；DB 指紋不變；既有 report annual／detail 不受影響 |

> Stage 1：SH-01／05～07／16～18／20／29／31／32。Stage 3：SH-02～04／08～15／19／21～25。Stage 4：SH-26～28／30／33～37。Stage 5：SH-38～45。其餘屬後續 Stage，**不得**標 PASS。

### 12.1 必要測試隔離

- 單元與整合測試使用 `tmp_path` 的臨時 SQLite 與合成交易資料，不使用真實帳戶或原始附件提交到 Git。
- 原始提供的附件可於本機進行**手動驗收**；不要上傳或嵌入公開測試 fixtures。
- 比對報表時不可只檢查數值；還要檢查 `cell.data_type`、日期格式、股票代號、空白與「不存在合計列」。

## 13. Cursor Agent 實作順序與完成定義

### Milestone A — DB + Import

1. 建立 PRD／SPEC 對應的專案目錄與 `pyproject.toml`。
2. Alembic migration 建好完整 schema 和約束；能初始化、備份、檢查 DB。
3. Parser/Normalizer 及 profile 匯入完成；以附件進行 65 筆交易的手動驗收。
4. `pytest` 覆蓋基本格式、去重、錯誤回滾、Decimal 與來源追溯。

### Milestone B — FIFO

1. 先以純函式完成 FIFO 配對，測試一買多賣與一賣多買。
2. 明確處理來源次序不足、期初庫存及未匹配；不能偷偷補庫存。
3. 加入版本化 `allocation_runs` 與原子入庫及全部守恆測試。

### Milestone C — Detail Report

1. `detail_projector` 產生 23 欄 `DetailRow`，一次性費用落點穩定。
2. 新建 XLSX，不讀舊 Excel 統計表作為輸出底稿。
3. 列數／數值型別／日期型別／不含合計列／報表雜湊／例外報告通過。
4. 實際可透過 CLI 一次處理「匯入 → 配對 → 報表」；錯誤回滾或產 DRAFT。

### Milestone C2 — Annual FIFO Detail（FR-12 Stage 1；CLOSED WITH NOTES）

1. 有效最新 `AllocationRun` 檢查（指紋／版本／完整性／適用 blocking）。
2. 截止日 allocation 過濾、未售重建、既有 `project_detail_rows`、買入年過濾。
3. 明細＋摘要同一 XLSX；`report annual` CLI（含 `--allow-partial`）；完全零 DB 寫入；不呼叫 FIFO。
4. ANN-01～ANN-21 與既有 REP／FIFO 回歸；等價性僅 TEST_ONLY。交付見 PR #24／`06ea676`。

### Milestone C3 — Annual Report Menu（FR-12 Stage 2；CLOSED WITH NOTES）

（已交付；見 §9.1／TDD_STATUS。）

### Milestone C4 — Individual Stock History Query（FR-13 Stage 1）

1. 凍結／登錄 FR-13 與 §9.2 Stage 1 契約（本節）。
2. 實作唯讀 `stock_history_query`：代號／名稱解析、全歷史跨帳戶交易、FIFO 連結分離集合、issues／無 FIFO 連結中性標示、AllocationRun 追溯、零寫入／不呼叫 FIFO。
3. SH-01／05／06／07／16／17／18／20／29／31／32 與既有回歸。
4. **不** Migration、不 Excel、不 CLI 選單、不存取正式 DB。

### Milestone C5 — Stock Master（FR-13 Stage 2；Candidate LOCKED＠`d73f932`）

見 §9.2.4。`stock_id` 自然主鍵；邏輯關聯 `trades.symbol`；Alembic `c3d4e5f6a7b8`＋Disposable DB；獨立 Upsert；報表唯讀。Formal DB Migration **未授權**。

### Milestone C6 — Individual Stock Report Core（FR-13 Stage 3；Candidate LOCKED＠`89d193a`）

見 §9.2.5／TDD_STATUS §1.56～1.58。

### Milestone C7 — Individual Stock Excel Export（FR-13 Stage 4；Candidate LOCKED＠`86c7cb1`）

見 §9.2.6／TDD_STATUS §1.59～1.61。Independent CR **PASS WITH NOTES**；Owner Excel Preview **ACCEPTED**。

### Milestone C8 — Individual Stock CLI（FR-13 Stage 5；Candidate LOCKED＠`6f12fb9`）

見 §9.2.7／§10.6／TDD_STATUS §1.62～1.64。`report stock`＋workflow menu 選項 10；重用 Stage 1～4 API；**不**重算財務／FIFO；**不**改 Excel 布局。Independent CR **PASS WITH NOTES**。Stage 6 Owner UAT **PASS**；FR-13 Final Acceptance **ACCEPT**；Merge **`ea16138`**（§1.73）。

### Milestone C9 — Complex Brokerage（FR-14；CLOSED WITH NOTES；見 §9.3／TDD_STATUS §1.102）

FR-14 母功能＝**CLOSED WITH NOTES**。Accepted Candidate **`6e41b15`**；PR #28 **MERGED**（Merge **`c844a13`**；master CI **`47964396375` SUCCESS**）。Stage 1＝**LOCKED**；Stage 2～6＝**CLOSED WITH NOTES**（Accepted **`763f8c6`**／**`55a15bc`**／**`bb79782`**／**`3298041`**／**`6e41b15`**；Failed／原 Stage 6 Candidate **`d5c036d`** 史保留）。Owner UAT **PASS WITH NOTES**；Final Acceptance **ACCEPTED**。正式 Migration／正式 CB DB 啟用 **另案**。台股 DB Incident **CLOSED WITH NOTES**（VP-TR-008＝PASS）。

### Milestone D（P1）— Stats / UI

1. 與明細完全分開的 stats projector／stats.xlsx。
2. 如需 GUI，加入 Streamlit 本機 UI，不改變核心領域模型。

**Done Definition**：P0 所有測試通過、同資料重跑不重複入庫、FIFO 數量與來源費用守恆、明細無合計列且全列符合型別、重要異常清楚報告、原始檔未修改、離線免費可執行。Agent 在開始 coding 前應先列出未決政策並將不可判定情境安全列例外。FR-12 Stage 1 另須滿足 §9.1／ANN 矩陣與零寫入／不呼叫 FIFO。

交付至 `master` 時另須遵守 [`docs/DEVELOPMENT_WORKFLOW.md`](../DEVELOPMENT_WORKFLOW.md)：TDD／本機 REGRESSION、GitHub CI（`.github/workflows/pytest.yml`）、Code Review、適用時的人工 UAT，以及使用者明確授權後才 Merge。技術 Done ≠ 流程完成。

## 14. 風險與明確限制

- 本次範例交易來源包含早於該批買進的賣出；若使用者尚未提供歷史持倉，正確結果可能是**部分未匹配**，不是程式錯誤。
- 明細參考舊檔 A～W，但**不承諾保留舊 Excel 公式／最後兩列加總**；此次重做的要求正是移除統計混入明細的設計。
- 費用不拆分可造成個別已售片段的損益分布與一般成本攤提法不同；本系統嚴格依使用者自訂對帳規則，並在 audit 保留解釋。
- 台幣不同券商可能有不同成交額與費用尾差；需要 profile + 明確政策，不能只靠 `price * quantity` 猜所有交易。
- Python 計算後輸出 Excel 數值時，需要測試 Excel 格式所能表示的有效精度；**來源 Decimal 字串及精確稽核值仍在 DB**。

## 15. 官方文件

- SQLite：https://www.sqlite.org/about.html
- SQLite 使用情境：https://www.sqlite.org/whentouse.html
- SQLAlchemy SQLite：https://docs.sqlalchemy.org/en/20/dialects/sqlite.html
- Alembic：https://alembic.sqlalchemy.org/
- python-calamine：https://pypi.org/project/python-calamine/
- openpyxl：https://openpyxl.readthedocs.io/
- uv：https://docs.astral.sh/uv/
- pytest：https://docs.pytest.org/

## 16. 品質開發流程（引用）

端到端品質流程、Agent 權限邊界、CI／UAT／Merge 條件見：

- [`docs/DEVELOPMENT_WORKFLOW.md`](../DEVELOPMENT_WORKFLOW.md)
- 測試方法：[`docs/test/TDD.md`](../test/TDD.md)
- 實際測試證據：[`docs/test/TDD_STATUS.md`](../test/TDD_STATUS.md)
- CI 實際設定：[`.github/workflows/pytest.yml`](../../.github/workflows/pytest.yml)

本 SPEC 的驗證矩陣（§12）與財務契約仍為技術驗收依據；流程文件只規定交付閘門，**不**修改 FIFO／費用／報表計算規則。

> 本檔為生效中的技術／財務契約；實作與驗證證據見程式碼與 `docs/test/TDD_STATUS.md`。未確認的券商交易規則不應被 Agent 擅自當成既定財務事實。
