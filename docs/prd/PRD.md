# PRD.md — 股票交易正規化、FIFO 配對與報表系統

> 專案：`trading_report`
>
> 文件版本：v2.0（全新設計，不沿用前版 Excel 直接填表架構）
>
> 日期：2026-11-20
>
> 需求優先順序：P0 必要、P1 後續擴充
>
> 執行環境：Windows 10/11、Cursor Agent、Python 3.11+
>
> 原則：**本機資料庫、免費／開源、原始交易不變、交易明細與統計分離**。

## 1. 產品定位

開發全新的本機股票交易資料系統：接收券商交易紀錄（買進／賣出），先辨識格式並正規化，寫入 SQLite 資料庫；以資料庫為唯一的交易事實來源，執行同股票／同帳戶的 FIFO 買賣配對；最後參考使用者既有股票紀錄表的**欄位順序與明細呈現方式**產生 `.xlsx` 報表。

**不再使用舊 Excel 彙整表作為交易儲存、FIFO 狀態或新增交易的依據。** 原 Excel 僅是報表欄位／顯示格式的參考。統計、加總、績效分析須由獨立的報表流程產生，**不得在明細資料表最後附加合計列、小計列或任何不同型別的資料列**。

```text
券商 CSV／XLS／XLSX → 格式偵測 → 解析與欄位映射 → 正規化與驗證
                                               ↓
                                   SQLite（本機原始＋標準交易）
                                               ↓
                                     FIFO 配對（版本化）
                                               ↓
                                    明細報表 XLSX（純明細列）
                                               └── 獨立統計報表（P1）
```

## 2. 已核對的附件：作為格式參考，不是新專案資料庫

### 2.1 來源交易檔 `Statement (2).xls`
- 副檔名 `.xls`，實際內容是 HTML `<table>`；必須先判斷真實檔案格式，不能只看副檔名。
- 表頭共 **18 欄**：商品、成交日、買賣別、幣別、成交價、成交股數、成交金額、手續費、交易稅、淨收付、融資金額/擔保價款、自備款/保證金、利息、融券手續費、標借費、證所稅、健保費、下單來源別。
- 可識別 **65 筆交易**（買進 22、賣出 43），另有「總合(臺幣)」「總合(人民幣)」兩列，**不可入庫為交易**。
- 交易日期涵蓋 2025-10-03 至 2026-03-31。來源不提供明確唯一成交 ID 或成交時分秒；不能以「相同日期／代號／股數」直接認定為重複交易。
- 其中部分賣出發生在檔案中的最早買進之前：若缺少先前持倉，必須列為待補歷史買進／期初庫存，不得配對到較晚買進。

### 2.2 舊版格式參考 `股票對帳單.xlsx`
- 工作表 `股票_2025`，主要使用 A～W 共 **23 個欄位**。
- 原本底部存在第 143、144 列的加總／彙總公式，**新報表必須捨棄這種混在明細下方的設計**。
- 舊報表有部分日期、價格、股數、費用、成本、收入、損益及報酬率欄位；可參考欄名／順序，但**舊 Excel 記錄及公式不自動匯入 SQLite**。
- 舊範本中部分欄位有公式錯誤顯示；新系統應在 Python 中精確計算，避免把舊公式錯誤繼承到報表。

### 2.3 來源交易檔 `玉山.xlsx`（真 XLSX）
- 副檔名與內容皆為真 `.xlsx`；須以內容偵測選 Excel 解析器，再套用專用 mapping profile `esun_xlsx_v1`。
- 表頭約在資料區前列（常見「交易類別、股票名稱、成交股數、成交單價、成交價金、手續費、交易稅、…、淨收付金額」），表頭前有帳號／查詢範圍等說明列，**不得**把第 1 列當表頭。
- **日期繼承**：成交日以獨立「日期列」呈現；其後成交列本身無日期，須繼承最近一次日期列。
- **次列股票代號**：成交列僅有股票名稱；下一列空白交易類別＋數值代號（來源可能為負數，如 `-4971.0`），正規化為文字代號（如 `4971`），不得以 float 科學記號入庫。
- **四種交易類型**：`現股買進`、`現股賣出`、`現沖買進`、`現沖賣出`。`side` 為 BUY／SELL；`trade_type` 為 CASH（現股）或 DAY_TRADE（現沖）。四者皆為有效交易，可入庫。
- **現沖配對**：僅同日、同帳戶、同股票、同幣別的 DAY_TRADE pool 內 FIFO；同日無序現沖仍須與當日對應買賣相互配對（當日 BUY 先建 lot，再配當日 SELL，含先賣後買）；**不得**消耗普通現股（CASH）持倉，亦不得跨日現沖對沖。
- **小計排除**：`YYYY/MM/DD 小計`、頁尾「資料筆數／說明」等非成交列不得入庫為交易。
- **列語意區分**（不得混淆）：
  - **來源交易候選列**：過濾結構列後、首欄非空白的成交樣貌列（含四種已支援＋融資／融券／配股等），一律輸出扁平列供正規化，**不得靜默丟棄**。
  - **已正規化交易**：候選列經 `side_map`／`trade_type_map` 成功映射者，可入 `trades`。
  - **未支援交易**：候選列語意不在四種之內 → `UNSUPPORTED_TRADE_TYPE` 例外；寫入 `raw_rows`（error），**不入** `trades`。
  - **來源核對**（`source_reconciliation`）：**僅**以四種已支援類型的筆數／成交價金／手續費／交易稅合計（`recognized_*`）對照頁尾「資料筆數」及金額；未支援列**不計入**核對分子。檔內僅有四種已支援且與頁尾一致時 `matched=true`；頁尾含未支援列時預期 `matched=false`（表示頁尾總額涵蓋未納入核對之列，非整批解析失敗）。允許 profile 尾差政策僅適用正規化價金驗證，不改變上述計入範圍。
- 參考樣本（僅四種已支援）可還原 65 筆（現股買 22、現股賣 41、現沖買 1、現沖賣 1），類型驗證應全部通過且來源核對 `matched=true`。
- 真實對帳單僅供本機手動 Preview／驗收，**不得**提交至 Git 或寫入自動化 fixtures。

## 3. 使用者與主要情境

**使用者**：本機持有不同券商交易匯出檔，想統一管理買賣、追蹤未結清部位、產生既有格式的對帳明細。

**正常流程**：
1. 選擇一個或多個 `.csv`、`.xls`、`.xlsx` 交易檔；指定券商與交易帳戶。
2. 系統辨識格式、預覽欄位映射、交易數量、資料品質與重複風險。
3. 原始檔案保留不變；原始列與正規化交易一併入庫。
4. 使用者確認例外後，以 FIFO 計算買賣配對，將配對結果獨立保存。
5. 輸出交易明細 Excel（欄位參考舊紀錄表），每一列皆為明細，**沒有末列合計**。
6. 如需持倉、已實現損益、期間統計，另行產生**獨立統計報表**（P1）。

## 4. 核心設計原則

- **資料唯一來源**：SQLite 中經驗證的交易紀錄；Excel 為可重建的結果，不是來源。
- **資料正規化**：不同券商用 mapping profile 對應共同欄位；來源欄位、原值、原列號保留供稽核。
- **原始交易不可因拆單修改**：一筆交易在交易表始終只有一筆；拆單僅反映在 FIFO 配對表與報表投影。
- **同型別資料列**：明細工作表只允許欄名＋明細列；不寫小計、總計、說明、統計或空白分隔行到資料區。
- **費用不拆分**：手續費、交易稅與其他實際費用保留在原始交易；明細展開時，同一來源費用只出現一次，固定落在該來源交易的第一個輸出片段。
- **不得假設缺漏資訊**：買進時間、期初庫存、券商帳戶、融資交易規則不明時，阻擋或列待確認，不猜測。
- **可追溯、可重跑**：每筆交易→來源列、每筆配對→原始買／賣、每份報表→交易集合＋配對執行版本。
- **離線與免付費**：本機 SQLite，不需遠端伺服器、付費 API、Microsoft Excel 授權或雲端帳號。

## 5. 功能需求

### FR-01：格式辨識與多檔匯入（P0）
- 支援 `.csv`、真正的二進位 `.xls`、HTML 偽 `.xls`、`.xlsx`，依檔案內容與簽章判斷實際格式。
- CSV 支援 UTF-8、UTF-8-SIG、Big5/CP950；無法可靠解碼時應提示使用者指定編碼，不得默默替代字元。
- 適用多檔、多券商、不同欄名與順序；透過可設定的 mapping profile 正規化。
- 排除空列、說明列及總合列；記錄被排除與拒絕的原因、列號。
- 同檔重複上傳：同帳戶不重複入帳；不同檔包含疑似相同交易：列出衝突，**不得僅以日期／代號／價格／股數相同就自行刪除**。
- 玉山真 XLSX（`esun_xlsx_v1`）須支援非首列表頭、日期列繼承、成交列＋次列代號的結構重塑，以及小計／頁尾排除；結構或 profile 失敗時整批不得寫入並 rollback。

