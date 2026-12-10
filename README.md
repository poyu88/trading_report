# trading_report

本機股票交易正規化、FIFO 配對與明細報表系統（Database-first）。

## 環境

- Python 3.11+
- 套件管理：`uv`（勿用 pip／poetry）

先切換到本專案根目錄（含 `pyproject.toml` 的目錄；例如本機 clone 後的 `trading_report` 資料夾），再執行：

```powershell
uv sync
uv run pytest
```

## 使用方式

### 1. 準備來源檔

把券商匯出檔放到 `input/`（真實對帳單勿提交至 Git），例如：

```powershell
Copy-Item ".\來源檔.xls" ".\input\statement.xls"
```

### 1.1 正式台股日常操作（Owner）

正式庫：`data/trading.db`。來源目錄：`input/`。輸出目錄：`output/`。  
必須在子命令**之前**加上 `--production`。未加此旗標時，正式庫寫入會被拒絕。

正式空庫已存在，日常使用不必再執行 `db init`。`db init` 僅在庫檔缺失或需升級 schema 時使用。  
匯入前先確認 `input/` 根目錄沒有測試樣本；`TEST_ONLY` 僅供隔離測試。  
同一帳戶不要重複匯入重疊的年度／月份／全歷史帳單。  
若有期初部位，須先準備有成本、日期、帳戶、股票與數量的經核准期初資料。  
日後不要直接使用 Alembic 操作正式庫。  
正式使用前須完成本輪 Closeout（審查、Owner 驗收與 Merge 授權）。

帳戶：批次未設定各券商 `default_accounts` 時，使用字面帳戶標籤 `default`。已明確設定或指令指定的帳戶不會被改寫。

```powershell
# 互動選單（正式台股選 1；正式複委託選 2）
# 產品選單依所選產品檢查各自正式庫；台股庫缺失不阻止進入複委託。
# 台股選單的 0 會離開程式；複委託選單的 0 返回產品選擇。
# 正式複委託報表預設輸出至 output/，不自動導向歷史 UAT 目錄。
# 正式模式不提供私人測試 Sample 快捷匯入。
uv run python -m backend.cli --production workflow menu

# 僅在正式庫缺失或需升級 schema 時使用；既有空庫不必重跑
uv run python -m backend.cli --production db init

# Preview（不入庫）／Apply
uv run python -m backend.cli import preview --file "input\statement.xls" --profile statement_html_v1
uv run python -m backend.cli --production import apply --file "input\statement.xls" --broker "群益" --account "default" --profile statement_html_v1

# 批次 Preview → 確認 → Apply
uv run python -m backend.cli --production workflow apply-batch --input-dir input

# FIFO 配對
uv run python -m backend.cli --production match fifo --account "default"

# 標準 CSV 匯出
uv run python -m backend.cli --production export trades --account "default" --output "output\trades.csv"

# 年度／個股／明細報表
uv run python -m backend.cli --production report annual --year 2024 --all-accounts --output-dir output
uv run python -m backend.cli --production report stock --all-symbols --output-dir output
uv run python -m backend.cli --production report detail --account "default" --output-dir output

# 備份正式庫
uv run python -m backend.cli --production db backup --output-dir data/backups
```

### 1.2 正式複委託日常操作（Owner）

正式庫：`data/complex_brokerage.db`。與台股 `data/trading.db` 分開。  
必須在子命令**之前**加上 `--production`。未加此旗標時，正式複委託庫寫入會被拒絕。  
正式複委託空庫若已存在，日常使用不必再執行 `cb db init`。  
帳戶未另行指定時，使用字面帳戶標籤 `default`。  
正式複委託選單預設輸出至 `output/`。正式模式請手動指定來源檔，不提供私人測試 Sample 快捷匯入。開發模式仍保留原快捷選項與既有 UAT 預設輸出。

```powershell
# 初始化正式複委託 schema（已存在則升級至最新 migration；不會匯入交易）
uv run python -m backend.cli --production cb db init

# Preview（不入庫）／Apply
uv run python -m backend.cli --production cb import preview --file "input\statement.xlsx"
uv run python -m backend.cli --production cb import apply --file "input\statement.xlsx" --broker "永豐複委託" --account "default"

# FIFO 配對
uv run python -m backend.cli --production cb match fifo --broker "永豐複委託" --account "default"

# 財務預覽／年度／個股報表
uv run python -m backend.cli --production cb report finance --broker "永豐複委託" --account "default"
uv run python -m backend.cli --production cb report annual --year 2021 --broker "永豐複委託" --account "default" --output-dir output
uv run python -m backend.cli --production cb report stock --broker "永豐複委託" --account "default" --output-dir output
```

