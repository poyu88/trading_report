# Incident Record — 正式 trading.db 疑似誤寫（玉山 Apply）

| 欄位 | 內容 |
|---|---|
| Incident ID | `INC-20261129-TRADING-DB-ESUN-MISWRITE` |
| 狀態 | **CLOSED WITH NOTES**（Owner 2026-12-08 裁示結案） |
| 發現時間 | 2026-11-29（約 15:10～15:24 UTC+8） |
| 結案時間 | 2026-12-08 |
| 分支 | `feature/esun-broker-import-a3-b2`（基底 `master`＠`1c19082`） |
| 清理／復原 | **不執行**（Owner 接受風險；不再採用舊 DB 為正式資料來源） |

---

## 1. 已確認事實（僅既有執行紀錄）

| 項目 | 證據摘要 | 判定 |
|---|---|---|
| 是否開啟正式 `data/trading.db` | 2026-11-29 曾以 `sqlite3`／SQLAlchemy 路徑掃描讀取；`Get-Item data/trading.db` 顯示 mtime **2026/11/29 15:10:02** | **是（讀）** |
| 是否寫入正式 `trading.db` | 同輪錯誤 `import apply` 後，掃描顯示 `data/trading.db` **batch_hit=1**，疑似 batch_id **`cb3de0b3-9b04-4aff-bfa3-1c52d5409cad`**；交易筆數當時觀測 **trades=569**、**batches=5** | **高度可信：是（寫）** |
| 是否已執行污染清理 | Owner 指示後停止；未 DELETE／UPDATE／DROP／VACUUM／還原 | **否（結案後亦不執行）** |
| 是否開啟 VP-TR-005 baseline／work | 未以 VP-TR-005 專案流程開啟；路徑掃描曾列舉含 `data/uat/migration_match_type/...` 等 `*.db` 並對多檔執行唯讀 `SELECT`（查 batch_id） | **VP-TR-005 專項：否；廣義歷史 UAT 唯讀接觸：是** |
| 是否開啟 PR7 副本 | 掃描列出 `data/uat/pr7_fifo/*.db` 等；對含表之 DB 做 batch_id 查詢 | **唯讀列舉／查詢：是；寫入：無證據** |
| 歷史庫：查詢 vs Migration vs 修改 | 對多個歷史／UAT `*.db` 僅見唯讀 `SELECT`／路徑列舉；**未**執行 `alembic upgrade`／downgrade 於那些庫；**未**見 DELETE／UPDATE／寫入 | **查詢：是；Migration：否；資料修改：無證據** |
| PENDING 登錄 | `docs/test/PENDING_DATA_VALIDATION.md` → **VP-TR-008**＝**PASS**（Owner 裁示結案） | 見本檔 §7 |

### 疑似誤寫操作

- 指令意圖：隔離 DB `data/uat/esun_import/esun_a3_b2.db` 的玉山 `import apply`。
- 實際 CLI 形式：`uv run python -m backend.cli --db <iso.db> import apply ...`（**root `--db` 在 subparser 前**）。
- 根因（後續純 Parser 診斷確認）：subparser `--db default=None` **覆蓋** root 已指定之路徑 → `args.db is None` → `resolve_db_path` **靜默回退** `data/trading.db`。
- 同輪亦設定 `TRADING_SOURCE_ARCHIVE_DIR` 至 UAT archive；歸檔本身可能寫入隔離目錄，但 DB 寫入目標錯誤。

### 已知識別子（歷史紀錄；結案後不再取證）

| 項目 | 值 |
|---|---|
| 疑似 batch_id | `cb3de0b3-9b04-4aff-bfa3-1c52d5409cad` |
| 來源檔 | `input/玉山.xlsx` |
| 來源 SHA-256 | `6bb26e7317b2f629aa862a4e62771db9f6e7bc5abcbf7905227267ad99e0d2cf` |
| Profile | `esun_xlsx_v1`＠v1 |
| 帳戶標籤（當時 apply） | `UAT_ESUN` |
| 券商 | `玉山` |
| 觀測時間窗 | 約 2026-11-29 15:10（trading.db mtime） |

---

## 2. 可能影響範圍（推測；非已核對；結案後不再調查）

- `import_batches` 可能多一筆玉山真實檔批次。
- `raw_rows`／`trades` 可能各約 65 筆（與 Preview 一致之數量級）。
- `data/source_archive/` 可能已有同 SHA 歸檔。
- FIFO／報表是否受影響：**未核對；Owner 接受不調查**。

---

## 3. 可信備份狀態

| 項目 | 狀態 |
|---|---|
| 誤寫前是否有當日 `data/backups` 快照 | **未盤點（結案後不再取證）** |
| 產品備份 API／目錄 | 既有 `data/backups`；本 Incident **不**執行還原 |

---

## 4. 清理／復原方案（歷史提案；**結案後不採行**）

1. 先備份 → 唯讀確認 → 最小刪除該 batch／或整庫還原 → 驗收。
2. **Owner 2026-12-08**：不進行污染調查、清理及復原。

---

## 5. Owner 授權（結案裁示）

- [x] **不**再開舊 `data/trading.db` 唯讀確認污染範圍
- [x] **不**執行備份／清理／復原
- [x] 接受風險：既有 DB 均為開發／測試用途；產品需求告一段落後，Owner 才以正式原始交易資料建立**全新**正式 DB
- [x] 授權結案本 Incident

---

## 6. 根因修正狀態（工程；與 Incident 分離）

| 項目 | 結果 |
|---|---|
| 診斷 | root `--db` → `args.db=None` → 回退正式 DB |
| 修正 | `backend/cli.py`：subparser `--db` 改 `default=argparse.SUPPRESS` |
| 測試 | `tests/test_cli_db_path_isolation.py` |
| 歸檔隔離 | `TRADING_SOURCE_ARCHIVE_DIR`／`resolve_source_archive_dir()` |
| 後續政策（2026-12-08） | CLI 預設改為隔離開發 DB（`data/uat/tw_dev.db`／`data/uat/complex_brokerage/cb_dev.db`）；`data/trading.db`／`data/complex_brokerage.db` 仍為 reserved 正式路徑並由寫入閘門拒絕 |

本修正**不**清除已寫入之舊 `trading.db` 資料；依 Owner 裁示亦不清理。

---

## 7. 結案 Notes

1. 工程根因（parser 覆蓋）已修；**資料面清理刻意不做**。
2. 舊 `data/trading.db` **不得**再視為正式資料來源；日後正式庫須新建。
3. 歷史 Evidence／私人資料／既有 UAT DB **保留**；本結案**不**授權刪除。
4. VP-TR-005／VP-TR-009／CR-06C 等獨立待辦**不**因本結案自動 PASS。
5. 後續交付（2026-12-08）：開發預設 DB 政策／CLI UX 經 PR [#29](https://github.com/poyu88/trading_report/pull/29) Merge **`d5797d4`**（Accepted **`8e10129`**）入 master；本 Incident 狀態維持 **CLOSED WITH NOTES**；VP-TR-008 維持 **PASS**。
