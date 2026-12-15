# Backup and Artifact Policy

本檔為 **trading_report** **備份與產物分類**的權威來源（精簡）。
本機實際絕對路徑僅記載於 Owner 本機設定與私人 `BACKUP_INDEX.md`；**不得**將私人絕對路徑硬編碼進本 Repository 通用文件。正式資料根實體路徑屬高度敏感（SECURITY_POLICY L3）；公開文件僅得使用 `TRADING_REPORT_PRIVATE_ROOT` 或相對布局。Release 執行根與正式資料根、Repository、授權 Workspace、本檔 Backup／Temp Root **分層**，不得混用（路徑揭露見 SECURITY_POLICY §3.1）。

流程／權限仍以 [`DEVELOPMENT_WORKFLOW.md`](DEVELOPMENT_WORKFLOW.md) 為準；誠信以 [`AGENT_INTEGRITY.md`](AGENT_INTEGRITY.md) 為準。
產品 SQLite 保全、Backup API、WAL 一致性及備份保留制度仍以現行 [`spec/SPEC.md`](spec/SPEC.md) 與產品契約為準。
制度來源：`python-engineering-template` `v1.1.0`／`1.1.0-template`（SHA `9bb9cb2a8bb4689533c4b1a3cbf517f2af1fb704`）。

---

## 1. 工程備份根（Owner 指定）

1. Owner 指定**唯一永久工程 Backup Root**（永久保存 CR／證據／封存等）。
2. Owner 指定**唯一暫存 Temp Root**（隔離環境、可重建工作副本、暫存產物）。
3. 本專案使用專案名稱 `trading_report` 作為下一層子目錄。暫存產物必須寫入該 Temp Root 專案子目錄；**不得**在 Repository 工作樹內建立 `_temp/`。
4. **禁止** Agent 擅自建立其他永久工程 Backup Root。
5. Owner 可於唯一 Temp Root 內配置**長期授權**之 Agent 工作區；本專案使用 `trading_report` 專案子目錄，再依任務建立工作目錄（含證據移交與交接清單）。
6. 長期授權工作區適用：Clean Clone、Worktree、Independent CR、Regression、UAT、獨立 venv、工程報告、證據移交及其他可重建暫存產物。
7. **不**強制每輪重新申請作業系統目錄權限，亦**不**強制每次重建完整環境；在已授權工作區內建立符合任務範圍之子目錄即可。**優先重用**合格 Worktree／venv。
8. **NTFS／技術寫入能力 ≠ 任務操作授權**；不得因具備寫入能力而擴大至歷史 Temp、其他專案、私人 Backup Root、正式營運資料，或未授權之封存／清理動作。
9. 實際 Temp／Backup 絕對路徑僅記載於 Owner 本機設定與私人 `BACKUP_INDEX.md`；**不得**寫入本 Repository 公開文件。

## 1.1 產品路徑分類（≠ 第二工程 Backup Root）

下列為**產品作業／驗收路徑**，與「工程永久 Backup Root」分層；**不得**把產品 SQLite 作業備份誤稱為第二個工程永久 Backup Root，也**不得**直接將所有 SQLite 備份認定為可重建或可刪除資料。

| 路徑／類型 | 角色 | 說明 |
|---|---|---|
| Owner 工程 **Backup Root** | 永久工程備份 | CR／RCA／驗收證據／Manifest／經授權封存；私人 INDEX 管理 |
| Owner 工程 **Temp Root** | 暫存／可重建 | 含長期授權 Agent 工作區與專案子目錄；Clean Clone、隔離工作樹、cache、可重生環境、證據移交暫存 |
| `data/backups/` | **產品 SQLite 作業備份** | CLI／Backup API 產出之作業備份；保全語意依 SPEC；**不是**工程 Backup Root；**不得**預設視為可刪 |
| `data/uat/` 或 `data/uat_*.db` | 隔離 SQLite 副本 | UAT／驗收用；非正式 DB；可否刪除依 Owner／任務，非自動可丟 |
| `output/uat_*` | UAT 產出 | Excel／audit／exceptions／配對與守恆等；可重建性視任務，歷史證據另有歸檔規則時從其規定 |
| `data/trading.db` 等正式 DB | 正式資料 | **禁止**未授權讀寫；非一般自動化測試目標 |

