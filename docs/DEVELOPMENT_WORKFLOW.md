# trading_report — 品質開發流程（主文件）

本文件是本專案 **端到端品質開發流程** 的唯一正式來源。
財務規格、欄位契約與測試方法仍分別以 PRD／SPEC／TDD 為準；本檔只定義「如何把變更安全地送到 master」。
驗收誠信／四態以 [`AGENT_INTEGRITY.md`](AGENT_INTEGRITY.md) 為準；待驗證登記以 [`test/PENDING_DATA_VALIDATION.md`](test/PENDING_DATA_VALIDATION.md) 為準。
工程治理採用母版 `python-engineering-template` **`v1.1.0`**／`1.1.0-template`（見 [`STANDARDS_VERSION.md`](../STANDARDS_VERSION.md)）。

| 文件 | 職責 |
|---|---|
| `docs/DEVELOPMENT_WORKFLOW.md`（本檔） | PRD→TDD→Commit→Push→PR→CI→Review→UAT→Merge；風險導向隔離驗收 |
| `docs/AGENT_INTEGRITY.md` | 驗收誠信、四態、anti-gaming、反過度工程 |
| `docs/test/PENDING_DATA_VALIDATION.md` | 持久化待驗證事項（產品沿用擴充；含資料與工程治理 PENDING） |
| `docs/BACKUP_AND_ARTIFACT_POLICY.md` | 永久備份／暫存產物分類與 INDEX；§1.1 產品路徑；§1.2 證據移交；**§1.3 工作區辨識／存取確認**（Local Extension；對齊母版 PR #19）；§7 Temp Lifecycle 方案 B |
| `docs/ENGINEERING_BACKLOG.md` | 工程 DEFERRED／跨專案整合待辦（非產品需求清單） |
| `docs/CODING_STANDARDS.md` | Python 風格、Docstring、Type Hints、Ruff 策略（唯一風格權威） |
| `docs/prd/PRD.md` | 產品需求、業務規則、驗收案例 |
| `docs/spec/SPEC.md` | 技術規格、schema、FIFO／費用／報表契約、驗證矩陣 |
| `docs/test/TDD.md` | TDD 方法（RED→GREEN→REFACTOR→REGRESSION） |
| `docs/test/TDD_STATUS.md` | **實際**測試結果與 Commit／稽核證據（不得寫計畫中的通過） |
| `AGENTS.md` | 跨 Agent 精簡入口 |
| `STANDARDS_VERSION.md` | 母版採用版本、工具採用狀態、專案例外 |
| `.github/workflows/pytest.yml` | GitHub Actions CI 實際設定（並列 `lint`／`pytest` 兩 Job；以 YAML 為準） |
| `.cursor/rules/dev-workflow-rule.mdc` | 強制 Agent 遵守本流程的精簡規則 |
| `.cursor/rules/tdd-rule.mdc` | 強制 Agent 遵守 `TDD.md` |
| `.cursor/rules/commit-rule.mdc` | Commit message 格式 |
| `.cursor/rules/backend-rule.mdc` | uv／根目錄執行／指向 Coding Standards（依賴以 `pyproject.toml` 為準） |

Agent 與開發者不得另建平行「流程指南」重複維護相同內容。若本檔與 Cursor Rule 衝突，以本檔為準並回報不一致處（工程驗收層標 `PENDING`，不得靜默採寬鬆解釋）。

---

## 1. 核心流程

未來所有功能開發及 Bug 修復，原則上遵循：

```text
PRD / SPEC
    → TDD（RED → GREEN → REFACTOR → REGRESSION）
    → Git Commit
    → Git Push
    → Pull Request
    → GitHub CI
    → Code Review
    → UAT
    → Merge
```

說明：

- TDD 細節以 [`docs/test/TDD.md`](test/TDD.md) 為準；其中含 **REFACTOR** 階段。本流程圖保留 REFACTOR，與「RED→GREEN→REGRESSION」摘要並不衝突：REFACTOR 介於 GREEN 與 REGRESSION 之間，且不得改變既有業務行為。
- **本機 pytest 通過 ≠ GitHub CI Success ≠ 人工 UAT 通過**。三者各自獨立，不可互相替代。
- GitHub CI 內的 **Ruff lint** 與 **pytest** 是兩個不同品質門檻；任一失敗都須調查。Ruff 綠燈**不**代表可自動 Merge，也不取代 Code Review 或財務 UAT。
- 本機正式驗收＝**已採用**成熟工具**逐項**通過（各記 exit code 與工程四態），**無**自訂 Overall PASS 聚合器。
- 工程驗收四態：`PASS`｜`FAIL`｜`PENDING`｜`N/A`（定義見 [`AGENT_INTEGRITY.md`](AGENT_INTEGRITY.md)）。工具採用 `NOT_ADOPTED` ≠ `N/A`。

### 1.1 正式角色與責任

本節對齊母版 Workflow §1.1 之跨專案工程角色（局部導入；**不**全面 Adoption；**不**提高 `STANDARDS_VERSION`）。不另建第二套驗收制度；四態、Independent CR、Owner Acceptance、SHA 追溯仍以既有權威為準。**不得**將工程角色與固定作業系統帳號、管理員名稱或私人絕對路徑綁定。

#### Implementation Agent（實作角色）

**負責：** 需求與規格分析；文件／程式實作；TDD、Regression 與必要品質檢查；經授權之 Commit、Push、PR；經 Owner 正式授權之 Merge；Merge 後 master CI 核對；Closeout 文件及工程狀態更新（含永久封存與暫存清理狀態欄，見 §2.12）；將必要工程證據輸出至**授權 Temp 工作區**；提出待清理目錄清單與封存需求說明。

**不得：** 以自我檢查冒充 Independent CR；擅自更新私人 `BACKUP_INDEX` 或寫入私人 Backup Root；執行正式結案後之例行 Temp 清理（移交 Owner／Owner Archive Agent）。

#### Independent CR Agent（獨立審查角色）

**負責：** 獨立 Code Review；依風險選擇隔離環境；必要獨立 Regression；治理情境及適用驗收條件核對；Findings、Notes、剩餘風險及審查結論；完整審查報告與執行證據；Evidence Index、受驗 SHA、環境資訊、必要檔案及 SHA-256 清單；將審查證據輸出至授權 Temp 供移交。

**不得：** 擅自修復 Findings；修改受審 Repository；代替 Owner 作正式驗收裁決；因審查而取得私人 Backup 存取權；執行結案 Temp 清理。

