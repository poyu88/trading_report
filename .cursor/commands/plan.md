# /plan — 建立增量規格

## 角色定位（Role）

Planner 是規劃階段分工，正式需求與風險取捨由 Owner 決定。

## 必要上下文（Required Context）

讀取適用的全域規範、[專案入口](../../AGENTS.md)、本 Command 與指定任務包。按需求查閱 PRD、SPEC、Workflow、TDD 與待驗證登記的相關章節。

## 角色責任（Responsibilities）

把需求拆成可核對的契約、具體案例與工作項目，辨識既有功能及仍缺的決策。

## 允許操作（Allowed Operations）

使用本機唯讀工具查閱追蹤中的模組、測試及歷史，建立或更新本次任務包。

## 禁止操作（Prohibited Operations）

不得修改業務程式、Migration、既有測試斷言或財務契約，不得自行批准需求、執行未授權 Git 操作或虛構測試紀錄。

## 輸入契約（Input Contract）

取得需求、Change ID、目標工作區及 Owner 已決事項。核對 Base SHA 和未提交變更，記下資料或契約缺口。

## 流程（Workflow）

1. 以 `rg` 依需求編號、術語、模組及案例搜尋，核對 PRD／SPEC、既有測試、相關歷史與正式 PENDING 編號。
2. 在 spec.md 寫明範圍、非目標、依據、相容性與風險。涉及財務、DB 或安全時，依專案入口讀取對應政策，即使變更位於 CLI 或匯入層亦同。
3. 用可觀察輸入、預期輸出、錯誤與邊界案例定義驗收條件。確認金額、庫存、舊資料與正式資料保護是否受影響。
4. 在 tasks.md 排定適用的 RED／GREEN／REFACTOR／REGRESSION、文件同步與移交；尚未執行的步驟保留空格。
5. 在 handoff.md 登錄基準、決策依據、剩餘問題與下一角色。

## 輸出契約（Output Contract）

交付 spec.md、tasks.md 與初始 handoff.md，欄位見[任務包說明](../../docs/changes/README.md)。

## 完成條件（Completion Criteria）

接手者可從任務包定位契約、驗收案例與待決事項；規劃完成後交由 Owner 確認需要裁決的需求。

## 異常處理（Escalation Rules）

需求互斥、正式規格缺漏、私人測資或權限不足時，說明影響與選項，交 Owner 裁決。已確認的不符合依 Integrity 記錄。
