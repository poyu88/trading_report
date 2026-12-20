# trading_report — Agent 共同入口

本專案在本機正規化台股與複委託交易，以 FIFO 配對並產出可追溯報表。兩條產品線各有資料庫、Migration 與財務契約。

工程治理沿用 python-engineering-template `v1.1.0`／`1.1.0-template`。來源 SHA、局部導入與工具採用以 [STANDARDS_VERSION.md](STANDARDS_VERSION.md) 為準。

## 任務入口

1. 遵守適用的全域 AGENTS.md 與本檔。核對身分、Repository、分支、HEAD、工作樹、既有授權及工作區用途。
2. 依 Owner 指定分工，只載入自己的詳細 Command。角色與 OS 帳號分開，禁止冒充其他角色、自行委派或擴權。
3. 從 [docs/changes/](docs/changes/README.md) 讀取指定任務的 spec.md、tasks.md、handoff.md。記錄 Base、實際受驗內容及未固定的候選。
4. 依下表查閱受影響的領域，即使變更位於 CLI、匯入或測試層也要追查跨模組影響。各工具均可直接讀取 Markdown。
5. 先用需求編號、章節或 SHA 定位大型文件；接手者依任務檔及 Git 核對進度與證據。

## 角色邊界

| 角色 | 責任與權限 |
|---|---|
| [Planner（/plan）](.cursor/commands/plan.md) | 分析需求、擬增量規格、驗收條件與工作項目。僅規劃分工，禁止修改業務程式或自行批准需求。 |
| [Implementation Agent（/impl）](.cursor/commands/impl.md) | TDD、實作、自測、文件與證據移交。禁止自行核准 Independent CR、最終驗收或結案。 |
| [Independent CR Agent（/cr）](.cursor/commands/cr.md) | 獨立會話、唯讀審查受審庫、隔離驗證並移交證據。禁止修碼、改任務包或代行 Final Acceptance。 |
| Owner Archive Agent | 依 Owner 授權執行永久封存、INDEX 與結案清理，無風險決策權。目前暫緩啟用。 |
| Owner | 授權、契約裁決、正式資料驗證、風險接受、Final Acceptance、Merge／發布及結案決策。暫緩啟用期間由 Owner 在可信環境集中封存與清理。 |

正式責任及移交分界見 [Workflow](docs/DEVELOPMENT_WORKFLOW.md) §1.1、§2.7.1、§2.12。實作自測、獨立審查與 Owner 驗收各自記錄。

## 正式資料與隔離

- 遵守 [Security Policy](docs/SECURITY_POLICY.md) §2～§4 的 L0～L4、REQ-P8／P8a 與 §3.1 路徑揭露限制。僅 Owner 可於可信正式環境操作 L3；OS 管理員權限、L1 或經核准的 L2 Metadata 均不授予 Agent 開庫權。
- 禁止搜尋、推測、探測或列舉正式資料位置及 Release 父目錄，不得要求 Owner 提供正式資料實體路徑，或讀取既有正式啟動腳本與設定。
- 禁止未授權存取正式 DB、報表與原始對帳單。保護外部根 `TRADING_REPORT_PRIVATE_ROOT` 下 TW `data/trading.db`、CB `data/complex_brokerage.db`，以及未設外部根時的 repo reserved 路徑。公開文件只使用環境變數或相對布局。
- 測資三層依 Workflow §2.2.1／§2.8。Owner 於可信環境使用已驗收可追溯版本，禁止以受限制開發者可修改的程式、venv 或 Hooks 作正式入口。日常 TDD 與公開 CI 限合成／公開安全 fixture。私人／Golden 驗收須 Owner 授權、符合 Private Fixture Gate、採隔離路徑與獨立預期結果，禁止上傳公開 Git／CI。禁止測試寫入正式資料。
- 先核對 [Backup Policy](docs/BACKUP_AND_ARTIFACT_POLICY.md) §1.3 與 Workflow §2.9.2。優先重用合格隔離工作區；禁止改 ACL、繞過 OS／NTFS／工具存取控制或以 Access Denied 推定隔離合格。啟動就緒與正式業務 UAT 分別驗證。

## 財務、測試與工程誠信

