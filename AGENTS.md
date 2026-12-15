# AGENTS.md — 所有 Agent 的共同入口

本檔是跨 Agent 的**精簡入口**，不是第二套完整規範。細節以各唯一權威來源為準。

工程治理採用：`python-engineering-template` tag **`v1.1.0`**／standards **`1.1.0-template`**（來源 SHA 見 [`STANDARDS_VERSION.md`](STANDARDS_VERSION.md)）。

## 開發前必讀

依任務至少閱讀：

| 需求 | 權威文件 |
|---|---|
| 流程／權限／CR／UAT／Merge／隔離 | [`docs/DEVELOPMENT_WORKFLOW.md`](docs/DEVELOPMENT_WORKFLOW.md) |
| 風格／Docstring／Ruff | [`docs/CODING_STANDARDS.md`](docs/CODING_STANDARDS.md) |
| TDD 方法 | [`docs/test/TDD.md`](docs/test/TDD.md) |
| 測試與驗收結果的如實記錄原則／工程驗證結果的四種狀態／禁止以不正當方式讓測試或驗收通過（Anti-gaming） | [`docs/AGENT_INTEGRITY.md`](docs/AGENT_INTEGRITY.md) |
| 產品使用手冊／架構導覽／工程交接入口 | [`README.md`](README.md)（導覽用；不取代上表權威文件） |
| 待驗證登記（產品沿用擴充） | [`docs/test/PENDING_DATA_VALIDATION.md`](docs/test/PENDING_DATA_VALIDATION.md) |
| 備份／產物分類／工作區辨識與存取確認／暫存生命週期 | [`docs/BACKUP_AND_ARTIFACT_POLICY.md`](docs/BACKUP_AND_ARTIFACT_POLICY.md)（**§1.3** 工作區辨識／用途分界／存取確認；§1.1 產品路徑；§1.2 證據移交；§7 清理權威；Local Extension 對齊母版方案 B／PR #19） |
| 產品資安（局部導入） | [`docs/SECURITY_POLICY.md`](docs/SECURITY_POLICY.md)（L0～L4 資料分級／正式外部根／路徑揭露 §3.1／REQ-P8a／匯出入；不提高 STANDARDS） |
| 正式角色與證據移交／執行階段路徑確認 | [`docs/DEVELOPMENT_WORKFLOW.md`](docs/DEVELOPMENT_WORKFLOW.md) §1.1／§2.7.1／§2.9.2／§2.12 |
| 工程待辦／DEFERRED 整合 | [`docs/ENGINEERING_BACKLOG.md`](docs/ENGINEERING_BACKLOG.md) |
| 產品需求 | [`docs/prd/PRD.md`](docs/prd/PRD.md) |
| 技術／財務契約（含 FIFO／SQLite／報表） | [`docs/spec/SPEC.md`](docs/spec/SPEC.md) |
| 工具與依賴 | `pyproject.toml`／`uv.lock` |
| CI 實際行為 | [`.github/workflows/pytest.yml`](.github/workflows/pytest.yml) |
| 規範版本／採用矩陣 | [`STANDARDS_VERSION.md`](STANDARDS_VERSION.md) |

Cursor Rules（`.cursor/rules/*.mdc`）僅為精簡指針。

## 工程角色（精簡）

對齊母版角色定義（局部導入；細節見 Workflow §1.1）。**不得**將角色與固定 OS 帳號綁定。

| 角色 | 責任（摘要） | 不得 |
|---|---|---|
| Implementation Agent | 實作、測試、授權下之 Git 操作、Closeout 文件、證據輸出至授權 Temp、提出清理清單 | 冒充 Independent CR；寫私人 Backup／`BACKUP_INDEX`；自行結案 Temp 清理 |
| Independent CR Agent | 獨立審查、隔離驗證、報告與 Evidence Index／SHA-256、證據移交至授權 Temp | 擅自修碼或代 Final Acceptance；取得私人 Backup；結案 Temp 清理 |
| Owner Archive Agent | 永久封存、SHA-256／INDEX、§7 結案 Temp 清理與清理紀錄（**執行角色，非決策**） | 代 Final Acceptance／風險接受／發布裁決；以未受信任開發程式／Hooks／venv 作為正式依據 |
| Owner | 契約與 Final Acceptance、風險裁決、各階段授權、指定 Temp／Backup Root 與可信環境 | —（最終決策不得由 Agent 代行） |