#### Owner Archive Agent（Owner 授權封存與清理角色）

於 Owner 指定之**可信執行環境**啟用，屬既有 Owner 授權下之**執行角色**，**不是**新的工程驗收或決策角色。沿用 Owner 可信執行環境及既有 Backup 權限，不另建立憑證或存取制度。

**負責：** 接收 Implementation／Independent CR 產出之工程證據；核對報告、索引、受驗版本及完整性；使用 Owner 指定之唯一 Backup Root；依 SHA-256 去重與 Canonical Evidence 完成永久封存；逐檔核對來源與目的地 SHA-256；追加／更新私人 `BACKUP_INDEX`；保存 Merge、master CI、Final Acceptance、Closeout 等必要證據；依 Backup Policy §7 核對清理條件並執行符合條件之可重建 Temp 清理；保存清理紀錄及容量觀察。

**不得：** 代替 Owner 作 Final Acceptance、風險接受、正式發布或其他授權裁決；因具較高技術權限即推論已取得所有操作授權；直接執行低權限開發身分可任意修改之未受信任程式、Hooks 或 venv 作為正式封存／清理依據。

**啟用狀態（本產品）：** 制度保留；**目前暫緩啟用**。啟用前，永久封存、`BACKUP_INDEX` 更新及結案清理由 **Owner** 於適當可信執行環境集中處理。

#### Owner 本人

**負責：** 工程契約與規格裁決；Final Acceptance；Findings 與剩餘風險裁決；Git 與各階段授權；指定可信執行環境；指定唯一 Temp Root 與 Backup Root；核准延後項目、正式 Release 及下游 Adoption。

**最終決策權不得由任何 Agent 代行。**

---

## 2. 各階段要求

### 2.1 PRD / SPEC

- 定義需求、業務規則、技術規格及驗收條件。
- 修改前先閱讀：
  - [`docs/prd/PRD.md`](prd/PRD.md)
  - [`docs/spec/SPEC.md`](spec/SPEC.md)
  - 欄位契約（SPEC §8 等）
  - 既有測試與 [`docs/test/TDD_STATUS.md`](test/TDD_STATUS.md)
- 規格變更採**增量修改**，不任意破壞既有契約（尤其財務、FIFO、費用、TRUNC／尾差、A～W 報表）。
- 未確認業務決策（PRD §11）不得由 Agent 自行假定。

### 2.2 TDD

完整政策見 [`docs/test/TDD.md`](test/TDD.md)。摘要：

| 階段 | 要求 |
|---|---|
| **RED** | 先建立可重現需求或 Bug 的失敗測試；失敗須來自「預期業務行為尚未滿足」 |
| **GREEN** | 最小必要實作；不得刪除或弱化驗收斷言 |
| **REFACTOR** | 可改善結構；不得改變既有業務行為；相關測試保持通過 |
| **REGRESSION** | 執行相關測試與完整 `uv run pytest -q`；更新 `TDD_STATUS.md` |

額外硬性規則：

- 保留真實測試輸出與必要證據（見 `TDD_STATUS.md`）：含適用之 Passed／Failed／Skipped／XFailed／XPassed 與 Exit Code。
- **不得**只為了通過測試而放寬財務斷言。
- 測資分層見 §2.2.1 與 [`AGENT_INTEGRITY.md`](AGENT_INTEGRITY.md) §2.2.2：日常／公開 CI 用合成或公開安全 fixture；經授權私人驗收須符合 Private Fixture Gate；**禁止**以正式 DB／正式報表／原始對帳單作為一般自動化測試的可寫入目標。
- 既有「先實作後補測」屬特徵化／回歸，不得偽稱為當次 TDD 完成。
- Pytest Exit Code `0` ≠ 所有案例／需求已通過；分層語意見 §4 與 Pending `VP-TR-004`。

### 2.2.1 測資與自動化邊界（三層）

| 層 | 允許 | 禁止 |
|---|---|---|
| **日常 TDD／公開 CI** | 合成測資、公開安全 Fixture、`tmp_path` 或其他適當隔離測試資料 | 載入私人交易資料；讀寫正式 DB |
| **私人資料驗收**（須 Owner 授權） | 經授權之 REAL_DERIVED、Golden Case 或其他可信私人測資之**隔離**自動化驗收 | 上傳私人資料至公開 Git／CI；錯誤訊息洩漏私人財務數值；繞過既有 Private Fixture Gate；缺測資時虛構 PASS |
| **正式資料** | （非一般自動化測試目標） | 未授權讀取／修改／複製正式交易 DB、正式報表、原始對帳單；將其作為一般自動化測試可寫入目標 |

私人資料驗收另須：gitignore／敏感保護、最小必要資料、隔離 DB／輸出路徑、可信且獨立的預期結果。缺少必要私人測資 → 對應需求維持 **`PENDING`**。不得以合成資料冒充真實資料驗收。**不得**修改既有 Private Fixture Gate 或產品測試程式（除非另授權）。

### 2.3 Git Commit

- 使用**功能分支**開發（勿直接在 `master` 上累積未審變更）。
- 將程式碼、測試與文件依合理範圍提交；Commit 應清楚描述修改目的。
- Commit message 格式遵守 [`.cursor/rules/commit-rule.mdc`](../.cursor/rules/commit-rule.mdc)。
- **不得**將下列內容加入 Commit：
  - 正式資料庫（如 `data/trading.db`）
  - 券商原始交易資料／真實對帳單
  - 機密資訊（Token、密碼、`.env`）
  - 無關檔案（本機計畫草稿、臨時 patch、個人筆記等，除非任務明確要求）
- **Agent 權限**：僅在使用者**明確授權**本任務建立本機 Commit 時才可 `git commit`；**不得**自行擴張至 Push、開 PR 或 Merge。

### 2.4 Git Push

- 原則上由**使用者親自執行**，或以任務內**明確授權**之方式執行。
- **個人 GitHub Token／過寬寫入權限**：Agent **禁止**自行取得、索取、貼入對話，或要求發放過寬權限來完成 Push。
- **Owner 已配置、且符合 Owner 核准範圍的專案限定遠端存取**（例如已登入之 `gh`、Owner 安置之專案限定憑證）：
  - **配置 ≠ 操作授權**；僅可用於**該次任務已明確授權**的遠端動作；
  - 必須落在 Owner 核准之 Repository／scope 內；**禁止**讀取、輸出、複製機密明文或自行擴大權限；
  - **公開唯讀查核**（例如已授權之公開頁面／PR 狀態讀取）與**寫入類操作**分開；寫入仍須個別授權。
