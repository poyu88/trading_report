# Backup and Artifact Policy

本檔為 **trading_report** **備份與產物分類**的權威來源（精簡）。
本機實際絕對路徑僅記載於 Owner 本機設定與私人 `BACKUP_INDEX.md`；**不得**將私人絕對路徑硬編碼進本 Repository 通用文件。

流程／權限仍以 [`DEVELOPMENT_WORKFLOW.md`](DEVELOPMENT_WORKFLOW.md) 為準；誠信以 [`AGENT_INTEGRITY.md`](AGENT_INTEGRITY.md) 為準。
產品 SQLite 保全、Backup API、WAL 一致性及備份保留制度仍以現行 [`spec/SPEC.md`](spec/SPEC.md) 與產品契約為準。
制度來源：`python-engineering-template` `v1.1.0`／`1.1.0-template`（SHA `9bb9cb2a8bb4689533c4b1a3cbf517f2af1fb704`）。

---

## 1. 工程備份根（Owner 指定）

1. Owner 指定**唯一永久工程 Backup Root**（永久保存 CR／證據／封存等）。
2. Owner 指定**唯一暫存 Temp Root**（隔離環境、可重建工作副本、暫存產物）。
3. 本專案使用專案名稱 `trading_report` 作為下一層子目錄。暫存產物必須寫入該 Temp Root 專案子目錄；**不得**在 Repository 工作樹內建立 `_temp/`。
4. **禁止** Agent 擅自建立其他永久工程 Backup Root。

## 1.1 產品路徑分類（≠ 第二工程 Backup Root）

下列為**產品作業／驗收路徑**，與「工程永久 Backup Root」分層；**不得**把產品 SQLite 作業備份誤稱為第二個工程永久 Backup Root，也**不得**直接將所有 SQLite 備份認定為可重建或可刪除資料。

| 路徑／類型 | 角色 | 說明 |
|---|---|---|
| Owner 工程 **Backup Root** | 永久工程備份 | CR／RCA／驗收證據／Manifest／經授權封存；私人 INDEX 管理 |
| Owner 工程 **Temp Root** | 暫存／可重建 | Clean Clone、隔離環境工作樹、cache、可重生環境 |
| `data/backups/` | **產品 SQLite 作業備份** | CLI／Backup API 產出之作業備份；保全語意依 SPEC；**不是**工程 Backup Root；**不得**預設視為可刪 |
| `data/uat/` 或 `data/uat_*.db` | 隔離 SQLite 副本 | UAT／驗收用；非正式 DB；可否刪除依 Owner／任務，非自動可丟 |
| `output/uat_*` | UAT 產出 | Excel／audit／exceptions／配對與守恆等；可重建性視任務，歷史證據另有歸檔規則時從其規定 |
| `data/trading.db` 等正式 DB | 正式資料 | **禁止**未授權讀寫；非一般自動化測試目標 |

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
- **任何搬移與刪除，必須有路徑對照及適用授權**（見 §7.1：持續性暫存清理 ≠ 歷史私人／受保護資料通用刪除權）。
- **禁止**搬移、刪除或重新分類既有私人備份實體檔案（除非 Owner 明確授權本任務）。

## 3. 命名與索引

- 子目錄建議：`YYYYMMDD_phase_action`。
- 既有歷史目錄**不強制改名**（避免路徑失效）；以私人 `BACKUP_INDEX.md` 記錄別名與對照。
- 每專案維護唯一 `BACKUP_INDEX.md`（Backup ID、Evidence ID、原路徑、Canonical 路徑、SHA、Retention、清理候選）。
- Evidence ID 沿用既有制度；不平行發明第二套。

## 4. 複製與完整性

1. 先複製，再逐檔（或逐樹）SHA-256 核對。
2. 內容完全一致 → INDEX 記錄對應，**不**重複複製。
3. 內容不同 → **保留各版本**，禁止覆寫。
4. **禁止**修改已歸檔之原始 CR／證據內容。
5. 刪除舊位置須**獨立授權**；預設只複製、不刪。
6. `git diff` 空**不代表**正式 DB 或私人備份內容完整性已驗證。

## 5. Git 與可移植性

- 私人備份、本機 Temp、真實對帳單、正式 DB、私人 Golden evidence、產品作業備份中的敏感內容 **不得**納入 Git Repository（與既有 `.gitignore`／Workflow 一致）。
- 正式文件以 Evidence ID／通用說明引用歷史；**不得**把私人絕對路徑寫進通用 Markdown。
- **禁止**為備份制度開發未經授權的自訂工具或自動化框架。
- **禁止**未授權讀寫正式 `data/trading.db` 或覆寫歷史 UAT 輸出。

