# Implementation Completion Report — 三層治理重整

## PR #49 修正交接（目前狀態）

原受審 Candidate／目前 HEAD：`52b16731be8b363650867f39088615330c61a4a9`，原 Merge Base：`c49df7e40c92e26afdeeb75846a95a82ff944bf6`。Owner 於會話交付 Independent CR **FAIL** 結論並接受 F-01、F-02。此紀錄保留該版本的審查結果。

本輪修正限五檔：`.cursor/commands/cr.md` 釐清遠端查核授權，`README.md` 更正年報輸出條件，本任務包的 `spec.md`、`tasks.md`、`handoff.md` 登錄裁決、進度與重審交接。分支為 `docs/governance-context-refactoring`，修正留在未暫存工作樹，尚無修正 Candidate SHA。

| Implementation 文件語意自測 | 對照結果 |
|---|---|
| F-01 A：Owner 僅授權本機 CR | CR SOP 預設不用 MCP 或遠端工具；當次任務可要求更嚴格限制。 |
| F-01 B：另行授權唯讀核對 PR／CI | 依 Workflow §2.4，限核准範圍內查核必要的公開證據，採最小權限。 |
| F-01 C：嘗試修改 PR 或受審庫 | 兩者均禁止。已交叉核對 AGENTS、README、其他 Commands 與 Rules，無其他同類衝突。 |
| F-02 A：完整模式遇適用 blocking | README 與 ANN-21、操作手冊 §11 均要求拒絕輸出。 |
| F-02 B：相同例外且明確使用 `--allow-partial` | FIFO 執行紀錄有效時產出 DRAFT 與 FIFO 例外明細；過期或缺失的 run 仍拒絕。 |

下一步待 Owner 授權以新 Commit 固定修正，再由 Independent CR 重審。原報告目前僅交付於會話中，尚無正式 Evidence Index、SHA-256 清單或 Temp 移交。本次未授權工程 Temp；VP-TR-011、VP-TR-012 均維持 PENDING。未執行業務測試或隔離驗證，完整 Regression 例外尚待裁決，GitHub CI 不取代隔離驗證或證據移交。

## 原實作交付快照（固定 Candidate 前）

| 欄位 | 本次交接 |
|---|---|
| Change ID／Current Role | governance-context-refactoring／Implementation Agent |
| Current Phase | 本機文件實作及靜態自測完成，等待固定候選與 Independent CR |
| Base SHA／實際 HEAD | c49df7e40c92e26afdeeb75846a95a82ff944bf6 |
| Candidate SHA | 無，交付內容為未提交差異，HEAD 只識別基準 |
| Working Tree Status | 起始乾淨。沿用 docs/readme-release-lifecycle；8 個追蹤檔修改、16 個新檔，均未暫存 |
| 整合基準 | 本機 origin/master 為 a5adc023c07417efd2b05eb16be3773cfd894ef5，較 HEAD 多一個 Merge；兩者 tree 均為 0b33287f358bc44863a2b5475d5df0469bb73fad。未向遠端查詢 |
| Next Action／Next Role | Owner 決定如何固定候選與安排 Independent CR；Reviewer 在獨立會話、合格隔離工作區依實際受驗版本審查 |
| 待決事項 | Commit、Regression 例外適用性、隔離驗證與正式證據移交；Owner 最終驗收及後續 Git 操作均待對應授權 |

## 變更清單與目錄

```text
AGENTS.md、README.md                                修改
.cursor/
  commands/{plan,impl,cr}.md                       新增
  rules/{core-safety,finance-fifo,db-alembic}.mdc   新增
  rules/{backend-rule,commit-rule,dev-workflow-rule,py-env,tdd-rule}.mdc  修改
docs/
  changes/README.md                                新增
  changes/_template/{spec,tasks,handoff}.md         新增
  changes/governance-context-refactoring/{spec,tasks,handoff}.md  新增
  guide/{operations,roadmap}.md                    新增，承接現役手冊與 Roadmap
  policy/README.md                                 新增索引
  test/PENDING_DATA_VALIDATION.md                  追加 VP-TR-011／012
```

未移除或重新命名既有檔案。業務、測試斷言、Migration、鎖檔、CI、安全 Hooks、BUGBOT、採用矩陣、歷史驗收及全域設定均無差異。未開啟正式資料。

## 權威與載入路由

| 原位置 | 本次位置與用途 |
|---|---|
| 全域 AGENTS.md | 唯讀核對適用檔案。維持跨專案授權、安全、誠信與中文原則；若另案精簡，可優先合併重複的工具選擇與回報說明 |
| 專案 AGENTS.md | 常駐專案紅線、角色邊界與按需索引。版本仍為 v1.1.0／1.1.0-template |
| Workflow、Security、Backup、Integrity、Coding、PRD、SPEC、TDD | 原址保留；政策索引依問題導引章節。財務守恆、私人測資 Gate、角色與授權依原契約 |
| 原 README §1～14 | 移入現役 operations.md，保留編號、CLI、Release、備份還原、FIFO、報表與故障排除；根入口保留 §6 及各子節 |
| 原 README §15～18 | §15 導引共同規範與角色；§16～18 詳文移入 roadmap.md，保留原交接時點及歷史狀態 |
| 原 TDD_STATUS、待驗證清單、工程待辦 | 原址保留。先依需求或 Evidence ID／SHA 搜尋再讀命中段落；僅正式待驗證清單追加本次項目 |