- **Cursor Agent 禁止執行 Force Push**（含 `--force`／`--force-with-lease` 等改寫遠端歷史的推送）。**無例外。**
- **不得**因一般工作授權（含「請 Push」「請同步遠端」）而解除 Force Push 禁令。
- 如確實需要改寫遠端歷史，**須由使用者親自評估與操作**；Agent 可說明風險，但不得代為執行。
- 一般（非 force）Push 仍依使用者明確授權執行；未授權時 Agent 停在本機變更／文件審查階段。
- GitHub Ruleset／分支保護**不取代** Independent CR、Owner Final Acceptance 或 Merge 授權。

### 2.5 Pull Request

- 原則上由**使用者建立 PR**。
- PR 應包含：
  - Summary（做了什麼、為什麼）
  - 變更範圍（檔案／模組）
  - 測試證據（本機 pytest／相關案例；連結或貼上摘要）
  - 風險（財務、資料、相容性）
  - 待驗收項目（UAT checklist）
- 目標分支原則上為 `master`。
- 若使用 Stack／相依分支，須先確認分支依賴與合併順序。
- Agent 未獲明確授權時，**不得**自行 `gh pr create` 或等同操作。

### 2.6 GitHub Actions CI

以 [`.github/workflows/pytest.yml`](../.github/workflows/pytest.yml) 為**唯一實際設定依據**（勿臆造未寫入 YAML 的步驟）。

目前實際行為（以 YAML 為準）：

| 項目 | 實際內容 |
|---|---|
| 觸發 | `push` → `master`；`pull_request` → `master`；`workflow_dispatch` |
| 權限 | `permissions.contents: read`（最小讀取） |
| Jobs | 並列 **`lint`（ruff）** 與 **`pytest`**（互不 `needs`；風格失敗不取消回歸測試） |
| 環境 | `ubuntu-latest`；Python **3.11**；`astral-sh/setup-uv`（pin commit） |
| 依賴 | 各 Job：`uv sync --locked --dev` |
| Lint | `uv run --locked ruff check .`（規則唯讀 `pyproject.toml`；不 `--fix`） |
| 測試 | `uv run --locked pytest -q` |
| Checkout | `persist-credentials: false`（避免步驟內遠端寫入） |

硬性規則：

- **不**使用個人 PAT 或不必要的 Secrets 跑此 workflow。
- CI **不得**自動 Push、修改正式資料或 Merge。
- CI Failure **必須先調查**，不得忽略後強行往下走。
- **CI 通過不代表人工 UAT 通過**；**Ruff 綠燈不代表可自動取得 Merge 授權**。
- **本機 `uv run pytest`／`ruff check` 通過不代表 GitHub CI Success**（環境、鎖定依賴、觸發條件可能不同）。
- GitHub CI、人工 Code Review、財務 UAT **不可互相替代**。
- 未實際跑過的遠端 CI：工程驗收層標 **`PENDING`**（Reason 可註原用語 `NOT_RUN`）；不得標 `PASS`。

### 2.7 Code Review

由 Independent CR Agent（或同等獨立 Reviewer）檢查（與 Implementation Agent 角色分離）：

- 程式邏輯
- 安全性（機密、路徑、資料外洩、權限）
- 財務計算（FIFO、TRUNC、費用、守恆）
- 測試覆蓋與邊界條件
- 規格與實作一致性
- 是否破壞既有功能／契約
- 工程四態與 Pending 登記是否被規避（見 Integrity）

輸出結論之一：

- `PASS`
- `PASS WITH NOTES`
- `FAIL`

每個問題應提供：**嚴重程度、檔案、行號、原因、建議**（建議含 Finding ID、Evidence、Violated Rule、Verification Method）。

- Code Review **不得**自行修改程式或 Merge，除非另有明確授權。
- Review 通過不取代 UAT。
- 實作 Agent **不得**以自我檢查冒充 Independent CR。

### 2.7.1 Independent CR 證據移交

Independent CR 完成後，審查方應於授權 Temp 工作區交付至少：

1. 審查報告（結論、Findings、Notes、剩餘風險）。
2. Evidence Index（含受驗 SHA、環境、命令摘要）。
3. 必要原始執行紀錄或可追溯引用。
4. 檔案清單與各檔 SHA-256。
5. 待 Owner／Owner Archive Agent 封存之說明（含是否可重建環境）。

移交後，**不得**由 Implementation／Independent CR Agent 自行刪除該 Temp 中待封存證據。封存與清理見 [`BACKUP_AND_ARTIFACT_POLICY.md`](BACKUP_AND_ARTIFACT_POLICY.md) §7.6。

### 2.8 UAT（使用者驗收）

由**使用者**進行業務驗收。自動化 pytest 全綠**不能**取代 UAT。

對財務功能，至少確認：

1. 原始交易與正規化資料一致
2. FIFO 股數與配對正確
3. 買進成本、賣出收入及已實現損益正確
4. TRUNC 與尾差規則符合 SPEC
5. 手續費、交易稅與利息歸屬正確
6. 原始交易與拆分片段金額守恆
7. 未配對交易與例外完整記錄
8. 正式資料庫、原始檔與歷史證據**未被覆寫**

UAT 必須使用可追溯的資料與證據（隔離 DB／時間戳輸出／audit／exceptions），並可寫入 `TDD_STATUS.md` 或專案 RCA／驗收紀錄。

#### 2.8.1 資料三類（強制區分；現行路徑表見下）

| 類別 | 含義 | 狀態 |
|---|---|---|
| Agent 開發及測試資料 | 日常 TDD、合成／公開安全 fixture、開發預設 DB 與 `output/uat_*` 等 | **已生效**（路徑以下表及 SPEC／CLI 為準） |
| 經授權的私人隔離驗收資料 | Owner 授權之 REAL_DERIVED／Golden／私人 UAT 副本；須 Private Fixture Gate | **已生效**（須個別授權） |
| Owner 正式營運資料 | 正式交易事實與正式報表 | 相對布局見下表；**正式模式**經 `TRADING_REPORT_PRIVATE_ROOT` 解析至外部根（見下） |

