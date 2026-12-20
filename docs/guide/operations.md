# 產品操作手冊

以下章節沿用原操作手冊編號。[回專案入口](../../README.md)。

<a id="section-1"></a>

## 1. 專案簡介

### 設計目的

將券商對帳單／成交匯出檔正規化為標準交易，存入 SQLite，以 FIFO 完成買賣配對與財務投影，並匯出可稽核的 Excel／CSV 報表。

### 適用範圍

| 產品 | 市場／交易型態 | 正式 DB |
|---|---|---|
| 台股（TW） | 現股、現沖、融資（MARGIN）等已支援類型 | `data/trading.db` |
| 複委託（CB） | 海外複委託成交（八費／多幣別） | `data/complex_brokerage.db` |

### 不在範圍（現行）

- 雲端服務、即時行情、K 線視覺化（Future／DEFERRED）
- 融券等尚未映射之交易類型（列例外，不自行擴張）
- GUI／Streamlit 正式產品介面（可選 P1，未作為 Production 入口）
- 跨產品共用同一正式 DB

### 核心原則

- SQLite 為唯一交易事實來源；Excel／CSV 僅為可重建投影。
- 原始交易不因 FIFO 拆單而修改；費用不分攤（報表第一片段落點）。
- 明細報表以表頭＋明細列為主；統計摘要獨立工作表（契約以 SPEC 為準）。
- 正式／開發路徑嚴格隔離；未加 `--production` 不得寫入正式 reserved 路徑。

---

<a id="section-2"></a>

## 2. 產品架構（台股 TW／複委託 CB）

兩產品**獨立資料庫、獨立 schema／migration、獨立財務契約**；共用 FIFO 核心演算法概念，但**不得跨庫讀寫**。

```text
┌─────────────────────┐     ┌──────────────────────────┐
│ 台股 TW             │     │ 複委託 CB                │
│ CLI：workflow /     │     │ CLI：cb …                │
│ import / match /    │     │ import / match / report  │
│ report …            │     │                          │
│ DB：trading.db      │     │ DB：complex_brokerage.db │
│ 費稅：手續費／稅／  │     │ 八費：手續費、交易稅、  │
│ 利息／融資本金等    │     │ 印花稅、交所稅、匯費、  │
│                     │     │ 管理費、服務費、交易徵費 │
└─────────────────────┘     └──────────────────────────┘
            │                           │
            └───────────┬───────────────┘
                        ▼
              共用概念：正規化 → FIFO → 投影 → Excel
              （實作與契約仍分產品線）
```

| 項目 | 台股 TW | 複委託 CB |
|---|---|---|
| 正式入口 | `workflow menu`（產品選 1） | 同選單產品選 2；或 `cb …` |
| 正式 DB | `data/trading.db` | `data/complex_brokerage.db` |
| 開發預設 DB | `data/uat/tw_dev.db` | `data/uat/complex_brokerage/cb_dev.db` |
| Migration | `alembic` | `alembic_cb` |
| 交易類型 | CASH／DAY_TRADE／MARGIN 等 | 複委託成交（產品契約見 SPEC §9.3） |
| 報表 | 明細／年度／個股（FR-12／13／15） | 財務預覽／年度／個股（FR-14） |

---

<a id="section-3"></a>

## 3. 技術架構、模組與資料流

### 技術棧

- Python **3.11+**；套件管理僅 **`uv`**（勿用 pip／poetry）
- SQLite + SQLAlchemy；Alembic／Alembic CB
- 金額計算：`Decimal`（禁用 float）
- Excel：openpyxl 等（見 `pyproject.toml`）

### 主要模組（摘要）

| 路徑 | 職責 |
|---|---|
| `backend/cli.py` | 正式／開發 CLI 入口 |
| `backend/ingest/` | 偵測、解析、mapping、正規化、驗證 |
| `backend/db/` | 台股 ORM、session、repositories |
| `backend/services/` | 匯入、FIFO、allocation、財務、報表、備份、workflow |
| `backend/reports/` | 明細／年度／個股 Writer 與投影 |
| `backend/complex_brokerage/` | 複委託獨立 DB、匯入、配對、財務、報表 |
| `configs/profiles/` | 券商／格式 Profile（JSON） |

### 資料流（概念）

```text
input/ 對帳單
  → FileDetector + Profile Parser
  → Normalizer / Validator
  → import preview（不入庫）或 import apply（寫入 trades／raw／批次）
  → match fifo（版本化 AllocationRun）
  → report／export（零或受控寫入；報表路徑不重跑 FIFO）
  → output/ Excel・CSV・audit／exceptions
```