三個角色都讀全域規範、專案 AGENTS、自己的 Command、指定任務包與受影響領域章節。Planner 讀需求及案例，產出增量規格；Implementation 讀授權契約、TDD 與實作範圍，交接實測；CR 讀候選差異、獨立驗收條件及證據，在庫外產出 Findings。均無須載入其他兩份 SOP。

## Cursor Rules 對照

| Rule | 原設定 → 本次設定 |
|---|---|
| core-safety | 新增，唯一常駐提醒 |
| finance-fifo、db-alembic | 新增，按 TW／CB 模組、Migration 與相關測試匹配；跨模組影響由 AGENTS 路由補足 |
| backend-rule | 常駐 → Backend Python 路徑，連結風格政策 |
| py-env | 常駐 → Python 版本與依賴設定檔 |
| tdd-rule | 常駐 → backend 與 tests 的 Python 檔 |
| dev-workflow-rule | 常駐 → 任務包與 Workflow 索引 |
| commit-rule | 常駐 → 取得 Commit 授權時讀取，既有格式正文及引用位置保留 |

MDC frontmatter 參考 Context7 的 Cursor 官方文件索引（未鎖定本機 Cursor 版本），採用 globs 陣列。實際 Slash Command、Rules 自動附加與 Hooks runtime 見 VP-TR-011。[Cursor Rules 文件](https://docs.cursor.com/de/context/rules)

## 常駐成本與角色文件

以下為實際工作樹 UTF-8 檔案大小，包含各次量測時的換行。未取得執行時上下文或 tokenizer 數據。

| 文件 | 改造前行數／bytes | 改造後行數／bytes |
|---|---:|---:|
| AGENTS.md | 116／13,506 | 72／7,950 |
| README.md | 978／59,389 | 156／6,696 |
| Always Apply Rules | 5 份／7,962 | 1 份／214 |
| plan.md | 無 | 45／2,251 |
| impl.md | 無 | 54／2,964 |
| cr.md | 無 | 45／2,779 |

## 指令、證據與剩餘風險

| 本機實際操作 | Exit Code | 驗證結果與範圍 |
|---|---:|---|
| git rev-parse、git log、git rev-list、git status；git diff --stat HEAD origin/master | 0 | 核對起始分支、版本與乾淨狀態；兩端檔案無差異 |
| git diff --check | 0 | 追蹤檔差異無空白錯誤；Git 提示下次寫入可能將 LF 轉為 CRLF |
| git diff --stat | 0 | 8 個追蹤檔，+149／−1116；新增檔未包含在這個統計 |
| git status --short --untracked-files=all | 0 | 另有 16 個新增檔，完整範圍見變更清單 |
| python -X utf8 -（本機靜態自檢，從標準輸入執行） | 1、1、0 | 初查發現搬移後的章節連結失效，已修正三處。第二次檢查僅對追蹤檔匹配，漏掉新任務包；改以 git ls-files --cached --others --exclude-standard 驗證。最後核對本機連結與明確錨點、23 個 glob、24 個差異檔的路徑、三個 Command 各十區、17 章搬移正文、Commit 格式及既有 Pending 歷史 |
| uv sync --locked --dev、uv run --locked ruff check .、uv run --locked pytest -q | 未執行 | 本次在開發工作樹整理文件，未確認本輪合格隔離驗證區。Passed、Failed、Skipped、XFailed、XPassed 均無量測 |

無業務變更，未建立業務 RED。Workflow §2.9.1 完整產品 Regression 例外須有授權文件限定差異、無業務／測試／部署等變更、該任務 Owner 明確同意及 Independent CR 核對。Rules 會影響 Agent 載入，應依候選檢視。現階段維持 PENDING；例外只適用完整產品 Regression。遠端 CI、UAT 與獨立審查均未在本輪執行。

建議 Independent CR 優先核對三個角色的寫入邊界、原安全紅線、手冊相對連結及原章節、跨層檔案的領域讀取路由、四態與授權 Temp 移交，以及候選是否包含全部新檔。進階驗證條件見正式登記 VP-TR-011、VP-TR-012。

## Temporary Artifact Cleanup

- 新增的暫存產物與清理候選：無。本機未建立隔離副本、venv 或 Temp 證據包。
- 保留項目：上述未提交文件及任務包為本輪工作成果，保留供核對；受驗內容尚無 Candidate SHA。
- 實際刪除：無。邏輯容量減少與實際磁碟剩餘容量變化均未量測，N/A。
- 正式證據移交：PENDING。本次紀錄位於任務包；尚未完成授權 Temp 的 Manifest／SHA-256 交付。
- 永久封存／BACKUP_INDEX：PENDING。結案清理尚未啟動，待 Owner 於可信環境依 Backup Policy §7.3 判定。