### FR-02：標準化與驗證（P0）
- 每筆交易至少有：券商、帳戶、來源、成交日期、股票代號（文字型別）、買賣別、幣別、成交股數、單價、成交總額、實際手續費、交易稅。
- 額外保留：來源名稱、成交時分秒（若有）、來源交易序號／成交編號（若有）、利息及其他費用、股票名稱、原始欄位 JSON。
- 買賣別統一為 `BUY` / `SELL`，日期為 ISO 格式；股數必須為正整數；金額／價格採十進位精確計算，不使用二進位浮點數。
- 原始交易金額、成交價×股數、淨收付間差異須可檢查；不可將不合理差異靜默修正。
- 初期自動處理**已識別的台灣現股（CASH）與現沖（DAY_TRADE）買進／賣出**；融資、融券、拆股、配股等未定義情境先列例外。
- **正交語意**：`BUY`／`SELL` 為方向；`CASH`／`DAY_TRADE` 為交易類型。現沖股數、單價、成交金額、手續費、交易稅採與現股相同正規化；費用用券商來源值，不重算不分攤。
- **現沖與一般現股 FIFO 邊界**：DAY_TRADE 與 CASH 為獨立 lot pool。同日無序現沖必須與當日對應買賣相互 FIFO（不得因缺時間／序號標 `ORDER_AMBIGUITY` 而跳過）；**不得**將現沖配對至普通現股持倉。解析／入庫成功 ≠ 配對完成；未配平剩餘列於配對例外，不與解析錯誤混淆。結構失敗則整批回滾。
- 玉山等無幣別欄位的來源，可由 profile 明示 `default_currency`（如 `TWD`），不得在無設定時臆測。

