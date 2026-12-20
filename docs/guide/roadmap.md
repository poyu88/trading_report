# 產品限制、Roadmap 與歷次交接

以下保留先前 README 記錄當時的狀態與基準。當前工作請見[專案入口](../../README.md)。

<a id="section-16"></a>

## 16. 已知限制（Known Limitations）

- **年度報表／同日融資／TW・CB CLI・Excel**：FR-16～19 工程已 **CLOSED WITH NOTES**；私人／正式 UAT 與永久封存多仍 **PENDING**（**不重開**已結案 FR）。
- **VP-TR-009**：跨檔交易去重維持 **PENDING**。
- **永豐 `資買`／`資賣` Mapping GAP**：待確認（Accepted Notes；未完成）。
- **融券等未支援類型**：列例外，不自動入庫冒充。
- **交易更正／庫存補登正式 CLI**：尚未提供完整產品化流程（見 FUTURE）；期初庫存須核准真實成本，不得虛構。
- **完整歷史 all-accounts 正式年報等**：部分真實資料驗收項仍為 PENDING_DATA（非阻擋 Notes；見 PENDING 登記）。
- **不重新開啟**已結案 FR-12／13／14／15；新需求以 FR-16 起編號銜接（正式開發前須核對 PRD／SPEC 編號）。
- **GOV-01**（隔離開發流程 Workflow）：工程結案 **CLOSED**（PR [#37](https://github.com/poyu88/trading_report/pull/37)）；永久封存／INDEX／結案清理仍 **PENDING**（不重開任務）。
- **GOV-02**（備份與產物／角色與封存清理局部對齊）：工程結案 **CLOSED**（PR [#38](https://github.com/poyu88/trading_report/pull/38)；Accepted Candidate `6cd8793`；Merge `e2692e0`；master CI [49255734178](https://github.com/poyu88/trading_report/actions/runs/49255734178) **SUCCESS**＠`e2692e0`）；永久封存／INDEX／結案清理 **PENDING**；**不**提高 `STANDARDS_VERSION`（維持 `1.1.0-template`）；**不**全面母版 Adoption。
- **GOV-03／04／05**（`AGENTS.md`／本 README／`docs/AGENT_INTEGRITY.md`）＋Workflow §2.9.1 純文件 Regression 例外：工程結案 **CLOSED**（PR [#39](https://github.com/poyu88/trading_report/pull/39)；Accepted Candidate `296548b`；Merge `6a0e5ef`；master CI [49262886793](https://github.com/poyu88/trading_report/actions/runs/49262886793) **SUCCESS**＠`6a0e5ef`）；純文件例外**已生效**（合併後）；永久封存／INDEX／結案清理 **PENDING**；**不**重開 GOV-01／02；**不**提高規範版本。
- **Owner Archive Agent**：制度保留、暫緩啟用；啟用前由 Owner 於可信執行環境集中封存／INDEX／清理。
- **CR-N01**（PR #39）：**RESOLVED**（Lockfile 步驟恢復無條件驗證；歷史 Finding 保留於 ICR 證據）。
- **CR-N02**（PR #38 Note）：**CLOSED**（隨 PR #39 Merge 正式關閉）；Finding 歷史保留於 ICR 證據，不刪除。
- **`TRADING_REPORT_PRIVATE_ROOT`**：路徑解析／正式模式閘門**已實作**；Owner 已完成正式 CLI 啟動與相對路徑核對（見 §6）。**重新啟動後設定持久化**、**正式業務 UAT** 仍 **PENDING**；路徑核對 **≠** 財務／業務驗收完成。公開文件不得寫入正式資料實體路徑（SECURITY_POLICY §3.1）。

---

<a id="section-17"></a>

## 17. 未來開發 Roadmap（DEFERRED／NOT IMPLEMENTED）

> 狀態標記：**DEFERRED／NOT IMPLEMENTED**。需求編號暫定，正式開發前須核對 PRD／SPEC 與既有契約。
> README Roadmap **不取代** PRD／SPEC。後續開發只使用合成測資；不讀取或修改 Owner 正式 DB；不要求重新匯入正式交易。

### 建議工程順序（歷史；FR-16～19 已工程結案）

1. **FR-16**（P0）— 同日融資 FIFO 順序自動解析｜**CLOSED WITH NOTES**
2. **FR-17**（P1）— TW／CB 年度報表跨年度完整呈現｜**CLOSED WITH NOTES**
3. **FR-19**（P1）— Excel 報表規格整合（含 19.5）｜**CLOSED WITH NOTES**
4. **FR-18**（P1）— 統一 CLI 架構與操作契約｜**CLOSED WITH NOTES**
5. 其他未授權擴充（FUTURE 等）— **不重開**已結案 FR

後續產品工作以 FUTURE／新編號需求為準；正式業務 UAT 與持久化驗證另案（PENDING）。

---

### FR-16 — 同日融資 FIFO 順序自動解析（P0）｜CLOSED WITH NOTES

工程結案：PR [#42](https://github.com/poyu88/trading_report/pull/42) MERGED；master **`a100e4f`**；CI SUCCESS。永久封存／私人 UAT＝**PENDING**。**不重開**。

正式使用發現：同日融資缺少明確成交時間／序號時，現行 FIFO 可能**股數配對成功**但融資本金不一致。

錯誤例：`MARGIN_CROSS_VALIDATE_FAIL`、`MARGIN_PRINCIPAL_OVERSHOOT`；解析結果碼：`MARGIN_SAME_DAY_ORDER_AMBIGUOUS`／`UNRESOLVED`／`SEARCH_LIMIT`。

權威契約：PRD FR-16、SPEC §9.5／§9.5.1／§9.5.2。**不重開 FR-15**。**不**提前 FR-17／18／19。

- Stage 1：契約＋純函式 Resolver（合成 TDD）。
- Stage 2：接入 `match_fifo_for_account`／Run 稽核／fingerprint。
- Stage 3（本輪）：CLI／互動選單繁中診斷與推定說明；報表入口拒絕 FR-16 Blocking Run；Candidate Freeze。

需求要點：

- 保留跨日期 FIFO Pass1 及明確成交順序（不得覆寫明確 time／seq）。
- 同日可動交易以虛擬排序鍵搜尋；唯一經濟解可推定（財務契約推定，≠ 真實成交序）。唯一性採**逐片段**財務結果（N-01／方案 A）；不得僅以合計損益一致判定同一解。
- 多解／無解／逾搜尋上限（單日可動 ≤8；相依候選 ≤10000）→ 明確提示，不任意選擇、不採用部分搜尋。
- **不**修改原始成交時間、交易序號、來源順序、價金、費用、利息或淨收付。
- 支援部分賣出、不同融資成數及整數本金分配；不引入新本金公式。
- **不**放寬 FR-15 財務驗證；**不**允許 Allow Partial 繞過無效融資投影。
- **不得**要求使用者直接以 SQL 修改同日排序；診斷須給可執行下一步（補時間／序號後重匯入重跑）。
- 非互動 CLI：stdout JSON；繁中說明僅 stderr。無推定交易不顯示多餘訊息。

---

### FR-17 — TW／CB 年度報表跨年度完整呈現（P1）｜CLOSED WITH NOTES

工程結案：PR [#43](https://github.com/poyu88/trading_report/pull/43) MERGED；master **`4935b12`**；CI SUCCESS。永久封存／私人 UAT＝**PENDING**。**不重開**。權威：PRD FR-17、SPEC §9.6。

- 共同報表截止日（預設 today；多年度批次共用且只解析一次）；**不以**各買入年年底限制賣出。
- CLI／選單可指定共同 as_of；完整投影後依**原始買入年**歸屬。
- 僅最新有效**持久化** FIFO Run；報表不重跑 FIFO；CB 禁止記憶體重算替代。
- 財務閘在年篩前；未歸屬例外標示且批次不重複計入；零 DB 寫入。
- 合成樣本：`output/uat_fr17_stage2/`。

---

### FR-18 — 統一 CLI 架構與操作契約（P1）｜CLOSED WITH NOTES

工程結案：PR [#45](https://github.com/poyu88/trading_report/pull/45) MERGED；Merge／master **`2a970ed`**；Candidate `742592b`；Accepted tip `6ab96a6`；PR CI `49533194924`／master CI `49533839687` SUCCESS。N-01／N-02 ACCEPTED NOTE；本機 884／9 vs CI 883／10＝NOTE；私人／正式 UAT、永久封存＝**PENDING**。**不重開**。

台股／複委託採**共用 CLI Shell＋共用選單定義＋產品 Adapter**（`backend/cli_shell/`）；**不再**各自維護平行主選單。權威編號／標題見 `menu_catalog.py` 與 SPEC §10.7。

**Baseline**：`0703031`（含 FR-19 Merge）。**Stage 1**：Shell／Adapter。**Stage 2**：CB 批次／原件移置／FIFO freshness／多年／選股。**Stage 3**：D-04／D-05／D-09 落地（TW #6／#7／#13、CB #13、`cb.` 設定）。

#### 18.1 統一介面權威規格

優先擴充 README／SPEC／PRD；**不**另立重複完整規範。選單定義集中於 `backend/cli_shell/menu_catalog.py`。

#### 18.2 單層主選單（Owner 裁示；D-01／D-02）

- 三大分類僅**視覺分組**（區塊標題／分隔／留白）；同一畫面直接列 1～13。
- 產品主選單 **0** → 返回產品選擇；最外層 **0** → 離開程式。
- 共通編號（核准）：1 批次匯入；2 單一預覽；3 交易模板；4 匯入來源；5 FIFO；6 財務投影；7 對帳異常；8 匯出交易；9 年度報表；10 個股報表；11 設定；12 完整路徑；13 備份。
- 無契約功能明示不適用（CB 模板／標準 CSV＝N/A）；尚待實作**不得**誤標 N/A。
- **不**改變非互動 CLI、JSON stdout、財務／FIFO 契約及正式／測試隔離。

#### 18.3 複委託匯入比照台股｜DEFERRED／NOT IMPLEMENTED

- 預設 `input` 掃描；排除 `imported`／`review`／`failed`／`TEST_ONLY` 等。
- 多檔選擇、全選、取消全選；格式與券商辨識；沿用 default 帳戶政策。
- 批次預覽、確認、結果統計；提供股數、價金、費用及分幣別收付摘要。
- 成功匯入後依既有歸檔契約移至 `input/imported/<券商>/`；區分入帳成功與歸檔成功。
- 保留 SHA256、來源追溯、去重、部分成功及錯誤處置。
- 內部 source archive 與來源原件移置分別處理。
  （現況：已確認複委託成功匯入後，原始帳單可能仍留在 `input` 根目錄。）

#### 18.4 FIFO 操作一致性｜DEFERRED／NOT IMPLEMENTED

- 全部券商及帳戶／指定券商／指定帳戶；多帳戶批次；執行前 Preview。
- 顯示 current／stale／missing；預設僅更新 missing／stale；保留強制重配選項。
- 中文結果摘要與成功／異常／失敗／跳過統計；可查異常明細；**不跨帳戶配對**。

#### 18.5 年度及個股報表操作一致性｜DEFERRED／NOT IMPLEMENTED

- 自動列出交易涉及年度及買入歸屬年度；多年度選擇／全選／批次匯出。
- 股票代號、名稱、多股及全部選取；個股分檔／合併布局；共同截止日；匯出前 Preview。
- 成功／失敗／未執行統計；完整輸出路徑及開啟輸出資料夾。
- 依各產品既有契約提供完整／部分模式，不強制移植不適用的驗證規則。

#### 18.6 其他共通操作｜DEFERRED／NOT IMPLEMENTED

- 自然繁體中文；統一提示、清屏及返回邏輯。
- Audit 支援明確指定券商與帳戶（避免多券商皆 `default` 時歧義）。
- 互動選單直接顯示對帳及財務異常。
- Preview 淨收付依買賣方向及產品欄位語意正確加總。
- 預設值、路徑及來源管理共用。
- 非互動 CLI 維持純 JSON stdout 與 Exit Code 契約。
- 正式環境不得提供私人測試 Sample 快捷入口。

---

### FR-19 — TW／CB Excel 報表規格整合（P1）｜CLOSED WITH NOTES

交易明細吸收複委託優點；統計摘要以台股為基準擴充。
CLI／選單：`--report-version legacy|v2`（預設 legacy）。權威欄序：`backend/reports/field_schema_v2.py`／CB 對應模組。

**工程結案（2026-12-15）**：PR [#44](https://github.com/poyu88/trading_report/pull/44) MERGED；Merge／master tip **`0703031`**；PR CI `49492895699`／master CI `49493803959` SUCCESS（859 passed／10 skipped）。Accepted tip `7a27078`；Candidate `dfb5587`。N-01 ACCEPTED NOTE（共通匯出 mkdir；見 FR-18 D-08）。私人／正式 UAT、永久封存／INDEX＝**PENDING**。**不重新開啟** FR-16／17／19。

**前案**：FR-17 **CLOSED WITH NOTES**（PR #43／`4935b12`）。

#### 19.1 台股交易明細

- 移除無實際用途的大盤連動性欄位。
- 新增列類型及有意義的備註；新增帳戶、幣別及買賣成交價金。
- 保留現股／現沖／融資類別；買賣手續費、交易稅、利息及融資本金、年息；成本、收入、損益、獲利率及實際報酬率。

#### 19.2 複委託交易明細

- 保留列類型、備註、券商、帳戶、幣別、買入／賣出價金、八費獨立欄位。
- 評估買賣手續費拆分及獲利率欄位。
- **不**加入不適用的台股融資欄位。
- 列類型依既有產品四態契約；跨年度、股票股利、庫存來源、推定排序等可由備註說明，不混淆配對狀態。

#### 19.3 統計摘要

兩產品均應提供適用的完整摘要：券商、帳戶、幣別；買入總成本；已結清／未結清成本；已結清收入；已實現損益；已結清整體獲利率；已結清／未結清股數；買賣手續費及各項適用費用；費用合計。

- 複委託須依財務契約**逐項拆分**八費（不得只有合計）；可區分買賣方向的費用應評估分開呈現。
- 不同幣別分別統計，不直接加總。
- 整體報酬率＝合計損益÷相應成本（非各筆報酬率平均）；零成本或不適用不得虛構報酬率。

#### 19.4 Excel 格式

- 適當欄寬（避免 `########`）；千分位與小數位；百分比與正負損益；凍結標題列與篩選。
- 統一欄位命名、日期格式及檔名規則；未結清／不適用欄位清楚呈現；明細與摘要財務守恆驗證。
- 既有 A～W 欄位契約及 FR-14／15 財務契約**不得靜默變更**；新版欄位順序、相容性及正式輸出契約須經 Owner 確認後才能實作。

#### 19.5 個股報表原始交易資料輸出｜DEFERRED／NOT IMPLEMENTED

Owner 要求：複委託個股報表同時保留 **FIFO 配對明細**與**未經 FIFO 拆分的原始交易資料**。

- **per_stock 分檔模式**：每檔商品的 Excel 至少包含「統計摘要」「FIFO 交易明細」「原始交易資料」工作表。
- **merged 合併模式**：輸出**兩本** Excel——一本 FIFO 配對合併報表，另一本原始交易合併報表；皆依商品分工作表。
- 兩本報表須使用**相同**帳戶、商品範圍、截止日及輸出時間戳。
- 原始交易資料保留買賣方向、股數、價格、價金、各項費用、幣別、交割淨收付及可取得的來源追溯資訊。
- 原始交易**不得**因 FIFO 配對而拆分、重複、遺漏或修改。
- 保留分幣別統計及既有財務契約。
- 評估台股與複委託**共用**此報表輸出規格，避免產品間再次產生差異。
- 報表維持**零 DB 寫入**；匯出結果明確列出全部產生檔案。

---

### FUTURE — 交易更正及庫存補登｜DEFERRED／NOT IMPLEMENTED（優先級未定）

不納入 FR-16～19 必要實作範圍：

- 正式 CLI 提供既有交易更正；股票股利、期初庫存及其他合法庫存事件補登。
- 支援合理零成本庫存及實際取得日期；保留修改前後紀錄及來源追溯。
- 維持 FIFO 過期偵測；避免 Owner 直接改 SQL。
- **不**虛構買入交易、成本或交割金額。

---

### 既有未完成事項（維持原裁定）

| 項目 | 狀態 |
|---|---|
| VP-TR-009 跨檔交易去重 | **PENDING** |
| 永豐 `資買`／`資賣` Mapping GAP | 待確認 |
| 既有私人資料驗收及其他 Accepted Notes | 維持原裁定 |
| FR-12／13／14／15 | **不重新開啟**（已結案；新需求另編號） |
| GOV-01 永久封存／INDEX／結案清理 | **PENDING**（工程結案已 CLOSED；不重開） |
| GOV-02 工程文件對齊（角色／§7／封存分界） | 工程結案 **CLOSED**（PR #38 MERGED；master CI 49255734178 SUCCESS）；永久封存／INDEX／結案清理 **PENDING** |
| GOV-03／04／05 入口／README／Integrity 補齊 | 工程結案 **CLOSED**（PR #39 MERGED；master CI 49262886793 SUCCESS）；永久封存／INDEX／結案清理 **PENDING** |
| `TRADING_REPORT_PRIVATE_ROOT` 路徑契約 | **已實作**（合成 TDD；已合入） |
| 正式啟動／相對路徑核對 | Owner 已完成（見 §6；**≠**業務 UAT） |
| 重新啟動後設定持久化 | **PENDING** |
| 正式業務 UAT／VP-TR-010 剩餘項 | **PENDING**（不得以路徑核對冒充完成） |
| Owner Archive Agent 啟用 | **暫緩**（DEFERRED 啟用；制度已保留） |
| CR-N01 Lockfile 步驟措辭 | **RESOLVED**（歷史 Finding 保留） |
| CR-N02 README 階段用語 | **CLOSED**（隨 PR #39 Merge；歷史 Finding 保留） |
| 純文件本機完整 Regression 例外 | **已生效**（Workflow §2.9.1；保留方案 A；Lockfile／Ruff／遠端 CI／ICR／Owner Acceptance 等適用門檻不變） |

---

<a id="section-18"></a>

## 18. 後續交接（Handoff）

| 項目 | 內容 |
|---|---|
| 歷史交接基準（紀錄當時） | `8c35108`（Production Readiness 結案時點；**非**最新正式整合基準） |
| 最後已驗收基準（本輪文件前） | `b45ecc4`（`origin/master`；ENG-GOV-DELTA-02 已結案） |
| 開發前核對 | 本機 HEAD、目前分支、`origin/master`；**不**假定本機與遠端永遠一致 |
| Release | `v0.1.0` Pre-release；執行目錄 `9a4e7fe`；venv `legacy_venv_e20be31`；舊版 `e20be31` 保留 |
| FR-16～19／ENG-GOV-DELTA-02 | 工程結案 **CLOSED WITH NOTES**（**不重開** PR #47）；私人／正式 UAT／永久封存多為 **PENDING** |
| 正式入口 | Owner：正式資料根之 `launch.ps1`（Release 部署交付；見 §6／§6.6） |
| Release 更新 | §6.6 Stage A～E；啟動變數見 §6.2；角色不綁定 OS 帳號 |
| 正式 DB 相對布局 | 外部根下 TW：`data/trading.db`；CB：`data/complex_brokerage.db`（實體根僅以環境變數表示） |
| 資安政策 | [`docs/SECURITY_POLICY.md`](../../docs/SECURITY_POLICY.md)（L0～L4；§3.1；STANDARDS 仍 `1.1.0-template`） |
| 母版／STANDARDS | 維持 `v1.1.0`／`1.1.0-template`；**不**宣稱全面 Adoption |
| 下一步（本輪） | Independent Delta Review（README Release Lifecycle）→ Owner Acceptance |
| 下一步（產品） | 重新啟動持久化驗證；正式業務 UAT（VP-TR-010）；FUTURE 另案；**不**重開 FR-12～19 |
| 測資 | 日常僅合成／公開安全 fixture；Agent 不讀寫 Owner 正式 DB（L3） |
| 本 README | §6 含 Release Lifecycle；權威邊界見 §15 |

**STOP — AWAITING README RELEASE LIFECYCLE INDEPENDENT DELTA REVIEW**