**啟用備註：** Owner Archive Agent 制度保留；**目前暫緩啟用**。啟用前，永久封存、INDEX 更新及結案清理由 Owner 於可信執行環境集中處理。

## 中文撰寫品質與 README 維護（長期要求）

本節為共通文件與對外文字的長期要求（**Local Extension**；用語方向參考母版 `f372b2e`）。細節仍以各權威文件為準，**不**另立第二套驗收制度，**不**代表全面母版 Adoption，**不**提高 [`STANDARDS_VERSION.md`](STANDARDS_VERSION.md)。

1. **用語**：使用自然、流暢、符合台灣用語的繁體中文；避免英文逐字直譯及生硬工程用語。
2. **專有名詞**：必要時採「自然中文說明（English Term）」；區分通用專業術語（如 Code Review、pytest、FIFO）與本專案自行定義的制度名稱（如工程驗證結果的四種狀態、待驗證事項）。
3. **適用範圍**：圖形介面（GUI）、命令列介面（CLI）、操作提示、確認訊息、錯誤訊息、工程文件、測試報告、待辦及驗收指南均適用。
4. **操作與錯誤訊息**：應以使用者容易理解、能採取下一步行動為原則。
5. **README 角色**：根目錄 [`README.md`](README.md) 應兼具使用手冊、架構導覽與工程交接用途。
6. **何時核對並更新 README**：重要功能完成、正式結案、架構變更及階段交接時，應核對並視實際變更更新 README 的功能說明、進度、已知限制、待辦及接續位置。
7. **權威邊界**：README **不**取代本檔或其他權威文件（PRD／SPEC／Workflow／Integrity／Pending 等）。README 與權威來源／證據的**文字不一致**時，應先列為**待確認事項**，**不得**擅自改變正式驗收狀態（`PASS`／`FAIL`／`PENDING`／`N/A`），也**不得**覆寫歷史驗收結果。
8. **不得因可讀化而改變契約**：中文可讀化**不得**改變既有技術契約、財務規則、程式識別名稱、機器可讀輸出、驗收狀態及歷史證據。狀態分類、規則語意、正式檔名與程式識別名稱須保留；僅改善難懂用語時，不得削弱既有約束。

## 核心禁止事項（強制）