### FR-03：SQLite 交易儲存（P0）
- 資料庫位於使用者本機；可由 CLI／環境變數指定路徑。
- **開發期預設**：台股 `data/uat/tw_dev.db`；複委託 `data/uat/complex_brokerage/cb_dev.db`（可持續重用；缺檔時才建立 schema，不覆寫／刪除既有 DB）。
- **正式 reserved 路徑**：相對布局為台股 `data/trading.db`、複委託 `data/complex_brokerage.db`（含 `input`／`output`／`data/backups` 等）。Owner 日常正式操作須明示 `--production`，並設定可用之環境變數 `TRADING_REPORT_PRIVATE_ROOT`（正式資料外部根；絕對路徑；不得與開發工作區重疊）；正式路徑解析於該根之下。未設定／無效／不可用時**禁止**靜默回退開發工作區。一般開發／測試寫入閘門仍拒絕正式路徑；開發模式即使已設定外部根，操作預設仍固定專案內（`reserved_*` 僅閘門身分），且不得操作正式根內任何路徑。正式 DB 嚴格限定；Settings／歸檔預設在正式根，Owner 可明示合法覆寫，但不得把正式敏感資料指向開發工作區。兩產品不得跨庫讀寫。正式庫須全新建立，不沿用舊測試庫。不得在程式硬編碼私人絕對路徑或帳號。管理環境完整隔離見 VP-TR-010（PENDING）。
- **開發 DB 政策／CLI UX（2026-12-08）**：**CLOSED WITH NOTES**。Accepted Candidate＠`8e10129`；PR [#29](https://github.com/poyu88/trading_report/pull/29) **MERGED**（Merge `d5797d4`）。Owner UAT **PASS WITH NOTES**；Final Acceptance **ACCEPTED**。Incident＝**CLOSED WITH NOTES**；VP-TR-008＝**PASS**。詳見 TDD_STATUS §1.103～1.106。正式 DB 新建 **另案**。
- 保存交易原值（raw）、標準化交易（canonical）、帳戶、匯入批次、例外及配對、報表執行紀錄。
- 匯入交易要採資料庫交易（transaction）：成功提交、失敗回滾；同一批重跑不重複新增。
- 來源檔可另存到私有的本機封存資料夾，與資料庫的 SHA-256 對應；不得自動上傳 GitHub／雲端。
- 提供資料庫備份、基本完整性檢查及 schema migration。

### FR-04：FIFO 買賣配對（P0）
- 以「**帳戶＋股票代號＋幣別＋相容交易類別（CASH／DAY_TRADE）**」分組，買進依確定的成交先後形成持倉批次（lot）。
- 賣出先配對時間最早、尚有剩餘數量的買進；完全結清則向下一買進續配。
- 支援一買對多賣、一賣對多買、部分賣出、未結清買進；買賣量必須守恆（含核准 `opening_lots` 供給）。
- **CASH（Two-Pass）**：不得把賣出配對到**跨日**未來買進。同日採「Pass 1：開盤前庫存優先沖減 → 賣完再入庫當日買；Pass 2：以該日尚未消耗之 BUY lot 補沖仍未配對之 SELL（`SAME_DAY_RECONCILED`）」。即使有成交時間亦不依真實時間穿插買賣（Pass 1 序不變）。同日缺序**不再**列 `ORDER_AMBIGUITY`；Pass 2 後仍不足列 `INSUFFICIENT_PRIOR_BUYS`，且不得自動改為 DAY_TRADE、不得跨日補沖。
- **DAY_TRADE**：僅同日配對；同日無序時以「當日 BUY 建 lot → 當日 SELL FIFO」處理（含先賣後買）；lot 不跨日、不跨 CASH。
- **Independent Day-Trade Annotation**：僅供稽核註記（與 match_type 分欄）；不得改寫配對或財務結果；稅減半為輔助證據。
- 期初已有持股、但缺少原始買進時：先產生缺少歷史庫存例外；日後可透過明確匯入／核准的 `opening_lots` 補正，不得虛構買價。
- FIFO 配對儲存在獨立的版本化結果資料表，重算不改寫原始交易；現行演算法版本字串為 `fifo_v3_two_pass_same_day_reconcile`（`config_json.cash_same_day_policy=prior_inventory_then_same_day_reconcile`）。

### FR-05：費用與計算（P0）
- 原始交易的手續費、交易稅、利息等保留原金額，**不按股數比例分攤費用**。
- 展開報表時，同一買進交易的費用只放在它的**第一個買進片段**；同一賣出交易的費用（手續費、交易稅、利息）只放在它的**第一個賣出配對片段**，其他片段費用為數值 `0`。
- 配對片段價金依 `TRUNC(片段股數 × 原始單價)`（朝零截斷）計算，容許差 `|difference| ≤ 1` 時才調最後片段湊平原始成交價金；超過則不自動補並發出 `AMOUNT_CONSERVATION_OUT_OF_TOLERANCE`。賣出拆分須含未配對殘量股數。禁止比例分配與最後片段餘額法；**成交總額的數學拆算不等同分攤手續費、稅費或利息**。A～W 欄契約不變。
- 收入公式：`sell_gross − sell_commission − sell_tax − sell_interest`；成本：`buy_gross + buy_commission`；損益僅已配對且有成本來源時計算。
- 成本、收入、已實現損益在程式計算，明細中數值欄必須是真正的 Excel 數值型別。未結清列的賣出欄位及已實現損益用空值，不可用文字 `-` 或 `未賣出` 填入數值欄；未配對賣出不得以成本／損益 `0` 冒充已實現。
- 不因舊 Excel 的公式錯誤影響新資料；價格、股數、日期、損益、報酬率等欄位均按資料字典輸出。

### FR-06：交易明細報表（P0）
- 產生 `.xlsx`，欄位先對照原紀錄表 **A～W 23 欄**；報表資料區只含明細。
- 一列代表「買進與賣出配對片段」或「尚未賣出的買進片段」；買進／賣出股數互相對應；未配對賣出**不**假造買進列塞入 A～W，而另見例外／配套「FIFO 配對及未配對明細」。
- 部分配對賣出時，主明細已配對列只反映片段價金；第一片段備註須說明費用全額落點與尚有未配對殘量。
- 所有資料列須依欄位固定型別：日期為日期、股數為數值、價格與金額為數值、股票代碼與券商為文字、未提供值為空白。
- **嚴禁底部合計列、底部備註列、混合型別的小計／統計列**；也不把統計資訊插在明細工作表上方。
- 可使用篩選、凍結表頭、適當數字格式；統計／稽核／未配對守恆資訊須輸出至**獨立檔案**而非明細表格內。
- 舊紀錄表只參考欄位與呈現，不依賴原工作表的共享公式；系統自行生成乾淨報表。可在將來提供「公式版」選項，但不得破壞型別契約。
- 名稱含時間戳：`交易明細_YYYY-MM-DD_HH-mm-ss.xlsx`；原始檔不能覆寫，若檔名碰撞自動加流水號。

### FR-07：獨立統計報表（P1）
- 使用相同 SQLite 交易資料與 FIFO 執行版本產生另一份報表，例如 `交易統計_YYYY-MM-DD_HH-mm-ss.xlsx`。
- 可按券商、帳戶、股票、年度、期間統計買賣金額、剩餘股數、已實現損益、費用等；跨幣別不得無匯率就直接加總。
- **不在交易明細的最後一列加總**。統計報表可有自己的彙總表、圖表與 KPI，但不可混入交易明細資料集。

### FR-08：稽核、例外與重複匯入（P0）
- 提供來源檔雜湊、批次 ID、原列號、正規化狀態、交易 ID、FIFO 配對 ID 的查核鏈。
- 來源買進數量 = 已配對買進數量＋未售數量；來源賣出數量 = 已配對賣出數量＋未配對數量。
- 各來源交易費用在展開報表後合計出現一次；不重覆、不無故遺漏。
- 有缺少期初持倉、同日次序歧義、負股數、價金不符或未支援類型時，產生 `exceptions.csv` 或 `audit.json`，包含完整來源定位。
- 預設有阻擋性例外不產生「已核對完成」正式版；可用 `--allow-partial` 產生標示 `DRAFT` 的明細報表及完整例外報告。

### FR-09：本機 CLI（P0）與可選介面（P1）
- `db init`、`import preview`、`import apply`、`match fifo`、`report detail`、`report annual`（FR-12）、`audit`、`db backup`、`export trades`、`export template`、`workflow` 等 CLI 子命令。
- CLI 可指定券商、帳戶、mapping profile、資料庫路徑、來源檔、日期區間、輸出資料夾、dry-run。
- 第二階段可使用免費本機 Streamlit 介面；**V1 無需 FastAPI、React、Docker、PostgreSQL 或遠端服務**。

### FR-10：標準交易 CSV 交換（P0；B3）
- 將已標準化之 `trades` 匯出為固定欄位 UTF-8-SIG CSV；同一格式作為空白人工填寫模板。
- Profile：`standard_trade_csv_v1`；來源標記為人工模板，不得假稱券商原始成交明細。
- `row_action`：`REFERENCE`＝既有參考列（不寫入 trades）；`ADD`＝本次新增；`UPDATE`／`DELETE` 本輪不支援且須 ERROR。缺 `row_action` 且具交易特徵時不得預設為新增。
- `ADD` 必填：`trade_date`／`symbol`／`side`／`trade_type`／`quantity`／`unit_price`／`gross_amount`／`currency`。缺值、空字串、純空白皆視為錯誤，不得由預設值補成 `CASH`／`TWD` 或 `0` 以繞過驗證。
- 匯出不寫入交易 DB；不把內部 PK／batch_id／raw_row_id 當可匯入權威主鍵。
- 沿用檔案層去重；跨檔／跨格式交易去重維持 VP-TR-009 PENDING。
- 不涵蓋 FIFO／損益／庫存報表當逐筆交易；本輪不 Migration、不新增 GUI。

### FR-11：批次匯入操作便利性與檔案歸檔（P0；B1-A）
- 提供互動主選單與 `workflow scan`／`workflow apply-batch`，支援一次掃描多份報表並批次 Preview／確認／Apply。
- 每個檔案獨立 Profile、建議券商與已確認帳戶；不得把單一全域券商硬套到不同券商報表。
- 帳戶覆寫須有券商範圍；混合券商禁止無範圍全域 account 覆寫。
- 預設掃描 `input/` 根目錄（不遞迴）；排除 `imported`／`review`／`failed`／`TEST_ONLY`；遞迴與非遞迴皆僅納入交易報表副檔名。
- Apply 確認且 Source Archive 內容 SHA 驗證通過後，才移動使用者檔案：成功→`imported`、部分成功→`review`、全錯→`failed`；預設依券商分類、不依年月。
- 使用者關閉自動歸檔為設定跳過（非失敗）；真正歸檔失敗或任一檔 ERROR／跳過時 Exit Code ≠ 0；已提交交易不回滾。
- 拒絕以正式 `data/trading.db` 作為批次寫入目標；私人預設設定不得提交 Git。
- 不修改全域去重契約；VP-TR-009 維持 PENDING；不新增 GUI／Migration。

### FR-12：年度 FIFO 交易明細報表（P0；分階段）

產品流程：**交易匯入 → FIFO 配對 → 配對結果入庫 → 年度資料查詢與投影 → Excel 報表**。FIFO 配對與報表匯出為**獨立產品責任**；報表**不得**執行或靜默觸發 FIFO（含唯讀重算、失敗後自動重算）。

**Stage 1（報表引擎＋非互動 CLI；Contract Frozen；Owner UAT PASS；Allow Partial 已納入；Final Acceptance／Merge 見 TDD_STATUS §1.49；Stage 1＝CLOSED WITH NOTES；完整歷史 all-accounts＝PENDING）**

- 重用已歸檔且**有效**的 `AllocationRun`／`FifoAllocation`／`TradeRow`／`OpeningLotRow`／`ReconciliationIssueRow` 與既有未售重建、`project_detail_rows`、`report_finance`、`DETAIL_FIELDS`，以及明細列寫入 helper（`write_detail_row_cells`；年度簿冊另以 `annual_writer` 組裝摘要 sheet，**不**整檔呼叫 `write_detail_xlsx`）。
- **固定年度截止日**：歷史年度預設該年最後一天；目前年度預設今天；允許指定同年度較早截止日；**禁止**未來日期或未來年度。
- 各選定帳戶：取**最新** run → 檢查演算法版本、狀態、`input_fingerprint` 與完整性 → 依 SELL 日過濾截止日內 allocation → 僅納截止日前已存在之 BUY／opening 重建未售 → 既有投影／財務 → **最後**依 BUY 日過濾歸屬年度 → 明細＋摘要 → XLSX。
- **禁止**先按買入年篩選再配對；**禁止**以全歷史 DetailRow 年過濾取代截止日投影；不跨帳戶配對。
- 部分結清：截止日內已配對片段計損益；未結清保留成本、損益／賣出欄／報酬率**真正留白**（不得以 0、0%、字串或錯誤值代替）。
- 已結清／未結清依**實際配對狀態**區分，不得僅以 `profit is None` 判斷。
- 支援單一帳戶、指定券商、全部帳戶；合併報表須有帳戶追溯資訊，**不**改 A～W 23 欄。
- 年度摘要：同一 XLSX **獨立工作表**；明細 sheet **無**底部合計。多幣別分別計算、不得無匯率直加。
- 不強制每次附 FIFO trace／audit／conservation 全套；須保留配對來源、截止日與完整性必要資訊。
- **零 DB 寫入**（含 trades、allocations、runs、issues、`ReportRun`）。預設完整模式拒絕截止日適用之 blocking；可用 `report annual --allow-partial` 產 **DRAFT**（語意對齊 `report detail --allow-partial`：保留已配對／未售，未配對賣出獨立例外說明，不虛構買入成本／損益）。
- 缺失／過期／真正數量守恆失敗／版本不符：即使 `--allow-partial` 仍明確拒絕並提示建議配對更新；**不得**回退較舊 run、不得自動 `match fifo`。
- **不**改 schema／Migration；**不**新增 `LotRemaining` 或年度快照表；**不**改 FIFO 演算法或費用落點公式。
- Stage 1 **不**改 `workflow menu`、`report detail`、匯入流程。

**Stage 2（CLOSED WITH NOTES；Owner UAT PASS；PR #25／Merge 見 TDD_STATUS §1.51）**：於既有 `workflow menu` 選項 8／9 整合 FIFO 配對更新與年度報表入口；沿用 B1-A UX；不另建主選單；選單／orchestration 層重用 Stage 1 服務與 `match_fifo_for_account`，**不**重實作 FIFO／財務／年度投影／Writer。Stage 1＝**CLOSED WITH NOTES**。FR-12 母功能＝**CLOSED WITH NOTES**。完整歷史 all-accounts／Two-Pass 真實驗收仍 **PENDING**（非阻擋）。Closeout ≠ 正式 DB 恢復安全。

### FR-13：個股全歷史交易報表（P0；分階段）

產品目的：以**單一股票識別**為中心，整合全部歷史年度、券商與帳戶之原始交易與已歸檔 FIFO 結果，供後續查詢、匯出與投資檢討。與 **FR-12（買入年度分類）** 為不同產品功能；**不得**重開已結案 FR-12。

產品流程：**既有匯入 → 既有 FIFO 入庫 → 個股唯讀關聯查詢 →（後續 Stage）報表模型／Excel／CLI**。查詢與報表路徑**不得**執行或靜默觸發 FIFO；**不得**寫入交易 DB；**不得**另建平行 FIFO／財務引擎。

**與其他產品邊界**：本功能之未結清股數／剩餘成本屬個股交易明細必要欄位，**不**解除「庫存與持股成本報表」之 DEFERRED；**不**等同 FR-07 統計報表、獨立未實現損益產品、績效分析或 Dashboard。未實現損益本產品 Stage 內**留白**；不提供手動評價價、行情 API 或 K 線整合（Future／DEFERRED）。

**Stage 1（本輪授權；Existing Data Contract & Stock History Query）**

- 確認正式 FR＝**FR-13**；Stage ID＝`fr13_stage1_stock_history_query`。
- 盤點並重用既有 `TradeRow`／`OpeningLotRow`／`AllocationRun`／`FifoAllocation`／`ReconciliationIssueRow` 與帳戶／券商關聯；股票代號／名稱以交易列字串為準（保留前導零）；**無**獨立股票主檔時不得虛構產業／市場。
- 交付最小可用**唯讀**個股歷史查詢：依代號查詢、（資料允許時）名稱搜尋與同名歧義回報、全歷史年度、跨券商／帳戶整合顯示且保留來源與交易 ID、確定性排序、空結果處理。
- 原始交易與 FIFO 配對以**分離集合**關聯（禁止一對多 JOIN 造成原始交易／費用／股數重複累加）；回傳相關 issues；以中性集合標示「無 FIFO 連結」之交易 ID（**≠**未結清；部分結清／剩餘部位屬 Stage 3）。
- 暴露所用 `AllocationRun` 追溯欄位；**不**於 Stage 1 驗證 fingerprint／版本／完整性；不得冒充 FR-12 等級正式報表。
- **禁止**本 Stage：新增／修改持久化 Schema、Migration、存取正式 DB、變更 FIFO／財務公式、Excel Writer、CLI 選單、自動 FIFO 更新。
- Stage 5～6（CLI／整合交付）與 Future K 線階段須**另行授權**。

**Stage 2（Candidate LOCKED＠`d73f932`）**：建立 `stock_master`，以 **`stock_id` TEXT＝既有 `symbol` 為自然主鍵**（拒絕 `security_id`／UUID）；`stock_name`／`industry`（可空）；邏輯關聯 `trades.symbol`（**無**實體 FK）；歷史 `trades.name` 不覆寫；獨立 Upsert 同步；報表查詢唯讀且不寫主檔；名稱搜尋＝主檔 ∪ 歷史。細節見 SPEC §9.2.4。**Formal DB Migration 未授權／未執行**。

**Stage 3（Candidate LOCKED＠`89d193a`）**：個股財務報表核心。重用 FR-12 有效 AllocationRun 驗證、未售重建、`project_detail_rows`／`report_finance`；單股／多股／全部有交易代號全歷史投影；已結清損益／未結清留白；Allow Partial；個股與幣別摘要；顯示名稱回退。細節見 SPEC §9.2.5。

**Stage 4（Candidate LOCKED＠`86c7cb1`；Independent CR PASS WITH NOTES；Owner Excel Preview ACCEPTED）**：個股 Excel 匯出。重用 Stage 3 模型與 FR-12 `write_detail_row_cells`／防覆寫；預設每股一本（摘要／原始交易／已結清／未結清／例外）；合併一本依個股分 Sheet；DRAFT／Allow Partial 呈現；代號前導零與名稱回退；**僅呈現、不重算財務、不重跑 FIFO、不寫 DB**；**不** CLI（Stage 5）。細節見 SPEC §9.2.6。Preview ≠ 整體 Owner UAT／Final Acceptance。

**Stage 5（Candidate LOCKED＠`6f12fb9`；Independent CR PASS WITH NOTES）**：個股 CLI／選單。新增 `report stock` 與 `workflow menu` 選項 **10**；依代號／名稱／全部有交易選股；支援前導零、歷史名稱、同名歧義與查無資料；預設 `per_stock`、可選 `merged`；完整模式與 Allow Partial（DRAFT／例外呈現）；重用 Stage 1～4 查詢／財務／Excel API；**禁止**重算財務、重跑 FIFO、改已接受 Excel 布局、破壞既有 CLI。細節見 SPEC §9.2.7／§10.6。

**Stage 6（Owner UAT PASS；CLOSED WITH NOTES；最終產品 Candidate LOCKED＠`ada6891`）**：整合交付呈現層。UAT UI Delta **`dc6b66a`**；Error Presentation Delta **`ada6891`**。兩次 Independent Delta CR＝**PASS WITH NOTES**。**僅呈現**；不改財務／FIFO／Excel 布局契約。

**FR-13（2026-12-05）**：**CLOSED WITH NOTES**。Final Acceptance **ACCEPT**（Accepted Candidate＠`ada6891`）。Owner UAT **PASS**；PR [#27](https://github.com/poyu88/trading_report/pull/27) **MERGED**（Merge `ea16138`）。既有非阻擋 Notes 接受；方案 A 保留完整 Git 歷史。詳見 TDD_STATUS §1.72～1.73。正式 DB Incident **OPEN**；K 線 Future **DEFERRED**。

### FR-14：複委託交易管理（P0；分階段；與台股產品線隔離）

產品目的：匯入並管理**複委託／海外市場**成交（與台股現股／現沖明確區隔），因海外稅費欄位、交割欄位與幣別語意不同。使用**獨立產品 DB**；**共用**既有 FIFO 核心（`run_fifo`／CASH Two-Pass），**不**另建海外 FIFO；**不**修改台股財務／精度／fingerprint／配對契約。

**Stage 1（Product Contract；LOCKED＠documentation Closeout `e34b695`）**

- Stage ID＝`fr14_stage1_product_contract`；契約見 SPEC §9.3。
- 正式台股 DB Incident **維持 OPEN**；Formal Migration **NOT AUTHORIZED**。

**Stage 2（Ingest；CLOSED WITH NOTES；Accepted Candidate＠`763f8c6`）**

- Stage ID＝`fr14_stage2_ingest`；見 SPEC §9.3.6／TDD_STATUS §1.76～1.83。
- 獨立產品 schema／`alembic_cb`、永豐複委託 profile、preview／apply；CR-B01／B02／B03／N01／N02 **CLOSED**；Failed Candidates `403f787`／`decfa66` 史與 FAIL Evidence **保留**。
- 私人 Sample（2021）工程／Owner UAT **PASS**（`FR-14-PRIVATE-SAMPLE`）；VP-TR-009／完整 CLI／FIFO adapter **非本 Stage**。
- **不**含 FIFO adapter／尾差／Excel／完整 CLI；**未**正式 Migration。

**Stage 3（FIFO Adapter；CLOSED WITH NOTES；Accepted Candidate＠`55a15bc`；TDD_STATUS §1.86）**

- Stage ID＝`fr14_stage3_fifo_adapter`；見 SPEC §9.3.7。
- 重用 `run_fifo`／CASH Two-Pass／fingerprint；CB Allocation 持久化；Independent CR **PASS WITH NOTES**；Owner FIFO Preview **ACCEPTED**；私人 Sample FIFO 核驗 **PASS**。
- **不**含八費財務投影／尾差／Excel／完整 CLI／CB opening lots 產品表（另案；Opening Lots Note 保留）。

**Stage 4（Finance Projection；CLOSED WITH NOTES；Accepted Candidate＠`bb79782`；TDD_STATUS §1.93）**

- Stage ID＝`fr14_stage4_finance_projection`；見 SPEC §9.3.8。
- 八費／`buy_cost`／`sell_income`／`pnl`；多片段 `ROUND_HALF_UP`；H1／H2／`W`／`L(N)`／四態；來源驗證方案 B（`L_S`；未知精度→REVIEW）；最後片段尾差政策；重用 Allocation／Validity。
- Independent Delta CR **PASS WITH NOTES**；CR-B01 **CLOSED**；私人 Sample 財務／Owner Finance Preview **ACCEPTED**。
- Failed Candidate **`692e876` LOCKED**（Independent CR FAIL 史保留）。
- **不**含正式 Excel Writer／完整 CLI／正式 Migration；匯出安全閘於 Stage 5 實作（見 §1.96）。

**Stage 5（Excel Report；CLOSED WITH NOTES；Accepted Candidate＠`3298041`；TDD_STATUS §1.96）**

- Stage ID＝`fr14_stage5_excel_report`；見 SPEC §9.3.9。
- 年度＋個股全歷史 Excel；重用 Stage 4 投影；CB 八費欄；REVIEW／BLOCKING 匯出安全閘（禁止 Allow Partial 繞過）；PASS WITH WARNING 不標 DRAFT。
- Independent CR **PASS WITH NOTES**；Owner Excel Preview／讀回／財務對帳／匯出閘 **ACCEPTED**；Owner Final Acceptance **ACCEPTED**。
- **不**含完整 CLI／正式 Migration。

**Stage 6（CLI／Product Integration；CLOSED WITH NOTES；Accepted Candidate＠`6e41b15`；TDD_STATUS §1.101）**

- Stage ID＝`fr14_stage6_cli_product_integration`；見 SPEC §9.3.10。
- 台股／複委託產品選擇；重用既有 `workflow menu` 與 Stage 2～5 服務；完整 CLI `cb`（preview／apply／FIFO／財務四態／年度與個股 Excel）；選單結果停留／匯入提示／完整輸出路徑（UX Fix）。
- Independent CR／Independent Delta CR＝**PASS WITH NOTES**；Owner UAT 重驗 **PASS WITH NOTES**（36／19／Finance PASS／報表 1／10／1）；Owner Final Acceptance **ACCEPTED**。
- 原 Candidate **`d5c036d`**、首次 Owner UAT **BLOCKED**、UX Fix 史 **保留**。
- 維持匯出安全閘與產品／DB 隔離；**不**含正式 Migration／正式 CB DB 啟用。

**FR-14（2026-12-08）**：**CLOSED WITH NOTES**。Final Acceptance **ACCEPTED**（Accepted Candidate＠`6e41b15`）。Owner UAT **PASS WITH NOTES**；PR [#28](https://github.com/poyu88/trading_report/pull/28) **MERGED**（Merge `c844a13`；master CI `47964396375` SUCCESS）。Stage 1＝**LOCKED**；Stage 2～6＝**CLOSED WITH NOTES**。既有非阻擋 Notes／歷史 FAIL／首次 UAT BLOCKED 接受並保留。詳見 TDD_STATUS §1.102。台股 DB Incident **CLOSED WITH NOTES**（Owner 裁示；舊庫不作正式來源；VP-TR-008＝PASS）。正式 Migration／正式 CB DB 啟用 **另案**。

**後續（另案授權）**

| 項目 | 內容 |
|---|---|
| 正式 Migration／正式 CB DB 啟用 | 正式產品庫遷移與啟用（工程功能結案後另案） |

細節與鎖定條款以 SPEC §9.3 為準；證據見 TDD_STATUS §1.74～§1.102。

### FR-15：融資（MARGIN）交易入庫與財務投影（P0；分階段）

產品目的：標準回填 CSV 與券商原始帳單之**融資交易**與現股／現沖共用同一 Trading DB 資料模型；原始金額優先；完整重用既有 FIFO 核心（不另建第二套）；MARGIN 與 CASH／DAY_TRADE 部位隔離。

**Stage 1 — Product Contract／Data Model／Ingest＝CLOSED WITH NOTES**

- Stage ID＝`fr15_stage1_margin_ingest`；見 SPEC §9.4；證據見 TDD_STATUS §1.107～§1.110。
- Accepted Candidate＠`12b350b`；PR [#30](https://github.com/poyu88/trading_report/pull/30) **MERGED**（Merge `332803c`）。
- 新增 `trade_type=MARGIN`（Domain／CHECK／Alembic `d4e5f6a7b8c9`；僅開發／UAT／Disposable；**未**對正式 DB Migration）。
- 標準 CSV 與具明確映射之台股 Profile 支援融資買進／賣出入庫；保留成交價金、交割（淨收付）、費稅、利息原值。
- 下游安全閘：FIFO 略過 MARGIN 並揭露非阻擋 Warning／`margin_excluded_count`；財務報表於未完成融資投影前拒絕誤稱完整輸出（Allow Partial 不可繞過）。
- **不**含 MARGIN FIFO Adapter、Finance Projection、融資財務報表、正式 DB Migration、UPDATE／DELETE、VP-TR-009（Stage 1 當下）。
- Stage 1＝**CLOSED WITH NOTES**；後續見 Stage 2。

**Stage 2 — FIFO Adapter／MARGIN Finance Projection＝CLOSED WITH NOTES**

- Stage ID＝`fr15_stage2_margin_fifo_finance`；見 SPEC §9.4.2；證據見 TDD_STATUS §1.111～§1.114。
- Accepted Candidate＠`e17fefa`；PR [#31](https://github.com/poyu88/trading_report/pull/31) **MERGED**（Merge `241d485`）。
- 完整重用既有 FIFO Two-Pass 核心；MARGIN 獨立 pool；`ALGORITHM_VERSION` 不變。
- 本金／交割／**逐片段交割損益**投影：`backend/services/margin_finance.py`；唯讀 `margin_finance_service`；Stage 1 排除 Run 須重配、不刪 Evidence。
- Owner 裁示允許合法負賣出交割；財務報表安全閘於 Stage 2 保留、**Stage 3 解鎖**。
- Stage 2＝**CLOSED WITH NOTES**；後續見 Stage 3。
- 歷史 FAIL／Delta Evidence（`1816707`／`efa8274`／`0c0c8cf` 等）**保留**。

**Stage 3 — Excel Report Integration＝CLOSED WITH NOTES**

- Stage ID＝`fr15_stage3_margin_excel_reports`；見 SPEC §9.4.3；證據見 TDD_STATUS §1.115～§1.119。
- Accepted Candidate＠`71484e8`（財務修正 Candidate＠`8f4bc6f`）；PR [#32](https://github.com/poyu88/trading_report/pull/32) **MERGED**（Merge `ba30456`）。
- CASH／DAY_TRADE／MARGIN **共用**既有 Detail／Annual／Stock 報表（A～W）；以交易類別區分；**不**建融資專屬報表；**不**改標準 CSV／空白模板。
- 重用 Stage 2 唯讀 Finance Projection；**Writer 不重算**本金／費用分配；報表欄位語意見 Owner UAT Delta。
- 已結清：P／Q＝成交價金±費用；R＝Q−P（須＝`settlement_pnl`）；S＝R÷P；T＝R÷(P−N)；無融資時 S＝T；N＝融資本金（CASH／DAY_TRADE 視為 0）；O＝融資年息輔助試算（利息÷N÷天×365；天＝賣−買−1；非法分母留白）；E＝融資；M＝原始利息。
- 交叉驗證：P−N＝`buy_input`；Q−N＝`sell_recovery`；異常不強制平帳。
- 未結清：庫存成本仍以**成交價金**為基礎；不得虛構收入、損益或報酬率。
- 摘要採既有欄位語意（成交價金成本基礎）；不與實際投入基礎混用；不平均個別報酬率；分母不合法不虛構。
- 保留合法負交割及＜−100% 報酬率；不重複扣除已含於交割之費稅息。
- 有效投影後解除暫時 `MARGIN_FINANCE_NOT_IMPLEMENTED`；無效投影／本金異常仍阻擋，**不得** Allow Partial 繞過。
- Detail／Annual／Stock 融資路徑重用 Stage 2 Run 狀態閘（`assert_run_usable_for_margin_finance`）；過濾投影不得略過。
- CASH／DAY_TRADE：既有公式與來源實際交割金額等價時沿用（不另建計算器）。
- Stage 3＝**CLOSED WITH NOTES**；正式 Migration／全面 CLI 重構 **另案**。
- 歷史 FAIL／Delta／舊財務語意 Evidence（`75474e9`／`2daf321`／`8f4bc6f` 等）**保留**。

**Stage 4 — CLI Integration／End-to-End Validation＝CLOSED WITH NOTES**

- Stage ID＝`fr15_stage4_cli_e2e`；見 SPEC §9.4.4；證據見 TDD_STATUS §1.120～§1.122。
- Accepted Candidate＠`02f5dfe`；PR [#33](https://github.com/poyu88/trading_report/pull/33) **MERGED**（Merge `99ab467`）。
- 以一般使用者 CLI 驗證：標準回填 CSV／已支援券商原始帳單 → Preview／Apply → FIFO／MARGIN Finance Projection → 標準 CSV 匯出、Detail／Annual／Stock（per_stock／merged）→ 完整模式與 Allow Partial 安全閘 → 關閉重啟後資料與有效 Run 保留。
- Preview 完整顯示現股／現沖／融資；非互動 `match fifo` stdout 純 JSON；既有 DB schema 不相容明確提示，不擅自 Migration／刪除／重建。
- Stage 4＝**CLOSED WITH NOTES**；**不**新增主選單、**不**全面重構 CLI；財務契約延用 Stage 2／3。
- 歷史 FAIL／Delta Evidence（`cc910f1`／CR-B01）**保留**。

**FR-15 母功能＝CLOSED WITH NOTES**（Stage 1～4 工程交付完成；見 TDD_STATUS §1.123）。正式 Migration／VP-TR-009／永豐未知縮寫／融券＝**另案**；≠ 正式 DB 恢復安全。

**產品契約（全 Stage 共用；財務投影於 Stage 2+ 實作）**

- 原始資料優先，不得以理論計算覆寫來源金額。
- 庫存成本以原始成交價金為基礎；已實現損益以實際交割價金為基礎；自有資金報酬率以實際投入資金為基礎。
- 融資本金／交割本金由買賣雙方原始成交價金、交割價金及費稅利息加減反推；依既有 FIFO Allocation 順序逐片段扣除；不採比例、不使用固定融資成數、不引入本金 ROUND_HALF_UP。
- 可唯一確定本金之有效片段須計算交割投入／回收／損益；分母不合法時不虛構報酬率；Blocking 診斷不得冒充有效財務成果。
- **Owner 裁示（2026-12-09）**：允許合法負數賣出交割金額（實際額外支付）；保留正負號、不以 abs 掩蓋；賣出償還本金＝成交價金－費稅利息－實際交割淨收入；已實現損益＝實際交割淨收入－實際買入投入；負交割不代表負融資本金；本金異常／來源不明／不守恆仍拒絕。
- 費稅及利息沿用第一片段承接；缺資料／未配對／超額／不一致時不自行假設。
- 財務金額遵守既有精確數值契約（Decimal；禁止 float）。

### FR-16：同日融資 FIFO 順序自動解析（P0；分階段）

產品目的：同日 MARGIN 缺少明確成交時間／序號時，避免僅依來源列序造成「股數配對成功、融資本金／財務投影失敗」；在**不放寬 FR-15 財務驗證**、**不修改原始成交欄位**之前提下，以財務契約推定可動交易之虛擬排序。

**不重開 FR-15**。財務公式、Allow Partial 閘門、本金禁止比例／固定成數等契約全部延用。

**Stage 1 — Contract／純函式 Resolver＝已交付（合成 TDD）**

- Stage ID＝`fr16_stage1_margin_order_resolver`；技術契約見 SPEC §9.5。
- 純函式解析模組；重用既有 `run_fifo` 與 `project_margin_finance`。
- **不**做 Schema／Migration；**不**引入新本金分配公式。

**Stage 2 — FIFO Run Integration＝已交付（合成 TDD）**

- Stage ID＝`fr16_stage2_fifo_run_integration`；見 SPEC §9.5.1。
- 接入 `match_fifo_for_account`；記憶體虛擬序；`config_json` 稽核；fingerprint extra 使舊 Run 過期。
- 多解／無解／超限 → blocking；不得供正式融資報表；Allow Partial 不可繞過。

**Stage 3 — CLI Integration & Candidate Freeze（本輪）**

- Stage ID＝`fr16_stage3_cli_candidate_freeze`；見 SPEC §9.5.2。
- 非互動 CLI：stdout 維持 JSON（含 `fr16_order_status`／`fr16_issue_codes`）；繁中診斷／推定說明僅 stderr。
- 互動選單：結果列摘要＋必要 follow-up 區塊；未涉及推定之帳戶不顯示多餘訊息。
- 三種 Blocking 診斷（`AMBIGUOUS`／`UNRESOLVED`／`SEARCH_LIMIT`）：股票／交易日、原因、可取得之本金差額、下一步；**不得**要求使用者直接改 SQL。
- 報表閘：含 FR-16 Blocking 之 Run（含 `completed_with_issues`）不得為有效報表來源；Allow Partial 不可繞過；不重寫 Excel 規格。
- **不**提前實作 FR-17／18／19。

**Owner 裁示（2026-12-15）**

1. **保留跨日 FIFO Pass1**：不得將同日買入優先於前日庫存。
2. **虛擬排序鍵**：不修改原始 `trade_time`／`trade_sequence`／`source_order`／價金／本金／費稅息／淨收付。
3. 錯誤碼：`MARGIN_SAME_DAY_ORDER_AMBIGUOUS`｜`MARGIN_SAME_DAY_ORDER_UNRESOLVED`｜`MARGIN_SAME_DAY_ORDER_SEARCH_LIMIT`。
4. 搜尋上限：單一同日群組最多 **8** 筆可動交易；完整相依搜尋最多 **10000** 組候選；任一超限即停止，**不**採用部分搜尋結果；**不得**以尚未搜尋完成宣稱唯一解。
5. 唯一性須同時核對：買賣配對關係及股數多重集、融資本金分配與剩餘本金、**逐片段**相關財務投影結果（含費用／成本／收入／損益）。排列不同但逐片段完整財務結果相同 → 同一經濟解。**N-01／方案 A**：個別片段財務不同即不同經濟解；**不得**以合計損益一致取代逐片段一致。
6. 明確成交時間／序號**不得**被推定覆寫；明確序與財務衝突時維持 Blocking。
7. 即使原始列序通過財務驗證，對存在實質配對歧義之群組仍須完成候選唯一性判斷；不得直接認定為唯一解。
8. 多個交易日期具財務相依性時，**不得**分日提前選定局部解。
9. 帳戶／標的／幣別隔離；候選搜尋不得寫入 DB 或產生持久副作用。
10. 推定結果須標示為**財務契約推定**，不得宣稱為已證實之真實成交順序。
11. Stage 3：接受 Stage 2 成果；授權 CLI／選單揭露＋本機 Candidate Freeze；不重開 Stage 1／2；不另排階段性 Independent Review（整段 Candidate 待 Independent CR）。

**工程結案（2026-12-15）**：**CLOSED WITH NOTES**。PR #42 MERGED；Merge／master tip **`a100e4f`**；PR CI／master CI SUCCESS。Findings：N-01 FIXED；N-02／N-03 ACCEPTED NOTE；N-04 CLOSED；本機↔CI Skip 差＝NOTE。永久封存／INDEX／私人／正式 UAT＝**PENDING**。**不得**宣稱正式部署或真實資料驗收完成。

### FR-17：跨年度完整交易報表（P1；分階段）

產品目的：年度報表改採**共同報表截止日**完整投影後，再依**原始買入年度**歸屬；修正「以各買入年年底限制賣出」導致跨年賣出在買入年視角仍像未結清之問題。

**適用**：台股 TW、複委託 CB。**不重開 FR-15／FR-16**；**不**提前 FR-18／19；**不**改 FIFO 核心或財務公式；**無** Schema／Migration。

**Stage 1 — Contract & Cross-Year Projection**

- Stage ID＝`fr17_stage1_cross_year_projection`；技術契約見 SPEC §9.6。
- 共同 as_of（預設執行日；含當日）；多年度批次共用同一 as_of。
- TW／CB 僅使用最新有效持久化 FIFO Run；報表路徑**禁止**重跑 FIFO；CB **禁止**記憶體重算替代。
- 重用既有投影／費用分攤；財務閘在年度篩選前判斷。

**Stage 2 — Integration & Candidate Freeze（本輪）**

- Stage ID＝`fr17_stage2_integration_candidate_freeze`。
- CLI／互動選單／多年度批次／Excel 入口傳遞共同 as_of；批次只解析一次。
- CB 持久化 Run 端到端合成驗證；未歸屬例外不跨年重複計入統計。
- **不**另排 Stage 1 Independent Review；本 Stage 結束後進入 Independent CR。

**Owner 裁示（2026-12-15；核准 Stage 0）**

1. 年度歸屬＝原始買入年；後續賣出仍歸原買入年。
2. 同一次執行／多年度批次＝單一共同 as_of；預設 today；含當日；**不再**以各買入年 12-31 限制賣出。
3. 過期／缺／無效 Run → 明確要求先 FIFO 更新；維持 FR-16 及既有財務安全閘。
4. 截止日後賣出不得認列；重建截止日剩餘庫存；部分／跨年賣出保留；不重複計價金／費／本金／損益。
5. 例外：可歸屬買入年者按年呈現；無法歸屬者標示未歸屬；不得以日期／年篩隱藏 Blocking；不放寬 Allow Partial。
6. 帳戶／商品／產品／幣別隔離；不跨帳戶配對；不直接加總不同幣別；報表零 DB 寫入。

**工程結案（2026-12-15）**：**CLOSED WITH NOTES**。PR [#43](https://github.com/poyu88/trading_report/pull/43) MERGED；Merge／master tip **`4935b12`**；PR CI／master CI SUCCESS。Notes：本機↔CI Skip 差＝NOTE；永久封存／INDEX／私人／正式 UAT＝**PENDING**。**不重新開啟** FR-16／17；後續 Excel 欄位改版見 **FR-19**。

### FR-19：TW／CB Excel 報表規格整合（P1）｜CLOSED WITH NOTES

產品目的：統一台股／複委託 Excel 欄位與版面；吸收複委託明細優點；統計摘要完整化；個股保留 FIFO 與原始交易（19.5）。**不重開 FR-15／16／17**；**不**另建財務引擎；報表零 DB 寫入／不重跑 FIFO。

**工程結案（2026-12-15）**：**CLOSED WITH NOTES**。PR [#44](https://github.com/poyu88/trading_report/pull/44) MERGED；Merge／master **`0703031`**；PR CI／master CI SUCCESS。Notes：N-01 ACCEPTED；CI／本機 Skip 差＝NOTE；私人／正式 UAT、永久封存／INDEX＝**PENDING**。後續 CLI 架構見 **FR-18**。

### FR-18：統一 CLI 架構與操作契約（P1；分階段）

共用 CLI Shell＋選單定義＋產品 Adapter；單層主選單（三大視覺分組）；TW／CB 共通編號 0～13。**不**改變非互動 JSON／Exit、FIFO／財務公式、FR-19 legacy 預設。

**Stage 0（2026-12-15）**：設計盤點 **ACCEPTED**（D-01／02／03／08／10 等）。

**Stage 1 — Unified CLI Shell & Adapters（階段性驗收接受）**

- Stage ID＝`fr18_stage1_unified_cli_shell`；Baseline `0703031`；Branch `feat/fr18-unified-cli`。
- 實作 `backend/cli_shell/`；TW／CB 接入既有選單能力；CB 無契約項明示 N/A；待裁決項標 PENDING（不誤標 N/A）。
- 共通 `ensure_output_dir`（安全閘先於 mkdir）。

**Stage 2 — CB 批次／UX 對齊（階段性完成）**

- Stage ID＝`fr18_stage2_cb_batch_ux`。
- CB 批次匯入（掃描／多選／Preview／原件移置；內部 archive ≠ 移置）；單一預覽；來源追溯；FIFO 多帳戶 freshness；多年年報／選股／開資料夾；對帳異常唯讀；完整路徑；共用設定入口。

**Stage 3 — 最終契約補齊及 Candidate Freeze（本輪）**

- Stage ID＝`fr18_stage3_contract_freeze`。
- Owner 核准 D-04／D-05／D-09 最小方案：TW #6／#7 重用既有財務／audit；TW／CB #13 產品備份（≠工程永久封存）；共用設定檔以 `cb.` 前綴區分 CB 鍵並保留未知鍵。
- TW／CB 主選單 1～13＋0 完整可操作（CB #3／#8 維持核准 N/A）。
- **不**改非互動 JSON／Exit、FIFO／財務核心、FR-19 legacy 預設；**不** Schema／Migration；**不**標 FR-18 CLOSED／Final Acceptance。

## 6. 明細報表欄位定義（參考舊紀錄表）

| Excel 欄 | 欄名（原表） | 新版型別 | 新版用途／規則 |
|---|---|---|---|
| A | 買入日期 | 日期／空 | 配對買進日；買進片段必填 |
| B | 賣出日期 | 日期／空 | 已配對賣出日；未賣出留空 |
| C | 股票代號 | 文字 | 股票代號（保留前導零） |
| D | 商品名稱 | 文字／空 | 來源名稱 |
| E | 類別 | 文字 | `現股`（CASH）或 `現沖`（DAY_TRADE） |
| F | 買價 | 數值 | 原始買進單價 |
| G | 股數（買） | 整數 | 該輸出片段的買進股數 |
| H | 手續費（買） | 數值 | 買進交易費用第一次出現時填入 |
| I | 賣價 | 數值／空 | 已配對賣出單價 |
| J | 股數（賣） | 整數／空 | 已配對片段股數；未賣出留空 |
| K | 手續費（賣） | 數值／空 | 賣出交易費用第一次出現時填入 |
| L | 交易稅 | 數值／空 | 賣出交易稅第一次出現時填入 |
| M | 利息 | 數值／空 | 若來源有且已支援該交易類型才帶入 |
| N | 融資金額 | 數值／空 | 未支援融資時留空，不虛構 |
| O | 融資年息 | 數值／空 | 未支援融資時留空，不虛構 |
| P | 成本 | 數值 | 本片段買入價金＋應歸屬此列的一次性買費 |
| Q | 收入 | 數值／空 | 本片段賣出價金－應歸屬此列的一次性賣費、交易稅及利息 |
| R | 損益 | 數值／空 | Q − P；未賣出留空 |
| S | 獲利率 | 比率／空 | 已實現片段損益 ÷ 成本；成本為 0 時留空／例外 |
| T | 實際報酬率 | 比率／空 | 舊欄名保留，**定義未確認前留空**，不得擅自複製 S |
| U | 券商 | 文字 | 來自帳戶主檔 |
| V | 大盤連動性 | 數值／空 | 無外部資料時留空 |
| W | 備註 | 文字／空 | 可寫原始備註，但勿塞入金額合計或型別不符的值 |

> A～W 為初版相容的視覺欄位；系統內的 `buy_trade_id`、`sell_trade_id`、`allocation_id`、`report_run_id` 不塞進上述業務欄，而另見報表旁的稽核檔。未經核准，不擅自更改欄名含義。

## 7. FIFO 與費用範例

買進 B1：1,000 股、買手續費 20；買進 B2：500 股、買手續費 10。賣出 S1：1,200 股、賣手續費 18、交易稅 36。

配對：B1→S1 1,000；B2→S1 200；B2 留存 300。

- B1 的買費 `20` 在 B1 第一次輸出片段；B2 的買費 `10` 在 B2 第一次輸出片段；B2 未賣片段買費 `0`。
- S1 的賣費 `18`、稅 `36` 只在 S1 的第一筆配對片段；第二片段均為 `0`。
- 源資料中 B1、B2、S1 各保留**一筆未拆的交易**；只有配對與報表有多片段。
- 若出現買進早於本批資料的賣出而缺少先前買進，須先記錄缺額，不得將未來買進倒填。

## 8. 非功能性需求

| ID | 要求／驗收方式 |
|---|---|
| NFR-01 | 完全本機離線可用；不需任何付費 API 或資料庫服務 |
| NFR-02 | 任何原始檔讀取前後 SHA-256 不變；入庫不修改來源 |
| NFR-03 | `Decimal` 運算，股數整數；誤差及尾差規則可測試、可追溯 |
| NFR-04 | 資料庫啟用外鍵；關鍵流程採 ACID 交易，失敗回滾 |
| NFR-05 | DB、券商原檔、輸出報表、備份、個人憑證不納入 Git |
| NFR-06 | 同一組交易、同一排序規則、同一演算法版本，可重現相同配對 |
| NFR-07 | Excel 明細每一列符合固定型別；沒有合計列、文字形式數值與偽日期 |
| NFR-08 | 錯誤與例外定位到來源檔、工作表、列號、欄位與原因 |
| NFR-09 | 不直接覆寫已產生的報表；資料庫須可備份與驗證復原 |
| NFR-10 | 匯出採暫存檔→驗證→安全重新命名；錯誤不得宣告成功 |

## 9. V1 驗收案例（必須有 pytest／端到端測試）

1. `Statement (2).xls` 正確辨識為 HTML 表格，得到 65 筆有效交易（22 BUY、43 SELL），兩筆總合列不入庫。
2. 同一檔案、同一帳戶重複匯入不產生新交易；其他檔的相似成交列出待查而非擅自刪除。
3. 一買多賣、一賣多買、部分賣出、未售尾數、完整結清結果及總股數守恆。
4. 來源手續費與交易稅在每筆交易各只出現一次，總額守恆；費用不是按數量分攤。
5. 賣出早於所有已知買進時報缺少期初庫存，不配對未來買進。
6. 同日 CASH：Pass 1 開盤前庫存優先沖減後再入庫當日買；Pass 2 允許同日未用 BUY 補沖未配 SELL；仍不足時 `INSUFFICIENT_PRIOR_BUYS`（不因缺時間／序號改標 `ORDER_AMBIGUITY`）。僅明確標示 DAY_TRADE 才走現沖池；不得因補沖而改寫來源為 DAY_TRADE。
7. 無相容帳戶或無同股票代號時，不跨帳戶或不同股票配對。
8. 每次輸出明細 `.xlsx`：**僅一列表頭＋全部明細列，沒有末列小計／總計**；A～W 型別檢查通過。
9. 空值是真正空白，買賣價格／股數／金額為數值，日期為 Excel 日期；股票代號為文字。
10. 在不安裝 Microsoft Excel、不連網下可完成解析、入庫、FIFO、Excel 報表輸出與稽核。
11. `--allow-partial` 只能產生 `DRAFT` 報表並附例外；預設阻擋性例外不得顯示對帳已完成。
12. 原始交易與匯入／配對／報表均有可追溯的識別碼；備份恢復後筆數與雜湊核對成功。
13. 玉山合成／本機 `玉山.xlsx`：日期繼承與次列代號正確；小計排除；65 筆（含 2 筆現沖）類型驗證全部通過並可入庫；現沖同日 FIFO（含先賣後買）且不占用 CASH；檔內僅四種已支援時來源核對 `matched=true`。另：未支援候選列須成例外而非靜默消失，且**不計入**來源核對（對照 SPEC ING-05～ING-08、NORM-03/04/05、FIFO-07/08）。

## 10. 實作優先順序

- **P0 / Milestone 1 — 資料層**：原始檔格式偵測、券商 mapping profile、正規化、SQLite schema、去重及驗證。
- **P0 / Milestone 2 — 配對層**：Opening lots 政策、FIFO 演算法、費用一次性落點、完整稽核與例外管理。
- **P0 / Milestone 3 — 報表層**：按舊紀錄表 23 欄產生**純明細 XLSX**，型別驗證、無總計列、CLI 與完整測試。
- **P0 / Milestone 3b — 年度 FIFO 明細（FR-12）**：依已歸檔配對做截止日投影與年度匯出（Stage 1）；互動選單整合（Stage 2）另案。**CLOSED WITH NOTES**。
- **P0 / Milestone 3c — 個股全歷史交易（FR-13）**：Stage 1 唯讀查詢（本輪）；Stage 2 股票主檔／關聯；Stage 3 報表核心；Stage 4 Excel；Stage 5 CLI；Stage 6 整合交付。後續 Stage 另案授權。K 線／逐日損益／視覺化＝Future／DEFERRED。
- **P0 / Milestone 3d — 複委託交易管理（FR-14）**：**CLOSED WITH NOTES**（Accepted＠`6e41b15`；Merge `c844a13`／PR #28；§1.102）。Stage 1＝**LOCKED**；Stage 2～6＝**CLOSED WITH NOTES**。正式 Migration／正式 CB DB 啟用 **另案**。與台股 DB／契約隔離。
- **P0 / Milestone 3e — 融資 MARGIN（FR-15）**：**CLOSED WITH NOTES**。Stage 1～4＝**CLOSED WITH NOTES**（Accepted＠`12b350b`／`e17fefa`／`71484e8`／`02f5dfe`；Merge `332803c`／`241d485`／`ba30456`／`99ab467`；§1.110／§1.114／§1.119／§1.122～1.123）。正式 Migration／VP-TR-009／永豐未知縮寫／融券＝另案。
- **P0 / Milestone 3f — 同日融資順序（FR-16）**：**CLOSED WITH NOTES**（PR [#42](https://github.com/poyu88/trading_report/pull/42) MERGED；master **`a100e4f`**；CI SUCCESS）。永久封存／私人 UAT＝**PENDING**。**不重開**。
- **P1 / Milestone 3g — 跨年度完整交易報表（FR-17）**：**CLOSED WITH NOTES**（PR #43／`4935b12`；SPEC §9.6）。
- **P1 / Milestone 3h — Excel 報表規格整合（FR-19）**：Stage 1 進行中（SPEC §9.7；L2 legacy／v2）。**不**提前 FR-18；**不**改 FIFO／財務公式。
- **P1 — 統計層與介面**：獨立統計報表（`report stats` 等）、Streamlit 本機介面、更多券商 profile。**FR-12～FR-19 ≠ P1 統計報表；≠ 獨立庫存報表。**
- **DEFERRED（產品）**：庫存與持股成本報表（Owner 明確暫緩）；K 線整合及衍生績效視覺化。

## 11. 未確認的業務決策（Agent 不得自行假定）

1. 只有成交日期而缺時間時，同日 CASH 買賣如何判定成交順序？**已定案：Pass 1 採開盤前庫存優先沖減（先賣後入庫當日買）；Pass 2 以同日未用 BUY 補沖未配 SELL；仍不足則 `INSUFFICIENT_PRIOR_BUYS`，不再因缺序標 `ORDER_AMBIGUITY`。**
2. 期初持倉的來源、成本基礎如何確認？**預設不得從舊彙總表猜測買價或來源成交。**
3. 帳戶與跨券商移轉規則？**預設不得跨帳戶 FIFO。**
4. `實際報酬率`、`大盤連動性` 原先的明確算法？**預設留空，不臆測。**
5. 其他交易類型、股數單位（股／張）、手續費折抵、特殊稅費？**已定案：自動處理明確可辨識的現股（CASH）與現沖（DAY_TRADE）。融資（MARGIN）入庫／安全閘＝FR-15 Stage 1（CLOSED WITH NOTES；財務投影另 Stage）。融券／配股等其餘類型仍列例外，不自行擴張。**
6. 如同一檔不同匯入檔重複包含實際相同成交，需依來源交易 ID 或人工核准建立合併關係。
7. 年度 FIFO 明細報表之截止日、歸檔投影、零寫入與拒絕策略？**已定案（FR-12／J-01～J-13；Allow Partial 補裁）：** 固定截止日；僅有效最新 AllocationRun；報表不執行 FIFO；摘要獨立工作表；預設完整模式擋適用 blocking；`--allow-partial` 可產 DRAFT＋FIFO 例外明細（對齊 report detail）；完全零 DB 寫入。細節以 SPEC 為準。
8. 個股全歷史報表之未實現損益與評價價？**已定案（FR-13）：** 本產品不提供手動評價價、行情下載或外部 API；未結清損益欄位留白；保留剩餘股數／剩餘成本／已有合法費用。K 線關聯屬 Future／DEFERRED。
9. 個股報表是否新增持久化股票主檔／Schema？**Stage 1 不授權**；**Stage 2（2026-12-03）已核准並授權實作** `stock_master`（`stock_id` 自然主鍵）；Formal DB Migration 另授權。
10. 複委託／海外市場是否併入台股 `trades` 與同一正式 DB？**已定案（FR-14）**：**否**。獨立產品 DB；共用 FIFO 核心；專屬八費與財務政策；見 SPEC §9.3。FR-14 母功能＝**CLOSED WITH NOTES**（Accepted＠`6e41b15`；Merge `c844a13`；§1.102）；正式 Migration／正式 CB DB 啟用另案授權。

## 12. V1 不做的事

- 不從舊版 Excel 讀取「目前庫存」作為正式交易資料；僅借用報表欄位與風格。
- 不沿用舊版直接寫入 Excel 的程序、公式和統計總計列。
- 不自動接券商 API、即時下單、匯率換算、稅務申報、短線策略、融資融券、股利及公司行動。
- 不建置公網服務、不上傳交易資料到雲端、不使用付費套件。

## 13. 官方技術參考

- SQLite 官方：https://www.sqlite.org/about.html
- SQLAlchemy SQLite 官方：https://docs.sqlalchemy.org/en/20/dialects/sqlite.html
- python-calamine：https://pypi.org/project/python-calamine/
- uv：https://docs.astral.sh/uv/

## 14. 品質開發流程（引用）

功能開發與 Bug 修復的端到端流程（PRD／SPEC → TDD → Commit → Push → PR → GitHub CI → Code Review → UAT → Merge）見：

- [`docs/DEVELOPMENT_WORKFLOW.md`](../DEVELOPMENT_WORKFLOW.md)

測試方法見 [`docs/test/TDD.md`](../test/TDD.md)；實際結果見 [`docs/test/TDD_STATUS.md`](../test/TDD_STATUS.md)。
財務與欄位契約以本文及 `docs/spec/SPEC.md` 為準；流程文件**不**覆寫本 PRD 的業務規則。
本機 pytest／GitHub CI 通過**不**等同人工 UAT 通過。

> 本文是新專案規格；以兩份附件作為**來源格式與報表欄位參考**。示例金額與交易分配為說明用，不代表附件內的實際成交數值。