### 2. 標準流程（匯入 → 配對 → 報表）

開發期預設 DB：台股 `data/uat/tw_dev.db`、複委託 `data/uat/complex_brokerage/cb_dev.db`（缺檔才建立；不覆寫既有庫）。一般開發／測試流程不得寫入正式 `data/trading.db`。Owner 正式日常操作請加 `--production`（見上方 §1.1）。開發模式仍拒絕寫入複委託 reserved 路徑 `data/complex_brokerage.db`；正式複委託操作見上方 §1.2。

```powershell
# 一般啟動互動選單（使用開發預設測試 DB）
uv run python -m backend.cli workflow menu

# 初始化開發預設庫（可省略；選單／apply 缺檔時會建立）
uv run python -m backend.cli db init

# （可選）先預覽，不入庫
uv run python -m backend.cli import preview --file "input/statement.xls" --profile statement_html_v1

# 入庫（指定券商與帳戶標籤；預設寫入 tw_dev.db）
uv run python -m backend.cli import apply --file "input/statement.xls" --broker "群益" --account "main" --profile statement_html_v1

# FIFO 買賣配對
uv run python -m backend.cli match fifo --account "main"

# 產出明細報表
# --allow-partial：僅在存在 blocking 例外時產出 DRAFT 檔名；無 blocking 時仍為正式檔名
uv run python -m backend.cli report detail --account "main" --allow-partial --output-dir output
```

輸出會在 `output/`：

- `交易明細_DRAFT_*.xlsx`（僅當有 blocking 且使用 `--allow-partial`）或正式版 `交易明細_*.xlsx`
- 同名的 `_audit.json`、`_exceptions.csv`
- 以及 FIFO 配對／未配對明細、價金費用守恆等配套檔（見 SPEC §8.2.1）

### 2.1 UAT／Agent 驗收（強制隔離）

人工 UAT 或 Agent 驗收**禁止**對正式 `data/trading.db` 寫入。路徑慣例以 [`docs/DEVELOPMENT_WORKFLOW.md`](docs/DEVELOPMENT_WORKFLOW.md) §2.8 為準：

| 類型 | 路徑 |
|---|---|
| Excel／稽核／例外／配對與守恆報表 | `output/uat_<主題>/` |
| SQLite 測試副本 | `data/uat/<主題>/` 或 `data/uat_<主題>.db` |

隔離 `--db` **必須事先建立**，並已備妥本次驗收所需測試資料；下列指令**不會**自動建立空庫或匯入資料。

建立隔離資料庫時：

- **優先**使用 SQLite Backup API（例如 `uv run python -m backend.cli db backup …`，或程式內 `sqlite3.Connection.backup()`／同等一致性快照）自正式庫產出副本。
- 資料庫正在使用 **WAL** 模式時，**不得**直接複製單一 `.db` 檔作為可靠備份。
- 完成備份後應確認完整性（如 `PRAGMA integrity_check`），再於**隔離副本**執行 UAT；禁止對正式 `data/trading.db` 寫入。

```powershell
# 前置：已用 Backup API 產出 data/uat/example/copy.db（含帳戶／交易等測資；已做 integrity check）
# 範例：隔離副本上配對與報表
uv run python -m backend.cli match fifo --account "main" --db data/uat/example/copy.db
# --allow-partial 不保證一定是 DRAFT；僅在有 blocking 時檔名含 DRAFT
uv run python -m backend.cli report detail --account "main" --allow-partial --output-dir output/uat_example --db data/uat/example/copy.db
```

### 3. 常用輔助指令

```powershell
# 看稽核／例外摘要
uv run python -m backend.cli --production audit --account "default"

# 備份正式資料庫
uv run python -m backend.cli --production db backup --output-dir data/backups
```

### 3.1 B1-A 批次操作（互動選單／掃描／批次套用）

```powershell
# 單一啟動：互動主選單（預設來源 input、輸出 output；需隔離 DB）
# 確認僅接受 y/Y/n/N；選檔為單一數字或逗號多選（例 1,3,5；不支援空白分隔）；
# 選單以 0 返回；檔名匯出自動落到設定之 output/（不寫入 Repo 根目錄）
uv run python -m backend.cli --db "data\uat\b1a\trading.db" workflow menu

# 掃描 input 根目錄（預設不遞迴；排除 imported/review/failed/TEST_ONLY）
uv run python -m backend.cli workflow scan --input-dir input --json

# 批次 Preview → 輸入 y/Y 確認（或 n/N 取消；非互動可用 --yes）→ Apply → 歸檔
# 逐檔依 Profile 建議券商；帳戶優先讀私人預設（data/user_workflow_settings.json，勿提交）
$env:TRADING_SOURCE_ARCHIVE_DIR = "data\uat\b1a\archive"
$env:TRADING_WORKFLOW_SETTINGS_PATH = "data\uat\b1a\user_workflow_settings.json"
uv run python -m backend.cli --db "data\uat\b1a\trading.db" workflow apply-batch --input-dir "data\uat\b1a\input"
```

