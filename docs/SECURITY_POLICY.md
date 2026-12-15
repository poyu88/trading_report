# Security Policy（trading_report 產品資安政策）

| 欄位 | 內容 |
|---|---|
| 文件角色 | 本產品**資安政策入口**（母版局部導入；非全面 Adoption） |
| 母版來源 | `python-engineering-template`＠`d890eba`／`docs/SECURITY_POLICY.md` |
| 規範版本 | 維持 [`STANDARDS_VERSION.md`](../STANDARDS_VERSION.md)＝`1.1.0-template`（**不**因本檔提高） |
| 不取代 | [`DEVELOPMENT_WORKFLOW.md`](DEVELOPMENT_WORKFLOW.md)、[`AGENT_INTEGRITY.md`](AGENT_INTEGRITY.md)、[`BACKUP_AND_ARTIFACT_POLICY.md`](BACKUP_AND_ARTIFACT_POLICY.md)、[`test/TDD.md`](test/TDD.md)、[`prd/PRD.md`](prd/PRD.md)、[`spec/SPEC.md`](spec/SPEC.md) |
| 工程驗收 | 僅四態 `PASS`｜`FAIL`｜`PENDING`｜`N/A`；**禁止**另建資安 Overall PASS |
| 待驗證權威 | [`test/PENDING_DATA_VALIDATION.md`](test/PENDING_DATA_VALIDATION.md)（沿用；不新建母版 VP 檔） |

衝突時：以較嚴格且仍有效之權威條款為準。本檔**不得**變更 FIFO／財務／報表契約。

---

## 1. 導入範圍（本產品）

本產品為 **CLI／本機 SQLite** 應用（無 Web 服務）。適用母版必要控制中與本攻擊表面相關者；Web 專屬條件控制標 **`N/A`**（無對應表面）。

| 主題 | 產品作法 |
|---|---|
| 正式／敏感業務資料 | 正式 DB、原始對帳單、正式報表；禁止未授權讀寫與入 Git |
| 測資三層 | 合成／公開安全 fixture；授權私人隔離；正式營運資料僅 Owner |
| 資料敏感分級 | L0～L4（見 §2）；與檔案容器 ACL／OS 權限分層 |
| 正式資料外部根 | 環境變數 `TRADING_REPORT_PRIVATE_ROOT`（見 §3、SPEC） |
| 路徑揭露 | 公開文件以環境變數／相對布局表示正式資料根；見 §3.1 |
| 可信正式執行 | REQ-P8／P8a：Owner 於可信環境執行已驗收版本；Agent 工作樹／Hooks／venv ≠ 正式入口 |
| 路徑安全 | 匯出／選單路徑正規化與允許根限制（既有 CLI 契約） |
| CSV／XLSX 匯出 | 既有逸出／文字型別控制；不得以文件警告冒充技術防護 |
| Log／例外 | 不得輸出憑證、Token、正式機密值 |
| 備份 | 產品 `data/backups`（或外部根下同等相對路徑）；完整性與復原分記（Backup Policy／REQ-I9） |
| CR／UAT／TDD | 資安審查併入既有 Independent CR／UAT／TDD；不另立制度 |

**未導入／不宣稱**：母版資安掃描工具 CI 閘道、全面 Web 控制、提高 STANDARDS_VERSION、平行驗收矩陣引擎、另建產品權限系統或為落地治理而修改產品程式。

---

## 2. 資料敏感分級與保護（L0～L4）

沿用母版 REQ-D1～D3、COND-D6 語意，並對齊產品 Workflow §2.2.1／§2.8。下列分級為 **Owner 已核准** 之資料敏感等級；用於判斷 Agent／文件／證據可攜內容，**不**取代測資三層、Private Fixture Gate、P8／P8a、正式資料隔離或工程驗收四態。

| 等級 | 分類 | 範例 | Agent 權限 |
|---|---|---|---|
| **L0** | 公開／非敏感 | 公開行情、合成資料、公開文件與公開契約 | **允許** |
| **L1** | 工程內部 | Schema、Migration、Revision ID、公開 Repository 內工程產物 | **依工程授權允許** |
| **L2** | 受限營運資訊 | 正式 DB revision、資料筆數、完整性結果、去敏感化日誌／摘要 | **個別授權**（可由 Owner 核准提供去敏感化結果） |
| **L3** | 高度敏感 | 正式交易、持倉、損益、個資、**正式資料實體路徑**、正式 settings／原始對帳單內容 | **禁止 Agent 直接存取** |
| **L4** | 機密憑證 | 密碼、API Key、Token、私鑰 | **禁止 Agent 存取** |

### 2.1 強制區分（不得混用）