**正式資料外部根**：環境變數 `TRADING_REPORT_PRIVATE_ROOT`（須絕對路徑；不得與開發工作區重疊）。`--production` 時必須為可用目錄；未設定／無效／不可用 → 失敗，**禁止**靜默回退開發工作區，**禁止**繞過 OS 存取控制。開發模式：`reserved_*` 僅閘門身分（已設外部根時指向外部根）；`formal_*(production=False)` 與 CLI／backup／settings／歸檔操作預設固定專案內，不得因外部根已設定而改寫正式布局。正式資料操作僅 Owner 於可信環境為之；未授權不得讀寫現行正式庫。公開／通用文件**不得**寫入正式資料根實體路徑（僅環境變數或相對布局）；Release 執行根與正式資料根、Repository、授權 Workspace、工程 Backup Root **分層**，不得混用。資料敏感分級 L0～L4 與路徑揭露見 [`SECURITY_POLICY.md`](SECURITY_POLICY.md) §2／§3.1；契約另見 SPEC／CLI。

**UAT 產出路徑與隔離（強制慣例）**：

| 類型 | 路徑 | 說明 |
|---|---|---|
| Excel／稽核／例外／配對與守恆報表 | `output/uat_<主題>/` | **統一**寫入；含明細 xlsx、audit json、exceptions csv、FIFO 配對／未配對明細、價金費用守恆表等；勿寫到 `data/uat/**/results` 或其他散落目錄 |
| SQLite 測試副本／Backup 快照 | `data/uat/<主題>/` 或既有規範之 `data/uat_<主題>.db` | 僅隔離資料庫；**不**放 Excel／報表 |
| 正式 DB／正式報表 | `data/trading.db`、`data/complex_brokerage.db`、非 UAT 的 `output/` 子目錄 | **禁止**對正式資料庫執行 UAT 寫入（含 match／report／migrate／VACUUM）；不得覆寫歷史 UAT 時間戳檔 |

**每次 UAT 最低產出（人工可檢查）**：

1. FIFO 配對明細（含未配對）
2. 剩餘庫存可追溯資訊
3. 成本／收入／已實現損益（或同等稽核欄）
4. 數量守恆結果（`conservation_ok`／守恆表）
5. 例外清單（含 blocking 與非 blocking）

有 **blocking** 例外時，明細報表檔名必須標示 **DRAFT**（使用 `--allow-partial`）；不得以正式檔名冒充已清帳。無 blocking 才可產正式（非 DRAFT）明細。

`output/` 與 `data/` 已由 `.gitignore` 排除，真實 UAT 明細與 DB 副本不上傳 Git。CLI 範例：`report detail --allow-partial --output-dir output/uat_<主題> --db <隔離副本>`（`--db` 置於子命令參數之後）。

UAT **個別檢查項目**之工程驗收結果使用四態（`PASS`／`FAIL`／`PENDING`／`N/A`）；產品既有 UAT／Golden **整體裁決語意**保留，**不得**另建工程 Overall PASS 聚合器，也不得以合成測試冒充真實資料 UAT。

### 2.9 Merge

只有同時符合以下條件，才可合併：

1. 規格符合需求（PRD／SPEC）
2. TDD 與本機 REGRESSION 通過（若經 §2.9.1 **純文件例外**正式裁決不適用本機完整產品 Regression，該項標 `N/A` 並附依據；**不得**將未執行測試標 `PASS`）
3. GitHub CI Success
4. Code Review 無未解決的阻擋問題（`FAIL` 或未解決阻擋項）
5. UAT 通過（適用時；文件／純基礎設施變更可依風險豁免，但仍須使用者確認）
6. **使用者明確授權 Merge**

合併後核對：

- GitHub PR 狀態
- Merge Commit
- 本機／遠端 `master` 同步
- master 上 CI 結果

**不得**因 PR 顯示 CLEAN／Checks 綠燈就自行 Merge。

### 2.9.1 Owner 決策：Regression 門檻與正式驗收順序（方案 A）

**Owner 選擇方案 A（Stage E.2）**：一般工程變更**保留**既有本機完整產品 Regression 合併門檻。
**不得**降低既有必要驗收門檻。**不得**要求日常單元測試一律重新建立 Clone。

#### 純文件本機完整 Regression 例外（有條件；不取消方案 A）

在**不取消**方案 A 之前提下，允許對符合下列**全部**條件之變更，豁免**本機完整產品 Regression**（即合併前不以完整 `uv run pytest -q` 產品回歸作為必要門檻）：

1. `git diff`（相對已受驗 Base／Candidate）可證明變更**僅**涉及授權文件、說明文字或工程追溯紀錄。
2. **不**涉及產品行為、財務契約、測試契約、依賴、CI、部署或正式資料操作變更。
3. Owner 已於**該次任務授權**中明確同意適用本例外。
4. Independent CR（或明示 Delta Review）核對實際差異符合上述條件。

強制邊界：

- **不得**僅因檔案副檔名為 Markdown（或位於 `docs/`）即認定適用。
- 豁免**僅**限本機完整產品 Regression；**不**取消其他適用品質檢查（例如 `ruff check`、遠端 CI、Independent CR／Delta、SHA 一致性與證據追溯、Owner Final Acceptance、既有財務及資料保護 Gate）。
- 經正式裁決**不適用**本機完整產品 Regression 者：該項工程驗證結果標 **`N/A`**，並記錄依據、差異範圍證明與 Owner 裁示。
- 條件已主張適用但尚未完成 Independent CR 核對／尚未裁決者：維持 **`PENDING`**；**禁止**將未執行測試標為 `PASS`；**禁止**覆寫歷史測試／驗收證據。
- Candidate 或變更範圍改變時，須**重新**核對豁免適用性。
- 本例外條款於**含本條款之變更正式合併進預設分支後**始生效；**不溯及既往**。修訂本驗收制度本身之變更，在新條款生效前仍依當時有效之方案 A 完成正式隔離 Regression（由 Independent CR 執行）。

正式 Regression／Ruff／完整 Pytest **不應**直接在持有正式交易資料的工作目錄執行；應於獨立驗收環境進行（見 §2.10）。適用純文件例外且已正式裁決 `N/A` 者，不要求為該豁免項另行執行本機完整產品 Regression；其餘非豁免檢查仍依風險與 §2.10 辦理。

**獨立驗收環境取得順序（增補；不改方案 A）**