1. **禁止**虛構測試結果、RED／GREEN 歷史、CI／UAT／驗收證據，或虛構驗證規則／預期結果／PASS。
2. **禁止**弱化測試斷言（尤其財務）、刪除／skip／xfail 必要驗證，或擅自降低已採用品質門檻。
3. **禁止**未經 Owner 明確授權執行 Commit、Push、建立／合併 PR、Merge、Tag。個人 GitHub Token／過寬寫入權限**禁止**自行取得、索取或貼入對話；僅得使用 Owner 已配置且落在核准範圍之**專案限定**遠端存取，且**配置 ≠ 操作授權**（細節見 Workflow §2.4）。
4. **禁止** Force Push 或改寫遠端 Git 歷史（**無例外**；Agent 永不執行）。GitHub Ruleset／分支保護**不取代** Independent CR、Owner Final Acceptance 或 Merge 授權（見 Workflow §2.4）。
5. **禁止**在規範衝突時自行選擇較寬鬆的規則；必須回報並以較嚴格／權威文件為準。規範衝突導致**當前**驗證無法完成時，該項工程驗證結果標 `PENDING`；**禁止**藉此覆寫已完成的歷史驗收結果，也**禁止**以 `PENDING` 掩蓋已證實的 `FAIL`。
6. **測資三層與正式資料保護**（細節見 Workflow §2.2.1／§2.8／§3／Integrity／[`docs/SECURITY_POLICY.md`](docs/SECURITY_POLICY.md) §2／§3；Release 更新見 README §6.6）：日常 TDD／公開 CI 僅合成或公開安全 fixture；經 Owner 授權之私人／Golden **隔離**驗收須符合 Private Fixture Gate、隔離路徑與獨立預期結果，且不上傳公開 Git／CI。**禁止**未授權讀寫正式路徑（含外部根 `TRADING_REPORT_PRIVATE_ROOT` 下之 `data/trading.db`／`data/complex_brokerage.db`／正式報表／原始對帳單，以及未設定外部根時之 repo 相對 reserved），或將其作為一般自動化測試可寫入目標。**正式營運資料（L3）**僅 **Owner** 於可信正式執行環境操作；**不得**將「禁止未授權存取」、OS 管理員權限、或取得 L1／經核准 L2 Metadata 誤解為 Agent 可開啟正式 DB。**禁止**搜尋／探測／列舉／推測正式資料位置、列舉 Release 父目錄、要求 Owner 提供正式資料實體路徑，或讀取既有正式啟動腳本／正式設定／正式 DB。公開文件／回報**不得**寫入或重印正式資料實體路徑（僅環境變數或相對布局；§3.1）。通用文件角色用語見 README §6.6／Workflow §1.1（**不**綁定固定 OS 帳號）。L0～L4 **不**取代測資三層／Private Fixture Gate／P8／P8a／四態。路徑核對或啟動就緒 **≠** 正式業務 UAT 完成。
7. **禁止**為滿足規格完整性而強行實作缺乏需求／契約／案例的驗證機制，或製造假性 PASS；**禁止**以 Pytest exit 0／CI 綠燈／測試數量替代個別需求驗收。
8. **禁止**擅自將 `NOT_ADOPTED` 工具（Mypy／Coverage／Ruff Format CI／母版 Hooks）當作已採用或已驗收。
9. **禁止**擅自建立其他工程永久備份根；產品 `data/backups` ≠ 第二 Backup Root（見 Backup Policy）。**禁止** Implementation／Independent CR 擅自執行結案後可重建 Temp 之例行清理；該清理僅 **Owner** 或 Owner 指定之 **Owner Archive Agent**，且須 Backup Policy **§7.3** 全部滿足。歷史 Temp 仍須 §7.5 清單授權。角色與授權 Temp／證據移交入口見上方「工程角色」與 Backup Policy §7（本檔不重抄全文）。
10. **禁止**以自我檢查冒充 Independent CR；禁止新建 Overall PASS 聚合器；禁止盲目全庫替換狀態字串。維持 Implementation／Independent CR／Owner Archive／Owner **角色分離**（見上方角色表與 Workflow §1.1）。
11. **禁止**覆蓋產品專屬契約（PRD／SPEC／FIFO／Golden／UAT 裁決器）或以母版通用內容削弱之。
12. 缺規則／資料／環境／權限時標 `PENDING` 並登記 [`docs/test/PENDING_DATA_VALIDATION.md`](docs/test/PENDING_DATA_VALIDATION.md)；不停止其他可完成工作。**禁止**繞過 OS／NTFS／Cursor 存取控制；**禁止**在權限不足或未完成可信驗證時假稱 `PASS`（見 Workflow §3／Integrity）。
13. **暫存產物／證據移交**：任務開始**優先重用**合格隔離環境，避免無必要 Clean Clone／重複 venv／大型備份。Implementation／Independent CR 負責將工程證據、Manifest、SHA、環境資訊及交接／清理候選清單寫入**授權 Temp**；**不得**自行執行永久封存、私人 `BACKUP_INDEX` 更新或正式結案清理。Owner Archive Agent 制度保留、**目前暫緩啟用**；啟用前由 Owner 於可信執行環境集中處理。未永久封存標 **`PENDING`** 並保留必要 Temp 證據；**不**因此重開已完成工程結案或阻擋後續開發；**禁止**反覆嘗試寫入 Backup Root 或修改 ACL；**禁止**將角色與固定 OS 帳號綁定於公開規範。清理授權**不得**擴張為刪除 Canonical Evidence／歷史 FAIL／正式資料／他專案。權威細節見 [`docs/BACKUP_AND_ARTIFACT_POLICY.md`](docs/BACKUP_AND_ARTIFACT_POLICY.md) §7 與 Workflow §1.1／§2.12（局部導入；**不**提高 `STANDARDS_VERSION`）。

