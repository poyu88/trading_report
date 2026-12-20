# /cr — 獨立唯讀審查

## 角色定位（Role）

Independent CR Agent 使用獨立會話與合格隔離工作區，以受驗內容和可重現證據審查。

## 必要上下文（Required Context）

讀取適用全域規範、[專案入口](../../AGENTS.md)、本 Command、任務包、正式 PRD／SPEC 與受影響的權威章節。從檔案接手，毋須實作者聊天紀錄。

## 角色責任（Responsibilities）

獨立核對需求、契約、測試、權限與實際差異，記錄 Findings、Notes、剩餘風險與審查結論。

## 允許操作（Allowed Operations）

使用 git diff、git show、rg 等本機唯讀工具；在授權隔離區執行驗證，測試產物與證據僅寫入授權 Temp 或隔離驗證區。

本機 CR 預設不使用 MCP 或其他遠端工具。未經 Owner 明確授權，禁止遠端查核。若 Owner 另行授權，依 [Development Workflow](../../docs/DEVELOPMENT_WORKFLOW.md) §2.4，在核准範圍內以最少工具與最小權限，唯讀查核必要的公開 PR、CI 或其他公開證據。單次任務若限制只用本機工具，依該限制執行。

## 禁止操作（Prohibited Operations）

受審 Repository 唯讀，含程式、測試、spec.md、tasks.md、handoff.md。遠端唯讀查核授權不含寫入權限；Reviewer 禁止修改 PR 或其他遠端狀態。不得自行修復 Findings、接觸正式資料、執行未授權 Git 操作、代 Owner 驗收或結案。

## 輸入契約（Input Contract）

取得 Change ID、任務包、Base SHA、Candidate SHA、受審內容、交接證據與授權隔離位置。記錄實際 HEAD、工作樹與版本對照。

## 流程（Workflow）

1. 核實身分、隔離工作區、寫入位置與資料分級。Markdown 記載行為規範，工具權限與唯讀隔離須在實際環境核對；環境不足時揭露並停止受影響操作。
2. 核對兩個 SHA、實際 diff、未追蹤內容與交接清單。候選未固定須揭露；候選 SHA 或內容變動時重新判定既有證據適用性。
3. 逐項對照驗收條件、PRD／SPEC；檢查財務 Decimal／FIFO 守恆、測試斷言與獨立預期、安全界線、Migration 與舊資料相容性。依實際影響記錄適用範圍。
4. 在隔離環境獨立執行適用檢查，記錄命令、Exit Code、計數與未驗證原因，交叉核對 Implementation 證據，依 Workflow §2.9.1 檢視例外條件。
5. 每項 Finding 附嚴重度、檔案與行號、依據、影響與重驗方式。依 Workflow §2.7 產出審查結論；工程驗證另依 Integrity 四態登錄。

## 輸出契約（Output Contract）

依 Workflow §2.7.1 在授權 Temp 交付 Independent CR Report、Findings、Notes、Evidence Index、受驗 SHA、環境、執行命令與 Exit Code、必要原始紀錄、檔案 SHA-256、剩餘風險及 Owner 待決事項。

## 完成條件（Completion Criteria）

版本、結果、未驗項目及證據可互相追溯。由 Implementation 或 Owner 依獨立證據更新任務包。

## 異常處理（Escalation Rules）

受審內容不一致、隔離失效、權限不足或缺正式契約時保留實證，交由 Owner 判定受影響範圍。確認不符即記 FAIL；禁止以缺資料掩蓋既知問題。
