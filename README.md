# trading_report

本機股票交易正規化、FIFO 配對與明細報表系統（Database-first）。

> **歷史交接基準（紀錄當時）**：`master`＠`8c35108`。PR #34／#35 已 MERGED；台股與複委託 Production Readiness 均已結案。
>
> **正式整合基準**：遠端 `origin/master`。開發前應核對本機 HEAD、目前分支及 `origin/master`；**不得**假定本機與遠端永遠一致，也**不得**將歷史交接 SHA 誤認為最新正式整合基準。
>
> **最後已驗收基準**：`b45ecc4`（`origin/master`；含 ENG-GOV-DELTA-02）。本輪為 README Release Lifecycle 純文件增量。
>
> 本 README 為產品使用手冊／架構導覽／工程交接入口。Roadmap 為需求交接紀錄，**尚非**取代 PRD／SPEC 的正式實作契約。
>
> README 與權威來源的**文字不一致**時，先列待確認；**不得**擅自改寫正式驗收狀態或覆寫歷史結果。中文品質與維護原則見 §15 及 [`AGENTS.md`](AGENTS.md)。

## 目錄

1. [專案簡介](#1-專案簡介)
2. [產品架構（台股 TW／複委託 CB）](#2-產品架構台股-tw複委託-cb)
3. [技術架構、模組與資料流](#3-技術架構模組與資料流)
4. [系統需求與環境安裝](#4-系統需求與環境安裝)
5. [專案目錄與正式／開發區分](#5-專案目錄與正式開發區分)
6. [正式 CLI 啟動與日常使用](#6-正式-cli-啟動與日常使用)（含 [§6.6 Release 更新](#66-release-版本更新啟動腳本切換與回復)）
7. [現有功能與操作流程（Current Features）](#7-現有功能與操作流程current-features)
8. [支援券商、帳單格式與標準模板](#8-支援券商帳單格式與標準模板)
9. [券商辨識、帳戶解析與跨產品隔離](#9-券商辨識帳戶解析與跨產品隔離)
10. [FIFO、有效性偵測與財務驗證](#10-fifo有效性偵測與財務驗證)
11. [年度／個股報表與 Excel 輸出](#11-年度個股報表與-excel-輸出)
12. [來源追溯、去重與歸檔](#12-來源追溯去重與歸檔)
13. [資料庫備份、還原與安全重建](#13-資料庫備份還原與安全重建)
14. [常見錯誤與排除](#14-常見錯誤與排除)
15. [工程開發規範索引（Development Guidelines）](#15-工程開發規範索引development-guidelines)
16. [已知限制（Known Limitations）](#16-已知限制known-limitations)
17. [未來開發 Roadmap（DEFERRED／NOT IMPLEMENTED）](#17-未來開發-roadmapdeferrednot-implemented)
18. [後續交接（Handoff）](#18-後續交接handoff)

---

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

同時：來源 SHA256 → Source Archive；成功操作檔可移至 `input/imported/<券商>/`（台股批次契約；複委託現況見 [Known Limitations](#16-已知限制known-limitations)）。

---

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

> Pytest exit 0 ≠ 所有需求／真實資料驗收通過。見 [`docs/AGENT_INTEGRITY.md`](docs/AGENT_INTEGRITY.md)。

---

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

## 6. 正式 CLI 啟動與日常使用

> **範圍聲明：** 路徑核對／啟動腳本就緒 **≠** 正式業務 UAT 完成。重新啟動後設定持久化、正式業務 UAT 仍為 **PENDING**（見 §16／Pending）。Agent **不得**代為開啟正式 DB 或寫入正式資料根。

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

### 6.2 正式啟動腳本（建議日常入口）

啟動模板由 **Release 部署作業**交付（工程證據可暫存於授權 Workspace）；**不**納入本 Repository；Agent **不**新增可執行腳本至 Git。Owner 既有正式資料根之 `launch.ps1`／既有模板**不得**由 Agent 讀取、刪除或改寫。完整版本更新流程見 [§6.6](#66-release-版本更新啟動腳本切換與回復)。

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

### 6.4 開發模式（摘要）

```powershell
uv run python -m backend.cli workflow menu
uv run python -m backend.cli db init
uv run python -m backend.cli import apply --file "input/statement.xls" --broker "群益" --account "main" --profile statement_html_v1
uv run python -m backend.cli match fifo --account "main"
uv run python -m backend.cli report detail --account "main" --allow-partial --output-dir output
```

`--allow-partial`：僅在存在 blocking 例外時產出 **DRAFT** 檔名；無 blocking 時仍為正式檔名。有 blocking 必須 DRAFT，不得冒充正式報表。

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

### 6.6 Release 版本更新、啟動腳本切換與回復

本節供未來更換 Implementation Agent／聊天室後，**單憑現行文件**完成部署；不依賴歷史對話。沿用 L0～L4（見 [`docs/SECURITY_POLICY.md`](docs/SECURITY_POLICY.md) §2），不另建平行制度。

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


## 7. 現有功能與操作流程（Current Features）

僅列**已實作**能力。尚未實作項目見 [Roadmap](#17-未來開發-roadmapdeferrednot-implemented)。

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

## 13. 資料庫備份、還原與安全重建

```powershell
uv run python -m backend.cli --production db backup --output-dir data/backups
```

### 注意事項

- 使用 SQLite Backup API；WAL 時勿只拷貝單一檔案。
- 備份後建議完整性檢查（如 `PRAGMA integrity_check`）。
- 產品 `data/backups` ≠ 工程永久 Backup Root（見 [`docs/BACKUP_AND_ARTIFACT_POLICY.md`](docs/BACKUP_AND_ARTIFACT_POLICY.md)）。
- **不要**直接對正式庫使用 Alembic 手動操作；schema 升級須另案授權與隔離驗收（VP-TR-005／006 等）。
- 安全重建／新建正式庫：另案授權；舊測試庫不作正式來源（歷史 Incident 已 CLOSED WITH NOTES，見 PENDING 登記）。
- UAT 應在副本上進行，**禁止**未授權寫入正式 DB。

---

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

## 15. 工程開發規範索引（Development Guidelines）

功能開發與 Bug 修復遵循 [`docs/DEVELOPMENT_WORKFLOW.md`](docs/DEVELOPMENT_WORKFLOW.md)
（PRD／SPEC → TDD → Commit → Push → PR → CI → Review → UAT → Merge）。

| 主題 | 權威文件 |
|---|---|
| Agent 入口／禁令／中文與 README 長期要求 | [`AGENTS.md`](AGENTS.md) |
| 規範版本／工具採用 | [`STANDARDS_VERSION.md`](STANDARDS_VERSION.md)（母版 `v1.1.0`／`1.1.0-template`） |
| 需求 | [`docs/prd/PRD.md`](docs/prd/PRD.md) |
| 技術／財務契約 | [`docs/spec/SPEC.md`](docs/spec/SPEC.md) |
| TDD | [`docs/test/TDD.md`](docs/test/TDD.md)、[`docs/test/TDD_STATUS.md`](docs/test/TDD_STATUS.md) |
| 風格 | [`docs/CODING_STANDARDS.md`](docs/CODING_STANDARDS.md) |
| 測試與驗收結果的如實記錄原則／工程驗證結果的四種狀態 | [`docs/AGENT_INTEGRITY.md`](docs/AGENT_INTEGRITY.md) |
| 待驗證 | [`docs/test/PENDING_DATA_VALIDATION.md`](docs/test/PENDING_DATA_VALIDATION.md) |
| 工程 DEFERRED | [`docs/ENGINEERING_BACKLOG.md`](docs/ENGINEERING_BACKLOG.md) |
| 備份／暫存產物／工作區辨識（§1.3）／§7 清理 | [`docs/BACKUP_AND_ARTIFACT_POLICY.md`](docs/BACKUP_AND_ARTIFACT_POLICY.md)（執行階段見 Workflow §2.9.2） |
| 正式角色／證據移交／封存分界 | [`docs/DEVELOPMENT_WORKFLOW.md`](docs/DEVELOPMENT_WORKFLOW.md) §1.1／§2.7.1／§2.12 |
| CI | [`.github/workflows/pytest.yml`](.github/workflows/pytest.yml) |

### 工程角色與證據封存（摘要；不取代權威）

| 角色 | 責任（摘要） |
|---|---|
| **Implementation Agent** | 實作／測試／授權 Git；Closeout（含封存／清理狀態）；證據輸出至授權 Temp；提出清理清單 |
| **Independent CR Agent** | 獨立審查與隔離驗證；報告／Evidence Index／SHA-256；證據移交 Temp |
| **Owner Archive Agent** | 永久封存、INDEX、§7 結案 Temp 清理（**執行角色，非決策**；**目前暫緩啟用**） |
| **Owner** | Final Acceptance、風險裁決、授權、指定 Temp／Backup Root 與可信環境 |

另：**Merge ≠ Closeout ≠ 永久封存 ≠ Temp 清理**。Impl／ICR **不得**自行結案 Temp 清理或寫私人 Backup。細節見 Workflow §1.1／§2.12 與 Backup Policy §7。

### 中文品質與 README 維護（索引）

長期要求見 [`AGENTS.md`](AGENTS.md)「中文撰寫品質與 README 維護」（**Local Extension**；非全面母版 Adoption）。摘要：

1. 使用自然、流暢、符合台灣用語的繁體中文；避免英文逐字直譯；必要時採「自然中文說明（English Term）」。
2. 適用於 GUI、CLI、操作提示、確認／錯誤訊息、工程文件、測試報告、待辦及驗收指南；操作與錯誤訊息應讓使用者能採取下一步。
3. 重要功能完成、正式結案、架構變更及階段交接時，核對並視實際變更更新本 README 的功能、進度、已知限制、待辦及接續位置。
4. 本 README **不**取代 PRD／SPEC／Workflow／Integrity 等權威文件；文字不一致先列待確認，**不得**擅自變更正式驗收狀態或覆寫歷史結果。
5. 中文可讀化**不得**改變既有技術契約、財務規則、程式識別名稱、機器可讀輸出、驗收狀態及歷史證據。

### 強制摘要

- 僅 Owner 明確授權才可 Commit／Push／PR／Merge；Agent **禁止** Force Push。
- 日常 TDD／公開 CI 僅合成或公開安全 fixture；禁止未授權讀寫正式 DB／正式報表／原始對帳單。
- 工程驗證結果的四種狀態僅：`PASS`｜`FAIL`｜`PENDING`｜`N/A`（通過／未通過／尚待驗證／不適用）。`NOT_ADOPTED` ≠ `N/A`。
- 不得弱化財務斷言；不得虛構 RED／GREEN／驗收證據。

### 隔離、測資與 Git 憑證分界（摘要；不取代權威）

| 主題 | 操作原則 |
|---|---|
| Owner 與受限制開發環境 | Agent／開發應在受限制開發身分與授權工作區作業；Owner 正式營運須於**可信正式執行環境**使用**已驗收、可追溯版本**之正式程式；**不得**以 Agent 仍可任意修改之工作樹／Git Hooks／venv 作為正式入口（見 Workflow §2.10.1；資安見 [`docs/SECURITY_POLICY.md`](docs/SECURITY_POLICY.md)）。 |
| 測資三層 | **合成／公開安全 fixture**（日常 TDD／公開 CI）；**經授權私人隔離測資**（Private Fixture Gate；不上傳公開 Git／CI）；**正式資料**（外部根或未設定時之 repo 相對 reserved／正式報表／原始對帳單）—未授權不得讀寫。 |
| 外部正式資料根 | 環境變數 `TRADING_REPORT_PRIVATE_ROOT`：**程式路徑契約已實作**；公開文件僅寫環境變數／相對布局（SECURITY_POLICY §3.1）。路徑核對／啟動已由 Owner 操作；重新啟動持久化與正式業務 UAT 仍 **PENDING**（見 §6／VP-TR-010）。 |
| 資料敏感分級 | L0～L4 見 [`docs/SECURITY_POLICY.md`](docs/SECURITY_POLICY.md) §2；不取代測資三層／Private Fixture Gate／四態。 |
| 專案限定 Git 憑證 | 禁止個人 Token／過寬寫入；僅 Owner 已配置之專案限定遠端存取，且**配置 ≠ 操作授權**；Ruleset **不取代** Independent CR／Final Acceptance／Merge 授權（見 Workflow §2.4／`AGENTS.md`）。 |

### 證據與歷史文件（選讀）

| 文件 | 用途 |
|---|---|
| [`docs/test/PR7_FIFO_UAT.md`](docs/test/PR7_FIFO_UAT.md) | PR #7 副本 UAT 摘要（歷史） |
| [`docs/test/RCA_esun_fifo_finance.md`](docs/test/RCA_esun_fifo_finance.md) | 玉山財務 RCA（歷史；契約以現行 SPEC 為準） |
| [`docs/test/RCA_capital_fifo_finance.md`](docs/test/RCA_capital_fifo_finance.md) | 群益財務 RCA（歷史） |
| [`docs/audit/CODING_STANDARDS_ALIGNMENT.md`](docs/audit/CODING_STANDARDS_ALIGNMENT.md) | Coding Standards 對齊稽核 |

---

## 16. 已知限制（Known Limitations）

- **年度報表／同日融資／TW・CB CLI・Excel**：FR-16～19 工程已 **CLOSED WITH NOTES**；私人／正式 UAT 與永久封存多仍 **PENDING**（**不重開**已結案 FR）。
- **VP-TR-009**：跨檔交易去重維持 **PENDING**。
- **永豐 `資買`／`資賣` Mapping GAP**：待確認（Accepted Notes；未完成）。
- **融券等未支援類型**：列例外，不自動入庫冒充。
- **交易更正／庫存補登正式 CLI**：尚未提供完整產品化流程（見 FUTURE）；期初庫存須核准真實成本，不得虛構。
- **完整歷史 all-accounts 正式年報等**：部分真實資料驗收項仍為 PENDING_DATA（非阻擋 Notes；見 PENDING 登記）。
- **不重新開啟**已結案 FR-12／13／14／15；新需求以 FR-16 起編號銜接（正式開發前須核對 PRD／SPEC 編號）。
- **GOV-01**（隔離開發流程 Workflow）：工程結案 **CLOSED**（PR [#37](https://github.com/poyu88/trading_report/pull/37)）；永久封存／INDEX／結案清理仍 **PENDING**（不重開任務）。
- **GOV-02**（備份與產物／角色與封存清理局部對齊）：工程結案 **CLOSED**（PR [#38](https://github.com/poyu88/trading_report/pull/38)；Accepted Candidate `6cd8793`；Merge `e2692e0`；master CI [49255734178](https://github.com/poyu88/trading_report/actions/runs/49255734178) **SUCCESS**＠`e2692e0`）；永久封存／INDEX／結案清理 **PENDING**；**不**提高 `STANDARDS_VERSION`（維持 `1.1.0-template`）；**不**全面母版 Adoption。
- **GOV-03／04／05**（`AGENTS.md`／本 README／`docs/AGENT_INTEGRITY.md`）＋Workflow §2.9.1 純文件 Regression 例外：工程結案 **CLOSED**（PR [#39](https://github.com/poyu88/trading_report/pull/39)；Accepted Candidate `296548b`；Merge `6a0e5ef`；master CI [49262886793](https://github.com/poyu88/trading_report/actions/runs/49262886793) **SUCCESS**＠`6a0e5ef`）；純文件例外**已生效**（合併後）；永久封存／INDEX／結案清理 **PENDING**；**不**重開 GOV-01／02；**不**提高規範版本。
- **Owner Archive Agent**：制度保留、暫緩啟用；啟用前由 Owner 於可信執行環境集中封存／INDEX／清理。
- **CR-N01**（PR #39）：**RESOLVED**（Lockfile 步驟恢復無條件驗證；歷史 Finding 保留於 ICR 證據）。
- **CR-N02**（PR #38 Note）：**CLOSED**（隨 PR #39 Merge 正式關閉）；Finding 歷史保留於 ICR 證據，不刪除。
- **`TRADING_REPORT_PRIVATE_ROOT`**：路徑解析／正式模式閘門**已實作**；Owner 已完成正式 CLI 啟動與相對路徑核對（見 §6）。**重新啟動後設定持久化**、**正式業務 UAT** 仍 **PENDING**；路徑核對 **≠** 財務／業務驗收完成。公開文件不得寫入正式資料實體路徑（SECURITY_POLICY §3.1）。

---

## 17. 未來開發 Roadmap（DEFERRED／NOT IMPLEMENTED）

> 狀態標記：**DEFERRED／NOT IMPLEMENTED**。需求編號暫定，正式開發前須核對 PRD／SPEC 與既有契約。
> README Roadmap **不取代** PRD／SPEC。後續開發只使用合成測資；不讀取或修改 Owner 正式 DB；不要求重新匯入正式交易。

### 建議工程順序（歷史；FR-16～19 已工程結案）

1. **FR-16**（P0）— 同日融資 FIFO 順序自動解析｜**CLOSED WITH NOTES**
2. **FR-17**（P1）— TW／CB 年度報表跨年度完整呈現｜**CLOSED WITH NOTES**
3. **FR-19**（P1）— Excel 報表規格整合（含 19.5）｜**CLOSED WITH NOTES**
4. **FR-18**（P1）— 統一 CLI 架構與操作契約｜**CLOSED WITH NOTES**
5. 其他未授權擴充（FUTURE 等）— **不重開**已結案 FR

後續產品工作以 FUTURE／新編號需求為準；正式業務 UAT 與持久化驗證另案（PENDING）。

---

### FR-16 — 同日融資 FIFO 順序自動解析（P0）｜CLOSED WITH NOTES

工程結案：PR [#42](https://github.com/poyu88/trading_report/pull/42) MERGED；master **`a100e4f`**；CI SUCCESS。永久封存／私人 UAT＝**PENDING**。**不重開**。

正式使用發現：同日融資缺少明確成交時間／序號時，現行 FIFO 可能**股數配對成功**但融資本金不一致。

錯誤例：`MARGIN_CROSS_VALIDATE_FAIL`、`MARGIN_PRINCIPAL_OVERSHOOT`；解析結果碼：`MARGIN_SAME_DAY_ORDER_AMBIGUOUS`／`UNRESOLVED`／`SEARCH_LIMIT`。

權威契約：PRD FR-16、SPEC §9.5／§9.5.1／§9.5.2。**不重開 FR-15**。**不**提前 FR-17／18／19。

- Stage 1：契約＋純函式 Resolver（合成 TDD）。
- Stage 2：接入 `match_fifo_for_account`／Run 稽核／fingerprint。
- Stage 3（本輪）：CLI／互動選單繁中診斷與推定說明；報表入口拒絕 FR-16 Blocking Run；Candidate Freeze。

需求要點：

- 保留跨日期 FIFO Pass1 及明確成交順序（不得覆寫明確 time／seq）。
- 同日可動交易以虛擬排序鍵搜尋；唯一經濟解可推定（財務契約推定，≠ 真實成交序）。唯一性採**逐片段**財務結果（N-01／方案 A）；不得僅以合計損益一致判定同一解。
- 多解／無解／逾搜尋上限（單日可動 ≤8；相依候選 ≤10000）→ 明確提示，不任意選擇、不採用部分搜尋。
- **不**修改原始成交時間、交易序號、來源順序、價金、費用、利息或淨收付。
- 支援部分賣出、不同融資成數及整數本金分配；不引入新本金公式。
- **不**放寬 FR-15 財務驗證；**不**允許 Allow Partial 繞過無效融資投影。
- **不得**要求使用者直接以 SQL 修改同日排序；診斷須給可執行下一步（補時間／序號後重匯入重跑）。
- 非互動 CLI：stdout JSON；繁中說明僅 stderr。無推定交易不顯示多餘訊息。

---

### FR-17 — TW／CB 年度報表跨年度完整呈現（P1）｜CLOSED WITH NOTES

工程結案：PR [#43](https://github.com/poyu88/trading_report/pull/43) MERGED；master **`4935b12`**；CI SUCCESS。永久封存／私人 UAT＝**PENDING**。**不重開**。權威：PRD FR-17、SPEC §9.6。

- 共同報表截止日（預設 today；多年度批次共用且只解析一次）；**不以**各買入年年底限制賣出。
- CLI／選單可指定共同 as_of；完整投影後依**原始買入年**歸屬。
- 僅最新有效**持久化** FIFO Run；報表不重跑 FIFO；CB 禁止記憶體重算替代。
- 財務閘在年篩前；未歸屬例外標示且批次不重複計入；零 DB 寫入。
- 合成樣本：`output/uat_fr17_stage2/`。

---

### FR-18 — 統一 CLI 架構與操作契約（P1）｜CLOSED WITH NOTES

工程結案：PR [#45](https://github.com/poyu88/trading_report/pull/45) MERGED；Merge／master **`2a970ed`**；Candidate `742592b`；Accepted tip `6ab96a6`；PR CI `49533194924`／master CI `49533839687` SUCCESS。N-01／N-02 ACCEPTED NOTE；本機 884／9 vs CI 883／10＝NOTE；私人／正式 UAT、永久封存＝**PENDING**。**不重開**。

台股／複委託採**共用 CLI Shell＋共用選單定義＋產品 Adapter**（`backend/cli_shell/`）；**不再**各自維護平行主選單。權威編號／標題見 `menu_catalog.py` 與 SPEC §10.7。

**Baseline**：`0703031`（含 FR-19 Merge）。**Stage 1**：Shell／Adapter。**Stage 2**：CB 批次／原件移置／FIFO freshness／多年／選股。**Stage 3**：D-04／D-05／D-09 落地（TW #6／#7／#13、CB #13、`cb.` 設定）。

#### 18.1 統一介面權威規格

優先擴充 README／SPEC／PRD；**不**另立重複完整規範。選單定義集中於 `backend/cli_shell/menu_catalog.py`。

#### 18.2 單層主選單（Owner 裁示；D-01／D-02）

- 三大分類僅**視覺分組**（區塊標題／分隔／留白）；同一畫面直接列 1～13。
- 產品主選單 **0** → 返回產品選擇；最外層 **0** → 離開程式。
- 共通編號（核准）：1 批次匯入；2 單一預覽；3 交易模板；4 匯入來源；5 FIFO；6 財務投影；7 對帳異常；8 匯出交易；9 年度報表；10 個股報表；11 設定；12 完整路徑；13 備份。
- 無契約功能明示不適用（CB 模板／標準 CSV＝N/A）；尚待實作**不得**誤標 N/A。
- **不**改變非互動 CLI、JSON stdout、財務／FIFO 契約及正式／測試隔離。

#### 18.3 複委託匯入比照台股｜DEFERRED／NOT IMPLEMENTED

- 預設 `input` 掃描；排除 `imported`／`review`／`failed`／`TEST_ONLY` 等。
- 多檔選擇、全選、取消全選；格式與券商辨識；沿用 default 帳戶政策。
- 批次預覽、確認、結果統計；提供股數、價金、費用及分幣別收付摘要。
- 成功匯入後依既有歸檔契約移至 `input/imported/<券商>/`；區分入帳成功與歸檔成功。
- 保留 SHA256、來源追溯、去重、部分成功及錯誤處置。
- 內部 source archive 與來源原件移置分別處理。
  （現況：已確認複委託成功匯入後，原始帳單可能仍留在 `input` 根目錄。）

#### 18.4 FIFO 操作一致性｜DEFERRED／NOT IMPLEMENTED

- 全部券商及帳戶／指定券商／指定帳戶；多帳戶批次；執行前 Preview。
- 顯示 current／stale／missing；預設僅更新 missing／stale；保留強制重配選項。
- 中文結果摘要與成功／異常／失敗／跳過統計；可查異常明細；**不跨帳戶配對**。

#### 18.5 年度及個股報表操作一致性｜DEFERRED／NOT IMPLEMENTED

- 自動列出交易涉及年度及買入歸屬年度；多年度選擇／全選／批次匯出。
- 股票代號、名稱、多股及全部選取；個股分檔／合併布局；共同截止日；匯出前 Preview。
- 成功／失敗／未執行統計；完整輸出路徑及開啟輸出資料夾。
- 依各產品既有契約提供完整／部分模式，不強制移植不適用的驗證規則。

#### 18.6 其他共通操作｜DEFERRED／NOT IMPLEMENTED

- 自然繁體中文；統一提示、清屏及返回邏輯。
- Audit 支援明確指定券商與帳戶（避免多券商皆 `default` 時歧義）。
- 互動選單直接顯示對帳及財務異常。
- Preview 淨收付依買賣方向及產品欄位語意正確加總。
- 預設值、路徑及來源管理共用。
- 非互動 CLI 維持純 JSON stdout 與 Exit Code 契約。
- 正式環境不得提供私人測試 Sample 快捷入口。

---

### FR-19 — TW／CB Excel 報表規格整合（P1）｜CLOSED WITH NOTES

交易明細吸收複委託優點；統計摘要以台股為基準擴充。
CLI／選單：`--report-version legacy|v2`（預設 legacy）。權威欄序：`backend/reports/field_schema_v2.py`／CB 對應模組。

**工程結案（2026-12-15）**：PR [#44](https://github.com/poyu88/trading_report/pull/44) MERGED；Merge／master tip **`0703031`**；PR CI `49492895699`／master CI `49493803959` SUCCESS（859 passed／10 skipped）。Accepted tip `7a27078`；Candidate `dfb5587`。N-01 ACCEPTED NOTE（共通匯出 mkdir；見 FR-18 D-08）。私人／正式 UAT、永久封存／INDEX＝**PENDING**。**不重新開啟** FR-16／17／19。

**前案**：FR-17 **CLOSED WITH NOTES**（PR #43／`4935b12`）。

#### 19.1 台股交易明細

- 移除無實際用途的大盤連動性欄位。
- 新增列類型及有意義的備註；新增帳戶、幣別及買賣成交價金。
- 保留現股／現沖／融資類別；買賣手續費、交易稅、利息及融資本金、年息；成本、收入、損益、獲利率及實際報酬率。

#### 19.2 複委託交易明細

- 保留列類型、備註、券商、帳戶、幣別、買入／賣出價金、八費獨立欄位。
- 評估買賣手續費拆分及獲利率欄位。
- **不**加入不適用的台股融資欄位。
- 列類型依既有產品四態契約；跨年度、股票股利、庫存來源、推定排序等可由備註說明，不混淆配對狀態。

#### 19.3 統計摘要

兩產品均應提供適用的完整摘要：券商、帳戶、幣別；買入總成本；已結清／未結清成本；已結清收入；已實現損益；已結清整體獲利率；已結清／未結清股數；買賣手續費及各項適用費用；費用合計。

- 複委託須依財務契約**逐項拆分**八費（不得只有合計）；可區分買賣方向的費用應評估分開呈現。
- 不同幣別分別統計，不直接加總。
- 整體報酬率＝合計損益÷相應成本（非各筆報酬率平均）；零成本或不適用不得虛構報酬率。

#### 19.4 Excel 格式

- 適當欄寬（避免 `########`）；千分位與小數位；百分比與正負損益；凍結標題列與篩選。
- 統一欄位命名、日期格式及檔名規則；未結清／不適用欄位清楚呈現；明細與摘要財務守恆驗證。
- 既有 A～W 欄位契約及 FR-14／15 財務契約**不得靜默變更**；新版欄位順序、相容性及正式輸出契約須經 Owner 確認後才能實作。

#### 19.5 個股報表原始交易資料輸出｜DEFERRED／NOT IMPLEMENTED

Owner 要求：複委託個股報表同時保留 **FIFO 配對明細**與**未經 FIFO 拆分的原始交易資料**。

- **per_stock 分檔模式**：每檔商品的 Excel 至少包含「統計摘要」「FIFO 交易明細」「原始交易資料」工作表。
- **merged 合併模式**：輸出**兩本** Excel——一本 FIFO 配對合併報表，另一本原始交易合併報表；皆依商品分工作表。
- 兩本報表須使用**相同**帳戶、商品範圍、截止日及輸出時間戳。
- 原始交易資料保留買賣方向、股數、價格、價金、各項費用、幣別、交割淨收付及可取得的來源追溯資訊。
- 原始交易**不得**因 FIFO 配對而拆分、重複、遺漏或修改。
- 保留分幣別統計及既有財務契約。
- 評估台股與複委託**共用**此報表輸出規格，避免產品間再次產生差異。
- 報表維持**零 DB 寫入**；匯出結果明確列出全部產生檔案。

---

### FUTURE — 交易更正及庫存補登｜DEFERRED／NOT IMPLEMENTED（優先級未定）

不納入 FR-16～19 必要實作範圍：

- 正式 CLI 提供既有交易更正；股票股利、期初庫存及其他合法庫存事件補登。
- 支援合理零成本庫存及實際取得日期；保留修改前後紀錄及來源追溯。
- 維持 FIFO 過期偵測；避免 Owner 直接改 SQL。
- **不**虛構買入交易、成本或交割金額。

---

### 既有未完成事項（維持原裁定）

| 項目 | 狀態 |
|---|---|
| VP-TR-009 跨檔交易去重 | **PENDING** |
| 永豐 `資買`／`資賣` Mapping GAP | 待確認 |
| 既有私人資料驗收及其他 Accepted Notes | 維持原裁定 |
| FR-12／13／14／15 | **不重新開啟**（已結案；新需求另編號） |
| GOV-01 永久封存／INDEX／結案清理 | **PENDING**（工程結案已 CLOSED；不重開） |
| GOV-02 工程文件對齊（角色／§7／封存分界） | 工程結案 **CLOSED**（PR #38 MERGED；master CI 49255734178 SUCCESS）；永久封存／INDEX／結案清理 **PENDING** |
| GOV-03／04／05 入口／README／Integrity 補齊 | 工程結案 **CLOSED**（PR #39 MERGED；master CI 49262886793 SUCCESS）；永久封存／INDEX／結案清理 **PENDING** |
| `TRADING_REPORT_PRIVATE_ROOT` 路徑契約 | **已實作**（合成 TDD；已合入） |
| 正式啟動／相對路徑核對 | Owner 已完成（見 §6；**≠**業務 UAT） |
| 重新啟動後設定持久化 | **PENDING** |
| 正式業務 UAT／VP-TR-010 剩餘項 | **PENDING**（不得以路徑核對冒充完成） |
| Owner Archive Agent 啟用 | **暫緩**（DEFERRED 啟用；制度已保留） |
| CR-N01 Lockfile 步驟措辭 | **RESOLVED**（歷史 Finding 保留） |
| CR-N02 README 階段用語 | **CLOSED**（隨 PR #39 Merge；歷史 Finding 保留） |
| 純文件本機完整 Regression 例外 | **已生效**（Workflow §2.9.1；保留方案 A；Lockfile／Ruff／遠端 CI／ICR／Owner Acceptance 等適用門檻不變） |

---

## 18. 後續交接（Handoff）

| 項目 | 內容 |
|---|---|
| 歷史交接基準（紀錄當時） | `8c35108`（Production Readiness 結案時點；**非**最新正式整合基準） |
| 最後已驗收基準（本輪文件前） | `b45ecc4`（`origin/master`；ENG-GOV-DELTA-02 已結案） |
| 開發前核對 | 本機 HEAD、目前分支、`origin/master`；**不**假定本機與遠端永遠一致 |
| Release | `v0.1.0` Pre-release；執行目錄 `9a4e7fe`；venv `legacy_venv_e20be31`；舊版 `e20be31` 保留 |
| FR-16～19／ENG-GOV-DELTA-02 | 工程結案 **CLOSED WITH NOTES**（**不重開** PR #47）；私人／正式 UAT／永久封存多為 **PENDING** |
| 正式入口 | Owner：正式資料根之 `launch.ps1`（Release 部署交付；見 §6／§6.6） |
| Release 更新 | §6.6 Stage A～E；啟動變數見 §6.2；角色不綁定 OS 帳號 |
| 正式 DB 相對布局 | 外部根下 TW：`data/trading.db`；CB：`data/complex_brokerage.db`（實體根僅以環境變數表示） |
| 資安政策 | [`docs/SECURITY_POLICY.md`](docs/SECURITY_POLICY.md)（L0～L4；§3.1；STANDARDS 仍 `1.1.0-template`） |
| 母版／STANDARDS | 維持 `v1.1.0`／`1.1.0-template`；**不**宣稱全面 Adoption |
| 下一步（本輪） | Independent Delta Review（README Release Lifecycle）→ Owner Acceptance |
| 下一步（產品） | 重新啟動持久化驗證；正式業務 UAT（VP-TR-010）；FUTURE 另案；**不**重開 FR-12～19 |
| 測資 | 日常僅合成／公開安全 fixture；Agent 不讀寫 Owner 正式 DB（L3） |
| 本 README | §6 含 Release Lifecycle；權威邊界見 §15 |

**STOP — AWAITING README RELEASE LIFECYCLE INDEPENDENT DELTA REVIEW**