## 1.2 證據移交與永久封存（階段分界）

階段分界與角色定義見 [`DEVELOPMENT_WORKFLOW.md`](DEVELOPMENT_WORKFLOW.md) §1.1／§2.12。摘要：

| 階段 | 含義 | 執行者 |
|---|---|---|
| Owner Final Acceptance | 接受 Candidate／驗收裁決 | Owner |
| Merge | 合入受版本控管之變更 | 依 Workflow；須個別授權 |
| 工程 Closeout | 任務工程結案紀錄、交接清單、Temp 證據就緒；記錄封存／清理狀態 | Implementation／Independent CR（各依任務） |
| 永久證據封存 | 將必要證據納入唯一 Backup Root Canonical | **Owner**，或 Owner 明確指定之 **Owner Archive Agent**（於可信執行環境） |
| `BACKUP_INDEX` 核對 | 追加／更新私人 INDEX 狀態與對照 | 同上 |
| 結案暫存清理 | §7.3 全滿足後清理可重建 Temp | 同上（見 §7） |

補充：

1. Implementation／Independent CR Agent **僅**將工程證據、Manifest、SHA、環境資訊及交接清單寫入**授權 Temp** 專案子目錄；**不須**具備 Backup Root 寫入權限。
2. **禁止** Implementation／Independent CR Agent 反覆嘗試寫入 Backup Root，或為封存而自行修改 ACL。
3. 永久封存與 INDEX 核對**不是** Merge 的強制前置；允許 Merge／工程 Closeout 後由 Owner 集中封存（可一次處理多個已完成任務）。
4. 未完成永久封存或 INDEX 核對 → 該項標 **`PENDING`**；**必須保留**必要 Temp 證據；**不得**因此否定或重新開啟已完成 Final Acceptance／Merge／工程 Closeout，亦**不得**中斷後續可進行之工程開發。
5. **Owner Archive Agent**：制度上保留（執行角色，非決策角色；定義見 Workflow §1.1）。**目前暫緩啟用**；在啟用前，永久封存、INDEX 更新及結案清理由 **Owner** 於適當可信執行環境集中處理。本產品局部導入**不**代表全面母版 Adoption，**不**提高 `STANDARDS_VERSION`。
6. 保留既有 **SHA-256 去重**、**Canonical Evidence**、**歷史 FAIL** 及**唯一** `BACKUP_INDEX` 制度；來源與目的地 SHA-256 一致僅代表封存內容完整性，**不得**直接宣稱已完成實際復原驗證；**不得**平行發明第二套。
7. **不得**將工程角色與固定作業系統帳號、管理員名稱或私人絕對路徑綁定於本檔。

## 1.3 工作區辨識、用途分界與存取確認（Local Extension；對齊母版 PR #19）

