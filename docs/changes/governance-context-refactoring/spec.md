# 三層治理與任務交接

- Change ID：governance-context-refactoring
- Base SHA：c49df7e40c92e26afdeeb75846a95a82ff944bf6
- 背景與目標：五份 Cursor Rules 全部常駐，README 混合操作步驟與工程交接。將共同紅線、單一角色 SOP、任務狀態分開載入。
- 範圍：專案入口、現役操作手冊、三個 Commands、領域 Rules、政策索引與任務範本；用既有登記表追蹤待驗證項目。
- 非目標：變更業務、依賴、CI、Hooks、財務契約、歷史證據、母版版本或全域設定。
- 權威與契約：[專案入口](../../../AGENTS.md)、[Workflow](../../DEVELOPMENT_WORKFLOW.md) §1.1／§2.9.1、[Integrity](../../AGENT_INTEGRITY.md)、[Backup Policy](../../BACKUP_AND_ARTIFACT_POLICY.md) §1.3／§7。
- 驗收條件：每個 Command 可獨立帶領角色完成交接；單一常駐安全提示；每個領域 glob 命中追蹤檔；手冊保留原編號、步驟及相對連結；以實際差異、靜態檢查及位元組比較佐證。
- 風險：舊章節連結、跨模組規則觸及、工作樹尚未固定、Cursor runtime 未驗。Reviewer 應依實際候選內容重核。
- Owner 已授權本機文件重整。Commit、獨立審查安排、正式例外與最終驗收留待 Owner 裁決。

## PR #49 獨立審查後的增量規格

原受審 Candidate 為 `52b16731be8b363650867f39088615330c61a4a9`。Independent CR 結論為 **FAIL**；Owner 接受 F-01、F-02，授權本機文件修正與靜態自測。

- **F-01**：以 [Workflow](../../DEVELOPMENT_WORKFLOW.md) §2.4 為準。僅授權本機審查時不用 MCP 或遠端工具；另有明確授權時，限必要的公開唯讀證據。兩種情況均禁止修改受審庫、PR 或其他遠端狀態。
- **F-02**：依 [SPEC](../../spec/SPEC.md) ANN-21 與[操作手冊](../../guide/operations.md) §11，年度報表完整模式遇適用 blocking 拒絕輸出。相同例外下，須明確指定 `--allow-partial` 且符合既有契約，才產出 DRAFT 與 FIFO 例外明細。
