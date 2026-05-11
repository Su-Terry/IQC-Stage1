# 🧠 WorldQuant BRAIN 官方算子手冊 (IQC 2026 版)

## 1. 算術運算 (Arithmetic)
| 算子 | 語法 | 說明 |
| :--- | :--- | :--- |
| **abs** | `abs(x)` | 傳回絕對值。 |
| **add** | `add(x, y, filter=false)` 或 `x + y` | 元素加法。`filter=true` 時將 NaN 視為 0。 |
| **divide** | `divide(x, y)` 或 `x / y` | $x / y$。 |
| **inverse** | `inverse(x)` | $1 / x$。 |
| **log** | `log(x)` | 自然對數，常用於正值數據轉換。 |
| **max / min** | `max(x, y, ...)` / `min(x, y, ...)` | 多個輸入中的最大值或最小值（至少 2 個輸入）。 |
| **multiply** | `multiply(x, y, ...)` 或 `x * y` | 元素乘法。`filter=true` 時將 NaN 視為 0。 |
| **power** | `power(x, y)` 或 `x ^ y` | 指數運算 $x^y$。 |
| **reverse** | `reverse(x)` | 即 `-x`。 |
| **sign** | `sign(x)` | 傳回正負號：正數為 1, 負數為 -1, 零為 0。 |
| **signed_power** | `signed_power(x, y)` | $x$ raised to the power of $y$ 且保留 $x$ 的符號。 |
| **sqrt** | `sqrt(x)` | 非負平方根。等同於 `power(x, 0.5)`。 |
| **subtract** | `subtract(x, y)` 或 `x - y` | 元素減法。 |

## 2. 邏輯運算 (Logical)
| 算子 | 語法 | 說明 |
| :--- | :--- | :--- |
| **and / or** | `and(a, b)` / `or(a, b)` | 邏輯與 / 邏輯或。 |
| **if_else** | `if_else(cond, x, y)` | 條件判斷：若 `cond` 為真傳回 `x`，否則傳回 `y`。 |
| **比較運算** | `<`, `<=`, `==`, `>`, `>=`, `!=` | 基本數值比較，符合條件傳回 1，否則傳回 0。 |
| **is_nan** | `is_nan(input)` | 判斷是否為 NaN。 |
| **not** | `not(x)` | 邏輯非。 |

## 3. 時間序列 (Time Series)
> **重要：** 舊版的 `delay`, `sum`, `std` 在此版本必須使用 `ts_` 前綴。

| 算子 | 語法 | 說明 |
| :--- | :--- | :--- |
| **ts_arg_max / min** | `ts_arg_max(x, d)` | 傳回過去 `d` 天內最大/最小值發生的天數（今天為 0）。 |
| **ts_av_diff** | `ts_av_diff(x, d)` | 傳回 `x - ts_mean(x, d)` 並忽略 NaN。 |
| **ts_corr** | `ts_corr(x, y, d)` | 過去 `d` 天 $x$ 與 $y$ 的 Pearson 相關係數。 |
| **ts_covariance** | `ts_covariance(y, x, d)` | 過去 `d` 天 $y$ 與 $x$ 的共變異數。 |
| **ts_delay** | `ts_delay(x, d)` | 取得 `d` 天前的值。 |
| **ts_delta** | `ts_delta(x, d)` | 取得 `x - ts_delay(x, d)`。 |
| **ts_mean** | `ts_mean(x, d)` | 過去 `d` 天的簡單移動平均。 |
| **ts_std_dev** | `ts_std_dev(x, d)` | 過去 `d` 天的標準差。 |
| **ts_sum** | `ts_sum(x, d)` | 過去 `d` 天的總和。 |
| **ts_rank** | `ts_rank(x, d)` | 過去 `d` 天內當前值的百分比排名。 |
| **ts_zscore** | `ts_zscore(x, d)` | 時間序列 Z-score。 |
| **ts_regression** | `ts_regression(y, x, d, lag, rettype)` | 滾動線性迴歸參數。 |
| **ts_product** | `ts_product(x, d)` | 過去 `d` 天的乘積。 |
| **kth_element** | `kth_element(x, d, k)` | 過去 `d` 天中的第 `k` 個值。 |
| **ts_quantile** | `ts_quantile(x, d, driver)` | 滾動窗口內的分位數轉換。 |

## 4. 橫截面運算 (Cross Sectional)
| 算子 | 語法 | 說明 |
| :--- | :--- | :--- |
| **rank** | `rank(x, rate=2)` | 全市場排名，傳回 0.0 到 1.0 之間的數值。 |
| **zscore** | `zscore(x)` | 橫截面 Z-score。 |
| **quantile** | `quantile(x, driver, sigma)` | 排名轉換為特定分佈（gaussian, cauchy, uniform）。 |
| **scale** | `scale(x, ...)` | 將輸入縮放至特定 Booksize。 |
| **winsorize** | `winsorize(x, std=4)` | 去除極端值（限制在 $n$ 個標準差內）。 |

## 5. 群組運算 (Group)
| 算子 | 語法 | 說明 |
| :--- | :--- | :--- |
| **group_mean** | `group_mean(x, weight, group)` | **注意：需 3 個參數**。群組加權平均。 |
| **group_neutralize**| `group_neutralize(x, group)` | 產業中立化（減去群組平均值）。 |
| **group_rank** | `group_rank(x, group)` | 群組內排名。 |
| **group_zscore** | `group_zscore(x, group)` | 群組內 Z-score。 |
| **group_scale** | `group_scale(x, group)` | 群組內數值縮放至 0 到 1 之間。 |

## 6. 轉換與其他 (Transformational / Vector)
| 算子 | 語法 | 說明 |
| :--- | :--- | :--- |
| **bucket** | `bucket(rank(x), range or buckets)` | 將浮點數轉換為使用者定義的桶（Index）。 |
| **trade_when** | `trade_when(x, y, z)` | 根據特定條件改變 Alpha 值或持倉。 |
| **vec_avg / sum** | `vec_avg(x)` / `vec_sum(x)` | 向量欄位的平均或總和。 |