1. **資料敏感等級 ≠ 檔案容器存取權限**：NTFS／ACL／目錄可讀寫，**不**自動構成該檔內 L2～L4 內容之任務授權。
2. **Repository 內 Schema／Migration／Revision（L1）** 可供工程作業依授權使用；**不得**因此推論可開啟正式 DB。
3. **正式 DB 的 Revision 等 L2 資訊**：僅得由 Owner 核准後，以**去敏感化**結果提供；取得 L2 **不等同**授權讀取 L3 內容或開啟正式庫。
4. **取得非敏感 Metadata（含 L1／經核准之 L2）≠ 授權直接開啟正式 DB** 或接觸 L3／L4。
5. **混合敏感內容的檔案**依其中**最高**敏感等級管理（例如含正式路徑或交易明細的筆記 → 至少 L3）。
6. **OS 管理員權限 ≠ Agent 任務授權**（對齊 Workflow §3／REQ-P*）。
7. **本分級不取代**既有測資三層制度、Private Fixture Gate、P8／P8a、正式資料隔離及四態驗證規範；衝突時採較嚴格且仍有效之條款。

### 2.2 與測資三層之對照（摘要）

- 日常 TDD／公開 CI：僅合成或公開安全 fixture（通常 L0；`tmp_path`／隔離 UAT）。
- 經授權私人／Golden：Private Fixture Gate；不上傳公開 Git／CI；不寫回正式資料（內容常達 L2／L3，依個案）。
- 正式營運資料（L3 為主）：**僅 Owner** 於可信正式執行環境操作；Agent 一般授權**不**構成接觸權。

---

## 3. 正式資料外部根（`TRADING_REPORT_PRIVATE_ROOT`）

| 規則 | 說明 |
|---|---|
| 環境變數 | `TRADING_REPORT_PRIVATE_ROOT`＝正式資料布局根（**必須為絕對路徑**；由 Owner 本機設定；相對路徑拒絕） |
| 相對布局 | `{root}/data/trading.db`、`{root}/data/complex_brokerage.db`、`{root}/data/backups`、`{root}/input`、`{root}/output`、來源歸檔與私人 workflow 設定等 |
| 正式模式（`--production`） | **必須**外部根已設定且為可讀目錄；未設定／無效／不可用 → **失敗**；**禁止**靜默回退開發工作區 |
| 開發模式 | 未設定外部根時維持專案相對 reserved／UAT 預設。已設定外部根時：`reserved_*` 僅作閘門身分（指向外部根）；`formal_*(production=False)` 與 CLI／backup／settings／歸檔**操作預設**仍固定專案內，**不得**因外部根已設定而改寫正式布局。開發模式不得取得正式資料操作權限 |
| 反重疊 | 外部根**不得**等於或位於開發 Repository／工作區之下，亦不得包含工作區（重疊 → 失敗） |
| 路徑 containment | 正式布局路徑解析後須仍位於外部根內（含 Junction／reparse 解析後檢查）；越界 → 失敗 |
| 正式 DB | **嚴格限定**外部根下 `data/trading.db`／`data/complex_brokerage.db`；禁止回退開發工作區 |
| 正式非 DB 路徑（F-04） | Settings／Source Archive **預設**位於正式根。Owner 可明示合法 input／output／backup／archive／settings 覆寫（含外部根外路徑），以支援正常帳單匯入與報表匯出。**禁止**將正式敏感路徑指向開發 Repository 工作區（受限制開發身分可任意存取）。管理環境完整隔離條件見 VP-TR-010（**PENDING**），不得提前宣稱已完成正式業務 UAT 或全部部署驗收 |
| 開發模式 | **禁止**操作正式資料外部根內任何路徑（含 Backup 來源／目的、UAT 命名但仍位於正式根內之 DB） |
| 硬編碼 | **禁止**在程式碼寫入正式資料實體路徑或 OS 帳號；公開文件路徑揭露見 §3.1 |
| 兩產品獨立 | 台股／複委託 DB、Schema、Migration、財務契約仍獨立；禁止跨產品讀寫 |
| 遷移／啟用 | 正式資料實際操作與啟用由 Owner 於可信環境為之；本政策不授權 Agent 遷移、開啟或讀寫現行正式庫 |

實作權威：`backend/config.py`（`resolve_private_root`／`reserved_*`／`formal_*`／`guard_dev_away_from_private`／`guard_production_away_from_dev_workspace`／`guard_operational_path`／`assert_path_contained`）、CLI `--production`、SPEC／PRD。

### 3.1 路徑揭露規範（公開／通用文件）

