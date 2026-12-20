# trading_report

將券商對帳單匯入本機 SQLite，依帳戶配對 FIFO，輸出年度、個股與稽核報表。初次使用可從 §4 安裝開始，正式操作請依 §6。

**整合與驗收基準**：最新整合位置為 `origin/master`，實作前核對本機快照與 HEAD。先前手冊記載的最後已驗收基準為 `b45ecc4`，Production Readiness 的歷史交接點為 `8c35108`。後續整合提交的驗收狀態須另核對 Owner 證據。

**正式資料**：正式 CLI、DB、報表與原始對帳單僅供 Owner 於可信正式環境操作。開發與審查使用隔離工作區；禁止搜尋正式資料位置或將私人路徑寫入任務包。[資料分級與正式路徑規範](docs/SECURITY_POLICY.md)

## 1. 專案簡介

支援本機交易匯入、正規化、FIFO 配對、例外追蹤與 Excel 匯出。

[查閱完整章節](docs/guide/operations.md#section-1)

## 2. 產品架構（台股 TW／複委託 CB）

台股（TW）及複委託（CB）各自管理資料庫、Schema、Migration 與費稅規則。匯入、配對及產表均依產品與帳戶分開。

[查閱完整章節](docs/guide/operations.md#section-2)

### 2.1 UAT 資料庫副本

隔離驗收使用一致性快照與事先備妥的測資，依[手冊 §6.5](docs/guide/operations.md#section-6-5)及 [SPEC](docs/spec/SPEC.md) §10.2／§11 辦理。

## 3. 技術架構、模組與資料流

資料從券商格式進入正規化層，寫入交易資料庫，再經配對服務投影成報表。手冊附模組與資料流。

[查閱完整章節](docs/guide/operations.md#section-3)

## 4. 系統需求與環境安裝

在 Windows、Python 3.11+ 與 uv 環境，從專案根目錄安裝並查看 CLI 入口。

```powershell
uv sync
uv run python -m backend.cli --help
```

[查閱完整章節](docs/guide/operations.md#section-4)

## 5. 專案目錄與正式／開發區分

開發工作區、正式 Release、正式資料與工程證據分開管理。

[查閱完整章節](docs/guide/operations.md#section-5)

## 6. 正式 CLI 啟動與日常使用

Owner 日常操作由已核准的正式啟動腳本進入選單。先確認執行環境、外部根與 TW／CB 相對配置。

[查閱完整章節](docs/guide/operations.md#section-6)

### 6.1 正式環境分層（勿混用）

[開啟手冊 §6.1](docs/guide/operations.md#section-6-1)

### 6.2 正式啟動腳本（建議日常入口）

[開啟手冊 §6.2](docs/guide/operations.md#section-6-2)

### 6.3 非互動正式 CLI（進階；仍須已設定外部根）

[開啟手冊 §6.3](docs/guide/operations.md#section-6-3)

### 6.4 開發模式（摘要）

[開啟手冊 §6.4](docs/guide/operations.md#section-6-4)

### 6.5 UAT／Agent 隔離（強制）

[開啟手冊 §6.5](docs/guide/operations.md#section-6-5)

### 6.6 Release 版本更新、啟動腳本切換與回復

[開啟手冊 §6.6](docs/guide/operations.md#section-6-6)

## 7. 現有功能與操作流程（Current Features）

台股與複委託各有匯入、配對及報表入口。手冊列出選單操作與 Owner 既有觀察。

[查閱完整章節](docs/guide/operations.md#section-7)

## 8. 支援券商、帳單格式與標準模板

依產品及來源選用對應的券商 Profile，匯入前核對必要欄位與格式。

[查閱完整章節](docs/guide/operations.md#section-8)

## 9. 券商辨識、帳戶解析與跨產品隔離

來源辨識與帳戶解析依既有優先序；同券商多帳戶仍各自配對。

[查閱完整章節](docs/guide/operations.md#section-9)

## 10. FIFO、有效性偵測與財務驗證

重跑 FIFO 後檢查未配對項目、庫存、價金與費用守恆。年度報表在完整模式下遇到適用的阻擋例外（blocking）時會拒絕輸出。此時只有明確使用 `--allow-partial`，且 FIFO 執行紀錄有效，才會產出 DRAFT 報表與 FIFO 例外明細。

[查閱完整章節](docs/guide/operations.md#section-10)

## 11. 年度／個股報表與 Excel 輸出

由產品線選擇年度或個股全歷史報表，並核對明細與稽核輸出。

[查閱完整章節](docs/guide/operations.md#section-11)

## 12. 來源追溯、去重與歸檔

由來源檔與交易列追溯匯入結果。跨檔去重限制見 VP-TR-009。

[查閱完整章節](docs/guide/operations.md#section-12)

## 13. 資料庫備份、還原與安全重建

備份、還原與重建前先核對產品、目標資料庫及一致性快照。正式資料操作由 Owner 執行。

[查閱完整章節](docs/guide/operations.md#section-13)

## 14. 常見錯誤與排除

依錯誤訊息查對 Profile、資料路徑、過期配對及報表阻擋原因。

[查閱完整章節](docs/guide/operations.md#section-14)

## 15. 工程開發規範索引（Development Guidelines）

先讀 [AGENTS.md](AGENTS.md)，依角色載入一份 Command，再讀[指定任務包](docs/changes/README.md)。PRD、SPEC、TDD、Security 與工程政策由[權威文件索引](docs/policy/README.md)按需查閱。

| 角色 | Cursor | Codex／Claude Code 指令範例 |
|---|---|---|
| Planner | `/plan` | 「擔任 Planner，遵守全域與專案 AGENTS.md，讀取 .cursor/commands/plan.md，依指定需求及 Change ID 建立任務包。」 |
| Implementation Agent | `/impl` | 「擔任 Implementation Agent，遵守全域與專案 AGENTS.md，讀取 .cursor/commands/impl.md 與 `docs/changes/<change-id>/`，依規格實作及交接。」 |
| Independent CR Agent | `/cr` | 「在獨立會話擔任 Independent CR Agent，遵守全域與專案 AGENTS.md，讀取 .cursor/commands/cr.md 與 `docs/changes/<change-id>/`，執行唯讀審查。」 |

在 Cursor 的任務文字中明列 Change ID 或目錄；其他工具可直接讀取同一份 Markdown。跨模組影響依專案入口查閱領域契約。

歷史證據可依主題查閱 [FIFO UAT](docs/test/PR7_FIFO_UAT.md)、[玉山 RCA](docs/test/RCA_esun_fifo_finance.md)、[群益 RCA](docs/test/RCA_capital_fifo_finance.md) 與[風格對齊稽核](docs/audit/CODING_STANDARDS_ALIGNMENT.md)。

## 16. 已知限制（Known Limitations）

FR-16～19 已工程結案，部分私人或正式 UAT、永久封存仍待完成。跨檔去重見 VP-TR-009；正式環境持久化與業務 UAT 見 VP-TR-010。[正式待驗證登記](docs/test/PENDING_DATA_VALIDATION.md)

[查閱完整章節](docs/guide/roadmap.md#section-16)

## 17. 未來開發 Roadmap（DEFERRED／NOT IMPLEMENTED）

已結案需求沿用原裁定。交易更正、庫存補登與未完成的對帳案例依既有 Roadmap 排定；正式實作以 PRD／SPEC 與 Owner 裁示為準。

[查閱完整章節](docs/guide/roadmap.md#section-17)

## 18. 後續交接（Handoff）

交接前核對 HEAD、分支與整合基準。[本次治理任務包](docs/changes/governance-context-refactoring/handoff.md) 記錄本地差異及未驗項目。

[查閱完整章節](docs/guide/roadmap.md#section-18)
