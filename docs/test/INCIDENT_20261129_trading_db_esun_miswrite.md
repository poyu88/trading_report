# Incident Record — 正式 trading.db 疑似誤寫（玉山 Apply）

| 欄位 | 內容 |
|---|---|
| Incident ID | `INC-20261129-TRADING-DB-ESUN-MISWRITE` |
| 狀態 | **OPEN**（不得因玉山 Fresh UAT PASS 自動結案） |
| 發現時間 | 2026-11-29（約 15:10～15:24 UTC+8） |
| 分支 | `feature/esun-broker-import-a3-b2`（基底 `master`＠`1c19082`） |
| 清理／復原 | **未執行**（Owner 禁止；待授權） |

---

## 1. 已確認事實（僅既有執行紀錄）

| 項目 | 證據摘要 | 判定 |
|---|---|---|
| 是否開啟正式 `data/trading.db` | 2026-11-29 曾以 `sqlite3`／SQLAlchemy 路徑掃描讀取；`Get-Item data/trading.db` 顯示 mtime **2026/11/29 15:10:02** | **是（讀）** |
| 是否寫入正式 `trading.db` | 同輪錯誤 `import apply` 後，掃描顯示 `data/trading.db` **batch_hit=1**，疑似 batch_id **`cb3de0b3-9b04-4aff-bfa3-1c52d5409cad`**；交易筆數當時觀測 **trades=569**、**batches=5** | **高度可信：是（寫）** |
| 是否已執行污染清理 | Owner 指示後停止；未 DELETE／UPDATE／DROP／VACUUM／還原 | **否** |
| 是否開啟 VP-TR-005 baseline／work | 未以 VP-TR-005 專案流程開啟；路徑掃描曾列舉含 `data/uat/migration_match_type/...` 等 `*.db` 並對多檔執行唯讀 `SELECT`（查 batch_id） | **VP-TR-005 專項：否；廣義歷史 UAT 唯讀接觸：是** |
| 是否開啟 PR7 副本 | 掃描列出 `data/uat/pr7_fifo/*.db` 等；對含表之 DB 做 batch_id 查詢 | **唯讀列舉／查詢：是；寫入：無證據** |
| 歷史庫：查詢 vs Migration vs 修改 | 對多個歷史／UAT `*.db` 僅見唯讀 `SELECT`／路徑列舉；**未**執行 `alembic upgrade`／downgrade 於那些庫；**未**見 DELETE／UPDATE／寫入 | **查詢：是；Migration：否；資料修改：無證據** |
| PENDING 登錄 | 已登錄 `docs/test/PENDING_DATA_VALIDATION.md` → **VP-TR-008** | 沿用既有 Pending；不另建制度 |

### 疑似誤寫操作

- 指令意圖：隔離 DB `data/uat/esun_import/esun_a3_b2.db` 的玉山 `import apply`。
- 實際 CLI 形式：`uv run python -m backend.cli --db <iso.db> import apply ...`（**root `--db` 在 subparser 前**）。
- 根因（後續純 Parser 診斷確認）：subparser `--db default=None` **覆蓋** root 已指定之路徑 → `args.db is None` → `resolve_db_path` **靜默回退** `data/trading.db`。
- 同輪亦設定 `TRADING_SOURCE_ARCHIVE_DIR` 至 UAT archive；歸檔本身可能寫入隔離目錄，但 DB 寫入目標錯誤。

### 已知識別子（待 Owner 授權後再核對，本 Incident **不再開正式 DB**）

| 項目 | 值 |
|---|---|
| 疑似 batch_id | `cb3de0b3-9b04-4aff-bfa3-1c52d5409cad` |
| 來源檔 | `input/玉山.xlsx` |
| 來源 SHA-256 | `6bb26e7317b2f629aa862a4e62771db9f6e7bc5abcbf7905227267ad99e0d2cf` |
| Profile | `esun_xlsx_v1`＠v1 |
| 帳戶標籤（當時 apply） | `UAT_ESUN` |
| 券商 | `玉山` |
| 觀測時間窗 | 約 2026-11-29 15:10（trading.db mtime） |

### Sidecar

- 正式 DB 若處於 WAL 模式，誤寫可能伴隨 `trading.db-wal`／`trading.db-shm` 變更。
- **本 Incident 未再開啟或雜湊 sidecar**；是否產生／修改標 **PENDING**。

### 已提出但未執行／被拒絕

| 操作 | 狀態 |
|---|---|
| argparse 四排列診斷＋正式 DB 內 batch 明細查詢（合併指令） | **User skipped／拒絕** |
| 污染清理 DELETE／還原 | **未執行（禁止）** |
| 再次開啟 trading.db 取證 | **Owner 禁止；停止** |

---

## 2. 可能影響範圍（推測；非已核對）

- `import_batches` 可能多一筆玉山真實檔批次。
- `raw_rows`／`trades` 可能各約 65 筆（與 Preview 一致之數量級）。
- `data/source_archive/` 可能已有同 SHA 歸檔（先前歷史亦可能存在；**是否本輪新寫入正式 archive 標 PENDING**）。
- **未**執行 FIFO／report 於該誤寫批次之證據 → 配對／報表是否受影響：**PENDING**。

---

## 3. 可信備份狀態

| 項目 | 狀態 |
|---|---|
| 誤寫前是否有當日 `data/backups` 快照 | **PENDING**（本輪未盤點；禁止為取證再開 DB） |
| 產品備份 API／目錄 | 既有 `data/backups`；能否還原需 Owner 授權評估 |

---

## 4. 建議清理／復原方案（**僅提案；未授權不得執行**）

1. **先備份**：對現行 `data/trading.db`（含 wal／shm）做 Owner 指定離線複本。
2. **唯讀確認**：核對 batch_id、account、filename、file_sha256、trade_count 是否與上表一致。
3. **清理選項 A（最小）**：在單一交易內刪除該 `batch_id` 之 `trades`→`raw_rows`→`import_batches`（及該 account／broker 若為新建且無他用）。
4. **清理選項 B**：自誤寫前備份整庫還原（影響面更大）。
5. **驗收**：刪後 batch 不存在；既有非本批交易筆數／關鍵帳戶不變；integrity_check ok。

---

## 5. 所需 Owner 授權

- [ ] 授權再開正式 DB 唯讀確認污染範圍
- [ ] 授權執行備份
- [ ] 授權選定清理方案（A／B／其他）並執行
- [ ] 授權結案本 Incident

---

## 6. 根因修正狀態（工程；與 Incident 分離）

| 項目 | 結果 |
|---|---|
| 診斷 | root `--db` → `args.db=None` → 回退正式 DB |
| 修正 | `backend/cli.py`：subparser `--db` 改 `default=argparse.SUPPRESS` |
| 測試 | `tests/test_cli_db_path_isolation.py` |
| 歸檔隔離 | `TRADING_SOURCE_ARCHIVE_DIR`／`resolve_source_archive_dir()` |

本修正**不**自動清除已寫入之正式 DB 資料。
