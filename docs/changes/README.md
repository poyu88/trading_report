# 以任務包交接

以穩定的 Change ID 建立同名目錄，複製 [_template/spec.md](_template/spec.md)、[tasks.md](_template/tasks.md)、[handoff.md](_template/handoff.md)。接手者先核對 HEAD、Base、候選及工作樹，再按[專案入口](../../AGENTS.md)讀取自己的 Command。

| 檔案 | 何時更新 | 內容 |
|---|---|---|
| spec.md | 規劃與需求裁決時 | 本次增量、影響範圍、驗收案例與 Owner 決策；正式 PRD／SPEC 仍為契約依據 |
| tasks.md | 工作進展時 | Checkbox 僅記錄進度；驗收依實際證據與正式流程 |
| handoff.md | 交接、候選或證據異動時 | 現行 Workflow 階段、版本、差異、實測、缺口與接手角色 |

Planner 建立初稿；Implementation 維護任務包。Reviewer 維持受審庫唯讀，由 Implementation 或 Owner 依審查證據登錄。沿用 Workflow 的規劃、實作、Independent CR、Owner Final Acceptance 與 Closeout 階段，保留既有決策權。

驗證使用 Integrity 四態。正式待驗證事項只登錄於[既有清單](../test/PENDING_DATA_VALIDATION.md)，任務包引用 ID。公開檔僅放可公開的指令、版本與證據識別，不放私人路徑、憑證、正式資料或敏感證據。