> **Local Extension：** 對齊母版 `python-engineering-template` PR [#19](https://github.com/poyu88/python-engineering-template/pull/19)／Candidate `64b882b`／Merge `c72db8b` 之工作區治理（母版 Backup §1.1）。本產品既有 **§1.1 產品路徑分類**與 **§1.2 證據移交／永久封存**保留不動；本節為**工程 Workspace／Temp／存取確認**操作辨識權威。執行階段見 [`DEVELOPMENT_WORKFLOW.md`](DEVELOPMENT_WORKFLOW.md) §2.9.2；存取證據分層見 [`AGENT_INTEGRITY.md`](AGENT_INTEGRITY.md) §2.5。**不得**另建第二套 Workspace Policy。**不**提高 [`STANDARDS_VERSION.md`](../STANDARDS_VERSION.md) Adopted tag。

### 1.3.1 辨識與權威來源

Agent 於任務相關寫入、複製、隔離驗證、封存移交或清理前，應核對：實際執行身分、目前 Repository、工作區位置，以及各資料夾用途。工作區位置以既有本機配置、Owner 當次／既有指示，以及本檔與 Workflow 為準。**不得**僅依目錄名稱、慣例、目前所在路徑或推測決定操作位置。

### 1.3.2 目錄用途分界（不得互相替代）

應明確區分下列位置；用途與權限邊界不同，**不得**互相替代：

| 類型 | 用途（摘要） |
|---|---|
| Repository／開發工作區 | 版本控管之程式與正式文件 |
| Owner 指定之 Temp Root | 暫存根；**不等於** Agent 可寫入工作區 |
| 長期授權之工程 Workspace | Temp Root 下 Owner 已授權之開發／審查暫存工作區（§1 第 5–7 點） |
| 專案專用暫存或驗收工作區 | `trading_report` 專案子目錄內依任務建立之工作目錄 |
| Canonical／私人永久 Backup Root | 永久封存之 Canonical Evidence 根；Implementation／Independent CR **不得**擅自寫入 |
| 正式營運資料區／產品正式路徑 | 正式 DB／報表／原始對帳單等；未授權不得接觸（並見 §1.1）；公開文件不寫實體根路徑 |
| Release 執行根（已驗收程式／venv） | 與正式資料根分離；公開文件可寫核准之 Release 根寫法（SECURITY_POLICY §3.1）；**不是**正式資料根 |
| 產品作業路徑（§1.1） | `data/backups/`、`data/uat*`、`output/uat_*` 等；**不是**工程 Backup Root |
| IDE／Agent 工具自身暫存（含 AgentStore） | 工具 Cache、工作階段產物等；**不是** Owner 指定之正式證據移交位置或永久備份 |

強制：

- **Temp Root ≠** Agent 可寫入工作區。可通行某個父目錄，**不代表**可以列出、建立或修改其中內容。
- **父目錄拒絕列舉／寫入（Access Denied），不等同**其下已授權專案子目錄不可存取。
- 技術寫入能力仍 **≠** 任務操作授權（§1 第 8 點）。

### 1.3.3 操作前路徑與必要權限確認

在建立目錄、寫入工程產物、執行隔離驗證、複製證據、封存或清理前，應**先確認**既有 Owner 授權之專案 Workspace，再依當次操作風險確認：實際目標位置、是否屬於授權範圍、所需讀取／通行／寫入／列舉能力，以及實際存取條件是否足以完成任務。

- **ACL 配置**、**實際運行存取**、**整體隔離驗收**、**封存完整性**與**實際復原驗證**分開判定（對齊 Integrity §2.5）；彼此**不得**互相冒充。
- **不得**僅因 ACL 顯示允許，即宣稱所有實際操作均可完成。
- 實際讀取、寫入及列舉能力之驗證，應**依任務需要**為之；**不得**進行無關探測，亦**不得**接觸正式資料來證明隔離有效。

### 1.3.4 優先使用既有授權 Workspace

工程產物、驗收證據、隔離環境及**跨角色交接**資料，應**優先**使用 Owner 指定、且交接相關角色可存取之既有授權 Workspace。**不得**無必要另建 Temp Root、第二套工作區、平行備份制度，或自行擴張原有授權範圍；**不得**依賴 IDE 私有暫存（含 AgentStore）作為唯一交付位置。若工作區存在且符合安全及驗收要求，應合理重用（對齊 Workflow §2.9.1）。

### 1.3.5 Access Denied 處置

發生存取拒絕時，應優先核對：路徑是否正確；目標是否為正確目錄層級；是否已存在授權專案子目錄；實際執行身分是否正確；所需操作是否超出授權；ACL 或工具環境是否有額外限制。

- **不得**立即將所有存取拒絕判定為整體安全隔離通過或失敗。
- **不得**自行修改 ACL、取得所有權、提升權限、觸發系統提權對話、繞過存取控制，或另建永久儲存根。
- 若仍無法完成相關工作：依工程四態標 `PENDING` 或 `FAIL`（依具體證據）；**不得**阻斷其他具備合法條件的工作。

### 1.3.6 非指定暫存位置的使用邊界

IDE／Agent 工具自身的暫存區（含 AgentStore）**不得**自動視為 Owner 指定之正式工程證據移交位置或永久備份。若工具限制使必要證據暫時留在非指定暫存位置：

1. 必須如實記錄實際位置。
2. **不得**宣稱已完成授權 Workspace 移交。
3. 應於條件允許時，將必要證據移交至既有 Owner 授權、交接角色可存取之工作區。
4. 未完成移交與適用封存核對前，**不得**將該證據視為已完成永久封存。
5. **不得**擅自刪除唯一來源。

### 1.3.7 避免形式化檢查與管理成本

路徑及存取確認應依實際工作需要進行，**不是**每個操作都強制重複完整檢查。原有資訊仍有效時可以重用。當執行身分、Workspace、目標路徑、權限需求或隔離條件發生實質改變，或出現非預期存取失敗時，才依實際風險重新確認。優先重用合格環境；**避免**不必要的帳號切換、重複驗證、重複文件及多餘資料夾。**不得**為滿足形式規範，建立多餘的路徑掃描、目錄或自訂檢查工具。

### 1.3.8 技術中立與可移植性

上述原則適用於不同作業系統及開發工具。本 Repository 通用治理正文**不得**硬編碼個別 OS 使用者名稱、私人絕對路徑、特定 IDE／Agent 暫存實際路徑。本機實際路徑僅記載於 Owner 本機設定與私人 `BACKUP_INDEX.md`。

## 2. 永久 vs 可重建（工程層）

| 永久保存（工程 Backup Root／指定封存） | 通常不作為工程永久備份 |
|---|---|
| CR／RCA 報告、驗收證據、SHA-256 Manifest、Evidence ID Map、被移出之實驗程式 | Clean Copy 整樹、mutation 工作副本、`.venv`、cache、可重生環境 |
| 經授權封存之真實對帳單／Golden 私人證據（**不得**入 Git） | 僅任務需要之暫存 Temp 產物 |

原則：

- **一個專案只有一個永久工程 Backup Root。**
- **產品 `data/backups` 不構成第二個工程 Backup Root**，但其內容可能具資料保全價值，刪除／搬移須依 SPEC／Owner 授權。
- **已有相同 SHA-256 的資料，不重複備份。**
- **歷史證據永久保留；可重新生成的環境不永久保存。**
- **Backup／正式 Repository／共用 Cache／他專案**之搬移與刪除，必須有路徑對照及 **Owner 明示授權**（不在例行 Temp 預授權範圍）。
- **可重建 Temp** 之例行清理依 §7；執行者僅 **Owner** 或 Owner 指定之 **Owner Archive Agent**；不得以「任務 CLOSED」或目錄名稱單獨推定可刪；封存與 INDEX 核對完成前不得刪必要證據。
- **禁止**搬移、刪除或重新分類既有私人備份實體檔案（除非 Owner 明確授權本任務）。

## 3. 命名與索引

- 子目錄建議：`YYYYMMDD_phase_action`。
- 既有歷史目錄**不強制改名**（避免路徑失效）；以私人 `BACKUP_INDEX.md` 記錄別名與對照。
- 每專案維護唯一 `BACKUP_INDEX.md`（Backup ID、Evidence ID、原路徑、Canonical 路徑、SHA、Retention、清理候選／TMP ID）。
- Evidence ID 沿用既有制度；不平行發明第二套。
- Temp 環境宜在 INDEX 登錄（TMP-*）：用途、對應任務、對應 Backup 證據、Retention=`temp`（由 Owner／Owner Archive Agent 維護）。
- 私人 `BACKUP_INDEX` 之追加／更新：由 **Owner** 或 Owner 指定之 **Owner Archive Agent** 執行。Implementation／Independent CR Agent **不得**擅自更新私人 INDEX；應在授權 Temp 提供足以登錄之交接資料（Evidence ID 建議、SHA 清單、路徑說明、清理候選）。

## 4. 複製與完整性

1. 先複製，再逐檔（或逐樹）SHA-256 核對。
2. 內容完全一致 → INDEX 記錄對應，**不**重複複製。
3. 內容不同 → **保留各版本**，禁止覆寫。
4. **禁止**修改已歸檔之原始 CR／證據內容。
5. **Backup 來源路徑**之刪除須 **Owner 明示授權**；預設只複製、不刪。
6. **可重建 Temp** 之刪除見 §7；清理紀錄寫入 **Backup**（不得只寫在即將刪除的 Temp 內）。
7. `git diff` 空**不代表**正式 DB 或私人備份內容完整性已驗證；SHA-256 一致 **≠** 實際復原驗證完成。

## 5. Git 與可移植性

- 私人備份、本機 Temp、真實對帳單、正式 DB、私人 Golden evidence、產品作業備份中的敏感內容 **不得**納入 Git Repository（與既有 `.gitignore`／Workflow 一致）。
- 正式文件以 Evidence ID／通用說明引用歷史；**不得**把私人絕對路徑、固定 OS 帳號或管理員名稱寫進通用 Markdown。
- **禁止**為備份制度開發未經授權的自訂工具或自動化框架（含自動清理服務／背景引擎）。
- **禁止**未授權讀寫正式 `data/trading.db` 或覆寫歷史 UAT 輸出。

## 6. Agent 禁令（摘要）

1. 不得自建第二永久工程 Backup Root。
2. 不得將 `data/backups` 誤當工程 Backup Root，也不得未授權刪除產品 SQLite 備份。
3. 不得未驗證即刪來源；不得刪 Backup／正式 Repository／共用 uv Cache／他專案；不得搬移／刪除／重分類既有私人備份實體。
4. 不得以整理為由改寫歷史報告結論。
5. Commit／Push／Merge／Backup 刪除權限仍分別授權。結案後可重建 Temp 之例行清理：僅 **Owner** 或 **Owner Archive Agent**，且 §7.3 **全部**滿足。Implementation／Independent CR Agent **禁止**自行結案清理，應移交清理清單。
6. 不得因 hardlink／邏輯檔案大小加總而宣稱「已釋放等量磁碟」；空間觀察僅作紀錄。
7. Implementation／Independent CR Agent：**禁止**寫入 Backup Root、反覆嘗試寫入 Backup Root、修改 ACL，或自行執行永久封存；應將證據與交接／清理清單置於授權 Temp。
8. Owner Archive Agent **不得**直接執行低權限開發身分可任意修改之未受信任程式、Hooks 或 venv，作為正式封存或清理之依據；**不得**代替 Owner 作 Final Acceptance／風險接受／發布裁決。
9. **禁止**刪除、覆寫或搬移冒充清理：Canonical Evidence、歷史 FAIL、歷史私人備份、正式營運資料、或其他專案資料。

---

## 7. Temp 生命週期與例行清理（Local Extension；對齊母版方案 B）

> **Local Extension:** Temporary Artifact Lifecycle（對齊母版 `995413c` Backup Policy §7 方案 B 之角色／條件／移交）
> **Upstream Integration / STANDARDS_VERSION:** **DEFERRED**（本節為產品局部導入；**不**全面 Adoption；**不**提高 `STANDARDS_VERSION`）
> **Target:** `python-engineering-template`
> 本節為 **trading_report** 暫存環境管理與清理之權威正文；其他文件僅得**引用**，不得平行重寫第二套清理規範。跨專案整合見 [`ENGINEERING_BACKLOG.md`](ENGINEERING_BACKLOG.md)。
> **Owner Archive Agent：** 制度保留；**目前暫緩啟用**。啟用前，封存／INDEX／結案清理由 **Owner** 於可信執行環境執行。

隔離方式選擇見 [`DEVELOPMENT_WORKFLOW.md`](DEVELOPMENT_WORKFLOW.md) §2.10；角色分界見同檔 §1.1。

### 7.1 生命週期與授權分層

```text
建立（最小必要隔離）→ 使用 → 證據封存至 Backup（報告／Logs／Manifest／環境資訊）
  → INDEX／Manifest 核對 → 標記 cleanup-eligible →（條件滿足）例行清理 → 清理紀錄存 Backup
```

可重建 Temp（Clean Clone、Worktree、獨立 `.venv`、cache 等）**不是**永久備份。正式驗收保存的是**證據與重現能力**，不是永久保存每次完整執行環境。Evidence 正式封存後，**不得**無理由永久保留整套可重建環境。

| 授權類型 | 適用範圍 | 預設 |
|---|---|---|
| **例行暫存清理（方案 B 預授權）** | 位於已核准專案 Temp Root／專案子目錄、INDEX 標為可重建 Temp，且 §7.3 **全部**滿足 | 由 **Owner** 或 Owner 明確指定之 **Owner Archive Agent** 執行；**不必**逐次另請刪除授權。Implementation／Independent CR Agent **不在**此執行者範圍 |
| **歷史／私人／用途不明清理** | 歷史累積 Temp、Owner 歷史備份、用途不明資料、他專案、Incident 相關 | **禁止**擴張例行預授權；須 **Owner 另行明確授權**（見 §7.5） |
| **永久工程備份** | Backup Root Canonical Evidence、`BACKUP_INDEX`、歷史 FAIL | **禁止**刪除；僅可依授權更新 INDEX 狀態欄 |

例行預授權**不得**解讀為通用刪除權，亦不得覆蓋 §2／§4／§6 對 Backup／正式資料／共用 Cache／他專案之限制。

### 7.2 例行清理預授權範圍

Owner 預授權：對位於**已核准專案 Temp Root／專案子目錄**、且 INDEX 標為可重建 Temp 之目錄，在 §7.3 **全部**條件確認後，由 **Owner** 或 Owner 指定之 **Owner Archive Agent** 執行例行清理。

Implementation Agent 與 Independent CR Agent：提供待清理清單（精確路徑、對應任務與受驗 SHA、用途、是否可重建、封存需求、尚未完成事項）；**不得**自行清理應移交 Owner 之結案暫存環境。

**不在預授權內（仍須明示授權或禁止）：**

- 正式 Git Repository／工作區
- 私人 Backup Root 及其中任何內容
- 共用 uv Cache（或其他共用套件 Cache）
- 其他專案路徑、用途不明資料、未入 INDEX 且無法確認用途者
- Junction／Symbolic Link／Reparse Point 指向上述禁區之目標
- 產品正式 DB、`data/backups` 作業備份、歷史 UAT 輸出（另依 SPEC／Owner）

**優先重用**既有安全且適用的工作目錄／venv／隔離環境；避免無必要的重複 Clean Clone 或大型完整備份。
不新增階段性中途清理制度；可重建 Temp 以**正式 Closeout 後集中清理**為預設節奏（仍須滿足 §7.3）。

### 7.3 清理條件（缺一不可 → 不得刪；標 PENDING）

以下八項**全部維持，不得放寬**。僅 **Owner** 或 **Owner Archive Agent** 得在條件全滿足後執行例行清理。

1. 對應任務已 **CLOSED**，或 Owner **明確同意終止**該環境用途。
2. 無進行中程序、待修復依賴、或後續工作仍指向該路徑。
3. 必要證據、Logs、環境資訊及唯一資料已完整封存至 Backup。
4. Manifest、`BACKUP_INDEX` 與封存內容已核對一致。
5. 受驗 Git SHA、依賴版本（如 `uv.lock`）、執行命令及環境可追溯；受驗版本可自遠端／本機再取得，或已有獨立可重建封存。
6. 無未提交之唯一變更或未封存資料殘留於該 Temp。
7. 清理對象路徑經解析後仍位於專案 Temp Root 之下；用途與範圍明確。
8. **安全防護**：逐項使用**精確完整路徑**；禁止對 Temp 根或不明路徑使用危險萬用字元／遞迴刪除；刪除前檢查並拒絕跟隨會越界的 Junction／Symlink／Reparse Point；不得刪「名稱相似」之他目錄。

任一條件不足 → **不得清理**；標 **`PENDING`**。

### 7.4 清理紀錄與容量誠實

每次例行清理須由執行之 Owner／Owner Archive Agent 在 **Backup** 寫入清理紀錄（建議 `CLEANUP_LOG` 或 INDEX 追加）：時間、授權依據（本節）、精確路徑清單、對應 TMP／Backup ID、條件核對摘要、空間觀察。
**保留**歷史 INDEX 與驗收證據；清理不得覆寫或刪除已封存證據。

空間觀察必須區分，且**不得**混用冒充：

- **邏輯檔案大小**（目錄內檔案 Length 加總）
- **目錄容量差**（清理前後該路徑存在與否／觀測）
- **OS 實際剩餘容量變化**（Free Space Delta）

NTFS hardlink／junction／symlink 可能使「刪除邏輯 MB」遠大於「實際釋放」；**禁止**將邏輯減少冒充 OS 釋放量。
父子目錄容量**不得**重複加總後宣稱可釋放空間。

### 7.5 歷史累積 Temp（首次／清單清理）

本政策生效前已存在之歷史 Temp，或未納入例行預授權範圍者，須另列**候選清單**並經 Owner 對該清單授權後才得刪除（即使任務已 CLOSED）。清單授權後，符合 §7.3 者可由 Owner／Owner Archive Agent 依本節執行。

**授權邊界**：核准本檔 §7 **不等同**授權清除任何既有歷史 Temp；例行清理預授權與歷史 Temp 之**個別清單授權**，必須分開。

### 7.6 跨身分證據移交

1. Implementation／Independent CR Agent 將必要證據置於授權 Temp，並提供交接清單。
2. Owner／Owner Archive Agent 核對後封存至唯一 Backup Root，並更新私人 `BACKUP_INDEX`。
3. **封存與 INDEX 核對完成前，不得清理對應 Temp。**
4. Owner 可集中處理多個已完成任務之封存與清理，以減少反覆切換執行環境。
5. 永久封存**不是**每個 PR Merge 的強制前置條件；允許 Merge 後集中封存。
6. Completion Report 須含 Temporary Artifact Cleanup 區段（見 Workflow §5.1）：記錄保留項、清理候選、封存／INDEX 狀態（`PENDING`／已完成／`N/A`）；**不得**未執行即宣稱已完成結案清理或永久封存。

### 7.7 禁止操作（清理場景；產品 Local Extension）

> **Local Extension（產品專屬）：** 以下延續 `d268291` 舊 §7.5 之清理場景禁令，補入對齊母版方案 B 後之正文；**不**放寬 §7.1～§7.6，**不**另建第二套清理制度。

- `git clean`；無差別刪除整個 Temp／Backup 父目錄或整個 `data/`／`input/`／`output/`。
- 刪除整個 Backup Root；擅自清理 Cursor AppData、共用 uv cache、其他專案。
- `git gc`／改寫 Git 歷史／強制刪功能分支（分支保留政策另遵 Workflow）。
- 開啟、查詢、Hash、複製或修改正式 DB；執行未授權 Migration。
- 為清理而建立無必要的大型完整備份。
