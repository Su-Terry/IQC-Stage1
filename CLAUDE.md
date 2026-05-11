# 📑 CLAUDE.md - WorldQuant BRAIN Alpha 自動化工廠

# 專案目標
這是一個高吞吐量的分散式量化回測系統。利用演算法生成數學公式 (Alpha)，派發給多個 Worker 呼叫 WorldQuant BRAIN API 進行回測，並將高分結果存入資料庫。

# 技術棧限制 (Strict Tech Stack)
- **語言**：嚴格使用 Python 3.10+
- **套件管理**：全面採用 `uv`。嚴禁使用傳統 `pip`。
- **通訊與派發**：嚴格使用 **ZeroMQ (pyzmq)** (ROUTER/DEALER)。
- **基礎設施**：使用 Docker 與 Docker Compose 容器化 Worker。
- **資料庫**：SQLite (SQLAlchemy)。
- **公式生成**：使用 `ast` 實作基因演算法 (Genetic Programming)。

# Alpha 語法規範 (Expression Syntax)
- **唯一真經**：所有公式必須嚴格參照 `docs/brain_operators.md`。
- **維度對齊 (核心修復)**：
    - 執行加減法 (`+`, `-`) 或比較運算 (`>`, `<`, `==`) 時，兩側運算子必須先進行歸一化。
    - **min/max維度對齊**：在使用 `min(A, B)` 與 `max(A, B)` 時，A 與 B 必須先經過歸一化處理。
    - **強制做法**：兩側必須分別包裝在 `rank()` 或 `zscore()` 內以消除單位差異。
    - **禁止結構**：嚴禁 `min(常數, 原始欄位)` 或 `max(volume, close)` 等維度不相容的組合。
- **強制拼寫**：
    - 必須使用 `ts_std_dev`（而非 `ts_std`）。
    - 必須使用 `ts_corr`（而非 `ts_correlation`）。
    - 時間序列函數必須帶有 `ts_` 前綴。
- **特殊算子約束 (Operator Constraints)**：
    - **log / exp / sqrt**：輸入端必須為無單位數據。
    - **強制做法**：嚴禁直接對原始欄位（如 `close`, `volume`）取 `log`。必須先轉換為比率 `(x / ts_delay(x, 1))` 或包裝在 `rank()` / `zscore()` 內。
- **算子嵌套順序限制 (Operation Ordering)**：
    - **TS在內，CS在外**：時間序列 (TS) 必須在內，橫截面 (CS) 必須在外。
    - **正確示範**：`rank(ts_delta(close, 10))` ✅
    - **錯誤示範**：`ts_delta(rank(close), 10)` ❌
    - **嚴禁結構**：禁止將 `rank`, `group_neutralize`, `group_rank` 等橫截面函數作為輸入傳給 `ts_delay`, `ts_delta`, `ts_mean` 等時間序列函數。
- **參數約束**：
    - `group_mean` 必須傳入 3 個參數：`(x, weight, group)`。
    - `group_neutralize` / `group_rank` 必須傳入 2 個參數：`(x, group)`。
    - **禁止清單**：嚴禁產出 `returns`, `delay`, `ts_min`, `ts_max`。
    - **複雜度**：AST 深度必須 $\ge 2$，禁止生成單一欄位。
- **禁止自定義變數**：嚴格禁止在公式中使用任何自定義名稱（如 high_return, price_diff）。所有識別符必須為官方算子或基本欄位。
- **原始欄位限定**：所有數據來源必須嚴格限定於：`open`, `close`, `high`, `low`, `volume`, `vwap` 以及 `subindustry`, `industry`, `sector`。
- **自定義變數禁用清單**：
  - 禁止任何含有 `_return`, `_diff`, `_change` 的變數名
  - 禁止 `high_`, `close_`, `price_` 開頭的自定義變數
  - 禁止 `custom_` 開頭的任何變數名
  - 僅允許官方 WorldQuant BRAIN 算子和 6 個基本價格/成交量欄位

# 開發規範 (Guidelines)
1. **漸進式開發**：一次實作一個模組，並建立測試腳本。
2. **錯誤處理**：外部 API 呼叫必須實作 **Exponential Backoff** 處理 HTTP 429。
3. **程式碼風格**：Type Hints 與 Google Style 註解，SQLAlchemy 必設 `expire_on_commit=False`。

# 常用指令
- **執行測試**：`uv run pytest`
- **啟動工廠**：`make start`
- **收割高分**：`make harvest`
- **環境重置**：`make stop && make clean-db`