同時：來源 SHA256 → Source Archive；成功操作檔可移至 `input/imported/<券商>/`（台股批次契約；複委託現況見 [Known Limitations](roadmap.md#section-16)）。

---

<a id="section-4"></a>

## 4. 系統需求與環境安裝

### 需求

- Windows 10+（本專案主要操作環境；編碼注意 CP950／UTF-8）
- Python 3.11+
- 已安裝 [`uv`](https://github.com/astral-sh/uv)

### 安裝

於專案根目錄（含 `pyproject.toml`）：

```powershell
uv sync
```

開發依賴與鎖定檔以根目錄 `pyproject.toml`／`uv.lock` 為唯一權威。

### 品質檢查（已採用；工程用）

```powershell
uv sync --locked --dev
uv run --locked ruff check .
uv run --locked pytest -q
```

> Pytest exit 0 ≠ 所有需求／真實資料驗收通過。見 [`docs/AGENT_INTEGRITY.md`](../../docs/AGENT_INTEGRITY.md)。

---

<a id="section-5"></a>

## 5. 專案目錄與正式／開發區分

```text
trading_report/
├── backend/                 # 應用程式
│   ├── cli.py
│   ├── ingest/ services/ reports/ db/ …
│   └── complex_brokerage/   # 複委託產品線
├── configs/profiles/        # 匯入 Profile
├── alembic/ · alembic_cb/   # 各產品 migration
├── docs/                    # PRD／SPEC／流程／TDD／Integrity …
├── tests/                   # 合成／公開安全測資為主
├── data/                    # 私有（勿提交 Git）
│   ├── trading.db           # 台股正式 reserved
│   ├── complex_brokerage.db # 複委託正式 reserved
│   ├── backups/             # 產品備份（≠ 工程永久 Backup Root）
│   ├── source_archive/      # 來源稽核封存
│   └── uat/                 # 開發／UAT 隔離庫
├── input/                   # 待匯入（勿提交真實對帳單）
│   ├── imported/ review/ failed/ TEST_ONLY/ …
├── output/                  # 報表輸出（UAT 用 output/uat_<主題>/）
├── pyproject.toml · uv.lock
└── README.md
```

| 模式 | 旗標／路徑 | 說明 |
|---|---|---|
| **正式** | `--production`（置於子命令**之前**）＋環境變數 `TRADING_REPORT_PRIVATE_ROOT` | 台股／複委託只寫外部根下 `data/trading.db`／`data/complex_brokerage.db`；未設定／無效外部根則失敗，禁止回退開發工作區 |
| **開發** | 不加 `--production` | 預設台股 `data/uat/tw_dev.db`、複委託 `data/uat/complex_brokerage/cb_dev.db`；拒絕寫入正式 reserved |
| **UAT／Agent** | 明示 `--db` 隔離副本 | 禁止對正式 DB 寫入；輸出至 `output/uat_<主題>/` |

私人設定（如 `data/user_workflow_settings.json`）勿提交 Git。

---

<a id="section-6"></a>

## 6. 正式 CLI 啟動與日常使用

> **範圍聲明：** 路徑核對／啟動腳本就緒 **≠** 正式業務 UAT 完成。重新啟動後設定持久化、正式業務 UAT 仍為 **PENDING**（見 §16／Pending）。Agent **不得**代為開啟正式 DB 或寫入正式資料根。

<a id="section-6-1"></a>

### 6.1 正式環境分層（勿混用）

| 層 | 含義 | 公開文件寫法 |
|---|---|---|
| **正式資料根** | `TRADING_REPORT_PRIVATE_ROOT`；含 `data/`／`input/`／`output/` 等契約布局 | **僅**環境變數名稱或相對布局；**禁止**寫入實體絕對路徑 |
| **Release 執行根** | 已驗收程式樹與 venv（與資料根分離） | `%USERPROFILE%\PrivateData\trading_report_release`（通用寫法；**不**綁定特定 OS 帳號） |
| Repository／授權 Workspace | 開發與工程證據 | 依 Workflow／Backup Policy；**不是**正式營運資料根 |

現行 Release 部署資訊（Owner 已確認；**非**完整業務驗收）：

| 項目 | 結果 |
|---|---|
| Release | `v0.1.0`（Pre-release） |
| 新版執行目錄 | `9a4e7fe`（位於上述 Release 執行根之下） |
| Python | 3.11.18 |
| venv | `legacy_venv_e20be31`（位於 Release 執行根） |
| 舊版 `e20be31` | **保留**（並存；不覆蓋） |
| 正式 CLI 啟動 | Owner 已完成 |
| 台股／複委託 DB・input／output（及 CB archive）相對布局 | Owner 已確認正確 |
| 重新啟動後設定持久化 | **PENDING** |
| 正式業務 UAT | **PENDING** |

<a id="section-6-2"></a>

### 6.2 正式啟動腳本（建議日常入口）

啟動模板由 **Release 部署作業**交付（工程證據可暫存於授權 Workspace）；**不**納入本 Repository；Agent **不**新增可執行腳本至 Git。Owner 既有正式資料根之 `launch.ps1`／既有模板**不得**由 Agent 讀取、刪除或改寫。完整版本更新流程見 [§6.6](#section-6-6)。

Owner 已核准操作契約：

1. 將部署作業交付之啟動範本置於**正式資料根**（可命名為 `launch.ps1` 或版本專屬檔名；正式複本勿提交 Git）。
2. 腳本以 `$PSScriptRoot` 自動作為 `TRADING_REPORT_PRIVATE_ROOT`（**永遠**不寫入正式資料實體路徑）。
3. **僅** Process 層注入環境變數；**不**設定 User／Machine 層；**不**需要額外 `.env`。
4. Release 版本更新採**並存**目錄，不覆蓋舊版。

#### 啟動腳本頂部設定（Owner 可編輯）

通用文件建議寫法（不綁定特定 OS 帳號）：

```powershell
$ReleaseRoot = Join-Path $env:USERPROFILE "PrivateData\trading_report_release"
$AppDirName = "9a4e7fe"   # 每次 Release 改為新版目錄名
$VenvRel = "legacy_venv_e20be31\Scripts\python.exe"  # 依已核驗環境調整
$PrivateRoot = $PSScriptRoot  # 永遠自動取得；勿改成正式資料絕對路徑
```

| 變數 | 含義 | 何時修改 |
|---|---|---|
| `$ReleaseRoot` | Release 執行根；預設固定於 `%USERPROFILE%\PrivateData\trading_report_release` | 僅當 Owner **另行選址**時修改 |
| `$AppDirName` | 該次 Release 對應之程式目錄名（例：`9a4e7fe`） | **每次**更新至新版目錄 |
| `$VenvRel` | 相對 `$ReleaseRoot` 之 Python 路徑 | 依新版依賴／已核驗 Python 環境調整；必要時另建新 venv |
| `$PrivateRoot` | 正式資料根 | **永遠** `$PSScriptRoot`；禁止寫入正式資料實體路徑 |

腳本典型行為：Process 層設定 `$env:TRADING_REPORT_PRIVATE_ROOT = $PrivateRoot`，將工作目錄切至 `$ReleaseRoot\$AppDirName` 後執行 `--production` CLI。**不得**要求 Owner 向 Agent 提供 `-ShowContext` 的完整私人路徑輸出。

#### 步驟 1：確認啟動脈絡

在**正式資料根**（`launch.ps1` 所在目錄）執行：

```powershell
.\launch.ps1 -ShowContext
```

建議日常使用獨立 PowerShell 子程序，避免環境變數殘留於既有終端：

```powershell
powershell.exe -NoProfile -File .\launch.ps1 -ShowContext
```

應逐項核對：

| 欄位 | 含義 |
|---|---|
| `TRADING_REPORT_PRIVATE_ROOT` | 應等於腳本所在正式資料根 |
| `AppRoot` | 應指向 Release 執行根下之 `9a4e7fe` |
| `Python` | 應為 Release 執行根下 `legacy_venv_e20be31\Scripts\python.exe` |
| `Python` 版本列 | 應為 3.11.x（已確認 3.11.18） |
| `PRIVATE_ROOT_ENV` | 應為字面 `TRADING_REPORT_PRIVATE_ROOT` |
| `resolve` | 解析成功且指向同一正式資料根 |

#### 步驟 2：啟動正式 CLI

```powershell
.\launch.ps1
```

或：

```powershell
powershell.exe -NoProfile -File .\launch.ps1
```

- 預設進入 `workflow menu`（已含 `--production`）。
- 產品選單：正式台股選 **1**；正式複委託選 **2**。
- 各產品檢查**各自**正式庫；台股庫缺失不阻止進入複委託。
- 正式模式**不**提供私人測試 Sample 快捷匯入。

亦可傳入 CLI 參數（仍走正式模式），例如：`.\launch.ps1 --help`、`.\launch.ps1 cb --help`。

#### 步驟 3：設定台股與複委託路徑

1. 分別進入兩產品選單。
2. 使用選項 **12（顯示完整路徑）** 查看完整路徑。
3. 若 input／output 指向開發工作區，使用選項 **11（設定預設值）** 修正。
4. 再以選項 **12** 回讀確認。
5. 返回產品選擇，核對另一產品。
6. 結束程式並重新啟動，確認設定持久保存（本項目前仍 **PENDING** 證據）。

#### 步驟 4：正確的相對路徑配置

以下均以**正式資料根**（`TRADING_REPORT_PRIVATE_ROOT`）為基準，**不以** Repository 或 Release 執行根為基準：

| 項目 | 台股 | 複委託 |
|---|---|---|
| DB | `data/trading.db` | `data/complex_brokerage.db` |
| input | `input/` | `input/` |
| output | `output/` | `output/` |
| CB archive | 不適用 | `data/cb_source_archive/` |

#### 步驟 5：日常使用與版本回復

- 使用正式啟動腳本操作新版程式；**不**從開發工作區啟動正式 CLI。
- **不**為驗證路徑重新匯入既有交易；**不**執行非必要 Migration。
- 保留舊版程式目錄 `e20be31` 及同一 `legacy_venv_e20be31`。
- 新舊版 DB 相容性未確認前，**不**直接共用同一正式 DB。
- 路徑核對與正式財務／業務驗收分開；後者仍為 PENDING。

<a id="section-6-3"></a>

### 6.3 非互動正式 CLI（進階；仍須已設定外部根）

日常仍建議以正式資料根之 `launch.ps1` 進入選單。若 Owner 在**當前行程**已設定 `TRADING_REPORT_PRIVATE_ROOT`，亦可呼叫 Release 目錄內已核驗之 Python（**勿**使用受限制開發帳號之 Python／開發 venv）。

**相對路徑注意（契約行為）：**

- `--input-dir input`／`--output-dir output`：工作目錄位於 Release 程式樹且解析結果等於該樹預設 `input`／`output` 時，正式模式會**改映射**到外部根下相對布局。
- `--file`／多數單一檔與部分 `--output` 參數：相對路徑依**目前工作目錄**解析，**不會**自動改映射到正式資料根。若工作目錄在 Release 執行樹，裸寫 `input\…`／`output\…` 可能指到錯誤位置。
- 安全寫法：以環境變數組出相對布局（**不**在文件、Diff 或對話中展開正式資料實體路徑）：

```powershell
# 假設目前行程已有 TRADING_REPORT_PRIVATE_ROOT（例如經 launch.ps1 Process 注入）
$root = $env:TRADING_REPORT_PRIVATE_ROOT
if (-not $root) { throw "TRADING_REPORT_PRIVATE_ROOT is not set in this process." }
$file = Join-Path $root "input\statement.xls"
$outCsv = Join-Path $root "output\trades.csv"
$outDir = Join-Path $root "output"
$backupDir = Join-Path $root "data\backups"
```

#### 台股正式常用指令（示意）

正式庫相對布局：`data/trading.db`。日常空庫已存在時不必重跑 `db init`（升級須另案授權）。

```powershell
python -m backend.cli --production db init
python -m backend.cli --production import preview --file $file --profile statement_html_v1
python -m backend.cli --production import apply --file $file --broker "群益" --account "default" --profile statement_html_v1
python -m backend.cli --production workflow apply-batch --input-dir input
python -m backend.cli --production match fifo --account "default"
python -m backend.cli --production export trades --account "default" --output $outCsv
python -m backend.cli --production report annual --year 2024 --all-accounts --output-dir $outDir
python -m backend.cli --production report stock --all-symbols --output-dir $outDir
python -m backend.cli --production report detail --account "default" --output-dir $outDir
python -m backend.cli --production db backup --output-dir $backupDir
python -m backend.cli --production audit --account "default"
```

#### 複委託正式常用指令（示意）

正式庫相對布局：`data/complex_brokerage.db`。帳戶未另行指定時使用字面標籤 `default`。

```powershell
$cbFile = Join-Path $root "input\statement.xlsx"
python -m backend.cli --production cb db init
python -m backend.cli --production cb import preview --file $cbFile
python -m backend.cli --production cb import apply --file $cbFile --broker "永豐複委託" --account "default"
python -m backend.cli --production cb match fifo --broker "永豐複委託" --account "default"
python -m backend.cli --production cb report finance --broker "永豐複委託" --account "default"
python -m backend.cli --production cb report annual --year 2021 --broker "永豐複委託" --account "default" --output-dir $outDir
python -m backend.cli --production cb report stock --broker "永豐複委託" --account "default" --output-dir $outDir
```

<a id="section-6-4"></a>

### 6.4 開發模式（摘要）

```powershell
uv run python -m backend.cli workflow menu
uv run python -m backend.cli db init
uv run python -m backend.cli import apply --file "input/statement.xls" --broker "群益" --account "main" --profile statement_html_v1
uv run python -m backend.cli match fifo --account "main"
uv run python -m backend.cli report detail --account "main" --allow-partial --output-dir output
```

`--allow-partial`：僅在存在 blocking 例外時產出 **DRAFT** 檔名；無 blocking 時仍為正式檔名。有 blocking 必須 DRAFT，不得冒充正式報表。

<a id="section-6-5"></a>

### 6.5 UAT／Agent 隔離（強制）

| 類型 | 路徑 |
|---|---|
| Excel／稽核／例外／配對與守恆報表 | `output/uat_<主題>/` |
| SQLite 測試副本 | `data/uat/<主題>/` 或 `data/uat_<主題>.db` |

- 隔離 `--db` **必須事先建立**並備妥測資；指令不會自動從正式庫匯入。
- 優先使用 SQLite Backup API（`db backup` 或程式內 `Connection.backup()`）。
- WAL 模式下**不得**只複製單一 `.db` 檔當可靠備份。
- 備份後建議 `PRAGMA integrity_check`。

---

<a id="section-6-6"></a>

### 6.6 Release 版本更新、啟動腳本切換與回復

本節供未來更換 Implementation Agent／聊天室後，**單憑現行文件**完成部署；不依賴歷史對話。沿用 L0～L4（見 [`docs/SECURITY_POLICY.md`](../../docs/SECURITY_POLICY.md) §2），不另建平行制度。

角色用語（通用文件；**不**綁定固定 OS 帳號）：**Owner**、**Implementation Agent**、**Independent CR Agent**、**Owner Archive Agent**、**受限制的開發帳號**、**具備必要管理權限的可信執行帳號**。管理員權限 **≠** Agent 任務授權（仍須 L0～L4、正式資料隔離、P8／P8a）。

#### 永久資料保護（新 Agent 必讀）

- 正式環境公開文件**僅**明示 Release 執行根（`%USERPROFILE%\PrivateData\trading_report_release`）。
- **不需要**知道正式資料實體位置即可完成程式部署與啟動模板交付。
- **禁止**搜尋、探測、列舉、推測或解析正式資料位置；**禁止**列舉 Release 執行根之父目錄。
- **禁止**要求 Owner 提供正式資料實體路徑；**禁止**讀取既有正式啟動腳本、正式設定或正式 DB。
- 正式資料根僅以 `TRADING_REPORT_PRIVATE_ROOT` 與相對布局表示；`$PSScriptRoot` 僅供 Owner 正式執行時解析。
- `-ShowContext` 若含私人位置，完整輸出**僅供 Owner 本機檢查**，不得要求提供給 Agent。
- 不因更換聊天室、Agent 或 Windows 帳號而放寬上述規範。

#### Stage A — Release 發布

1. 核對已驗收版本、Release Tag、Peeled SHA 與 CI。
2. **不**移動或覆蓋歷史 Tag。

#### Stage B — 建置正式執行環境

由**經 Owner 授權且具備必要管理與部署權限的可信執行帳號**建置正式環境（**不**綁定特定 OS 帳號名稱）：

1. 在既有 Release 執行根新增**版本專屬**目錄。
2. **不**覆蓋或刪除舊版。
3. 核對 Python 及鎖定依賴。
4. 既有可信 venv 經相容性確認後可重用；需更新依賴時**另建**新版 venv，避免破壞舊版回復能力。
5. **不**使用受限制開發帳號之 Python 或開發工作區 venv。
6. 使用**合成資料**完成必要煙測（不碰正式資料）。

#### Stage C — 交付新版啟動模板

1. Implementation Agent 將 `launch.example.ps1` 交付至**授權 Workspace**（**不**提交進 Repository；**不**寫入正式資料根）。
2. 模板含新版 `$ReleaseRoot`／`$AppDirName`／`$VenvRel`（Release 根優先 `%USERPROFILE%\…` 寫法）。
3. 正式資料根固定 `$PrivateRoot = $PSScriptRoot`；**不**含正式資料實體路徑。
4. **不**讀取或修改既有正式啟動腳本；**不**設定 User／Machine 環境變數；**不**另建正式 `.env`。

#### Stage D — Owner 正式切換

1. Owner 親自在正式資料根**保留**舊啟動腳本。
2. 將新版模板複製至**同一**正式資料根；可先使用版本專屬檔名。
3. 所有啟動腳本須留在正式資料根，**不得**移至子目錄（以免 `$PSScriptRoot` 語意改變）。
4. 使用 `-ShowContext` 核對 AppRoot、Python、正式資料根（完整輸出勿回傳 Agent）。
5. 確認新版與正式 DB 相容性（未確認前勿共用）。
6. 確認後才切換日常使用的 `launch.ps1`。
7. 分別進入台股及複委託，以選項 **11／12** 核對正式 input、output 與 DB 路徑。
8. 重新啟動，確認設定持久保存（證據齊備前維持 PENDING 登記）。

#### Stage E — 回復舊版

1. 保留各版本 Release、venv 及啟動腳本。
2. 由 Owner 將啟動器切回經核准的舊版本。
3. 回復前確認 DB 相容性及 Migration 影響。
4. **不**假設新舊版本可直接共用正式 DB。
5. 正式資料位置**不**隨程式版本更新而搬移。


<a id="section-7"></a>

## 7. 現有功能與操作流程（Current Features）

僅列**已實作**能力。尚未實作項目見 [Roadmap](roadmap.md#section-17)。

### 7.1 台股（TW）

1. **互動選單／批次匯入（B1-A）**
   掃描 `input/` 根目錄（預設不遞迴；排除 `imported`／`review`／`failed`／`TEST_ONLY`）；多檔選擇；Preview → 確認 → Apply → 歸檔。
2. **單檔 preview／apply**、Profile 自動／明示指定。
3. **標準交易 CSV**（`standard_trade_csv_v1`）：空白模板、匯出、以 `ADD` 重新匯入。
4. **FIFO 配對**：CASH Two-Pass、DAY_TRADE 同日 pool、MARGIN 獨立 pool（FR-15）。
5. **財務投影與驗證**：價金／費用守恆；融資本金與交割相關驗證（契約見 SPEC）。
6. **報表**：交易明細、年度 FIFO 明細（FR-12）、個股全歷史（FR-13）、audit／exceptions／配套守恆檔。
7. **來源管理**：SHA256、Source Archive、批次歸檔至 `imported`／`review`／`failed`。
8. **DB**：init／backup；正式路徑閘門。

### 7.2 複委託（CB）

1. **單檔** `cb import preview`／`apply`（永豐複委託 XLSX Profile）。
2. **FIFO**（`cb match fifo`）與 **財務預覽**（`cb report finance`）。
3. **年度／個股 Excel**（`cb report annual`／`stock`）。
4. **獨立 DB** init 與正式／開發路徑防護。
5. 互動產品選單可進入複委託操作（FR-18：批次掃描／多檔選取／原件移置、財務／對帳、產品備份、`cb.` 設定鍵等；CB #3／#8 維持 N/A）。

### 7.3 Owner 正式使用觀察（2026-12-11；非本輪 Agent 重驗）

以下為 Owner 自行操作觀察摘要，**不是**本輪重新驗證結果；且**不含**任何私人交易明細／金額／帳戶 UUID：

- 玉山、永豐、群益、富邦台股帳單可匯入並完成 FIFO 配對。
- 永豐複委託單檔匯入、FIFO、財務投影、年度與個股報表可操作。
- 補登遺漏歷史交易後，FIFO 可偵測 stale 並重新配對。
- 個股全歷史報表可呈現跨年度買賣配對。
- 部分融資因同日排序資訊不足：股數配對成功但財務投影失敗（見 FR-16；工程已結案，私人 UAT 仍可能 PENDING）。
- 年度報表截止日語意曾不符完整交易生命週期呈現（見 FR-17；工程已結案）。
- 台股與複委託 CLI／Excel 不一致項已於 FR-18／FR-19 工程結案；正式業務 UAT 仍可能 PENDING。

---

<a id="section-8"></a>

## 8. 支援券商、帳單格式與標準模板

### 台股 Profile（`configs/profiles/`）

| Profile ID | 典型格式 | Owner 觀察／用途（非正式認證清單） |
|---|---|---|
| `statement_html_v1` | HTML 表格（常為 `.xls`） | 群益等 HTML 對帳單 |
| `capital_csv_v1` | CSV | 群益 CSV |
| `esun_xlsx_v1` | 真 XLSX | 玉山 |
| `sinopac_xlsx_v1` | XLSX | 永豐台股 |
| `fubon_csv_v1` | CSV | 富邦 |
| `standard_trade_csv_v1` | 標準 CSV 交換 | 人工補登／跨來源交換 |

實際欄位映射、買賣別與 `trade_type`（含融資）以各 JSON Profile 與 SPEC 為準。

### 複委託 Profile

| Profile ID | 說明 |
|---|---|
| `sinopac_complex_brokerage_xlsx_v1` | 永豐複委託 XLSX（含八費等欄位） |

### 標準交易 CSV 要點

```powershell
uv run python -m backend.cli export template --output "output\standard_template.csv"
uv run python -m backend.cli --production export trades --account "default" --output "output\trades.csv"
```

- `row_action`：`ADD`＝新增入帳；匯出既有列為 `REFERENCE`（不會入帳）。缺值且具交易特徵 → 錯誤，不會默認新增。
- 日期 `YYYY-MM-DD`；`side`＝`BUY`／`SELL`；`trade_type`＝`CASH`／`DAY_TRADE`（融資等依契約／Profile）。
- Excel：用「資料 → 從文字／CSV」匯入，**股票代號欄設為文字**以保留如 `0050` 前導零。
- 空欄表示無值；勿把缺費用／缺淨收付一律填 0 冒充來源。
- 本階段以**檔案層**去重為主；跨檔去重見 VP-TR-009（PENDING）。

---

<a id="section-9"></a>

## 9. 券商辨識、帳戶解析與跨產品隔離

### 券商／格式辨識

- 依檔案型態與表頭／結構匹配 Profile；批次匯入時**逐檔**建議券商，不得把單一全域券商硬套到混合來源。
- `--broker` + `--account` 僅覆寫該券商；混合券商禁止無範圍的全域 `--account`。

### 帳戶解析優先序

維持：

1. **明確設定**（CLI 指定或 `default_accounts[券商]`）
2. **內容帳戶**（如標準 CSV 內帳戶欄）
3. 字面 **`default`**（不自動寫回設定檔）

已明確設定的帳戶不會被 `default` 或內容帳戶覆寫。

### 跨產品／跨帳戶隔離

- 台股與複委託**禁止**跨正式 DB 讀寫。
- FIFO **不跨帳戶**配對；分組鍵含帳戶／商品／幣別／交易類型（見 SPEC）。
- 正式模式不得提供私人測試 Sample 快捷入口。

---

<a id="section-10"></a>

## 10. FIFO、有效性偵測與財務驗證

### FIFO 摘要（契約以 SPEC §6 為準）

| 類型 | 行為摘要 |
|---|---|
| **CASH** | Two-Pass：Pass 1 開盤前庫存優先沖當日賣出再入庫當日買進；Pass 2 同日未用買進補沖未配賣出。禁止跨日自動補沖、禁止造負庫存、不得自動改 DAY_TRADE。 |
| **DAY_TRADE** | 僅同日 pool；可先賣後買；不消耗 CASH。 |
| **MARGIN** | 獨立 pool；股數配對重用 CASH Two-Pass 結構；本金／交割投影另經融資財務驗證。 |

### 有效性／過期

- 配對結果以版本化 **AllocationRun** 歸檔；輸入變更（含補登交易）可使既有 Run 變 **stale**，需重新配對。
- 報表使用**有效最新** Run；缺失／過期／版本或指紋不符 → 拒絕或依完整／部分模式契約處理。

### 財務驗證（不放寬）

- 價金片段分配、費用第一片段落點、守恆檢查。
- 融資：無效投影／本金不一致等不得以 Allow Partial 繞過（FR-15 契約）。
- 已知同日融資順序不足時，可能出現股數已配但財務失敗（見 FR-16；**非**放寬驗證的理由）。

---

<a id="section-11"></a>

## 11. 年度／個股報表與 Excel 輸出

### 年度報表（FR-12；現行契約）

- 依**買入年度**歸屬；歷史年度預設截止日為該年最後一天（`YYYY-12-31`）。
- 僅查詢／投影已歸檔 FIFO；**報表路徑不執行 FIFO、預設零 DB 寫入**。
- 完整模式：適用 blocking → 拒絕正式檔；`--allow-partial` → DRAFT＋例外明細。

> Owner 要求改為「完整歷史生命週期＋共同截止日」→ 見 Roadmap **FR-17**（工程已結案；私人／正式 UAT 可能仍 PENDING）。

### 個股全歷史報表（FR-13）

- 以股票代號為中心，跨年度投影；預設 `as_of=today`（允許 ≤ today）。
- 布局：每股分檔或合併分 Sheet；含摘要／明細等（以現行 Writer 為準）。
- 未結清損益欄位留白（不提供手動評價價／行情 API）。

### 複委託報表

- 年度／個股／財務預覽依 FR-14 契約；欄位含列類型、備註、八費、幣別等。
- 與台股 Excel 欄位／摘要／操作流程之差異為已知限制（FR-18／FR-19）。

### 輸出位置

- 正式：`output/`
- UAT：`output/uat_<主題>/`
- 成功時應能辨識完整輸出路徑；配套可能含 `_audit.json`、`_exceptions.csv`、FIFO 配對／守恆檔（台股明細系譜）。

---

<a id="section-12"></a>

## 12. 來源追溯、去重與歸檔

| 機制 | 說明 |
|---|---|
| **SHA256** | 同帳戶來源檔重複管制；封存可至 `data/source_archive/` |
| **import_batches** | 保留 profile／狀態／時間等追溯 |
| **檔案層去重** | 同一檔、同一帳戶重跑 apply 不重複入帳（現行主契約） |
| **跨檔去重** | **VP-TR-009 PENDING**（不得宣稱已完成） |
| **操作歸檔（台股批次）** | 成功→`input/imported/<券商>/`；部分成功→`review`；全錯→`failed`。預設不依年月分子目錄 |
| **Source Archive** | 稽核封存；與 imported／review／failed **分開** |
| **設定** | `auto_move_success=false` 時可 `SKIPPED_BY_SETTING`（成功退出、原檔保留） |

複委託：內部 source archive 與「來源原件移置」須分別處理；目前 Owner 觀察成功匯入後原件仍可能留在 `input/` 根目錄（對齊 FR-18.3）。

---

<a id="section-13"></a>

## 13. 資料庫備份、還原與安全重建

```powershell
uv run python -m backend.cli --production db backup --output-dir data/backups
```

### 注意事項

- 使用 SQLite Backup API；WAL 時勿只拷貝單一檔案。
- 備份後建議完整性檢查（如 `PRAGMA integrity_check`）。
- 產品 `data/backups` ≠ 工程永久 Backup Root（見 [`docs/BACKUP_AND_ARTIFACT_POLICY.md`](../../docs/BACKUP_AND_ARTIFACT_POLICY.md)）。
- **不要**直接對正式庫使用 Alembic 手動操作；schema 升級須另案授權與隔離驗收（VP-TR-005／006 等）。
- 安全重建／新建正式庫：另案授權；舊測試庫不作正式來源（歷史 Incident 已 CLOSED WITH NOTES，見 PENDING 登記）。
- UAT 應在副本上進行，**禁止**未授權寫入正式 DB。

---

<a id="section-14"></a>

## 14. 常見錯誤與排除

| 現象 | 可能原因與處理方向 |
|---|---|
| 正式庫寫入被拒絕 | 未走 `launch.ps1`／未加 `--production`，或 `TRADING_REPORT_PRIVATE_ROOT` 未設／無效；或路徑不是該產品 reserved DB |
| `-ShowContext` 的 `resolve` 失敗 | 腳本未放在正式資料根、或 Release／venv 路徑不符；核對 §6.2；勿把資料根指回開發工作區；完整私人輸出勿回傳 Agent |
| 非互動 `--file` 找不到帳單 | 相對路徑可能解析到 Release 工作目錄；改用 `$env:TRADING_REPORT_PRIVATE_ROOT`＋`Join-Path`（見 §6.3） |
| input／output 指向開發工作區 | 選單 **12** 確認後以 **11** 改回正式資料根相對路徑；兩產品分開核對 |
| 報表變 DRAFT／被擋 | 存在 blocking（如賣出早於可沖買進／缺期初）；補核准期初或暫時 `--allow-partial`（不得冒充完整正式檔） |
| FIFO stale | 匯入或補登後未重跑配對；執行 match 更新 missing／stale |
| 融資財務失敗 | 同日順序不明等（`MARGIN_CROSS_VALIDATE_FAIL`／`MARGIN_PRINCIPAL_OVERSHOOT` 等）；見 FR-16（已結案）；**不要**反覆手改 SQL 排序當長期作法 |
| 重複入帳疑慮 | 確認是否同一 SHA；跨檔相同交易仍可能重複（VP-TR-009） |
| 代號前導零消失 | 用 Excel「從文字／CSV」並將代號欄設為文字 |
| 編碼亂碼 | Windows 主控台／檔案編碼（CP950 vs UTF-8） |
| Profile／結構失敗 | apply 整批不寫入並 rollback；先 preview 對表頭與類型 |
| 永豐縮寫未映射 | `資買`／`資賣` 等 Mapping GAP 待確認（非本輪實作） |
| 開發 DB schema 不相容 | 換用符合現行 migration 的隔離庫，勿混用過舊開發檔 |
| 誤用舊版／新版共用正式 DB | 相容性未確認前分開；保留 `e20be31`；勿覆蓋 Release 並存目錄 |

非互動 CLI：保持純 JSON stdout 與既有 Exit Code 契約（失敗 Exit ≠ 0）。

---