1. **優先重用**已符合本輪風險之獨立驗收環境（正確 Candidate SHA、工作樹乾淨、未混入正式營運資料、適用鎖定依賴／venv）。
2. 若無合格環境，**經任務授權後**，僅得於 [`BACKUP_AND_ARTIFACT_POLICY.md`](BACKUP_AND_ARTIFACT_POLICY.md) 所定 **唯一 Temp Root** 下之 `trading_report` 專案子目錄建立 Worktree 或 Clean Clone；**不得**擅自另闢或擴張「授權工作區」。
3. **禁止**以 Windows／NTFS 帳號隔離取代版本核對、測試執行證據或 Candidate 一致性驗證。
4. **禁止**無必要每輪強制重建 Clean Clone。

建議工作順序（後續執行指引；**不**表示當下已取得 Runtime／Commit／Push 授權）：

1. Findings 文件修正（本輪）
2. 局部 Independent CR
3. Owner 授權 Commit，確立待驗收版本
4. 建立獨立驗收環境（適用且已裁決之純文件例外可略過「本機完整產品 Regression」步驟；其餘檢查仍須完成）
5. Lockfile 一致性驗證
6. Ruff／完整 Pytest（含必要 Regression 核對；分層證據見 §4／`VP-TR-004`；純文件例外已裁決者本機完整 Pytest 可標 `N/A`）
7. Push／PR／遠端 CI
8. Owner 授權 Merge

Stage F 中獨立環境、Lockfile、Ruff、Pytest 可依上述順序提前執行。
**Migration 副本**及**正式資料庫升級**仍為**另外授權**事項（見 `VP-TR-005`／`VP-TR-006`）；不得因本輪未執行 Runtime 而將其標為 `N/A`。

### 2.9.2 執行階段工作區與路徑確認

建立目錄、寫入工程產物、隔離驗證、複製證據、封存移交或清理前，應依當次風險確認實際目標路徑屬於 Owner 授權範圍，且必要存取條件足夠。完整原則（用途分界、優先重用授權 Workspace、Access Denied 處置、非指定暫存邊界、避免形式化檢查、技術中立）以 [`BACKUP_AND_ARTIFACT_POLICY.md`](BACKUP_AND_ARTIFACT_POLICY.md) **§1.3** 為權威；存取證據分層見 [`AGENT_INTEGRITY.md`](AGENT_INTEGRITY.md) §2.5。

執行要點（不重抄 §1.3 全文）：

1. 核對實際執行身分、Repository、工作區與資料夾用途；**不得**僅依目錄名稱、慣例或目前路徑推測操作位置。
2. **先確認**既有 Owner 授權專案 Workspace，再操作；**Temp Root ≠** 可寫入工作區；父目錄拒絕列舉 ≠ 授權子目錄不可存取。
3. ACL 配置 ≠ 運行時存取 ≠ 整體隔離驗收 ≠ 封存完整性 ≠ 實際復原驗證；依任務需要驗證讀寫／列舉，不做無關探測；**不得**自行改 ACL／提權／另建永久儲存根。
4. 工程證據與跨角色交接**優先**使用 Owner 指定且交接角色可存取之既有 Workspace；工具私有暫存（含 AgentStore）**不是**唯一交付位置或永久備份。
5. 優先重用合格環境與仍有效之路徑／存取資訊；避免不必要的帳號切換、重複驗證、重複文件及多餘資料夾。

本節**不**修改 §2.9.1 方案 A 或純文件 Regression 例外條款。

### 2.10 風險導向獨立驗收環境（Isolated Verification）

依**風險**選擇隔離程度；**不**預設一律 Worktree／Clean Clone。
產品 UAT 路徑細節見 §2.8；測資分層見 §2.2.1；備份／產物分類見 [`BACKUP_AND_ARTIFACT_POLICY.md`](BACKUP_AND_ARTIFACT_POLICY.md)。

#### 2.10.1 三層隔離（增補；原情境表仍適用）

| 層 | 含義 | 強制要點 |
|---|---|---|
| 1. Windows 獨立開發帳號及 NTFS | OS 身分與存取控制 | Agent **不得**繞過；不可用 → `PENDING` |
| 2. Git 工作區／Worktree／Clean Clone | 工程驗收用版本與工作樹隔離 | ≠ OS 沙箱；Temp 僅限 Backup Policy 唯一 Temp Root／`trading_report` 專案子目錄 |
| 3. Owner 可信正式程式與正式執行環境 | 正式作業入口 | **強制**：Owner 正式作業須使用**已經驗收、經核准、且具可追溯版本**的可信程式，以及 Agent **無權任意修改**的正式執行環境；**不得**以 Agent 仍可任意修改的工作樹、Git Hooks 或 venv 作為正式入口。**正式部署具體實作另案。** |

| 情境 | 隔離選擇 |
|---|---|
| 日常 TDD | **不強制**每次建立獨立 Clone；可用工作區＋合成／公開 fixture／`tmp_path` |
| CI（公開） | 遠端 Job 僅合成／公開安全資料；**不代表**本機已完成安全隔離 |
| 平行開發 | Git Worktree 可用（仍 ≠ OS 沙箱） |
| 正式版本驗收／正式 Regression（含持久化／敏感） | **優先重用**合格獨立環境；否則於授權 Temp（Backup Policy 唯一 Temp Root／專案子目錄）建 Worktree／Clean Clone；**避免**在含正式交易資料之工作目錄直接執行 |
| 經授權私人資料驗收 | 隔離環境＋Private Fixture Gate＋§2.8 路徑；最小必要資料；不上傳公開 Git／CI |
| 真實資料人工 UAT | 僅用**經授權**之必要測資＋隔離產出／資料路徑（§2.8）；**不得**直接操作正式資料 |
| Database Migration 驗收 | 使用**獨立資料庫**、可重建測試庫，或**經核准**的 DB 副本；**禁止**未授權對正式 DB 執行 Migration；另案授權 |
| 高風險（破壞性、權限擴大、不可逆） | 評估 Container／VM／權限隔離 |

共通強制：

- Worktree／Clean Clone **≠** OS 安全沙箱。
- **禁止**未授權讀寫正式／敏感生產資料庫或正式資料路徑；**禁止**未授權對正式 DB 執行 Migration。
- `git diff` 空僅證明所涵蓋 Git 路徑未異動，**不代表**正式 DB 或私人備份內容完整性已驗證。
- 驗收前檢查：外部路徑、環境變數、私人測資位置、獨立 venv、DB／產出路徑是否指向隔離位置。
- 缺環境或權限時，相關驗收項標 **`PENDING`**，登記於 [`test/PENDING_DATA_VALIDATION.md`](test/PENDING_DATA_VALIDATION.md)；不停止其他已具備條件的工作。
- 工程證據、Manifest、SHA、環境資訊及交接清單：寫入 [`BACKUP_AND_ARTIFACT_POLICY.md`](BACKUP_AND_ARTIFACT_POLICY.md) 所定**授權 Temp** 專案子目錄；**永久封存**由 Owner 或 Owner 指定之 Owner Archive Agent 於可信執行環境處理（Backup Policy §1.2／§7.6）。Implementation／Independent CR **不得**自行寫入 Backup Root。
- 合格隔離環境**優先重用**；結案暫存清理由 Owner／Owner Archive Agent 依 §7.3 執行。**永久封存與 INDEX 核對完成前，不得刪除必要 Temp 證據**；未封存標 **`PENDING`**，**不**因此重開已完成之工程結案。