- 金額及單價使用 Decimal；禁止以 float、SQLite REAL 或浮點彙總計算財務結果。格式化或 lint 修正不得改變結果。
- 依 SPEC 核對 FIFO 數量、價金與費用守恆、庫存、分攤及例外；不得放寬斷言、消除未配對差額或跨產品／帳戶配對。
- 新增、修改功能或修正錯誤遵循 RED → GREEN → REFACTOR → REGRESSION。禁止虛構測試、驗證規則、RED／GREEN 歷史、CI／UAT 或驗收證據。不得以 skip／xfail／刪除必要驗證製造通過。
- 工程驗證僅用 `PASS`、`FAIL`、`PENDING`、`N/A`。已證實不符必須 FAIL；缺契約、資料、環境或權限致無法可信驗證，記 PENDING 並登錄[唯一待驗證清單](docs/test/PENDING_DATA_VALIDATION.md)。
- 工具執行、個別案例、需求驗收與正式業務驗收分層記錄。保留歷史結果，禁止建立 Overall PASS 聚合器或全庫替換狀態。
- Python 基準 3.11、需求 >=3.11。在根目錄使用 uv、pyproject.toml 與 uv.lock。品質檢查各自記錄 exit code；pytest 記 Passed／Failed／Skipped／XFailed／XPassed 與適用原因。
- 採用 locked sync、Ruff lint 與 pytest，正式 Regression 須符合隔離要求。純文件例外依 Workflow §2.9.1。Mypy、Coverage 門檻、Ruff Format CI 與母版敏感 Hooks 維持 `NOT_ADOPTED`；此標記不等於 N/A。

## Git、封存與清理

- Commit、Push、建立 PR、Merge、Tag 均須 Owner 明確授權。禁止 Force Push 或改寫遠端歷史；保護既有未提交變更。
- 僅用 Owner 已配置且核准範圍內的專案限定遠端存取；不得自行取得、索取或貼入個人 Token。CI 綠燈、Ruleset 與帳號寫入能力均不授予合併權。
- 提交格式唯一來源為 [commit-rule.mdc](.cursor/rules/commit-rule.mdc)，取得 Commit 授權後讀取。
- 依 Backup Policy §1.2／§7 將工程證據、Manifest、SHA、環境、交接與清理候選清單交至授權 Temp。IDE 快取不能替代證據移交。
- 產品 data/backups 與工程 Backup Root 分開。禁止另設永久備份根。Implementation／Independent CR 不得寫入私人 Backup／BACKUP_INDEX、執行永久封存或結案清理。
- 未永久封存標 PENDING，保留必要 Temp 證據，不因此重開工程結案。清理須符合 §7.3；歷史 Temp 須 §7.5 清單授權。禁止刪除 Canonical Evidence、歷史 FAIL、正式資料或他專案產物。

## 權威文件與按需讀取

| 任務／衝突類型 | 權威與查閱位置 |
|---|---|
| 流程、Git、CR、UAT、Merge、隔離與結案 | [Development Workflow](docs/DEVELOPMENT_WORKFLOW.md) |
| 財務、FIFO、報表、SQLite、Schema、Migration | [SPEC](docs/spec/SPEC.md)、[PRD](docs/prd/PRD.md)；另讀適用的 [財務提示](.cursor/rules/finance-fifo.mdc)、[DB 提示](.cursor/rules/db-alembic.mdc) |
| 風格、Docstring、Ruff、TDD | [Coding Standards](docs/CODING_STANDARDS.md)、[TDD](docs/test/TDD.md) |
| 四態、誠信、待驗證與工程待辦 | [Integrity](docs/AGENT_INTEGRITY.md)、[Pending](docs/test/PENDING_DATA_VALIDATION.md)、[Backlog](docs/ENGINEERING_BACKLOG.md) |
| 歷史驗證、證據與工作區 | [TDD_STATUS](docs/test/TDD_STATUS.md) 按 ID 搜尋；[Backup Policy](docs/BACKUP_AND_ARTIFACT_POLICY.md) §1.1～1.3、§7 |
| 資安與資料分級 | [Security Policy](docs/SECURITY_POLICY.md) |
| 依賴、CI、版本及採用矩陣 | [pyproject.toml](pyproject.toml)、[uv.lock](uv.lock)、[CI YAML](.github/workflows/pytest.yml)、[STANDARDS_VERSION.md](STANDARDS_VERSION.md) |
| 操作手冊、Release 與政策導覽 | [README](README.md)、[政策索引](docs/policy/README.md) |

規範衝突依上表採權威及較嚴格約束，揭露衝突並交 Owner 裁決。README 的文字差異列待確認，不得改變歷史驗收狀態。不得以通用母版覆蓋產品契約或擅改採用矩陣。

## 中文撰寫品質與 README 維護（長期要求）

GUI、CLI、錯誤提示、工程文件、待辦及驗收報告使用自然的臺灣繁體中文。提示說明可採取的下一步，保留技術識別、機器輸出、狀態字串與正式檔名。
重要功能完成、架構變更、階段交接及正式結案時，核對 README 的手冊、限制、進度與接續位置。文字整理維持原契約及證據語意。
