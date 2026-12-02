# Engineering Backlog — trading_report

本檔追蹤**工程治理／基礎設施**層之 DEFERRED 與跨專案整合項。  
**不是**產品需求清單（產品需求以 [`prd/PRD.md`](prd/PRD.md) 為準）。  
**不是**第二套待驗證清單（工程四態待驗證以 [`test/PENDING_DATA_VALIDATION.md`](test/PENDING_DATA_VALIDATION.md) 為準）。

---

## Active / Deferred

| ID | 項目 | 狀態 | 說明 |
|---|---|---|---|
| EB-TR-001 | Temporary Artifact Lifecycle — Cross-Project Integration | **DEFERRED** | 見下方 |

> **產品功能不在本檔執行追蹤。** 例如「庫存與持股成本報表」等產品待辦以 [`prd/PRD.md`](prd/PRD.md)／產品 Roadmap 為準；現況維持 **DEFERRED**，**不得**因出現於本檔附註而視為已授權開發。本檔僅作工程治理／技術債追蹤。

---

## EB-TR-001 — Temporary Artifact Lifecycle Cross-Project Integration

| 欄位 | 值 |
|---|---|
| Status | **DEFERRED** |
| Local Extension（本產品） | [`BACKUP_AND_ARTIFACT_POLICY.md`](BACKUP_AND_ARTIFACT_POLICY.md) §7；[`AGENTS.md`](../AGENTS.md)；[`DEVELOPMENT_WORKFLOW.md`](DEVELOPMENT_WORKFLOW.md) §2.10／§3／§5.1 |
| Upstream Integration | **DEFERRED** |
| Target | [`python-engineering-template`](https://github.com/poyu88/python-engineering-template) |
| Out of scope this round | 修改 Stock Analysis；修改共用母版；發布新版共用工程治理；建立第二套治理制度；提前統一／覆寫任一專案本地規範 |

### 啟動整合前置條件（須**全部**滿足）

1. Trading Report 暫存資料生命週期規範已完成 Commit、PR、Merge、驗收及 Closeout。  
2. Stock Analysis 已完成自身暫存資料生命週期規範的更新、驗收及 Closeout。  
3. 兩個專案各自的權威規範及實際清理經驗均已確立。  
4. Owner **另行授權**啟動跨專案規範整合。  

條件未齊前：**禁止**兩專案規範差異比較、修改母版、發布新版共用規範、母版回灌，或提前統一／覆寫任一專案本地規範。

### 未來整合範圍（前置條件齊備且 Owner 授權後）

1. Trading Report 本地 Temporary Artifact Lifecycle 補充規則  
2. Stock Analysis 既有清理規則  
3. `python-engineering-template` 既有備份及暫存政策  
4. 清理授權模型（持續性 vs 歷史私人資料）  
5. Evidence 保留契約  
6. Closeout／Completion Report 清理責任  

**不**自行提高 `STANDARDS_VERSION.md` 母版版本號。

---

## Maintenance

- 新增 DEFERRED **工程治理／技術債**項時追加列；結案時改狀態並附短 Git SHA／PR 參考（若有）。  
- **不得**把產品需求列為本檔可執行待辦；產品狀態以 PRD／Roadmap 為準。  
- 私人路徑與清理明細**不得**寫入本檔。  