### 2.12 Owner Final Acceptance、Merge、Closeout 與封存分界

| 階段 | 完成意義 | 不代表 |
|---|---|---|
| Owner Final Acceptance | Owner 接受候選進入合併／發布路徑（依任務契約） | 不代表已封存或已清 Temp |
| Merge | 變更進入預設分支 | 不代表 Closeout 文件或封存完成 |
| Closeout 文件 | 工程狀態／文件已同步到結案點 | 不代表永久封存或 Temp 已清 |
| 永久封存＋INDEX 核對 | 必要證據在唯一 Backup Root 且 INDEX 一致 | 不代表 Temp 已清；完整性核對 ≠ 復原驗證 |
| Temp 清理 | Backup Policy §7.3 全滿足後由 Owner／Owner Archive Agent 清理 | 不代表歷史 Temp 已授權清理 |

Closeout **必須**明確記錄永久封存及暫存清理狀態。尚未完成者應標 **`PENDING`**，**不得**以 `PASS` 或 `N/A` 掩蓋待辦。

封存可提前或 Merge 後集中；Owner 可集中處理多個已完成任務。未完成封存時相關 Temp **禁止**清理。GOV-01 等已工程結案任務**不因**永久封存 `PENDING` 而重新開啟。

---

## 3. Agent 權限邊界（強制）

| 動作 | 預設 | 例外 |
|---|---|---|
| 讀取規格／程式／測試結果 | 允許 | 不含未授權正式營運資料與機密明文 |
| 修改業務程式／測試 | 僅在任務授權範圍內 | 財務契約不得擅自放寬 |
| 本機 `git commit` | **禁止** | 使用者明確要求「請 commit」等 |
| 一般 `git push`（非 force） | **禁止** | 使用者明確要求 Push（仍不得擴張為 Force Push／PR／Merge） |
| Force Push／改寫遠端歷史 | **禁止** | **無例外**（僅使用者親自評估與操作；Agent 永不執行） |
| 建立／合併 PR | **禁止** | 使用者明確要求 |
| 取得／使用個人 GitHub Token 或擴大 repo 寫入權限 | **禁止** | 無例外（由使用者自行操作） |
| 使用 Owner 已配置之專案限定遠端存取 | **禁止** | 僅限任務已授權且符合核准範圍之遠端動作；**禁止**讀取／輸出／複製機密或擴大權限（見 §2.4） |
| 修改 `.github/workflows/*` | 僅在任務明確要求時 | 不得順便「加強」未要求的 CI 行為 |
| Owner 正式營運資料操作（正式營運 DB／正式報表／原始對帳單；含 L3 實體路徑） | **禁止**（Agent **不得**直接存取） | **僅 Owner** 於可信正式執行環境自行操作；**不得**將此解釋為授權 Agent 接觸正式營運資料；L0～L4 見 SECURITY_POLICY §2 |
| 於公開文件／回報揭露正式資料實體路徑 | **禁止** | 僅 `TRADING_REPORT_PRIVATE_ROOT` 或相對布局；Release 執行根依 SECURITY_POLICY §3.1／README §6.6 |
| 搜尋／探測／列舉／推測正式資料位置，或要求 Owner 提供實體路徑 | **禁止** | 部署僅需 Release 執行根＋啟動模板契約；正式根由 Owner 以 `$PSScriptRoot` 解析 |
| 讀取既有正式啟動腳本／正式設定／正式 DB（含為「核對路徑」） | **禁止**（Agent） | 僅 Owner 於可信正式執行環境操作；管理員權限 ≠ 任務授權 |
| Agent 經授權的私人隔離驗收（REAL_DERIVED／Golden／私人 UAT 副本等） | **禁止** | Owner **明確授權本任務**，且須符合 Private Fixture Gate、§2.8 隔離路徑與獨立預期結果；**不得**與正式營運資料混用或指向正式路徑 |
| Canonical Evidence 保護 | **禁止**刪除、刪改、覆寫、搬移冒充清理 | Backup Policy §7.1；**不得**放寬；**不存在**「一般 Owner 授權即可刪除 Canonical Evidence」之例外；INDEX 狀態欄僅 **Owner**／**Owner Archive Agent** 依 Backup Policy 更新（非刪除本體） |
| 歷史 FAIL 證據保護 | **禁止**刪除、刪改、覆寫、抹除或降級 | Backup Policy §7.1；**不得**放寬；**不得**以結案清理或 Owner 一般及另行清理授權作為例外；後續驗證結果應另行追加，保留歷史紀錄 |
| 私人 BACKUP_INDEX 保護 | **禁止**刪除或擅自改寫 | 僅 **Owner** 或 Owner 指定之 **Owner Archive Agent** 依 Backup Policy §1.2／§3 更新；Implementation／Independent CR **禁止**自行更新；應於授權 Temp 提供交接資料；索引操作細節留待 **GOV-06** |
| 歷史私人備份／歷史 UAT DB／歷史 UAT 輸出保護 | **禁止**刪改、覆寫或冒充清理 | Backup Policy §7.1；**不得**放寬；Owner **另行**明確授權 |
| 永久證據封存／寫入 Backup Root | **禁止**（Implementation／Independent CR） | **Owner**／**Owner Archive Agent**（於可信執行環境；Backup Policy §1.2）；**禁止**反覆嘗試寫入或修改 ACL；Archive Agent 目前暫緩啟用時由 Owner 執行 |
| 正式結案暫存清理（§7.3 例行清理） | **禁止**（Implementation／Independent CR） | 交清理候選清單；僅 **Owner**／**Owner Archive Agent** 且 §7.3 全滿足（Backup Policy §7）；見 §5.1 |
| 啟動 DEFERRED／強制新增 NOT_ADOPTED 工具 | **禁止** | Owner 明確授權（Owner Archive Agent 啟用亦屬此類） |
| 自行建立 Git Tag／冒充 Independent CR | **禁止** | Owner 明確授權（CR 另指派） |
| 以 Agent 可任意修改之工作樹／Git Hooks／venv 作為正式入口 | **禁止** | **無例外**（對齊 §2.10.1；正式部署另案） |
| 繞過 OS／NTFS／Cursor 存取控制 | **禁止** | **無例外** |
| 清理他專案／越出授權 Temp 範圍 | **禁止** | Owner **另行**明確授權本任務（**不含**刪除 Canonical Evidence） |
| 刪除 Backup Root Canonical Evidence | **禁止** | **無例外**（Agent 永不刪除；與一般 Owner 清理授權無關） |