操作重點：

- 每個檔案獨立 Profile／建議券商／目標帳戶；**不得**把單一全域券商硬套到不同券商報表。
- `--broker` + `--account` 僅覆寫該券商；混合券商禁止無範圍全域 `--account`。
- 沒有可信預設帳戶時會跳過並要求人工確認（選單可設定各券商預設帳戶）。
- `apply-batch` 一律先 Preview；確認後才寫入。來源在 Preview 後變更會跳過該檔。
- 拒絕以正式 `data/trading.db` 作為批次寫入目標。
- `auto_move_success=false` 時標記 `SKIPPED_BY_SETTING`（成功退出、原檔保留）；真正歸檔失敗或 ERROR／跳過時 Exit ≠ 0。
- 成功→`input/imported/<券商>/`；部分成功→`review`；全錯→`failed`。預設**不**依年月分子目錄。
- Source Archive（稽核）與 imported/review/failed（操作分類）分開。

### 3.2 標準交易 CSV 匯出／模板／重新匯入（`standard_trade_csv_v1`）

```powershell
# 空白模板（表頭固定；無私人資料）
uv run python -m backend.cli export template --output "output\uat_example\standard_template.csv"

# 自隔離 DB 匯出既有交易（列標記 REFERENCE；不寫入 DB）
uv run python -m backend.cli --db "data\uat\example\copy.db" export trades --account "main" --output "output\uat_example\trades.csv"

# 人工填 ADD 後 Preview／Apply（勿對正式 trading.db）
$env:TRADING_SOURCE_ARCHIVE_DIR = "data\uat\example\archive"
uv run python -m backend.cli import preview --file "output\uat_example\filled.csv" --profile standard_trade_csv_v1
uv run python -m backend.cli --db "data\uat\example\target.db" import apply --file "output\uat_example\filled.csv" --broker "人工" --account "main" --profile standard_trade_csv_v1
```

填寫要點：

- `row_action`：`ADD`＝新增入帳；匯出之既有列為 `REFERENCE`（不會入帳）。缺值且具交易特徵 → 錯誤，不會默認新增。
- 日期 `YYYY-MM-DD`；`side`＝`BUY`／`SELL`；`trade_type`＝`CASH`／`DAY_TRADE`。
- Excel：用「資料 → 從文字／CSV」匯入，**股票代號欄設為文字**以保留如 `0050` 前導零；勿直接雙擊開啟。
- 空欄表示無值；勿把缺費用／缺淨收付一律填成 0 後冒充來源。
- 本輪僅檔案層去重；修改後模板再次 Apply 前請確認本次 ADD 範圍（跨檔去重見 VP-TR-009 PENDING）。

### 3.1 玉山證券真 XLSX（`esun_xlsx_v1`）

```powershell
# 僅預覽（不入庫；建議先核對 65 筆類型驗證與來源合計）
uv run python -m backend.cli import preview --file "input\esun.xlsx" --profile esun_xlsx_v1

# 若確認後要入庫：請指定隔離／測試 DB，勿直接寫入正式 data/trading.db，除非你已備份並知情
uv run python -m backend.cli import apply --file "input\esun.xlsx" --broker "玉山" --account "main" --profile esun_xlsx_v1 --db data/uat/esun/tmp.db

# 配對（現沖僅同日 DAY_TRADE pool；與解析錯誤分開看 exceptions）
uv run python -m backend.cli match fifo --account "main" --db data/uat/esun/tmp.db
```

玉山格式重點：

- 日期列繼承、成交列下一列為股票代號（來源可能為負數，正規化為正整數字串）。
- `side`＝BUY／SELL；`trade_type`＝CASH（現股）／DAY_TRADE（現沖）。四種交易類型皆可入庫。
- 現沖僅在同日、同帳戶、同股票的 DAY_TRADE pool 內 FIFO（同日無序含先賣後買）；**不**消耗普通現股持倉。
- **CASH（Two-Pass；以 [`docs/spec/SPEC.md`](docs/spec/SPEC.md) 為準）**：
  - **Pass 1**：開盤前庫存優先沖減當日全部 CASH SELL，再將當日 CASH BUY 入庫；Pass 1 **不**用當日 BUY 解套當日 SELL（`match_type=STANDARD_FIFO`）。
  - **Pass 2**：僅以該日尚未消耗的相容 CASH BUY lot，補沖仍有未配數量的 CASH SELL（`match_type=SAME_DAY_RECONCILED`）。
  - **禁止跨日**自動補沖；禁止造負庫存；**不得**將 CASH 自動重新分類為 `DAY_TRADE`。
  - 僅明確標記之 `DAY_TRADE` 走現沖 pool；與 CASH lot **互不消耗**。