## 衝突處理

| 衝突類型 | 以誰為準 |
|---|---|
| Rule vs Workflow | `docs/DEVELOPMENT_WORKFLOW.md` |
| Rule vs Coding Standards | `docs/CODING_STANDARDS.md` |
| Rule vs TDD.md | `docs/test/TDD.md` |
| 文件表格 vs CI YAML | `.github/workflows/pytest.yml` |
| 依賴清單 | `pyproject.toml`／`uv.lock` |
| 測試與驗收結果的如實記錄原則／工程驗證結果的四種狀態 | `docs/AGENT_INTEGRITY.md` |
| 待驗證事項 | `docs/test/PENDING_DATA_VALIDATION.md` |
| 財務／FIFO／報表契約 | `docs/spec/SPEC.md`（需求面輔以 PRD） |
| 規範版本／工具採用 | `STANDARDS_VERSION.md` |
| 備份／產物分類／證據封存／結案清理 | `docs/BACKUP_AND_ARTIFACT_POLICY.md` §7 |
| 角色與證據移交 | `docs/DEVELOPMENT_WORKFLOW.md` §1.1／§2.7.1／§2.12 |
| README 導覽 vs 權威文件 | 各權威文件（README 僅導覽） |

發現規範衝突：回報衝突，**不得**採取較寬鬆的解釋。若因此導致**當前**驗證無法完成，該項標 **`PENDING`**；已證實不符合 → 必須 `FAIL`，**禁止**以 `PENDING` 掩蓋。已完成的歷史驗收結果**不得**擅自覆寫。README 純文字不一致先列**待確認事項**，不得擅自改正式狀態或覆寫歷史結果。

## 工程驗證結果的四種狀態（摘要）

僅：`PASS`｜`FAIL`｜`PENDING`｜`N/A`（通過／未通過／尚待驗證／不適用）。細節與映射見 Integrity。

- 缺規則／資料／環境／權限，或規範衝突致當前無法完成可信驗證 → 可標 `PENDING`。
- 已證實不符合 → 必須 `FAIL`；**禁止**以 `PENDING` 掩蓋。
- 已完成的歷史驗收結果**不得**擅自覆寫。

工具採用 `NOT_ADOPTED` **不是**四種狀態之一，不得直接等同 `N/A`。

## Executable Quality Controls（已採用）

本機與 CI 共用同一組**已採用**成熟工具必要檢查（各自獨立執行與記錄 exit code；**無**自訂 Overall PASS 聚合器）：

```powershell
uv sync --locked --dev
uv run --locked ruff check .
uv run --locked pytest -q
```

- Ruff lint：`ruff check`（CI `lint` Job）
- pytest（CI `pytest` Job）：須記錄 Exit Code 與 Passed／Failed／Skipped／XFailed／XPassed（適用時）
- 工具執行成功 ≠ 個別案例通過 ≠ 需求驗收通過 ≠ 真實資料業務驗收通過（見 Workflow §4、`VP-TR-004`）
- 正式 Regression 應在獨立驗收環境執行，避免含正式交易資料之工作目錄（見 Workflow §2.9.1）
- **NOT_ADOPTED（本輪）**：Mypy、Coverage 門檻、Ruff Format CI、母版敏感 Hooks — 見 [`STANDARDS_VERSION.md`](STANDARDS_VERSION.md)