---

## 4. 「通過」的定義（防混淆；分層）

| 名稱 | 意義 | 不代表 |
|---|---|---|
| **工具執行成功** | 已採用工具（如 `ruff check`、`pytest`）有真實執行證據且該次 **Exit Code** 符合該工具成功語意 | 不代表所有測試案例通過；不代表需求驗收；不代表真實資料業務驗收；不是 Overall 聚合 |
| **個別測試案例通過** | 單一 test node 已執行且斷言／契約成立（原生 Passed；非 skip 冒充） | 不代表同需求其他案例；不代表真實資料驗收 |
| **需求驗收通過** | 對應 PRD／SPEC／Pending 需求之必要證據齊備且通過（獨立預期結果） | 不因工具 exit 0、CI 綠燈或「跑了很多測試」自動成立 |
| **真實資料業務驗收通過** | 經授權私人測資／Golden／人工 UAT 等，且符合 Gate／隔離／獨立預期 | 合成測試通過 ≠ 本項完成 |
| **GitHub CI Success** | Actions 依 `pytest.yml` 在 PR／master 上 **lint 與 pytest Job 皆依 YAML 成功** | 不代表人工 UAT；不代表可自動 Merge；不代表所有需求驗收完成 |
| **人工 UAT 通過** | 使用者依業務清單驗收並留下可追溯證據 | 不因 pytest／CI 全綠而自動成立 |

Pytest／Regression 證據強制：

- 記錄適用之 **Passed、Failed、Skipped、XFailed、XPassed**（或同等摘要）與 **Exit Code**；Skipped／XFailed 須附**原因**。
- Exit Code `0` **不代表**所有測試案例及需求均已通過。
- 缺私人測資而跳過的測試 → 對應需求維持 **`PENDING`**。
- 已執行且符合明確條件 → 可標 **`PASS`**；已證實不符合 → 標 **`FAIL`**。
- 經 §2.9.1 純文件例外正式裁決不適用本機完整產品 Regression → 該項標 **`N/A`**（附依據／diff 範圍／Owner 裁示）；適用未決 → **`PENDING`**；**禁止**將未執行測試標 `PASS`；**禁止**覆寫歷史測試證據。
- **禁止**新建工程 Overall PASS 聚合器。詳見 `VP-TR-004`。

---

## 5. 建議的最小作業檢查表

開發／修復一個變更時：

1. [ ] 已讀相關 PRD／SPEC／TDD／Integrity／Pending（若相關）
2. [ ] RED 有真實失敗證據（若屬新需求／Bug）
3. [ ] GREEN 最小實作；財務斷言未放寬；測資分層符合 §2.2.1
4. [ ] REFACTOR（若有）後行為不變
5. [ ] 已採用工具分層記錄（Ruff／Pytest：Exit Code＋原生計數）；`TDD_STATUS.md` 已更新；skip→需求 PENDING
6. [ ] 無法完成的驗證已寫入 `docs/test/PENDING_DATA_VALIDATION.md`（不得虛構 PASS）
7. [ ] 正式 Regression 不在含正式交易資料之工作目錄執行（見 §2.9.1／§2.10）；若主張純文件例外，須具備 Owner 任務授權＋diff 證明＋Independent CR 核對，裁決前不得標 `N/A`／`PASS`
8. [ ] Commit 僅含授權範圍；無正式資料／機密／私人測資
9. [ ] 使用者 Push → 開 PR（含 Summary／測試／風險／待驗收）
10. [ ] GitHub CI Success；失敗已調查
11. [ ] Code Review：`PASS`／`PASS WITH NOTES`／`FAIL`（Independent；非實作自檢）
12. [ ] UAT／私人驗收（適用時）通過且證據可追溯；隔離路徑符合 §2.8／§2.10
13. [ ] 使用者授權後才 Merge；合併後核對 master／CI
14. [ ] **Temporary Artifact Cleanup**：必要 Evidence／交接與清理候選清單已寫入授權 Temp；永久封存／INDEX／結案清理狀態已標 `PENDING`／已完成／`N/A`（見 [`BACKUP_AND_ARTIFACT_POLICY.md`](BACKUP_AND_ARTIFACT_POLICY.md) §1.2／§7）；**不得**宣稱已完成 Owner 結案清理（若尚未執行）

### 5.1 Completion Report — Temporary Artifact Cleanup（固定區段）

後續工程 Completion Report（含 Development／CR／UAT／Handoff／Closeout）**須**包含：

```text
Temporary Artifact Cleanup：
- 本輪新增的暫存產物（含授權 Temp 證據／交接路徑之通用說明）
- 交接／清理候選清單（精確用途、受驗 SHA、是否可重建、封存需求）
- 實際刪除項目（Implementation／Independent CR 預設無正式結案刪除；若有須說明依據）
- 邏輯容量減少／實際磁碟剩餘容量變化（不得以邏輯 MB 冒充 OS 釋放；無量測則標 N/A）
- 保留項目及原因（含合格重用 Worktree／venv、尚未封存之必要證據）
- 永久封存／BACKUP_INDEX／結案清理狀態（PENDING／已完成／N/A）
- 尚需 Owner 於可信環境集中處理的項目
```

無適用項目時標 **`N/A`**。有必要證據尚未永久封存須標 **`PENDING`** 並保留 Temp 證據。**不得**未執行即宣稱已完成 Owner 結案清理或永久封存。

授權提醒：Implementation／Independent CR **負責產出與移交**工程證據及清理候選清單，**不得**自行執行永久封存、私人 `BACKUP_INDEX` 更新或正式結案清理（Backup Policy §1.2／§7）。結案清理由 **Owner** 或 Owner 指定之 **Owner Archive Agent** 於可信執行環境、且 §7.3 全滿足後執行（Archive Agent 目前暫緩啟用時由 Owner 集中處理）。歷史私人備份／UAT DB／Incident 資料須 **另行授權**（§7.5）。區分日常開發測試產物與正式結案證據清理；**不得**任意擴大刪除授權。