- `YYYY/MM/DD 小計` 與頁尾說明排除；preview 會帶 `source_reconciliation`。
- **來源核對**：只把四種已支援類型（現股／現沖）的筆數與價金／手續費／交易稅合計對照頁尾；融資等未支援列會成例外且**不計入**核對。參考檔僅有四種時應 `matched=true`；頁尾含未支援時預期 `matched=false`。

### 注意事項

- 群益這份檔有「賣出早於本批買進」的部位，**正式報表會被擋**；目前請用 `--allow-partial` 產 DRAFT，或之後補核准的期初庫存再產正式版。
- 同一檔、同一帳戶重跑 `import apply` 不會重複入帳。
- `--account "main"` 只是帳戶標籤，之後查詢／配對／報表都要用同一個標籤。
- 真實對帳單與正式 `data/trading.db` 預設不納入 Git。
- 測資分層：日常／公開 CI 用合成或公開安全 fixture；經授權之 Golden／REAL_DERIVED 私人驗收須符合 Private Fixture Gate 與隔離路徑；正式 DB／正式報表非一般自動化測試可寫入目標（見 [`docs/DEVELOPMENT_WORKFLOW.md`](docs/DEVELOPMENT_WORKFLOW.md) §2.2.1）。

## 原則

- SQLite 為唯一交易事實來源；Excel 僅為可重建投影。
- 明細報表只有表頭＋明細列，**不含合計列**。
- 原始交易不因 FIFO 拆單而修改；費用不分攤，報表第一片段落點。

## 開發流程

功能開發與 Bug 修復請遵循 [`docs/DEVELOPMENT_WORKFLOW.md`](docs/DEVELOPMENT_WORKFLOW.md)
（PRD／SPEC → TDD → Commit → Push → PR → GitHub CI → Review → UAT → Merge）。

Agent 入口與禁令摘要：[`AGENTS.md`](AGENTS.md)。
工程治理版本：[`STANDARDS_VERSION.md`](STANDARDS_VERSION.md)（採用母版 `v1.1.0`／`1.1.0-template`）。

- 測試方法：[`docs/test/TDD.md`](docs/test/TDD.md)
- 需求／規格：[`docs/prd/PRD.md`](docs/prd/PRD.md)、[`docs/spec/SPEC.md`](docs/spec/SPEC.md)
- 程式風格：[`docs/CODING_STANDARDS.md`](docs/CODING_STANDARDS.md)
- 驗收誠信／四態：[`docs/AGENT_INTEGRITY.md`](docs/AGENT_INTEGRITY.md)
- 待驗證登記：[`docs/test/PENDING_DATA_VALIDATION.md`](docs/test/PENDING_DATA_VALIDATION.md)
- 本機 pytest 通過 ≠ GitHub CI Success ≠ 人工 UAT 通過。
- 工程驗收四態：`PASS`｜`FAIL`｜`PENDING`｜`N/A`；`NOT_ADOPTED` ≠ `N/A`。

## 證據與歷史文件索引

| 文件 | 用途 |
|---|---|
| [`docs/test/TDD_STATUS.md`](docs/test/TDD_STATUS.md) | 實際測試／Commit／REGRESSION 證據 |
| [`docs/test/PENDING_DATA_VALIDATION.md`](docs/test/PENDING_DATA_VALIDATION.md) | 待驗證事項（資料＋工程治理 PENDING） |
| [`docs/test/PR7_FIFO_UAT.md`](docs/test/PR7_FIFO_UAT.md) | PR #7 副本 UAT 摘要（歷史證據） |
| [`docs/test/RCA_esun_fifo_finance.md`](docs/test/RCA_esun_fifo_finance.md) | 玉山財務 RCA（歷史快照；契約以現行 SPEC 為準） |
| [`docs/test/RCA_capital_fifo_finance.md`](docs/test/RCA_capital_fifo_finance.md) | 群益財務 RCA（歷史快照） |
| [`docs/audit/CODING_STANDARDS_ALIGNMENT.md`](docs/audit/CODING_STANDARDS_ALIGNMENT.md) | Coding Standards 對齊稽核紀錄 |
| [`docs/BACKUP_AND_ARTIFACT_POLICY.md`](docs/BACKUP_AND_ARTIFACT_POLICY.md) | 備份與產物分類政策 |