## 6. Agent 禁令（摘要）

1. 不得自建第二永久工程 Backup Root。
2. 不得將 `data/backups` 誤當工程 Backup Root，也不得未授權刪除產品 SQLite 備份。
3. 不得未驗證即刪來源；不得搬移／刪除／重分類既有私人備份實體。
4. 不得以整理為由改寫歷史報告結論。
5. Commit／Push／清理權限仍分別授權。
6. 不得修改私人 Handoff 或備份索引（除非 Owner 明確授權本任務）。

---

## 7. Temporary Artifact Lifecycle（Local Extension）

> **Local Extension:** Temporary Artifact Lifecycle  
> **Upstream Integration:** DEFERRED  
> **Target:** `python-engineering-template`  
> 本節為 **trading_report** 本地補充；**不**變更母版 standards 版本號；跨專案統一整合見 [`ENGINEERING_BACKLOG.md`](ENGINEERING_BACKLOG.md)。

### 7.1 授權分層（不得混用）

| 授權類型 | 適用範圍 | 預設 |
|---|---|---|
| **持續性暫存清理** | Agent **本輪自行建立**、已完成用途、可安全重建、且無 Evidence／Incident／獨有內容保存義務的暫存產物 | 任務 Closeout 時**應**清理；無需另問 Owner |
| **歷史私人資料清理** | Owner 歷史備份、歷史 UAT DB、私人副本、用途不明資料、他專案資料 | **禁止**擴張持續性授權；須 **Owner 另行明確授權** |
| **永久工程備份** | Backup Root Canonical Evidence、`BACKUP_INDEX`、歷史 FAIL | **禁止**刪除；僅可依授權更新 INDEX 狀態欄 |

**持續性授權僅適用** Agent 自行建立、已完成用途、可安全重建且無保存義務的暫存產物。  
該條款**不覆寫** §4／§6 對歷史私人資料、受保護備份、正式資料、Incident 及其他須獨立授權刪除之限制；**亦不得**將 §4「適用授權」或 §7.1 誤讀為通用刪除權。  
持續性授權**不得**解讀為可任意清理使用者歷史私人資料或共用父目錄（Temp／Backup 父層可能含其他專案）。

### 7.2 任務開始時（強制）

1. **優先重用**既有安全且適用的工作目錄／venv／隔離環境。
2. **避免**無必要的 Clean Clone、重複 `.venv`、大型完整備份。
3. **記錄**本輪將新增的重要暫存路徑與用途（可寫私人筆記或 Completion Report；**不得**把私人絕對路徑寫進公開 Git）。
4. **預先區分**可丟棄產物 vs 必要 Evidence／Candidate／下一階段測資。

### 7.3 任務完成／暫停／交接時（Development／CR／UAT／Handoff／Closeout）

1. 執行 **Temporary Artifact Review**：檢查本輪產生的暫存資料。
2. 清理符合 §7.1 持續性授權者（含本輪 Clean Clone 的 `.venv`、可重建 cache、已歸檔後多餘的 Temp 工作副本）。
3. **保留**下一階段 Candidate、必要測資、Owner UAT／Independent CR／歷史 FAIL Evidence。
4. **不得**為保存少量 Evidence 而永久保留整個 Clean Clone 或虛擬環境；Evidence 應歸檔至 Backup Root（或既有正式 UAT 路徑）後再丟可重建環境。
5. 若清理已於 `BACKUP_INDEX` 登記的 Temp 來源，須更新 INDEX：原用途、可重建來源、清理原因、日期、刪除／部分保留狀態；**不得**中斷追溯或刪除 Canonical。
6. Completion Report 須含 **Temporary Artifact Cleanup** 區段（見 Workflow）；無適用項標 `N/A`。

### 7.4 容量與報告誠實性

- 區分：**邏輯檔案大小**、**目錄容量差**、**OS 實際剩餘容量變化**。
- NTFS hardlink／junction／symlink 可能使「刪除邏輯 MB」遠大於「實際釋放 GB」；**禁止**將邏輯減少冒充 OS 釋放量。
- 父子目錄容量**不得**重複加總後宣稱可釋放空間。

### 7.5 禁止操作（清理場景）

- `git clean`；無差別刪除整個 Temp／Backup 父目錄或整個 `data/`／`input/`／`output/`。
- 刪除整個 Backup Root；擅自清理 Cursor AppData、共用 uv cache、其他專案。
- `git gc`／改寫 Git 歷史／強制刪功能分支（分支保留政策另遵 Workflow）。
- 開啟、查詢、Hash、複製或修改正式 DB；執行未授權 Migration。
- 為清理而建立無必要的大型完整備份。