**清理分層（增補；權威細節見 Backup Policy §1.2／§7；不得藉本節放寬或另建第二套）**

| 類型 | 預設 |
|---|---|
| 工程證據／Manifest／交接清單／尚未永久封存之 Closeout 產物 | 寫入授權 Temp；Impl／ICR **保留並移交**；封存完成前**不得**刪 |
| Backup Policy 唯一 Temp Root／`trading_report` 專案子目錄內、經授權且仍供後續重用之合格環境 | **優先重用**；**不**因單次 Closeout 強制刪除 |
| 已永久封存且 INDEX 核對、§7.3 全滿足之可重建結案 Temp | 僅 **Owner**／**Owner Archive Agent** 例行清理 |
| Canonical Evidence | **禁止**刪除；不得以結案清理或一般 Owner 清理授權刪除；**不存在**可刪除 Canonical Evidence 的 Agent 例外 |
| 歷史 FAIL 證據 | **禁止**刪除、刪改、覆寫、抹除或降級；**不得**以結案清理或 Owner 一般及另行清理授權作為例外；後續驗證結果應另行追加，保留歷史紀錄 |
| 私人 BACKUP_INDEX | **禁止**刪除或擅自改寫；僅 **Owner**／**Owner Archive Agent** 依 Backup Policy §1.2／§3 更新；Impl／ICR 於 Temp 交交接資料；索引操作細節留待 **GOV-06** |
| 歷史私人備份／歷史 UAT DB／歷史 UAT 輸出／歷史 Temp | **禁止**以例行預授權刪除；須 Owner 另行清單授權（§7.5） |
| 正式營運資料 | **禁止**清理或搬移冒充清理 |

Temp 路徑**僅**得使用 Owner 指定的唯一 Temp Root 及其長期授權工作區／`trading_report` 專案子目錄；實際絕對路徑留於本機配置及私人 BACKUP_INDEX，**不**納入公開 Repository。**不得**擅自擴張授權工作區。技術寫入能力 **≠** 任務操作授權。若 Cursor／OS／NTFS 要求額外核准：停止並回報，禁止繞過。

---

## 6. 與既有規範的關係

- **不覆寫** PRD／SPEC 財務與欄位規格；流程文件只引用。
- **不重複** 在多份 `.mdc` 展開完整流程；詳細步驟集中於本檔。
- Python 風格以 [`docs/CODING_STANDARDS.md`](CODING_STANDARDS.md) 為準；本檔不另寫第二套風格指南。
- `TDD.md` 維持測試方法主文件；本檔引用其階段，不另寫第二套 TDD。
- `TDD_STATUS.md` 只記錄實際執行；計畫中的測試不得寫成已通過。
- 工程驗收狀態模型以 [`AGENT_INTEGRITY.md`](AGENT_INTEGRITY.md) 為準；待驗證清單以 [`test/PENDING_DATA_VALIDATION.md`](test/PENDING_DATA_VALIDATION.md) 為準（**不**另建母版同名 `VERIFICATION_PENDING.md`）。
- 規範版本與工具採用以 [`STANDARDS_VERSION.md`](../STANDARDS_VERSION.md) 為準。
- GitHub Workflow 行為以 YAML 為準；本檔表格若與 YAML 不一致，**以 YAML 為準**並應修正本檔。

---

## 7. 已知既有衝突

| 項目 | 現況 | 狀態／建議 |
|---|---|---|
| Python 版本敘述 | 基準為 `.python-version`＝`3.11`、`requires-python = ">=3.11"`、CI `python-version: "3.11"` | **已修正**：`py-env.mdc` 由誤寫 3.13 改為 3.11 |
| `backend-rule.mdc` | 曾含 LLM／embedding 範本與 `cd backend` | **已修訂**（見 [`docs/audit/CODING_STANDARDS_ALIGNMENT.md`](audit/CODING_STANDARDS_ALIGNMENT.md)）：根目錄 uv；依賴以 `pyproject.toml` 為唯一權威；強制引用 `docs/CODING_STANDARDS.md` |
| Python 風格權威 | 曾缺集中文件 | **已新增** `docs/CODING_STANDARDS.md`；稽核見 `docs/audit/CODING_STANDARDS_ALIGNMENT.md` |
| Ruff／CI | Phase D：`pyproject` 已凍結 0.17.6 等效 `lint.select`；CI 並列 lint＋pytest | **已實施**（詳見 `CODING_STANDARDS` §7、`TDD_STATUS` Phase D）；Format／D 規則仍另案 |
| TDD 階段命名 | 口語常說 RED→GREEN→REGRESSION；`TDD.md` 含 REFACTOR | 以 `TDD.md` 四階段為準；本流程已對齊 |

其餘未決衝突**不阻斷**本流程文件生效；工具節奏決策見 Coding Standards 稽核報告。

---

## 8. 文件維護慣例（最小約束）

目的：避免第二套 Markdown／風格權威，並降低 Agent 誤讀歷史證據。

1. **權威不雙重維護**：流程→本檔；誠信／四態→`AGENT_INTEGRITY`；待驗證→`PENDING_DATA_VALIDATION`；風格→`CODING_STANDARDS`；TDD 方法→`TDD.md`；業務→PRD；技術／財務契約→SPEC；依賴→`pyproject.toml`；CI→`.github/workflows/pytest.yml`；版本→`STANDARDS_VERSION`。Rules 只做精簡指針（入口見 `AGENTS.md`）。
2. **相對連結**：自檔案位置計算；新增連結前確認 Git 已追蹤目標。
3. **現行 vs 歷史**：Class A／B（權威／操作）可最小修正過時指令；Class C（TDD_STATUS／RCA／UAT／audit）**保留史實**，僅追加具日期與基準 Commit 的後補說明。歷史 FAIL／PENDING_DATA **不得**抹除或降級。
4. **命令列區塊**：優先標 `powershell`（Windows）；並註明於專案**根目錄**執行。
5. **最小修改**：一次只修誤導、斷鏈與明確錯誤；不做全庫美化，不與 Python 重構混在同一 PR。
6. **證據索引**：見 README「證據與歷史文件索引」；RCA／UAT 檔頂應標明歷史快照性質。
