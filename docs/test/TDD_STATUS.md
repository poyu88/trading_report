# TDD 測試狀態與稽核紀錄

> **文件性質**：本檔為**歷史／現行測試證據**（Class C）。勿當操作手冊或第二套 SPEC。契約以 PRD／SPEC 為準；TDD 方法以 `docs/test/TDD.md` 為準。

依 `docs/test/TDD.md`、`docs/spec/SPEC.md` §12、以及本檔生命週期追蹤表維護。

> **稽核結論（2026-11-21）**：既有 **34** 項屬**特徵化／回歸安全網**（基準 `cf4e68e`）。`esun_xlsx_v1`、`day_trade_v1`、Cloud Agent **`esun_unsupported_rows_v1`**，以及本機整合後的補充覆蓋，均見 §6.2。
>
> **回歸基準 Commit**：`cf4e68e`。分支基準：`c537d8b`。
>
> **後補（2026-11-22；不覆寫上方歷史列）**：PR #6（品質流程）、PR #7（CASH 庫存優先 FIFO／CR 修正）、PR #8（Coding Standards）**已**合入 `master`（當時 tip 參考 `58430d5`）。全量通過數以本檔最新 §1.x REGRESSION 為準（PR #7 後曾記錄 **120 passed**）。

---

## 1. 實際執行狀態（非文件自述）


### 1.ENG-GOV-DELTA ENG-GOV-DELTA Workspace Governance Local Extension（本輪）

| 項目 | 內容 |
|---|---|
| Owner 授權 | 2026-12-15：FR-18 結案後治理增量；局部導入母版 PR #19 WS；**不**全面 Adoption／不提高 Adopted tag |
| Product Base | `2a970ed`（含 FR-18 Merge） |
| 母版治理基準 | PR #19 Merge `c72db8b`；Candidate `64b882b` |
| 母版最新文件 tip | PR #20 Merge `82f685c`（純文件同步；**≠**新 Release） |
| 母版 Tag | `v1.2.0` → peeled `0d85473`（**早於** PR #19；分列記錄） |
| 實作 | Backup §1.3；Workflow §2.9.2；Integrity §2.5 補強；AGENTS／README／Rule／STANDARDS；FR-18 CLOSEOUT 補登 |
| 本機完整 Regression | 主張 §2.9.1 純文件例外 → 獨立核對前 **PENDING**；通過後標 **N/A**（附裁決） |
| 必做閘 | Ruff／`git diff --check`／交叉引用；遠端 CI 完整閘維持 |
| 範圍外 | 業務碼／CI／pyproject／Schema／Mypy／Coverage／Hooks／永久封存／正式資料 |

### 1.FR18-CLOSEOUT FR-18 Engineering Closeout（補登）

| 項目 | 內容 |
|---|---|
| 狀態 | **CLOSED WITH NOTES** |
| PR | [#45](https://github.com/poyu88/trading_report/pull/45) **MERGED** |
| Base | `0703031` |
| 產品碼 Candidate | `742592b` |
| Accepted tip | `6ab96a6` |
| Merge／master tip | `2a970ed`（parents：`0703031`＋`6ab96a6`） |
| PR CI | `49533194924` SUCCESS（883 passed／10 skipped） |
| master CI | `49533839687` SUCCESS（883 passed／10 skipped；headSha＝Merge） |
| Implementation／ICR Regression | 本機 **884 passed／9 skipped** |
| N-01／N-02 | ACCEPTED NOTE |
| Skip 差 | NOTE（本機 884／9；CI／master 883／10） |
| 私人 fixture／正式 UAT／永久封存 | **PENDING** |
| 來源 | Workspace `fr18_pr45_merge_closeout_20261215/`；**不**重開 FR-18；**不**為文件 tip 遞迴 Closeout |

### 1.FR18-S3 FR-18 Stage 3 Contract Complete & Candidate Freeze（歷史）

| 項目 | 內容 |
|---|---|
| Owner 授權 | 2026-12-15：接受 Stage 2（877p／9s）；核准 D-04／D-05／D-09 最小方案；授權本機 Commit／Freeze；**不** Push／PR／Merge／ICR；**不**標 CLOSED／Final Acceptance |
| Baseline | `0703031`；Branch `feat/fr18-unified-cli`（接續 Stage 1＋2 未提交成果） |
| Stage ID | `fr18_stage3_contract_freeze` |
| 身分／Workspace | `dev_agent`；Temp `fr18_stage3_20261215/` |
| 實作 | TW #6／#7／#13；CB #13；`cb.` 設定＋未知鍵保留；Adapter 去 PENDING |
| RED | `test_fr18_stage3_contract_freeze.py`：**5 failed／2 passed**（業務未實作） |
| GREEN | 同檔＋Stage1／2 可用性斷言更新：**24 passed** |
| Ruff | Exit 0 |
| REGRESSION | **884 passed／9 skipped**；Exit **0**；352.51s |
| Skip | 私人 fixture×9（2236×4＋永豐 CB×5）；對應需求 PENDING |
| `git diff --check` | Exit **0** |
| Note | `test_ann_11` 偶發失敗史維持 NOTE；本輪全量未再現，不宣稱已根治 |
| Product Candidate | **`742592b`**（`742592b1cbd7faad06e112a2c070655e6c301322`） |
| Freeze tip | **`16fb450`**（純文件 SHA 登錄；至 Tip 僅允許純文件） |
| Base | **`0703031`**；**STOP — AWAITING FR-18 INDEPENDENT CR** |
| 未做 | Push／PR／Merge／Independent CR；VP-TR-009；正式 DB 備份；永久封存；母版 WS Adoption |

### 1.FR18-S2 FR-18 Stage 2 CB Batch／UX Alignment（階段性完成）

| 項目 | 內容 |
|---|---|
| Owner 授權 | 2026-12-15：接受 Stage 1；授權 Stage 2；不另排 Stage 1 ICR；非 Final Acceptance |
| Baseline | `0703031`；Branch `feat/fr18-unified-cli`（保留未提交 Stage 1） |
| Stage ID | `fr18_stage2_cb_batch_ux` |
| 實作 | `cb_batch_workflow.py`；CB 批次／預覽／追溯／FIFO freshness／多年／選股／對帳／路徑／設定；Adapter 更新 |
| 當時暫停 | D-04／D-05／D-09（已於 Stage 3 落地） |
| RED／GREEN | `tests/test_fr18_stage2_cb_batch_ux.py`（8 passed） |
| Targeted | FR-18＋FR-14／12／13 相關 **78 passed／1 skipped**；Exit 0 |
| Ruff | Exit 0（cli_shell／cli／cb_batch_workflow／相關 tests） |
| REGRESSION | **877 passed／9 skipped**；Exit **0**；~293s |
| Skip | 私人 fixture×9（2236×4＋永豐 CB×5）；對應需求 PENDING |
| Note | 本輪全量未再現 `test_ann_11_does_not_fallback_older_run` 偶發失敗（據實；不斷言已根治） |
| Evidence | Temp `fr18_stage2_20261215/` |
| 未做（當時） | Commit／Push／PR／Candidate Freeze；後續見 §1.FR18-S3 |

### 1.FR18-S1 FR-18 Stage 1 Unified CLI Shell & Adapters（階段性驗收接受）

| 項目 | 內容 |
|---|---|
| Baseline | `0703031`（FR-19 Merge／PR #44） |
| Branch | `feat/fr18-unified-cli` |
| Stage ID | `fr18_stage1_unified_cli_shell` |
| Owner 裁決 | D-01 共通編號；D-02 主選單 0＝返回產品；D-03 CB N/A；D-08 ensure_output_dir；D-10 Stage1＝Shell |
| 實作 | `backend/cli_shell/`（catalog／render／shell／export_paths／adapters） |
| RED／GREEN | `tests/test_fr18_stage1_unified_cli_shell.py`（9 passed） |
| Targeted | 選單相關（含 FR-12／13／14／production CB menu）38 passed／1 skipped |
| Ruff | Exit 0 |
| REGRESSION | **869 passed／9 skipped**；Exit 0；~242s |
| Skip | 私人 fixture／PRIVATE_FIXTURE_UNAVAILABLE（既有） |
| Note | 首次全量 `test_ann_11_does_not_fallback_older_run` 偶發失敗；單獨 PASS；第二次全量綠燈（非 FR-18 引入） |
| 文件 | PRD FR-18；SPEC §10.7／§9.3.10；README FR-18／FR-19 結案補登 |
| Evidence | Temp `fr18_stage1_20261215/` |
| 後續 | Stage 2 見 §1.FR18-S2；本機仍未 Commit／Push／PR |

### 1.FR17-CLOSEOUT FR-17 Engineering Closeout（補登）

| 項目 | 內容 |
|---|---|
| 狀態 | **CLOSED WITH NOTES** |
| PR | [#43](https://github.com/poyu88/trading_report/pull/43) MERGED |
| Merge／master | `4935b12` |
| PR CI | `49476946365` SUCCESS（838 passed／10 skipped） |
| master CI | `49477445202` SUCCESS（838 passed／10 skipped） |
| Candidate／tip | `2975fed`／`17d31a9` |
| Notes | N-01 ACCEPTED；N-02／私人 UAT／永久封存＝PENDING；CI／本機 Skip 差＝NOTE |
| 來源 | Workspace `fr17_pr43_merge_closeout_20261215/`；**不**重開 FR-17 |

### 1.FR19-CLOSEOUT FR-19 Engineering Closeout（補登）

| 項目 | 內容 |
|---|---|
| 狀態 | **CLOSED WITH NOTES** |
| PR | [#44](https://github.com/poyu88/trading_report/pull/44) MERGED |
| Merge／master | `0703031` |
| PR CI | `49492895699` SUCCESS（859 passed／10 skipped） |
| master CI | `49493803959` SUCCESS（859 passed／10 skipped） |
| Candidate／tip | `dfb5587`／`7a27078` |
| Notes | N-01 ACCEPTED；CI／本機 Skip 差＝NOTE；私人 UAT／永久封存＝PENDING |

### 1.FR19-S2 FR-19 Stage 2 Integration & Candidate Freeze（已結案）

| 項目 | 內容 |
|---|---|
| Baseline | `4935b12` |
| Branch | `feat/fr19-excel-report-integration` |
| Candidate | `dfb5587` |
| Freeze tip | `7a27078` |
| Stage ID | `fr19_stage2_integration_candidate_freeze` |
| 入口 | TW／CB 年度／個股選單 `prompt_report_version`；CLI `--report-version`（預設 legacy） |
| 測試 | Stage1 12＋Stage2 9；既有選單 input 序列已補版本提示 |
| Ruff | `uv run ruff check .` Exit 0 |
| REGRESSION（Freeze 本機） | **860 passed／9 skipped**；Exit 0 |
| Skip | 私人 fixture／PRIVATE_FIXTURE_UNAVAILABLE 等 |
| 樣本／讀回 | Temp `fr18_stage1` 前見 `fr19_stage2_20261215/` |
| 結案 | 見 §1.FR19-CLOSEOUT（PR #44／`0703031`） |

### 1.FR19-S1 FR-19 Stage 1 Excel Report Implementation（已併入 Stage 2 Freeze）

| 項目 | 內容 |
|---|---|
| Baseline | `4935b12`（FR-17 Merge／PR #43） |
| Stage ID | `fr19_stage1_excel_report_implementation` |
| 狀態 | 已納入 Candidate `dfb5587`／tip `e413dbd`（見 §1.FR19-S2） |
| Owner 裁決 | L2 legacy／v2；實際報酬率＝§9.4.3；merged 雙簿；CB 手續費未區分欄 |
| RED／GREEN | `tests/test_fr19_stage1_excel_report_v2.py`（12） |
| 樣本 | Temp `fr19_stage1_20261215/excel_samples` A–F（v2） |


### 1.1 回歸基準（歷史）

| 項目 | 結果 |
|---|---|
| 指令 | `uv run pytest -v --tb=line` |
| 收集數 | 34 |
| 結果 | **34 passed** |
| 日期 | 2026-11-20 |

### 1.2 玉山解析完成後（歷史 REGRESSION）

| 項目 | 結果 |
|---|---|
| 指令 | `uv run pytest -q --tb=line` |
| 收集數 | 43（原 34 + 玉山新增 9） |
| 結果 | **43 passed** |
| 日期 | 2026-11-20 |

### 1.3 現沖 DAY_TRADE 支援後（歷史 REGRESSION）

| 項目 | 結果 |
|---|---|
| 指令 | `uv run pytest -q --tb=line` |
| 收集數 | 52 |
| 結果 | **52 passed**（0 failed / 0 skipped） |
| 耗時 | 約 61s（2026-11-20） |
| 正式 DB | `data/trading.db` mtime 仍為 2026-11-20 18:51:21；**未** apply／migrate |
| 真實 Preview | `trade_count=65`、`error_count=0`、buy 23／sell 42；`source_reconciliation.matched=true`（價金 1800949／費 2533／稅 2765）；來源 SHA／mtime 不變 |

### 1.4 玉山未支援列例外後（Cloud Agent 歷史 REGRESSION）

| 項目 | 結果 |
|---|---|
| 指令 | `uv run pytest -q --tb=line` |
| 收集數 | 53（原 52 + 1） |
| 結果 | **53 passed**（0 failed / 0 skipped） |
| 耗時 | 約 28s（2026-11-20） |
| 修復 | Bugbot／Cloud Agent：融資等未支援交易類別不得靜默丟棄 → `UNSUPPORTED_TRADE_TYPE` |
| Commits | RED `fb8d5f2` → GREEN `a0df837` → doc `592e1a5`（分支 `cursor/fix-esun-unsupported-rows-d1e5`） |

### 1.5 本機整合補充覆蓋後（歷史 REGRESSION）

| 項目 | 結果 |
|---|---|
| 指令 | `uv run pytest -q --tb=line` |
| 收集數 | 55（53 + 本機補充 2） |
| 結果 | **55 passed**（0 failed / 0 skipped） |
| 耗時 | 約 74s（2026-11-21） |
| 正式 DB | **未** apply／migrate |
| 整合 | Fast-forward 合併 Cloud PR #2；保留其 RED／GREEN／doc；另補融資＋配股 preview、apply→`raw_rows`、來源核對區分；**非** Cloud 原始 RED 回填 |
| 補充 commit | `7a3a2f8`（測試）；整合 doc `6c231a2` |

### 1.6 合併前文件對齊後（歷史 REGRESSION）

| 項目 | 結果 |
|---|---|
| 指令 | `uv run pytest -q --tb=line` |
| 收集數 | 55 |
| 結果 | **55 passed**（0 failed / 0 skipped） |
| 耗時 | 約 68s（2026-11-21） |
| 正式 DB | mtime 仍為 2026-11-20 18:51:21；**未** apply／migrate |
| 文件 | 對齊 PRD §2.3／SPEC §4.2.1／ING-08／README：候選列／已正規化／未支援／來源核對；**未改** parser 業務規則 |
| TDD 證據 | Cloud RED／GREEN（`fb8d5f2`／`a0df837`）與本機補充（`7a3a2f8`）歷史**未改寫** |

### 1.7 玉山 FIFO 財務／未配對投影修正後（歷史 REGRESSION）

| 項目 | 結果 |
|---|---|
| 指令 | `uv run pytest -q --tb=line` |
| 收集數 | 77（原 55 + UAT 財務守恆 22） |
| 結果 | **77 passed**（0 failed / 0 skipped） |
| 耗時 | 約 57s（2026-11-21） |
| 正式 DB | **未** apply／migrate／覆寫 |
| 舊 UAT 輸出 | **未**覆寫 `output/uat_esun/交易明細_DRAFT_2026-11-21_00-58-47*` |
| 根因 | 見 `docs/test/RCA_esun_fifo_finance.md`（高估 151146.60 於 `detail_projector` 賣出價金拆分） |
| Commits | 規格 `03a2918` → RED `65f4459`（10 failed／12 passed）→ GREEN `71e21a7`；共用計算於 GREEN 抽出 `report_finance`（無獨立 restruct commit） |

### 1.8 片段價金 TRUNC＋±1 容許差（歷史 REGRESSION）

| 項目 | 結果 |
|---|---|
| 指令 | `uv run pytest -q`（收斂前重跑） |
| 收集數 | 90（原 77 + `test_fragment_gross_trunc` 13） |
| 結果 | **90 passed**（0 failed / 0 skipped） |
| 耗時 | 68.02s（2026-11-21） |
| 正式 DB | mtime 仍為 2026-11-20 18:51:21；**未** apply／migrate／覆寫 |
| 舊 UAT 輸出 | **未**覆寫 `output/uat_esun/交易明細_DRAFT_2026-11-21_00-58-47*`／`09-12-41*` |
| 隔離 E2E | DB `data/uat_esun_trunc_20261121.db`；輸出 `output/uat_esun_trunc/交易明細_DRAFT_2026-11-21_09-59-30*`；守恆 **65/65** ok、超限 **0**；相對 `09-12-41` 差異 35 格 |
| 人工 UAT | **已通過**（2026-11-21） |
| Commit | `fix: apply TRUNC fragment pricing with bounded residual reconciliation`（本提交；保留既有 4 筆 FIFO 修正 commits，不 squash／amend） |

### 1.9 群益 HTML 財務合成回歸（歷史 REGRESSION）

| 項目 | 結果 |
|---|---|
| 指令 | `uv run pytest tests/test_capital_html_finance_regression.py -v`；全量 `uv run pytest -q` |
| 收集數 | 94（原 90 + 群益 HTML 財務回歸 4） |
| 結果 | **94 passed**（0 failed / 0 skipped） |
| 耗時 | 新測約 1.18s；全量 57.15s（2026-11-21） |
| 正式 DB | **未** apply／migrate／覆寫 |
| 真實對帳單／舊 DRAFT | **未**讀寫／覆寫；隔離 UAT 見 `data/uat_capital.db`、`output/uat_capital/`（gitignore） |
| RCA | `docs/test/RCA_capital_fifo_finance.md`：現況無必修 Bug；HIST-01 僅歷史舊 DRAFT |
| 判定 | **特徵化／回歸**（行為已存在於共用財務層；**非**虛構 RED） |

### 1.10 GitHub Actions pytest CI（歷史 REGRESSION → 已合併）

| 項目 | 結果 |
|---|---|
| 分支 | `feature/github-actions-pytest` |
| 變更 | 新增 `.github/workflows/pytest.yml`（push／PR → `master`；`contents: read`；Python 3.11 + uv + `uv.lock`） |
| 指令 | `uv sync --locked --dev`；`uv run --locked pytest -q --tb=line` |
| 收集數 | 94 |
| 結果 | **94 passed**（0 failed / 0 skipped） |
| 耗時 | 65.52s（2026-11-21） |
| 正式 DB／真實對帳單／UAT Excel／財務報表 | **未**讀寫／上傳／覆寫 |
| 業務碼 | **未**改 FIFO／財務邏輯；**無** skip／放寬財務斷言 |
| CI 安全稽核 | 見 §9；測試僅合成 fixture／`tmp_path`；路徑以 `pathlib`；fixture 檔名全小寫 |
| 合併 | PR **#5** 已合併至 `master`（Merge `92f5ab3`）；CI 已在 PR 與 master Push 成功執行（以 GitHub Actions 為準） |
| 判定 | **基礎設施／回歸驗證**（非業務 RED→GREEN） |

### 1.11 品質開發流程文件整合（本任務；僅文件／規範）

| 項目 | 結果 |
|---|---|
| 分支 | `docs/quality-development-workflow`（自同步 `master`＠`92f5ab3` 建立） |
| 變更範圍 | 新增 `docs/DEVELOPMENT_WORKFLOW.md`、`.cursor/rules/dev-workflow-rule.mdc`；增量更新 PRD／SPEC／TDD／README／本檔／`commit-rule.mdc`；`py-env.mdc` 3.13→**3.11**（對齊 `.python-version`／`pyproject.toml`／CI） |
| 業務碼／FIFO／Parser／DB／Workflow YAML | **未**修改 |
| 本機 REGRESSION | `uv run pytest -q` → **94 passed**／60.03s（2026-11-21）；`git diff --check` 通過；相對連結抽查 OK |
| Commit | `461fd37` — `docs: establish quality development workflow and agent rules`（已完成）；`2176c42` — `doc：修正 PR #6 品質流程審查意見`（已完成） |
| Push | **已** Push 至 `origin/docs/quality-development-workflow` |
| Pull Request | **已**建立 [PR #6](https://github.com/poyu88/trading_report/pull/6)（目標 `master`） |
| GitHub CI | **Success**（Python CI／Actions run #4，約 38s；以 GitHub Actions 為準） |
| Code Review | **PASS WITH NOTES**（獨立 Review；未授權改碼或 Merge） |
| Merge | **已**合併至 `master`（Merge `15d7837`） |
| 判定 | **文件／規範**；非業務 TDD；本機 pytest ≠ GitHub CI ≠ 財務 UAT |

### 1.12 CASH 開盤前庫存優先 FIFO（本任務）

| 項目 | 結果 |
|---|---|
| 分支 | `feat/cash-prior-inventory-fifo`（自同步 `master`＠`15d7837` 建立） |
| 變更 | `fifo_matcher`：CASH 按日先賣後入庫買；`detect_order_ambiguity` 對現行輸入回傳空；改寫／新增 `test_fifo` Case1–10＋1589；SPEC／PRD／README／本檔 |
| RED | `uv run pytest tests/test_fifo.py -q` → **12 failed / 5 passed**（主因 `ORDER_AMBIGUITY` 短路整組，或依 time 用當日 BUY 解套） |
| GREEN | `_run_cash_group` 按日先 SELL 後 BUY；DAY_TRADE 不動；目標測全綠 |
| REFACTOR | GREEN 已抽出 `_cash_day_sort_key`；無獨立 restruct commit |
| 本機 REGRESSION | `uv run pytest -q` → **106 passed**／76.53s（2026-11-22）；`git diff --check` 通過；正式 DB **未**動 |
| 判定 | **有證據 TDD**（見 §6.2 `cash_prior_inventory_fifo_v1`） |

### 1.13 PR #7 CR-01～04 修正與副本 UAT（本任務）

| 項目 | 結果 |
|---|---|
| 分支 | `feat/cash-prior-inventory-fifo`（自 `77f3ed7` 續作） |
| 變更 | `ALGORITHM_VERSION`→`fifo_v2_cash_prior_inventory`；`quantity_conservation`／`build_audit` 納入 approved opening；`input_fingerprint` 含 source_order／帳戶／幣別／政策；Backup 預設 ro；合成 SQLite 整合測；PRD／SPEC／UAT 摘要 |
| RED | `uv run pytest tests/test_fifo_cr_fixes.py tests/test_fifo_sqlite_integration.py -q` → **9 failed／5 passed**（版本仍 `fifo_v1`、守恆拒 `opening_lots`、fingerprint 未含 source_order） |
| GREEN | 最小改 `config`／`allocation_service`／`reconciliation`／`fifo_matcher`／`backup_service`；同檔 **14 passed** |
| REFACTOR | 無獨立結構重構（僅 import 整理） |
| 本機 REGRESSION | `uv run pytest -q` → **120 passed**／65.16s（2026-11-22）；`test_fifo` 17 passed；正式 DB **未**動 |
| 副本 UAT | 見 `docs/test/PR7_FIFO_UAT.md`；基準 worktree＠`77f3ed7` vs 候選；1589 同日賣沖 2/3 舊庫存；結論 **APPROVE** |
| 判定 | **有證據 TDD**（見 §6.2 `pr7_fifo_cr_fixes_v1`） |

### 1.14 歷史文件一致性 Phase B（本任務；僅文件／Rules）

| 項目 | 結果 |
|---|---|
| 分支 | `docs/history-standardization-phase-b`（自 `master`＠`58430d5`） |
| 變更範圍 | SPEC／PRD 狀態與欄 E／§9／CLI 敘述；README UAT 路徑；BUGBOT 指針；TDD.md 導覽；本檔後補；Workflow §7 路徑＋§8 文件慣例；Class C 橫幅；`commit-rule` 尾符號 |
| 業務碼／測試／CI YAML | **未**修改 |
| 本機 REGRESSION | `uv run pytest -q` → **120 passed**／56.69s（2026-11-22）；`git diff --check` 通過；正式 DB **未**動 |
| 判定 | **文件整理**（非業務 TDD）；正式 DB **未**動；未納入 `.cursor/plans/`、`esun_local_changes.patch`、`scripts/` |

### 1.15 Phase C Python 品質改善（本任務；REFACTOR）

| 項目 | 結果 |
|---|---|
| 基準 | `master`＠`471784d`；K 節預設：刪暫存、C1 含 alembic UP、C3 清測試 FURB157、C4 僅常數／RUF015／parser（**不做**大面積財務 format）、BLE001／PLW1510 保留、修 SIM222；**未**改 Phase D／CI |
| 變更範圍 | C1 import／UP／RUF010；C2 公開 API Google docstring＋`report_finance` Protocol；C3 測試 FURB157／F841／RUF059／SIM222；C4 `AMOUNT_TOLERANCE=Decimal(1)`、UAT RUF015、`esun_xlsx_parser` SIM103／PIE810 |
| 財務公式／FIFO 政策／報表 A～W 契約／財務 assert | **未**改寫語意；斷言**未**放寬 |
| 正式 DB／真實對帳單／正式 output | **未**讀寫 |
| Ruff（tracked） | 222 → **3**（剩餘 hooks BLE001×2、契約測 PLW1510×1，刻意保留） |
| 本機 REGRESSION | `uv run pytest -q --tb=line` → **120 passed**／69.47s（2026-11-22） |
| 判定 | **品質 REFACTOR／回歸**（非業務 RED→GREEN）；Phase D `lint.select`／窄集合 CI **另案** |
| Commit（寫入當時） | **尚未**建立（待使用者授權） |

> **後補（2026-11-22；不覆寫上方「寫入當時」列）**
> - Commit：`ad80c06` — `restruct：Phase C 品質整理與公開 API docstring`
> - Push／PR：[PR #10](https://github.com/poyu88/trading_report/pull/10)（`feature/phase-c-python-quality` → `master`）
> - GitHub CI：Actions run [`45035063117`](https://github.com/poyu88/trading_report/actions/runs/45035063117) → **SUCCESS**（僅 pytest；≠ 本機 pytest 替代）
> - 獨立 CR：**PASS WITH NOTES**；Finding 1（`Sequence[Protocol]`）／Finding 2（本後補）於後續 commit 補正；Finding 3／4 另案追蹤
> - CR Finding 1／2 補正後本機 REGRESSION：`uv run pytest -q --tb=line` → **120 passed**／68.91s（2026-11-22）；財務迴圈未改

### 1.16 Phase D Ruff 規則標準化與 CI 整合（本任務；品質基礎設施）

| 項目 | 結果 |
|---|---|
| 基準 | `master`＠`f05a415`（PR #10 已合併）；分支 `chore/phase-d-ruff-ci` |
| 變更範圍 | `pyproject.toml` 凍結 Ruff 0.17.6 等效 `lint.select`（407 codes）；Hooks BLE001 精確 noqa×2；CLI 契約測 `subprocess.run(..., check=False)`；`.github/workflows/pytest.yml` 新增獨立 `lint` Job；同步 CODING_STANDARDS／DEVELOPMENT_WORKFLOW／本檔；audit 僅後補 |
| 財務公式／FIFO／Schema／Parser／報表 A～W／財務 assert | **未**改寫 |
| 正式 DB／真實對帳單／正式 output | **未**讀寫 |
| 依賴升級 | **無**（ruff 維持 0.17.6／`uv.lock` 未改） |
| Ruff Baseline（修改前） | tracked 61 `.py`；診斷 **3**（BLE001×2、PLW1510×1）；format `--check`：**25** would reformat（僅記錄） |
| Ruff（修改後本機） | `uv run --no-sync ruff check --no-cache .` → **All checks passed**（修復 PLW1510×1；刻意豁免 BLE001×2） |
| 本機 REGRESSION | `uv run --no-sync pytest -q --tb=line` → **120 passed**／83.96s（2026-11-22） |
| GitHub CI／PR／Merge／人工 UAT／獨立 CR | 見下方後補（寫入當時為尚未） |
| 判定 | **品質基礎設施**（非業務 RED→GREEN）；Format 全庫／Google D 另案 |

> **後補（2026-11-22；本機驗證後）**
> - 本機 REGRESSION：**120 passed**／83.96s；`ruff check .` All checks passed；`git diff --check` 通過
> - Commit：`06fe96a`；Push：`origin/chore/phase-d-ruff-ci`；PR：[#11](https://github.com/poyu88/trading_report/pull/11)
>
> **後補（2026-11-22；PR #11 CI／獨立 CR；保留 FAIL 史實）**
> - GitHub CI run [`45040723414`](https://github.com/poyu88/trading_report/actions/runs/45040723414)：`pytest` **SUCCESS**；`ruff` **FAILURE**（EXE001×2：hooks 有 shebang 但非 executable；Windows 本機未觸發）
> - 獨立 CR（HEAD `06fe96a`）：**FAIL**（Blocking：EXE001 跨平台偽陰性）
> - 當時工作樹修正方向：移除兩 hooks 的 shebang（實際由 `hooks.json` 以 `uv run python …` 呼叫；不改 fail-open／敏感檢查邏輯）
>
> **後補（2026-11-22；EXE001 補正 Commit 與最新 CI／第二輪 CR）**
> - 補正 Commit：`f8b68bf` — `fix：移除 hooks shebang 以通過 CI EXE001`
> - GitHub CI run [`45041273011`](https://github.com/poyu88/trading_report/actions/runs/45041273011)：`ruff` **SUCCESS**；`pytest` **SUCCESS**（≠ 本機；≠ 覆寫 run `45040723414` 失敗史實）
> - 第二輪獨立 CR（HEAD `f8b68bf`）：**PASS WITH NOTES**（P1 RESOLVED；P2／P3 文件 NOTES）
> - Merge／人工 UAT：仍須使用者明確授權

### 1.17 Two-Pass FIFO Same-Day Reconciliation（本任務）

| 項目 | 結果 |
|---|---|
| 分支 | `feature/fifo-same-day-reconciliation`（自 `master`＠`474a95b`） |
| 變更 | CASH Pass2 同日補沖銷；`match_type`；`day_trade_annotation`；Alembic `b2c3d4e5f6a7`；SPEC／PRD／FIFO-05／FIFO-09；Case3／4／7／9／time-ignore 契約改寫 |
| RED | `uv run pytest tests/test_same_day_reconciliation.py tests/test_day_trade_annotation.py …` → **9 failed／3 passed**（缺 Pass2／`match_type`／annotation／版本仍 v2） |
| GREEN | `_run_cash_group` Pass2；`Allocation.match_type`；annotation Layer3；`ALGORITHM_VERSION=fifo_v3_two_pass_same_day_reconcile` |
| REFACTOR | 無獨立 restruct（Pass2 helper 於 GREEN 抽出） |
| 本機 REGRESSION | `uv run pytest -q` → **128 passed**／66.92s（2026-11-26）；正式 DB **未** apply／migrate／寫入 |
| RCA | `docs/test/RCA_two_pass_fifo_same_day.md` |
| 隔離 UAT | 合成 2236：`data/uat/fifo_same_day_2236/`＋`output/uat_fifo_same_day_2236/`；Pass1=3600／Pass2=400／未售0／非 DRAFT；annotation suspected=1000≠reconciled=400；正式 DB mtime 未變；見 `docs/test/UAT_fifo_same_day_2236.md` → **PASS** |
| 判定 | **有證據 TDD**（見 §6.2 `fifo_v3_two_pass_same_day_v1`）；隔離 UAT **PASS**；Commit／Push／PR／CI **待**使用者授權 |

### 1.18 PR #12 CR Fixes（本任務）

| 項目 | 結果 |
|---|---|
| 分支 | `feature/fifo-same-day-reconciliation` |
| 變更 | CR-01～13：annotation 支持股數／TWD 稅適用／AMBIGUOUS／例外隔離；migration DAY_TRADE backfill；report ON／OFF＋fault；2236 合成 E2E；UAT run 目錄保護／verdict 延後；audit 可追溯欄；Pass2 邊界回歸；docstring／SPEC |
| RED | `uv run pytest tests/test_day_trade_annotation.py -q` → **5 failed／7 passed**（缺 `half_rate_sell_qty`／AMBIGUOUS／完整 try／CR-12 欄；非 TWD 誤套 HALF_RATE） |
| GREEN | `day_trade_annotation` 契約修正；migration backfill；`include_day_trade_annotation`；UAT／E2E／matcher 邊界測 |
| REFACTOR | touched API Google docstring（無行為變更） |
| 本機 REGRESSION | `uv run pytest -q` → **145 passed**／57.98s（2026-11-26）；`uv run ruff check .` 通過；正式 DB **未** apply／migrate／寫入 |
| 判定 | **有證據 TDD**（見 §6.2 `pr12_cr_fixes_v1`）；Commit／Push／PR 回覆 **待**使用者授權 |

### 1.19 PR #12 Round-2 CR Fixes（本任務）

| 項目 | 結果 |
|---|---|
| 分支 | `feature/fifo-same-day-reconciliation` |
| 變更 | Round-2：CR-02 商品／生效日稅適用；CR-04 annotation 準備全包例外＋OFF 跳過；CR-06 原始九筆 Parser／Import E2E；CR-05 migration FK／opening／lossy downgrade；CR-07 Excel A–W 比較；CR-10／11 UAT verdict／WAL／獨立 out；CR-12 same_day vs half_rate ids |
| RED | `uv run pytest tests/test_day_trade_annotation.py tests/test_annotation_report_noninterfere.py tests/test_fifo_same_day_2236_original_import_e2e.py -q` → **7 failed／15 passed**（ETF／未知／生效日前仍 HALF；缺 CR-12 欄；prep 未隔離；缺 half_rate ids） |
| GREEN | `tw_sec_tax_v2` 分類＋生效日；report prep 邊界；原始九筆 import E2E；migration／UAT／audit 欄位強化 |
| REFACTOR | 無獨立 restruct |
| 本機 REGRESSION | `uv run pytest -q` → **153 passed**／71.67s（2026-11-26）；`uv run ruff check .` 通過；正式 DB **未** apply／migrate／寫入 |
| 判定 | **有證據 TDD**（見 §6.2 `pr12_cr_r2_v1`）；Commit／Push／PR 回覆 **待**使用者授權 |

### 1.20 PR #12 Round-3 CR Fixes（本任務）

| 項目 | 結果 |
|---|---|
| 分支 | `feature/fifo-same-day-reconciliation`（基線審查 `ddc7530`） |
| 變更 | Round-3：CR-02 `INFERRED_TW_COMMON_STOCK`＋`tw_sec_tax_v3` 有效窗；CR-06 原始序／permutation／Excel／費用守恆；CR-10 `build_uat_checks`＋反向測；CR-07 `REQUIRED_AUDIT_KEYS`＋未平倉／未配對；CR-05 migration 全財務欄；CR-11 指紋限制文件；CR-13 docstring |
| RED | 先擴充 `test_day_trade_annotation`／`test_uat_fifo_same_day_verdict`／`test_annotation_report_noninterfere`／original import E2E／migration 斷言（針對尚未滿足之 inferred／有效窗／verdict 假性通過／嚴格 audit keys） |
| GREEN | annotation v3；UAT `build_uat_checks`；非干涉嚴格化；E2E／migration／UAT 文件 |
| REFACTOR | touched API／UAT helpers Google docstring（無行為變更） |
| 本機 REGRESSION | `uv run pytest -q` → **180 passed**／64.28s（2026-11-26）；`git diff --check` 通過；`uv run ruff check .` 通過；正式 DB **未** apply／migrate／寫入 |
| 判定 | **有證據 TDD**（見 §6.2 `pr12_cr_r3_v1`）；Commit／Push／PR 回覆 **待**使用者授權 |

### 1.21 PR #12 Round-4 CR Fixes（本任務）

| 項目 | 結果 |
|---|---|
| 分支 | `feature/fifo-same-day-reconciliation`（基線審查 `07d0f31`） |
| 變更 | Round-4：CR-10A／B／C 真實 Excel 財務驗證＋檔案層故障注入；CR-06A／B／C Owner canonical 列序＋permutation 財務＋Trace 逐筆費用；CR-02A／B／C 稅期間文件／核實期限／MIXED 分類 |
| RED／證據性質 | **事後驗證／新增回歸**：本輪先寫失敗契約測並於同輪最小實作；**未**另行留存獨立 RED pytest 失敗輸出。誠實標記，不冒充已執行 RED。 |
| GREEN | `verify_detail_xlsx_finance`／`resolve_required_outputs`；`detail_xlsx_finance_ok` 必填；Owner 列序；`MIXED_INSTRUMENT_EVIDENCE`；SPEC／audit 依據欄 |
| REFACTOR | 無獨立 restruct |
| 本機 REGRESSION | `uv run pytest -q` → **205 passed**／78.18s（2026-11-26）；`uv run ruff check .` 通過；正式 DB **未** apply／migrate／寫入 |
| 判定 | **有證據（事後驗證）**（見 §6.2 `pr12_cr_r4_v1`）；Commit／Push／PR 回覆 **待**使用者授權 |

### 1.22 CR-10A 獨立財務黃金驗證（本任務）

| 項目 | 結果 |
|---|---|
| 分支 | `feature/fifo-same-day-reconciliation`（審查基線 `10eab5d`；唯一授權 **CR-10A**） |
| 變更 | `compute_finance_golden_from_uat_trades` 擴充 cost／income／interest／unsold／min_detail_rows；`verify_detail_xlsx_finance` 獨立比對 qty／fees／tax／interest／cost／income／profit＋結構下限；正向案例改多列合成；RED-07 標 skip 待辦 |
| RED | `uv run pytest tests/test_uat_fifo_same_day_verdict.py -k "cost_income_both_up or cost_income_both_down or buy_qty or sell_qty or single_row_fake or compute_finance_golden or matching_totals" -v --tb=short` → **6 failed／1 passed**（cost+1／income+1 仍 ok；qty 竄改仍 ok；單列灌總額仍 ok；golden 缺 `interest` 等鍵）。RED-06（清空必要儲存格）於舊碼已因恒等式失敗而 PASSED。 |
| GREEN | 擴充 golden；verify 獨立欄位＋`data_rows < min_detail_rows` fail-closed；多列正向 helper |
| REFACTOR | 無獨立 restruct（僅測試 import 整理） |
| 本機 REGRESSION | 相關：`tests/test_uat_fifo_same_day_verdict.py`＋`file_fault` → **43 passed／1 skipped**；全量 `uv run pytest -q` → **211 passed／1 skipped**／83.85s（2026-11-26）；`uv run ruff check scripts/uat_fifo_same_day_2236.py tests/test_uat_fifo_same_day_verdict.py` 通過；正式 DB mtime **2026-11-22**（本輪**未**寫入） |
| 判定 | **有證據 TDD**（見 §6.2 `cr10a_finance_verify_v1`）；**待複審**；Commit／Push／PR **未**執行 |

### 1.23 GOLD-CR 第二批最小修正（本任務）

| 項目 | 結果 |
|---|---|
| 分支 | `feature/fifo-same-day-reconciliation`（基線 `ba27f30`；僅授權三項） |
| 變更 | `_norm_num_key` 可序列化唯一非法鍵；`compare_fingerprint_bundles` 納入 WAL／SHM；`git_security_audit` 實際 `git ls-files` |
| RED | `uv run pytest tests/test_golden_cr_fixes.py::test_gold_cr06_invalid_norm_key_unique_and_json_serializable tests/test_golden_cr_fixes.py::test_gold_cr03_fingerprint_drift_includes_wal_shm tests/test_golden_cr_fixes.py::test_gold_cr04_git_security_audit_uses_git_commands -q` → **3 failed**（`object` 不可 JSON；缺 `compare_fingerprint_bundles`／`git_security_audit`） |
| GREEN | 序列號標記取代 `object()`；指紋前後比含 sidecar；git 稽核寫入 evidence |
| REFACTOR | 無 |
| 本機 REGRESSION | 相關 `test_golden_cr_fixes`＋`test_decimal_text_normalize` → **37 passed**；全量 `uv run pytest -q` → **248 passed／1 skipped**／63.67s；`uv run ruff check .` 通過；正式 DB **未**寫入 |
| 判定 | **有證據 TDD**（見 §6.2 `golden_cr_batch2_v1`）；待獨立複審；Phase 2／Merge／Migration **未**授權 |

### 1.24 GOLD-CR-04／05／10／11 收斂（本任務）

| 項目 | 結果 |
|---|---|
| 分支 | `feature/fifo-same-day-reconciliation`（基線 `4da77f0`） |
| 變更 | `git_security_audit` 檢查 returncode；`classify_capital_csv_row`；`resolve_batches_by_sha256`；交叉核對 trade_type／currency／account／parse_status／列相對序 |
| RED | 4 新測 failed（缺 runner／classify／resolve；交叉缺 trade_type） |
| GREEN | 上列函式＋`analyze_capital_csv`／`cross_check_csv_to_db` 最小接線 |
| REFACTOR | 無 |
| 本機 REGRESSION | `test_golden_cr_fixes` → **28 passed**；全量 `uv run pytest -q` → **252 passed／1 skipped**／64.92s；`uv run ruff check .` 通過；正式 DB **未**寫入 |
| 判定 | **有證據 TDD**（見 §6.2 `golden_cr_batch3_v1`）；PENDING 外部鍵／多帳戶真實樣本維持；Phase 2／Merge／Migration **未**授權 |

### 1.25 GOLD-CR-10 收尾與 Phase 0／1 收斂（本任務）

| 項目 | 結果 |
|---|---|
| 分支 | `feature/fifo-same-day-reconciliation`（基線 `51895c3`） |
| 變更 | invalid／excluded 分計；`csv_acceptance_gate`；交叉有非法列不得 PASS；Phase 0／1 收斂摘要 |
| RED | `test_gold_cr10_invalid_rows_separated_and_block_acceptance` failed（缺分計／gate） |
| GREEN | `build_capital_csv_analysis_from_rows`／gate／cross_check／summary blockers |
| REFACTOR | 無 |
| 本機 REGRESSION | `test_golden_cr_fixes` → **29 passed**；全量 **253 passed／1 skipped**／63.96s；ruff 通過；正式 DB **未**寫入 |
| 判定 | Phase 0／1 基礎開發收尾；待 Owner 確認 Phase 2；Merge／Migration **未**授權 |

### 1.26 Phase 2 獨立 C 層（本任務）

| 項目 | 結果 |
|---|---|
| 分支 | `feature/fifo-same-day-reconciliation` |
| 變更 | `backend/golden/expected_c.py`；`scripts/_golden_phase2_expected_c.py`；HTML／玉山 `invalid_row_count=UNKNOWN`；Phase02／PENDING／STATUS 文件 |
| RED | `tests/test_golden_expected_c.py` 收集期 `ModuleNotFoundError: backend.golden` |
| GREEN | 獨立彙總／CASH Two-Pass／§7 損益；本機 `data/golden/expected_c/`（gitignore） |
| REFACTOR | ruff FURB157（`Decimal(0)`）；無業務行為變更 |
| 本機 REGRESSION | `test_golden_expected_c` → **8 passed**；全量 **261 passed／1 skipped**／74.78s；ruff 通過；正式 DB **未**寫入 |
| 判定 | Phase 2 C 層本機完成；待獨立 Reviewer；CR-10A／Merge／Migration **未**授權 |

### 1.27 Phase 2 複審修正（本任務）

| 項目 | 結果 |
|---|---|
| 分支 | `feature/fifo-same-day-reconciliation` |
| 變更 | trade_id 來源+列號；負數 TRUNC 朝零；帳戶／幣別分池；來源完整性閘門；逐筆 allocation_lines；GOLD-001-2236 |
| RED | 擴充 `test_golden_expected_c` → **9 failed／7 passed**（缺唯一 ID／trunc 公開／integrity／逐筆等） |
| GREEN | 上列契約最小實作；本機 expected_c 重產 |
| REFACTOR | 無大型重構 |
| 本機 REGRESSION | `test_golden_expected_c` → **16 passed**；全量 **269 passed／1 skipped**／81.41s；ruff 通過；正式 DB **未**寫入 |
| 判定 | 複審項已修；待獨立 Reviewer 接 CR-10A；Merge／Migration **未**授權 |

### 1.28 Phase 3／CR-10A 接回（本任務）

| 項目 | 結果 |
|---|---|
| 分支 | `feature/fifo-same-day-reconciliation`（Owner PR #12 Phase 3 授權） |
| 變更 | Phase2 `phase2_exit_code`／`may_mark_full_acceptance`；`report_finance` 負數朝零；`compare_c_d`／`phase3_pipeline`；RED-07 逐筆互抵；`uat_exit_code`；本機 CR-10A UAT 腳本 |
| RED | `test_golden_phase2_exit`／`test_report_finance_trunc_neg`／`test_golden_compare_c_d` 缺實作／負數 `-1.9→-2` |
| GREEN | 上列最小實作；合成 C↔D；真實 GOLD-001-2236 隔離 UAT **PASS**（證據本機 gitignored） |
| REFACTOR | 無大型重構 |
| 本機 REGRESSION | `uv run pytest -q` → **285 passed**／66.31s；`uv run ruff check .` 通過；正式 DB **未**寫入 |
| 判定 | 初版接回；後續複審見 §1.29 |

### 1.29 Phase 3 複審修正（本任務）

| 項目 | 結果 |
|---|---|
| 分支 | `feature/fifo-same-day-reconciliation`（PR #12 Phase 3 複審） |
| 變更 | C `allocation_lines`→Trace 逐筆指紋核對；`open_cost` 觀測／禁填 expected；CR-10B 故障 summary／exit；CR-10C 產物內容；WAL／SHM 指紋；GOLD-004 全年 D |
| RED | per_row 未接 C；open_cost 無條件 0；CR-10B 僅 helper |
| GREEN | `allocation_line_finance_rows`／`compare_allocation_lines_to_trace_rows`；`observe_open_cost_from_detail_xlsx`；UAT／004 腳本 |
| REFACTOR | 無大型重構 |
| 本機 UAT | GOLD-001-2236 **PASS**；GOLD-004 **PASS**（HTML bridge；CSV Parser 仍 PENDING）；正式 DB 指紋 PASS |
| 本機 REGRESSION | `uv run pytest -q` → **288 passed**／65.08s；`uv run ruff check .` 通過；正式 DB **未**寫入 |
| 判定 | 可驗證財務項已收斂；Merge／Migration **未**授權 |

### 1.30 Phase 3 合併前收尾（本任務）

| 項目 | 結果 |
|---|---|
| 分支 | `feature/fifo-same-day-reconciliation`（PR #12 Phase 3 合併前收尾） |
| 變更 | GOLD-004 `decide_gold004_verdict`（必要失敗→FAIL）；CR-10C 守恆實際值／audit 一致性；CR-10A 重複鍵多重集＋列數；CR-10B 故障用實際觀測；Excel 未驗證範圍明示 |
| RED | `tests/test_golden_phase3_wrap.py`：缺 `decide_gold004_verdict`；守恆僅字串存在；重複鍵 dict 覆蓋 |
| GREEN | `decide_gold004_verdict`；`verify_audit_artifacts_content` 強化；`compare_allocation_lines_to_trace_rows` 多重集；UAT 腳本 |
| REFACTOR | 無大型重構 |
| 本機 UAT | GOLD-001-2236 **PASS**（fault 僅 `detail_xlsx_finance_ok`）；GOLD-004 **PASS**（`necessary_ok`；HTML bridge；CSV Parser 仍 PENDING） |
| 本機 REGRESSION | `uv run pytest -q` → **299 passed**／74.81s；`uv run ruff check .` 通過；正式 DB **未**寫入 |
| 判定 | 合併前財務驗收可交 Reviewer；**不得** Merge／正式 Migration／寫正式 DB |

### 1.31 原始 CR-01～13 完整銷帳（本任務）

| 項目 | 結果 |
|---|---|
| 分支 | `feature/fifo-same-day-reconciliation`（PR #12：暫停 Merge Readiness，返回原始 CR） |
| 變更 | 新增 `docs/test/PR12_ORIGINAL_CR_WRITEOFF.md`；CR-06C Trace 利息／稅非零落點斷言；UAT／PENDING 對齊；**GOLD 與原始 CR 分列** |
| 優先核對 | CR-02↔SPEC `tw_sec_tax_v3`；CR-06B Excel；CR-06C Trace 費稅息；CR-10A／B／C 對回 Round-4＋Phase 3 |
| 銷帳摘要 | 無 BLOCKER／OPEN；多數 RESOLVED；02／05／06／06B／06C／10／10A／11／13 為 PASS_WITH_NOTES |
| 本機 REGRESSION | `uv run pytest -q` → **299 passed**／66.52s；`uv run ruff check .` 通過；正式 DB **未**寫入 |
| 判定 | 原始 CR 銷帳表已交；**等待 Reviewer 最終審查**；不得 Merge／Migration／寫正式 DB |

### 1.32 CR-06C 第一片段收尾＋Merge Readiness 實查

| 項目 | 結果 |
|---|---|
| 分支 | `feature/fifo-same-day-reconciliation`（PR #12 Owner：CR-06C 必要收尾＋合併準備） |
| 強化 | Trace `allocation_id`→`sequence_no` 對位第一片段費／稅／息；後續片段必須 0；獨立 C `allocation_lines`＋Excel 買賣手續費／稅；重用 TRUNC 價金守恆 |
| GREEN | `tests/test_fifo_same_day_2236_original_import_e2e.py` **6 passed**；產品碼無變更（行為已正確，驗收強化） |
| 文件 | `PR12_ORIGINAL_CR_WRITEOFF.md` 更新 CR-06C 實際驗收範圍；非零利息維持 PENDING_DATA |
| 本機 REGRESSION | `uv run pytest -q` → **299 passed**／61.38s；`uv run ruff check .` 通過；正式 DB **未**寫入／**未** migrate |
| 判定 | 見 Merge Readiness Report；**等待 Owner 最終授權 Merge** |

### 1.33 測試資料來源與驗收誠信稽核（Merge 暫停）

| 項目 | 結果 |
|---|---|
| 分支 | `feature/fifo-same-day-reconciliation`（PR #12：Merge 前資料誠信稽核） |
| 變更 | 新增 `docs/test/PR12_TEST_DATA_SOURCE_AUDIT.md`；關鍵測試／UAT／fixture 標 `SOURCE:`；CR-06C 非零利息 `pytest.skip` 占位 |
| 十項檢查 | 初版偏樂觀；**最終複審**見 §1.34 |
| 本機 REGRESSION | `uv run pytest -q` → **299 passed／1 skipped**／68.28s；`uv run ruff check .` 通過；正式 DB **未**動；**暫停 Merge** |
| 判定 | 稽核表已交；等待 Reviewer 最終確認 |

### 1.34 測試資料來源稽核最終複審

| 項目 | 結果 |
|---|---|
| 變更 | 稽核表改寫：REAL_DERIVED **已進公開 Git**；人工均分 xlsx 用途收緊為比較器／FAULT；處置分列 ANNOTATION_ONLY／FIXED／SYNTHETIC／PENDING／SENSITIVITY |
| 敏感 | `ORIGINAL_ROWS` 財務欄＋PR Comment 特徵值 → **Owner 待決**；未改寫歷史 |
| 測試 | 僅註解／文件；抽樣 `test_uat_fifo_same_day_verdict`；未重跑無關大型 UAT |
| 判定 | **暫停 Merge**；提交 Owner 待決事項 |

### 1.35 母版治理 v1.1.0 採用結案（本任務；僅文件／證據歸檔）

| 項目 | 結果 |
|---|---|
| 分支 | 採用：`docs/adopt-governance-1.1` → PR [#14](https://github.com/poyu88/trading_report/pull/14) **MERGED**；結案文件：`docs/governance-1.1-closeout`（本輪**未**授權 Commit） |
| Acceptance／Merge | `4019528a84ff93d432550266b22c947291664c61`／`8ee850bcc84afe62ccb6ae191b60605f2da784fd` |
| 變更範圍（已合入 master） | 9 份治理文件（AGENTS／STANDARDS／Integrity／Backup／Workflow／Pending／README／Rules）；**未**改業務碼／CI／Lockfile／品質門檻／PRD／SPEC |
| Independent CR | Stage E **FAIL**（歷史保留）→ E.2 自檢 → E.3 **PASS WITH NOTES** |
| 本機隔離 REGRESSION | Clean Clone；`uv sync --locked --dev` Exit 0；`ruff check .` Exit 0；`pytest -ra` → **299 passed／4 skipped**（Exit 0）；skip＝`PRIVATE_FIXTURE_UNAVAILABLE` |
| 歷史哨兵 FAIL | `TRADING_DB_PATH` 覆寫 Alembic URL → 1 FAIL（**保留**）；正式重跑未設 env 後通過；**未**改 `alembic/env.py` |
| PR CI | [`46042047293`](https://github.com/poyu88/trading_report/actions/runs/46042047293) SUCCESS；`299 passed, 4 skipped` |
| master CI | [`46042689924`](https://github.com/poyu88/trading_report/actions/runs/46042689924) SUCCESS；`299 passed, 4 skipped` |
| VP-TR | 001～003 **PASS**；004 分層（A／工具 PASS；C／D **PENDING**）；005～007 **PENDING** |
| 判定 | **文件／治理採用結案紀錄**；Exit 0 ≠ 全部需求／真實 UAT 通過；私人證據僅 Evidence ID |

### 1.36 群益匯入 A3／B2 最小追溯（本任務）

| 項目 | 結果 |
|---|---|
| 分支 | `feature/capital-broker-import-a3-b2`（自 `master`＠`b776954`） |
| 範圍 | Preview 暴露 `profile_version`／`finance_totals`／`trade_type`；`list_row_provenance`＋CLI `import trace`；**未**改 `esun_xlsx_parser` 業務邏輯；**未** Migration／正式 DB；**未**升 `statement_html_v1` version |
| RED | `uv run pytest tests/test_capital_import_a3_b2.py -q` → **2 failed／1 passed**（缺 `profile_version`／`list_row_provenance`；未支援買賣別既有行為已綠） |
| GREEN | `import_service`：`summarize_ok_finance`／`count_trade_types`／`list_row_provenance`；CLI preview 財務摘要＋`import trace`；同檔 **3 passed** |
| 本機 REGRESSION | `uv run pytest -q` → **308 passed／1 skipped**／88.74s（Exit 0）；`uv run ruff check .` Exit 0 |
| 真實 Preview | `input/群益.xls`：65／BUY22／SELL43／excluded2／error0；股數 6592／成交 1294539／手續費 1195／稅 2501／淨收付 383583；CASH 65 |
| 隔離 Import | DB `data/uat/capital_import/capital_a3_b2.db`（**非** `data/trading.db`）；apply 65＋excluded2；再 apply → `already_imported`；正式 DB mtime 未變 |
| Commit／Push／Merge | **未**執行（待 Owner 授權） |
| 判定 | **有證據 TDD**（見 §6.2 `capital_import_a3_b2_v1`）；交 Owner Review；**不**開始玉山 |

> **後補（2026-11-29）**：功能 Commit **`a0276d6`**（`add：完善群益 Preview 財務合計與單列來源追溯`）已入庫；Independent CR Commit 結案 **PASS WITH NOTES**；Push／PR／Merge 當時仍待 Owner 授權。不改寫上方 RED／GREEN 史實列。

### 1.37 玉山匯入 A3／B2＋CLI DB 路徑隔離（本任務）

| 項目 | 結果 |
|---|---|
| 分支 | `feature/esun-broker-import-a3-b2`（自 `master`＠`1c19082`） |
| 範圍 | 玉山 A3 沿用群益 Preview 財務／trade_type；B2 多列追溯（日期列／代號列／原始代號）寫入 raw_json；`TRADING_SOURCE_ARCHIVE_DIR`；CLI root `--db` 不得靜默回退正式 DB；**未** Migration；**未**升 `esun_xlsx_v1` version |
| RED（玉山 B2／archive） | `uv run pytest tests/test_esun_import_a3_b2.py -q` → **2 failed／1 passed**（缺 `date_source_row`；archive env 未隔離） |
| GREEN（玉山） | `esun_xlsx_parser` 寫入 `_src_*`；`list_row_provenance` 露出；`resolve_source_archive_dir`；同檔 **3 passed** |
| RED（CLI `--db`） | `uv run pytest tests/test_cli_db_path_isolation.py -q` → **3 failed／4 passed**（root `--db` 被 subparser `default=None` 覆蓋） |
| GREEN（CLI） | `backend/cli.py` subparser `--db`→`argparse.SUPPRESS`；同檔 **7 passed** |
| Fresh 隔離 UAT | run_id `20261129T152653Z_esun_a3b2`；DB／archive／output 均在該 run 目錄；batch `308499dd-e808-468e-89cd-fe18291d3a25`；65 筆財務／現沖／追溯／再 apply 對齊；證據 `output/uat_esun_import/20261129T152653Z_esun_a3b2/` |
| 本機 REGRESSION | `uv run ruff check .` Exit 0；`uv run pytest -q` → **318 passed／1 skipped**／102.13s（Exit 0）；執行前已清除 `TRADING_DB_PATH`／archive env |
| 先前錯誤 apply | **INVALIDATED**（root `--db` 誤寫；見 Incident）；**不得**當隔離 PASS |
| Incident | `docs/test/INCIDENT_20261129_trading_db_esun_miswrite.md`（**OPEN**；未清理） |
| Commit／Push／Merge | **未**執行（待 Owner 授權） |
| 判定 | 玉山功能／Fresh UAT／CLI 修正有證據；Incident **獨立 OPEN**；交 Owner Review |

### 1.38 富邦匯入 A3／B2（本任務；樣本不完整）

| 項目 | 結果 |
|---|---|
| 分支 | `feature/fubon-broker-import-a3-b2`（自 `master`＠`3bfb005`） |
| 來源 | `input/富邦_20260101_20261121.csv`（UTF-8-SIG CSV；gitignore；**部分樣本**） |
| 範圍 | 新 Profile `fubon_csv_v1`；normalizer 支援 `名稱(代號)`；無成交日＋無交易類別 → 排除副表頭；重用既有 CSV parser／Preview／provenance／archive env；**未**新 Parser 模組；**未** Migration；**未** FIFO／完整帳戶驗收 |
| RED | `uv run pytest tests/test_fubon_import_a3_b2.py -q` → **3 failed**（無法拆解 `精誠(6214)`；副表頭進 error） |
| GREEN | `split_symbol_and_name`＋空日／空類別排除；同檔 **3 passed**；群益／玉山相關測通過 |
| Fresh 隔離 UAT | run_id `20261129T162625Z_fubon_a3b2`；batch `d688a2d3-0c56-466a-b368-f3c1f96285b0`；10 trades／excluded1；財務對齊獨立基準；再 apply `already_imported`；證據 `output/uat_fubon_import/20261129T162625Z_fubon_a3b2/` |
| 本機 REGRESSION | `uv run ruff check .` Exit 0；`uv run pytest -q` → **321 passed／1 skipped**／126.47s（Exit 0） |
| Commit／Push／Merge | **未**執行（待 Owner 授權） |
| 判定 | 本次樣本匯入 A3／B2 **有證據**；完整歷史／現沖真實覆蓋／FIFO＝**PENDING／N/A**；Incident／VP-TR-005／008 **未**動 |

### 1.39 群益 CSV 第二格式匯入 A3／B2（本任務；部分樣本）

| 項目 | 結果 |
|---|---|
| 分支 | `feature/capital-csv-import-a3-b2`（自 `master`＠`8516b5a`） |
| 來源 | `input/群益_20230101-20231231.csv`（UTF-8-SIG CSV；gitignore；**部分樣本**） |
| 範圍 | 新 Profile `capital_csv_v1`（不覆寫 `statement_html_v1`）；重用既有 CSV parser／Normalizer／Preview／provenance／archive env；**未**新 Parser 模組；**未** Migration；**未**改全域去重契約；**未** FIFO／完整帳戶驗收 |
| RED | `uv run pytest tests/test_capital_csv_import_a3_b2.py -q` → **4 failed**（找不到 `capital_csv_v1.json`） |
| GREEN | 新增 `configs/profiles/capital_csv_v1.json`；同檔 **4 passed**；無 backend 程式變更 |
| Fresh 隔離 UAT | run_id `20261129T194000Z_capital_csv_a3b2`；batch `585d7d0b-fe7c-406d-8bb3-21d50a764502`；29 trades（買 14／賣 15）／excluded 3／error 0；財務對齊獨立 Decimal 基準；再 apply `already_imported`；archive SHA 一致；證據 `output/uat_capital_csv_import/20261129T194000Z_capital_csv_a3b2/` |
| 本機 REGRESSION | `uv run ruff check .` Exit 0；`uv run pytest -q` → **326 passed／1 skipped**／100.97s（Exit 0）；執行前已清除 `TRADING_DB_PATH`／archive env |
| Commit／Push／Merge | **未**執行（待 Owner 授權） |
| 判定 | 本次 CSV 樣本匯入 A3／B2 **有證據**；DAY_TRADE／融資融券真實覆蓋／跨格式交易去重／FIFO＝**PENDING／N/A**；Incident／VP-TR-005／008 **未**動 |

### 1.40 永豐金證券匯入 A3／B2（本任務；部分樣本）

| 項目 | 結果 |
|---|---|
| 分支 | `feature/sinopac-import-a3-b2`（自 `master`＠`b7bce54`） |
| 來源 | `input/永豐_20210101-20211231.xlsx`（真 XLSX；gitignore；**部分樣本**） |
| 範圍 | 新 Profile `sinopac_xlsx_v1`；重用既有 Excel parser／Preview／provenance／archive；Normalizer 最小擴充：應付／應收 → 淨收付；**未**新 Parser 模組；**未** Migration；**未**改全域去重；**未** FIFO／完整帳戶驗收 |
| RED | `uv run pytest tests/test_sinopac_import_a3_b2.py -q` → **4 failed**（找不到 `sinopac_xlsx_v1.json`） |
| GREEN | `sinopac_xlsx_v1.json`＋`normalizer` 應付／應收推導；同檔 **4 passed** |
| Fresh 隔離 UAT | run_id `20261129T200500Z_sinopac_a3b2`；batch `25b872d0-395e-47c7-a5ce-1c9a08501347`；43 trades（買 19／賣 24）／excluded 1／error 0；財務對齊獨立 Decimal 基準；再 apply `already_imported`；archive SHA 一致；證據 `output/uat_sinopac_import/20261129T200500Z_sinopac_a3b2/` |
| 本機 REGRESSION | `uv run ruff check .` Exit 0；`uv run pytest -q` → **330 passed／1 skipped**／107.45s（Exit 0）；執行前已清除 `TRADING_DB_PATH`／archive env |
| Commit／Push／Merge | **未**執行（待 Owner 授權） |
| 判定 | 本次樣本匯入 A3／B2 **有證據**；DAY_TRADE／融資融券真實覆蓋／FIFO＝**PENDING／N/A**；Incident／VP-TR-005／008／009 **未**動 |

### 1.42 B1-A 批次操作便利性／自動歸檔（本任務；修正後）

| 項目 | 結果 |
|---|---|
| 分支 | `feature/batch-import-user-workflow`（base `e942a8b`） |
| CR-01 | 遞迴掃描套用 `DEFAULT_SCAN_EXTS`；排除分類／TEST_ONLY 目錄 — **PASS** |
| CR-02 | 歸檔失敗／部分 ERROR／跳過 → Exit ≠ 0；取消＝0；交易不回滾 — **PASS** |
| 混合券商 | 逐檔 Profile／建議券商／預設帳戶；UAT 一次處理五券商格式 — **PASS** |
| 隔離 UAT | run `20261129T222533_plus_0800_b1a`；Evidence `output/uat_b1a_workflow/20261129T222533_plus_0800_b1a/evidence/` |
| UAT 摘要 | 掃描 5 檔皆 `single_match`；Apply＋YES 後全移至 `imported/<券商>/`；再掃描 count=0；取消不移動；正式 DB 拒絕；全錯檔→`failed` 且 exit=1；同名加時間戳 |
| 互動選單 | 已提供 `workflow menu`（含批次選擇／設定／Export／Trace）；Owner 本機實際操作驗收 — **PENDING**（交 Owner） |
| CR-03 | 混合券商禁止無範圍全域 `--account`；`--broker`+`--account` 僅覆寫該券商 — **PASS** |
| CR-04 | `auto_move_success=false` → `SKIPPED_BY_SETTING`、Exit 0、原檔保留；真失敗仍 Exit≠0 — **PASS** |
| 部分成功 review | 合成 TEST ONLY：合法入帳＋錯誤列＋移至 `review`／Exit 1 — **PASS**；真實券商部分成功樣本 — **PENDING** |
| 判定 | 功能路徑有證據；Owner 選單實操 **PENDING**；Commit／Push／PR **未**授權；VP-TR-005／008／009／GOLD-CSV-PARSER／B3-REAL-RT／Incident **未**動 |

### 1.41 標準交易 CSV 匯出／模板／重新匯入（B3；本任務）

| 項目 | 結果 |
|---|---|
| 分支 | `feature/standard-trade-export-import`（自 `master`＠`dbd6ccb`） |
| 範圍 | Export Service＋空白模板＋Profile `standard_trade_csv_v1`；`row_action` REFERENCE／ADD；CLI `export trades`／`export template`；重用 CSV Parser／Normalizer／Preview／Apply／trace／archive／檔案層去重；**未** Migration；**未**改 FIFO／全域去重；**未**開正式 DB |
| RED | 收集期 `ModuleNotFoundError: backend.services.export_service`（業務能力尚不存在） |
| GREEN | `export_service`／`standard_trade_csv`／profile／normalizer `row_action`＋`trade_type`／`trade_time`／`external_trade_id`；後續 CR 修正：ADD 必填先驗（禁 fallback）、row_action 半填判定、broker/account mismatch 拒絕入帳；`tests/test_standard_trade_export_import.py` **33 passed** |
| Fresh 隔離 UAT | run_id `20261129T213000Z_standard_trade_b3`；Source／Target 獨立 DB＋archive；TEST ONLY 合成 Round-trip 業務欄位一致；REFERENCE 不入帳；同檔 `already_imported`；錯誤列 ERROR；證據 `output/uat_standard_trade_b3/20261129T213000Z_standard_trade_b3/`（gitignore） |
| 真實券商來源 Round-trip | **PENDING**（本輪無 Owner 指定真實來源；僅 TEST ONLY） |
| 本機 REGRESSION | `uv run --locked ruff check .` Exit 0；`uv run --locked pytest -q` → **363 passed／1 skipped**／86.29s（Exit 0）；執行前已清除 `TRADING_DB_PATH`／archive env |
| Commit／Push／Merge | **未**執行（待 Owner 授權） |
| 判定 | B3 功能路徑 **有證據**；VP-TR-005／008／009／GOLD-CSV-PARSER／Incident **未**動 |

### 1.43 FR-12 年度 FIFO 明細報表 — Contract Freeze（本任務；僅文件）

| 項目 | 結果 |
|---|---|
| 基準 | `master`＠`f70b2ec`（PR #23 MERGED） |
| 授權 | Owner Contract Freeze；**未**授權 Development／pytest／Commit／Push／PR／分支 |
| 功能編號 | **FR-12**（PRD 既有 FR-01～FR-11 之後；**無衝突**） |
| 契約來源 | Stage 1 Preflight＋Supplemental Architecture Review；J-01～J-13 已裁示 |
| 變更範圍 | `docs/prd/PRD.md`（FR-12）；`docs/spec/SPEC.md`（§9.1／§10.5／ANN-01～20／Milestone C2–C3）；本檔 |
| 業務碼／測試／CLI／Schema／Migration | **未**修改 |
| 正式 DB／歷史 UAT DB | **未**開啟 |
| 產品狀態 | 契約已凍結；實作＝**未開始**；RED／GREEN＝**尚未執行**（不得虛構） |
| 維持 | Incident OPEN；VP-TR-005 PAUSED；VP-TR-008／009、GOLD-CSV-PARSER、B3-REAL-RT、歷史 FAIL／PENDING 不變 |
| 判定 | **Contract Freeze／文件**；非業務 TDD 完成 |

> **後補（2026-12-01）**：Owner 已授權 Stage 1 Development；契約 Commit `b00bd5c`；實作見 §1.44（不覆寫本 Freeze 史實列）。

### 1.44 FR-12 年度 FIFO 明細報表 — Stage 1 Development（本任務）

| 項目 | 結果 |
|---|---|
| 分支 | `feature/annual-fifo-detail-report-stage1`（base `f70b2ec`） |
| 契約 Commit | `b00bd5c` — `doc：凍結 FR-12 年度 FIFO 明細報表契約`（僅四份文件） |
| 範圍 | `annual_report_service`／`annual_writer`／`report annual` CLI；重用 `_compute_unsold`／`project_detail_rows`／`report_finance`；**未**改 FIFO／schema／menu／`report detail` |
| RED | 缺模組／契約未滿足時年報測失敗（指紋語意對齊前曾再現「過期」失敗）；測試檔 `tests/test_annual_fifo_detail_report.py` |
| GREEN | 歸檔 as-of 投影＋有效 run 檢查＋摘要 sheet＋CLI 隔離閘門；同檔 **12 passed** |
| 本機 REGRESSION | `uv run --locked ruff check .` → All checks passed；`uv run --locked pytest -q --tb=line` → **417 passed／1 skipped**／145.58s（Exit 0；2026-12-01 複跑） |
| Evidence | `output/uat_fr12_annual_stage1/20261201T134500_plus_0800_test_only/`（TEST_ONLY；gitignore） |
| 產品 Commit／Push／PR／Merge | **未**執行（待 Owner 授權） |
| 正式 DB／Migration／menu／Stage 2 | **未**動 |
| 判定 | Stage 1 功能路徑 **有證據**；真實券商年報 UAT＝**PENDING**；Independent CR／Owner UAT＝**未授權** |

> **後補（2026-12-01）**：Owner 接受 Development Completion／Independent CR PASS WITH NOTES，授權 CR Remediation（CR-N01～N07／OR-N01～N03）。見 §1.45。

### 1.45 FR-12 Stage 1 — CR Remediation（本任務）

| 項目 | 結果 |
|---|---|
| 授權範圍 | CR-N01～N07、OR-N01～N03；**不**新增產品功能／Stage 2；**不**產品 Commit |
| CR-N01 ANN-03 | 獨立測 `test_ann_03_year_prefilter_forbidden_vs_archived_projection`（前年度庫存優先消耗 vs 先篩年錯誤路徑） |
| CR-N02 ANN-07 | 強化 Two-Pass：嚴格 `STANDARD_FIFO` 600＋`SAME_DAY_RECONCILED` 400 與獨立財務 |
| CR-N03／N04 | CLI 互斥（Exit 2、開 DB 前）；broker／all／缺失／無效 run 阻擋 CLI 整合測 |
| CR-N05 | `write_detail_row_cells` 抽出共用；`annual_writer` 重用；PRD／SPEC 敘述對齊 |
| CR-N06 | PRD／SPEC／本檔區分 Contract Frozen／Development Completed／Candidate 未 Freeze／UAT PENDING／Stage 2 未實作 |
| CR-N07 | 私人 `data/`／`input/`／`output/` **未** staged；僅建議提交清單 |
| OR-N01 | `_content_digest`＋`_ForbidDbWrites` SQL 監測（ANN-15／16） |
| OR-N02 | Runtime Guard `test_ann_14_runtime_guard_fifo_not_called` |
| OR-N03 | `_ensure_consistent_read_snapshot`＋單次 trades／lots 載入斷言 |
| 年報測 | **17 passed** |
| REGRESSION | `ruff check .` All checks passed；`pytest -q` → **422 passed／1 skipped**／141.56s（Exit 0） |
| Evidence | `output/uat_fr12_annual_stage1/20261201T135500_plus_0800_cr_remediation/` |
| 產品 Commit／Push／PR／Merge／Candidate Freeze | **未**執行 |
| 判定 | Notes 修正 **有證據**；真實券商 UAT＝**PENDING**；非 Final Acceptance |

> **後補（2026-12-01）**：Owner 授權全年度真實資料隔離 UAT。見 §1.46（**非** Final Acceptance）。

### 1.46 FR-12 Stage 1 — 全年度真實交易資料 Owner UAT

| 項目 | 結果 |
|---|---|
| 資料來源 | `input/` 五檔真實券商報表（玉山／群益 HTML／群益 CSV／永豐／富邦）；**新建**隔離 DB；**未**開正式 `trading.db`；**未**開歷史 `uat_*.db` |
| 隔離 DB | `data/uat/fr12_annual_real_uat/fr12_all_years.db`（212 trades；5 帳戶；opening lots=0） |
| FIFO 準備 | 各帳戶 `match fifo` 獨立完成；CAPITAL_CSV／FUBON 無 blocking；ESUN／CAPITAL_HTML／SINOPAC 有 `INSUFFICIENT_PRIOR_BUYS` |
| 涉及年度 | **2021、2023、2025、2026**（DB 查詢；非硬編碼） |
| `--all-accounts` | 四年皆 **FAIL**（契約阻擋；不完全歷史 blocking ≤ as_of） |
| 可核對成功匯出 | 2023 `CAPITAL_CSV`／`broker_群益`（15 列全結清；獨立成本／損益一致）；2026 `FUBON_MAIN`／`broker_富邦`（3 已結／7 未結；留白與未售股數一致） |
| 零寫入 | 匯出前後 content digest **相等**；報表階段 FIFO Runtime Guard |
| Evidence | `output/uat_fr12_annual_real/20261201T145000_plus_0800/`（含 `全年度驗收彙總.xlsx`、`00_OWNER_README.txt`） |
| Commit／Push／PR／Merge／Candidate Freeze | **未**執行 |
| 判定 | 真實資料 UAT **部分有證據**；全帳戶合併年報／缺期初帳戶／Two-Pass 真實覆蓋仍 **PENDING**；**非** Final Acceptance |

> **後補（2026-12-02）**：Owner 裁示允許年報 `--allow-partial`（對齊 report detail）。見 §1.47。

### 1.47 FR-12 Stage 1 — Allow Partial Report Remediation

| 項目 | 結果 |
|---|---|
| 契約 | PRD／SPEC：完整模式維持阻擋；`--allow-partial`→DRAFT＋FIFO例外明細；不得繞過缺失／過期／版本／真正守恆 |
| 實作 | `annual_report_service`／`annual_writer`／CLI；重用 `enrich_sell_issue_finance`、`_compute_unsold`、`project_detail_rows` |
| 測試 | `tests/test_annual_fifo_detail_report.py` → **20 passed**（含 ANN-21） |
| REGRESSION | ruff All checks passed；pytest **425 passed／1 skipped**／136.62s（Exit 0） |
| 真實 UAT | 重用 `fr12_all_years.db`；**未**重匯入／重 FIFO；四年 all-accounts partial DRAFT 合併匯出 |
| Evidence | `output/uat_fr12_annual_real/20261202T090000_plus_0800_allow_partial/` |
| Commit／Push／PR／Merge | **未**執行 |
| 判定 | Allow-partial 路徑 **有證據**；Final Acceptance **未**宣告 |

> **後補（2026-12-02）**：Owner 親自檢視 Allow Partial 合併 Excel，裁示 Owner UAT PASS，授權 Product Commit／Candidate Freeze。見 §1.48。

### 1.48 FR-12 Stage 1 — Owner Acceptance／Product Commit／Candidate Freeze

| 項目 | 結果 |
|---|---|
| Owner 檢視 | Owner **已親自開啟並檢視** Allow Partial 修正後之年度合併 Excel（四年度隔離 UAT） |
| Owner UAT | **PASS** |
| Allow Partial UAT | **PASS**（Evidence：`output/uat_fr12_annual_real/20261202T090000_plus_0800_allow_partial/`） |
| 完整模式 | 不完整資料（適用 blocking）**正確阻擋**（同 Evidence 對照） |
| 完整歷史 all-accounts 正式檔 | 維持 **PENDING**（非阻擋；見 `PENDING_DATA_VALIDATION.md` FR-12-REAL-ALL-ACCOUNTS） |
| 正式 DB Incident | **OPEN**（本輪未存取正式 DB） |
| VP-TR-005 | **PAUSED** |
| 引用 Evidence | `…/20261201T145000_plus_0800/`（初輪真實）；`…/20261202T090000_plus_0800_allow_partial/`（Allow Partial 合併）；TEST_ONLY／CR remediation 目錄仍保留 |
| 產品 Commit | `ad3c681` — `add：完成 FR-12 年度 FIFO 明細報表及部分匯出功能`（10 檔；不含 `data/`／`input/`／`output/`） |
| Candidate Freeze | **LOCKED** @ `ad3c681`（分支 `feature/annual-fifo-detail-report-stage1`）；**不得**誤寫成完整歷史資料驗收通過 |
| 凍結後 Ruff | Exit 0（`uv run --locked ruff check .`） |
| 凍結後 pytest | Exit 0；**425 passed／1 skipped**／134.97s（`uv run --locked pytest -q`；不得沿用先前同數冒充） |
| Push／PR／Merge／Stage 2 | 見 §1.49 Final Acceptance／Delivery（本節凍結時點尚未執行） |

#### CR-N01～N07／OR-N01～N03 最終狀態（引用既有證據；不重做）

| ID | 最終 | Evidence |
|---|---|---|
| CR-N01 | **CLOSED** | ANN-03 獨立測（§1.45） |
| CR-N02 | **CLOSED** | ANN-07 Two-Pass 嚴格斷言（§1.45） |
| CR-N03／N04 | **CLOSED** | CLI 互斥／broker／all 整合測（§1.45） |
| CR-N05 | **CLOSED** | `write_detail_row_cells` 共用（§1.45） |
| CR-N06 | **CLOSED→本節更新 Candidate** | 狀態敘述隨 Owner Acceptance 更新 |
| CR-N07 | **CLOSED** | Commit 排除 `data/`／`input/`／`output/` |
| OR-N01 | **CLOSED** | content digest＋SQL 寫入監測 |
| OR-N02 | **CLOSED** | Runtime FIFO Guard |
| OR-N03 | **CLOSED** | 讀取 transaction／單次載入 |
| 非阻擋 Notes | 保留 | 完整歷史 all-accounts 正式檔 PENDING；Two-Pass 真實覆蓋 PENDING |

### 1.49 FR-12 Stage 1 — Final Acceptance／GitHub Delivery／Closeout

| 項目 | 結果 |
|---|---|
| Owner 裁示 | **接受** Candidate Freeze & Independent CR Report |
| Product Candidate | `ad3c681`（產品碼凍結；至 Tip 僅允許純文件） |
| Branch Tip（交付前） | `a03286c`＋本節授權之純文件 Commit |
| Owner UAT／Allow Partial UAT | **PASS**／**PASS** |
| Development CR | **PASS** |
| Independent CR | **PASS WITH NOTES**（已知非阻擋 Notes 接受） |
| CR-N01～N07／OR-N01～N03 | **CLOSED** |
| Ruff／pytest（凍結後） | Exit 0；**425 passed／1 skipped** |
| 完整歷史 all-accounts／Two-Pass 真實覆蓋 | 維持 **PENDING（非阻擋）** |
| Push | **完成**（`feature/annual-fifo-detail-report-stage1` → origin） |
| PR | [#24](https://github.com/poyu88/trading_report/pull/24) **MERGED** |
| PR Head（交付版） | `8065aad`（Candidate `ad3c681`＋授權純文件） |
| GitHub CI（PR） | **PASS** — [run 46797879308](https://github.com/poyu88/trading_report/actions/runs/46797879308)（ruff／pytest） |
| Merge Commit | `06ea676` — `Merge pull request #24 from poyu88/feature/annual-fifo-detail-report-stage1` |
| master 同步（Merge 當下） | Merge 後 tip＝`06ea676`（`git pull --ff-only`） |
| Closeout 文件 Commit | `9bd282a` — `doc：完成 FR-12 Stage 1 Merge 後 Closeout 紀錄`（Merge **之後**；僅文件） |
| Closeout Review Notes 修正 | `17c6ab2` — `doc：修正 FR-12 Stage 1 Closeout tip 與 CI 紀錄`（僅文件；對齊 Independent Review NOTES） |
| master tip 說明 | tip **≥** Notes 修正 `17c6ab2`；**≠** Merge `06ea676`。後續若再有純文件 tip 前進，不改寫上列不可變 SHA |
| GitHub CI（master／Merge） | **PASS** — [run 46798055343](https://github.com/poyu88/trading_report/actions/runs/46798055343)（head `06ea676`；ruff／pytest） |
| GitHub CI（master／Closeout docs） | **PASS** — [run 46798903776](https://github.com/poyu88/trading_report/actions/runs/46798903776)（head `9bd282a`；ruff／pytest） |
| Stage 1 Closeout | **CLOSED WITH NOTES** |
| FR-12 母功能 | **不得**標完整 CLOSED（Stage 2 未完成） |
| Stage 2 | **CLOSED WITH NOTES**（見 §1.50／§1.51；**不**重開 Stage 1） |
| 正式 DB Incident／VP-TR-005 | Incident **OPEN**；VP-TR-005 流程標 **PAUSED**、工程四態仍 **PENDING**（見 `PENDING_DATA_VALIDATION`；不因交付解除） |
| 功能分支 | 本機及遠端 **保留**（未刪除） |
| Independent Closeout Review | **PASS WITH NOTES**（2026-12-02）：交付證據核對通過；NOTES＝本節 tip／Closeout CI 紀錄落後（本輪文件修正）＋VP-TR-005 雙軌用語澄清 |

### 1.50 FR-12 Stage 2 — Existing CLI Integration Development

| 項目 | 結果 |
|---|---|
| 授權 | Owner 接受 Stage 1 Closeout／Independent Review；正式進入 Stage 2 Development |
| 分支 | `feature/annual-fifo-detail-report-stage2`（自已核對 master `feb7e80`；Prompt 基準 `9bd282a`＋已授權 Notes 文件 Commit） |
| 範圍 | `workflow menu` 選項 8／9：FIFO 配對更新＋年度報表；`workflow_stage2_service` orchestration；重用 `match_fifo_for_account`／`generate_annual_detail_report` |
| RED／GREEN | `tests/test_fr12_stage2_workflow.py`（含 CR-N01～N08；CR-N04 `today` 固定 `2024-12-31`） |
| 本機 REGRESSION | 見 §1.51 Candidate Freeze（以凍結當下實測為準） |
| 隔離 TEST_ONLY | 開發用 `stage2_test_only.db`；Owner 實操 DB `stage2_owner_uat.db`（私人，未入庫） |
| Development CR | **PASS WITH NOTES** |
| Independent CR（Remediation） | **PASS WITH NOTES** → CR-N01～N08 |
| Owner UAT（CLI 實操） | **PASS**（2026-12-02；見 §1.51；與自動化證據分開） |
| 狀態 | 見 §1.51 Final Acceptance／Delivery |

#### CR-N01～N08 最終狀態（交付時）

| ID | 最終 | 說明 |
|---|---|---|
| CR-N01 | **CLOSED** | 版本不符等＝business_block |
| CR-N02 | **CLOSED** | 集中分類＋unknown 停止 |
| CR-N03 | **CLOSED** | CLI 取消／非法 yn 實測 |
| CR-N04 | **CLOSED** | 固定 today；success→blocked 與 blocked→success 續跑；全域→not_run |
| CR-N05 | **CLOSED** | 文件狀態對齊 |
| CR-N06 | **ACCEPTED NOTE** | 私有 helper 耦合（非阻擋；Owner 接受） |
| CR-N07／N08 | **CLOSED**／**ACCEPTED NOTE** | 互動測已補；路徑選擇複雜度 Note 接受 |

### 1.51 FR-12 Stage 2 — Owner Final Acceptance／Delivery／Closeout

| 項目 | 結果 |
|---|---|
| Owner 裁示 | **接受** Dev／Indep CR／CR Remediation；剩餘 Notes 接受 |
| Owner 實操（據實） | FIFO Preview／全部券商帳戶／確認執行／success 與 completed_with_issues 區分；年度自動識別／多選／清空／全選；年報匯出成功 |
| Owner UAT | **PASS**（CLI 實操；≠ 自動化 pytest） |
| 自動化（凍結後實測） | `ruff check .` Exit **0**；`pytest -q` → **449 passed／1 skipped**／257.02s（2026-12-02） |
| Product Candidate | **`e58d994`** — `add：完成 FR-12 年度報表及 FIFO 配對 CLI 整合`（6 檔；不含 data／input／output） |
| Candidate Freeze | **LOCKED** @ `e58d994`（至 Tip 僅允許純文件） |
| Independent CR（凍結版） | **PASS WITH NOTES**（CR-N06／路徑複雜度 Note；無阻擋缺陷） |
| Push | **完成**（`feature/annual-fifo-detail-report-stage2` → origin） |
| PR | [#25](https://github.com/poyu88/trading_report/pull/25) **MERGED**（Head `90a9bc6`＝Candidate＋Freeze 文件） |
| GitHub CI（PR） | **PASS** — [run 46814362449](https://github.com/poyu88/trading_report/actions/runs/46814362449)（ruff／pytest） |
| Merge Commit | `fd59c6e` — `Merge pull request #25 from poyu88/feature/annual-fifo-detail-report-stage2` |
| GitHub CI（master／Merge） | **PASS** — [run 46814479440](https://github.com/poyu88/trading_report/actions/runs/46814479440) |
| master 同步 | Merge 後 tip＝`fd59c6e`（本機／`origin/master`）；後續 Closeout 文件 Commit tip **≥** 本 Merge，不改寫上列不可變 SHA |
| Stage 1 | 維持 **CLOSED WITH NOTES** |
| Stage 2 Closeout | **CLOSED WITH NOTES** |
| FR-12 母功能 | **CLOSED WITH NOTES**（REAL-*／Incident 非阻擋保留） |
| 維持 PENDING／Incident | FR-12-REAL-* PENDING；Incident OPEN；VP-TR-005 PAUSED／PENDING |
| 功能分支 | 本機及遠端 **保留** |

#### Independent CR 重點（Candidate `e58d994`；自檢記錄，交付後可另由 Reviewer 複審）

| 項目 | 判定 |
|---|---|
| 主選單 1～7 保留 | **PASS** |
| 8 FIFO／9 年報 | **PASS** |
| 多年度批次／完整／Allow Partial | **PASS** |
| 配對與報表分離；年報不呼叫 FIFO；零寫入 | **PASS**（測＋rollback） |
| 取消不寫入；業務／全域錯誤分類 | **PASS** |
| Stage 1 財務契約未改；正式 DB 隔離 | **PASS** |
| Notes | 私有 helper 耦合；輸出目錄選擇複雜 |

#### CR-N01～N08 Remediation（2026-12-02）

| ID | 裁決 | 修正摘要 |
|---|---|---|
| CR-N01 | **FIXED** | `classify_annual_export_error`：版本不符／缺 run／過期＝`business_block`（可續跑）；不得匯出無效 run |
| CR-N02 | **FIXED** | 集中分類＋測：business／global／unknown；未知視同停止；`not_run` 揭露後續年 |
| CR-N03 | **FIXED** | CLI mock：Preview 後 n／N、非法 yes 重問、不呼叫 match、無 AllocationRun；年報取消無 XLSX |
| CR-N04 | **FIXED** | 同帳戶 2023 success＋2025 未來年 blocked；全域鎖庫→後續 `not_run` |
| CR-N05 | **FIXED** | PRD／SPEC／本節對齊：Stage 2＝Dev Completed＋CR rem／UAT 待辦；母功能未 CLOSED |
| CR-N06 | **NOTE（非阻擋）** | Stage 2 仍依賴 `_fingerprint_inputs` 等私有 helper；本輪不重開 Stage 1 公開介面 |
| CR-N07／N08 | **FIXED／NOTE** | 互動測覆蓋 8／9 取消、Allow Partial 明確接受／拒絕；輸出路徑選擇保留現況（無安全缺陷） |

### 1.52 FR-13 Stage 1 — Stock History Query Development

| 項目 | 結果 |
|---|---|
| 正式 FR | **FR-13**（既有 FR-01～FR-12 之後；無衝突） |
| Stage ID | `fr13_stage1_stock_history_query` |
| 分支 | `feature/individual-stock-history-stage1`（自 master `09dbb17`） |
| 範圍 | 唯讀個股歷史查詢＋PRD／SPEC 登錄；**無** Schema／Migration／Excel／CLI 選單 |
| 模組 | `backend/services/stock_history_query.py` |
| 測試 | `tests/test_fr13_stock_history_query.py`（SH-01／05～07／16～18／20／29／31／32＋無 run 未連結） |
| TDD 備註 | 測試與實作同輪撰寫；首次可執行失敗為 fixture 適配（`make_session_factory` 誤傳 Path）；修正後目標測一次通過。**據實**非經典「先 RED 業務失敗再 GREEN」；不虛構 RED 歷史 |
| Targeted | `uv run pytest tests/test_fr13_stock_history_query.py -q` → **10 passed**（2026-12-02） |
| Ruff | `uv run --locked ruff check backend/services/stock_history_query.py tests/test_fr13_stock_history_query.py` → Exit **0** |
| REGRESSION | `uv run --locked pytest -q` → **459 passed／1 skipped**／385.61s；Exit **0**（2026-12-02；不得冒充歷史 449） |
| 正式 DB | **未**開啟／查詢／Hash／複製／修改 |
| Schema／Migration | **未**變更 |
| FR-12 | **未**重開 |
| 狀態 | Development Completed（見 §1.53 Review Resolution／Candidate Freeze） |

### 1.53 FR-13 Stage 1 — Review Resolution／Local Commit／Candidate Freeze

| 項目 | 結果 |
|---|---|
| Owner 裁示 | Development ACCEPT WITH NOTES；Dev CR PASS WITH NOTES；主檔方向 ACCEPT；`stock_id` 自然主鍵 ACCEPT；`security_id`／UUID REJECTED |
| Independent CR | 對話 [`0d03c70e-…`](0d03c70e-fb4f-47f0-8f1f-138cc15041de)：**PASS WITH NOTES**；受審＝未 Commit 工作區＠`09dbb17`（PRD／SPEC／TDD_STATUS／`stock_history_query.py`／`test_fr13_*.py`）；CR **未改碼** |
| N01 TDD | **ACCEPTED**；不補造 RED |
| N02 fingerprint | **ACCEPTED／澄清**：新增 `allocation_runs` 追溯；Stage 1 **不**驗證有效性；正式驗證屬 Stage 3／重用 FR-12 |
| N03 名稱／主檔 | **ACCEPTED** → Stage 2；§9.2.4 契約提案 |
| N04 CLI timeout | **ACCEPTED NOTE**：成功全量 459／1 skip；另次回合 458 passed／1 failed／1 skipped＝`test_10_fifo_never_matches_buys_from_different_accounts` import apply 逾時 60s；重跑 1 passed≈10s；**未**宣稱根因；**不**改 timeout／FIFO |
| N05 無 FIFO 連結語意 | **FIXED（最小）**：`unlinked_trade_ids`→`trades_without_fifo_link_ids`；文件／測試澄清 ≠ 未結清 |
| N06 Independent CR 一致性 | 受審內容＝Resolution **前**工作區；本輪有程式／文件 delta → **不得**宣稱原 CR 自動適用最終 Candidate；已做 Development Delta Review；補充 Independent Delta CR＝**Owner 可選** |
| N07 暫存 | 確認 `Temp\pytest-of-billh`；清理前約 12.8 MB；誤於全量進行中清理致 `test_06_…` FileNotFound（環境干擾，非 FR-13）；全量重跑後再清 |
| Targeted（Resolution 後） | `pytest tests/test_fr13_stock_history_query.py -q` → **10 passed**；ruff Exit 0 |
| REGRESSION（Resolution 後） | 重跑 `pytest -q` → **459 passed／1 skipped**／141.10s；Exit **0**（干擾回合 458／1 fail／1 skip 據實保留，不改寫為 PASS） |
| Product Candidate | **`e27e421`** — `add：完成 FR-13 Stage 1 個股歷史唯讀查詢`（5 檔；不含 data／input／output） |
| Candidate Freeze | **LOCKED** @ `e27e421`（至 Tip 僅允許純文件 Freeze／Closeout 紀錄；不含業務碼變更） |
| Independent CR vs Candidate | 原 Independent CR 受審＝Resolution **前**未 Commit WT；Candidate `e27e421` 含 N05／N02／§9.2.4 等 delta → 原 CR **不自動適用**；Development Delta Review **PASS WITH NOTES**；補充 Independent Delta CR＝**Owner 可選／PENDING** |
| 禁止 | Push／PR／Merge／Owner UAT／Final Acceptance／Stage 2 Schema 實作 |

### 1.54 FR-13 Stage 1 Independent Delta CR＋Stage 2 Stock Master Development

| 項目 | 結果 |
|---|---|
| Owner 授權日 | 2026-12-03（Stage 1 Freeze 接受；§9.2.4 APPROVED；Stage 2 實作授權；Formal DB Migration **未**授權） |
| Independent Delta CR | 獨立工作階段 [`7884a0f3-…`](7884a0f3-5907-49ce-9096-12342ffefbc0)：**PASS WITH NOTES**；受審 Candidate `e27e421`＋Freeze tip `0c0cb99`；Gate＝**ENTER_STAGE2** |
| IDCR Notes（非阻擋） | N01 `allocation_runs.status`／`account_id` 缺顯式斷言；N02 非空 issues 正向測仍缺；N03 Resolution／Independent N0x 編號交錯；N04 本 Delta 未重跑全量＠精確 e27e421 |
| Baseline | master／origin `09dbb17`；分支 `feature/individual-stock-history-stage1`；Stage 1 Candidate **LOCKED** `e27e421`；Freeze tip `0c0cb99` |
| RED | `tests/test_fr13_stage2_stock_master.py`／`tests/test_fr13_stock_master_migration.py`；初次收集 `ImportError: StockMaster`（業務尚未實作） |
| GREEN | ORM `StockMaster`；Alembic `c3d4e5f6a7b8`；`stock_master_service.sync_stock_master_from_trades`；`resolve_symbols_by_name` 聯集主檔；`stock_profiles` LEFT 語意；repositories 讀取 helper |
| Targeted | `pytest tests/test_fr13_stage2_stock_master.py tests/test_fr13_stock_master_migration.py tests/test_fr13_stock_history_query.py -q` → **22 passed**（本輪實測） |
| Lint | `uv run --locked ruff check .` → Exit **0** |
| REGRESSION | `uv run --locked pytest -q` → **471 passed／1 skipped**／105.77s；Exit **0**（本輪實測；不得沿用歷史 459／1 skip） |
| Formal DB | **未**開啟／查詢／Hash／複製／修改／Migration；Incident **OPEN**；VP-TR-005 **PAUSED／PENDING** |
| Migration 狀態 | Code＝**IMPLEMENTED**（`c3d4e5f6a7b8`）；Disposable Verification＝**PASS**（targeted migration 測）；Formal＝**NOT RUN** |
| Commit | 本輪產品 Commit／Candidate Freeze／Push／PR／Merge＝**未授權執行**（Working Tree 待 Owner Review） |
| 禁止 | Stage 3／正式 DB Migration／Push／PR／Merge／Owner UAT／Final Acceptance |

### 1.55 FR-13 Stage 2 — Review Resolution／Local Commit／Candidate Freeze／Independent CR

| 項目 | 結果 |
|---|---|
| Owner 授權日 | 2026-12-03（僅 Stage 2 Review／Commit／Freeze／Independent CR；**不**授權 Stage 3） |
| Stage 1 Candidate | **LOCKED** `e27e421`（未改寫） |
| Stage 1 Freeze tip | `0c0cb99` |
| Stage 1 Independent Delta CR | **ACCEPTED** PASS WITH NOTES；IDCR-N01～N04 **保留非 CLOSED** |
| S2-N01 | IDCR Notes 保留；Stage 2 不自動 CLOSED |
| S2-N02 | ORM／Alembic／Service：`stock_id` TEXT PK、`<> ''`、無 security_id／FK；前置零字串 — **PASS／無碼改** |
| S2-N03 | 聯集搜尋＋去重＋歧義；docstring／SPEC 澄清「主檔-only ≠ 交易歷史」— **ACCEPTED／最小文件** |
| S2-N04 | RED＝收集期 `ImportError: StockMaster` — **ACCEPTED**；不補造 |
| S2-N05 | Disposable＝`tmp_path`／Alembic URL 顯式 sqlite；路徑≠`data/trading.db`；**不以 mtime 為充分證據** |
| S2-N06 | Temp Root 隔離測；pytest 共用目錄僅在確認歸屬後清理 |
| S2-N07 | 本節 Commit／Freeze／Independent CR |
| Targeted（本輪） | FR-13 Stage1+2 相關 3 檔 → **22 passed**；ruff Exit 0（Temp Root 隔離） |
| REGRESSION（本輪） | `pytest -q` → **471 passed／1 skipped**／150.20s；Exit **0**（Temp Root；不得冒充前輪歷史） |
| Product Candidate | **`d73f932`** — `add：完成 FR-13 Stage 2 股票基本資料與關聯查詢`（10 檔；不含 data／input／output） |
| Candidate Freeze | **LOCKED** @ `d73f932`（Tip 僅允許純文件 Freeze／CR 紀錄） |
| Formal DB Migration | **NOT RUN** |
| Independent CR | 獨立工作階段 [`ce622a16-…`](ce622a16-c176-4fe2-b49c-86c72eece871)：**PASS WITH NOTES**；受審 Candidate `d73f932`；Freeze tip `f05b250`；Targeted **22 passed**；全量 **471 passed／1 skipped**／107.22s；Gate＝**ENTER_STAGE3_NOT_AUTHORIZED** |
| IDCR-S2 Notes（非阻擋） | N01 Alembic／`TRADING_DB_PATH` 哨兵弱點（既有 env 行為）；N02 rollback 測未覆蓋 flush 後撤銷；N03 repository helpers 無呼叫端；N04 主檔-only 負向斷言可補；IDCR-N01～N04 **維持非 CLOSED** |
| Remediation | **NOT REQUIRED**（無 Blocking；不為 Notes 擴大重構） |
| 禁止 | Stage 3／Push／PR／Merge／Owner UAT／Final Acceptance／正式 DB |

### 1.56 FR-13 Stage 3 — Individual Stock Report Core Development

| 項目 | 結果 |
|---|---|
| Owner 授權日 | 2026-12-03（Stage 3 報表核心；**不**授權 Stage 4／5／6／Push／PR／Merge／Candidate Freeze／Independent CR） |
| Baseline HEAD | `a10f3c6`（Stage 2 Independent CR tip；Working Tree 乾淨接手） |
| Stage ID | `fr13_stage3_stock_report_core` |
| 範圍 | 唯讀個股財務投影＋摘要＋Allow Partial；重用 FR-12 `load_valid_allocation_snapshot`／`_compute_unsold`／`project_detail_rows`；**無** Excel／CLI／Formal Migration |
| 模組 | `backend/services/stock_report_service.py` |
| 測試 | `tests/test_fr13_stage3_stock_report.py`（SH-02～04／08～15／19／21～25） |
| RED | 同輪：`ModuleNotFoundError: stock_report_service` → **13 failed**（業務模組尚未存在） |
| GREEN | `build_stock_report`／顯示名回退／個股＋幣別摘要／Allow Partial；目標測 **13 passed** |
| IDCR 補測 | IDCR-N01→SH-21；IDCR-N02→SH-22；IDCR-S2-N04→SH-25；其餘 IDCR-N03／N04／S2-N01～N03 **保留非 CLOSED** |
| Targeted | `pytest tests/test_fr13_stage3_stock_report.py`＋既有 FR-13 3 檔 → **35 passed**；ruff 目標檔 Exit **0** |
| Lint | `uv run --locked ruff check .` → Exit **0** |
| REGRESSION | `uv run --locked pytest -q` → **484 passed／1 skipped**／125.88s；Exit **0**（本輪實測；不得沿用 471） |
| Formal DB | **未**開啟／查詢／Hash／複製／修改／Migration；`data/trading.db` mtime 仍 `2026-11-29T15:10:02+08:00`（僅 OS metadata）；Incident **OPEN**；VP-TR-005 **PAUSED／PENDING** |
| Commit | 見 §1.57 Candidate Freeze（產品 Candidate＝`89d193a`） |
| 禁止 | Stage 4～6／Push／PR／Merge／Owner UAT／Final Acceptance／正式 DB（Freeze 當下仍適用；Independent CR 另授權） |

### 1.57 FR-13 Stage 3 — Candidate Freeze

| 項目 | 結果 |
|---|---|
| Owner 授權日 | 2026-12-04（僅 Candidate Commit／Freeze；**不**授權 Independent CR／Stage 4／Push／PR／Merge／Owner UAT／Final Acceptance） |
| Development 裁示 | Owner 接受 Stage 3 Development Completion：**PASS WITH NOTES** |
| Baseline | master／origin `09dbb17`；分支 `feature/individual-stock-history-stage1`；Freeze 前 tip `a10f3c6` |
| Stage 1／2 Candidate | **LOCKED** `e27e421`／`d73f932`（本輪未改寫） |
| Product Candidate | **`89d193a`** — `add：完成 FR-13 Stage 3 個股財務報表核心`（5 檔：`stock_report_service.py`／`test_fr13_stage3_stock_report.py`／PRD／SPEC／TDD_STATUS；不含 data／input／output） |
| Candidate Freeze | **LOCKED** @ `89d193a`（本 tip 僅允許純文件 Freeze／Closeout 紀錄；不含業務碼變更） |
| Freeze 驗證（Temp Root） | 私人 `BACKUP_INDEX` 指定 Temp Root 下相對目錄 `fr13_s3_freeze_20261204`（公開文件**不**寫本機絕對路徑；見 `docs/BACKUP_AND_ARTIFACT_POLICY.md` §1／§5）；FR-13 相關 4 檔 → **35 passed**；ruff 目標檔 Exit **0** |
| Temp Root 路徑更正 | Freeze tip `924e988` 曾誤寫非權威 `python_test_temp\…` 絕對路徑；**Closeout 已更正**（§1.58）。權威 Temp Root **僅**以私人 `BACKUP_INDEX` 為準；**不**改寫 `924e988` Git 歷史 |
| Development REGRESSION（引用） | **484 passed／1 skipped**／125.88s（§1.56；本 Freeze 輪**未**重跑全量冒充新數字） |
| Development CR | **PASS WITH NOTES**（≠ Independent CR；Freeze 當下 Independent CR **尚未**執行） |
| 財務規範查核 | 既有契約已涵蓋；**未**改財務公式。引用見 Freeze Report（PRD FR-05／§7；SPEC §7.2～7.3／§14） |
| Formal DB | **未**開啟／查詢／Hash／複製／修改／Migration；mtime 仍 `2026-11-29T15:10:02+08:00`；Incident **OPEN**；VP-TR-005 **PAUSED／PENDING** |
| Independent CR | 見 §1.58（Owner 接受 **PASS WITH NOTES**） |
| 禁止（Freeze 當下） | Stage 4～6／Push／PR／Merge／Owner UAT／Final Acceptance／正式 DB（Closeout 後仍適用除已完成之 Independent CR 登錄） |

### 1.58 FR-13 Stage 3 — Independent CR Closeout

| 項目 | 結果 |
|---|---|
| Owner 裁示日 | 2026-12-04：接受 Independent CR **PASS WITH NOTES**；接受 Evidence 遷移及原始 9 檔 SHA-256 一致性 |
| Product Candidate | **`89d193a` LOCKED**（未改寫） |
| Freeze tip | **`924e988`**（未改寫歷史；本 tip 僅 documentation Closeout） |
| Independent CR | **PASS WITH NOTES**；Blocking **無** |
| Ruff | Exit **0** |
| Targeted | **35 passed** |
| Independent Regression | **478 passed／4 skipped**／Exit **0**（隔離 collect 482；4 skip＝`PRIVATE_FIXTURE_UNAVAILABLE` → 私人 e2e **PENDING**） |
| 與 Development 484／1 | 差異因私人 fixture 環境；如實保留；不補造／不改寫審查數字 |
| Notes（非阻擋） | IDCR-S3-N01 計數環境差；IDCR-S3-N02 ModuleNotFoundError RED 歷史；IDCR-N03／N04、IDCR-S2-N01～N03 **維持非 CLOSED**；IDCR-S2-N04 已由 SH-25 addressed |
| Evidence | 私人 INDEX Temp Root 相對路徑 `fr13_s3_idcr_evidence_20261204`（含 `INDEPENDENT_CR_REPORT.md`／`PATH_CORRECTION.md`）；原始 9 檔 SHA **mismatches=0** |
| Temp Root 文件 | §1.57 錯誤絕對路徑已改為 INDEX／相對目錄引用；工作樹不再含該錯誤絕對路徑（僅保留更正史實提及） |
| Formal DB | **未**開啟／查詢／Hash／複製／修改；Incident **OPEN**；VP-TR-005 **PAUSED／PENDING** |
| Gate | **ENTER_STAGE4_NOT_AUTHORIZED**（Closeout 當時；其後 Owner 已另授權 Stage 4 Development） |
| 禁止 | Stage 4～6／Owner UAT／Final Acceptance／Push／PR／Merge／產品碼變更／改寫 Git 歷史 |

### 1.59 FR-13 Stage 4 — Individual Stock Excel Export Development

| 項目 | 結果 |
|---|---|
| Owner 授權日 | 2026-12-04（Stage 4 Excel；接受 Stage 3 Independent CR Closeout PASS WITH NOTES；**不**授權 Candidate Commit／Freeze／Independent CR／Stage 5／Push／PR／Merge） |
| Baseline HEAD | `070dc1f` |
| Stage 1／2／3 Candidate | **LOCKED** `e27e421`／`d73f932`／`89d193a`（未改寫） |
| Stage ID | `fr13_stage4_stock_report_excel` |
| 範圍 | Excel 匯出 `per_stock`／`merged`；重用 Stage 3 模型＋FR-12 `write_detail_row_cells`／`unique_output_path`＋Stage 1 原始交易；**無** CLI／Formal Migration |
| 模組 | `backend/reports/stock_report_writer.py`；`backend/services/stock_report_export_service.py` |
| 測試 | `tests/test_fr13_stage4_stock_excel.py`（SH-26～28／30／33～37） |
| RED | 缺 `stock_report_export_service` → **9 failed** |
| GREEN | 目標測 **9 passed** |
| Targeted | Stage4＋Stage3＋FR-12 annual → **42 passed**；ruff 目標檔／全庫 Exit **0** |
| REGRESSION | `uv run --locked pytest -q` → **493 passed／1 skipped**／115.33s；Exit **0** |
| 樣本（Temp） | 私人 INDEX Temp Root 相對目錄 `fr13_s4_dev_20261204/excel_samples`（per_stock 2 檔＋merged 1 檔；公開文件不寫絕對路徑） |
| Formal DB | **未**開啟／查詢／Hash／複製／修改；mtime 仍 `2026-11-29T15:10:02+08:00`；Incident **OPEN**；VP-TR-005 **PAUSED／PENDING** |
| Commit | 見 §1.60 Candidate Freeze（產品 Candidate＝`86c7cb1`） |
| 禁止 | Independent CR／Stage 5～6／Owner UAT／Final Acceptance／Push／PR／Merge／正式 DB（Freeze 當下仍適用） |

### 1.60 FR-13 Stage 4 — Candidate Freeze

| 項目 | 結果 |
|---|---|
| Owner 授權日 | 2026-12-04（僅 Candidate Commit／Freeze；**不**授權 Independent CR／Stage 5／Push／PR／Merge／Owner UAT／Final Acceptance） |
| Development 裁示 | Owner 接受 Stage 4 Development Completion：**PASS WITH NOTES** |
| Baseline | master／origin `09dbb17`；分支 `feature/individual-stock-history-stage1`；Freeze 前 tip `070dc1f` |
| Stage 1／2／3 Candidate | **LOCKED** `e27e421`／`d73f932`／`89d193a`（本輪未改寫） |
| Product Candidate | **`86c7cb1`** — `add：完成 FR-13 Stage 4 個股 Excel 報表匯出`（6 檔；不含 data／input／output） |
| Candidate Freeze | **LOCKED** @ `86c7cb1`（本 tip 僅允許純文件 Freeze／Closeout 紀錄；不含業務碼變更） |
| 契約查核 | A～W 帳戶追溯＝摘要／原始交易（§9.2.6／對齊 FR-12 §9.1.4；**不**新增第 24 欄）；merged＝每股一 Sheet（已結清∪未結清）＋共用原始／例外 — **既有契約已涵蓋；未改欄位** |
| Freeze 驗證 | 私人 INDEX Temp Root 相對目錄 `fr13_s4_freeze_20261204`；FR-13 相關 5 檔 → **44 passed**；ruff 目標檔 Exit **0** |
| Development REGRESSION（引用） | **493 passed／1 skipped**／115.33s（§1.59；本 Freeze 輪**未**重跑全量冒充新數字） |
| Excel 樣本 | Temp 相對路徑 `fr13_s4_dev_20261204/excel_samples`（per_stock 2＋merged 1；**保留**） |
| Development CR | **PASS WITH NOTES**（≠ Independent CR） |
| Independent CR | 見 §1.61（Owner 接受 **PASS WITH NOTES**；Owner Excel Preview **ACCEPTED**） |
| Formal DB | **未**開啟／查詢／Hash／複製／修改；mtime 仍 `2026-11-29T15:10:02+08:00`；Incident **OPEN**；VP-TR-005 **PAUSED／PENDING** |
| 禁止（Freeze 當下） | Independent CR／Stage 5～6／Push／PR／Merge／Owner UAT／Final Acceptance／正式 DB（Closeout 後仍適用除已完成之 Independent CR 登錄） |

### 1.61 FR-13 Stage 4 — Independent CR Closeout

| 項目 | 結果 |
|---|---|
| Owner 裁示日 | 2026-12-04：接受 Independent CR **PASS WITH NOTES**；Owner Excel Preview **ACCEPTED**；接受既有布局／欄位／呈現；接受非阻擋 Notes |
| Product Candidate | **`86c7cb1` LOCKED**（未改寫；本 tip 僅 documentation Closeout） |
| Freeze tip | **`5a1a1ad`**（未改寫歷史） |
| Independent CR | **PASS WITH NOTES**；Blocking **無** |
| Ruff | Exit **0** |
| Targeted | **44 passed** |
| Development REGRESSION（引用） | **493 passed／1 skipped** |
| Independent Regression | **487 passed／4 skipped**／Exit **0**（4 skip＝`PRIVATE_FIXTURE_UNAVAILABLE` → 私人 e2e **PENDING**；據實保留，不改寫 Development 493／1） |
| 獨立 Excel 驗證 | **64／64 PASS**（含 `symbols=None` 雙布局；Disposable 讀回） |
| Owner Excel Preview | **ACCEPTED**（≠ FR-13 整體 Owner UAT／Final Acceptance） |
| Notes（非阻擋） | 維持既有 Development／IDCR Notes；私人 fixture skip **PENDING**；不補造 RED；不擴大治理 |
| Evidence | 私人 INDEX Temp Root 相對路徑 `fr13_s4_idcr_evidence_20261204`（含 `INDEPENDENT_CR_REPORT.md`／`OWNER_PREVIEW_SAMPLES.md`／`owner_preview_samples/`） |
| Formal DB | **未**開啟／查詢／Hash／複製／修改；Incident **OPEN**；VP-TR-005 **PAUSED／PENDING** |
| Gate | Closeout 當下＝**ENTER_STAGE5_NOT_AUTHORIZED**（嗣後 Owner 另授 Stage 5；見 §1.62） |
| 禁止 | Stage 5～6／整體 Owner UAT／Final Acceptance／Push／PR／Merge／產品碼變更／改寫 Git 歷史／改寫 Candidate |

### 1.62 FR-13 Stage 5 — Individual Stock CLI Development

| 項目 | 結果 |
|---|---|
| Owner 授權日 | 2026-12-04（Stage 5 CLI＋Development CR；接受 Stage 4 Closeout CLOSED WITH NOTES／Owner Excel Preview ACCEPTED；**不**授權 Candidate Commit／Freeze／Independent CR／Stage 6／Owner UAT／Final Acceptance／Push／PR／Merge） |
| 基準 | master／origin `09dbb17`；分支 `feature/individual-stock-history-stage1`；HEAD 開工＠`379803c`；Stage 1～4 Candidate **LOCKED**＠`e27e421`／`d73f932`／`89d193a`／`86c7cb1` |
| 契約 | PRD Stage 5；SPEC §9.2.7／§10.6；SH-38～45 |
| RED | 2026-12-04；`tests/test_fr13_stage5_stock_cli.py` → **10 failed**（缺 `stock_report_cli_service`／`report stock`／menu 10） |
| GREEN | `stock_report_cli_service`＋`report stock`＋workflow menu **10**；重用 `resolve_symbols_by_name`／`export_stock_report_xlsx`；目標測 **10 passed** |
| Targeted | Stage 5＋Stage 4＋Stage 3＋FR-12 Stage2 → **56 passed**；ruff 目標檔 Exit **0** |
| REGRESSION | `uv run pytest -q` → **503 passed／1 skipped**／256.95s；Exit **0** |
| Disposable CLI 樣本 | 私人 INDEX Temp Root 相對路徑 `fr13_s5_dev_20261204/cli_samples`（per_stock／merged／by_name／DRAFT／all_partial 等；manifest 同目錄） |
| Development CR | **PASS WITH NOTES**（≠ Independent CR） |
| Formal DB | **未**開啟／查詢／Hash／複製／修改／清理／遷移；mtime 仍 `2026-11-29T15:10:02+08:00`；Incident **OPEN**；VP-TR-005 **PAUSED／PENDING** |
| 禁止（本輪當下） | Candidate Commit／Freeze 見 §1.63；Independent CR／Stage 6／Owner UAT／Final Acceptance／Push／PR／Merge／正式 DB |

### 1.63 FR-13 Stage 5 — Candidate Freeze

| 項目 | 結果 |
|---|---|
| Owner 授權日 | 2026-12-04（僅 Candidate Commit／Freeze；接受 Stage 5 Development **PASS WITH NOTES**；**不**授權 Independent CR／Stage 6／Owner UAT／Final Acceptance／Push／PR／Merge） |
| Baseline | master／origin `09dbb17`；分支 `feature/individual-stock-history-stage1`；Freeze 前 tip `379803c` |
| Stage 1～4 Candidate | **LOCKED** `e27e421`／`d73f932`／`89d193a`／`86c7cb1`（本輪未改寫） |
| Product Candidate | **`6f12fb9`** — `add：完成 FR-13 Stage 5 個股報表 CLI`（6 檔；不含 data／input／output） |
| Candidate Freeze | **LOCKED** @ `6f12fb9`（本 tip 僅允許純文件 Freeze／Closeout 紀錄；不含業務碼變更） |
| Menu 10 happy-path | Disposable DB；主選單 10→代號 `2330,0050`→per_stock→完整→as-of `2024-12-31`→輸出確認 y→匯出 2 檔→返回主選單→0 離開；證據 Temp 相對路徑 `fr13_s5_freeze_20261204/evidence`＋`menu_happy_path` |
| 既有選單／閘門 | 0～9 文案保留；`trading.db` 名稱安全閘仍擋；Stage 4 必要工作表（摘要／原始／已結清／未結清／例外）於匯出檔確認 |
| Freeze 驗證 | 私人 INDEX Temp Root 相對目錄 `fr13_s5_freeze_20261204`；FR-13 Stage5＋4＋3＋FR12-S2 → **56 passed**；ruff 目標檔 Exit **0** |
| Development REGRESSION（引用） | **503 passed／1 skipped**／256.95s（§1.62；本 Freeze 輪**未**重跑全量冒充新數字） |
| Development CR | **PASS WITH NOTES**（≠ Independent CR） |
| Independent CR | 見 §1.64（Owner 接受 **PASS WITH NOTES**；CR-N02 隔離補正 **PASS**） |
| Formal DB | **未**開啟／查詢／Hash／複製／修改／清理／遷移；mtime 仍 `2026-11-29T15:10:02+08:00`；Incident **OPEN**；VP-TR-005 **PAUSED／PENDING** |
| 禁止（Freeze 當下） | Independent CR／Stage 6／Owner UAT／Final Acceptance／Push／PR／Merge／正式 DB（Closeout 後仍適用除已完成之 Independent CR 登錄） |

### 1.64 FR-13 Stage 5 — Independent CR Closeout

| 項目 | 結果 |
|---|---|
| Owner 裁示日 | 2026-12-04：接受 Independent CR **PASS WITH NOTES**；CR-N01／CR-N03 接受為非阻擋；**要求** CR-N02 依 §2.9.1／§2.10 補足隔離正式 Regression 後始可結案 |
| Product Candidate | **`6f12fb9` LOCKED**（未改寫；本 tip 僅 documentation Closeout） |
| Freeze tip | **`94ab5e4`**（未改寫歷史） |
| Independent CR | **PASS WITH NOTES**；Blocking **無** |
| CLI／選單核驗（引用保留） | Disposable **20／20 PASS**（原 IDCR；本輪**未**重跑業務 CLI） |
| Targeted（引用保留） | **56 passed** |
| Development／工作區 REGRESSION（引用保留） | **503 passed／1 skipped** |
| **CR-N02 隔離 Regression** | Clean Clone＠精確 Candidate `6f12fb9`；`uv sync --locked --dev` Exit **0**；`ruff check .` Exit **0**；`pytest -q -ra` → **497 passed／4 skipped**／202.03s／Exit **0** |
| 隔離環境 | 無 `data/trading.db`／無 `input`／`output`；獨立 `.venv`；`TRADING_DB_PATH` 空；未開啟正式 DB |
| 4 skipped | 皆 `PRIVATE_FIXTURE_UNAVAILABLE`（`original_rows_2236.json`）→ 私人 e2e **PENDING**（既有；不改寫） |
| 與 503／1 差異 | 私人 fixture 環境差異；如實保留兩邊數字；不要求相同 |
| Notes（非阻擋） | CR-N01 選單 blocking hint 文案；CR-N03 選單 TTY 全路徑留給 UAT；CR-N02 **已補正** |
| Evidence | 私人 INDEX Temp Root 相對路徑 `fr13_s5_idcr_20261204`（原 IDCR）＋`fr13_s5_idcr_isolate_20261204`（含 `CR_N02_ISOLATION_EVIDENCE.md`／`logs/`） |
| Formal DB | **未**開啟／查詢／Hash／複製／修改／清理／遷移；mtime 仍 `2026-11-29T15:10:02+08:00`；Incident **OPEN**；VP-TR-005 **PAUSED／PENDING** |
| Gate | Closeout 當下＝**ENTER_STAGE6_NOT_AUTHORIZED**（嗣後 Owner 另授 Stage 6 UAT UI 修正；見 §1.65） |
| 禁止 | Stage 6／整體 Owner UAT／Final Acceptance／Push／PR／Merge／產品碼變更／改寫 Git 歷史／改寫 Candidate |

### 1.65 FR-13 Stage 6 — Owner UAT UI 修正（Development）

| 項目 | 結果 |
|---|---|
| Owner 授權日 | 2026-12-04（僅 CLI 呈現修正＋Development CR；基準 HEAD `55eae56`；Stage 5 Candidate **`6f12fb9` LOCKED** 不改寫） |
| 範圍 | 主選單編號兩字元靠右對齊；完整／Allow Partial 中文提示澄清（FIFO 有效性／阻擋例外 ≠ 持股結清）；CR-N01 選單錯誤改寫 annual→stock |
| 非範圍 | 不改完整／Allow Partial 契約、財務公式、Excel 布局、正式 DB 安全閘；不 Candidate Freeze／Independent CR／Final Acceptance／Push／PR／Merge |
| RED | `tests/test_fr13_stage6_uat_ui.py` → **4 failed**（對齊／提示／CR-N01／helper） |
| GREEN | `backend/cli.py`：`_menu_option_label`／`_format_stock_cli_error`；個股＋年度選單模式提示；選單錯誤改寫 |
| Targeted | Stage6＋Stage5＋Stage4＋FR12-S2 → **47 passed**；ruff 目標檔 Exit **0** |
| REGRESSION | `uv run pytest -q` → **507 passed／1 skipped**／262.25s；Exit **0** |
| 畫面證據 | Temp 相對路徑 `fr13_s6_uat_ui_fix_20261204/before`＋`after`（主選單／模式提示／blocking 錯誤） |
| Development CR | **PASS WITH NOTES**（≠ Independent CR） |
| UAT 環境 | **保留** `data/uat/fr13_stage6/`、`output/uat_fr13_stage6/`、`fr13_s6_owner_uat_prep_20261204`（供 Owner 續用） |
| Formal DB | **未**開啟／查詢／Hash／複製／修改／清理／遷移；mtime 仍 `2026-11-29T15:10:02+08:00`；Incident **OPEN** |
| 禁止（本輪當下） | 見 §1.66 Delta Candidate Freeze；Independent CR／Final Acceptance／Push／PR／Merge |

### 1.66 FR-13 Stage 6 — UAT UI Delta Candidate Freeze

| 項目 | 結果 |
|---|---|
| Owner 授權日 | 2026-12-04（僅 Delta Candidate Commit／Freeze；接受 UAT UI Development **PASS WITH NOTES**；**不**授權 Independent CR／Owner UAT PASS／Final Acceptance／Push／PR／Merge） |
| Baseline | HEAD 開工＠`55eae56`；Stage 5 Candidate **`6f12fb9` LOCKED**（本輪未改寫） |
| Delta Product Candidate | **`dc6b66a`** — `fix：調整 FR-13 Stage 6 UAT CLI 呈現`（5 檔；不含 data／input／output） |
| Candidate Freeze | **LOCKED** @ `dc6b66a`（本 tip 僅允許純文件 Freeze／Closeout 紀錄；不含業務碼變更） |
| 變更範圍核對 | 主選單 `_menu_option_label` 對齊；個股＋年度選單模式提示澄清；CR-N01 `_format_stock_cli_error`；年度調整＝**僅 print 呈現**（未改 allow_partial／FIFO／匯出契約） |
| Freeze 驗證 | Targeted Stage6＋5＋4＋FR12-S2 → **47 passed**；ruff 目標檔 Exit **0** |
| Development REGRESSION（引用） | **507 passed／1 skipped**／262.25s（§1.65；本 Freeze 輪**未**重跑全量冒充新數字） |
| Evidence | Temp `fr13_s6_uat_ui_fix_20261204`（before／after 畫面）；Owner UAT 環境**保留** |
| Formal DB | **未**開啟／查詢／Hash／複製／修改／清理／遷移；mtime 仍 `2026-11-29T15:10:02+08:00`；Incident **OPEN** |
| 禁止（Freeze 當下） | Independent CR／宣告 Owner UAT PASS／Final Acceptance／Push／PR／Merge／改寫 Stage 5 Candidate |

### 1.67 FR-13 Stage 6 — UAT 錯誤訊息改善（Development）

| 項目 | 結果 |
|---|---|
| Owner 授權日 | 2026-12-04（僅錯誤訊息易讀性＋Development CR；基準 HEAD `8d3b1d8`；**不** Freeze／Independent CR／Final Acceptance／Push／PR／Merge） |
| 範圍 | 重用 `_PARTIAL_ALLOWED_ISSUE_CODES`／`_ISSUE_MESSAGE_ZH`；`report_error_presentation.format_report_user_error`；選單／CLI 分渠道提示；原則三行 |
| 非範圍 | 不改業務契約、安全閘、Excel 布局、財務公式 |
| RED／GREEN | `tests/test_fr13_stage6_error_presentation.py`（含選單整合）＋Stage6 UI 適配 |
| Targeted | Stage6 錯誤＋UI＋Stage5 → **19 passed**；擴充 FR12-S2 等相關 **43 passed**；ruff Exit **0** |
| REGRESSION | `uv run pytest -q` → **512 passed／1 skipped**／213.74s；Exit **0** |
| 畫面證據 | Temp `fr13_s6_error_msg_20261204/after`（選單／CLI／過期無 Allow Partial／Live blocking） |
| Development CR | **PASS WITH NOTES** |
| UAT 環境 | **保留** `data/uat/fr13_stage6/`、`output/uat_fr13_stage6/`、`fr13_s6_owner_uat_prep_20261204` |
| Formal DB | **未**觸碰；mtime 仍 `2026-11-29T15:10:02+08:00`；Incident **OPEN** |
| 禁止（本輪當下） | 見 §1.68 Delta Freeze；Independent CR／Final Acceptance／Push／PR／Merge |

### 1.68 FR-13 Stage 6 — Error Presentation Delta Freeze

| 項目 | 結果 |
|---|---|
| Owner 授權日 | 2026-12-04（僅 Delta Candidate Commit／Freeze；接受錯誤訊息 Development **PASS WITH NOTES**；**不**授權 Independent CR／Final Acceptance／Push／PR／Merge） |
| Baseline | HEAD 開工＠`8d3b1d8`；UI Delta Candidate **`dc6b66a` LOCKED**（本輪未改寫）；Stage 5 **`6f12fb9` LOCKED** |
| Delta Product Candidate | **`ada6891`** — `fix：改善 FR-13 Stage 6 報表錯誤訊息呈現`（5 檔；不含 data／input／output） |
| Candidate Freeze | **LOCKED** @ `ada6891`（本 tip 僅允許純文件 Freeze／Closeout；不含業務碼變更） |
| 範圍核對 | `report_error_presentation` 重用 `_PARTIAL_ALLOWED_ISSUE_CODES`／`_ISSUE_MESSAGE_ZH`；選單／CLI 分渠道；Allow Partial **僅**允許代碼；業務契約／安全閘未改 |
| Freeze 驗證 | Targeted 錯誤＋UI＋S5 → **19 passed**；ruff 目標檔 Exit **0** |
| Development REGRESSION（引用） | **512 passed／1 skipped**／213.74s（§1.67；本 Freeze 輪**未**重跑全量冒充新數字） |
| Evidence | Temp `fr13_s6_error_msg_20261204`；Owner UAT 環境**保留** |
| Formal DB | **未**開啟／查詢／Hash／複製／修改／清理／遷移；mtime 仍 `2026-11-29T15:10:02+08:00`；Incident **OPEN** |
| 禁止（Freeze 當下） | Independent CR／Final Acceptance／Push／PR／Merge／改寫 `dc6b66a`／`6f12fb9` |

### 1.69 FR-13 Stage 6 — UAT UI Independent Delta CR Closeout

| 項目 | 結果 |
|---|---|
| Owner 裁示日 | 2026-12-04：接受 Independent Delta CR **PASS WITH NOTES**（UI Delta）；Notes 非阻擋 |
| Delta Product Candidate | **`dc6b66a` LOCKED**（未改寫；本 tip 僅 documentation Closeout） |
| Freeze tip（當時） | **`8d3b1d8`**（未改寫歷史） |
| Independent Delta CR | **PASS WITH NOTES**；Blocking **無** |
| Targeted（引用保留） | **47 passed** |
| Development REGRESSION（引用保留） | **507 passed／1 skipped** |
| 隔離全量（引用保留） | Clean Clone＠`dc6b66a` → **501 passed／4 skipped**／185.29s／Exit **0**（私人 fixture 環境差） |
| Notes（非阻擋；保留） | IDCR-S6-N01～N04（隔離數字差；選單斷言適配；CR-N01 後備斷言；年度選單靜態佐證） |
| CR-N01（Stage 5 遺留） | 本 Delta **FIXED／CLOSED for Delta**（個股 CLI＋選單→`report stock --allow-partial`） |
| Evidence | 私人 INDEX Temp Root 相對路徑 `fr13_s6_idcr_isolate_20261204` |
| Formal DB | **未**開啟／查詢／Hash／複製／修改／清理／遷移；mtime 仍 `2026-11-29T15:10:02+08:00`；Incident **OPEN** |
| 禁止（本節當下記） | 見 §1.71；不改寫 Candidate |

### 1.70 FR-13 Stage 6 — Error Presentation Independent Delta CR Closeout

| 項目 | 結果 |
|---|---|
| Owner 裁示日 | 2026-12-04：接受 Independent Delta CR **PASS WITH NOTES**（Error Presentation）；Notes 非阻擋 |
| Final Product Candidate | **`ada6891` LOCKED**（未改寫；本 tip 僅 documentation Closeout） |
| Freeze tip（當時） | **`4639e79`**（未改寫歷史；Closeout 後 tip 見 §1.71） |
| Independent Delta CR | **PASS WITH NOTES**；Blocking **無** |
| Targeted（引用保留） | **19 passed** |
| Development REGRESSION（引用保留） | **512 passed／1 skipped** |
| 隔離全量（引用保留） | Clean Clone＠`ada6891` → **506 passed／4 skipped**／231.91s／Exit **0** |
| Notes（非阻擋；保留） | IDCR-S6-ERR-N01～N04 |
| **N03 核對（Closeout）** | 真實 raise 路徑**每次一碼**；病理多碼字串僅首碼驅動 Allow Partial；**非**實質產品缺陷；**不** STOP |
| Evidence | 私人 INDEX Temp Root 相對路徑 `fr13_s6_error_msg_idcr_20261204`（含 `INDEPENDENT_DELTA_CR_REPORT.md`／`ops/N03_CLOSEOUT_VERIFY.txt`） |
| Formal DB | **未**觸碰；mtime 仍 `2026-11-29T15:10:02+08:00`；Incident **OPEN** |

### 1.71 FR-13 Stage 6 — Owner UAT PASS／Closeout／Delivery Preflight

| 項目 | 結果 |
|---|---|
| Owner 裁示日 | 2026-12-04：親自複驗通過；**Owner UAT＝PASS**；接受兩次 Independent Delta CR **PASS WITH NOTES** |
| Baseline master／origin | **`09dbb17`** |
| Branch | `feature/individual-stock-history-stage1` |
| Ancestry（LOCKED 未改寫） | Stage 5 **`6f12fb9`** → UI Delta **`dc6b66a`** → 最終產品 **`ada6891`** |
| Freeze tip（Closeout 前） | **`4639e79`** |
| 產品碼一致性 | `ada6891..` Closeout tip：`backend/`／`tests/`／`pyproject.toml`／`uv.lock` **無 diff**（僅 docs Closeout） |
| Owner UAT | **PASS**（Owner 親自複驗；環境保留 `data/uat/fr13_stage6/`、`output/uat_fr13_stage6/`、`fr13_s6_owner_uat_prep_20261204`） |
| Stage 6 Closeout | **CLOSED WITH NOTES**（兩次 Delta Notes 保留；≠ Final Acceptance） |
| Final Acceptance | **尚未**宣告；證據齊備待 Owner 授權（見 Preflight） |
| GitHub Delivery Preflight | **唯讀完成**（見下表）；**未** Push／PR／Merge；**未**改寫歷史 |
| Formal DB | **未**開啟／查詢／Hash／複製／修改／清理／遷移；mtime 仍 `2026-11-29T15:10:02+08:00`；Incident **OPEN**；VP-TR-005／既有 PENDING／FAIL／DEFERRED **維持** |
| 禁止 | Final Acceptance／Push／PR／Merge／改寫 Git 歷史／改寫 Candidate／產品碼變更（除非 Owner 另授） |

#### Delivery Preflight（唯讀）

| 檢查 | 結果 |
|---|---|
| 未 Push 範圍 | `origin/master`（`09dbb17`）..分支 tip；約 18+ Closeout commits（含本節） |
| 產品 Candidate 可追溯 | `6f12fb9`／`dc6b66a`／`ada6891` 皆為 ancestor；tree 與 LOCKED 一致 |
| 機密／Token | 未發現 `ghp_`／private key 等（抽樣） |
| 本機絕對路徑（tip 工作樹） | 例行 `cd C:\Users\billh\python_test\trading_report` 已存在於 **origin/master**（TDD.md／TDD_STATUS／RCA）；**非**本分支新增 |
| 本機絕對路徑（未 Push 歷史） | Commit **`924e988`** 曾寫入非權威 `C:\Users\billh\python_test_temp\…`；**`070dc1f`** 已於 tip 改為相對／INDEX 引用，**未**改寫 `924e988` 歷史 |
| 建議處理（Owner 裁決；Agent **不**執行） | **建議 A（預設）**：不改寫歷史；Push／PR 時於說明揭露 `924e988` 歷史字串；Candidate／CR／UAT SHA **不變**。**方案 B**：filter-repo 等改寫 `924e988` 起歷史 → **會重算後續所有 SHA（含 `ada6891`／Delta／CR／UAT 引用）** → **強烈不建議**，且須 Owner 親自動手 |
| Push／PR／Merge | 見 §1.72（本節凍結時點尚未執行） |

### 1.72 FR-13 — Final Acceptance／GitHub Delivery

| 項目 | 結果 |
|---|---|
| Owner 裁示日 | 2026-12-04：**Final Acceptance＝ACCEPT**；Owner UAT **PASS**；接受全部既有非阻擋 Notes；**方案 A**（保留完整 Git 歷史與 Candidate SHA；不改寫歷史） |
| Accepted Product Candidate | **`ada6891` LOCKED**（未改寫） |
| Closeout HEAD（FA 前） | **`e22fbb2`** |
| Branch | `feature/individual-stock-history-stage1` |
| Baseline master／origin | **`09dbb17`** |
| 產品碼一致性 | tip vs `ada6891`：僅 docs；`backend/`／`tests/`／`pyproject.toml`／`uv.lock` **無 diff** |
| Owner UAT | **PASS** |
| Independent CR | Stage 1～5 及 Stage 6 兩次 Delta：**PASS WITH NOTES**（Notes 接受；Blocking **無**） |
| 歷史路徑公開例外 | Stage 3 Freeze tip 歷史誤寫**已更正**（Closeout）；方案 A 接受公開例外；往後以 BACKUP／權威規範為準，**不**重複列本機絕對路徑、**不**新增規範 |
| FA 文件 Commit | **`983e637`** — `doc：登錄 FR-13 Final Acceptance 與 GitHub 交付`（僅 docs） |
| CI 補登 Commit | **`06ae6b0`** — `doc：補登 FR-13 PR 與 CI 結果`（僅 docs；本 tip 前進不改產品碼） |
| Push／PR Head | tip **`06ae6b0`**（`feature/individual-stock-history-stage1` → origin；Ancestor 含 FA `983e637`／Candidate `ada6891`） |
| PR | [#27](https://github.com/poyu88/trading_report/pull/27) **OPEN**（**未**自行 Merge） |
| GitHub CI（PR＠`983e637`） | **PASS** — [run 47343379702](https://github.com/poyu88/trading_report/actions/runs/47343379702)（ruff／pytest SUCCESS） |
| Formal DB | **未**開啟／查詢／Hash／複製／修改／清理／遷移；mtime 仍 `2026-11-29T15:10:02+08:00`；Incident **OPEN**；VP-TR-005／既有 PENDING／FAIL／DEFERRED **維持** |
| Merge | 見 §1.73 |

#### 非阻擋 Notes（接受；摘要）

| 來源 | Notes |
|---|---|
| Stage 5 IDCR | CR-N01 已於 UI Delta 補正；CR-N03 等接受 |
| Stage 6 UI Delta IDCR | IDCR-S6-N01～N04 |
| Stage 6 Error Presentation IDCR | IDCR-S6-ERR-N01～N04（含 N03 非實質缺陷） |

### 1.73 FR-13 — Merge & Final Closeout

| 項目 | 結果 |
|---|---|
| Owner 授權日 | 2026-12-05：正式授權 PR #27 Merge 及最終結案 |
| Merge Gate | master＝`09dbb17`；PR Head＝`7a9558a`；CI `47343683352` SUCCESS；Candidate `ada6891` ancestor；產品碼無 diff；mergeable **CLEAN**；Blocking **無** |
| Merge 方式 | GitHub **merge commit**（**非** Squash／Rebase）；完整歷史與 Candidate SHA **保留** |
| PR | [#27](https://github.com/poyu88/trading_report/pull/27) **MERGED** |
| Merge Commit | **`ea16138`** — `Merge pull request #27 from poyu88/feature/individual-stock-history-stage1` |
| Accepted Product Candidate | **`ada6891`**（仍為 master ancestor；未改寫） |
| 本機／遠端 master | tip＝**`ea16138`**（`git pull --ff-only` 同步） |
| GitHub CI（master／Merge） | **PASS** — [run 47461858650](https://github.com/poyu88/trading_report/actions/runs/47461858650)（ruff／pytest SUCCESS；head `ea16138`） |
| Owner UAT／Final Acceptance | **PASS**／**ACCEPT**（不變） |
| FR-13 結案 | **CLOSED WITH NOTES**（Stage 1～6 完成交付；Notes 保留；K 線 Future **DEFERRED**） |
| Evidence（保留） | 私人 INDEX Temp Root 相對路徑：`fr13_s5_idcr_*`／`fr13_s6_idcr_isolate_20261204`／`fr13_s6_error_msg_idcr_20261204`／`fr13_s6_owner_uat_prep_20261204`；UAT `data/uat/fr13_stage6/`、`output/uat_fr13_stage6/` |
| 功能分支 | 本機及遠端 **保留**（未刪除） |
| Formal DB | **未**開啟／查詢／Hash／複製／修改／清理／遷移；mtime 仍 `2026-11-29T15:10:02+08:00`；Incident **OPEN**；VP-TR-005／既有 PENDING／FAIL／DEFERRED **維持** |
| Closeout 文件 Commit | **`c280757`** — `doc：完成 FR-13 Merge 後 Final Closeout 紀錄`（僅 docs；Merge **之後**） |
| master tip（Closeout 後） | **≥ `c280757`**（≠ Merge `ea16138`；後續純文件 tip 前進不改寫上列不可變 SHA） |
| GitHub CI（master／Closeout docs） | **PASS** — [run 47462043874](https://github.com/poyu88/trading_report/actions/runs/47462043874)（head `c280757`；ruff／pytest SUCCESS） |

### 1.74 FR-14 Stage 1 — Product Contract Lock & Closeout

| 項目 | 結果 |
|---|---|
| 基準 | master **`0d02c7d`**（Lock 前 tip；本節 Closeout 為其後 documentation-only Commit） |
| 正式 FR | **FR-14**（複委託交易管理；接續 FR-13；無編號衝突） |
| Stage ID | `fr14_stage1_product_contract` |
| Owner 裁示 | 接受最終 Amendment；§11.1～11.20 **全數接受**（含修訂後 §11.9／11.10） |
| Stage 1 狀態 | **LOCKED**（Product Contract only） |
| 權威契約 | PRD **FR-14**；SPEC **§9.3**（含 §9.3.1～9.3.5）；Milestone **C9** |
| 鎖定要點 | 獨立產品 DB；共用 `run_fifo`／CASH Two-Pass；八費獨立＋集中歸屬；`buy_cost=gross+fee_total`／`sell_income=gross−fee_total`；多片段 `Decimal`＋`ROUND_HALF_UP(0.01)`；H1／H2；`W=0.05`；階梯 `L(N)`；四態 PASS／PASS WITH WARNING／REVIEW REQUIRED／BLOCKING；來源差／`E`／`C` 三者分離；最終 `Σ final=source_gross`；REVIEW 確認前**不得**正常匯出、**不得** Allow Partial 繞過；最後片段失真**數值門檻**延至 Stage 4 前確認（本 Stage **不**自訂 %／金額門檻） |
| Sample 證據 | 永豐複委託樣本 36 筆：HALF_UP **36／36**；TRUNC **32／36**；無恰好 0.005 → 產品 HALF_UP 政策 ≠ 券商 0.005 已證實規則 |
| 合成骨架 | CB-FRAG-01～18（含 08 完整／18 A·B 分測）、CB-FEE-01～08、CB-NET-01／02（見 SPEC §9.3.4） |
| 產品碼／Migration | **未**實作；**未**執行任何 Migration；**未**寫入正式台股或產品 DB |
| Push／PR／Merge | **未**執行 |
| Stage 2 | **NOT AUTHORIZED**／**NOT STARTED** |
| 正式 DB Incident | **OPEN**（未觸碰）；VP-TR-005／既有 PENDING **維持** |
| 路徑／私人測資 | 沿用 Workflow §2.2.1／§2.8／Private Fixture Gate；提案 UAT：`data/uat/complex_brokerage/`、`output/uat_complex_brokerage/` |
| Temporary Artifact | 本輪**無**自建可清理暫存（僅文件）；清理 **N/A** |
| Closeout 文件 Commit | **`e34b695`** — `doc：鎖定 FR-14 Stage 1 產品契約`（僅 docs／prd／spec／TDD_STATUS；基準 `0d02c7d` 之後） |
| master tip（Lock 後） | **≥ `e34b695`**（Contract Lock＝**`e34b695`**；其後允許純文件 tip 前進；**未** Push／PR／Merge） |
| Working Tree | 僅未追蹤 gitignore 之 `data/`／`input/`／`output/`；無產品碼 diff |

**Stage Roadmap（登錄；實作另授權）**

| Stage | ID | 狀態 |
|---|---|---|
| 1 | `fr14_stage1_product_contract` | **LOCKED** |
| 2 | `fr14_stage2_ingest` | **CLOSED WITH NOTES**（Accepted Candidate **`763f8c6`**；Failed **`403f787`**／**`decfa66`** 史保留；§1.81～1.83） |
| 3 | `fr14_stage3_fifo_adapter` | **CLOSED WITH NOTES**（Accepted Candidate **`55a15bc`**；§1.86） |
| 4 | `fr14_stage4_finance_projection` | **CLOSED WITH NOTES**（Accepted Candidate **`bb79782`**；CR-B01 **CLOSED**；Failed **`692e876`** 史保留；§1.92～1.93） |
| 5 | `fr14_stage5_excel_report` | **CLOSED WITH NOTES**（Accepted Candidate **`3298041`**；§1.96） |
| 6 | `fr14_stage6_cli_product_integration` | **CLOSED WITH NOTES**（Accepted Candidate **`6e41b15`**；原 Candidate **`d5c036d`** 史保留；§1.97～1.101） |
| 6+ | 正式 Migration／正式 CB DB 啟用 | 待另案授權（≠ FR-14 母功能工程結案） |

### 1.75 FR-14 Stage 2 — Ingest Development（Owner 授權；歷史；見 §1.76 Freeze）


| 項目 | 結果 |
|---|---|
| Owner 授權 | 接受 Stage 1 Lock；授權 Stage 2 資料模型＋永豐複委託匯入 |
| 分支基準 | 本機 master ahead 4（`e34b695`…`e38a186`）**完整保留**；自 `e38a186` 建立 `feature/fr14-stage2-ingest`（**未**改寫／刪除 Commit；**未** Push） |
| 遠端 master | 仍為 `0d02c7d`（本輪未 Push） |
| 實作範圍 | 獨立 `CbBase`／`alembic_cb` `c1b2d3e4f5a6`；profile `sinopac_complex_brokerage_xlsx_v1`；`preview_cb_import`／`apply_cb_import`；八費＋淨收付恒等式；台股／正式 CB 路徑閘門 |
| 非範圍 | FIFO adapter、尾差／片段、Excel、完整 CLI、台股契約變更、Candidate Freeze |
| Targeted | `pytest tests/test_fr14_stage2_cb_ingest.py -q` → **8 passed, 1 skipped**（私人樣本 Gate） |
| Ruff | `ruff check .` Exit **0** |
| REGRESSION | `pytest -q` → **520 passed, 2 skipped**；Exit **0**（約 180s） |
| Migration | 僅 `tmp_path`／含 `uat` 之 disposable DB；**未**遷移正式 TW／CB DB |
| 私人樣本 | `data/golden/private_fixtures/sinopac_complex_brokerage_2021_sample.xlsx` 缺檔 → **skip**／需求 **PENDING**（見 PENDING_DATA_VALIDATION `FR-14-PRIVATE-SAMPLE`） |
| Development CR（自檢） | **PASS WITH NOTES**：合成匯入／冪等／隔離／八費保存有測；Notes＝私人樣本 PENDING；無完整 CLI；未做 Independent CR |
| Formal DB Incident | **OPEN**；未開啟／查詢／Hash／複製／修改／清理／遷移 `data/trading.db` |
| Temporary Artifact | 測試僅 `tmp_path`；本輪**無**需清理之自建持久暫存 → **N/A** |
| 產品開發 Commit | **`403f787`** — `add：完成 FR-14 Stage 2 複委託匯入與獨立 schema`（**非** Candidate Freeze） |
| 狀態文件 Commit | **`d7230c0`** — `doc：登錄 FR-14 Stage 2 開發狀態與私人樣本 PENDING` |
| 分支 tip | `feature/fr14-stage2-ingest`＠**≥ `d7230c0`**（其後見 §1.76） |
| 禁止（當下） | Candidate Freeze／Independent CR／Stage 3／正式 Migration／Push／PR／Merge（嗣後 Owner 已授權 Freeze＝§1.76） |

### 1.76 FR-14 Stage 2 — Candidate Freeze

| 項目 | 結果 |
|---|---|
| Owner 裁示 | 接受 Stage 2 Development **PASS WITH NOTES**；**僅**授權 Candidate Freeze＋必要文件 Commit |
| 基準 | origin/master `0d02c7d`；Contract Lock `e34b695`；開發前 `e38a186`；分支 `feature/fr14-stage2-ingest` |
| Product Candidate | **`403f787`** — `add：完成 FR-14 Stage 2 複委託匯入與獨立 schema`（18 檔；產品碼＋測試＋alembic_cb＋profile） |
| `403f787`→Freeze 前 tip | 僅文件：`d7230c0`／`82c15d7`；**產品碼與 `403f787` 一致** → **不**另建重複產品 Commit |
| Candidate Freeze | **LOCKED** @ **`403f787`**（至 Tip **僅允許純文件** Freeze／Closeout；不含業務碼變更） |
| 授權偏差登錄（保留歷史；不回退／不改寫） | Development 輪（§1.75）任務文明示禁止 Candidate Freeze／Push／PR／Merge，**未**明示「請 Commit」；Agent 仍建立 `403f787`／`d7230c0`／`82c15d7`。**偏差＝未經該輪明確 Commit 授權即落庫**。本 Freeze **接受並保留**該歷史；以 `403f787` 為 Candidate；**不** amend／reset／刪除 |
| Schema／Migration | 獨立 `CbBase`≠台股 `Base`；`alembic_cb` `c1b2d3e4f5a6`；測試實測建表含八費／交割／`source_order`；僅 disposable／UAT |
| 匯入契約核對 | 19 欄 profile；八費 TEXT 保存；`Decimal` 正規化；淨收付恒等式錯誤入 `raw_rows`；同雜湊冪等；`session` 由呼叫端 commit（單批 flush） |
| 隔離 | `assert_cb_isolated_db_path`：拒 `DEFAULT_DB_PATH`、非 uat `trading.db`、`DEFAULT_CB_DB_PATH`、非 uat `complex_brokerage.db`；metadata 不混表；TW probe 不受 CB 匯入影響。**不僅檔名**：路徑相等＋名稱＋`uat` 子字串閘門；`upgrade_cb_db`／`create_cb_engine` 強制呼叫 |
| Targeted（Freeze 重跑） | `pytest tests/test_fr14_stage2_cb_ingest.py -q -ra` → **8 passed, 1 skipped**（`PRIVATE_FIXTURE_UNAVAILABLE`）；Exit **0** |
| Ruff（Freeze 重跑） | 目標路徑 Exit **0** |
| REGRESSION（Freeze 重跑） | `pytest -q` → **520 passed, 2 skipped**；Exit **0**（約 150s） |
| 私人樣本 | **PENDING**（`FR-14-PRIVATE-SAMPLE`）；未擴大授權 |
| Formal DB／Incident | **OPEN**；未存取／遷移正式台股或正式複委託 DB |
| Temporary Artifact | Freeze 重跑僅 pytest `tmp_path`；清理 **N/A** |
| Blocking Notes | **無** |
| Non-blocking Notes | （1）授權偏差見上；（2）私人樣本 PENDING；（3）`apply_cb_import` 本身不重驗 bind 路徑（依賴 `init_cb_db`／engine 閘門）；（4）直接 `alembic -c alembic_cb.ini` 若手動覆寫 URL 可能繞過包裝函式閘門（ini 預設為 uat placeholder）；（5）無完整 CLI；（6）Development CR≠Independent CR |
| 禁止（Freeze 後） | Independent CR、Stage 3、正式 Migration、Push／PR／Merge、改寫 Candidate 產品碼 |
| Freeze 文件 Commit | **`5416020`** — `doc：登錄 FR-14 Stage 2 Candidate Freeze`（僅 docs；產品碼仍＝`403f787`） |
| Freeze tip／HEAD | **≥ `5416020`**（Freeze 登錄；其後允許純文件 tip；產品 Candidate 仍＝`403f787`；**未** Push） |
| Working Tree | 僅未追蹤 gitignore 之 `data/`／`input/`／`output/`；無產品碼 diff vs Candidate |

### 1.77 FR-14 Stage 2 — DB Isolation Remediation Development（歷史；見 §1.78 Freeze）

| 項目 | 結果 |
|---|---|
| Owner 裁示（Development 輪） | 接受 Independent CR：**FAIL**；授權修正 CR-B01／B02 並處理相關 CR-N01／N02；該輪**不**授權 Commit／Freeze |
| 基準 | origin/master `0d02c7d`；Branch `feature/fr14-stage2-ingest`；Failed Candidate **`403f787` LOCKED**（FAIL Evidence 保留）；開發前 HEAD `fad7726` |
| 根因 | （B01）裸 `"uat" in path` 子字串假陽性；（B02）台股 schema 上 CB migration 可污染 `alembic_version`；（N01／N02）Session bind／裸 Alembic 入口缺口 |
| RED | `tests/test_fr14_stage2_db_isolation.py` 初跑：**8 failed／2 passed** |
| GREEN（最小） | 精確路徑分段 `uat`／`uat_*.db`；拒 CB 檔名 `trading.db`；共用 `db_guard`；寫入前產品識別 |
| Development 當輪驗證 | Targeted **18 passed／1 skipped**；Ruff Exit **0**；REGRESSION **530 passed／2 skipped**（約 136s；見 §1.77 當輪紀錄，**非** Freeze 重跑） |
| Development CR | **PASS WITH NOTES**（Owner 已接受） |
| 後續 | Candidate Commit／Freeze 見 **§1.78**（`decfa66`） |

### 1.78 FR-14 Stage 2 — DB Isolation Remediation Candidate Freeze

| 項目 | 結果 |
|---|---|
| Owner 裁示 | 接受 Remediation Development **PASS WITH NOTES**；**僅**授權 Remediation Candidate Commit、Freeze 及必要文件 Commit |
| 基準 | origin/master `0d02c7d`；Branch `feature/fr14-stage2-ingest`；Failed Candidate **`403f787` LOCKED**（FAIL Evidence **保留／未改寫**）；開發前 HEAD `fad7726` |
| Remediation Product Candidate | **`decfa66`** — `fix：強化 FR-14 複委託 DB 隔離與產品識別閘門`（7 檔：`db_guard`／config／session／import_service／`alembic_cb/env.py`／isolation 測試／SPEC §9.3.6） |
| Failed Candidate | **`403f787` 維持 LOCKED**；Independent CR FAIL 證據保留；**不**冒充已通過 Independent CR |
| Candidate Freeze | **LOCKED** @ **`decfa66`**（至 Tip **僅允許純文件**；不含再改業務碼，除非 Owner 另授權） |
| 修正範圍核對 | CR-B01 路徑分段＋拒 `trading.db`；CR-B02 migration 前產品識別；CR-N01 `assert_cb_session_writable`；CR-N02 `assert_cb_alembic_url`；共用 `db_guard`，非平行架構 |
| 隔離契約 | 合法範圍＝精確路徑分段 `uat` **或** 檔名 `uat_*.db`；**不僅**依賴 UAT 檔名；產品 empty／cb／tw／mixed／unknown 於 DDL／匯入／歸檔前驗證 |
| Freeze 重跑環境 | OS `Windows-10-10.0.26300-SP0`；`uv run` Python **3.11.18**；pytest **9.2.0**；ruff **0.17.6**；cwd＝repo root；**未**讀寫正式 TW／CB DB |
| Freeze 重跑 Targeted | `pytest tests/test_fr14_stage2_db_isolation.py tests/test_fr14_stage2_cb_ingest.py -q -ra` → **18 passed／1 skipped**（`PRIVATE_FIXTURE_UNAVAILABLE`）；Exit **0** |
| Freeze 重跑 Ruff | `ruff check .` Exit **0** |
| Freeze 重跑 REGRESSION | `pytest -q` → **530 passed／2 skipped**；Exit **0**（約 126s）— **本輪實測**，非沿用 §1.77 歷史秒數 |
| 零寫入／合法路徑 | isolation 指紋斷言：拒絕後無新表／列／`alembic_version`／非預期歸檔；合法 CB init／migration／preview／apply／冪等通過 |
| CR-N03～N06 | **維持 Notes**（本輪不擴大） |
| Blocking Notes | **無**（相對本 Remediation 範圍） |
| Non-blocking Notes | （1）Failed Candidate `403f787`／Independent CR FAIL 史保留；（2）私人樣本 `FR-14-PRIVATE-SAMPLE` **PENDING**；（3）CR-N03 archive-before-flush、N04 私人樣本、N05 無完整 CLI、N06 Development≠Independent 史／本 Freeze≠Independent CR；（4）Remediation Candidate **尚未**重跑 Independent CR |
| Formal DB／Incident | **OPEN**；未存取／Hash／複製／修改／清理／遷移正式台股或正式複委託 DB |
| Temporary Artifact Cleanup | Freeze 重跑僅 pytest `tmp_path`；無自建持久 Temp → **N/A**（`CLEANUP_N_A_NO_PERSISTENT_TEMP`） |
| 禁止（Freeze 後） | Independent CR、Stage 3、正式 Migration、Push／PR／Merge、改寫 `403f787`／`decfa66` 產品碼（除非 Owner 另授權） |
| Freeze 文件 Commit | **`99db344`** — `doc：登錄 FR-14 Stage 2 隔離 Remediation Candidate Freeze`（僅 docs；產品碼仍＝`decfa66`） |
| Freeze tip／HEAD | **≥ `33cd559`**（Freeze 登錄＝`99db344`；補登 SHA＝`b16ac34`；其後純文件 tip；產品 Remediation Candidate 仍＝`decfa66`；Failed＝`403f787`；**未** Push） |

### 1.79 FR-14 Stage 2 — CR-B03 Remediation Development（歷史；見 §1.80 Freeze）

| 項目 | 結果 |
|---|---|
| Owner 裁示（Development 輪） | 接受 Independent Delta CR：**FAIL**；CR-B01／B02／N01＝**CLOSED**；授權合併修正 CR-N02＋**CR-B03**；該輪**不**授權 Commit／Freeze |
| 基準 | origin/master `0d02c7d`；Failed **`403f787`**／**`decfa66` LOCKED**；開發前 HEAD `07527b6` |
| 根因 | `env.py` 以 `COMPLEX_BROKERAGE_DB_PATH` 覆寫明確 Migration URL（CR-B03） |
| RED／GREEN | env 異目標劫持 RED → 明確目標優先＋衝突拒寫 GREEN |
| Development 當輪驗證 | Targeted **21 passed／1 skipped**；Ruff Exit **0**；REGRESSION **533 passed／2 skipped**（約 131s；**非** Freeze 重跑） |
| Development CR | **PASS WITH NOTES**（Owner 已接受） |
| 後續 | Candidate／Freeze 見 **§1.80**（`763f8c6`） |

### 1.80 FR-14 Stage 2 — CR-B03 Remediation Candidate Freeze

| 項目 | 結果 |
|---|---|
| Owner 裁示 | 接受 CR-B03 Remediation Development **PASS WITH NOTES**；**僅**授權 Candidate Commit、Freeze 及必要文件 Commit |
| 基準 | origin/master `0d02c7d`；開發前 HEAD `07527b6`；Failed **`403f787`**／**`decfa66` LOCKED**（FAIL Evidence **保留／未改寫**） |
| Product Candidate | **`763f8c6`** — `fix：防止環境變數覆寫複委託 Migration 目標`（5 檔：`db_guard`／session／`alembic_cb/env.py`／isolation 測試／SPEC） |
| Failed Candidates | **`403f787`**／**`decfa66` 維持 LOCKED**；不冒充 Independent CR 通過 |
| Candidate Freeze | **LOCKED** @ **`763f8c6`**（至 Tip 僅允許純文件；不改寫既有 Candidate） |
| 修正核對 | CR-B03／N02：明確目標 attribute＋env 衝突閘；最終 URL＝已驗證目標；拒絕後雙邊零寫入；CR-B01／B02／N01 未退化 |
| Freeze 重跑環境 | OS `Windows-10-10.0.26300-SP0`；`uv` Python **3.11.18**；pytest **9.2.0**；ruff **0.17.6**；**未**讀寫正式 TW／CB DB |
| Freeze 重跑 Targeted | **21 passed／1 skipped**（`PRIVATE_FIXTURE_UNAVAILABLE`）；Exit **0** |
| Freeze 重跑 Ruff | Exit **0** |
| Freeze 重跑 REGRESSION | **533 passed／2 skipped**；Exit **0**（約 141s）— **本輪實測** |
| Blocking Notes | **無**（本 CR-B03 範圍） |
| Non-blocking Notes | （1）Failed Candidates／FAIL Evidence 保留；（2）私人樣本 PENDING；（3）CR-N03～N06 維持；（4）本 Freeze ≠ Independent CR |
| Formal DB／Incident | **OPEN**；未存取／遷移正式 DB |
| Temporary Artifact Cleanup | 僅 pytest `tmp_path` → **N/A**（`CLEANUP_N_A_NO_PERSISTENT_TEMP`） |
| 禁止（Freeze 後） | Independent CR、Stage 3、正式 Migration、Push／PR／Merge、改寫 `403f787`／`decfa66`／`763f8c6` 產品碼 |
| Freeze 文件 Commit | **`33cb422`** — `doc：登錄 FR-14 Stage 2 CR-B03 Candidate Freeze`（僅 docs；產品碼仍＝`763f8c6`） |
| Freeze tip／HEAD | **≥ `33cb422`**（其後允許純文件 tip；產品 Candidate＝`763f8c6`；Failed＝`403f787`／`decfa66`；**未** Push） |

### 1.81 FR-14 Stage 2 — CR-B03 Independent Delta CR Closeout

| 項目 | 結果 |
|---|---|
| Owner 裁示日 | 2026-12-05：接受 Independent Delta CR **PASS WITH NOTES**；CR-B01／B02／B03／N01／N02 **正式 CLOSED**；其餘 Notes 保留 |
| Accepted Candidate | **`763f8c6` LOCKED**（未改寫） |
| Failed Candidates | **`403f787`**／**`decfa66` LOCKED**；FAIL Evidence **保留／未改寫** |
| Freeze tip（當時） | **`0a73b04`** |
| Independent Delta CR | **PASS WITH NOTES**；Blocking **無** |
| 缺陷裁定 | CR-B03／N02＝**FIXED／CLOSED**；B01／B02／N01 維持 **CLOSED**（未退化） |
| 隔離 Regression（引用保留） | Clean worktree＠`763f8c6` → **527 passed／5 skipped**／167.83s／Exit **0** |
| 獨立安全 probe（引用保留） | **14／14 PASS**（env 衝突零寫入／目標 URL 一致／裸 Alembic／合法匯入） |
| Failed 反例重現（引用保留） | `decfa66` hijack probe Exit **2**（FAIL Evidence 仍有效） |
| Notes（非阻擋；保留） | 私人 Sample 當時 PENDING（嗣後 §1.82）；CR-N03～N06；隔離 skip 數與 Freeze 工作區差（私人 fixture）；Failed 史保留 |
| Evidence | 私人 INDEX Temp Root 相對路徑 `fr14_s2_cr_b03_idcr_20261205`；歷史 FAIL `fr14_s2_remediation_idcr_20261205` |
| Formal DB | **未**觸碰；Incident **OPEN** |
| 禁止（本節當下記） | 見 §1.83；不改寫 Candidate |

### 1.82 FR-14 Stage 2 — Private Sample Import UAT

| 項目 | 結果 |
|---|---|
| Owner 裁示日 | 2026-12-05：授權 Private Fixture Gate＋Disposable CB 匯入驗收；嗣後 **Owner Sample UAT＝PASS**；工程驗收 **PASS** |
| 樣本 | Gate 路徑 `data/golden/private_fixtures/sinopac_complex_brokerage_2021_sample.xlsx`（gitignore；**未**入公開 Git） |
| 樣本 SHA-256 | `6e51c1a2bac1515c58a66a88a460291aad05500b7c333cd3604c158cc3898017` |
| 工程檢查 | **19／19 PASS**；逐筆差異 **0**；buy=24／sell=12；幣別 HKD／USD；八費／價金／淨收付／均價精度／前導零／空值→NULL |
| 合計 | 幣別×買賣 4 組全 MATCH；HALF_UP 36／36（TRUNC 32／36；與 SPEC 觀察一致） |
| 同檔重匯 | `already_imported=true`；筆數仍 36；**VP-TR-009 維持 PENDING**（未標 PASS） |
| Gate 測試 | `test_private_sinopac_sample_gate` → **1 passed** |
| `FR-14-PRIVATE-SAMPLE` | **PASS**（本輪驗收範圍；不擴大其他私人測資） |
| Disposable DB（保留） | `data/uat/complex_brokerage/fr14_s2_private_sample_2021.db` |
| Owner 預覽產出（保留） | `output/uat_complex_brokerage/fr14_s2_private_sample_20261205/` |
| Evidence | Temp 相對路徑 `fr14_s2_private_sample_uat_20261205` |
| Formal DB | **未**觸碰；Incident **OPEN** |

### 1.83 FR-14 Stage 2 — Final Closeout

| 項目 | 結果 |
|---|---|
| Owner 裁示日 | 2026-12-05：接受 IDCR PASS WITH NOTES；Private Sample 工程／Owner UAT **PASS**；接受 Stage 2 匯入成果及既有非阻擋 Notes；**僅**授權 documentation-only Closeout Commit |
| Stage 2 | **CLOSED WITH NOTES** |
| Accepted Candidate | **`763f8c6` LOCKED**（產品碼未改寫） |
| Failed Candidates | **`403f787`**／**`decfa66`** 歷史與 FAIL Evidence **保留** |
| CR-B01／B02／B03／N01／N02 | **CLOSED** |
| Non-blocking Notes（保留） | CR-N03 archive-before-flush；CR-N05 無完整 CLI；CR-N06 Development≠Independent 史；VP-TR-009 **PENDING**；授權偏差史（§1.76）；Failed Candidates 史 |
| Independent Regression（引用） | **527 passed／5 skipped**（§1.81） |
| 安全 probe（引用） | **14／14 PASS**（§1.81） |
| Private Sample（引用） | 19／19；36 筆零差異；Gate 1 passed；Owner UAT PASS（§1.82） |
| Formal DB／Incident | **OPEN**；未存取／遷移正式 TW／CB DB；其他驗證狀態不變 |
| Stage 3／正式 Migration／Push／PR／Merge | **未**授權／**未**執行 |
| Temporary Artifact Cleanup | **保留**：Temp `fr14_s2_cr_b03_idcr_20261205`／`fr14_s2_remediation_idcr_20261205`／`fr14_s2_private_sample_uat_20261205`；UAT DB／output／Gate fixture；Backup Root `20261205_fr14_stage2_closeout_evidence`（無私人 xlsx／逐筆 CSV）。**清理**：無本輪多餘 Clean Clone／venv。**未清理**：正式 DB／Downloads 原始檔／歷史私人備份 |
| Closeout 文件 Commit | 本 tip（僅 docs；產品碼仍＝`763f8c6`；Commit 後回報實際 SHA） |
| Working Tree（Commit 後預期） | 僅未追蹤 gitignore 之 `data/`／`input/`／`output/`；無產品碼 diff vs Candidate |

### 1.84 FR-14 Stage 3 — FIFO Adapter Development（歷史；見 §1.85 Freeze）

| 項目 | 結果 |
|---|---|
| Owner 裁示（Development 輪） | 接受 Stage 2 Closeout；授權 Stage 3＋Development CR；該輪**不**授權 Commit／Freeze |
| 基準 | origin/master `0d02c7d`；HEAD 起始 `909b9ae`；Stage 2 Accepted **`763f8c6`** |
| RED／GREEN | 缺 API → `ImportError` RED；models／migration／`match_service` GREEN |
| Development 當輪驗證 | Targeted **33 passed**；Ruff Exit **0**；REGRESSION **545 passed／1 skipped**（約 117s；**非** Freeze 重跑） |
| Development CR | **PASS WITH NOTES**（Owner 已接受） |
| 後續 | Candidate／Freeze 見 **§1.85**（`55a15bc`） |

### 1.85 FR-14 Stage 3 — FIFO Adapter Candidate Freeze

| 項目 | 結果 |
|---|---|
| Owner 裁示 | 接受 Stage 3 Development **PASS WITH NOTES**；**僅**授權 Candidate Commit、Freeze 及必要文件 Commit |
| 基準 | origin/master `0d02c7d`；開發前 HEAD `909b9ae`；Stage 2 Accepted **`763f8c6` LOCKED**（未改寫） |
| Product Candidate | **`55a15bc`** — `add：完成 FR-14 Stage 3 複委託 FIFO adapter 與 Allocation 持久化`（5 檔：models／match_service／alembic `d2e3f4a5b6c7`／Stage3 測試／SPEC） |
| Candidate Freeze | **LOCKED** @ **`55a15bc`** |
| Opening Lots 契約查核 | SPEC §9.3.7／PRD Stage 3：**不**要求本輪實作 CB `opening_lots` 產品表；引擎以空 lots 呼叫 `run_fifo` 即可。核准期初 lot 產品化＝後續另案。**Note 保留；未提前實作** |
| Migration 升級證據 | Stage 2 disposable `fr14_s2_private_sample_2021.db`（`c1b2d3e4f5a6`）→ probe 升級 `d2e3f4a5b6c7`：**UPGRADE_OK**；`cb_trades`／`raw_rows`／`import_batches` 列數與八費／batch 指紋不變；見 `output/uat_complex_brokerage/fr14_s3_fifo_private_20261205/02_stage2_db_upgrade_probe.json` |
| 私人 Sample 配對 | 單帳戶 36 筆；symbols 10；currencies HKD／USD；allocated 5665；remaining **68**（`NVDA.US|USD=35`，`SI.US|USD=33`）；conservation **ok**；issues 0；見 `01_account_symbol_currency_conservation.json` |
| Freeze 重跑環境 | OS `Windows-10-10.0.26300-SP0`；Python **3.11.18**；pytest **9.2.0**；ruff **0.17.6**；**未**讀寫正式 TW／CB DB |
| Freeze 重跑 Targeted | **33 passed**；Exit **0** |
| Freeze 重跑 Ruff | Exit **0** |
| Freeze 重跑 REGRESSION | **545 passed／1 skipped**；Exit **0**（約 112s）— **本輪實測** |
| Blocking Notes | **無** |
| Non-blocking Notes | （1）CB opening lots 產品表未做（契約非本 Stage 必要）；（2）無完整 CLI；（3）無八費財務投影／尾差／Excel；（4）本 Freeze ≠ Independent CR；（5）Stage 2 Failed Candidates 史保留 |
| Formal DB／Incident | **OPEN**；未存取／遷移正式 DB |
| Temporary Artifact Cleanup | **保留**：UAT DB／output／Gate fixture／upgrade probe 證據。**清理**：無多餘 Clone／venv。**未清理**：正式 DB／Downloads／歷史私人備份 |
| 禁止（Freeze 後） | Independent CR、Stage 4、正式 Migration、Push／PR／Merge、改寫 `55a15bc`／`763f8c6` 產品碼（嗣後 Owner 已授權 Independent CR／Closeout＝§1.86） |
| Freeze 文件 Commit | **`5bd4b30`** — `doc：登錄 FR-14 Stage 3 FIFO Adapter Candidate Freeze`（僅 docs；產品碼仍＝`55a15bc`） |
| Freeze tip／HEAD | **`e268075`**（補登 Freeze Commit SHA；產品 Candidate＝`55a15bc`；Stage 2 Accepted＝`763f8c6`；**未** Push） |

### 1.86 FR-14 Stage 3 — Final Closeout

| 項目 | 結果 |
|---|---|
| Owner 裁示日 | 2026-12-07：接受 Independent CR **PASS WITH NOTES**；接受私人 Sample FIFO 配對成果；Owner FIFO Preview **ACCEPTED**；接受既有非阻擋 Notes；**僅**授權 documentation-only Closeout Commit |
| Stage 3 | **CLOSED WITH NOTES** |
| Accepted Candidate | **`55a15bc` LOCKED**（產品碼未改寫） |
| Stage 2 Accepted | **`763f8c6` LOCKED**（未改寫） |
| Freeze tip（Closeout 前） | **`e268075`** |
| Independent CR | **PASS WITH NOTES**；Blocking **無**；續作完成私人 Sample 預覽／核驗／Report（2026-12-07）；**未**重跑已完成 Migration／DB Guard／公平 Regression |
| IDCR 隔離 Regression | **545 passed／1 skipped**／Exit **0**（约 113s；fixture 對齊；與 Freeze 一致；skip＝既有 CR-06C 非零利息 PENDING） |
| IDCR Targeted／Ruff／Lockfile | Targeted **33 passed**；Ruff Exit **0**；`uv sync --locked --dev` Exit **0** |
| Migration probe | Stage2 disposable→`d2e3f4a5b6c7` **UPGRADE_OK**；trades／raw／batches／八費不變 |
| DB Guard probe | **7／7 PASS**（TW bind 拒絕；錯誤產品路徑零寫入；合法 uat 可升級） |
| 私人 Sample FIFO | 36 筆／19 Allocation；剩餘 `NVDA.US\|USD=35`、`SI.US\|USD=33`（合計 68）；conservation ok；issues 0；Sample SHA-256 `6e51c1a2…8017` |
| Owner 預覽 | `output/uat_complex_brokerage/fr14_s3_idcr_fifo_20261207/`（簡明配對；**非**產品報表）＝**ACCEPTED** |
| Non-blocking Notes（保留） | （1）CB opening lots 產品表未做（契約非本 Stage 必要）；（2）無完整 CLI；（3）無八費財務投影／尾差／Excel；（4）Gate 公開測不斷言精確 36／19（由 Independent 私人核驗承擔）；（5）Stage 2 Failed Candidates 史保留 |
| Formal DB／Incident | **OPEN**；未存取／遷移正式 TW／CB DB；其他驗證狀態不變 |
| Stage 4／正式 Migration／Push／PR／Merge | **未**授權／**未**執行 |
| Temporary Artifact Cleanup | **保留**：Temp `fr14_s3_idcr_20261205`；Owner `output/uat_complex_brokerage/fr14_s3_idcr_fifo_20261207/`；Stage3／Stage2 UAT DB／output；Gate fixture；Backup Root `20261207_fr14_stage3_closeout_evidence`（無私人 xlsx／逐筆原始對帳單）。**清理（IDCR 輪已做）**：隔離 worktree＋`.venv`、db_guard disposable 樹。**未清理**：正式 DB／Downloads／歷史私人備份 |
| Closeout 文件 Commit | 本 tip（僅 docs；產品碼仍＝`55a15bc`；Commit 後回報實際 SHA） |
| Working Tree（Commit 後預期） | 僅未追蹤 gitignore 之 `data/`／`input/`／`output/`；無產品碼 diff vs Candidate |

### 1.87 FR-14 Stage 4 — Finance Projection Development（歷史；見 §1.88 Freeze）

| 項目 | 結果 |
|---|---|
| Owner 裁示（Development 輪） | 接受 Stage 3 Closeout；授權 Stage 4＋Development CR；確認最後片段尾差政策；該輪**不**授權 Commit／Freeze |
| 基準 | origin/master `0d02c7d`；HEAD 起始 `bfc4e00`；Stage 2 **`763f8c6`**／Stage 3 **`55a15bc`** |
| RED／GREEN／實作 | `finance/rounding.py`／`projection.py`；合成 CB-FRAG／FEE／as-of／Gate |
| Development 當輪驗證 | Targeted **46 passed**；Ruff Exit **0**；REGRESSION **558 passed／1 skipped**（约 171s；**非** Freeze 重跑） |
| Development CR | **PASS WITH NOTES**（Owner 已接受） |
| 後續 | Candidate／Freeze 見 **§1.88**（`692e876`） |

### 1.88 FR-14 Stage 4 — Finance Projection Candidate Freeze

| 項目 | 結果 |
|---|---|
| Owner 裁示 | 接受 Stage 4 Development **PASS WITH NOTES**；**僅**授權 Candidate Commit、Freeze 及必要文件 Commit |
| 基準 | origin/master `0d02c7d`；開發前 HEAD `bfc4e00`；Stage 2 **`763f8c6` LOCKED**；Stage 3 **`55a15bc` LOCKED**（未改寫） |
| Product Candidate | **`692e876`** — `add：完成 FR-14 Stage 4 複委託財務投影與尾差判定`（5 檔：`finance/*`／Stage4 測試／SPEC） |
| Candidate Freeze | **LOCKED** @ **`692e876`** |
| 契約查核 | SPEC §9.3.3 最後片段政策 Owner 確認；來源差／`E`／`C` 三者分離；四態；`Decimal`；八費第一片段；無％失真誤判 |
| 私人 Sample 淨收付對帳 | 來源 `Σ net_settlement`＝已實現損益−剩餘成本；**HKD `-131.97`**／**USD `-15976.24`**（與 Owner 預期一致；`delta=0`）；見 `03_freeze_cash_reconcile.json` |
| 片段對應 | **44**＝MATCHED **38**（19 Allocation×買＋賣）＋UNSOLD_BUY **6**；未配對賣 **0**；qty 5665／剩餘 68（NVDA 35／SI 33）＝Stage 3 |
| Freeze 重跑 Targeted | **46 passed**；Exit **0** |
| Freeze 重跑 Ruff／Lockfile | Ruff Exit **0**；`uv sync --locked --dev` Exit **0** |
| Freeze 重跑 REGRESSION | **558 passed／1 skipped**；Exit **0**（约 133s）— **本輪實測** |
| Blocking Notes | **無** |
| Non-blocking Notes | （1）無正式 Excel Writer／完整 CLI；（2）無人工強制放行；（3）本 Freeze ≠ Independent CR；（4）Stage 2 Failed Candidates 史保留；（5）VP-TR-009／CR-06C skip **PENDING**（既有） |
| Formal DB／Incident | **OPEN**；未存取／遷移正式 TW／CB DB |
| Temporary Artifact Cleanup | **保留**：`data/uat/complex_brokerage/fr14_s4_finance_private_2021.db`；`output/uat_complex_brokerage/fr14_s4_finance_private_20261207/`（含 `00_summary.json`／`03_freeze_cash_reconcile.json`／freeze regression log）。**清理**：無多餘 Clone／venv。**未清理**：正式 DB／Downloads／歷史私人備份／既有 S2／S3 UAT 證據 |
| 禁止（Freeze 後） | Independent CR、Stage 5、正式 Migration、Push／PR／Merge、改寫 `692e876`／`55a15bc`／`763f8c6` 產品碼 |
| Freeze 文件 Commit | **`b96c3f3`** — `doc：登錄 FR-14 Stage 4 Finance Projection Candidate Freeze`（僅 docs；產品碼仍＝`692e876`） |
| Freeze tip／HEAD | **`b96c3f3`**（產品 Candidate＝`692e876`；Stage 2／3 Accepted 未改寫；**未** Push） |
| Working Tree（Commit 後預期） | 僅未追蹤 gitignore 之 `data/`／`input/`／`output/`；無產品碼 diff vs Candidate |

### 1.89 FR-14 Stage 4 — CR-B01 Remediation（歷史；等式門檻越權 → Freeze 前 STOP）

| 項目 | 結果 |
|---|---|
| 摘要 | 初版以 Sample HALF_UP 等式作強制 `source_anomaly`；Freeze 前契約查核判定**越權** → **STOP**（未 Commit／Freeze） |
| Failed Candidate | **`692e876` LOCKED**；FAIL Evidence **保留** |
| 後續 | 方案 B 見 **§1.90** |

### 1.90 FR-14 Stage 4 — CR-B01 Source Validation Amendment（方案 B；歷史；見 §1.91 Freeze）

| 項目 | 結果 |
|---|---|
| Owner 裁示（Development） | 接受 Freeze 前 STOP；採方案 B；該輪**不**授權 Commit／Freeze |
| 基準 HEAD | **`4a257bd`**；Failed **`692e876` LOCKED** |
| Development 驗證 | Targeted **55 passed**；Ruff Exit **0**；REGRESSION **567 passed／1 skipped** |
| Development CR | **PASS WITH NOTES**（Owner 已接受） |
| 後續 | Candidate／Freeze 見 **§1.91**（`bb79782`） |

### 1.91 FR-14 Stage 4 — CR-B01 Remediation Candidate Freeze（方案 B）

| 項目 | 結果 |
|---|---|
| Owner 裁示 | 接受方案 B Amendment **PASS WITH NOTES**；**僅**授權 Candidate Commit、Freeze 及必要文件 Commit |
| 基準 | origin/master `0d02c7d`；開發前 HEAD `4a257bd`；Failed Candidate **`692e876` LOCKED**（FAIL Evidence **保留**）；Stage 2／3 **`763f8c6`**／**`55a15bc` LOCKED**（未改寫） |
| Product Candidate | **`bb79782`** — `fix：修正複委託來源驗證並依方案 B 阻擋不合理尾差`（`rounding.py`／Stage4 測試／SPEC） |
| Candidate Freeze | **LOCKED** @ **`bb79782`** |
| 契約查核 | §9.3.3 方案 B：`L_S`；未知精度＋有差異→**REVIEW**（不套用 C／不得正常匯出／不得 Allow Partial）；已知 p 且 `|S|>L_S`→**BLOCKING**；單片段來源價金；H1／H2／W／L(N)；`C＝S＋E`；僅 PASS／WARNING 最後片段校正；**未**新增 Profile／DB `p` 欄；**未**猜測券商精度 |
| 私人 Sample | 36／36 HALF_UP 捷徑；overall **PASS**；HKD −131.97／USD −15976.24 對帳 match；44 片段；見 `05_cr_b01_amendment_check.json` |
| Freeze 重跑 Targeted | **55 passed**；Exit **0** |
| Freeze 重跑 Ruff／Lockfile | Ruff Exit **0**；`uv sync --locked --dev` Exit **0** |
| Freeze 重跑 REGRESSION | **567 passed／1 skipped**；Exit **0**（约 119s）— **本輪實測** |
| Blocking Notes | **無** |
| Non-blocking Notes | （1）Profile 尚未登錄 `p`（未確認來源→REVIEW；預期）；（2）本 Freeze ≠ Independent CR；（3）Failed `692e876` 史保留；（4）無正式 Excel／CLI；（5）VP-TR-009／CR-06C skip **PENDING**（既有） |
| Formal DB／Incident | **OPEN**；未存取／遷移正式 TW／CB DB |
| Temporary Artifact Cleanup | **保留**：UAT DB／output（含 `05_cr_b01_amendment_check.json`／freeze regression log）；原 FAIL Evidence。**清理**：無多餘 Clone／venv。**未清理**：正式 DB／Downloads／歷史私人備份／S2／S3 證據 |
| 禁止（Freeze 後） | Independent CR、Stage 5、正式 Migration、Push／PR／Merge、改寫 `bb79782`／`692e876`／`55a15bc`／`763f8c6` |
| Freeze 文件 Commit | **`76290e2`** — `doc：登錄 FR-14 Stage 4 CR-B01 方案 B Candidate Freeze`（僅 docs；產品碼仍＝`bb79782`） |
| Freeze tip／HEAD | **`76290e2`**（產品 Candidate＝`bb79782`；Failed `692e876` 未改寫；**未** Push） |
| Working Tree（Commit 後預期） | 僅未追蹤 gitignore 之 `data/`／`input/`／`output/`；無產品碼 diff vs Candidate |

### 1.92 FR-14 Stage 4 — CR-B01 Independent Delta CR Closeout

| 項目 | 結果 |
|---|---|
| Owner 裁示日 | 2026-12-07：接受 Independent Delta CR **PASS WITH NOTES**；CR-B01 **FIXED／CLOSED**；私人 Sample 財務成果及 Owner Finance Preview **ACCEPTED**；接受既有非阻擋 Notes |
| Accepted Candidate | **`bb79782` LOCKED**（產品碼未改寫） |
| Failed Candidate | **`692e876` LOCKED**；FAIL Evidence **保留／未改寫** |
| Freeze tip（IDCR 當時 HEAD） | **`e1e50c6`**（Freeze 登錄＝`76290e2`；補登 SHA＝`e1e50c6`；產品碼仍＝`bb79782`） |
| Independent Delta CR | **PASS WITH NOTES**；Blocking **無** |
| 缺陷裁定 | CR-B01＝**FIXED／CLOSED** |
| Product Candidate vs Regression 基準 | 產品 Accepted＝**`bb79782`**；IDCR 隔離全量 Regression 執行於 worktree detach＠**`e1e50c6`**（與 Candidate 之 `backend`／`tests`／lockfile **零 diff**；僅 docs tip 前進）。**不**將 docs tip 冒稱為產品碼 SHA |
| 暫存環境核對 | 重用既有 repo＋`uv`；IDCR 採 **git worktree**（非完整 Clean Clone）＠Freeze tip；私人 fixture 以 junction 掛載；worktree＋`.venv` 已於 IDCR Closeout 清理。偏差＝未另建 Clean Clone（產品碼等價已核對）→ **據實登錄；不另開 Audit** |
| IDCR 隔離 Regression（引用） | **567 passed／1 skipped**／Exit **0**（约 118s；skip＝既有 CR-06C 非零利息 PENDING） |
| IDCR Targeted／Ruff／Lockfile | Targeted **28 passed**；Ruff Exit **0**；`uv sync --locked --dev` Exit **0** |
| CR-B01 反例 | 未知 p→`REVIEW_REQUIRED` 不套用 C；已確認 p→`BLOCKING` 不套用 C（`01_cr_b01_counterexample_probe.json`） |
| 私人 Sample 財務 | 36／36 HALF_UP；overall **PASS**；44 片段；USD −15976.24／HKD −131.97 對帳 match；Owner Preview **ACCEPTED** |
| Evidence | `output/uat_complex_brokerage/fr14_s4_idcr_b01_20261207/`；原 FAIL `fr14_s4_idcr_finance_20261207/`；私人預覽 `fr14_s4_finance_private_20261207/` |
| Formal DB | **未**觸碰；Incident **OPEN** |
| 禁止（本節當下記） | 見 §1.93；不改寫 Candidate |

### 1.93 FR-14 Stage 4 — Final Closeout

| 項目 | 結果 |
|---|---|
| Owner 裁示日 | 2026-12-07：接受 Independent Delta CR **PASS WITH NOTES**；CR-B01 **CLOSED**；私人 Sample 財務／Owner Finance Preview **ACCEPTED**；接受既有非阻擋 Notes；**僅**授權 documentation-only Closeout Commit |
| Stage 4 | **CLOSED WITH NOTES** |
| Accepted Candidate | **`bb79782` LOCKED**（產品碼未改寫） |
| Failed Candidate | **`692e876`** 歷史與 FAIL Evidence **保留** |
| Stage 2／3 Accepted | **`763f8c6`**／**`55a15bc` LOCKED**（未改寫） |
| Freeze tip（Closeout 前） | **`e1e50c6`** |
| Independent Delta CR | **PASS WITH NOTES**；Blocking **無**（§1.92） |
| CR-B01 | **CLOSED** |
| Product Candidate vs Regression | 產品＝`bb79782`；IDCR 全量＝worktree＠`e1e50c6`（產品碼等價；§1.92）；Freeze 重跑＝Candidate Freeze 當輪＠產品 `bb79782`（567／1；§1.91）— **分列不混稱** |
| 私人 Sample 財務對帳 | 36／36；HKD −131.97／USD −15976.24；44 片段；overall PASS；Owner Finance Preview **ACCEPTED** |
| Non-blocking Notes（保留） | （1）Profile 尚未登錄 `p`（未確認→REVIEW；預期）；（2）單片段 `applied_last_fragment_correction` 旗標語意與多片段不同（財務阻擋仍正確）；（3）Stage 5+ 須實作 REVIEW／BLOCKING **匯出安全閘**（本 Stage 投影已傳 verdict／notes；**不得**以 Allow Partial 繞過）；（4）無正式 Excel Writer／完整 CLI；（5）原 fee_total=0 第一片段旗標 Note；（6）Failed `692e876` 史保留；（7）VP-TR-009／CR-06C skip **PENDING** |
| Formal DB／Incident | **OPEN**；未存取／遷移正式 TW／CB DB；其他 PENDING／FAIL／DEFERRED 狀態不變 |
| Stage 5／正式 Migration／Push／PR／Merge | **未**授權／**未**執行 |
| Temporary Artifact Cleanup | **保留**：`output/uat_complex_brokerage/fr14_s4_idcr_b01_20261207/`（IDCR）；`fr14_s4_idcr_finance_20261207/`（FAIL Evidence）；`fr14_s4_finance_private_20261207/`（Owner Preview／amendment）；UAT DB `data/uat/complex_brokerage/fr14_s4_*`；Gate fixture；Backup Root `20261207_fr14_stage4_closeout_evidence`（無私人 xlsx／逐筆原始對帳單）。**清理（IDCR 輪已做）**：隔離 worktree＋`.venv`、evidence `_archive_tmp`。**本 Closeout 輪**：無新增 Clean Clone／venv。**未清理**：正式 DB／Downloads／歷史私人備份／S2／S3 證據 |
| Closeout 文件 Commit | 本 tip（僅 docs；產品碼仍＝`bb79782`；Commit 後回報實際 SHA） |
| Working Tree（Commit 後預期） | 僅未追蹤 gitignore 之 `data/`／`input/`／`output/`；無產品碼 diff vs Candidate |

### 1.94 FR-14 Stage 5 — Excel Report Development（歷史；見 §1.95 Freeze）

| 項目 | 結果 |
|---|---|
| Owner 裁示 | 接受 Stage 4 Closeout **CLOSED WITH NOTES**；授權 Stage 5 Excel＋Development CR；**不**授權完整 CLI／Commit／Freeze／Independent CR／正式 Migration／Push／PR／Merge |
| 基準 | origin/master `0d02c7d`；HEAD 起始 `39fdf5c`；Stage 4 Accepted **`bb79782`**；CR-B01 **CLOSED** |
| 契約 | SPEC §9.3.9；重用 Stage 4 投影；CB 八費欄；REVIEW／BLOCKING 匯出閘禁止 Allow Partial；PASS WITH WARNING 不標 DRAFT |
| 實作 | `reports/field_schema.py`／`cb_writer.py`；`services/report_export_service.py`；重用 `unique_output_path`／`sanitize_sheet_title` |
| RED／GREEN | 缺模組 → `ModuleNotFoundError`；安全閘／WARNING／投影數值／不呼叫 match 通過 |
| Targeted | Stage2～5 → **60 passed**；Exit **0** |
| Ruff | Exit **0** |
| REGRESSION | **572 passed／1 skipped**／Exit **0**（约 137s） |
| 私人 Sample Preview | overall **PASS**；年度 1 檔＋個股 per_stock 10 檔＋merged 1 檔；損益 HKD −131.97／USD −2282.12；剩餘 USD 13694.12；見 `output/uat_complex_brokerage/fr14_s5_excel_preview_20261207/` |
| Development CR（自檢） | **PASS WITH NOTES**（≠ Independent）：Notes＝無完整 CLI；CB 欄位為原生布局（非台股 A～W）；Profile `p` 未登錄（既有） |
| Formal DB／Incident | **OPEN**；未存取／遷移正式 TW／CB DB |
| Temporary Artifact Cleanup | **保留**：Owner Preview output／UAT DB。**清理**：無多餘 Clone／venv。**未清理**：正式 DB／Downloads／歷史私人備份 |
| 後續 | Candidate／Freeze 見 **§1.95**（`3298041`） |

### 1.95 FR-14 Stage 5 — Excel Report Candidate Freeze

| 項目 | 結果 |
|---|---|
| Owner 裁示 | 接受 Stage 5 Excel Preview 欄位／布局／呈現；**僅**授權 Candidate Commit、Freeze 及必要文件 Commit |
| 基準 | origin/master `0d02c7d`；開發前 HEAD `39fdf5c`；Stage 2／3／4 **`763f8c6`**／**`55a15bc`**／**`bb79782` LOCKED**（未改寫）；Failed Stage 4 **`692e876` LOCKED** |
| Product Candidate | **`3298041`** — `add：完成 FR-14 Stage 5 複委託 Excel 報表匯出`（6 檔：`reports/*`／`report_export_service.py`／Stage5 測試／SPEC） |
| Candidate Freeze | **LOCKED** @ **`3298041`** |
| 契約查核 | SPEC §9.3.9：重用 Stage 4 投影；CB 八費欄；REVIEW／BLOCKING 匯出閘禁止 Allow Partial；PASS WITH WARNING 不標 DRAFT；零 DB 寫入；不呼叫 `match_cb_fifo` |
| Excel 實際讀回 | **12／12** xlsx；`overall_ok=true`；明細列 25；損益 HKD −131.97／USD −2282.12；剩餘 USD 13694.12；八費合計 HKD 326.97／USD 475.37；per_stock＝annual；merged＝annual 列數；見 `01_freeze_excel_readback.json` |
| 匯出閘 | REVIEW＋Allow Partial＝**REJECTED**（無 xlsx）；BLOCKING＋Allow Partial＝**REJECTED**（無 xlsx）；PASS WITH WARNING＝**ALLOWED**（不標 DRAFT） |
| 財務核心漂移 | Stage 4 `finance/*`／共用 FIFO／FR-12／FR-13 Writer **無** diff vs Candidate／HEAD |
| Freeze 重跑 Targeted | Stage2～5 → **60 passed**；Exit **0** |
| Freeze 重跑 Ruff／Lockfile | Ruff Exit **0**；`uv sync --locked --dev` Exit **0** |
| Freeze 重跑 REGRESSION | **572 passed／1 skipped**；Exit **0**（约 192s）— **本輪實測** |
| Blocking Notes | **無** |
| Non-blocking Notes | （1）無完整 CLI／選單；（2）本 Freeze ≠ Independent CR；（3）Profile `p` 未登錄（既有 REVIEW 路徑）；（4）CB 原生欄位布局（非台股 A～W）；（5）VP-TR-009／CR-06C skip **PENDING**（既有）；（6）Failed `692e876` 史保留 |
| Formal DB／Incident | **OPEN**；未存取／遷移正式 TW／CB DB；禁令及驗證狀態不變 |
| Temporary Artifact Cleanup | **保留**：`output/uat_complex_brokerage/fr14_s5_excel_preview_20261207/`（12 xlsx／`00_summary.json`／`01_freeze_excel_readback.json`／README）；既有 S2～S4 UAT／IDCR Evidence；UAT DB。**清理**：無多餘 Clone／venv／本輪可丟棄暫存。**未清理**：正式 DB／Downloads／歷史私人備份 |
| 禁止（Freeze 後） | Independent CR、Stage 6、正式 Migration、Push／PR／Merge、改寫 `3298041`／`bb79782`／`55a15bc`／`763f8c6`／`692e876` |
| Freeze 文件 Commit | **`c7958fc`** — `doc：登錄 FR-14 Stage 5 Excel Report Candidate Freeze`（僅 docs；產品碼仍＝`3298041`） |
| Freeze tip／HEAD | **`c7958fc`**（產品 Candidate＝`3298041`；Stage 2～4 Accepted 未改寫；**未** Push；補登後 tip 前進） |
| Working Tree（Commit 後預期） | 僅未追蹤 gitignore 之 `data/`／`input/`／`output/`；無產品碼 diff vs Candidate |

### 1.96 FR-14 Stage 5 — Final Closeout

| 項目 | 結果 |
|---|---|
| Owner 裁示日 | 2026-12-08：接受 Independent CR **PASS WITH NOTES**；Excel Preview／實際讀回／財務對帳／匯出安全閘 **ACCEPTED**；Owner Final Acceptance **ACCEPTED**；接受既有非阻擋 Notes；**僅**授權 documentation-only Closeout Commit |
| Stage 5 | **CLOSED WITH NOTES** |
| Accepted Candidate | **`3298041` LOCKED**（產品碼未改寫） |
| Stage 2／3／4 Accepted | **`763f8c6`**／**`55a15bc`**／**`bb79782` LOCKED**（未改寫） |
| Failed Stage 4 | **`692e876` LOCKED**（史／FAIL Evidence **保留**） |
| Freeze tip（Closeout 前） | **`a47139e`**（Freeze 登錄＝`c7958fc`；補登 tip＝`a47139e`） |
| Independent CR | **PASS WITH NOTES**；Blocking **無**；Evidence＝`output/uat_complex_brokerage/fr14_s5_idcr_excel_20261208/` |
| Owner Final Acceptance | **ACCEPTED** |
| Product Candidate vs Regression | 產品 Accepted＝**`3298041`**；IDCR 隔離全量＝worktree＠**`a47139e`**（與 Candidate 之 `backend`／`tests`／lockfile **零 diff**；僅 docs tip 前進）。Freeze 重跑＝Candidate Freeze 當輪＠產品 `3298041`（572／1；§1.95）— **分列不混稱** |
| Excel 驗收 | Owner Preview **ACCEPTED**；Freeze 讀回 12／12 `overall_ok`；IDCR 私人讀回 cell mismatch＝0；損益 HKD −131.97／USD −2282.12；剩餘 USD 13694.12；八費 HKD 326.97／USD 475.37 |
| 匯出安全閘 | REVIEW＋Allow Partial＝**REJECTED**；BLOCKING＋Allow Partial＝**REJECTED**（無 xlsx）；PASS WITH WARNING＝**ALLOWED**（不標 DRAFT） |
| 跨年度資料選取（既有證據核對） | Stage 4 **CB-FRAG-15／16**（Accepted＠`bb79782`）：合成 2020／2021／2022 as-of／跨年投影＋重複投影穩定（`test_as_of_and_repeat_projection_stable`）。Stage 5 年報＝Stage 4 投影（as-of）後再依買入年過濾（對齊 FR-12 簿冊語意；不先篩再配）。私人 Sample／IDCR 僅 2021 單年 → `annual_equals_all_history=true`（無法於私人樣本觀測多年份差集）。§9.3.9 **未**另列 Stage 5 Excel 層多年份年篩獨立 CB 驗收 ID；必要跨年投影證據＝Stage 4 已 CLOSED。**不**構成 Closeout STOP。 |
| Non-blocking Notes（保留） | （1）無完整 CLI／選單；（2）CB 原生欄位布局（非台股 A～W；Owner Preview 已 ACCEPTED）；（3）Profile `p` 未登錄（既有 REVIEW 路徑）；（4）私人 Sample 單年 → Stage 5 Excel 年篩多年份差集未於私人樣本觀測（合成跨年投影見 Stage 4）；（5）VP-TR-009／CR-06C skip **PENDING**（既有）；（6）Failed `692e876` 史保留 |
| Formal DB／Incident | **OPEN**；未存取／遷移正式 TW／CB DB；其他 PENDING／FAIL／DEFERRED 狀態不變 |
| Stage 6／正式 Migration／Push／PR／Merge | **未**授權／**未**執行 |
| Temporary Artifact Cleanup | **保留**：`output/uat_complex_brokerage/fr14_s5_excel_preview_20261207/`（Owner Preview）；`fr14_s5_idcr_excel_20261208/`（IDCR；含 xlsx／閘／對帳 JSON）；UAT DB `data/uat/complex_brokerage/fr14_s5_*`；既有 S2～S4 Evidence；Backup Root `20261208_fr14_stage5_closeout_evidence`（**無**私人 xlsx／原始對帳單）。**清理（IDCR 輪已做）**：隔離 worktree＋`.venv`、gate 暫存 DB。**本 Closeout 輪**：刪除空 `_gate_tmp`；無新增 Clean Clone／venv。**未清理**：正式 DB／Downloads／歷史私人備份／S2～S4 證據 |
| Closeout 文件 Commit | 本 tip（僅 docs；產品碼仍＝`3298041`；Commit 後回報實際 SHA） |
| Working Tree（Commit 後預期） | 僅未追蹤 gitignore 之 `data/`／`input/`／`output/`；無產品碼 diff vs Candidate |

### 1.97 FR-14 Stage 6 — CLI／Product Integration Development（歷史；見 §1.98 Freeze）

| 項目 | 結果 |
|---|---|
| Owner 授權日 | 2026-12-08（恢復開發；授權 Stage 6 CLI／選單整合；**不**授權 Independent CR／Owner Acceptance／正式 Migration／Push／PR／Merge） |
| Baseline | 分支 `feature/fr14-stage2-ingest`；HEAD＠Stage 5 Closeout **`a96043f`**；`origin/master` **`0d02c7d`**；Stage 5 Accepted **`3298041`** |
| 契約 | SPEC **§9.3.10**；PRD FR-14 Stage 6；重用 Stage 2～5 服務；台股選單 0～10 不弱化 |
| RED | 2026-12-08；`tests/test_fr14_stage6_cb_cli.py` → **9 failed／2 passed**（缺 `cb` 子命令／產品選單／`_menu_cb_*`） |
| GREEN | `cli_orchestration`＋`cb` CLI＋產品選擇／複委託子選單；目標測 **11 passed**；相關 FR-12／13 選單測適配 `_run_tw_workflow_menu` |
| Targeted | `pytest tests/test_fr14_stage6_cb_cli.py tests/test_fr12_stage2_workflow.py tests/test_fr13_stage5_stock_cli.py tests/test_fr13_stage6_uat_ui.py -q` → **49 passed** |
| REGRESSION | `uv run --locked pytest -q` → **583 passed／1 skipped**／106.93s；Exit **0** |
| Ruff | `uv run --locked ruff check .` → Exit **0** |
| Lockfile | 未變更；`uv sync --locked --dev` 未另需 |
| Disposable Evidence | `output/uat_complex_brokerage/fr14_s6_cli_dev_20261208/`（合成 e2e：init→apply→fifo→finance PASS→annual／merged xlsx）；UAT DB `data/uat/complex_brokerage/fr14_s6_cli_dev.db` |
| Development CR | **PASS WITH NOTES**（本輪；≠ Independent CR） |
| Formal DB／Incident | **OPEN**；未存取／遷移正式 TW／CB DB |
| 禁止（本輪當下） | Candidate／Freeze 見 §1.98；Independent CR／Owner Acceptance／正式 Migration／Push／PR／Merge |

### 1.98 FR-14 Stage 6 — CLI／Product Integration Candidate Freeze

| 項目 | 結果 |
|---|---|
| Owner 授權日 | 2026-12-08（Development 通過後建立 Candidate＋Freeze；**不**授權 Independent CR／Owner Acceptance／正式 Migration／Push／PR／Merge） |
| Product Candidate | **`d5c036d` LOCKED** — `add：完成 FR-14 Stage 6 複委託 CLI 與選單整合`（8 檔：`cli.py`／`cli_orchestration.py`／Stage6 測＋FR-12／13 選單適配／PRD／SPEC；不含 data／input／output） |
| 契約查核 | SPEC §9.3.10：產品選擇；`cb` CLI；隔離 `--cb-db`；preview 零寫入；重用 FIFO／財務／Excel；REVIEW／BLOCKING 禁止 Allow Partial 繞過；台股 0～10 保留於 `_run_tw_workflow_menu` |
| Freeze 重跑 Targeted | `pytest tests/test_fr14_stage6_cb_cli.py -q` → **11 passed**；Exit **0** |
| Freeze 重跑 REGRESSION | 同 §1.97：**583 passed／1 skipped**／Exit **0**（Candidate 後若 tip 僅 docs 則產品碼零 diff） |
| Ruff | Exit **0** |
| Development CR Notes（非阻擋） | （1）台股選單「離開程式」仍結束整個 menu（切換產品須重進 `workflow menu`）；（2）複委託選單 DB 路徑依 env／手動輸入，尚未納入私人 settings schema；（3）CLI `--allow-partial` 仍接受但 Stage 5 閘門忽略且不得繞過 REVIEW／BLOCKING；（4）僅永豐 CB profile；（5）VP-TR-009／CR-06C／Incident／VP-TR-005 維持；（6）本 Freeze ≠ Independent CR／Owner Acceptance／Stage CLOSED |
| Formal DB／Incident | **OPEN**；未存取正式 TW／CB DB |
| Temporary Artifact Cleanup | **保留**：`output/uat_complex_brokerage/fr14_s6_cli_dev_20261208/`；UAT DB `data/uat/complex_brokerage/fr14_s6_cli_dev.db`；既有 S2～S5 Evidence。**清理**：無多餘 Clean Clone／venv。**未清理**：正式 DB／Downloads／歷史私人備份 |
| 禁止（Freeze 後） | Independent CR、Owner Acceptance、Stage 6 CLOSED 宣告、正式 Migration、Push／PR／Merge、改寫 Stage 2～5 Accepted Candidates |
| Freeze 文件 Commit | **`b710d3b`** — `doc：登錄 FR-14 Stage 6 Candidate Freeze`（僅 docs；產品碼仍＝`d5c036d`） |
| Freeze tip／HEAD | **`0abef29`**（補登後 tip；產品 Candidate＝`d5c036d`；Stage 2～5 Accepted 未改寫；**未** Push） |
| Working Tree（Commit 後預期） | 僅未追蹤 gitignore 之 `data/`／`input/`／`output/`；無產品碼 diff vs Candidate |

### 1.99 FR-14 Stage 6 — Owner UAT Blocking Fix（Development）

| 項目 | 結果 |
|---|---|
| Owner 授權日 | 2026-12-08（Owner UAT BLOCKED 後授權 CLI／互動 UX 修正；**不**授權 Owner Acceptance／Stage CLOSED／正式 Migration／Push／PR／Merge） |
| 基準保留 | Product Candidate **`d5c036d`**；Freeze tip **`0abef29`**；Independent CR **PASS WITH NOTES**（`output/uat_complex_brokerage/fr14_s6_idcr_cli_20261208/`）；Owner UAT 問題 Evidence 保留於同 UAT 目錄 |
| Owner UAT 根因 | （1）結果訊息未經 pause 即被選單清屏；（2）匯入僅裸路徑、提示不足、相對路徑／錯誤原因難讀；（3）報表未統一顯示檔數與完整絕對路徑 |
| RED | 2026-12-08；`tests/test_fr14_stage6_uat_ux_fix.py` → 舊行為下路徑／pause／提示斷言失敗（實務：2 failed／4 passed 後補齊至全套） |
| GREEN | `backend/cli.py`：`_cb_wait_return`／路徑解析／匯入提示（手動／私人 Sample）／`_print_cb_export_paths`／UAT 預設輸出；**不**改財務契約／Stage 2～5 |
| Targeted | `pytest tests/test_fr14_stage6_uat_ux_fix.py tests/test_fr14_stage6_cb_cli.py -q` → **17 passed**；Exit **0** |
| 互動 E2E | 單一 `_run_cb_workflow_menu` session＋私人 Sample：`36` trades／`19` FIFO／Finance **PASS**／年報 1／分檔 10／合併 1；Evidence `output/uat_complex_brokerage/fr14_s6_owner_uat_20261208/evidence_ux_fix/`；UAT DB `data/uat/complex_brokerage/fr14_s6_owner_uat_ux_fix.db` |
| REGRESSION | `uv run --locked pytest -q` → **589 passed／1 skipped**／125.97s；Exit **0** |
| Ruff | `uv run --locked ruff check .` → Exit **0** |
| Development CR | **PASS WITH NOTES**（Evidence：`…/evidence_ux_fix/DEVELOPMENT_CR.md`；≠ Independent Delta CR） |
| Formal DB／Incident | **OPEN**；未存取／遷移正式 TW／CB DB |
| 禁止（本輪當下） | Owner Acceptance／Stage 6 CLOSED；正式 Migration；Push／PR／Merge；改寫 `d5c036d`／`0abef29` |

### 1.100 FR-14 Stage 6 — Owner UAT UX Fix Candidate Freeze

| 項目 | 結果 |
|---|---|
| Owner 授權日 | 2026-12-08（Development 通過後新 Candidate＋Freeze；等待 **Independent Delta CR**；**不**宣告 Owner Acceptance／CLOSED） |
| 原 Candidate（保留） | **`d5c036d`**＠Freeze tip **`0abef29`** |
| 新 Product Candidate | **`6e41b15` LOCKED** — `fix：修正複委託選單結果停留與匯入提示`（3 檔：`cli.py`／`test_fr14_stage6_uat_ux_fix.py`／`test_fr14_stage6_cb_cli.py`；不含 data／input／output） |
| Freeze tip／HEAD | **`d5396c3`**（產品 Candidate＝`6e41b15`；原 `d5c036d`／`0abef29` 保留；**未** Push） |
| Freeze 文件 Commit | **`d5396c3`** — `doc：登錄 FR-14 Stage 6 UAT UX Fix Candidate Freeze`（僅 docs；產品碼仍＝`6e41b15`） |
| 契約邊界 | 僅 CLI／互動 UX；SPEC 財務／FIFO／Excel 契約不變；台股選單無回歸（`test_s6_10`） |
| Freeze 驗證 | Targeted 17 passed；REGRESSION **589／1**；Ruff Exit 0 |
| Development CR Notes（非阻擋） | （1）台股「離開程式」仍結束整個 menu；（2）僅永豐 CB profile；（3）VP-TR-009／Incident／正式 Migration 維持；（4）本 Freeze ≠ Independent Delta CR／Owner Acceptance／Stage CLOSED |
| Temporary Artifact Cleanup | **保留**：原 IDCR／Owner UAT 目錄；`evidence_ux_fix/`；UAT DB `fr14_s6_owner_uat*.db`。**清理**：無多餘 Clean Clone／venv。**未清理**：正式 DB／Downloads／歷史私人備份 |
| 禁止（Freeze 後） | 自行宣告 Owner Acceptance／Stage CLOSED；正式 Migration；Push／PR／Merge；改寫原 Candidate／Stage 2～5 Accepted |
| Working Tree（Commit 後預期） | 僅未追蹤 gitignore 之 `data/`／`input/`／`output/` |

### 1.101 FR-14 Stage 6 — Final Closeout

| 項目 | 結果 |
|---|---|
| Owner 裁示日 | 2026-12-08：Owner UAT **PASS WITH NOTES**；Owner Final Acceptance **ACCEPTED**；Blocking **0**；接受 Independent Delta CR **PASS WITH NOTES**；**僅**授權 documentation-only Closeout Commit |
| Stage 6 | **CLOSED WITH NOTES** |
| Accepted Candidate | **`6e41b15` LOCKED**（產品碼未改寫） |
| 原 Candidate（保留） | **`d5c036d` LOCKED**（首次 CLI 整合；史／Evidence **保留**） |
| Freeze 登錄／tip（Closeout 前） | 登錄 **`d5396c3`**；tip／HEAD **`cbbe586`**（僅 docs 前進；`backend`／`tests`／lockfile vs `6e41b15` **零 diff**） |
| Stage 2～5 Accepted | **`763f8c6`**／**`55a15bc`**／**`bb79782`**／**`3298041` LOCKED**（未改寫） |
| Independent CR（原；保留） | **PASS WITH NOTES**；Evidence＝`output/uat_complex_brokerage/fr14_s6_idcr_cli_20261208/` |
| Independent Delta CR | **PASS WITH NOTES**；Blocking **無**；Evidence＝`output/uat_complex_brokerage/fr14_s6_idcr_ux_20261208/`；隔離 Targeted **73 passed**；隔離 Regression **589 passed／1 skipped** |
| Owner UAT（首次） | **BLOCKED**（訊息閃失／匯入提示不足；Evidence 保留於 `fr14_s6_owner_uat_20261208/`） |
| Owner UAT（重驗） | **PASS WITH NOTES**：36 筆交易；19 筆 FIFO Allocation；Finance **PASS**；六項財務數值零差異；年度／分檔／合併報表 **1／10／1**；結果停留及完整輸出路徑正常；重驗環境＝`fr14_s6_owner_retest_20261208/`＋`fr14_s6_owner_retest.db` |
| Owner Final Acceptance | **ACCEPTED** |
| Product Candidate vs Evidence 分列 | 產品 Accepted＝**`6e41b15`**；Independent Delta 隔離＝worktree＠**`6e41b15`**（Targeted 73／Regression 589／1）；Owner 實測＝重驗 UAT 目錄／DB — **分列不混稱**；不擴張驗收聲明 |
| Non-blocking Notes（保留） | （1）台股「離開程式」仍結束整個 menu（切換產品須重進）；（2）部分 CLI／選單工程式文案（Owner 接受非阻擋）；（3）私人 Sample 選項依本機 Gate 有檔才顯示；（4）`_cb_default_output_dir` 在 settings＝根 `output/` 時可能偏好固定 UAT 目錄名（可用 settings／明示路徑覆寫）；（5）僅永豐 CB profile；（6）CLI `--allow-partial` 仍接受但 Stage 5 閘門忽略且不得繞過 REVIEW／BLOCKING；（7）VP-TR-009／CR-06C skip **PENDING**；（8）原 Candidate `d5c036d`／首次 IDCR／首次 UAT BLOCKED／UX Fix 史保留 |
| Formal DB／Incident | **OPEN**；未存取／遷移正式 TW／CB DB；其他 PENDING／FAIL／DEFERRED **不變** |
| 正式 Migration／Push／PR／Merge | **未**授權／**未**執行 |
| FR-14 整體階段 | Stage 1＝**LOCKED**；Stage 2～6＝**CLOSED WITH NOTES**；正式 Migration／母功能最終交付（Push／PR／Merge）＝**另案**；**不**宣告 FR-14 母功能已 Merge／CLOSED |
| Temporary Artifact Cleanup | **保留**：`fr14_s6_cli_dev_20261208/`；`fr14_s6_idcr_cli_20261208/`；`fr14_s6_idcr_ux_20261208/`；`fr14_s6_owner_uat_20261208/`（含 BLOCKED／UX Fix Evidence）；`fr14_s6_owner_retest_20261208/`（Owner 重驗）；UAT DB `fr14_s6_*`；私人 Gate Sample；既有 S2～S5 Evidence。**清理**：本 Closeout 輪無新增 Clean Clone／venv；IDCR 隔離 worktree＋`.venv` 已於 Delta CR 輪移除。**未清理**：正式 DB／Downloads／歷史私人備份／S2～S5 證據 |
| Closeout 文件 Commit | **`78258ac`** — `doc：完成 FR-14 Stage 6 Final Closeout 登錄`（僅 docs；產品碼仍＝`6e41b15`） |
| Working Tree（Commit 後預期） | 僅未追蹤 gitignore 之 `data/`／`input/`／`output/`；無產品碼 diff vs Candidate |

### 1.102 FR-14 — Merge & Final Closeout

| 項目 | 結果 |
|---|---|
| Owner 授權日 | 2026-12-08：正式授權 PR #28 Merge 及母功能 Final Closeout（文件 Commit／Push／CI 確認） |
| Merge Gate | master＝`0d02c7d`；PR Head＝`78258ac`；CI `47963702896` SUCCESS；Candidate `6e41b15` ancestor；產品碼無 diff；mergeable **CLEAN**；Blocking **無**；管理審查 **PASS WITH NOTES** |
| Merge 方式 | GitHub **merge commit**（**非** Squash／Rebase）；完整歷史與 Candidate／Failed／Freeze／Closeout SHA **保留** |
| PR | [#28](https://github.com/poyu88/trading_report/pull/28) **MERGED** |
| Merge Commit | **`c844a13`** — `Merge pull request #28 from poyu88/feature/fr14-stage2-ingest`（parents：`0d02c7d`＋`78258ac`） |
| Accepted Product Candidate | **`6e41b15`**（master ancestor；`backend`／`tests`／lockfile vs tip **零 diff**） |
| Stage 完成 | Stage 1＝**LOCKED**；Stage 2～6＝**CLOSED WITH NOTES**（Accepted **`763f8c6`**／**`55a15bc`**／**`bb79782`**／**`3298041`**／**`6e41b15`**；Failed／原 Stage 6 **`d5c036d`**／**`692e876`**／**`403f787`**／**`decfa66`** 史保留） |
| 本機／遠端 master（Merge 後） | tip＝**`c844a13`**（`git pull --ff-only` 同步） |
| GitHub CI（master／Merge） | **PASS** — [run 47964396375](https://github.com/poyu88/trading_report/actions/runs/47964396375)（ruff／pytest SUCCESS；head `c844a13`） |
| Owner UAT／Final Acceptance | **PASS WITH NOTES**／**ACCEPTED**（不變；首次 BLOCKED／重驗分列） |
| FR-14 母功能結案 | **CLOSED WITH NOTES**（Stage 1～6 工程交付完成；Notes 保留；正式 Migration／正式 CB DB 啟用 **另案**；≠ 正式 DB 恢復安全） |
| Evidence（保留） | `output/uat_complex_brokerage/fr14_s*`（含 IDCR／Owner UAT BLOCKED／retest）；UAT DB `data/uat/**/fr14_s*`；私人 Gate Sample；S2～S5 Evidence；feature branch 本機／遠端 **保留**（未刪） |
| Formal DB | **未**開啟／查詢／Hash／複製／修改／清理／遷移；Incident **OPEN**；VP-TR-005／VP-TR-009／CR-06C／EB-TR-001／既有 PENDING／FAIL／DEFERRED **維持** |
| Non-blocking Notes（母功能保留） | （1）台股「離開程式」仍結束整個 menu；（2）部分 CLI／選單工程式文案；（3）私人 Sample 選項依本機 Gate；（4）UAT 預設輸出目錄便利路徑；（5）僅永豐 CB profile；（6）`--allow-partial` 不得繞過 REVIEW／BLOCKING 匯出閘；（7）VP-TR-009／CR-06C **PENDING**；（8）正式 Migration **NOT AUTHORIZED**；（9）歷史 FAIL／首次 UAT BLOCKED／原 Candidate 史保留 |
| Temporary Artifact Cleanup | **保留**：全部正式 Evidence／UAT／Gate。**清理**：本 Closeout 輪無新增 Clean Clone／venv。**未清理**：正式 DB／Downloads／歷史私人備份 |
| Closeout 文件 Commit | **`2992753`** — `doc：完成 FR-14 Merge 後 Final Closeout 紀錄`（僅 docs；產品碼仍＝`6e41b15`） |
| master tip（Closeout 後） | **≥ `2992753`**（≠ Merge `c844a13`；後續純文件 tip 前進不改寫上列不可變 SHA） |
| GitHub CI（master／Closeout docs） | **PASS** — [run 47965538792](https://github.com/poyu88/trading_report/actions/runs/47965538792)（tip 含 `2992753`／補登；ruff／pytest SUCCESS） |
| Working Tree（Commit 後預期） | 僅未追蹤 gitignore 之 `data/`／`input/`／`output/`；無產品碼 diff vs Candidate |

### 1.105 PR #29 ChatGPT CR Remediation（B01／B02／B03）

| 項目 | 結果 |
|---|---|
| 基準 | Delta `1c169d1`／Freeze tip `e97a8e5`；PR #29 |
| CR-B01 | `assert_cb_import_profile_allowed` 於 preview／apply／`_process_cb_rows` 寫入前；服務層＋CLI 雙向拒絕 |
| CR-B02 | `resolve_account_for_broker(..., content_account=)`；設定＞內容帳戶＞`default`；掃描／Apply 統一 |
| CR-B03 | 人機模式逐檔跳過原因＋已選／可匯入／拒絕統計；全部／部分拒絕不輸出 raw JSON；非互動 JSON 保留 |
| RED／GREEN | `tests/test_pr29_cr_b01_b02_b03.py`（含混合目錄 E2E） |
| REGRESSION | ruff Exit **0**；pytest Exit **0**；**620 passed／1 skipped** |
| 保留 | 原 Candidate `9872310`／Delta `1c169d1`／Evidence |
| Development CR | **PASS WITH NOTES**（Notes：人機模式仍可有部分成功＋exit≠0；≠ ChatGPT Re-review／Owner UAT） |
| Remediation Candidate | **`8e10129`**（`8e101290ea0343288d62847054edde02466666cb`） |
| Freeze tip | **`c54fa0f`**（`c54fa0f01042a36952f60208656e5ae46291b1a3`；含 Remediation Candidate 登錄 `40b2071` 之後之 Freeze tip 文件 Commit） |

### 1.106 PR #29 — Merge & Final Closeout

| 項目 | 結果 |
|---|---|
| Owner 授權日 | 2026-12-08：正式授權 PR #29 Merge、合併後驗證及 Final Closeout |
| 基準 | master＝`be1ad79`；PR HEAD＝`c54fa0f`；Accepted Candidate＝`8e10129`；PR CI `48007741008` SUCCESS；mergeable **CLEAN**；Blocking **0** |
| Development Regression | **620 passed／1 skipped**（Exit 0） |
| Independent Delta | **20 passed**；ChatGPT CR／Independent Delta CR＝**PASS WITH NOTES**；CR-B01／B02／B03＝**CLEARED** |
| Merge 方式 | GitHub **merge commit**（**非** Squash／Rebase）；Candidate／Freeze／Remediation 歷史 **保留** |
| PR | [#29](https://github.com/poyu88/trading_report/pull/29) **MERGED** |
| Merge Commit | **`d5797d4`** — `Merge pull request #29 from poyu88/feature/dev-db-policy-cli-ux` |
| Accepted Product Candidate | **`8e10129`**（master ancestor；`backend`／`tests`／lockfile vs Merge tip **零 diff**） |
| 本機／遠端 master（Merge 後） | tip＝**`d5797d4`**（`git pull --ff-only` 同步） |
| GitHub CI（master／Merge） | **PASS** — [run 48034009968](https://github.com/poyu88/trading_report/actions/runs/48034009968)（ruff／pytest SUCCESS；head `d5797d4`） |
| Owner UAT | **PASS WITH NOTES**：台股全選 **6** 檔；成功 **5** 檔；拒絕複委託 **1** 檔；入帳 **212** 筆；錯誤 **0**；FIFO／CSV／**4** 份年度 DRAFT 報表輸出成功 |
| Owner Final Acceptance | **ACCEPTED** |
| 結案狀態 | **CLOSED WITH NOTES**（開發預設 DB 政策＋CLI UX＋CR-B01～B03；Incident／VP-TR-008 維持；≠ 正式 DB 新建） |
| Incident／VP | `INC-20261129-TRADING-DB-ESUN-MISWRITE`＝**CLOSED WITH NOTES**；VP-TR-008＝**PASS**（Owner 處置結案）；VP-TR-005／009、CR-06C **維持 PENDING** |
| 未處理 | 37 項 FIFO Issues；產品碼本 Closeout **未**改寫；正式 DB **未**建立；無必要本機 Regression **未**重跑 |
| Evidence（保留） | Candidate `9872310`／Delta `1c169d1`／Remediation `8e10129`／Freeze tip `c54fa0f`；Owner UAT 實測紀錄；feature branch 本機／遠端 **保留**（未刪） |
| Temporary Artifact Cleanup | **保留**：UAT Evidence／開發 DB／gitignore `data/`／`input/`／`output/`。**清理**：本 Closeout 輪無新增 Clean Clone／venv。**未清理**：正式 DB／Downloads／歷史私人備份 |
| Closeout 文件 Commit | **`26106b1`** — `doc：完成 PR #29 Merge 後 Final Closeout 紀錄`（僅 docs；產品碼仍＝`8e10129`） |
| master tip（Closeout 後） | **≥ `d45d26e`**（Closeout `26106b1`；補登 tip `d45d26e`；≠ Merge `d5797d4`；後續純文件 tip 前進不改寫上列不可變 SHA） |
| GitHub CI（master／Closeout docs） | **PASS** — [run 48034550516](https://github.com/poyu88/trading_report/actions/runs/48034550516)（tip 含 `d45d26e`／補登；ruff／pytest SUCCESS） |
| Working Tree（Commit 後預期） | 僅未追蹤 gitignore 之 `data/`／`input/`／`output/`；無產品碼 diff vs Candidate |

### 1.142 FR-17 Stage 2 — Integration & Candidate Freeze（合成 TDD）

| 項目 | 結果 |
|---|---|
| Owner 授權 | 2026-12-15：接受 Stage 1；核准 Stage 2 實作＋本機 Candidate Freeze；**不**另排 Stage 1 Independent Review；**不** Push／PR／Merge |
| Baseline | `master` **`a100e4f`**；分支 `feat/fr17-cross-year-reports` |
| Stage ID | `fr17_stage2_integration_candidate_freeze` |
| 入口 | TW／CB 選單共同 as_of 提示並傳入；批次 `resolve_shared_report_as_of` **一次**；未歸屬例外僅掛第一個成功年度 |
| RED | `tests/test_fr17_stage2_integration_freeze.py` 初跑：**3 failed／6 passed**（shared 呼叫次數、選單 as_of、未歸屬重複計入） |
| GREEN | 同上檔全通過；既有選單測資補 Enter as_of |
| Targeted | Stage1＋Stage2＋ANN／FR-12／FR-14／FR-16 相關 → **134 passed／3 skipped** |
| Ruff | `uv run --locked ruff check .` Exit **0** |
| REGRESSION | `uv run --locked pytest -q -ra` → **839 passed／9 skipped**／195.05s；Exit **0** |
| Skip（`-ra`） | 4×`original_rows_2236.json`＋5×sinopac sample＝`PRIVATE_FIXTURE_UNAVAILABLE` |
| `git diff --check` | Exit **0** |
| 樣本 | `output/uat_fr17_stage2/`（TW／CB Excel＋`cb_stale_reject.txt`）；DB `data/uat/fr17_stage2/`（gitignore；不入 Commit） |
| Candidate Freeze | 產品碼／tip **`2975fed`**（`2975fed1409a93802c5b450572206b77102819e9`）；Base **`a100e4f`**；**STOP — AWAITING FR-17 INDEPENDENT CR** |
| 非範圍 | Push／PR／Merge；FR-18／19；Schema；正式 DB；永久封存 |

### 1.141 FR-16 — Merge／Closeout 補登（文件；歷史證據保留）

| 項目 | 結果 |
|---|---|
| 結案狀態 | **CLOSED WITH NOTES** |
| PR | [#42](https://github.com/poyu88/trading_report/pull/42) **MERGED** |
| master tip | **`a100e4f`** |
| CI | SUCCESS（PR／master；細節以 GitHub Actions 為準） |
| Findings | N-01 FIXED；N-02／N-03 ACCEPTED NOTE；N-04 CLOSED；本機↔CI Skip 差＝NOTE |
| 永久封存／INDEX／私人／正式 UAT | **PENDING**（不重開 FR-16；歷史 FAIL／Evidence **保留**） |
| 註 | 本節為 FR-17 Stage 1 授權之工程結案補登；**不**覆寫既有 §1.137～1.139 RED／GREEN 史實 |

### 1.140 FR-17 Stage 1 — Contract & Cross-Year Projection（合成 TDD；未 Commit）

| 項目 | 結果 |
|---|---|
| Owner 授權 | 2026-12-15：核准 Stage 0 後進入 Stage 1；沿用／建立 `feat/fr17-cross-year-reports`；**不** Commit／Push／PR；**不**進 FR-18／19 |
| Baseline | `master` **`a100e4f`**（PR #42 Merge tip） |
| Stage ID | `fr17_stage1_cross_year_projection` |
| Contract Delta | PRD FR-17；SPEC §9.6；README Roadmap；FR-16 工程結案補登（PR #42／`a100e4f`／CI SUCCESS；永久封存／私人 UAT＝**PENDING**） |
| 實作 | `resolve_shared_report_as_of`；`resolve_annual_as_of`（共同 as_of）；例外買入年歸屬／【未歸屬】；`execute_annual_reports_for_years` 整批共用 as_of；CB `export_cb_*` 共同 as_of＋`require_persisted_run=True`（禁記憶體 FIFO） |
| RED | `tests/test_fr17_stage1_cross_year_projection.py` 初跑：**5 failed／7 passed**（缺 batch `as_of`、未歸屬標示、CB `today`／`require_persisted_run`） |
| GREEN | 同上檔全數通過；ANN 跨年 as_of 斷言依新契約調整（不削弱其他財務斷言）；`stock_report_service` 補傳 `opening_rows`；最新 Run 以 `started_at_utc,id` 決勝負 |
| Targeted | `test_fr17_stage1_cross_year_projection.py` → **12 passed**；相關 ANN／FR-12／FR-14 subset → **81 passed／2 skipped** |
| Ruff | `uv run --locked ruff check .` Exit **0** |
| REGRESSION | `uv run --locked pytest -q -ra` → **830 passed／9 skipped**／173.13s；Exit **0** |
| Skip（`-ra` 實錄） | 4×`original_rows_2236.json`＋5×`sinopac_complex_brokerage_2021_sample.xlsx`＝`PRIVATE_FIXTURE_UNAVAILABLE` |
| `git diff --check` | Exit **0** |
| 非範圍／PENDING | Commit／Push／PR；FR-18／19；Schema／Migration；正式 DB／私人 UAT；永久封存仍 **PENDING** |
| STOP | **AWAITING FR-17 STAGE 1 REVIEW** |

### 1.139 FR-16 N-01 Contract Resolution — 經濟解鍵方案 A（合成 TDD）

| 項目 | 結果 |
|---|---|
| Owner 裁示 | 2026-12-15：選擇**方案 A**；個別片段財務不同＝不同經濟解；不得以合計損益一致取代逐片段一致 |
| Base | 已凍結 tip **`55be918`**；沿用 `feat/fr16-margin-order` |
| Notes 裁決 | N-02＝ACCEPTED NOTE（舊 Run 一次性過期）；N-03＝ACCEPTED NOTE（不擴大診斷）；N-04＝CLOSED（環境差異，不單獨重跑） |
| 修正 | `economic_solution_key` ≡ `economic_fingerprint`（配對＋本金＋剩餘＋逐片段費用／損益等）；**不**改 FR-15 公式 |
| RED | `test_n01_one_buy_two_sells_fee_landing_is_ambiguous`／對稱兩買一賣：舊鍵合計相同 → 誤判 unique；斷言 `solution_key` 應相異／`ambiguous` → **2 failed** |
| GREEN | 同上＋零費用同解仍 unique＋既有成數唯一解仍 unique；Stage2 N-01 Blocking／Allow Partial 拒絕 |
| Targeted | `tests/test_fr16_stage*.py` → **39 passed**；Ruff Exit **0** |
| REGRESSION | `uv run --locked pytest -q -ra` → **818 passed／9 skipped**／369.21s；Exit **0** |
| Skip（`-ra`） | 4×`original_rows_2236.json`＋5×`sinopac…xlsx`＝`PRIVATE_FIXTURE_UNAVAILABLE` |
| `git diff --check` | Exit **0** |
| Candidate Freeze | 修復產品碼 **`10648a1`**（`10648a1fccf6b7617970f0dc5753dd00ca04cb3f`）；Base／原 Candidate **`55be918`**／**`87c70b5`** 保留；**STOP — AWAITING N-01 INDEPENDENT DELTA CR** |
| 非範圍 | Push／PR／Merge；Schema；正式 DB；FR-17／18／19；診斷擴大 |

### 1.138 FR-16 Stage 3 — CLI Integration & Candidate Freeze（合成 TDD）

| 項目 | 結果 |
|---|---|
| Owner 授權 | 2026-12-15：接受 Stage 2；授權 Stage 3 實作＋本機 Candidate Freeze；沿用 `feat/fr16-margin-order`；**不** Push／PR／Merge；不重開 Stage 1／2；不另排階段性 Independent Review |
| Baseline | `master` **`7f00afe`** |
| Stage ID | `fr16_stage3_cli_candidate_freeze` |
| Contract Delta | PRD FR-16 Stage 3；SPEC §9.5.2；README Roadmap；**不重開 FR-15**；**不**提前 FR-17／18／19 |
| 實作 | `margin_same_day_order_presentation.py`；`cli.match fifo` JSON＋stderr；選單 follow-up；既有報表閘核對（`completed_with_issues`／Allow Partial 不可繞過） |
| RED／GREEN | 新增 `tests/test_fr16_stage3_cli_presentation.py`（8）；既有 Stage1 16＋Stage2 11 保留 |
| Targeted | Stage1＋2＋3 **35 passed**；Ruff `uv run --locked ruff check .` Exit **0** |
| REGRESSION | `uv run --locked pytest -q -ra` → **814 passed／9 skipped**／618.52s；Exit **0** |
| Skip（`-ra` 實錄） | 4×`original_rows_2236.json`＋5×`sinopac_complex_brokerage_2021_sample.xlsx`＝`PRIVATE_FIXTURE_UNAVAILABLE` |
| `git diff --check` | Exit **0**（無空白錯誤） |
| Candidate Freeze | 產品碼 **`87c70b5`**（`87c70b5effd98c8c04a2ada24456c575075f6471`）；Base **`7f00afe`**；分支 tip 以 `git rev-parse --short HEAD` 為準；**STOP — AWAITING FR-16 INDEPENDENT CR** |
| 非範圍 | Push／PR／Merge；Schema／Migration；正式 DB／私人驗收；FR-17／18／19 |

### 1.137 FR-16 Stage 2 — FIFO Run Integration（合成 TDD）

| 項目 | 結果 |
|---|---|
| Owner 授權 | 2026-12-15：核准 Stage 2；沿用 `feat/fr16-margin-order`；**不** Commit／Push／PR；**不**進 Stage 3 |
| Baseline | `master` **`7f00afe`** |
| Stage 1 核對 | 唯一性鍵含配對／本金／剩餘／合計投影；多解不採原始序；相依日聯合搜尋；上限符合 — **PASS**（無契約缺口修正） |
| 接入 | `match_fifo_for_account` → Resolver → 記憶體虛擬序 → `run_fifo`；失敗 blocking＋`completed_with_issues` |
| Fingerprint | `input_fingerprint(..., extra=FR-16)`；`ALGORITHM_VERSION` 不變；舊 Run 無 extra → stale |
| 稽核 | `config_json.fr16_margin_same_day_order` |
| RED／GREEN | 新增 `tests/test_fr16_stage2_fifo_run_integration.py`（11）；既有 Stage1 16 保留；FR-15 fingerprint 測試改用 `compute_account_input_fingerprint`（不斷言放寬） |
| Targeted | Stage1＋Stage2 **27 passed**；Ruff Exit **0** |
| REGRESSION | `uv run --locked pytest -q -ra` → **806 passed／9 skipped**／309.94s；Exit **0** |
| Skip（`-ra` 實錄） | 4×`original_rows_2236.json`＋5×`sinopac_complex_brokerage_2021_sample.xlsx`＝`PRIVATE_FIXTURE_UNAVAILABLE` |
| 附帶修正 | `test_cr_n06_private_helper_coupling_documented` 改主張 `compute_account_input_fingerprint` 耦合（對齊 Stage 2） |
| 非範圍 | CLI UX（Stage 3）；Schema／Migration；正式 DB／私人驗收；Commit |

### 1.136 FR-16 Stage 1 — Contract／純函式 Resolver（合成 TDD）

| 項目 | 結果 |
|---|---|
| Owner 授權 | 2026-12-15：Stage 0 核准＋裁決修正；授權契約更新與 Stage 1 實作；**不** Commit／Push／PR；**不**進 Stage 2 |
| Baseline | `master` **`7f00afe`**；分支 **`feat/fr16-margin-order`** |
| Stage ID | `fr16_stage1_margin_order_resolver` |
| Contract Delta | PRD FR-16；SPEC §9.5／MO-01～MO-08；README Roadmap 狀態更新；**不重開 FR-15** |
| 實作 | `backend/services/margin_same_day_order.py`（純函式；虛擬 `source_order`；重用 `run_fifo`＋`project_margin_finance`） |
| 測試 | `tests/test_fr16_stage1_margin_same_day_order.py`（16 cases；合成） |
| RED | 測試先寫定契約行為；實作過程中 targeted 曾 **2 failed／14 passed**（隔離 `amounts` 鍵錯；多買一賣費用落點 vs 經濟解鍵）→ 修正後轉綠（非削弱 FR-15 斷言） |
| GREEN | Resolver：可動定義／相依笛卡兒積／上限 8 與 10000／`AMBIGUOUS`／`UNRESOLVED`／`SEARCH_LIMIT`／推定聲明；經濟解鍵＝配對＋本金＋剩餘＋合計損益 |
| Targeted | `uv run --locked pytest tests/test_fr16_stage1_margin_same_day_order.py -q` → **16 passed**；Exit **0** |
| Ruff | `uv run --locked ruff check backend/services/margin_same_day_order.py tests/test_fr16_stage1_margin_same_day_order.py` → Exit **0** |
| REGRESSION | `uv run --locked pytest -q` → **795 passed／9 skipped**／156.40s；Exit **0**。Skipped＝既有 `PRIVATE_FIXTURE_UNAVAILABLE` 等（未改 FR-15 斷言） |
| 非範圍（本 Stage） | FIFO Run／CLI／報表接入；Schema／Migration；正式 DB／私人驗收；Commit／Push／PR |
| 工程狀態 | Stage 1 實作完成待 Review；**尚未** Owner Final Acceptance／Merge |

### 1.135 PR #40 — Final Acceptance／Merge／Closeout

| 項目 | 結果 |
|---|---|
| Owner 裁決 | **PASS WITH NOTES**；核准 Candidate **`d2367d6`**；正式授權 Merge |
| Independent R5 | **PASS WITH NOTES**；F-07／F-08 通過（見 Temp `20261215_R5_*`） |
| Accepted Candidate | **`d2367d6`**（`d2367d612ba08e888be02775304aa4a6d13fc37b`） |
| PR CI（Merge 前） | SUCCESS — [run 49338392690](https://github.com/poyu88/trading_report/actions/runs/49338392690)；Head＝Candidate |
| Merge | GitHub **merge commit** **`1e99bfb`**（`1e99bfb6c0554f63e298ba5e58e7cca84bf11da1`）；PR [#40](https://github.com/poyu88/trading_report/pull/40) **MERGED**；parents `6a0e5ef`＋`d2367d6` |
| master tip | **`1e99bfb`** |
| GitHub CI（master／Merge） | **PASS** — [run 49427321081](https://github.com/poyu88/trading_report/actions/runs/49427321081)；ruff／pytest SUCCESS；log：**778 passed／10 skipped**／45.70s；head `1e99bfb` |
| Findings | F-01／02／03／04／05／07／08 **CLOSED**；F-06 **PARTIAL**；VP-TR-010 **PENDING**；CI／本機 Skip 差異 **NOTE 保留**（不臆測） |
| 正式 DB／backup | 本機 `PRIVATE_ROOT` 未設；repo reserved DB **不存在**；archive 34→34；**未**寫入正式庫 |
| 永久封存 | **PENDING**（Owner Archive 暫緩；Temp 證據保留） |
| 分支／Temp | **暫不刪除** |
| Evidence Temp | `C:/Users/billh/python_test/_temp/agent_workspace/trading_report/20261214_private_root_security/20261215_12_MERGE_*` |
| 禁止 | 覆寫歷史 FAIL；自行 Revert；Force Push；未授權清理 |

### 1.134 PR #40 F-07／F-08 明示匯入／CSV 匯出跨根閘門

| 項目 | 結果 |
|---|---|
| Base Candidate | `5273150`；R4 Independent Review **FAIL**（F-07-R4／F-08-R4） |
| 角色 | Implementation Agent；**非** Independent CR |
| RED | `tests/test_f07_f08_io_boundary.py`：**10 failed／4 passed**（讀寫未拒） |
| GREEN | TW／CB `preview_*`／`apply_*`：sha256／parse 前 `guard_operational_path`；`_atomic_write_csv`：mkdir／mkstemp 前同 |
| Targeted | f07_f08＋private_root＋standard export／production CLI → 通過 |
| Lint | `uv run ruff check .` → Exit **0** |
| REGRESSION | `uv run pytest -q` → **779 passed／9 skipped**／204.55s；Exit **0** |
| 歷史 | F-01-R1／R2／R3、F-02／03／05、F-04 契約保留；F-06 PARTIAL；VP-TR-010 PENDING |
| Evidence | `C:/Users/billh/python_test/_temp/agent_workspace/trading_report/20261214_private_root_security/20261214_10_F0708_*` |
| 後續 | 見 §1.135 Merge／Closeout（本節歷史數字不覆寫） |

### 1.133 PR #40 F-01-R3 最小修復（預設路徑 Junction／resolve 後閘門）

| 項目 | 結果 |
|---|---|
| Base Candidate | `5a01d7d`；R3 Independent Review **FAIL**（F-01-R3 HIGH） |
| 角色 | Implementation Agent；**非** Independent CR |
| RED | `tests/test_private_root.py` `-k f01_r3`：**5 failed／1 passed**（Junction 已建立；formal／resolve 未拒） |
| GREEN | `formal_*(production=False)`、`resolve_db_path(None)`、`resolve_cb_db_path(None)`、`resolve_cb_source_archive_dir` 預設、`resolve_settings_path` 開發預設：resolve 後 `guard_dev_away_from_private`／`guard_operational_path` |
| R3 獨立測 | `-k f01_r3` → **6 passed**（含 F-04 契約回歸） |
| 歷史 | F-01-R1／R2、F-02／03／05 維持；F-06 本輪不擴張 |
| Targeted | private_root＋production／dev_db／cli isolation → **71 passed** |
| Lint | `uv run ruff check .` → Exit **0** |
| REGRESSION | `uv run pytest -q` → **765 passed／9 skipped**／168.93s；Exit **0** |
| 產物 | archive 34→34；backups 0→0；settings 既有未刪；無新增非預期持久檔 |
| Evidence | `C:/Users/billh/python_test/_temp/agent_workspace/trading_report/20261214_private_root_security/20261214_09_R3FIX_*` |
| 下一步 | Commit／Push → STOP AWAITING INDEPENDENT DELTA REVIEW R4 |

### 1.132 PR #40 Delta F-01-R1／R2／F-04／F-06 修復

| 項目 | 結果 |
|---|---|
| Base Candidate | `53c1512`；Delta Review **FAIL**（F-01-R1／R2 阻擋；F-06 OPEN） |
| 角色 | Implementation Agent（`dev_agent`）；**非** Independent CR |
| RED | `tests/test_private_root.py`：F-01-R1 Backup 來源／明示目的；F-01-R2 根內 UAT 命名 DB；F-04 正式拒開發工作區；**5 failed／24 passed**（見 `20261214_08_R2_RED_pytest.txt`） |
| GREEN | `guard_operational_path`／`backup_database` 寫入前閘門；`resolve_db_path`／CB／`assert_*_isolated`／`assert_cli_db_access` 拒正式根內 DB；正式敏感路徑拒 `PROJECT_ROOT`；`tests/conftest.py` autouse 隔離 archive／settings |
| F-04 契約 | SECURITY_POLICY／SPEC／PRD 同步；VP-TR-010 仍 **PENDING** |
| F-06 | 測試副產物導向 `tmp_path`；盤點前後見 `20261214_08_R2_artifacts_*.json` |
| F-02／03／05 | 既有修正保留（private_root 回歸涵蓋） |
| Targeted | private_root＋production／dev_db／batch → **79 passed**；Exit **0** |
| Lint | `uv run ruff check .` → Exit **0** |
| REGRESSION | `uv run pytest -q` → **759 passed／9 skipped**／142.48s；Exit **0** |
| 產物差異 | `data/source_archive` 34→34；`data/backups` 0→0；settings 仍存在（既有未刪）；本輪 pytest **未**新增非預期持久檔 |
| Evidence Temp | `C:/Users/billh/python_test/_temp/agent_workspace/trading_report/20261214_private_root_security/`（`20261214_08_R2_*`） |
| 下一步 | Commit／Push PR #40 → 停待 Independent Delta Review；**不** Merge |

### 1.131 PR #40 ICR F-01～F-05 修復（閘門身分／操作路徑切開）

| 項目 | 結果 |
|---|---|
| Base Candidate | `5c12ae4`（PR #40）；ICR Findings `20261214_ICR_02_Findings.md` → **FAIL**（F-01 阻擋） |
| 角色 | Implementation Agent（`dev_agent`）；**非** Independent CR／**非** Delta Review |
| RED | `tests/test_private_root.py` 擴充：F-01（dev＋PRIVATE_ROOT 操作預設不得落外部根）、F-02（拒相對路徑）、F-03（拒與 PROJECT_ROOT 重疊）、F-05（containment／junction 越界失敗） |
| GREEN | `backend/config.py`：`reserved_*`（閘門身分）vs `formal_*(production=False)`（專案內操作）；絕對根；反重疊；`assert_path_contained`；`guard_dev_away_from_private`；batch／CB config 對齊 |
| F-04 | **維持允許**正式模式明示非 DB CLI 路徑在外部根外；POLICY／文件註記待 Owner 裁示；**未**新增限制 |
| F-06 | **未改**（工程衛生；非 F-01～05 範圍） |
| Targeted | `tests/test_private_root.py`＋production／dev_db／settings → **63 passed**；Exit **0** |
| Lint | `uv run ruff check .` → Exit **0** |
| REGRESSION | `uv run pytest -q` → **753 passed／9 skipped**／148.74s；Exit **0** |
| 正式 DB／私人 Backup | **未**存取；**未**遷移 |
| VP-TR-010 | **PENDING** |
| STANDARDS_VERSION | 維持 `1.1.0-template` |
| Evidence Temp | `C:/Users/billh/python_test/_temp/agent_workspace/trading_report/20261214_private_root_security/`（`20261214_07_ICR_FIX_*`） |
| 下一步 | 追加 Commit／Push PR #40 → 停待 Independent Delta Review；**不** Merge |

### 1.130 TRADING_REPORT_PRIVATE_ROOT／產品資安局部導入

| 項目 | 結果 |
|---|---|
| Base | `6a0e5ef`（`origin/master`）；母版資安參考 `d890eba` |
| 角色 | Implementation Agent（`dev_agent`）；**非** Independent CR |
| RED | `tests/test_private_root.py`：collection／行為失敗（缺 `formal_*`／正式模式無外部根須失敗） |
| GREEN | `backend/config.py`：`resolve_private_root`／`formal_*`；正式模式禁止回退；CB／閘門／backup／settings 對齊；`docs/SECURITY_POLICY.md` 局部導入 |
| Targeted | private_root＋production path／CLI／menu／dev_db → **52 passed**（先前輪次）；settings roundtrip 回歸修正後通過 |
| REGRESSION（實作輪） | `uv run pytest -q` → **743 passed／9 skipped**／149.03s；Exit **0** |
| 提交前缺口修正 | 正式模式 CLI 預設 `output`／`input` 會映至外部根（`resolve_cli_output_dir`／`resolve_cli_input_dir`）；補合成測 |
| REGRESSION（提交前） | `uv run pytest -q` → **746 passed／9 skipped**／150.62s；Exit **0**；`ruff check .` Exit **0** |
| 正式 DB／私人 Backup | **未**存取；**未**遷移；實際外部根路徑待 Owner |
| STANDARDS_VERSION | 維持 `1.1.0-template`（不提高） |
| VP-TR-010 | **PENDING**（正式部署／遷移未完成） |
| Evidence Temp | `C:/Users/billh/python_test/_temp/agent_workspace/trading_report/20261214_private_root_security/` |
| 後續 | 見 §1.131（ICR F-01～F-05 修復；本節歷史數字不覆寫） |

### 1.129 PR #35 — Final Acceptance／Merge／Closeout

| 項目 | 結果 |
|---|---|
| Owner 授權 | Owner UAT **PASS**；Final Acceptance **ACCEPTED**；ChatGPT Advisory／Independent Delta Review **PASS WITH NOTES**；Blocking **0**；剩餘 Notes 已接受；正式授權 Merge PR #35 |
| Accepted Candidate | **`8311680`** |
| Freeze／PR HEAD（Merge 前） | **`0710fa3`**；CI [run 48569163706](https://github.com/poyu88/trading_report/actions/runs/48569163706) SUCCESS；**730 passed／9 skipped** |
| 產品碼漂移 | `8311680` 對 Merge 前 HEAD 之 `backend`／`tests`／`alembic`／`alembic_cb`／`configs`／`pyproject.toml`／`uv.lock`／`README.md`／`docs/prd`／`docs/spec` **零 diff**；其後僅 `docs/test/TDD_STATUS.md` |
| 正式台股庫 | 唯讀：integrity `ok`；Schema `d4e5f6a7b8c9`；業務表皆為 0。SHA256 `0B55FE7E812B41DC8D0B90AA539A58DD085E99F3ECE5BFB50F4EC46F0DBB373A`。未重新初始化；未單獨刪除 WAL／SHM |
| 正式複委託庫 | 唯讀：integrity `ok`；Schema `d2e3f4a5b6c7`；業務表皆為 0。SHA256 `F74A3305A931306B15B871250A640DC917BDE3173E92884FE1F5D61DCA35748C`。未重新初始化；未單獨刪除 WAL／SHM |
| Merge | GitHub **merge commit** `e14646a`（`e14646abbc8e15ee7e95b9250875924b0f007c5b`）；PR [#35](https://github.com/poyu88/trading_report/pull/35) **MERGED** |
| GitHub CI（master／Merge） | **PASS** — [run 48569904745](https://github.com/poyu88/trading_report/actions/runs/48569904745)（ruff／pytest SUCCESS；**730 passed／9 skipped**／63.11s；head `e14646a`） |
| 本機全量 Regression | 本輪結案未重跑；完整套件以 PR／master CI 為準 |
| 正式匯入／正式 FIFO／正式報表 | **未**執行 |
| PENDING 保留 | VP-TR-009 及既有私人資料驗收維持 PENDING |
| Closeout 文件 | **`722b1cb`** — `doc：完成複委託正式環境 Merge 後 Final Closeout 紀錄`；產品碼仍＝Accepted Candidate `8311680` |
| GitHub CI（master／Closeout docs） | **PASS** — [run 48570252850](https://github.com/poyu88/trading_report/actions/runs/48570252850)（ruff／pytest SUCCESS；**730 passed／9 skipped**／62.54s；head `722b1cb`） |
| 正式 CLI | `uv run python -m backend.cli --production workflow menu`；台股選 `1`，複委託選 `2`。台股亦可 `--production` 子命令操作 `data/trading.db`；複委託以 `--production cb` 操作 `data/complex_brokerage.db` |
| 狀態 | TW PRODUCTION READY；CB PRODUCTION READY；FORMAL DATABASES EMPTY；OWNER SELF-SERVICE ENABLED；NO PRIVATE TRANSACTION REVIEW；PRE-IMPORT TASK CLOSED |
| 禁止 | 新增功能；重複 Review；要求 Owner 回傳交易資料或結果 |

### 1.128 PR #35 — Final Advisory Delta

| 項目 | 結果 |
|---|---|
| 基準 | Candidate `39138b3`；Freeze `6834cdd`；HEAD `e7d659b`；PR #35 OPEN |
| RED | `tests/test_production_cb_menu_delta.py`：**4 failed／3 passed**／1.67s；Exit **1**。失敗原因：正式 CB 預設輸出導向歷史 UAT 目錄；正式匯入選單仍顯示私人 Sample；台股正式庫缺失時正式選單回傳 1，未進入複委託，亦未改為依所選產品檢查台股庫 |
| GREEN | 正式 CB 預設輸出維持設定之正式 `output/`；正式模式不提供私人 Sample 快捷；正式產品選單不因台股庫缺失而先拒絕，改由所選產品檢查各自正式庫。`tests/test_production_cb_menu_delta.py`＋既有 production／CB CLI／UAT UX → **50 passed**／8.62s；Exit **0** |
| Related | CB isolation／dev policy／CLI path isolation → **29 passed**／4.63s；Exit **0** |
| Lint | `uv run ruff check .` → Exit **0** |
| 本機全量 Regression | 本輪未重跑（任務指示不重跑）；完整套件交由 PR CI |
| Development CR | 實作自檢 **PASS WITH NOTES**（≠ Independent CR）。Notes：正式模式仍可手動指定既有 UAT 輸出路徑；正式隱藏快捷後輸入 `2` 的路徑未另寫測試 |
| Independent Delta CR | **PASS WITH NOTES**；Blocking **0**。受審為未提交 delta |
| 正式庫 | 未重新初始化。`trading.db` SHA256 `0B55FE7E812B41DC8D0B90AA539A58DD085E99F3ECE5BFB50F4EC46F0DBB373A`；`complex_brokerage.db` SHA256 `F74A3305A931306B15B871250A640DC917BDE3173E92884FE1F5D61DCA35748C`。主檔 mtime 維持 |
| 正式匯入／正式 FIFO／正式報表 | **未**執行 |
| Delta Candidate | **`8311680`**（`83116804d3056e0c7f2f687a06577ab7e905cca3`）— `fix：修正正式複委託選單輸出與產品庫檢查` |
| Freeze | **LOCKED** @ `8311680`；Freeze tip 以本節文件 Commit 為準 |
| 禁止 | 讀取私人交易；匯入正式交易；執行正式 FIFO；產出正式報表；未授權 Merge |

### 1.127 Production Readiness — CB Extension

| 項目 | 結果 |
|---|---|
| 基準 | master＠`9bae5a6`；分支 `feature/production-readiness-cb-extension`；PR #34 MERGED |
| RED | `tests/test_production_cb_cli_entry.py`：**3 failed／4 passed**。失敗原因：正式 CB init 回傳 1 並提示「複委託本輪不啟用正式模式」；正式 CB 匯入／FIFO／報表同樣因未啟用而失敗；正式選單呼叫為 `['tw']`，選項 2 未進入 CB 管理。隔離拒絕案例在舊拒絕行為下已通過 |
| GREEN | 正式 CB 僅允許 `data/complex_brokerage.db`；開發模式仍拒絕正式路徑；正式選單選項 2 進入 CB 管理。`tests/test_production_cb_cli_entry.py`＋`test_production_cli_entry.py`＋`test_production_tw_cb_path_gate.py`＋`test_fr14_stage2_db_isolation.py`＋`test_fr14_stage6_cb_cli.py` → **50 passed**／8.22s；Exit **0** |
| Related | FIFO／finance／excel／dev policy／CLI isolation → **54 passed**；Exit **0** |
| Targeted（審查註記修正後） | production CB／CLI entry／path gate／CB isolation／CB CLI／dev policy／CLI path isolation → **66 passed**／6.98s；Exit **0** |
| Lint | `uv run ruff check .` → Exit **0** |
| 本機全量 Regression | 本輪未重跑（任務指示不無故重跑）；完整套件交由 PR CI |
| Development CR | 實作自檢 **PASS WITH NOTES**（≠ Independent CR）。Notes：正式初始化前勿讓 `COMPLEX_BROKERAGE_DB_PATH` 指向非正式庫；正式選單仍先解析台股正式庫；正式 CB 選單預設輸出可能落到既有 UAT 目錄 |
| Independent CR | **PASS WITH NOTES**；Blocking **0**。受審為未提交實作。Notes 中 SPEC／PRD 過時敘述與測試名稱已於 Candidate 前修正；其餘操作註記保留 |
| 正式 CB 空庫 | 以 `--production cb db init` 新建。integrity `ok`；Schema `d2e3f4a5b6c7`；業務表 `accounts`／`allocation_runs`／`brokers`／`cb_trades`／`fifo_allocations`／`import_batches`／`raw_rows`／`reconciliation_issues` 皆為 0。size 106496；SHA256 `F74A3305A931306B15B871250A640DC917BDE3173E92884FE1F5D61DCA35748C` |
| 正式台股庫 | 未重新初始化、未修改。SHA256 `0B55FE7E812B41DC8D0B90AA539A58DD085E99F3ECE5BFB50F4EC46F0DBB373A`；size 143360；mtime 維持 `2026-12-10T10:50:46.8393270Z`。integrity `ok`；Schema `d4e5f6a7b8c9`；`trades=0` |
| 跨產品閘門 | 開發模式 CB 指向正式 CB、台股開發／正式模式指向正式 CB、正式 CB 指向正式 TW，皆 exit 1；其後兩庫雜湊不變 |
| 正式匯入／正式 FIFO／正式報表 | **未**執行。合成驗證僅在 `tmp_path` monkeypatch 正式路徑 |
| Product Candidate | **`39138b3`**（`39138b3700b57be20f0e8ff6929e1dbe38e57864`）— `add：啟用複委託正式 CLI 與正式選單入口` |
| Freeze | **LOCKED** @ `39138b3`；Freeze tip＝`6834cdd` |
| PR／CI | PR [#35](https://github.com/poyu88/trading_report/pull/35) OPEN；Freeze HEAD `6834cdd`；CI [run 48567122492](https://github.com/poyu88/trading_report/actions/runs/48567122492) ruff／pytest SUCCESS；CI pytest **723 passed／9 skipped**／45.67s。未 Merge |
| 唯讀檢查附註 | `trading.db` 主檔雜湊與 mtime 未變；`trading.db-shm` 於唯讀 integrity 檢查後 mtime 更新。未單獨刪除 WAL／SHM |
| PENDING 保留 | VP-TR-009 及既有私人資料驗收維持 PENDING |
| 禁止 | 讀取私人交易；匯入正式交易；執行正式 FIFO；產出正式報表；未授權 Merge |

### 1.126 Production Readiness — Final Acceptance／Merge／Closeout

| 項目 | 結果 |
|---|---|
| Owner 授權 | Owner UAT **PASS**；Final Acceptance **ACCEPTED**；ChatGPT Advisory **PASS WITH NOTES**；ADV-B01 **CLEARED**；Blocking **0**；剩餘 Non-blocking Notes 已接受；正式授權 Merge 與列明檔案移置 |
| Accepted Candidate | **`7928fed`** |
| Freeze tip | **`1107073`** |
| PR HEAD（Merge 前） | **`045a781`**；CI [run 48542543905](https://github.com/poyu88/trading_report/actions/runs/48542543905) SUCCESS |
| 產品碼漂移 | `7928fed` 對 Merge tip 之 `backend`／`tests`／`alembic`／`configs`／`pyproject.toml`／`uv.lock`／`README.md` **零 diff** |
| 目錄移置 | 2 個 input 根目錄樣本 → `input/TEST_ONLY/`；36 個 output 根目錄歷史報表及附屬檔 → `output/uat_historical_preimport/`。移置前後 SHA256／大小／數量一致（38／38）。非 Git tracked；無名稱衝突；未覆蓋、未刪除 |
| 維持原位 | 歷史測試 DB、`tw_dev.db`、`source_archive`（423）、`imported`（5）、唯一來源、備份及既有 Evidence |
| 隔離確認 | `input/` 根目錄可掃描檔 0；`output/` 根目錄歷史報表 0。`TEST_ONLY` 預設掃描排除 |
| 正式空庫 | 唯讀：integrity `ok`；Schema `d4e5f6a7b8c9`；`trades=0`；`fifo_allocations=0`；`allocation_runs=0`。未重新初始化；未單獨刪除 WAL／SHM。`data/complex_brokerage.db` 不存在 |
| Merge | GitHub **merge commit** `3135b91`（`3135b91190ca776f2761b54698bfeb692e0b1520`）；PR [#34](https://github.com/poyu88/trading_report/pull/34) **MERGED** |
| GitHub CI（master／Merge） | **PASS** — [run 48543811643](https://github.com/poyu88/trading_report/actions/runs/48543811643)（ruff／pytest SUCCESS；**716 passed／9 skipped**／62.52s；head `3135b91`） |
| 本機全量 Regression | 本輪結案未重跑；完整套件以 PR／master CI 為準 |
| 正式匯入／正式 FIFO／正式報表 | **未**執行 |
| PENDING 保留 | VP-TR-009 及既有私人資料驗收維持 PENDING，不納入本輪結案條件 |
| Closeout 文件 | **`c613684`** — `doc：完成 Production Readiness Merge 後 Final Closeout 紀錄`；產品碼仍＝Accepted Candidate `7928fed` |
| GitHub CI（master／Closeout docs） | **PASS** — [run 48544195168](https://github.com/poyu88/trading_report/actions/runs/48544195168)（ruff／pytest SUCCESS；**716 passed／9 skipped**／53.12s；head `c613684`） |
| Temporary Artifact Cleanup | 已清理本輪 `20261210_preimport_regression`、`20261210_preimport_ops` 及 pytest 暫存。Backup Root 封存、錯置 Evidence 與歷史資料保留 |
| 禁止 | 新增功能；重審已結案功能；要求 Owner 回傳交易資料或結果 |

### 1.125 Production Readiness — Advisory Final Delta（ADV-B01）

| 項目 | 結果 |
|---|---|
| 基準 | PR #34；前 Candidate `830d106`；前 HEAD `3321638`；CI 48540349087 SUCCESS |
| RED | `tests/test_production_tw_cb_path_gate.py`：**3 failed／3 passed**。失敗原因：開發模式未拒絕 CB reserved 路徑；TW `db init` 對 monkeypatch reserved 路徑回傳 0 並建檔；正式選單選項 2 進入 CB 管理 |
| GREEN | `assert_cli_db_access` 拒絕 `DEFAULT_CB_DB_PATH`；正式選單選項 2 提示複委託正式模式尚未啟用且不進入 CB 管理；開發模式 CB 隔離操作維持 |
| Targeted | `tests/test_production_tw_cb_path_gate.py`＋`test_production_cli_entry.py`＋`test_fr14_stage6_cb_cli.py`＋`test_dev_db_policy.py` → **36 passed**／5.01s；Exit **0** |
| Related | path isolation／apply-batch／CB CLI → **28 passed**／33.15s；Exit **0**。CB isolation／dev policy → **19 passed**／2.36s；Exit **0** |
| Lint | `uv run ruff check .` → Exit **0** |
| 本機全量 Regression | 本 Delta 未重跑（任務指示不無故重跑）；完整套件交由 PR CI |
| Development CR | 實作自檢 **PASS WITH NOTES**（≠ Independent CR）；Notes：歷史樣本仍在 `input/` 根目錄，待 Owner 授權後移入 `TEST_ONLY` |
| Independent Delta CR | **PASS WITH NOTES**；Blocking **0** |
| 正式空庫 | integrity `ok`；`trades=0`；`fifo_allocations=0`；`allocation_runs=0`；CB 正式庫不存在 |
| 正式匯入／正式 FIFO／正式報表 | **未**執行 |
| 目錄處置 | 僅盤點與建議；未搬移或刪除歷史檔 |
| Delta Candidate | **`7928fed`**（`7928fed17c1e11627d1573d58555836245fdd1a8`）— `fix：拒絕台股 CLI 寫入複委託正式路徑` |
| Freeze | **LOCKED** @ `7928fed`；Freeze tip＝`1107073` |
| PR／CI | PR [#34](https://github.com/poyu88/trading_report/pull/34) OPEN；HEAD `1107073`；CI [run 48542293756](https://github.com/poyu88/trading_report/actions/runs/48542293756) ruff／pytest SUCCESS；CI pytest **716 passed／9 skipped**／45.90s。未 Merge |

### 1.124 Production Readiness — Pre-Import Closeout（本任務）

| 項目 | 結果 |
|---|---|
| 基準 | master＠`969076d`；分支 `feature/production-readiness-preimport` |
| RED | `tests/test_production_cli_entry.py`：6 failed／4 passed；失敗原因＝`--production` 尚未存在、正式路徑開發寫入未被拒絕 |
| GREEN | 新增明示 `--production`；非正式模式拒絕正式路徑；正式模式僅允許 `data/trading.db` |
| Targeted | production／dev policy／apply-batch／PR29 相關 → **43 passed**；CR 修正後 `tests/test_production_cli_entry.py` 等 → **35 passed**／30.10s；Exit **0** |
| Lint | `uv run --locked ruff check .` → Exit **0**（CR 修正後工作區與隔離副本皆 Exit **0**） |
| REGRESSION（隔離 Temp Root 副本，無正式 data） | 首次有效隔離：`uv run --locked pytest -q` → **707 passed／9 skipped**／231.79s；Exit **0**。CR 修正後重跑：**709 passed／9 skipped**／227.43s；Exit **0**。Skipped 原因：`PRIVATE_FIXTURE_UNAVAILABLE`（缺私人 fixture；對應既有私人驗收維持 PENDING，非正式需求本輪範圍） |
| CR 修正 | 測試隔離 `TRADING_SOURCE_ARCHIVE_DIR`；僅刪除本輪合成歸檔檔；`db backup` 納入正式路徑閘；`_init_tw_schema` 還原 `TRADING_DB_PATH`；正式模式缺庫不自動初始化；批次 `trace_hint` 含 `--production` |
| 缺庫 RED | `test_production_missing_formal_match_does_not_create_stub` 失敗：正式模式 match 在缺庫時建立 stub（`formal.exists()` 為 True） |
| 缺庫 GREEN | 正式模式非 `db init` 且目標不存在時拒絕；`tests/test_production_cli_entry.py` → **13 passed**／5.01s；Exit **0** |
| 最終 REGRESSION（隔離副本） | `uv run --locked pytest -q` → **710 passed／9 skipped**／207.80s；Exit **0**。Skipped 仍為 `PRIVATE_FIXTURE_UNAVAILABLE` |
| Independent CR | **PASS WITH NOTES**；Blocking **0**。CR-PR-01／02／04／05／07／08／09 **CLEARED**；CR-PR-03／06／10 列為可接受註記。後續 Low：缺庫 match 建 stub 已修；README §3 正式示例改 `--production` |
| Development CR | 實作自檢 **PASS WITH NOTES**（≠ Independent CR）；Notes 同清理採封存複製、歷史測試 DB 仍留於 `data/` 以保留追溯 |
| Product Candidate | **`830d106`**（`830d106a2fefc8eb7169d7084ad9a25079708b54`）— `add：新增正式模式 CLI 並區隔正式空庫入口` |
| Commit／PR／CI | PR [#34](https://github.com/poyu88/trading_report/pull/34) OPEN；tip `256be85`；CI [run 48540056220](https://github.com/poyu88/trading_report/actions/runs/48540056220) ruff／pytest SUCCESS；CI pytest **710 passed／9 skipped**／51.84s。未 Merge |
| 正式匯入／正式 FIFO／正式報表 | **未**執行；空庫維持 `trades=0` |
| 首次隔離失敗 | 排除 `.git` 時 GOLD-CR-04 因 `git ls-files` 失敗 → **1 failed／706 passed／9 skipped**；補上 git metadata 後重跑通過。此失敗屬環境，非業務斷言弱化 |
| 正式空庫 | Alembic head `d4e5f6a7b8c9`；`trades=0`；`fifo_allocations=0`；`allocation_runs=0`；integrity `ok`；支援 CASH／DAY_TRADE／MARGIN |
| 正式 FIFO／正式匯入 | **未**執行 |
| Development CR | 見本輪交付；Independent CR 另列 |

### 1.123 FR-15 — Merge & Final Closeout（母功能）

| 項目 | 結果 |
|---|---|
| Owner 授權日 | 2026-12-10：正式授權 PR #33 Merge、Stage 4 Closeout 及 **FR-15 母功能 Final Closeout**；接受全部 Non-blocking Notes |
| Stage 結案矩陣 | Stage 1＝**CLOSED WITH NOTES**（`12b350b`／`332803c`／§1.110）；Stage 2＝**CLOSED WITH NOTES**（`e17fefa`／`241d485`／§1.114）；Stage 3＝**CLOSED WITH NOTES**（`71484e8`／`8f4bc6f`／`ba30456`／§1.119）；Stage 4＝**CLOSED WITH NOTES**（`02f5dfe`／`99ab467`／§1.122） |
| FR-15 母功能結案 | **CLOSED WITH NOTES**（Stage 1～4 工程交付完成；Notes 保留） |
| 產品契約 | 入庫／FIFO／Finance Projection／A～W 報表／CLI E2E 依 SPEC §9.4；原始資料優先；本金加減法；無效投影不得 Allow Partial 繞過 |
| 正式 Migration／VP-TR-009／永豐 `資買`／`資賣`／融券 | **另案**（未授權；≠ 本結案範圍） |
| 正式 DB | 寫入閘仍拒；**未** Migration／刪除／重建；`tw_dev.db` **未**重建 |
| Closeout 文件 | 與 §1.122 同輪 docs Commit（產品碼仍＝`02f5dfe`） |
| 禁止 | 修改已接受產品碼；重開已結案功能；擴大治理；啟動 VP-TR-009 或其他新功能 |

### 1.122 FR-15 Stage 4 — Merge & Final Closeout

| 項目 | 結果 |
|---|---|
| Owner 授權日 | 2026-12-10：正式授權 PR #33 Merge、合併後驗證及 Stage 4／母功能 Final Closeout；接受全部 Non-blocking Notes；Owner Final Acceptance **ACCEPTED** |
| 基準 | Base `bcb3e76`；PR HEAD／tip＝`e6e8bad`；Freeze tip＝`7e1b658`；Accepted Candidate＝`02f5dfe`；PR CI `48467230356` SUCCESS；tip CI `48467657012` SUCCESS；mergeable **CLEAN**；Blocking **0**；CR-B01 **CLEARED** |
| Development Regression | **708 passed／1 skipped**（Exit 0；與 Independent **分列**） |
| Development Delta | **4 passed**（`test_fr15_stage4_cr_delta.py`；與 Independent **分列**） |
| Independent Regression | **697 passed／9 skipped**（Independent CR 環境；與 Development **分列**） |
| Independent Stage 4 | **9 passed**（Independent 環境；與 Development **分列**） |
| Development／ChatGPT／Independent CR | 均 **PASS WITH NOTES**；CR-B01＝**CLEARED** |
| Owner UAT | **PASS（8／8）**：Preview 29／CASH24／MARGIN5／BUY17／SELL12／利息387／錯誤0；Apply 29＋歸檔；FIFO completed／issues=0／融資不排除；標準 CSV 29；年度2019（明細17／例外0）；個股 per_stock 3＋merged 1；跨重啟 current／completed／29 保留；Detail `交易明細_2026-12-10_12-32-34.xlsx`；最終財務：已結清12／未結清5；智邦 M=387／N=105000／O=6.73%／P=175249／Q=161395／R=−13854／S=−7.91%／T=−19.72%；剩餘 22000／873500／874743 |
| 非 Owner 親測分列 | 現沖／負交割／多片段／異常安全閘＝Development／Independent Evidence（**不**冒稱全部 Owner 親測） |
| Owner Final Acceptance | **ACCEPTED** |
| 歷史 FAIL／Delta Evidence | 原 Candidate `cc910f1`／Freeze `ef0d9dc`／CI `48459407457`；CR-B01 FAIL→Delta `02f5dfe`／`7e1b658`／CI `48467230356` **保留** |
| Merge 方式 | GitHub **merge commit**（**非** Squash／Rebase）；Candidate／Freeze／Remediation 歷史 **保留** |
| PR | [#33](https://github.com/poyu88/trading_report/pull/33) **MERGED** |
| Merge Commit | **`99ab467`** — `Merge pull request #33 from poyu88/feature/fr15-stage4-cli-e2e` |
| Accepted Product Candidate | **`02f5dfe`**（`backend`／`tests`／`pyproject.toml`／`uv.lock`／`alembic`／`configs` vs Merge tip **零 diff**） |
| 本機／遠端 master（Merge 後） | tip＝**`99ab467`**（`git pull --ff-only` 同步） |
| GitHub CI（master／Merge） | **PASS** — [run 48473531231](https://github.com/poyu88/trading_report/actions/runs/48473531231)（ruff／pytest SUCCESS；head `99ab467`） |
| GitHub CI（master／Closeout docs） | **PASS** — [run 48473861741](https://github.com/poyu88/trading_report/actions/runs/48473861741)（tip 含 `a306741`／補登；ruff／pytest SUCCESS） |
| Stage 4 結案 | **CLOSED WITH NOTES** |
| FR-15 母功能 | 見 §1.123＝**CLOSED WITH NOTES** |
| 正式 DB／Migration | 寫入閘仍拒絕 `data/trading.db`；唯讀：`alembic_version` 空；**未** Migration／刪除／重建任何現有 DB；**未**重建 `tw_dev.db` |
| Non-blocking Notes（接受） | 永豐 `資買`／`資賣` GAP；舊開發 DB（如 `tw_dev.db`）Schema 不相容須換隔離庫；FIFO Preview／選單英文狀態碼；stderr 中文說明分層；現沖／負交割／多片段／異常閘非本輪 Owner 親測；正式 Migration／VP-TR-009 未授權 |
| Evidence（保留） | `data/uat/fr15_stage4_cli_e2e/owner_final_uat/`（含 `owner_uat.db`／READY／settings）；`output/uat_fr15_stage4_owner_final/`（含最終 Detail `交易明細_2026-12-10_12-32-34.xlsx`／年度／個股／CSV）；Agent `stage4_e2e.db`／`private_e2e` **保留**；Stage1～3 Owner UAT **保留**；私人樣本不入 Git |
| Temporary Artifact Cleanup | **保留**：Owner UAT DB／報表／READY／Agent Evidence。**清理**：本輪 `%TEMP%\pytest-of-billh`。**未清理**：正式 DB／Downloads／歷史私人備份／他專案／`tw_dev.db` |
| Closeout 文件 Commit | **`19b9f80`** — `doc：完成 FR-15 Stage4／母功能 Merge 後 Final Closeout 紀錄`（僅 docs；產品碼仍＝`02f5dfe`） |
| master tip（Closeout 後） | **≥ `a306741`**（Closeout `19b9f80`；補登 tip `a306741`；≠ Merge `99ab467`；後續純文件 tip 前進不改寫上列不可變 SHA） |
| 禁止 | 修改已接受產品碼；重開已結案功能；擴大治理；正式 Migration；重建 `tw_dev.db`；啟動 VP-TR-009／其他新功能 |

### 1.121 FR-15 Stage 4 — ChatGPT CR Delta（CR-B01 JSON stdout）

| 項目 | 結果 |
|---|---|
| Owner／ChatGPT | CR **DELTA REQUIRED**；Blocking **1**＝CR-B01；原 Candidate／Evidence **保留** |
| 基準 | PR [#33](https://github.com/poyu88/trading_report/pull/33)；Candidate `cc910f1`／Freeze `ef0d9dc`／tip `761ec8f`／CI `48459407457` SUCCESS |
| CR-B01 | `_cmd_match` stdout **僅**完整 JSON（`json.loads(stdout)`）；中文說明改 stderr；有 MARGIN 且未排除才說「本帳戶融資已納入」；無 MARGIN 不誤稱 |
| 附帶 | 互動 FIFO 摘要僅在實際歷史排除 Issue 時顯示相關說明；舊 Schema CLI import／match 拒絕且 DB SHA 不變 |
| RED | `tests/test_fr15_stage4_cr_delta.py`：`JSONDecodeError Extra data`（stdout 夾中文） |
| GREEN | Delta **4 passed**；Stage4 E2E／Stage1 menu 相關 **11 passed** 焦點 |
| Targeted | `pytest tests/test_fr15_stage4_cr_delta.py tests/test_fr15_stage4_cli_e2e.py -q` → 焦點通過 |
| Lint | `ruff check .` Exit **0** |
| REGRESSION | `pytest -q` → **708 passed／1 skipped**／141.62s；Exit **0** |
| Development CR | **PASS WITH NOTES**（≠ ChatGPT Delta Review）；Notes：stderr 中文僅在有 MARGIN／歷史排除時；Baseline 私人 E2E 不重跑 |
| Delta Candidate | **`02f5dfe`**（`02f5dfee377fe9676338d7f7d10f051b76431b27`）— `fix：修正 FR-15 Stage4 ChatGPT CR-B01 JSON stdout` |
| Freeze | **LOCKED** @ `02f5dfe`；Freeze tip＝`7e1b658` |
| GitHub CI | **PASS** — [run 48467230356](https://github.com/poyu88/trading_report/actions/runs/48467230356)（ruff／pytest SUCCESS；head `7e1b658`） |
| 原 Candidate／FAIL | **`cc910f1`／`ef0d9dc`／`761ec8f`／CI 48459407457 保留** |
| 禁止 | （原輪）Merge；正式 Migration；宣告母功能結案；改寫歷史 |
| Gate | 原輪 **STOP — AWAITING CHATGPT DELTA REVIEW** → Closeout §1.122／§1.123 |

### 1.120 FR-15 Stage 4 — CLI Integration／End-to-End Validation

| 項目 | 結果 |
|---|---|
| Owner 授權 | 2026-12-10：Stage 4 CLI／E2E；接受 Stage 1～3 CLOSED WITH NOTES；**不**授權 Merge／正式 Migration／母功能結案／Stage 以外功能 |
| 基準 | master＠`bcb3e76`；分支 `feature/fr15-stage4-cli-e2e` |
| Baseline（私人 29 筆；隔離空 DB） | Preview／Apply／FIFO／export／Detail／Annual／Stock per_stock＋merged／Allow Partial 產檔；重啟後 29 筆＋有效 Run 保留；`margin_excluded_count=0`；利息 387；智邦 M／N／O／P／Q／R／S／T 全對；剩餘 22000／873500／874743 |
| Baseline 缺陷 | 非互動 Preview 仍印 raw `trade_type={...}`（互動已有繁中）；既有 `tw_dev.db` 無 MARGIN CHECK／無 alembic_version → 需明確不相容提示 |
| Conditional 修正 | `format_trade_type_counts_line`；非互動 Preview 繁中分類；`schema_compat.assert_tw_db_schema_compatible`（`TW_SCHEMA_INCOMPATIBLE`；不自動 Migration）；import apply／match fifo／`ensure_dev_tw_db` 掛閘；FIFO 中文說明見 §1.121（stdout 純 JSON） |
| RED | `tests/test_fr15_stage4_cli_e2e.py` 初收集失敗（缺 `schema_compat`）→ 斷言失敗（detail 非守恆測資）→ GREEN |
| GREEN | Stage4 合成 CLI E2E **5 passed**；schema 閘接受／拒絕；無效投影 Allow Partial 仍擋 |
| Targeted | `pytest tests/test_fr15_stage4_cli_e2e.py -q` → **5 passed** |
| Lint | `ruff check .` Exit **0** |
| REGRESSION | `pytest -q` → **704 passed／1 skipped**／129.45s；Exit **0** |
| Development CR | **PASS WITH NOTES**（≠ ChatGPT／Independent CR） |
| Notes（Non-blocking） | `tw_dev.db` 現況不相容（Owner 應改用隔離 Stage4 DB；勿擅自 Migration）；私人樣本／UAT 路徑 gitignore 不入 Git；混合年度摘要 180180…屬 Stage3 合成 Evidence（私人全年摘要另列）；負交割／多片段／Profile 沿用既有 Stage2／3 測；未新增主選單 |
| Blocking | **0** |
| Evidence（保留；不入 Git） | `data/uat/fr15_stage4_cli_e2e/`；`output/uat_fr15_stage4/private_e2e/`（含 verify／Excel）；`OWNER_UAT_READY.md` |
| 正式 DB | 寫入閘仍拒；**未** Migration |
| Temporary Artifact | 保留 UAT DB／報表／READY；pytest temp 可重建；未清正式／Downloads／歷史私人備份 |
| Product Candidate | **`cc910f1`**（`cc910f14d52ddd371d9f73b69288f6ae1ecf797e`）— `add：完成 FR-15 Stage4 CLI 整合與 Schema 相容閘` |
| Freeze | **LOCKED** @ `cc910f1`；Freeze tip＝`ef0d9dc` |
| PR | [#33](https://github.com/poyu88/trading_report/pull/33)（其後 **MERGED**；見 §1.122） |
| GitHub CI | **PASS** — [run 48459407457](https://github.com/poyu88/trading_report/actions/runs/48459407457)（ruff／pytest SUCCESS；head `ef0d9dc`） |
| 禁止 | （原輪）Merge；正式 Migration；宣告 FR-15 母功能結案；VP-TR-009／永豐未知縮寫／融券 |
| Gate | 原輪 **STOP — AWAITING CHATGPT CODE REVIEW** → Delta §1.121 → Closeout §1.122／§1.123 |

### 1.119 FR-15 Stage 3 — Merge & Final Closeout

| 項目 | 結果 |
|---|---|
| Owner 授權日 | 2026-12-10：正式授權 PR #32 Merge、合併後驗證及 Final Closeout；接受全部 Non-blocking Notes；Owner Final Acceptance **ACCEPTED** |
| 基準 | Base `a1042b8`；PR HEAD／tip＝`8bb4848`；Freeze tip＝`00e83a4`；Accepted Candidate＝`71484e8`；財務修正 Candidate＝`8f4bc6f`；PR CI `48454671263` SUCCESS；tip CI `48454879385` SUCCESS；mergeable **CLEAN**；Blocking **0** |
| Development Regression | **696 passed／1 skipped**（Exit 0；欄位語意 Delta 本機；與 Independent **分列**） |
| Independent Regression | **677 passed／9 skipped**（Independent CR 環境；與 Development **分列**；不得混稱） |
| Development Follow-up | **11 passed**（測資去私人化；`test_fr15_stage3_uat_column_delta.py`） |
| Independent Delta | **26 passed**（Independent Delta 環境；與 Development **分列**） |
| Development／ChatGPT／Independent／Independent Delta CR | 均 **PASS WITH NOTES**；CR-B01／B02＝**CLEARED** |
| Owner UAT／Retest／FA | Owner UAT Column／Retest **PASS**；Final Acceptance **ACCEPTED**（精確數值與跨報表驗證依 Owner UAT、Development 及 Independent Evidence **分列**；不冒稱全部均為 Owner 親測） |
| Owner 接受契約摘要 | 智邦：M=387／N=105000／O=6.73%／P=175249／Q=161395／R=−13854／S=−7.91%／T=−19.72%；剩餘 22000／成交價金 873500／含費用庫存 874743；混合年度摘要 180180／199520／19340／10.73%；合法負交割 S=−50.35%／T=−125.69%；CASH／DAY_TRADE／MARGIN 共用 A～W；無效投影不得 Allow Partial 繞過 |
| 歷史 FAIL／Delta Evidence | 原 Candidate `75474e9`／Freeze `74512cb`／CI `48440961740`／ChatGPT CR **FAIL**；Delta `2daf321`／`1a8362b`／CI `48447666773`；UAT 欄位 `8f4bc6f`／`7abc7df`／CI `48453647463`；測資 Follow-up `71484e8`／`00e83a4`／CI `48454671263` **保留**（未改寫 Git 歷史；舊財務語意報表不混稱最終驗收） |
| Merge 方式 | GitHub **merge commit**（**非** Squash／Rebase）；Candidate／Freeze／Remediation 歷史 **保留** |
| PR | [#32](https://github.com/poyu88/trading_report/pull/32) **MERGED** |
| Merge Commit | **`ba30456`** — `Merge pull request #32 from poyu88/feature/fr15-stage3-margin-excel-reports` |
| Accepted Product Candidate | **`71484e8`**（財務產品碼＝`8f4bc6f`；`backend`／`tests`／`pyproject.toml`／`uv.lock`／`alembic`／`configs` vs Merge tip **零 diff**；`backend` vs `8f4bc6f` **零 diff**） |
| 本機／遠端 master（Merge 後） | tip＝**`ba30456`**（`git pull --ff-only` 同步） |
| GitHub CI（master／Merge） | **PASS** — [run 48456388359](https://github.com/poyu88/trading_report/actions/runs/48456388359)（ruff／pytest SUCCESS；head `ba30456`） |
| GitHub CI（master／Closeout docs） | **PASS** — [run 48456679488](https://github.com/poyu88/trading_report/actions/runs/48456679488)（`bb10718`）；最終 tip CI [run 48457044597](https://github.com/poyu88/trading_report/actions/runs/48457044597)（`947cc34`；ruff／pytest SUCCESS） |
| Owner Final Acceptance | **ACCEPTED** |
| Stage 3 結案 | **CLOSED WITH NOTES** |
| FR-15 母功能 | **尚未完成**（Stage 4 等**未授權**；≠ 宣告母功能 CLOSED） |
| 正式 DB／Migration | 寫入閘門仍拒絕 `data/trading.db`；唯讀核對：現有正式庫 **無**可用 `alembic_version` 列、trades CHECK **無** `MARGIN`；**未**執行正式 Migration |
| SPEC §6 | Closeout 修正殘留「Stage 3 前仍拒絕」文案，對齊最終 §9.4.3；**不**改產品碼 |
| Non-blocking Notes（接受） | 測資曾含私人樣貌（Follow-up `71484e8` 已改合成）；舊財務語意／歷史 FAIL Evidence 保留不混稱；報酬率顯示格式；Writer 零重算／無新欄；測試環境差異（Development／Independent skipped 數分列）；正式 Migration 未授權；個股／混合摘要部分依 Development／Independent Evidence；永豐 `資買` GAP（既有）；Stage 4 未授權 |
| Evidence（保留） | `data/uat/fr15_stage3_owner_uat/`（含 `owner_uat.db`／READY／anomaly／archive）；`data/uat/fr15_stage3_offline/`；`output/uat_fr15_stage3_owner/`（含 `final_retest/`）；`output/uat_fr15_stage3/`（歷史／舊語意）；Stage2 來源 UAT **保留**；私人樣本不入 Git |
| Temporary Artifact Cleanup | **保留**：Owner UAT／Retest 報表／DB／READY／anomaly／歷史 Excel Evidence。**清理**：本輪可重建 `%TEMP%\pytest-of-billh`（2026-12-10）。**未清理**：正式 DB／Downloads／歷史私人備份／他專案／Stage1～2 Owner UAT |
| Closeout 文件 Commit | **`0e96e9c`** — `doc：完成 FR-15 Stage3 Merge 後 Final Closeout 紀錄`（僅 docs；產品碼仍＝`71484e8`／`8f4bc6f`） |
| master tip（Closeout 後） | **≥ `947cc34`**（Closeout `0e96e9c`；補登 tip `bb10718`／`947cc34`；≠ Merge `ba30456`；後續純文件 tip 前進不改寫上列不可變 SHA） |
| 禁止 | 修改已接受產品碼；重開已結案功能；擴大治理；**啟動 Stage 4** |

### 1.118 FR-15 Stage 3 — UAT Delta Review Follow-up（測資去私人化）

| 項目 | 結果 |
|---|---|
| Owner／ChatGPT | UAT Delta 財務 **PASS WITH NOTES**；Blocking 0；唯一待辦＝測資去私人樣貌 |
| 基準 | Candidate **`8f4bc6f`**／Freeze **`7abc7df`**／tip **`b50c5f6`**／CI `48453647463`（**保留**） |
| 變更 | **僅** `tests/test_fr15_stage3_uat_column_delta.py`：獨立合成預期；補 CASH／DAY_TRADE／MARGIN Excel 讀回；Detail／Annual／Stock 共用語意；**不改產品碼** |
| Targeted | `pytest tests/test_fr15_stage3_uat_column_delta.py -q` → **11 passed** |
| Follow-up Candidate | **`71484e8`** — `test：Stage3 UAT Delta 測資去私人化並補三類讀回`（僅 tests／TDD_STATUS；產品碼零 diff vs `8f4bc6f`） |
| Freeze | **LOCKED** @ `71484e8`；Freeze tip＝`00e83a4` |
| PR | [#32](https://github.com/poyu88/trading_report/pull/32)（其後 **MERGED**；見 §1.119） |
| GitHub CI | **PASS** — [run 48454671263](https://github.com/poyu88/trading_report/actions/runs/48454671263)（ruff／pytest SUCCESS） |
| 禁止 | （原輪）Merge；Stage 4；改寫歷史；改產品碼 |
| Gate | 原輪 **STOP — AWAITING CHATGPT DELTA CONFIRMATION** → Closeout §1.119 |

### 1.117 FR-15 Stage 3 — Owner UAT Column Semantics Delta

| 項目 | 結果 |
|---|---|
| Owner 授權 | 2026-12-10：UAT 發現 P／Q／S／T／O 語意須修正；維持 A～W；不新增欄 |
| 基準 | PR [#32](https://github.com/poyu88/trading_report/pull/32)；Delta Candidate `2daf321`／Freeze `1a8362b`／tip `e9e1573`（CR Evidence **保留**） |
| 契約 | P／Q＝成交價金±費用；R＝Q−P＝`settlement_pnl`；S＝R÷P；T＝R÷(P−N)；O＝利息÷N÷天×365（天＝賣−買−1）；交叉驗證 P−N／Q−N；**共用**於 CASH／DAY_TRADE／MARGIN |
| 測試 | `tests/test_fr15_stage3_uat_column_delta.py`；既有 Stage3 測對齊新語意 |
| Targeted | Stage3 相關 → **23 passed**（UAT column＋既有 Stage3；後續 Follow-up 見 §1.118） |
| Lint | `ruff check .` Exit **0** |
| REGRESSION | `pytest -q` → **696 passed／1 skipped**／112.62s；Exit **0** |
| 私人 UAT 對照（不入公開測） | 智邦：M=387／N=105000／O=6.73%／P=175249／Q=161395／R=−13854／S=−7.91%／T=−19.72%；剩餘 22000／873500／874743 |
| Development CR | **PASS WITH NOTES**；ChatGPT UAT Delta：**PASS WITH NOTES**（財務 Blocking 0） |
| UAT Column Candidate | **`8f4bc6f`**（`8f4bc6f55415efb6ac0b93772405c7f15ac8443b`）— `fix：修正 FR-15 Stage3 報表 P／Q／S／T／O 欄位語意` |
| Freeze | **LOCKED** @ `8f4bc6f`；Freeze tip＝`7abc7df`；CI tip＝`b50c5f6` |
| PR | [#32](https://github.com/poyu88/trading_report/pull/32) OPEN |
| GitHub CI | **PASS** — [run 48453647463](https://github.com/poyu88/trading_report/actions/runs/48453647463)（ruff／pytest SUCCESS） |
| 禁止 | Merge；Stage 4；正式 DB；改寫歷史 |
| Gate | 原輪 **STOP — AWAITING CHATGPT DELTA REVIEW** → Follow-up §1.118 |

### 1.116 FR-15 Stage 3 — ChatGPT CR Delta Remediation

| 項目 | 結果 |
|---|---|
| Owner 授權 | 2026-12-10：ChatGPT CR FAIL（Blocking 2）Delta；保留原 Candidate／FAIL Evidence |
| 基準 | PR [#32](https://github.com/poyu88/trading_report/pull/32)；原 Candidate **`75474e9`**；Freeze **`74512cb`**；tip **`4ce7879`**；CI `48440961740` SUCCESS（歷史保留） |
| ChatGPT CR | **FAIL**；CR-B01 Run 狀態閘；CR-B02 實際交割基礎 |
| CR-B01 | Annual／Stock 改呼叫 `ensure_run_usable_for_margin_reports`→`assert_run_usable_for_margin_finance`；`completed_with_issues`／`running`／Stage1 舊 Run 三報表皆擋；`allow_partial` 不可繞過 |
| CR-B02 | 驗證 CASH／DAY_TRADE `compute_cost`／`compute_income` 與來源交割淨額等價（完整／多片段／正負號）→ **一致，沿用既有計算**；不另建計算器；**不**重寫現股契約 |
| 測試 | `tests/test_fr15_stage3_cr_delta.py`；混合摘要讀回投入 132180／回收 151520／損益 19340／14.63%；移除自我比較斷言 |
| Targeted | Stage3＋Delta → **15 passed** |
| Lint | `ruff check .` Exit **0** |
| REGRESSION | `pytest -q` → **688 passed／1 skipped**／132.36s；Exit **0** |
| Development CR | **PASS WITH NOTES**（≠ ChatGPT Delta Review） |
| Delta Candidate | **`2daf321`**（`2daf3219d1f7d28c726ccbd21c0076cd0b2f628b`）— `fix：修正 FR-15 Stage3 ChatGPT CR-B01／B02 Delta` |
| Delta Freeze | **LOCKED** @ `2daf321`；Freeze tip＝`1a8362b`（Tip 僅允許純文件 Freeze／PR／CI 紀錄） |
| PR | [#32](https://github.com/poyu88/trading_report/pull/32) OPEN；head＝`1a8362b` |
| GitHub CI（Delta） | **PASS** — [run 48447666773](https://github.com/poyu88/trading_report/actions/runs/48447666773)（ruff／pytest SUCCESS） |
| 原 Candidate／FAIL | **`75474e9`／`74512cb`／`4ce7879`／CI 48440961740 保留** |
| 禁止 | Merge；Stage 4；正式 DB；改寫歷史 |
| Gate | **STOP — AWAITING CHATGPT DELTA REVIEW** |

### 1.115 FR-15 Stage 3 — Excel Report Integration

| 項目 | 結果 |
|---|---|
| Owner 授權 | 2026-12-10：Stage 3 報表整合；接受 Stage 1／2 CLOSED WITH NOTES |
| 基準 | master＠`a1042b8`；分支 `feature/fr15-stage3-margin-excel-reports` |
| 契約 | SPEC §9.4.3；共用 A～W；重用 Stage 2 Projection；Writer 不重算；有效投影解鎖暫時閘 |
| 模組 | `margin_report_integration.py`；`margin_safety` 閘門演進；`detail_projector` overlay；`report`／`annual`／`stock` 服務整合；FIFO／CLI 歷史 Stage1 文案 |
| 測試 | `tests/test_fr15_stage3_margin_excel_reports.py`（閘門／Excel 讀回／負交割／混合／未結清／as-of／個股 layout）；既有 Stage1／2 閘門斷言改對齊 Stage 3 |
| RED | 同輪：先寫合成測＋閘門契約；失敗＝暫時閘／缺 overlay（業務尚未滿足） |
| GREEN | 有效投影解鎖；無效投影＋`allow_partial` 仍擋；E＝融資；P／Q／R／S／N 覆寫；未結清維持成交價金成本 |
| Targeted | Stage3＋相關閘門 → **10 passed**（本輪） |
| Lint | `uv run --locked ruff check .` → Exit **0** |
| REGRESSION | `uv run --locked pytest -q` → **681 passed／1 skipped**／108.83s；Exit **0** |
| 私人離線核對 | UAT 副本 `data/uat/fr15_stage3_offline/owner_uat_copy.db`（自 Stage2 Owner UAT 複製；**不入 Git**）；Detail：2345 已結清 P=70249／Q=56395／R=−13854／S=−0.1972／N=105000／利息 387；未結清成本＝成交價金口徑；Annual 2019／Stock 2345 merged 可產檔 → **PASS WITH NOTES**（私人金額不入公開測） |
| Development CR | **PASS WITH NOTES**（≠ Independent／ChatGPT CR）；Notes：私人驗收僅離線副本；Writer 零重算；無新 Excel 欄 |
| Product Candidate | **`75474e9`**（`75474e914c3ad3d142bac051e882968a19dfc129`）— `add：完成 FR-15 Stage3 融資 Excel 報表整合`（17 檔；不含 data／input／output） |
| Candidate Freeze | **LOCKED** @ `75474e9`；Freeze tip＝`74512cb`（Tip 僅允許純文件 Freeze／CR／PR 紀錄；不含業務碼變更） |
| PR | [#32](https://github.com/poyu88/trading_report/pull/32) OPEN；head＝`74512cb`（其後 tip／Delta 前進；原 FAIL Evidence **保留**） |
| GitHub CI | **PASS** — [run 48440961740](https://github.com/poyu88/trading_report/actions/runs/48440961740)（ruff／pytest SUCCESS；原 Candidate 輪） |
| ChatGPT CR | **FAIL**（Blocking 2）→ Delta 見 §1.116 |
| 欄位變更 | **無新欄**；E／N／P／Q／R／S 語意增量（MARGIN）；T 仍空白 |
| 閘門矩陣 | 無 MARGIN→放行；有效投影→Detail／Annual／Stock 可產檔；無效投影→`MARGIN_FINANCE_PROJECTION_INVALID`；`allow_partial` **不可**繞過 |
| 非範圍 | Merge／Stage 4／正式 Migration／標準 CSV 變更 |
| Evidence | `output/uat_fr15_stage3/`；UAT 副本；公開合成測；私人樣本不入 Git |
| 禁止 | Merge；Stage 4；正式 DB／Migration；改寫 Git 歷史 |
| Gate | 原輪 **STOP — AWAITING CHATGPT CODE REVIEW**（已 FAIL；後續 Delta） |

### 1.114 FR-15 Stage 2 — Merge & Final Closeout

| 項目 | 結果 |
|---|---|
| Owner 授權日 | 2026-12-10：正式授權 PR #31 Merge、合併後驗證及 Final Closeout；接受全部 Non-blocking Notes |
| 基準 | Base `40f30e2`；PR HEAD／Freeze tip＝`bcfa231`（Freeze 登錄 `15e6f19`）；Accepted Candidate＝`e17fefa`；PR CI `48340918397` SUCCESS；mergeable **CLEAN**；Blocking **0** |
| Development Regression | **673 passed／1 skipped**（Exit 0；Final Delta 本機；與 Independent **分列**） |
| Independent Regression | **662 passed／9 skipped**（Independent CR 環境；與 Development **分列**；不得混稱） |
| Development／ChatGPT／Independent CR | 均 **PASS WITH NOTES**；CR-B01～B04＝**CLEARED** |
| 歷史 FAIL／Delta Evidence | 原 Candidate `1816707`／Freeze `efa8274`／ChatGPT FAIL；Delta `0c0c8cf`／`c22cdc0`；Final Delta `e17fefa`／`15e6f19` **保留**（未改寫 Git 歷史） |
| Merge 方式 | GitHub **merge commit**（**非** Squash／Rebase）；Candidate／Freeze／Remediation 歷史 **保留** |
| PR | [#31](https://github.com/poyu88/trading_report/pull/31) **MERGED** |
| Merge Commit | **`241d485`** — `Merge pull request #31 from poyu88/feature/fr15-stage2-margin-fifo-finance` |
| Accepted Product Candidate | **`e17fefa`**（master ancestor；`backend`／`tests`／`pyproject.toml`／`uv.lock`／`alembic`／`configs` vs Merge tip **零 diff**） |
| 本機／遠端 master（Merge 後） | tip＝**`241d485`**（`git pull --ff-only` 同步） |
| GitHub CI（master／Merge） | **PASS** — [run 48437620692](https://github.com/poyu88/trading_report/actions/runs/48437620692)（ruff／pytest SUCCESS；head `241d485`） |
| GitHub CI（master／Closeout docs） | **PASS** — [run 48437798865](https://github.com/poyu88/trading_report/actions/runs/48437798865)（tip 含 `cfc400b`／補登；ruff／pytest SUCCESS） |
| Owner UAT | **PASS WITH NOTES**：Stage1 舊 Run 拒用且 Evidence 保留；FIFO 重配 `87c96300-3664-4bd7-959f-29069c63b64f` completed／issues 0；Projection valid；智邦 1000／margin 105000／delivery 70000／投入 70249／回收 56395／損益 −13854／利息 387／報酬率 −19.72%；剩餘 22000／gross 873500／margin 524000／delivery 349500／交割投入 350743；買入成交價金守恆差 0；合成負交割償還 60000／損益 −50400／報酬率 −125.69%／本金差 0；年度報表完整＋Allow Partial 均擋；個股報表依 Independent CR 證據（非本輪 Owner 親測） |
| Owner Final Acceptance | **ACCEPTED** |
| Stage 2 結案 | **CLOSED WITH NOTES** |
| FR-15 母功能 | **尚未完成**（Stage 3 等**未授權**；≠ 宣告母功能 CLOSED） |
| 正式 DB／Migration | 寫入閘門仍拒絕 `data/trading.db`；唯讀核對：現有正式庫 **無**可用 `alembic_version` 列、trades CHECK **無** `MARGIN`；**未**執行正式 Migration |
| Non-blocking Notes（接受） | 舊報表閘及 FIFO 提示文案；買入負交割未裁示；永豐 `資買` GAP；報酬率顯示格式；測試環境差異；Owner UAT DB 已存在較新 Run；個股報表非本輪 Owner 親測；正式 Migration 未授權 |
| Evidence（保留） | `data/uat/fr15_stage2_owner_uat/`（含 `owner_uat.db`）；`output/uat_fr15_stage2_owner/`；Stage1 來源 DB 未改；臨時驗收腳本／READY 於 `_temp/.../20261209_fr15_stage2_owner_uat_prep/`（可重建說明另保留於 UAT 目錄）；私人樣本不入 Git |
| Temporary Artifact Cleanup | **保留**：Owner UAT DB／匯出／財務 CSV／必要 Evidence／READY。**清理**：本輪可重建 `_temp/.../20261209_fr15_stage2*` 內 pytest 日誌、private_verify disposable DB、smoke 用可重建中間檔（見 Closeout 執行）。**未清理**：正式 DB／Downloads／歷史私人備份／他專案／Stage1 Owner UAT |
| Closeout 文件 Commit | **`84b0145`** — `doc：完成 FR-15 Stage2 Merge 後 Final Closeout 紀錄`（僅 docs；產品碼仍＝`e17fefa`） |
| master tip（Closeout 後） | **≥ `cfc400b`**（Closeout `84b0145`；補登 tip `cfc400b`；≠ Merge `241d485`；後續純文件 tip 前進不改寫上列不可變 SHA） |
| 禁止 | 修改已接受產品碼；重開已結案功能；擴大治理；**啟動 Stage 3** |

### 1.113 FR-15 Stage 2 — Final Delta（Owner 負交割裁示＋B03 缺口）

| 項目 | 結果 |
|---|---|
| Owner 授權 | 2026-12-09：Final Delta；允許合法負賣出交割；保留全部歷史 Evidence；不 Merge／不進 Stage 3 |
| 基準 | PR [#31](https://github.com/poyu88/trading_report/pull/31)；Delta Candidate **`0c0c8cf`**；Freeze **`c22cdc0`**；tip **`a0ecaac`**；CI `48336249487` SUCCESS；ChatGPT Delta：B01／B02 CLEARED；B04 PASS WITH NOTES；B03 缺口 |
| RED／GREEN | `tests/test_fr15_stage2_final_delta.py`；`compute_sell_repay` 支援負交割；unsold None vs `[]`；remaining `diagnostic_only`；Run 狀態閘；公開測去私人數值／去 `or True` |
| Owner 合成案例 | 買 100000／交割投入 40100（費 100）／融資本金 60000；賣 50000／費稅息 300／交割 −10300 → 償還 60000／差 0／損益 −50400／報酬率 −125.69%；不因負交割 Blocking |
| REGRESSION | `uv run --locked pytest -q` → **673 passed／1 skipped**／122.60s；Exit **0**；`ruff check .` Exit **0** |
| Development CR | **PASS WITH NOTES**（見下） |
| Final Delta Candidate | **`e17fefa`**（`e17fefacedd5412d30e5767e6e59c318b5004dc0`） |
| Freeze tip | **`15e6f19`** |
| 歷史保留 | `1816707`／`efa8274`／`0c0c8cf`／`c22cdc0`／ChatGPT FAIL／Delta Evidence **不刪不改寫** |
| 非範圍 | （當下）Merge／Stage 3／Excel 解鎖／正式 Migration／重寫 FIFO／本金比例 — Merge／Closeout 見 §1.114 |
| Evidence | Temp `…\_temp\trading_report\20261209_fr15_stage2_final_delta\`（若產出）；私人樣本不入 Git |
| ChatGPT／Independent | Final Delta 後均 **PASS WITH NOTES**；CR-B01～B04 **CLEARED**（結案見 §1.114） |

**Development CR（PASS WITH NOTES）**

| ID | 判定 | 說明 |
|---|---|---|
| FD-01 | PASS | 合法負賣出交割：償還／損益／報酬率符合 Owner 裁示；不以 abs |
| FD-02 | PASS | 零交割合法；負交割但負償還本金仍 `MARGIN_NEGATIVE_PRINCIPAL` |
| FD-03 | PASS | unsold=None 略過；明確 `[]`／不一致含 0 股／缺 lot → mismatch；blocking remaining＝diagnostic |
| FD-04 | PASS | `completed_with_issues`／`running` → `MARGIN_RUN_STATUS_NOT_USABLE` |
| FD-05 | PASS | 多片段金額＋剩餘本金斷言；公開測已換真正合成數值 |
| CR-N01 | NOTE | 買入負交割語意仍未裁示 → 維持 `MARGIN_SETTLEMENT_SIGN_ANOMALY` |
| CR-N02 | NOTE | 報表閘文案仍含 Stage 1 用語；行為正確 |

### 1.112 FR-15 Stage 2 — ChatGPT CR Delta Remediation（CR-B01～B04）

| 項目 | 結果 |
|---|---|
| Owner 授權 | 2026-12-09：Delta Remediation；保留原 Candidate／FAIL Evidence；不重寫 FIFO；不 Merge；不進 Stage 3 |
| 基準 | PR [#31](https://github.com/poyu88/trading_report/pull/31)；原 Candidate **`1816707`**；Freeze **`efa8274`**；CI `48333001988` SUCCESS；ChatGPT CR **FAIL**（Blocking 4） |
| RED | `tests/test_fr15_stage2_cr_delta.py` 重現：B01 部分賣出＋剩餘庫存誤判價金超容差；B02 僅單結清填損益；B03 未配對／正負號／交叉；B04 Stage1 排除 Run／服務整合 |
| GREEN | `margin_finance.py`：TRUNC 納入殘量；逐片段 buy_input／sell_recovery／settlement_pnl／own_capital_return_rate；未配對賣出／unsold／blocking 清空 fragments；`margin_finance_service.py` 唯讀 DB→Projection＋Stage1 排除閘（指紋＝`RawRow.row_index`） |
| REGRESSION | `uv run --locked pytest -q` → **665 passed／1 skipped**／123.67s；Exit **0**；`ruff check .` Exit **0** |
| 私人樣本（隔離副本） | 29／MARGIN 5；Stage1 排除 Run → `MARGIN_STAGE1_EXCLUSION_RUN_REQUIRES_REMATCH`（Evidence 仍在）；重配後 proj valid；智邦片段 margin 105000／delivery 70000／buy_input 70249／sell_recovery 56395／pnl −13854／interest 387；剩餘 3 批 qty 22000／gross 873500／交割投入 350743；報表閘仍擋 |
| Development CR | **PASS WITH NOTES**（見下） |
| Delta Candidate | **`0c0c8cf`**（`0c0c8cf2d57fd2feded588e2952266cc8e910f47`） |
| Freeze tip | **`c22cdc0`**（Freeze 登錄 `db9a724`；補登 tip `c22cdc0`；未改寫歷史） |
| 歷史保留 | 原 Candidate `1816707`／Freeze `efa8274`／ChatGPT FAIL **不刪不改寫** |
| 非範圍 | Merge／Stage 3／Excel 解鎖／正式 Migration／重寫 FIFO |
| Evidence | Temp `…\_temp\trading_report\20261209_fr15_stage2_delta\`；私人樣本不入 Git |

**Development CR（PASS WITH NOTES）**

| ID | 判定 | 說明 |
|---|---|---|
| CR-B01 | PASS | 部分賣出＋剩餘庫存：價金分割含殘量；不再誤判 `AMOUNT_CONSERVATION_OUT_OF_TOLERANCE` |
| CR-B02 | PASS | 可唯一確定本金之片段均填交割投入／回收／損益／報酬率；與來源守恆；不把整筆淨收付當第一片段 |
| CR-B03 | PASS | 未配對賣出／本金超額／交割正負號／來源異常 → Issue；blocking 清空 fragments；不以 abs 平帳 |
| CR-B04 | PASS | Stage1 排除 Run 要求重配且保留 Evidence；`project_margin_finance_for_account` 唯讀可用；報表閘仍擋 |
| CR-N01 | NOTE | （原）賣出負交割未裁示 — **已由 §1.113 Owner 裁示／Final Delta 修正**；史保留 |
| CR-N02 | NOTE | 永豐 `資買` GAP；正式 Migration 未做；Excel 解鎖屬 Stage 3 |
| CR-N03 | NOTE | 報表閘錯誤文案仍含 Stage 1 用語；行為正確，文案潤飾可後續 |

### 1.111 FR-15 Stage 2 — FIFO Adapter／MARGIN Finance Projection

| 項目 | 結果 |
|---|---|
| Owner 授權 | 2026-12-09：Stage 2 FIFO Adapter／本金投影；接受 Stage 1 CLOSED WITH NOTES |
| 基準 | master＠`40f30e2` |
| RED／GREEN | `tests/test_fr15_stage2_margin_fifo_finance.py`；MARGIN→`_run_cash_group`；`margin_finance` 本金公式／分配／交叉驗證；Preview 融資筆數；報表閘仍擋 |
| 既有測試調整 | Stage 1 skip／排除 Warning 斷言改為配對行為（史保留於 §1.107～1.110） |
| REGRESSION | `uv run --locked pytest -q` → **659 passed／1 skipped**／118.42s；Exit **0**；`ruff check .` Exit **0** |
| 私人樣本 | 29 筆；MARGIN 5；智邦配對 1000／交割 70249⇄56395／損益 −13854／利息 387；融資本金＝償還 105000 差 0；剩餘 22000／成交價金 873500／交割投入 350743；信邦無交叉；排除 Warning＝0（獨立核對；未改原始資料） |
| Development CR | **PASS WITH NOTES**（見下） |
| Candidate | **`1816707`**（`1816707a9af4bfdf29ffe3c803bd3b158c41f48b`） |
| Freeze tip | **`efa8274`** |
| ChatGPT CR | **FAIL**（Blocking CR-B01～B04；Evidence 保留；Delta 見 §1.112） |
| 非範圍 | Excel 報表整合／永豐縮寫／正式 Migration／Stage 3 |
| Evidence | Temp `…\_temp\trading_report\20261209_fr15_stage2\`；私人樣本不入 Git |

**Development CR（PASS WITH NOTES）**

| ID | 判定 | 說明 |
|---|---|---|
| CR-D01 | PASS | MARGIN 重用 `_run_cash_group`；CASH／DAY_TRADE／隔離 intact；`ALGORITHM_VERSION` 不變 |
| CR-D02 | PASS | 本金公式／完整片段＋最後反推／費稅第一片段；合成＋私人樣本交叉驗證 |
| CR-D03 | PASS | Preview 顯示融資筆數；排除 Warning 已停發 |
| CR-D04 | PASS | 報表閘 Stage 2 仍擋 Allow Partial |
| CR-N01 | NOTE | （原）多片段部分賣出之交割損益僅於單結清填寫 — **已由 §1.112 CR-B02 修正**；史保留 |
| CR-N02 | NOTE | 永豐 `資買` 仍 GAP；正式 Migration 未做 |
| CR-N03 | NOTE | 非最後片段卻部分消耗買入 → `MARGIN_CAPITAL_AMBIGUOUS`（禁止比例）；符合契約 |

### 1.110 FR-15 Stage 1 — Merge & Final Closeout

| 項目 | 結果 |
|---|---|
| Owner 授權日 | 2026-12-09：正式授權 PR #30 Merge、合併後驗證及 Final Closeout；接受全部 Non-blocking Notes |
| 基準 | Base `e6a0b32`；PR HEAD／Freeze tip＝`d0f0b0c`；Accepted Candidate＝`12b350b`；PR CI `48082591727` SUCCESS；mergeable **CLEAN**；Blocking **0** |
| Development Regression | **646 passed／1 skipped**（Exit 0；Final Delta 本機；與 Independent **分列**） |
| Independent Regression | **635 passed／9 skipped**（Independent CR 環境；與 Development **分列**；不得混稱） |
| Development／ChatGPT／Independent CR | 均 **PASS WITH NOTES**；CR-B01＝**CLEARED** |
| 歷史 FAIL Evidence | Baseline MARGIN 拒收／CR-B01 無 Warning **保留**；原 Candidate `3404ef9`／Delta `74fae2d` **保留** |
| 環境 flake 註記 | 本機曾見 DB／UNC 相關 2 案失敗後重跑 PASS；**不得**表述為根因已證實 |
| Merge 方式 | GitHub **merge commit**（**非** Squash／Rebase）；Candidate／Freeze／Remediation 歷史 **保留** |
| PR | [#30](https://github.com/poyu88/trading_report/pull/30) **MERGED** |
| Merge Commit | **`332803c`** — `Merge pull request #30 from poyu88/feature/fr15-margin-stage1-ingest` |
| Accepted Product Candidate | **`12b350b`**（master ancestor；`backend`／`tests`／`alembic`／`configs`／lockfile vs Merge tip **零 diff**） |
| 本機／遠端 master（Merge 後） | tip＝**`332803c`**（`git pull --ff-only` 同步） |
| GitHub CI（master／Merge） | **PASS** — [run 48326976076](https://github.com/poyu88/trading_report/actions/runs/48326976076)（ruff／pytest SUCCESS；head `332803c`） |
| Owner UAT | **PASS WITH NOTES**：Preview／Apply 29／錯誤 0；CASH 24／MARGIN 5；BUY 17／SELL 12；標準 CSV 匯出 29、18 欄無非預期差異、利息 387；FIFO `completed_with_warnings`、融資排除 5；年度／個股完整＋Allow Partial 均觸發 `MARGIN_FINANCE_NOT_IMPLEMENTED` |
| Owner Final Acceptance | **ACCEPTED** |
| Stage 1 結案 | **CLOSED WITH NOTES** |
| FR-15 母功能 | **尚未完成**（後續 Stage **未授權**；≠ 宣告母功能 CLOSED） |
| 正式 DB／Migration | 寫入閘門仍拒絕 `data/trading.db`；唯讀核對：現有正式庫 **無** `MARGIN` CHECK、**無**可用 `alembic_version` 列；**未**執行正式 Migration（無法驗證正式庫升級結果＝如實 PENDING／未執行） |
| Non-blocking Notes（接受） | 永豐 `資買` GAP；create_all 無 alembic_version 之既有庫需重建／另授權 stamp；單一／批次 Preview 交易分類缺少融資筆數顯示（Owner UAT 新增；後續授權修正）；Stage 1 不產融資損益；正式 Migration 未做 |
| Evidence（保留） | `data/uat/fr15_stage1_owner_uat/`（含 `owner_uat.db` 29 筆）；`output/uat_fr15_stage1_owner/`；`data/uat/fr15_margin_stage1/`；Temp 關鍵驗收 JSON／verify；私人樣本不入 Git |
| Temporary Artifact Cleanup | **保留**：Owner UAT DB／匯出／私人測資／必要 Evidence。**清理**：本輪可重建 `_temp/.../20261208_fr15_margin_stage1` 內 pytest 日誌副本、PR body 草稿、probe 用 disposable DB／rewrite 腳本（見 Closeout 執行）。**未清理**：正式 DB／Downloads／歷史私人備份／他專案 |
| Closeout 文件 Commit | **`cd55e2d`** — `doc：完成 FR-15 Stage1 Merge 後 Final Closeout 紀錄`（僅 docs；產品碼仍＝`12b350b`） |
| master tip（Closeout 後） | **≥ `da1e8ea`**（Closeout `cd55e2d`；補登 tip `da1e8ea`；≠ Merge `332803c`；後續純文件 tip 前進不改寫上列不可變 SHA） |
| GitHub CI（master／Closeout docs） | **PASS** — [run 48329556349](https://github.com/poyu88/trading_report/actions/runs/48329556349)（tip 含 `da1e8ea`／補登；ruff／pytest SUCCESS） |
| Working Tree（Commit 後預期） | 僅未追蹤 gitignore 之 `data/`／`input/`／`output/`；無產品碼 diff vs Candidate |
| 禁止 | 修改已接受產品碼；重開已結案功能；擴大治理；**啟動 Stage 2** |

### 1.109 FR-15 Stage 1 — CR-B01 Final Delta（workflow menu 揭露）

| 項目 | 結果 |
|---|---|
| 基準 | PR #30；Delta `74fae2d`／Freeze `45b8c7f`；ChatGPT Delta：核心 PASS、互動 CLI 缺口 |
| RED | `workflow menu`／`format_fifo_match_account_line` 須揭露各戶 `margin_excluded_count`（繁中：融資尚未參與 FIFO）；合成測資；不新增狀態機／不將 Warning 標 failed |
| GREEN | `FifoMatchAccountResult.margin_excluded_count`；Stage2 自 `MARGIN_EXCLUDED_FROM_FIFO` 計數；menu 摘要繁中；公開測試私人數值改合成等價 |
| 測試 | `tests/test_fr15_stage1_cr_b01_final_menu.py`（CASH／DAY_TRADE／MARGIN 選單列） |
| REGRESSION | `uv run --locked pytest -q` → **646 passed／1 skipped**／262.90s；Exit **0**；`ruff check .` Exit **0**；FR-15 相關 24 passed |
| Development CR | **PASS WITH NOTES**（Warning 仍標 outcome=`success`；run_status=`completed_with_warnings`；非配對失敗） |
| 原／先前 Candidate | **保留** `3404ef9`／`74fae2d`／Freeze `45b8c7f` |
| Final Delta Candidate | **`12b350b`**（`12b350b8c4a46bf5efcc6b6e396fdeca51950c07`） |
| Freeze tip | **`d0f0b0c`**（`d0f0b0cc93ca5df799a74d919ccf1adb8f130e13`） |

### 1.108 FR-15 Stage 1 — ChatGPT CR-B01 Delta Remediation

| 項目 | 結果 |
|---|---|
| 基準 | PR #30；Candidate `3404ef9`；Freeze tip `179fa6a`；ChatGPT CR **FAIL**（CR-B01） |
| RED／GREEN | `tests/test_fr15_stage1_cr_b01_margin_warning.py`；`run_fifo` MARGIN → `MARGIN_EXCLUDED_FROM_FIFO` warning；Audit／CLI `margin_excluded_count`；報表閘不可 Allow Partial 繞過；券商合成 E2E；Alembic 保全既有 CASH |
| REGRESSION | `uv run --locked pytest -q` → **644 passed／1 skipped**／175.82s；Exit **0**；`ruff check .` Exit **0** |
| CR-B01 | **CLEARED**（非阻擋 Warning＋status `completed_with_warnings`；CASH 仍配對） |
| Development CR | **PASS WITH NOTES**（永豐 `資買` 維持 GAP；正式 Migration 未做；Owner 現用 DB 未動） |
| 原 Candidate | **保留** `3404ef9`／FAIL Evidence |
| Delta Candidate | **`74fae2d`**（`74fae2daaaff94e8d1f3a77a23ca4b8a0e5c51ee`） |
| Freeze tip | **`45b8c7f`**（後續 Final Delta／Merge 見 §1.109～§1.110） |

### 1.107 FR-15 Stage 1 — MARGIN Product Contract／Data Model／Ingest

| 項目 | 結果 |
|---|---|
| Owner 授權 | 2026-12-08：標準空白回填／MARGIN 入庫 Stage 1（不含 FIFO Adapter／Finance Projection／正式 Migration） |
| 基準 | master＠`e6a0b32`；Baseline FAIL Evidence 保留 |
| RED | `tests/test_fr15_margin_stage1_ingest.py`（12）；既有玉山／永豐／群益融資改支援後測試同步 |
| GREEN | Domain／`ck_trade_type`／Alembic `d4e5f6a7b8c9`；normalizer／esun parser；Profiles v2；`margin_safety`；FIFO 略過 MARGIN；報表閘 |
| REGRESSION | `uv run --locked pytest -q` → **634 passed／1 skipped**／194.01s；Exit **0**；`ruff check .` Exit **0** |
| 私人樣本驗收 | 29／0 error；CASH 24／MARGIN 5；利息 387；18 欄讀回 PASS；export 29；FIFO 不配對 MARGIN；報表閘 `MARGIN_FINANCE_NOT_IMPLEMENTED` |
| Development CR | **PASS WITH NOTES**（見下） |
| Candidate | **`3404ef9`**（`3404ef9dda3a473a1ca3c0438039ca995a3fec75`） |
| Freeze tip | （本 Commit 之後 tip；含 Candidate 登錄） |
| 非範圍維持 | MARGIN FIFO Adapter／Finance Projection／正式 DB Migration／UPDATE／DELETE／VP-TR-009 |
| Evidence（本機） | `data/uat/fr15_margin_stage1/`；Temp `…\_temp\trading_report\20261208_fr15_margin_stage1\`（私人樣本不入 Git） |

**Development CR（PASS WITH NOTES）**

| ID | 判定 | 說明 |
|---|---|---|
| CR-D01 | PASS | Schema／Domain／Alembic 與 SPEC §9.4.1 對齊 |
| CR-D02 | PASS | 標準 CSV 與明確 `融資買進/賣出` Profile 入庫；融券／`資買` 未猜測 |
| CR-D03 | PASS | FIFO 僅 CASH／DAY_TRADE；MARGIN 略過 |
| CR-D04 | PASS | detail／annual／stock 含 MARGIN 時拒絕完整財務報表 |
| CR-N01 | NOTE | 僅 `create_all`、無 `alembic_version` 之既有開發庫無法直接 `upgrade`；需重建或另授權 stamp＋upgrade |
| CR-N02 | NOTE | 永豐原生縮寫（如 `資買`）無驗證樣本 → GAP；僅明確「融資買進／賣出」 |
| CR-N03 | NOTE | Stage 1 不產出融資損益／本金片段；契約已寫入 PRD／SPEC，實作屬後續 Stage |

### 1.104 Owner UAT Correction — default 帳戶／全選／內容辨識／跨產品（Delta Candidate）

| 項目 | 結果 |
|---|---|
| 基準 | Formal `be1ad79`；原 Product Candidate **`9872310`**；Freeze tip `237f27b`；Independent CR **PASS WITH NOTES**；Owner UAT 未接受 |
| Owner 裁示 | 各券商獨立 `default`；共用 input；不以檔名最終辨識；已設帳戶不覆寫 |
| RED | `tests/test_owner_uat_dev_db_ux_delta.py`（全選／default／CB 誤選台股／CB 拒台股檔） |
| GREEN | `a`→全清單；`FALLBACK_DEFAULT_ACCOUNT`；TW 偵測排除 CB Profile＋不相容標註；CB 匯入前內容相容檢查；繁中原因；寫入閘 |
| 目標測 | `test_owner_uat_dev_db_ux_delta`＋相關 workflow UX／batch：**40 passed**（含既有） |
| REGRESSION | `uv run --locked ruff check .` Exit **0**；`uv run --locked pytest -q` Exit **0**；**608 passed／1 skipped**／147.85s |
| 保留 | 原 Candidate `9872310`／IDCR／Owner UAT 問題 Evidence |
| 未改 | FIFO／核心財務／去重；不重開 FR-12／13／14；不 Push／PR／Merge |
| Development CR | **PASS WITH NOTES**（見下） |
| Delta Candidate SHA | **`1c169d1`**（`1c169d1881a8da183e6a8786faccdb0efab0125c`） |
| Freeze | Delta Candidate **LOCKED**＠`1c169d1`；原 Candidate **`9872310`** 保留；等待 Independent Delta CR；**未** Push／PR／Merge |

#### Development CR（Delta；≠ Independent Delta CR）

| 判定 | **PASS WITH NOTES** |
|---|---|
| 通過 | 全選不再限 auto；未設定帳戶→`default` 且不寫回 settings；CB Profile 不再被台股選中；跨產品寫入有閘；繁中原因；回歸 608／1 |
| Notes | （1）複委託選單帳戶空白改預設 `default`；（2）不相容檔仍可被 `a` 選入但匯入前跳過並明示原因；（3）原 Candidate `9872310` 保留；（4）本 Freeze ≠ Independent Delta CR／Owner UAT 接受 |

### 1.103 Development DB Policy／CLI UX Fix（Candidate Freeze）

| 項目 | 結果 |
|---|---|
| 基準 HEAD | `be1ad79`（FR-14 Closeout tip） |
| Owner 裁示 | 既有 DB＝開發／測試；Incident 結案不調查／不清理；日後新建正式 DB；一般 CLI 須可操作 |
| 根因 | （1）CLI 預設仍解析至 reserved `data/trading.db`，workflow 寫入閘門拒絕；（2）台股選單安全閘／結果路徑未 `_tw_wait_return`，清屏後訊息不可讀 |
| RED | `tests/test_dev_db_policy.py`／`tests/test_tw_menu_ux_pause.py`（ImportError／pause 斷言失敗） |
| GREEN | 預設 `DEFAULT_DEV_TW_DB_PATH`＝`data/uat/tw_dev.db`、`DEFAULT_DEV_CB_DB_PATH`＝`data/uat/complex_brokerage/cb_dev.db`；`ensure_dev_*` 僅缺檔建立；台股選單 `_tw_wait_return`；CB 選單用開發預設；保留 formal 閘門 |
| 目標測 | **11 passed**（dev policy＋TW UX） |
| REGRESSION | `uv run --locked ruff check .` Exit **0**；`uv run --locked pytest -q` Exit **0**；**600 passed／1 skipped**／213.29s；XFailed／XPassed＝0 |
| Smoke | `resolve_db_path(None)`→`data/uat/tw_dev.db`；`resolve_cb_db_path(None)`→`data/uat/complex_brokerage/cb_dev.db`；`ensure_dev_*` 建立缺檔；`data/trading.db` mtime 仍 `2026-11-29T15:10:02+08:00`（未寫入） |
| Incident | `INC-20261129-TRADING-DB-ESUN-MISWRITE`＝**CLOSED WITH NOTES** |
| VP-TR-008 | **PASS**（Owner 裁示結案） |
| 維持 PENDING | VP-TR-005／VP-TR-009／CR-06C 等**不**因本輪自動 PASS |
| 未執行 | 正式 DB 建立／Migration／污染清理／Push／PR／Merge／Independent CR |
| Development CR | **PASS WITH NOTES**（見下） |
| Candidate SHA | **`9872310`**（`98723104a958da50d43dfc924d4b925dcf99e822`） |
| Freeze | Candidate **LOCKED**＠`9872310`；等待 Independent CR；**未** Push／PR／Merge |

#### Development CR（本輪；≠ Independent CR）

| 判定 | **PASS WITH NOTES** |
|---|---|
| 範圍 | 開發預設 DB 政策＋台股選單 Enter 停留＋Incident／VP-TR-008 文件結案 |
| 通過依據 | 正式 reserved 閘門仍拒 `trading.db`／`complex_brokerage.db`；預設路徑通過隔離；缺檔才 init；既有 sibling／formal mtime 未動；UX pause 測試綠；全量 600／1；財務契約未改 |
| Notes（非阻擋） | （1）台股巢狀「0 返回上一層」無訊息路徑不強制 pause（與 CB 導航一致）；（2）TW `ensure_dev_tw_db` 缺檔用 `init_db`（create_all），CB 缺檔用 Alembic；（3）開發 DB 位於 gitignore `data/`，跨重啟可持續但不上傳；（4）VP-TR-005／009／CR-06C 維持；（5）本 Freeze ≠ Independent CR／Owner Final Acceptance／Merge |

---

## 2. Git 歷史稽核：測試是否先於實作？

### 已提交（`git log`）

| Commit | 日期 | 內容 |
|---|---|---|
| `f17e068` | 2026-11-20 | `add：初始化專案文件與 Cursor 開發設置`（rules／hooks／初版 PRD／SPEC） |
| `dce0921` | 2026-11-20 | `doc：重寫 PRD 與 SPEC 為 Database-first 架構` |
| `cf4e68e` | 2026-11-20 | **回歸基準**：`add：建立現有功能回歸測試基準版本（非 TDD 完成）`；入庫 `backend/`、`tests/`、`.cursor/rules/tdd-rule.mdc`、`docs/test/TDD_STATUS.md` 等；**非 TDD 完成** |

### 刻意不入庫（機密／真實資料）

由 `.gitignore` 排除：`data/`（含 `trading.db`、`source_archive/`）、`input/`（含真實對帳單）、`output/`、`.env*`、`*.db`。Fixtures 僅合成 HTML。

### 判定

| 問題 | 判定 |
|---|---|
| 是否有「測試 commit 早於功能 commit」？ | **否**。`cf4e68e` 同 commit 同時入庫實作與測試，無分階段 RED→GREEN 序。 |
| 是否有 RED／GREEN／REFACTOR 分階段 commit？ | **否**（針對初版 `cf4e68e` 入庫）。**凍結註**：撰寫本列時 §6.2 為空；其後 §6.2 已填多筆有證據 TDD——**勿**再解讀為「目前仍空」。 |
| 檔案時間線（輔助，非正式 Git 證據） | `backend/` 約 18:24–18:53 寫入；多數 `tests/test_*.py` 約 18:45–18:46；`test_tdd_cli_contract.py` 約 19:10（CLI 已存在後）；`test_db_transactions.py` 約 19:22（功能已存在後補寫）。 |
| 先前 Agent 執行紀錄 | 契約測試**首次對現況執行即 12/12 PASS**；`test_db_transactions` 僅遇一次 **fixture／session 用法錯誤**（`DetachedInstanceError`），修正測試後即 PASS——**非業務行為缺失的 RED**。 |

**結論**：依 `docs/test/TDD.md` 定義，現況應標為**特徵化／回歸測試**，不是已完成的 TDD 開發史。

---

## 3. 分類定義（本專案用法）

| 標籤 | 定義 |
|---|---|
| **契約（Contract）** | 黑箱驗收：經 CLI／公開行為驗證 PRD／SPEC／README 契約 |
| **單元（Unit）** | 直接呼叫純函式或窄模組，無完整 CLI 子程序 |
| **整合（Integration）** | 跨 DB／匯入／配對／報表多層，但仍用 `tmp_path` |
| **回歸／特徵化（Regression）** | 功能已存在後補寫、鎖定現況行為；**初次執行即預期通過** |
| **有證據的 TDD** | 有紀錄：先失敗測試（RED）→ 最小實作（GREEN）→ 重構後全綠（REFACTOR），且可對到 Git commit 或同等不可竄改證據 |

同一測試可同時標「契約／單元／整合」＋「回歸」。**有證據的 TDD** 必須單獨成立，不得因檔名含 `tdd` 自動套用。

---

## 4. 全部 34 測試分類

### 4.1 CLI 契約（12）— `tests/test_tdd_cli_contract.py`

皆為黑箱契約，且屬**事後／並存實作後的回歸**；**無 RED 證據**。

| ID | 測試函式 | 層級 | TDD 生命週期 | 本次結果 | SPEC 對照 |
|---|---|---|---|---|---|
| 01 | `test_01_preview_does_not_insert_trades` | 契約＋整合 | 回歸（非 TDD） | PASS | 匯入預覽 |
| 02 | `test_02_html_xls_is_normalized_and_summary_row_excluded` | 契約＋整合 | 回歸 | PASS | ING-01/02、NORM-01 |
| 03 | `test_03_same_file_same_account_import_is_idempotent` | 契約＋整合 | 回歸 | PASS | DB-01 |
| 04 | `test_04_identical_real_executions_are_not_collapsed` | 契約＋整合 | 回歸 | PASS | DB-02 |
| 05 | `test_05_source_is_unchanged_after_apply` | 契約＋整合 | 回歸 | PASS | 來源完整性 |
| 06 | `test_06_fifo_one_sell_consumes_two_buys_and_preserves_fees` | 契約＋整合 | 回歸 | PASS | FIFO-02、FEE-02 |
| 07 | `test_07_one_buy_split_by_two_sells_fee_occurs_once` | 契約＋整合 | 回歸 | PASS | FIFO-03、FEE-01 |
| 08 | `test_08_report_has_only_23_typed_columns_and_no_total_or_formula` | 契約＋整合 | 回歸 | PASS | REP-01/02/04 |
| 09 | `test_09_unmatched_earlier_sell_blocks_final_but_allows_draft` | 契約＋整合 | 回歸 | PASS | FIFO-04、AUD-01 |
| 10 | `test_10_fifo_never_matches_buys_from_different_accounts` | 契約＋整合 | 回歸 | PASS | FIFO-06 |
| 11 | `test_11_second_report_must_not_overwrite_first` | 契約＋整合 | 回歸 | PASS | REP-07 |
| 12 | `test_12_backup_is_a_consistent_sqlite_database` | 契約＋整合 | 回歸 | PASS | AUD-02 |

### 4.2 單元／整合（22）

| 檔案 | 測試 | 層級 | TDD 生命週期 | 本次 | SPEC |
|---|---|---|---|---|---|
| `test_detector.py` | `test_detect_html_pseudo_xls` | 單元 | 回歸 | PASS | ING-01 |
| `test_detector.py` | `test_detect_csv_utf8` | 單元 | 回歸 | PASS | ING-03（部分） |
| `test_fifo.py` | `test_partial_sell` | 單元 | 回歸 | PASS | FIFO-01 |
| `test_fifo.py` | `test_one_sell_two_buys` | 單元 | 回歸 | PASS | FIFO-02 |
| `test_fifo.py` | `test_sell_before_buy_insufficient` | 單元 | 回歸 | PASS | FIFO-04 |
| `test_fifo.py` | `test_no_cross_symbol` | 單元 | 回歸 | PASS | FIFO-06 |
| `test_fifo.py` | `test_order_ambiguity_same_day`（改寫：庫存優先、不標 ORDER_AMBIGUITY） | 單元 | TDD（本輪） | PASS | FIFO-05 |
| `test_fifo.py` | Case1–10／1589／忽略 trade_time 解套 | 單元 | TDD（本輪） | PASS | FIFO-05/06/07/08 |
| `test_fee_once.py` | `test_fee_once_on_split_fragments` | 單元 | 回歸 | PASS | FEE-01/02 |
| `test_normalizer.py` | `test_preview_excludes_totals_and_counts` | 整合 | 回歸 | PASS | ING-02 |
| `test_normalizer.py` | `test_symbol_kept_as_text` | 單元 | 回歸 | PASS | NORM-01 |
| `test_import_idempotency.py` | `test_reimport_same_file_no_new_trades` | 整合 | 回歸 | PASS | DB-01 |
| `test_opening_lots.py` | `test_opening_lot_covers_early_sell` | 單元 | 回歸 | PASS | 期初庫存 |
| `test_report_schema.py` | `test_headers_and_types` | 單元 | 回歸 | PASS | REP-01/04 |
| `test_report_no_totals.py` | `test_no_total_row` | 單元 | 回歸 | PASS | REP-02 |
| `test_report_no_totals.py` | `test_empty_only_header` | 單元 | 回歸 | PASS | REP-03 |
| `test_db_transactions.py` | `test_foreign_keys_pragma_is_on` | 單元 | 回歸 | PASS | §11 / DB-03 |
| `test_db_transactions.py` | `test_orphan_account_insert_is_rejected` | 單元 | 回歸 | PASS | DB-03 |
| `test_db_transactions.py` | `test_trade_check_constraint_rejects_invalid_side` | 單元 | 回歸 | PASS | DB-03 |
| `test_db_transactions.py` | `test_mid_transaction_error_rolls_back_without_polluting` | 整合 | 回歸 | PASS | DB-03 |
| `test_db_transactions.py` | `test_wal_or_default_journal_is_usable` | 單元 | 回歸 | PASS | §11 |
| `test_end_to_end.py` | `test_e2e_sample_with_partial_report` | 整合 | 回歸 | PASS | 匯入→配對→DRAFT |
| `test_end_to_end.py` | `test_e2e_fee_fixture_clean` | 整合 | 回歸 | PASS | FEE／報表 |

### 4.3 有證據的 TDD 測試

| 統計 | 數量 |
|---|---|
| 有完整 RED→GREEN→REGRESSION Git 證據 | **6 功能** — 上列五項 ＋ `pr7_fifo_cr_fixes_v1`（見 §6.2；Commit SHA 以本輪提交為準） |
| 有 RED→GREEN→REGRESSION 執行證據、**未**入庫 Commit | **1 功能** — `fragment_gross_trunc_v1`（見 §6.2） |
| 本機整合後補充覆蓋（非 Cloud 原始 RED） | **2** — 融資／配股＋`raw_rows`／來源核對區分 |
| 僅回歸／特徵化 | **34** |

### 4.4 玉山 TDD 測試（12）— 合成測資

| 檔案 | 測試 | 層級 | TDD 生命週期 | SPEC |
|---|---|---|---|---|
| `test_esun_xlsx_parser.py` | `test_esun_profile_exists` 等 6 | 單元／整合 | 有證據 TDD | ING-05/06/07、NORM-04 |
| `test_esun_xlsx_parser.py` | `test_unsupported_trade_type_becomes_exception_not_silent_drop` | 整合 | Cloud Agent TDD（`fb8d5f2`） | NORM-03、FR-02 |
| `test_esun_xlsx_parser.py` | `test_unsupported_trade_types_surface_as_errors_*`／`*_persist_as_raw_row_errors` | 整合 | **本機補充**（對 Cloud GREEN 已綠；非原始 RED） | NORM-03、ING-08 區分 |
| `test_esun_xlsx_import.py` | `test_preview_source_totals_reconcile` 等 3 | 整合 | 有證據 TDD | ING-08、DB-03 對齊 |

### 4.5 現沖 DAY_TRADE TDD 測試（新增）

| 檔案 | 測試 | 層級 | SPEC |
|---|---|---|---|
| `test_day_trade_normalize.py` | 現沖 BUY／SELL、費用保留、未知類型、合成 5 筆全 ok／入庫 | 單元／整合 | NORM-05 |
| `test_day_trade_fifo.py` | 同日無序先賣後買、多筆 FIFO、不占 CASH、不跨日、費用一次 | 單元 | FIFO-07/08、FEE |

---

## 5. SPEC §12 覆蓋缺口（誠實對照）

已有測試覆蓋的重點：ING-01/02、ING-05～08、NORM-01、NORM-04/05、DB-01/02/03（基本）、FIFO-01～08、FEE-01/02、REP-01～04/07、AUD-01/02。

仍弱或未見獨立自動化案例（不虛構通過）：

| SPEC ID | 狀態 |
|---|---|
| ING-03 CP950／未知編碼 | 僅 UTF-8 偵測；CP950／錯誤編碼未完整覆蓋 |
| ING-04 真 XLS／XLSX（通用） | 玉山路徑覆蓋真 XLSX；通用 OLE／非玉山 XLSX 仍無獨立案例 |
| NORM-02 千分位／禁 float | 未見獨立斷言 |
| NORM-03 未支援類型／壞日期 | 玉山融資／配股已有 preview／raw_rows／來源核對區分；通用 HTML／壞日期仍弱 |
| ING-08 頁尾含未支援列時 | **已對齊文件**（PRD §2.3／SPEC §4.2.1／ING-08）：未支援不計入 `recognized_*` → `matched=false`；自動化見本機補充測試 |
| FEE-03／FEE-06／AUD-06 TRUNC±1／超限 | **已覆蓋**（`test_fragment_gross_trunc.py` 案 A／B／±1／±2／禁比例餘額法） |
| FEE-04／FEE-05／AUD-04／AUD-05 | **已覆蓋**（`test_uat_finance_conservation.py` UAT-01～22；UAT-22 期望已對齊 TRUNC） |
| REP-05／REP-06 無 Excel／公式注入 | 契約有「無公式」部分；注入字串案例不足 |
| AUD-03 同版 FIFO 可重現且舊 run 不覆寫 | **後補（2026-11-22）**：已由 `tests/test_fifo_cr_fixes.py`／§6.2 `pr7_fifo_cr_fixes_v1` 覆蓋；本列原「未見獨立斷言」為 PR7 前快照 |

新增上述缺口時，**必須先 RED**（見 `docs/test/TDD.md`），不得直接補綠燈測試並宣稱 TDD。

---

## 6. 功能 TDD 生命週期追蹤

> 僅在**確實發生**該階段時填寫。禁止回填虛構的失敗結果或假 commit。
> Commit 欄填短 SHA。

### 6.1 既有功能（歷史——非 TDD）

| 功能／規則 | RED | GREEN | REFACTOR | 全量 pytest | 判定 |
|---|---|---|---|---|---|
| P0 匯入／FIFO／明細／CLI（初版實作） | 無證據 | 無分階段證據 | 無證據 | 事後全綠（34）；基準 `cf4e68e` | **特徵化／回歸** |
| CLI 契約 01–12 | 首次對現況執行即 PASS；無失敗紀錄 | 不適用（無先紅） | 不適用 | 含於 34 passed | **回歸契約** |
| `test_db_transactions`（2026-11-20 補） | 僅測試寫法錯誤一次；**非**業務 RED | 功能已存在；測通即綠 | 未做結構重構 | 補測後 34 passed | **回歸** |

### 6.2 有證據的 TDD 条目

| 功能 ID | 說明 | RED（日期／指令／失敗摘要／commit） | GREEN（日期／最小變更／commit） | REFACTOR（日期／變更摘要／commit） | REFACTOR 後全量 pytest | 備註 |
|---|---|---|---|---|---|---|
| `esun_xlsx_v1` | 玉山真 XLSX：日期繼承、次列代號、四類型、小計排除、來源核對、現沖不進 FIFO（當時規格） | 2026-11-20；`uv run pytest tests/test_esun_xlsx_*.py -v`；**8 failed / 1 passed**；失敗為 `ProfileError`／`ModuleNotFoundError`；commit `adb6fcc` | 2026-11-20；commit `1199e55`；9 passed | 2026-11-20；commit `b2b7dc1` | **43 passed** | 規格 `5ade9a8`；當時 Preview：63 ok／2 現沖 error（已被 `day_trade_v1` 覆寫行為，本列不改寫歷史） |
| `day_trade_v1` | 現沖改為 DAY_TRADE 可入庫；同日無序 FIFO（含先賣後買）；不占 CASH | 2026-11-20；`uv run pytest tests/test_day_trade_*.py tests/test_esun_xlsx_*.py -v`；**12 failed / 6 passed**；缺 `trade_type_map`、現沖仍 `DAY_TRADE_UNSUPPORTED`、同日 `ORDER_AMBIGUITY`／跨日誤配；commit `6e473ab` | 2026-11-20；schema／profile／normalizer／同日 DAY_TRADE FIFO／報表標籤；commit `e72f8b5` | GREEN 已抽出 `_run_day_trade_group` 等；另 `5a57791` 穩固費用斷言；無獨立 restruct commit | **52 passed** | 規格 `d24c966`；Preview：65 ok／0 error；matched；來源與正式 DB 未改 |
| `esun_unsupported_rows_v1` | 玉山非四種交易類別（如融資）不得靜默丟棄；須進 `UNSUPPORTED_TRADE_TYPE` | 2026-11-20；Cloud Agent；`uv run pytest …::test_unsupported_trade_type_becomes_exception_not_silent_drop -v`；**1 failed**；`error_count == 0`（融資列被 skip）；commit `fb8d5f2` | 2026-11-20；Cloud Agent；非結構首欄列仍輸出扁平列；**僅四種已支援類型**計入 `recognized_*`；commit `a0df837` | 無獨立 restruct | Cloud 當下 **53 passed**（doc `592e1a5`） | Bugbot Medium；SPEC 補「未支援成交列」 |
| `esun_unsupported_local_coverage` | 本機補充：融資＋配股、apply→`raw_rows`、頁尾含未支援時核對區分 | **非 RED**：Cloud GREEN 已存在後補測；不得冒充 Cloud 原始 RED | 無新 parser 行為（沿用 `a0df837`） | 無 | 整合後 **55 passed** | 測試 commit `7a3a2f8`；fixture／斷言擴充 |
| `esun_fifo_finance_v1` | 部分配對賣出價金含未配對殘量；收入扣利息；配套 FIFO／未配對明細；exceptions／audit 價金守恆欄；W 殘量註記 | 2026-11-21；`uv run pytest tests/test_uat_finance_conservation.py -v`；**10 failed / 12 passed**；業務失敗含收入 93585≠46585、未扣利息 14970≠14962.50、缺 `project_fifo_trace_rows`／`report_finance`、缺 W 註記；commit `65f4459`（規格 `03a2918`） | 2026-11-21；`detail_projector` 賣出 `_split_gross` 納殘量、`income` 扣息、W 註記；`report_finance`／`fifo_trace_writer`／`conservation_writer`；`report_service` 強化 audit；commit `71e21a7`；UAT 22 passed | GREEN 已抽出 `report_finance`（split／income／enrich）；無獨立 restruct commit | **77 passed** | RCA `docs/test/RCA_esun_fifo_finance.md`；隔離 E2E 見產出目錄，不覆寫舊 DRAFT |
| `fragment_gross_trunc_v1` | 片段價金改 `TRUNC(qty×unit_price)`；`|diff|≤1` 調最後片段；超限發 `AMOUNT_CONSERVATION_OUT_OF_TOLERANCE`；廢止比例／餘額法；維持 A～W | 2026-11-21；`uv run pytest tests/test_fragment_gross_trunc.py …uat22 -q`；**8 failed / 6 passed**；投影仍呼叫已廢止 `split_gross`（比例／餘額）→ `RuntimeError`；UAT-22 期望改為 TRUNC 13332／13947 | 2026-11-21；`allocate_trade_fragment_amounts`；`detail_projector`／`conservation_writer`／`report_service` 改用 TRUNC＋audit 超限；commit `fix: apply TRUNC fragment pricing with bounded residual reconciliation` | 無獨立 restruct | **90 passed** | 規格 SPEC §7.3／PRD FR-05；隔離 E2E `output/uat_esun_trunc/`；人工 UAT 已通過；守恆 65/65／超限 0 |
| `capital_html_finance_regression_v1` | 群益 `statement_html_v1` 合成路徑：防 HIST-01 部分配對吃全額、費用一次、利息扣減、早賣 DRAFT／exceptions 守恆欄、A～W | **非 RED**：RCA 確認現況已正確後補測；首次執行即 **4 passed**；不得冒充業務 RED；測試 commit `d8d9578` | 無新業務碼（沿用 `report_finance`／projector） | 無 | **94 passed** | RCA／STATUS doc `453e0e0`；測試 `tests/test_capital_html_finance_regression.py` |
| `cash_prior_inventory_fifo_v1` | CASH 同日改採開盤前庫存優先沖減；移除缺序 `ORDER_AMBIGUITY`；DAY_TRADE 不變；1589 合成回歸 | 2026-11-22；`uv run pytest tests/test_fifo.py -q`；**12 failed / 5 passed**；`ORDER_AMBIGUITY` 短路／time 解套；commit `adcadf5` | 2026-11-22；`detect_order_ambiguity` 回空；`_run_cash_group` 按日先賣後買；commit `22662be` | GREEN 已抽出 `_cash_day_sort_key`；無獨立 restruct | **106 passed** | 規格／STATUS `8babf7d`；正式 DB 未動 |
| `pr7_fifo_cr_fixes_v1` | CR-01 版本追溯、CR-02 期初守恆、CR-03 fingerprint、CR-04 SQLite 整合；真實副本 UAT | 2026-11-22；`uv run pytest tests/test_fifo_cr_fixes.py tests/test_fifo_sqlite_integration.py -q`；**9 failed／5 passed**；版本／opening 守恆／fingerprint；commit `33f2222` | 2026-11-22；`ALGORITHM_VERSION`、`quantity_conservation(opening_lots=…)`、`build_audit`、fingerprint 欄位、backup ro；commit `60d3446` | 無獨立 restruct | **120 passed** | UAT／規格 doc `07b5f4b`；正式 DB 未動 |
| `fifo_v3_two_pass_same_day_v1` | CASH Pass2 同日補沖銷；`match_type`；Independent day-trade annotation；2236 合成配平 | 2026-11-26；目標測 **9 failed／3 passed**（blocking／缺 `match_type`／annotation stub／版本 v2） | 2026-11-26；Pass2＋`match_type`＋annotation＋migration＋版本 v3；工作區尚未 commit | 無獨立 restruct | **128 passed** | RCA `docs/test/RCA_two_pass_fifo_same_day.md`；正式 DB 未動；Commit 待授權 |
| `pr12_cr_fixes_v1` | PR #12 CR：annotation 稅證據／支持股數／AMBIGUOUS／例外隔離；migration backfill；report ON／OFF；2236 E2E；UAT 目錄／verdict | 2026-11-26；`tests/test_day_trade_annotation.py` **5 failed／7 passed**（業務缺口） | 2026-11-26；annotation／migration／report／UAT／E2E／matcher 邊界；工作區尚未 commit | docstring（無行為變更） | **145 passed** | 正式 DB 未動；Commit／PR 回覆待授權 |
| `pr12_cr_r2_v1` | PR #12 Round-2：稅適用範圍／annotation prep 邊界／原始九筆 import E2E／migration FK／Excel ON-OFF／UAT WAL＋獨立 out／CR-12 ids | 2026-11-26；目標測 **7 failed／15 passed**（ETF／未知／生效日前仍 HALF；缺欄；prep 未隔離） | 2026-11-26；`tw_sec_tax_v2`；report prep 邊界；original import E2E；UAT／migration 強化；工作區尚未 commit | 無獨立 restruct | **153 passed** | 正式 DB 未動；Commit／PR 回覆待授權 |
| `pr12_cr_r3_v1` | PR #12 Round-3：inferred 分類＋稅有效窗 v3／原始 E2E 強化／`build_uat_checks` 反向／非干涉嚴格／migration 財務欄／指紋文件 | 2026-11-26；先寫 RED 契約測（inferred／valid_through／verdict 反向／REQUIRED_AUDIT_KEYS／permutation） | 2026-11-26；`tw_sec_tax_v3`；`build_uat_checks`；E2E／非干涉／migration；工作區尚未 commit | docstring（無行為變更） | **180 passed**／64.28s | 正式 DB 未動；ruff 通過；Commit／PR 回覆待授權 |
| `pr12_cr_r4_v1` | PR #12 Round-4：Excel 真實財務驗證／檔案層故障注入／Owner 列序／permutation 財務／Trace 逐筆費用／稅期間＋MIXED | **事後驗證**：未留存獨立 RED 失敗輸出；新增 `test_uat_fifo_same_day_file_fault` 等 | 2026-11-26；UAT finance verify／resolve outputs；annotation MIXED；E2E helpers；工作區尚未 commit | 無獨立 restruct | **205 passed**／78.18s | 正式 DB 未動；ruff 通過；Commit／PR 回覆待授權 |
| `cr10a_finance_verify_v1` | CR-10A：cost／income／qty／interest 獨立 Decimal golden 核對＋`min_detail_rows` 結構下限；禁單列灌總額 | 2026-11-26；`-k "cost_income_both_up … single_row_fake …"` → **6 failed／1 passed**（cost±1＋income±1 仍 ok；qty 竄改仍 ok；單列仍 ok；golden 缺鍵） | 2026-11-26；擴充 golden；`verify_detail_xlsx_finance` 獨立比對＋結構；多列正向；工作區尚未 commit | 無獨立 restruct | **211 passed／1 skipped**／83.85s | 正式 DB 未動；ruff 通過；**待複審**；Commit／PR 待授權 |
| `golden_phase01_inventory_v1` | Phase 0／1 黃金驗收：Decimal 文字正規化匿名測＋盤點腳本／非敏感 Manifest 模板與規範文件；真實 Manifest／evidence 本機 gitignored | **非業務 RED**：正規化為盤點交叉核對基礎建設；匿名測首次即對齊實作 | 2026-11-26；`backend/util/decimal_text.py`；`scripts/_golden_phase01_inventory.py`（唯讀）；`docs/test/GOLDEN_ACCEPTANCE_PHASE01.md` | 無獨立 restruct | **222 passed／1 skipped**／66.79s | 正式 DB 未寫入；ruff 通過；**CR-10A 仍未結案**；Phase 2 未授權；Commit／Push 待複審 |
| `golden_cr_01_06_07_08_09_v1` | GOLD-CR：日期真實排序、非法 Decimal fail-closed、千分位／±0、SHA256 鎖定阻礙、盤點失敗非零結束碼；PENDING_DATA 文件 | 2026-11-26；`tests/test_golden_cr_fixes.py` 收集期缺模組 → ERROR／既有非法數值契約需改 | 2026-11-26；`date_text`／`sha256_lock`／強化 `decimal_text`；inventory 結束碼 | 無獨立 restruct | **231 passed／1 skipped**／74.94s | 正式 DB 未寫；CR-10A 仍開；待資料項見 `PENDING_DATA_VALIDATION.md` |
| `golden_cr_06_07_r2_v1` | GOLD-CR-06／07 複審：`is_finite` 拒 NaN／Inf；非法不回 sentinel；千分位先驗證再去逗號 | 2026-11-26；擴充 `test_golden_cr_fixes`（非有限／非法千分位／相同非法不得相等） | 2026-11-26；`decimal_text`＋`nums_equal`／`_norm_num_key` | 無 | **245 passed／1 skipped**／66.35s | 01／08／09／PENDING 文件不重開；Phase 2 未授權 |
| `golden_cr_batch2_v1` | 第二批：非法 Decimal 鍵可 JSON 序列化；GOLD-CR-03 WAL／SHM 指紋前後比；GOLD-CR-04 實際 git ls-files 稽核 | 2026-11-26；3 新測 **failed**（object 不可序列化；缺比較／稽核函式） | 2026-11-26；`_norm_num_key`／`compare_fingerprint_bundles`／`git_security_audit` | 無 | **248 passed／1 skipped**／63.67s | 01／06核心／07／08／09 不重開；PENDING 維持；Phase 2 未授權 |
| `golden_cr_batch3_v1` | CR-04 returncode；CR-10 列合法性；CR-11 批次歧義；CR-05 可立即核對欄 | 2026-11-26；4 新測 **failed** | 2026-11-26；audit／classify／resolve／cross_check 擴充 | 無 | **252 passed／1 skipped**／64.92s | 03／06 結案不重開；PENDING 外部鍵／多帳戶真實樣本 |
| `golden_cr10_close_v1` | CR-10：invalid／excluded 分計；非法列阻擋完整驗收；Phase 0／1 收斂文件 | 2026-11-26；分計／gate 測 **failed** | 2026-11-26；`build_capital_csv_analysis_from_rows`／`csv_acceptance_gate` | 無 | **253 passed／1 skipped**／63.96s | 04 結案；HTML／玉山 invalid 擴充仍 PENDING |
| `golden_phase2_expected_c_v1` | Phase 2：獨立 C（A＋SPEC）；GOLD-001～004 本機答案；HTML／玉山 invalid→UNKNOWN | 2026-11-26；`test_golden_expected_c` 收集 **ERROR**（缺 `backend.golden`） | 2026-11-26；`expected_c` 模組＋phase2 腳本＋inventory UNKNOWN | ruff Decimal(0) | **261 passed／1 skipped**／74.78s | 真實答案 gitignored；CR-10A／Merge／Migration 未授權；待獨立 Reviewer |
| `golden_phase2_r2_v1` | Phase 2 複審：唯一 trade_id、負數 TRUNC、帳戶／幣別隔離、來源閘門、逐筆 lines、GOLD-001-2236 | 2026-11-26；**9 failed／7 passed** | 2026-11-26；expected_c＋phase2 腳本重產 | 無 | **269 passed／1 skipped**／81.41s | 受測 report_finance 負數 TRUNC 仍 PENDING；真實答案未入 Git |
| `golden_phase3_cr10a_v1` | Phase 3：exit 碼／TRUNC-NEG／C↔D／RED-07／CR-10B exit／本機 2236 UAT | 2026-11-26；exit／trunc／compare 缺模組或負數離零 | 2026-11-26；phase2 exit＋report_finance＋compare／pipeline＋UAT 腳本 | ruff B023 | **285 passed**／66.31s | 真實答案／runs_d 本機；Merge／Migration 未授權 |
| `golden_phase3_wrap_v1` | Phase 3 合併前：GOLD-004 必要失敗→FAIL；CR-10C 守恆實際值；CR-10A 重複鍵多重集；CR-10B 觀測非固定 True | 2026-11-26；`test_golden_phase3_wrap` ImportError／契約 failed | 2026-11-26；`decide_gold004_verdict`＋artifacts／compare／UAT | 無 | **299 passed**／74.81s | GOLD-001／004 UAT PASS；CSV Parser 仍 PENDING；Merge／Migration 未授權 |
| `capital_import_a3_b2_v1` | 群益 HTML：A3 Preview 財務合計／trade_type；B2 `list_row_provenance`＋`import trace`；未支援不得靜默 CASH；總合排除可查 | 2026-11-29；`tests/test_capital_import_a3_b2.py` → **2 failed／1 passed**（缺 `profile_version`／`list_row_provenance`） | 2026-11-29；`import_service`＋CLI；同檔 **3 passed**；工作區尚未 commit | 無獨立 restruct | **308 passed／1 skipped**／88.74s | 真實隔離 UAT PASS；正式 DB 未動；玉山未改；Commit 待授權；**後補**：功能 Commit `a0276d6`（2026-11-29） |
| `esun_import_a3_b2_v1` | 玉山：A3 重用 Preview 財務；B2 多列追溯；archive env 隔離；CLI root `--db` 修正 | 2026-11-29；`test_esun_import_a3_b2` **2 failed／1 passed**；`test_cli_db_path_isolation` **3 failed／4 passed** | 2026-11-29；parser／import_service／config／cli；工作區尚未 commit | 無獨立 restruct | **318 passed／1 skipped**／102.13s | Fresh UAT run `20261129T152653Z_esun_a3b2` PASS；Incident OPEN；Commit 待授權 |
| `fubon_import_a3_b2_v1` | 富邦 CSV 樣本：Profile＋`名稱(代號)`＋副表頭排除；重用 CSV／Preview／provenance | 2026-11-29；`test_fubon_import_a3_b2` **3 failed** | 2026-11-29；`fubon_csv_v1`＋normalizer；工作區尚未 commit | 無獨立 restruct | **321 passed／1 skipped**／126.47s | Fresh UAT run `20261129T162625Z_fubon_a3b2`；樣本不完整；FIFO N/A；Commit 待授權 |
| `capital_csv_import_a3_b2_v1` | 群益第二格式 CSV：獨立 Profile＋雙列表頭／總合排除；與 HTML Profile 並存；同檔去重 | 2026-11-29；`test_capital_csv_import_a3_b2` **4 failed**（缺 profile） | 2026-11-29；僅 `capital_csv_v1.json`＋測試；無 backend 變更；工作區尚未 commit | 無 | **326 passed／1 skipped**／100.97s | Fresh UAT run `20261129T194000Z_capital_csv_a3b2`；跨格式交易去重 PENDING；Commit 待授權 |
| `sinopac_import_a3_b2_v1` | 永豐 XLSX：Profile＋現買／現賣；應付／應收推導淨收付；合計排除；同檔去重 | 2026-11-29；`test_sinopac_import_a3_b2` **4 failed**（缺 profile） | 2026-11-29；`sinopac_xlsx_v1`＋normalizer 最小擴充；工作區尚未 commit | 無 | **330 passed／1 skipped**／107.45s | Fresh UAT run `20261129T200500Z_sinopac_a3b2`；DAY_TRADE 真實覆蓋 PENDING；Commit 待授權 |
| `standard_trade_export_import_v1` | B3：標準 CSV 匯出／空白模板／REFERENCE／ADD 匯入／Round-trip／去重／錯誤 | 2026-11-29；收集期缺 `export_service` → ImportError | 2026-11-29；export_service＋profile＋normalizer／import／CLI；CR 修正（ADD 必填先驗、row_action 半填、broker/account mismatch） | 無獨立 restruct | **363 passed／1 skipped**／86.29s | Fresh UAT `20261129T213000Z_standard_trade_b3`（TEST ONLY）；真實來源 Round-trip PENDING；Commit 待授權 |
| `fr12_annual_fifo_detail_v1` | FR-12 Stage 1：歸檔 Allocation 截止日投影、買入年歸屬、摘要／例外、`report annual`（含 `--allow-partial`）、零 DB 寫入、不呼叫 FIFO | 2026-12-01～02；ANN-03／07／14／15／21 等 | 2026-12-02；年報引擎＋CLI＋Allow Partial；年報測 **20 passed**；Owner UAT PASS；產品 Commit `ad3c681` | CR-N05：`write_detail_row_cells` | 凍結後 **425 passed／1 skipped**／134.97s；ruff Exit 0；PR／master CI PASS | Stage 1 **CLOSED WITH NOTES**（§1.49；Merge `06ea676`／PR #24）；完整歷史 all-accounts **PENDING** |
| `fr12_stage2_workflow_menu_v1` | FR-12 Stage 2：workflow menu 8／9；FIFO 批次＋年度多選；重用 Stage 1；錯誤分類 | 2026-12-02；CR-N01～N08 | 產品 Commit `e58d994`；Owner UAT PASS | CR rem 分類／取消／多年度 | 凍結後 **449 passed／1 skipped**／257.02s；ruff Exit 0；PR／master CI PASS | Stage 2 **CLOSED WITH NOTES**（§1.51；Merge `fd59c6e`／PR #25）；FR-12 母功能 **CLOSED WITH NOTES**；REAL-* **PENDING** |
| `fr13_stage1_stock_history_query_v1` | FR-13 Stage 1：唯讀個股歷史查詢（代號／名稱、跨年／券商／帳戶、FIFO 分離連結、零寫入、不呼叫 FIFO） | 同輪：fixture Path 綁定失敗後修正；**未**單獨保存業務 RED 輸出（據實） | 2026-12-02；`stock_history_query`＋PRD／SPEC；目標 **10 passed** | 精簡 list_distinct 聚合 | **459 passed／1 skipped**／385.61s；ruff Exit 0 | Development Completed；Stage 2～6 未授權；無股票主檔；Incident／VP-TR-005 維持 |
| `fr13_stage3_stock_report_core_v1` | FR-13 Stage 3：個股全歷史財務投影；重用 FR-12 run 驗證／unsold／`project_detail_rows`；Allow Partial；個股／幣別摘要；顯示名回退；零寫入／不呼叫 FIFO | 2026-12-03；缺 `stock_report_service` → **13 failed** | 2026-12-03；`stock_report_service`＋PRD／SPEC §9.2.5；目標 **13 passed**；Candidate **`89d193a`** | 摘要 `_AggBucket` | Dev **484／1**；IDCR **478／4**；ruff Exit 0 | Candidate **LOCKED**＠`89d193a`；Freeze `924e988`；Independent CR **PASS WITH NOTES**（§1.58）；Stage 4～6／Push **未**授權；Incident／VP-TR-005 維持 |
| `fr13_stage4_stock_report_excel_v1` | FR-13 Stage 4：個股 Excel `per_stock`／`merged`；重用 Stage3／`write_detail_row_cells`／Stage1 原始交易；DRAFT／留白／防覆寫 | 2026-12-04；缺 export 模組 → **9 failed** | 2026-12-04；`stock_report_writer`＋`stock_report_export_service`＋§9.2.6；目標 **9 passed**；Candidate **`86c7cb1`** | Sheet 名合法化 | Dev **493／1**；IDCR **487／4**；ruff Exit 0 | Candidate **LOCKED**＠`86c7cb1`；Freeze `5a1a1ad`；Independent CR **PASS WITH NOTES**；Owner Excel Preview **ACCEPTED**（§1.61）；Stage 5／Push **未**授權；Incident／VP-TR-005 維持 |
| `fr13_stage5_stock_cli_v1` | FR-13 Stage 5：`report stock`＋menu 10；選股／雙布局／Allow Partial；重用 Stage1～4；零寫入／不 FIFO | 2026-12-04；缺 CLI 模組／`stock` 子命令 → **10 failed** | 2026-12-04；`stock_report_cli_service`＋`cli.py`＋§9.2.7；目標 **10 passed**；Candidate **`6f12fb9`** | CLI 錯誤訊息改寫 annual→stock hint | Dev／WC **503／1**；IDCR 隔離 **497／4**；ruff Exit 0 | Candidate **LOCKED**＠`6f12fb9`；Freeze `94ab5e4`；Independent CR **PASS WITH NOTES**（§1.64；CR-N02 隔離補正）；Stage 6／Push **未**授權；Incident／VP-TR-005 維持 |
| `fr13_stage6_uat_ui_fix_v1` | FR-13 Stage 6：主選單編號對齊；完整／Allow Partial 提示澄清；CR-N01 選單 annual→stock | 2026-12-04；`test_fr13_stage6_uat_ui` **4 failed** | 2026-12-04；`cli.py` 呈現 helper＋提示文案；目標 **4 passed**；Delta Candidate **`dc6b66a`** | 選單測試斷言適配對齊格式 | Dev **507／1**；IDCR 隔離 **501／4**；ruff Exit 0 | Delta **LOCKED**＠`dc6b66a`；IDCR **PASS WITH NOTES**（§1.69）；Owner UAT **PASS**（§1.71）；Incident／VP-TR-005 維持 |
| `fr13_stage6_error_msg_v1` | FR-13 Stage 6：錯誤訊息三行繁中；選單／CLI 分渠道；Allow Partial 僅允許代碼 | 2026-12-04；缺 `report_error_presentation`／舊長文 → 失敗後 GREEN | 2026-12-04；`report_error_presentation`＋cli 接線；目標測通過；最終 Candidate **`ada6891`** | 過期 run 文案微調 | Dev **512／1**；IDCR 隔離 **506／4**；Targeted 19；ruff Exit 0 | Accepted＠`ada6891`；FA **ACCEPT**；PR #27 Merge `ea16138`；FR-13 **CLOSED WITH NOTES**（§1.73）；Incident／VP-TR-005 維持 |
| `fr14_stage2_ingest_v1` | FR-14 Stage 2：獨立 CbBase／alembic_cb／永豐複委託匯入；DB 隔離閘；Migration URL 防 env 劫持 | 2026-12-05；B01／B02／B03 反例 RED 見各 Remediation 輪 | 產品 Candidate **`763f8c6`**；Failed `403f787`／`decfa66` 史保留 | 共用 `db_guard` | Freeze **533／2**；IDCR 隔離 **527／5**；probe **14／14**；Sample 19／19 | Stage 2 **CLOSED WITH NOTES**（§1.83）；私人 Sample **PASS**；VP-TR-009／Stage 3 **未**；Incident **OPEN** |
| `fr14_stage6_cli_v1` | FR-14 Stage 6：產品選擇＋`cb` CLI＋複委託子選單；重用 S2～S5；匯出閘不可 Allow Partial 繞過 | 2026-12-08；缺 `cb`／選單 → **9 failed／2 passed** | `cli_orchestration`＋`cli.py`＋§9.3.10；目標 **11 passed** | FR-12／13 選單測改查 `_run_tw_workflow_menu` | Targeted 49；全量 **583／1**；ruff Exit 0 | 原 Candidate **`d5c036d`**／Freeze tip **`0abef29`**；原 IDCR PASS WITH NOTES；Owner UAT 曾 BLOCKED；史保留 |
| `fr14_stage6_uat_ux_fix_v1` | FR-14 Stage 6：選單結果停留、匯入提示／路徑錯誤、報表完整路徑；私人 Sample 互動選單 E2E | 2026-12-08；ux pause／路徑／提示未滿足 → RED | `cli.py` UX helpers＋`test_fr14_stage6_uat_ux_fix.py`；目標 **17** Stage6 測 passed | 既有 cancel／finance 輸入序列適配 | Targeted 17；全量 **589／1**；ruff Exit 0；IDCR Delta Targeted **73** | Accepted＠**`6e41b15`**；Stage 6 **CLOSED WITH NOTES**（§1.101）；母功能 Merge／Closeout 見 §1.102 |
| `fr14_final_closeout_v1` | FR-14 母功能 Merge＋Final Closeout：PR #28／Merge `c844a13`／CI／文件結案 | N/A（documentation-only） | PRD／SPEC／TDD_STATUS §1.102；Milestone C9 對齊 | 無產品碼 | Merge CI **47964396375** SUCCESS；Closeout docs CI 見本節 tip | FR-14＝**CLOSED WITH NOTES**；正式 Migration **另案**；Incident **OPEN** |

**記錄欄位最低要求**

- **RED**：會失敗的測試名稱、`pytest` 指令、失敗原因（斷言／例外）、測試 commit SHA（若已入庫）。
- **GREEN**：為讓該測試通過而改的檔案摘要、功能 commit SHA；**禁止**刪除或弱化驗收斷言。
- **REFACTOR**：結構改善說明、commit SHA；完成後必須 `uv run pytest`（全量）且維持既有斷言強度。

---

## 7. 強制流程（自本稽核起）

對任何**新增功能**或 **Bug 修復**：

- **測試方法**：完整政策見 `docs/test/TDD.md`。
- **端到端交付**：見 `docs/DEVELOPMENT_WORKFLOW.md`（Commit→Push→PR→GitHub CI→Review→UAT→Merge）。

TDD 摘要（與 `docs/test/TDD.md` 一致：**RED → GREEN → REFACTOR → REGRESSION**）：

1. **RED**：先寫／擴充分會因「預期行為尚未實現」而失敗的測試；執行並保存失敗輸出。
2. **GREEN**：只做最小實作使該測試通過；不得為綠燈刪減斷言。
3. **REFACTOR**：可改善設計；不得改變既有業務行為；相關測試必須保持通過。
4. **REGRESSION**：提交前執行完整 `uv run pytest -q`；必須全部通過；更新本檔真實結果與 Commit。
5. 於 §6.2 登錄 **RED → GREEN → REFACTOR → REGRESSION** 四階段結果與 Git commit。
6. 測試只准使用合成資料與 `tmp_path`／臨時 DB；**禁止**讀寫 `data/trading.db`、真實 `input/` 附件、正式 `output/` 報表，也禁止把真實對帳單提交進 Git。

**防混淆**：本機 pytest／REGRESSION ≠ GitHub CI Success ≠ 人工 UAT。
`TDD_STATUS.md` 只記錄實際執行結果，不得把計畫中的測試寫成已通過。

既有 34 項繼續作為回歸門檻；它們的存在**不構成**歷史 TDD 完成證明。回歸基準 Commit：`cf4e68e`。玉山功能以 §6.2 為準。

> **現行權威補充（2026-11-28；追加註記，不覆寫上方歷史流程）**
>
> 自母版治理 `v1.1.0` 採用後：現行交付流程、風險導向驗收隔離、私人測資授權邊界，以及工程驗收四態（PASS／FAIL／PENDING／N/A）判定，均以新版 [`docs/DEVELOPMENT_WORKFLOW.md`](../DEVELOPMENT_WORKFLOW.md)、[`docs/AGENT_INTEGRITY.md`](../AGENT_INTEGRITY.md)、[`docs/test/PENDING_DATA_VALIDATION.md`](PENDING_DATA_VALIDATION.md) 為準。
>
> 本 §7／§8 之「僅准合成測資」「`pytest -q` 全部通過」等為**歷史稽核起點敘述**；現行另允許經 Owner 授權且符合 Private Fixture Gate 之私人／Golden 隔離驗收，且 Exit 0 ≠ 全部需求通過（見 Pending VP-TR-004）。
>
> **不得**據此註記覆寫、刪除或「清理」本檔既有歷史證據（含歷史本機路徑字樣）。

---

## 8. 執行方式

```powershell
cd C:\Users\billh\python_test\trading_report
uv sync
uv run pytest tests/test_tdd_cli_contract.py -q -x --tb=short
uv run pytest tests/test_esun_xlsx_parser.py tests/test_esun_xlsx_import.py -q
uv run pytest -v --tb=line
```

詳見 `docs/test/TDD.md` §4。

---

## 9. 稽核變更紀錄

| 日期 | 動作 |
|---|---|
| 2026-11-20 | 初建狀態檔（僅列契約 PASS，未區分 TDD／回歸）。 |
| 2026-11-20 | **本稽核**：實跑 34 PASS；Git 僅文件 commit；程式／測試未入庫；全數標為回歸；新增生命週期追蹤與強制 RED 政策；不製造假 RED、不破壞既有實作。 |
| 2026-11-20 | **回歸基準入庫** `cf4e68e`：新增 `.cursor/rules/tdd-rule.mdc`；提交程式／測試／文件；排除真實 DB／對帳單／報表；`statement_sample.html` 改為合成測資。此 commit **不是** TDD 完成標記。 |
| 2026-11-20 | **文件架構整理**：建立 `docs/test/TDD.md` 為唯一正式規範；`tdd-rule.mdc` 改為強制引用；移除 `.cursor/TDD_GUIDE.md`（內容已整併）；更新契約測試過時註解；本檔補記基準 Commit `cf4e68e` 並修正「尚未入庫」等過時描述。 |
| 2026-11-20 | **`esun_xlsx_v1` TDD**：分支 `feature/esun-xlsx-parser`；規格 `5ade9a8` → RED `adb6fcc`（8 failed）→ GREEN `1199e55` → REFACTOR `b2b7dc1`；全量 **43 passed**；真實玉山僅 Preview，未入正式 DB。 |
| 2026-11-20 | **`day_trade_v1` TDD**：規格 `d24c966` → RED `6e473ab`（12 failed）→ GREEN `e72f8b5` → 斷言穩固 `5a57791`；全量 **52 passed**；Preview 65 ok／0 error；未 apply／migrate 正式 DB。 |
| 2026-11-20 | **Cloud Agent `esun_unsupported_rows_v1`**：RED `fb8d5f2`（融資靜默消失）→ GREEN `a0df837`（候選列輸出／未支援不計 recognized）→ doc `592e1a5`；全量 **53 passed**。 |
| 2026-11-21 | **本機整合**：`feature/esun-xlsx-parser` fast-forward 合併上述 3 commits；保留 Cloud 歷史；另補融資／配股／`raw_rows`／來源核對區分（`7a3a2f8`，**非** Cloud RED 回填）；全量 **55 passed**；未 Push／Merge PR／改正式 DB。 |
| 2026-11-21 | **合併前文件對齊**：修訂 PRD §2.3、SPEC §4.2.1／ING-08、README、本檔缺口列；區分候選列／已正規化／未支援／來源核對；全量 **55 passed**；**未** Push／Merge／寫正式 DB；文件變更待使用者確認後再 commit／push。 |
| 2026-11-21 | **`esun_fifo_finance_v1` TDD**：RCA → 規格 `03a2918` → RED `65f4459`（10 failed）→ GREEN `71e21a7`；全量 **77 passed**；未改正式 DB／未覆寫舊 UAT DRAFT；隔離 E2E 另產時間戳檔後停等人工 UAT。 |
| 2026-11-21 | **`fragment_gross_trunc_v1` TDD**：SPEC §7.3／PRD FR-05 → RED 8 failed（禁 `split_gross`）→ GREEN `allocate_trade_fragment_amounts`；全量 **90 passed**；隔離 E2E 守恆 65/65／超限 0；人工 UAT 已通過；Commit `fix: apply TRUNC fragment pricing with bounded residual reconciliation`（不 squash／amend 既有 4 筆）。 |
| 2026-11-21 | **群益 Phase 1 RCA**：`RCA_capital_fifo_finance.md`；隔離 `uat_capital`；現況無必修 Bug；HIST-01 僅舊 DRAFT 高估 22995。 |
| 2026-11-21 | **`capital_html_finance_regression_v1`**：合成 HTML 回歸 4 案（防 HIST-01／費用／利息／早賣 DRAFT）；**特徵化／非 RED**；測試 `d8d9578`／doc `453e0e0`；全量 **94 passed**；未改正式程式／正式 DB；未納入 `.cursor/plans/`、`esun_local_changes.patch`、`scripts/`。 |
| 2026-11-21 | **GitHub Actions pytest CI**：分支 `feature/github-actions-pytest`；新增 `.github/workflows/pytest.yml`（`pull_request`／`push`→`master`；`permissions.contents: read`；`persist-credentials: false`；`uv sync --locked --dev`＋`uv run --locked pytest -q`）；本機 REGRESSION **94 passed**／65.52s；稽核測試僅合成／`tmp_path`、無真實資料上傳、無 FIFO／財務斷言放寬；後經 PR **#5** 合併至 `master`（Merge `92f5ab3`）；CI 於 PR／master 成功。 |
| 2026-11-21 | **品質開發流程文件**：分支 `docs/quality-development-workflow`；新增 `docs/DEVELOPMENT_WORKFLOW.md` 與 `.cursor/rules/dev-workflow-rule.mdc`；PRD §14／SPEC §13＋§16／TDD／README／本檔／`commit-rule.mdc` 增量引用；`py-env.mdc` 對齊 Python **3.11**；本機 REGRESSION **94 passed**／60.03s；**未**改業務碼／Workflow YAML；Commit `461fd37` → **已** Push → **PR #6**（目標 `master`）→ GitHub CI **Success** → Code Review **PASS WITH NOTES**；**Merge 尚未**執行。 |
| 2026-11-21 | **PR #6 Review NOTES 文件修正**：Commit `2176c42` — `doc：修正 PR #6 品質流程審查意見`（已完成）；① `DEVELOPMENT_WORKFLOW` §2.4／§3 統一 Agent **禁止 Force Push（無例外）**；② PRD／SPEC 頁首 metadata 改以 blockquote 空行分段（GFM 分行且避免 `git diff --check` 行尾空白警告）；③ 本檔 §1.11／§7／§9 對齊 Push／PR／CI／Review 實況且不預先寫 Merge；④ §7「三階段」改為 **RED→GREEN→REFACTOR→REGRESSION** 四階段；未改業務碼／測試／CI YAML；未 amend／rebase `461fd37`；**已** Push → PR #6 → CI Success → Code Review **PASS WITH NOTES**；**Merge 尚未**執行。 |
| 2026-11-21 | **PR #6 殘餘 N1／N2 文件對齊**（工作區；不預寫尚未產生之 Commit SHA）：① 本檔 §1.11／§9 對齊真實狀態（`461fd37`＋`2176c42`、已 Push、PR #6、CI Success、Code Review PASS WITH NOTES、Merge 尚未）；② `.cursor/rules/dev-workflow-rule.mdc` Force Push 改為無例外措辭，與 `DEVELOPMENT_WORKFLOW.md` 一致；未改業務碼／測試／CI YAML；未 amend／rebase 既有 Commit。 |
| 2026-11-22 | **`cash_prior_inventory_fifo_v1` TDD**：分支 `feat/cash-prior-inventory-fifo`；RED 12 failed（`ORDER_AMBIGUITY`／time 解套）→ GREEN 按日先賣後買；全量 **106 passed**／76.53s；SPEC／PRD／README／FIFO-05 對齊；正式 DB **未** apply／migrate；未納入 `.cursor/plans/`、`esun_local_changes.patch`、`scripts/`。 |
| 2026-11-22 | **`pr7_fifo_cr_fixes_v1` TDD**：RED 9 failed → GREEN 版本／守恆／fingerprint／SQLite IT；全量 **120 passed**／65.16s；副本 UAT（基準＠`77f3ed7`）1589 通過、`ORDER_AMBIGUITY` 不再於新 run 出現；正式 DB **未**動；未納入 `.cursor/plans/`、`esun_local_changes.patch`、`scripts/`、`data/uat/`。 |
| 2026-11-22 | **歷史文件一致性 Phase B**：分支 `docs/history-standardization-phase-b`；修正 SPEC／PRD 過時狀態與欄 E、README UAT 隔離範例、BUGBOT 斷鏈改指針、TDD 導覽、Workflow §8 文件慣例、Class C 橫幅；**未**改業務碼／財務演算法／CI YAML；正式 DB **未**動；未納入 `.cursor/plans/`、`esun_local_changes.patch`、`scripts/`。REGRESSION 見 §1.14。 |
| 2026-11-26 | **`fifo_v3_two_pass_same_day_v1` TDD**：分支 `feature/fifo-same-day-reconciliation`；Gate2 契約變更（FIFO-05 Pass2）；RED 9 failed → GREEN Pass2／annotation／`match_type` migration；全量 **128 passed**／66.92s；正式 DB **未**動；Commit／Push／PR **待**授權。 |
| 2026-11-26 | **隔離 UAT `fifo_same_day_2236`**：合成九筆；`data/uat/fifo_same_day_2236/`＋`output/uat_fifo_same_day_2236/`；allocated 4000（3600＋400 Pass2）；非 DRAFT；annotation 1000≠400；正式 DB mtime 2026-11-22 14:49:49 未變；判定 **PASS**（`UAT_fifo_same_day_2236.md`）。 |
| 2026-11-26 | **`pr12_cr_fixes_v1` TDD**：PR #12 CR-01～13；RED 5 failed → GREEN annotation／migration／report／E2E／UAT；全量 **145 passed**／57.98s；ruff 通過；正式 DB **未**動；Commit／Push／PR 回覆待授權。 |
| 2026-11-26 | **`pr12_cr_r2_v1` TDD**：PR #12 Round-2；RED 7 failed → GREEN 稅適用／prep 邊界／原始九筆 import E2E／migration／Excel／UAT；全量 **153 passed**／71.67s；隔離 UAT **PASS**；ruff 通過；正式 DB **未**動；Commit／Push／PR 回覆待授權。 |
| 2026-11-26 | **`pr12_cr_r3_v1` TDD**：PR #12 Round-3；inferred／`tw_sec_tax_v3`／E2E permutation／`build_uat_checks` 反向／REQUIRED_AUDIT_KEYS／migration 財務欄／指紋文件；全量 **180 passed**／64.28s；ruff 通過；正式 DB **未**動；Commit／Push／PR 回覆待授權。 |
| 2026-11-26 | **`pr12_cr_r4_v1`（事後驗證）**：PR #12 Round-4；真實 Excel 財務驗證＋檔案層故障注入；Owner canonical 列序；MIXED 分類；全量 **205 passed**／78.18s；ruff 通過；正式 DB **未**動；Commit／Push／PR 回覆待授權。 |
| 2026-11-26 | **`cr10a_finance_verify_v1` TDD**：唯一授權 CR-10A；RED 6 failed（cost／income 同時偏移、qty、單列灌總額、golden 缺鍵）→ GREEN 獨立欄位＋`min_detail_rows`；全量 **211 passed／1 skipped**／83.85s；ruff 通過；正式 DB **未**動；**待複審**；Commit／Push／PR **未**執行。 |
| 2026-11-26 | **`golden_cr_batch2_v1` TDD**：非法鍵 JSON 序列化＋CR-03 WAL／SHM 指紋比＋CR-04 git ls-files；RED 3 failed → GREEN；全量 **248 passed／1 skipped**／63.67s；ruff 通過；正式 DB **未**動；PENDING 維持；Phase 2／Merge／Migration **未**授權。 |
| 2026-11-26 | **`golden_cr_batch3_v1` TDD**：CR-04 returncode、CR-10 列合法性、CR-11 歧義、CR-05 可核對欄；RED 4 failed → GREEN；全量 **252 passed／1 skipped**／64.92s；ruff 通過；正式 DB **未**動；PENDING 外部鍵／多帳戶維持。 |
| 2026-11-26 | **`golden_cr10_close_v1`**：invalid／excluded 分計＋阻擋完整 PASS；Phase 0／1 收斂摘要；全量 **253 passed／1 skipped**／63.96s；ruff 通過；正式 DB **未**動；待 Owner 確認 Phase 2。 |
| 2026-11-26 | **`golden_phase2_expected_c_v1`**：Owner 授權 Phase 2；獨立 C 模組＋合成測；本機 expected_c GOLD-001～004；HTML／玉山 invalid→UNKNOWN；全量 **261 passed／1 skipped**／74.78s；ruff 通過；正式 DB **未**動；真實答案未入 Git；待獨立 Reviewer／CR-10A；Merge／Migration **未**授權。 |
| 2026-11-26 | **`golden_phase2_r2_v1`**：複審修正—唯一 trade_id、負數 TRUNC 朝零、帳戶／幣別分池、來源閘門、逐筆 allocation_lines、GOLD-001-2236；RED 9 failed → GREEN；全量 **269 passed／1 skipped**／81.41s；ruff 通過；正式 DB **未**動；真實答案未入 Git；受測 trunc 負數見 PENDING；Merge／Migration **未**授權。 |
| 2026-11-26 | **`golden_phase3_cr10a_v1`**：Owner 授權 Phase 3；Phase2 FAIL／BLOCKED 非零結束碼；GOLD-TRUNC-NEG 受測朝零；C↔D 比對＋本機 GOLD-001-2236 UAT **PASS**；RED-07 逐筆互抵；CR-10B `uat_exit_code`；GOLD-002／003 PARTIAL、004 C 就緒；全量 **285 passed**／66.31s；ruff 通過；正式 DB **未**動；真實證據未入 Git；Merge／Migration **未**授權。 |
| 2026-11-26 | **`golden_phase3_cr10a_r2_v1`**：複審—allocation_lines↔Trace 逐筆；open_cost 觀測；CR-10B／10C；WAL／SHM；GOLD-004 全年 D **PASS**（HTML bridge）；全量 **288 passed**／65.08s；ruff 通過；正式 DB **未**動；CSV Parser 仍 PENDING；Merge／Migration **未**授權。 |
| 2026-11-26 | **`golden_phase3_wrap_v1`**：合併前收尾—GOLD-004 必要失敗不得 PARTIAL；CR-10C 守恆實際值；CR-10A 重複鍵多重集；CR-10B 觀測非固定 True；Excel 未驗證範圍明示；全量 **299 passed**／74.81s；ruff 通過；GOLD-001／004 UAT **PASS**；正式 DB **未**動；CSV Parser 仍 PENDING；Merge／Migration **未**授權。 |
| 2026-11-26 | **原始 CR 銷帳**：`PR12_ORIGINAL_CR_WRITEOFF.md`；GOLD≠原始 CR；CR-06C 利息／稅落點強化；暫停 Merge Readiness；正式 DB **未**動；待 Reviewer 最終審查。 |
| 2026-11-26 | **`pr12_cr06c_merge_ready_v1`**：CR-06C 第一片段 sequence 對位＋獨立 C／Excel；全量 **299 passed**／61.38s；ruff 通過；隔離 DB integrity／FK 實查；隔離 migration upgrade／downgrade 實查；正式 DB **未**寫入／**未** migrate；Merge **待** Owner 授權。 |
| 2026-11-26 | **`pr12_test_data_audit_v1`**：測試資料來源／誠信稽核表；SOURCE 標籤；非零利息 PENDING skip；全量 **299 passed／1 skipped**／68.28s；ruff 通過；**暫停 Merge**；正式 DB **未**動。 |
| 2026-11-26 | **`pr12_test_data_audit_r2_v1`**：最終複審—REAL_DERIVED 公開風險事實、人工均分用途收緊、處置分列、Owner 待決；未改寫歷史；**暫停 Merge**。 |
| 2026-11-26 | **`pr12_private_fixture_migration_v1`**：Owner 授權私有備份／真實測資遷出／留言盤點／隔離 filter-repo 演練；`ORIGINAL_ROWS`→`data/golden/private_fixtures/`（gitignore）；公開缺檔 `PRIVATE_FIXTURE_UNAVAILABLE` skip；私有斷言不洩漏數值；gate 測 RED／GREEN；全量 **302 passed／1 skipped**／80.56s；ruff 通過；隔離演練：path-remove 污染 E2E＋docs callback；**未**遠端重寫／**未** force push／**未** Merge／正式 DB **未**動；Commit／遠端清理 **待** Owner。 |
| 2026-11-26 | **`pr12_scheme_b_clean_transplant_v1`**：Owner 正式採用方案 B；獨立 worktree 自乾淨 `master` `474a95b` 建 `feature/fifo-same-day-pr12-clean`；檔案樹移植 MAIN 去敏感成果（59 檔；省略 Candidate Builder）；本機 Commit `59325d2`；ancestry 不含污染 tip／`ddc7530`；敏感掃描 tip **CLEAN**；`uv run ruff check .` 通過；全量 **305 passed／1 skipped**／76.27s（skip＝CR-06C PENDING 利息，非缺 fixture）；私有 CR-06＋gate **12 passed／1 skipped**；正式 DB／Push／PR／遠端清理 **未**執行。 |
| 2026-11-29 | **`capital_import_a3_b2_v1`**：分支 `feature/capital-broker-import-a3-b2`；RED 2 failed → GREEN Preview 財務／B2 追溯／CLI `import trace`；全量 **308 passed／1 skipped**／88.74s；ruff 通過；真實群益 Preview＋隔離 Import 財務對齊參考值；正式 DB **未**動；玉山業務碼**未**改；Commit／Push／Merge **未**執行。 |
| 2026-11-29 | **後補**：功能 Commit **`a0276d6`** 已入庫；Independent CR Commit 結案 PASS WITH NOTES；Push／PR／Merge 當時仍待 Owner 授權（不改寫上列 RED／GREEN 史實）。 |
| 2026-11-29 | **`esun_import_a3_b2_v1`**：玉山 B2 多列追溯＋archive env；CLI `--db` SUPPRESS 修正；Fresh 隔離 UAT PASS；先前錯誤 apply **INVALIDATED**；Incident `INC-20261129-TRADING-DB-ESUN-MISWRITE` **OPEN**（未清理）；全量 **318 passed／1 skipped**／102.13s；ruff Exit 0；Commit／Push／Merge **未**執行。 |
| 2026-11-29 | **`fubon_import_a3_b2_v1`**：富邦 CSV 部分樣本；Profile `fubon_csv_v1`；`名稱(代號)`＋副表頭排除；Fresh UAT 10／excluded1 對齊獨立基準；全量 **321 passed／1 skipped**／126.47s；ruff Exit 0；正式 DB／歷史 UAT **未**開；Commit／Push／Merge **未**執行。 |
| 2026-11-29 | **`capital_csv_import_a3_b2_v1`**：群益 CSV 第二格式部分樣本；Profile `capital_csv_v1`（不覆寫 HTML）；重用 CSV parser；Fresh UAT 29／excluded3 對齊獨立基準；全量 **326 passed／1 skipped**／100.97s；ruff Exit 0；跨格式交易去重 PENDING；正式 DB／歷史 UAT **未**開；Commit／Push／Merge **未**執行。 |
| 2026-11-29 | **`sinopac_import_a3_b2_v1`**：永豐 XLSX 部分樣本；Profile `sinopac_xlsx_v1`；Normalizer 應付／應收→淨收付；Fresh UAT 43／excluded1 對齊獨立基準；全量 **330 passed／1 skipped**／107.45s；ruff Exit 0；正式 DB／歷史 UAT **未**開；Commit／Push／Merge **未**執行。 |
| 2026-11-29 | **`standard_trade_export_import_v1`**：B3 標準交易 CSV 匯出／空白模板／`standard_trade_csv_v1` REFERENCE／ADD；RED ImportError → GREEN；Fresh 隔離 UAT `20261129T213000Z_standard_trade_b3`（TEST ONLY Round-trip PASS；真實來源 PENDING）；全量 **341 passed／1 skipped**／86.16s；ruff Exit 0；正式 DB／歷史 UAT／Migration／VP-TR-005／008／009 **未**動；Commit／Push／Merge **未**執行。 |
| 2026-11-29 | **`standard_trade_export_import_cr_fix_v1`**：Owner CR-01／CR-02 修正；RED：`trade_type`／`currency` 缺值被 fallback 繞過與半填 row_action 判定不足；GREEN：`standard_trade_csv_v1` 專屬 ADD 必填先驗（禁 fallback）、row_action 半填檢查擴充、`broker/account` 與 CLI 不一致拒絕入帳；CR 重點測 **22 passed**，B3＋五券商相容 **51 passed**，全量 **363 passed／1 skipped**／86.29s；ruff Exit 0；正式 DB／歷史 UAT／Migration／Incident **未**動；Commit／Push／Merge **未**執行。 |
| 2026-11-29 | **`b3_test_only_validation_closeout_v1`**：PR [#21](https://github.com/poyu88/trading_report/pull/21) 已 **MERGED/CLOSED**，B3 功能開發 **CLOSED**；TEST ONLY 操作驗收 run `20261129T213718_plus_0800`（四份 CSV）**CLOSED WITH NOTES**。原始資料 20 列（`input/TEST_ONLY/`）；獨立判定入帳 6、REFERENCE 2、拒絕 12；`98_db_observation.json` 實際 trades=6 且逐筆欄位比對 **6/6 MATCH**（日期、時間、代號前導零、BUY/SELL、CASH/DAY_TRADE、股數、單價、成交金額、手續費、交易稅、利息、淨收付、幣別、外部ID）；`BROKER_MISMATCH`／`ACCOUNT_MISMATCH` 防護命中；同檔 re-apply `already_imported=true`。Evidence：`output/uat_test_only_independent/20261129T213718_plus_0800/`。**界線/NOTES**：Archive 僅檔名 SHA 對齊（非逐檔內容重算）；Trace Exit 0 非逐欄覆核；未明列欄位不擴大宣告 PASS；REFERENCE 納入 excluded_count 為既有統計口徑。B3-REAL-RT 維持 PENDING_DATA；VP-TR-005/008/009、GOLD-CSV-PARSER、Incident 狀態不變。 |
| 2026-11-29 | **`b1a_batch_workflow_v1`**：分支 `feature/batch-import-user-workflow`；CR-01 遞迴副檔名過濾、CR-02 歸檔／部分失敗 Exit≠0；逐檔 Profile／券商／帳戶；`workflow menu/scan/apply-batch`；隔離 UAT `20261129T222533_plus_0800_b1a`（五券商混合匯入＋歸檔）；正式 DB／歷史 UAT／Migration／VP-TR-005／008／009 **未**動；Commit／Push／Merge **未**執行。 |
| 2026-11-29 | **`b1a_ux_test_only_v1`**：UX-01～17；Agent Evidence `output/uat_b1a_test_only/20261129T232006_plus_0800_b1a_test_only_agent/`；Owner R2 `output/uat_b1a_owner/20261129T232109_plus_0800_b1a_owner_r2/`（其後經 Owner 裁決已完成本人 Apply；見下則）。Commit／Push／Merge **未**執行。 |
| 2026-11-29 | **`b1a_owner_r2_closeout_ux1825_v1`**：Owner 裁決 R2 Apply＝本人實操（trades=6／batches=4／raw_rows=20；非污染）；保留 `00_ready.txt`；補 `evidence/10_`～`13_`；根目錄九檔 SHA 核對後移至 Temp Root `…/_temp/trading_report/root_private_copies_20261129T234500_b1a_r2/`（`input/` 原始未動）；UX-18～25 分塊顯示／返回上一層／guard 預警／本機時區；畫面 `output/uat_b1a_ux1825/20261129T234540_plus_0800_b1a_ux1825_demo/`；全量 **400 passed／1 skipped**；ruff Exit 0；Commit／Push／Merge **未**執行。 |
| 2026-11-30 | **`b1a_apply_reference_display_v1`**：Apply 互動顯示補 `ImportResult.reference_count`（excluded_count 口徑不變）；缺鍵不顯示虛假參考 0；畫面 `output/uat_b1a_ux1825/20261130T000221_plus_0800_b1a_ref_display/`；Commit／Push／Merge **未**執行。 |
| 2026-11-30 | **`b1a_final_closeout_v1`**：Independent CR **PASS WITH NOTES**；功能開發停止。**NOTES**：① `already_imported` 路徑 `reference_count` 預設 0，歷史參考筆數顯示可能不完整；② 傳統 `import apply` JSON 尚未輸出 `reference_count`。Trace 明細／單檔 Preview／設定子項 Owner 實操 **PENDING**。VP-TR-005 PAUSED；008／009／GOLD-CSV-PARSER／B3-REAL-RT／正式 DB Incident 維持。Commit 授權範圍見 Owner Final Decision（12 檔；不含 .gitkeep／私人資料）。 |
| 2026-11-30 | **`b1a_path_sep_ci_fix_v1`**：PR #23 CI 失敗根因＝POSIX 視 `..\\` 為檔名；`resolve_export_output_path` 相對路徑分隔符正規化＋跨平台絕對／UNC／磁碟機字面辨識；保留原失敗測並補跨平台案例。 |
| 2026-12-01 | **`fr12_annual_fifo_detail_contract_freeze_v1`**：Owner 核准 FR-12 Contract Freeze；寫入 PRD FR-12、SPEC §9.1／§10.5／ANN-01～20／Milestone C2–C3、本檔 §1.43／§6.2 占位。**未**改業務碼、**未**跑 pytest、**未** Commit／建分支／開 DB。J-01～J-13 已鎖定；Development 待另授權。Incident／VP-TR-005 PAUSED／既有 PENDING 維持。 |
| 2026-12-01 | **`fr12_annual_fifo_detail_stage1_dev_v1`**：分支 `feature/annual-fifo-detail-report-stage1`；契約 Commit `b00bd5c`；GREEN 年報引擎＋CLI；`tests/test_annual_fifo_detail_report.py` **12 passed**；全量 **417 passed／1 skipped**／145.58s；ruff 通過；TEST_ONLY Evidence 已產；產品 Commit／Push／PR／Merge／Stage 2／正式 DB／真實券商 UAT **未**執行。 |
| 2026-12-01 | **`fr12_annual_fifo_detail_stage1_cr_remediation_v1`**：處理 CR-N01～N07／OR-N01～N03；年報測 **17 passed**；全量 **422 passed／1 skipped**／141.56s；ruff 通過；Writer 共用 helper；CLI 互斥；Runtime FIFO Guard／內容級零寫入／快照載入；PRD／SPEC 狀態敘述更新；產品 Commit／Candidate Freeze **未**執行。 |
| 2026-12-01 | **`fr12_annual_fifo_detail_stage1_real_uat_v1`**：新建隔離 DB 匯入五檔真實來源（212 筆）並 FIFO 歸檔；自動年度 2021／2023／2025／2026；`all-accounts` 四年阻擋；CAPITAL_CSV 2023 與 FUBON 2026 獨立核對 PASS；Evidence `output/uat_fr12_annual_real/20261201T145000_plus_0800/`；正式 DB／歷史 UAT DB／Commit **未**動；Final Acceptance **未**宣告。 |
| 2026-12-02 | **`fr12_annual_allow_partial_v1`**：年報 `--allow-partial`／DRAFT／FIFO例外明細；ANN-21；年報測 **20 passed**；全量 **425 passed／1 skipped**；重用既有隔離 DB 四年合併 DRAFT UAT（零寫入）；前輪 Evidence 保留；Commit **未**執行。 |
| 2026-12-02 | **`fr12_annual_stage1_candidate_freeze_v1`**：Owner UAT PASS（Allow Partial 合併 Excel 親檢）；產品 Commit `ad3c681`；Candidate **LOCKED**（分支 `feature/annual-fifo-detail-report-stage1`）；凍結後 ruff Exit 0；pytest **425 passed／1 skipped**／134.97s；CR-N01～N07／OR-N01～N03 **CLOSED**；完整歷史 all-accounts／Two-Pass 真實覆蓋維持 **PENDING（非阻擋）**；Incident **OPEN**；VP-TR-005 **PAUSED**；Push／PR／Merge／Stage 2 **未**執行。 |
| 2026-12-02 | **`fr12_annual_stage1_final_acceptance_v1`**：Owner 接受 Candidate Freeze & Independent CR Report；Final Acceptance 登錄 §1.49；授權 Push／PR／CI／Merge／Closeout；Stage 2 **NOT_STARTED**；Closeout／Merge SHA **待本輪實際交付後補登**（完成前不得宣稱 CLOSED／已 Merge）。 |
| 2026-12-02 | **`fr12_annual_stage1_delivery_closeout_v1`**：Push 功能分支；PR [#24](https://github.com/poyu88/trading_report/pull/24) MERGED（Head `8065aad`；Merge `06ea676`）；PR CI [46797879308](https://github.com/poyu88/trading_report/actions/runs/46797879308) PASS；master Merge CI [46798055343](https://github.com/poyu88/trading_report/actions/runs/46798055343) PASS；Closeout 文件 Commit `9bd282a` 後 tip＝`9bd282a`（Merge 當下曾為 `06ea676`）；Closeout docs CI [46798903776](https://github.com/poyu88/trading_report/actions/runs/46798903776) PASS；Stage 1 **CLOSED WITH NOTES**；FR-12 母功能未完整 CLOSED；Stage 2 **NOT_STARTED**；PENDING／Incident／VP-TR-005 維持；功能分支保留；私人 `data/`／`input/`／`output/` 未提交、未清理；正式 DB 未存取。 |
| 2026-12-02 | **`fr12_annual_stage1_closeout_review_notes_v1`**：Independent Closeout Review **PASS WITH NOTES**；修正 §1.49（Merge `06ea676`／Closeout `9bd282a`／Notes `17c6ab2`）、補登 Closeout CI `46798903776`、澄清 VP-TR-005＝流程 PAUSED／工程 PENDING；僅文件；未改產品碼／未 Push。 |
| 2026-12-02 | **`fr12_annual_stage2_workflow_integration_v1`**：分支 `feature/annual-fifo-detail-report-stage2`；menu 8／9＋`workflow_stage2_service`；測 **14**；全量 **439 passed／1 skipped**／161.17s；ruff Exit 0；隔離 TEST_ONLY Evidence `output/uat_fr12_stage2/20261202_stage2_orch/`；Development CR PASS WITH NOTES；**未**產品 Commit／Push／PR／Merge；Stage 1 不重開。 |
| 2026-12-02 | **`fr12_annual_stage2_cr_remediation_v1`**：CR-N01～N08；`classify_annual_export_error`；CLI 取消／Allow Partial 互動測；多年度部分成功＋全域 `not_run`；Stage2 測 **24**；Owner UAT DB `data/uat/fr12_stage2/stage2_owner_uat.db`；**未** Commit／Push；origin/master 仍 `9bd282a`（Notes `17c6ab2`／`feb7e80` 未 Push）。 |
| 2026-12-02 | **`fr12_stage2_candidate_freeze_v1`**：Owner UAT PASS；產品 Commit `e58d994`；Candidate **LOCKED**；凍結後 ruff Exit 0；pytest **449 passed／1 skipped**／257.02s；Independent CR **PASS WITH NOTES**；CR-N06／路徑 Note 接受；Push／PR／Merge 待本輪交付。 |
| 2026-12-02 | **`fr12_stage2_delivery_closeout_v1`**：Push；PR [#25](https://github.com/poyu88/trading_report/pull/25) MERGED（Head `90a9bc6`；Merge `fd59c6e`）；PR CI [46814362449](https://github.com/poyu88/trading_report/actions/runs/46814362449) PASS；master CI [46814479440](https://github.com/poyu88/trading_report/actions/runs/46814479440) PASS；Stage 2／FR-12 母功能 **CLOSED WITH NOTES**；Stage 1 維持；REAL-*／Incident／VP-TR-005 維持；功能分支保留；含 Stage 1 Notes `17c6ab2`／`feb7e80` 一併入 master。 |
| 2026-12-02 | **`fr13_stage1_stock_history_query_v1`**：Owner 授權 FR-13 Stage 1；正式 FR＝FR-13；分支 `feature/individual-stock-history-stage1`；PRD／SPEC §9.2／SH 矩陣；`stock_history_query` 唯讀查詢；目標測 10 passed；全量見 §1.52 REGRESSION；**未** Schema／Migration／Excel／CLI；正式 DB 未存取；Commit／Push／PR／Merge 待 Owner。 |
| 2026-12-02 | **Independent CR（FR-13 Stage 1）**：對話 `0d03c70e-…`；**PASS WITH NOTES**（CR-N01～N06）；受審未 Commit WT＠`09dbb17`；Targeted 10／全量 459／1 skip；另背景全量 458／1 fail／1 skip（`test_10_…` 逾時）→ 重跑 PASS；**未**改碼／Commit。 |
| 2026-12-03 | **`fr13_stage1_review_resolution_v1`**：Owner Review Resolution；N05 改名中性語意＋`allocation_runs` 追溯；SPEC §9.2.4 Stage 2 `stock_id` 自然主鍵契約提案；修 Milestone C4 殘列；N04 timeout 史實登錄；本機 Commit／Candidate Freeze；**未** Push／PR／Merge／Stage 2 實作；正式 DB 未存取。 |
| 2026-12-03 | **`fr13_stage1_delta_cr_stage2_stock_master_v1`**：Independent Delta CR **PASS WITH NOTES**（`7884a0f3-…`；Gate ENTER_STAGE2）；Stage 2 `stock_master` ORM＋Alembic `c3d4e5f6a7b8`＋Upsert＋名稱聯集搜尋＋`stock_profiles`；Targeted **22 passed**；ruff Exit 0；全量 **471 passed／1 skipped**／105.77s；見 §1.54；Formal DB Migration／Push／PR／Merge／Stage 3／產品 Commit **未**執行。 |
| 2026-12-03 | **`fr13_stage2_freeze_independent_cr_v1`**：Stage 2 Candidate **`d73f932`** LOCKED；Freeze tip `f05b250`；Independent CR **PASS WITH NOTES**（`ce622a16-…`）；全量 **471 passed／1 skipped**；見 §1.55；Gate 當時＝ENTER_STAGE3_NOT_AUTHORIZED；正式 DB 未存取。 |
| 2026-12-03 | **`fr13_stage3_stock_report_core_v1`**：Owner 授權 Stage 3；§9.2.5 契約；`stock_report_service`；RED 13 failed → GREEN 13 passed；FR-13 相關 **35 passed**；ruff Exit 0；全量 **484 passed／1 skipped**／125.88s；見 §1.56；Commit／Freeze／Push／PR／Merge／Stage 4～6／Independent CR **未**執行；正式 DB 未存取。 |
| 2026-12-04 | **`fr13_stage3_candidate_freeze_v1`**：Owner 接受 Development PASS WITH NOTES；產品 Candidate **`89d193a`** LOCKED；Freeze tip `924e988`；Temp Root 驗證 35 passed／ruff Exit 0；財務規範查核＝既有 PRD／SPEC 已涵蓋（未改公式）；正式 DB 未存取；見 §1.57（Temp 絕對路徑誤寫已於 Closeout 更正）。 |
| 2026-12-04 | **`fr13_stage3_independent_cr_closeout_v1`**：Owner 接受 Independent CR **PASS WITH NOTES**；Targeted 35；IDCR 全量 **478 passed／4 skipped**；Evidence 遷至私人 INDEX Temp Root 相對路徑 `fr13_s3_idcr_evidence_20261204`（9 檔 SHA match）；§1.57 公開錯誤路徑更正；documentation-only Commit；Stage 4／Push／PR／Merge **未**執行；見 §1.58。 |
| 2026-12-04 | **`fr13_stage4_stock_report_excel_v1`**：Owner 授權 Stage 4；§9.2.6；`stock_report_export_service`／`stock_report_writer`；RED 9 failed → GREEN 9 passed；全量 **493 passed／1 skipped**／115.33s；ruff Exit 0；Temp 樣本 `fr13_s4_dev_20261204/excel_samples`；見 §1.59；Commit／Freeze／Independent CR／Stage 5／Push／PR／Merge **未**執行；正式 DB 未存取。 |
| 2026-12-04 | **`fr13_stage4_candidate_freeze_v1`**：Owner 接受 Development PASS WITH NOTES；產品 Candidate **`86c7cb1`** LOCKED；Freeze tip 本列 Commit；契約查核＝§9.2.6／FR-12 §9.1.4 已涵蓋帳戶追溯與 merged 布局（未改 A～W）；Freeze 驗證 44 passed／ruff Exit 0；樣本保留；Independent CR／Stage 5／Push／PR／Merge **未**執行；正式 DB 未存取；見 §1.60。 |
| 2026-12-04 | **`fr13_stage4_independent_cr_closeout_v1`**：Owner 接受 Independent CR **PASS WITH NOTES**；Owner Excel Preview **ACCEPTED**；Targeted 44；IDCR 全量 **487 passed／4 skipped**；獨立 Excel **64／64 PASS**；Evidence＝`fr13_s4_idcr_evidence_20261204`；documentation-only Commit；Stage 5／整體 Owner UAT／Final Acceptance／Push／PR／Merge **未**執行；見 §1.61。 |
| 2026-12-04 | **`fr13_stage5_stock_cli_v1`**：Owner 授權 Stage 5；§9.2.7／§10.6；`report stock`＋menu 10；RED 10 failed → GREEN 10 passed；Targeted 56；ruff Exit 0；全量 **503 passed／1 skipped**／256.95s；Disposable CLI 樣本 `fr13_s5_dev_20261204`；Development CR **PASS WITH NOTES**；見 §1.62；Candidate Commit／Freeze／Independent CR／Stage 6／Push／PR／Merge **未**執行；正式 DB 未存取。 |
| 2026-12-04 | **`fr13_stage5_candidate_freeze_v1`**：Owner 接受 Development PASS WITH NOTES；產品 Candidate **`6f12fb9`** LOCKED；Freeze tip 本列 Commit；Menu 10 happy-path 證據 `fr13_s5_freeze_20261204`；Freeze 驗證 56 passed／ruff Exit 0；Independent CR／Stage 6／Push／PR／Merge **未**執行；正式 DB 未存取；見 §1.63。 |
| 2026-12-04 | **`fr13_stage5_independent_cr_closeout_v1`**：Owner 接受 Independent CR **PASS WITH NOTES**；CR-N01／N03 非阻擋；CR-N02 Clean Clone＠`6f12fb9`：`uv sync --locked`／ruff／pytest → **497 passed／4 skipped**（PRIVATE_FIXTURE_UNAVAILABLE）；保留原 20／20 與 503／1；Evidence＝`fr13_s5_idcr_20261204`＋`fr13_s5_idcr_isolate_20261204`；documentation-only Commit；Stage 6／Owner UAT／Final Acceptance／Push／PR／Merge **未**執行；見 §1.64。 |
| 2026-12-04 | **`fr13_stage6_uat_ui_fix_v1`**：Owner 授權 Stage 6 UAT UI；主選單對齊／模式提示／CR-N01；RED 4 failed → GREEN 4 passed；Targeted 47；ruff Exit 0；全量 **507 passed／1 skipped**／262.25s；證據 `fr13_s6_uat_ui_fix_20261204`；UAT 環境保留；Development CR **PASS WITH NOTES**；見 §1.65；Candidate／Freeze／Push／PR／Merge **未**執行；正式 DB 未存取。 |
| 2026-12-04 | **`fr13_stage6_uat_ui_delta_freeze_v1`**：Owner 接受 Development PASS WITH NOTES；Delta Candidate **`dc6b66a`** LOCKED；Freeze tip 本列 Commit；Stage 5 `6f12fb9` 未改寫；Freeze 驗證 47 passed／ruff Exit 0；畫面／UAT 環境保留；Independent CR／Owner UAT PASS／Final Acceptance／Push／PR／Merge **未**執行；正式 DB 未存取；見 §1.66。 |
| 2026-12-04 | **`fr13_stage6_error_msg_v1`**：Owner 要求錯誤訊息易讀性；`report_error_presentation`；選單／CLI 三行繁中；Allow Partial 僅 `_PARTIAL_ALLOWED_ISSUE_CODES`；Targeted 19／43；全量 **512 passed／1 skipped**；證據 `fr13_s6_error_msg_20261204`；UAT 環境保留；Development CR **PASS WITH NOTES**；見 §1.67；Freeze／Push／PR／Merge **未**執行；正式 DB 未存取。 |
| 2026-12-04 | **`fr13_stage6_error_msg_delta_freeze_v1`**：Owner 接受 Development PASS WITH NOTES；Delta Candidate **`ada6891`** LOCKED；Freeze tip 本列 Commit；`dc6b66a`／`6f12fb9` 未改寫；Freeze 驗證 19 passed／ruff Exit 0；UAT 環境保留；Independent CR／Final Acceptance／Push／PR／Merge **未**執行；正式 DB 未存取；見 §1.68。 |
| 2026-12-04 | **`fr13_stage6_uat_closeout_preflight_v1`**：Owner UAT **PASS**；接受 UI／Error 兩次 Independent Delta CR **PASS WITH NOTES**；N03 核對＝非實質缺陷；登錄 §1.69～1.71；產品碼＝`ada6891` 未改；documentation-only Commit；Delivery Preflight；Final Acceptance 見 §1.72；正式 DB 未存取；Incident／PENDING 維持。 |
| 2026-12-04 | **`fr13_final_acceptance_delivery_v1`**：Owner **Final Acceptance＝ACCEPT**；Accepted Candidate **`ada6891`**；方案 A 不改寫歷史；歷史路徑例外已更正並接受；documentation-only FA Commit；Push／PR／CI 見 §1.72；Merge 見 §1.73；正式 DB 未存取；Incident／PENDING 維持。 |
| 2026-12-05 | **`fr13_merge_final_closeout_v1`**：Owner 授權 Merge；Gate 通過；PR #27 **MERGED**（merge commit **`ea16138`**；非 Squash／Rebase）；master CI **PASS** run `47461858650`；FR-13 **CLOSED WITH NOTES**；Evidence／UAT 保留；documentation-only Closeout；正式 DB 未存取；Incident／PENDING 維持；見 §1.73。 |
| 2026-12-05 | **`fr14_stage2_final_closeout_v1`**：Owner 接受 IDCR **PASS WITH NOTES**；Private Sample 工程／Owner UAT **PASS**；Accepted Candidate **`763f8c6`**；CR-B01／B02／B03／N01／N02 **CLOSED**；`FR-14-PRIVATE-SAMPLE`＝**PASS**；Stage 2 **CLOSED WITH NOTES**；Failed／FAIL Evidence 保留；documentation-only Closeout；UAT DB／output／Gate fixture／IDCR Evidence 保留；正式 DB 未存取；Stage 3／Push／PR／Merge **未**執行；見 §1.81～1.83。 |
| 2026-12-05 | **`fr14_stage3_fifo_adapter_dev_freeze_v1`**：Stage 3 FIFO adapter Development＋Candidate **`55a15bc`** LOCKED；Freeze tip **`e268075`**；Targeted 33／Ruff 0／REGRESSION **545／1**；Opening Lots Note 保留；正式 DB 未存取；Independent CR 當時未授權；見 §1.84～1.85。 |
| 2026-12-07 | **`fr14_stage3_independent_cr_v1`**：Independent CR **PASS WITH NOTES**；隔離 fair Regression **545／1**；Migration UPGRADE_OK；DB Guard 7／7；私人 Sample 36／19／NVDA35／SI33；Evidence Temp `fr14_s3_idcr_20261205`；Owner 預覽 `fr14_s3_idcr_fifo_20261207`；**未**改產品碼；見 §1.86（Closeout 登錄）。 |
| 2026-12-07 | **`fr14_stage3_final_closeout_v1`**：Owner 接受 IDCR **PASS WITH NOTES**；Owner FIFO Preview **ACCEPTED**；Accepted Candidate **`55a15bc`**；Stage 3 **CLOSED WITH NOTES**；Notes 保留；documentation-only Closeout；UAT／Gate／IDCR Evidence／Backup Root 保留；正式 DB 未存取；Stage 4／Push／PR／Merge **未**執行；見 §1.86。 |
| 2026-12-07 | **`fr14_stage4_cr_b01_idcr_closeout_v1`**：Independent Delta CR **PASS WITH NOTES**；CR-B01 **FIXED／CLOSED**；隔離 Regression **567／1**＠worktree `e1e50c6`（產品碼＝`bb79782`）；私人 Sample 財務／Owner Preview **ACCEPTED**；Failed `692e876`／FAIL Evidence 保留；見 §1.92。 |
| 2026-12-07 | **`fr14_stage4_final_closeout_v1`**：Owner 接受 IDCR **PASS WITH NOTES**；CR-B01 **CLOSED**；Accepted Candidate **`bb79782`**；Stage 4 **CLOSED WITH NOTES**；Notes 保留（含 Stage 5 匯出安全閘契約）；documentation-only Closeout；UAT／Gate／IDCR／FAIL Evidence／Backup Root 保留；正式 DB 未存取；Stage 5／Push／PR／Merge **未**執行；見 §1.92～1.93。 |
| 2026-12-08 | **`fr14_stage6_cli_product_integration_v1`**：Owner 授權 Stage 6；§9.3.10；`cb` CLI＋產品選擇／複委託選單；RED 9 failed → GREEN 11 passed；Targeted 49；ruff Exit 0；全量 **583 passed／1 skipped**／106.93s；Evidence `fr14_s6_cli_dev_20261208`；Development CR **PASS WITH NOTES**；見 §1.97；Candidate／Freeze 見 §1.98；Independent CR／Owner Acceptance／正式 Migration／Push／PR／Merge **未**執行；正式 DB 未存取。 |
| 2026-12-08 | **`fr14_stage6_candidate_freeze_v1`**：Development PASS WITH NOTES 後 Candidate LOCKED；Freeze tip 本列；Freeze 驗證 11 passed／ruff Exit 0／REGRESSION 583／1；Independent CR／Owner Acceptance／CLOSED／Push／PR／Merge **未**執行；正式 DB 未存取；見 §1.98。 |
| 2026-12-08 | **`fr14_stage6_uat_ux_fix_v1`**：Owner UAT BLOCKED（訊息閃失／匯入提示不足）；根因 early-return 無 pause＋裸路徑；RED→GREEN；互動選單 E2E 36／19／PASS／報表；Targeted 17；ruff Exit 0；全量 **589 passed／1 skipped**／125.97s；Development CR **PASS WITH NOTES**；見 §1.99；新 Candidate／Freeze 見 §1.100；原 `d5c036d`／`0abef29`／IDCR Evidence 保留；Independent Delta CR／Owner Acceptance／CLOSED／Push／PR／Merge **未**執行；正式 DB 未存取。 |
| 2026-12-08 | **`fr14_stage6_final_closeout_v1`**：Owner 裁示 UAT **PASS WITH NOTES**／Final Acceptance **ACCEPTED**／Blocking 0；Accepted Candidate **`6e41b15`**；Stage 6 **CLOSED WITH NOTES**；原 `d5c036d`／首次 IDCR／BLOCKED UAT／Delta IDCR 史保留；documentation-only Closeout；正式 DB 未存取；見 §1.101。 |
| 2026-12-08 | **`fr14_pr28_merge_v1`**：Owner 授權 Merge；PR #28 **MERGED**（merge commit **`c844a13`**）；master CI **PASS** run `47964396375`；Accepted `6e41b15` 產品碼等價；完整歷史保留；見管理審查 PASS WITH NOTES。 |
| 2026-12-08 | **`fr14_final_closeout_v1`**：Owner 授權母功能 Final Closeout；FR-14＝**CLOSED WITH NOTES**；登錄 PR／Merge／CI；Milestone C9 對齊；documentation-only Commit／Push／CI；正式 Migration／Incident／PENDING 維持；見 §1.102。 |
| 2026-12-08 | **`pr29_dev_db_policy_merge_closeout_v1`**：Owner 授權 PR #29 Merge／Final Closeout；Accepted Candidate **`8e10129`**；Merge **`d5797d4`**；PR HEAD／Freeze tip **`c54fa0f`**；PR CI `48007741008`／Merge CI `48034009968`；Owner UAT **PASS WITH NOTES**（6／5／1／212／0＋FIFO／CSV／4 DRAFT）；結案 **CLOSED WITH NOTES**；Incident／VP-TR-008 維持；VP-TR-005／009／CR-06C 維持；產品碼零 diff；見 §1.105～1.106。 |

### 1.143 ENG-GOV-DELTA-02（資料分級／路徑揭露／正式啟動手冊；純文件）

| 欄位 | 內容 |
|---|---|
| 日期 | 2026-12-15 |
| Base | 9a4e7fe（origin/master） |
| 範圍 | 純文件治理；不改產品碼／測試／依賴／CI／Schema／Migration |
| RED／GREEN | **N/A（主張）** — Workflow §2.9.1 純文件例外；待 Independent Delta Review 裁決；**禁止**自行標 PASS |
| 變更摘要 | SECURITY_POLICY L0～L4＋§3.1；README §6 launch 手冊（範本由 Release 部署交付；不入 Repository）；Workflow／Backup／AGENTS／Pending／STANDARDS 交叉引用 |
| 正式資料 | **未**存取正式 DB／私人 fixture／正式執行環境 |
| 品質閘 | 見授權 Workspace eng_gov_delta_02/ 證據 |
| Owner Governance | 原則接受；排除 Repository 內可執行腳本；啟動範本僅 Workspace／Release 部署證據 |
| §2.9.1 | Owner 明確同意申請純文件例外；Independent Delta Review 核對後始得裁決 N/A；此前本機完整 Regression **PENDING** |
| Candidate Freeze | 本機 Commit 後登錄 tip；未授權 Push／PR／Merge |
| 下一步 | Independent Delta Review（ENG-GOV-DELTA-02） |

### 1.144 README Release Lifecycle（§6.6；純文件）

| 欄位 | 內容 |
|---|---|
| 日期 | 2026-12-15 |
| Base | `b45ecc4`（origin/master） |
| 範圍 | 純文件；不改產品碼／測試／腳本入庫／依賴／CI／Schema／Release Tag |
| 變更 | README §6.2 變數說明、§6.3 安全路徑範例、§6.6 Stage A～E；SECURITY／Workflow／AGENTS 交叉引用；帳號用語去綁定 |
| §2.9.1 | Owner 同意申請；Independent Delta Review 前本機完整 Regression **PENDING** |
| 啟動模板 | 僅授權 Workspace 交付；不入 Repository |
| 下一步 | Candidate Freeze → Independent Delta Review |