| 項目 | 公開文件允許寫法 | 禁止 |
|---|---|---|
| 正式資料根（L3） | 僅 `TRADING_REPORT_PRIVATE_ROOT` 或相對布局（如 `data/trading.db`） | 正式資料根**實體絕對路徑**；歷史私人資料根實體路徑；可直接揭露正式資料位置的操作指令範例 |
| 啟動範本 | 由 Release 部署作業交付；以 `$PSScriptRoot`／Process 層注入外部根；單一啟動腳本即可；**不**需要額外 `.env`；**不**納入公開 Repository Candidate | 在 Repository 提交含正式資料實體路徑的 `.env`、啟動腳本或設定；Agent 改寫 Owner 既有正式啟動腳本 |
| Release 執行根 | 得明示核准之 Release 根：`%USERPROFILE%\PrivateData\trading_report_release`（通用寫法；**不**綁定特定 OS 帳號；與正式資料根分層；更新流程見 README §6.6） | 將 Release 執行根與正式資料根、Repository、授權 Workspace、工程 Backup Root **混為一談**；要求 Owner 提供正式資料實體路徑；列舉 Release 父目錄或探測正式資料位置 |
| Repository／授權 Workspace／工程 Backup／Temp | 依 Workflow／Backup Policy；開發工作區路徑可作工程說明 | 不得藉工程路徑暗示或指向正式營運資料實體位置 |
| 歷史／證據 | 不覆寫歷史封存、不清除歷史證據、不改寫 Git 歷史；新文件與回報**不得重新輸出**已移除之私人實體路徑 | 為「文件完整」而把 L3 路徑抄回公開 Diff／報告 |

---

## 4. 最小權限與可信執行（REQ-P*）

- **REQ-P1～P7**：對齊 Workflow §3／`AGENTS.md`（技術能力 ≠ 任務授權；禁止繞過權限）。
- **REQ-P8**：正式／準正式變更、Migration、部署僅 Owner（或書面指定執行者）授權。
- **REQ-P8a**：高權限執行須同時具備（1）已識別版本之適用驗收，與（2）執行環境不被低權限開發身分任意修改。缺一不可。
- CI：維持現行 `.github/workflows/pytest.yml` 最小權限；本輪不改 CI。
- **不得**為落地本政策而修改產品程式或另建權限系統。

---

## 5. 安全程式設計（本產品表面）

| ID | 適用 | 產品要點 |
|---|---|---|
| REQ-S1 | Y | 使用者可控路徑正規化；匯出限制於核准根 |
| REQ-S2～S3 | Y* | 禁未信任輸入拼 shell／危險反序列化 |
| REQ-S4 | Y | Log／例外禁機密明文 |
| COND-S5／S5a | Y | SQLAlchemy／參數化；動態識別名僅允許清單 |
| COND-S6／S6a | Y | CSV 技術逸出與 XLSX 文字型別分證；不得改財務語意 |
| COND-S7～S10 | N/A | 無 Web／遠端服務表面 |
| COND-S11 | Y | 匯入類型限制、來源歸檔與路徑分離 |

\*有對應程式表面才強制。

---

## 6. 匯入、匯出、日誌與備份

- **REQ-I1～I3**：匯入可追溯；未信任匯入不直寫正式庫；匯出前確認無機密；日誌最小化。
- **REQ-I4／I8／I9**：Backup Policy；完整性核對 ≠ 復原驗證；產品 `data/backups` ≠ 工程 Backup Root。
- **COND-I5／I6**：CSV／試算表與真實資料 UAT 隔離產出。

---

## 7. 審查整合與事件

- 資安審查併入 Independent CR／UAT／Final Acceptance／Closeout（REQ-V1～V5）。
- 實作自檢 ≠ Independent CR。
- 疑似機密入庫、未授權存取正式資料 → 停止散佈明文、通知 Owner；Agent 不因此取得更高權限。
- 回報、Diff 摘要與證據**不得**重新輸出已自公開文件移除之正式資料實體路徑（L3）。

---

## 8. 權威交叉引用

| 主題 | 權威 |
|---|---|
| 權限／隔離／CR／UAT | `DEVELOPMENT_WORKFLOW.md` |
| 四態／反作假 | `AGENT_INTEGRITY.md` |
| 備份／暫存生命週期／工作區分界 | `BACKUP_AND_ARTIFACT_POLICY.md` |
| 路徑／CLI／DB 契約 | `spec/SPEC.md`、`prd/PRD.md` |
| 測試隔離 | `test/TDD.md` |
| 待驗證 | `test/PENDING_DATA_VALIDATION.md` |
| Agent 入口 | `../AGENTS.md` |
| 正式操作手冊（導覽） | `../README.md` §6 |
| 母版全文（參考） | 上游 `docs/SECURITY_POLICY.md`＠`d890eba` |
