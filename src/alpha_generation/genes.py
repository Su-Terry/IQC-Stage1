"""
基因庫定義 - 基於 WorldQuant BRAIN 官方算子手冊 (IQC 2026 版)
嚴格遵循 docs/brain_operators.md 中的標準語法和參數
"""
from typing import List, Dict, Any

# 基礎數據字段 - 策略轉型：加入基本面數據解決過度擬合
DATA_FIELDS: List[str] = [
    # === 🎯 官方量價數據 (Official Price-Volume Data) ===
    "close",
    "open", 
    "high",
    "low",
    "volume",
    "vwap",
    
    # === 對數轉換 (使用無單位數據) ===
    "log(close / ts_delay(close, 1))",    # 價格比率對數 - 標準化報酬
    "log(volume / ts_delay(volume, 1))",  # 成交量比率對數 - 標準化變化
    
    # === 量價衍生指標 ===
    "close / ts_delay(close, 1) - 1",   # 股價報酬率
    "open / ts_delay(open, 1) - 1",     # 開盤價報酬率
    "high / ts_delay(high, 1) - 1",     # 最高價報酬率
    "low / ts_delay(low, 1) - 1",       # 最低價報酬率
    "volume / ts_delay(volume, 1) - 1", # 成交量變化率
    "vwap / ts_delay(vwap, 1) - 1",     # VWAP變化率
    
    # === 量價關係指標 ===
    "close / open",                      # 收開比
    "high / low",                        # 高低比
    "vwap / close",                      # VWAP收盤比
    "volume / vwap",                     # 成交量VWAP比
]

# 單變數運算符 - 嚴格按照 BRAIN 官方手冊
OPERATORS_1D: List[str] = [
    # 橫截面運算
    "rank({})",
    
    # 時間序列運算 - 使用官方語法
    "ts_rank({}, 5)",
    "ts_rank({}, 10)", 
    "ts_rank({}, 20)",
    "ts_mean({}, 5)",
    "ts_mean({}, 10)",
    "ts_mean({}, 20)",
    "ts_std_dev({}, 5)",      # 修正：官方是 ts_std_dev 不是 ts_std
    "ts_std_dev({}, 10)",
    "ts_std_dev({}, 20)",
    "ts_sum({}, 5)",
    "ts_sum({}, 10)",
    "ts_delta({}, 1)",        # 修正：官方是 ts_delta 不是 delta  
    "ts_delta({}, 5)",
    "ts_delta({}, 10)",
    "ts_delay({}, 1)",
    "ts_delay({}, 5)",
    # 增加 ts_zscore 權重 - 捕捉標準化波動
    "ts_zscore({}, 5)",
    "ts_zscore({}, 10)",
    "ts_zscore({}, 20)",
    "ts_zscore({}, 30)",
    # 增加 ts_std_dev 權重 - 捕捉波動率變化
    "ts_std_dev({}, 3)",
    "ts_std_dev({}, 7)",
    "ts_std_dev({}, 15)",
    
    # 算術運算 (注意：log等函數需要無單位輸入)
    "abs({})",
    "sign({})",
    "reverse({})",            # 官方推薦，等同於 -{}
    
    # 數學函數 (僅用於無單位數據 - 由生成器驗證)
    "log(rank({}))",          # log只能用於rank後的數據
    "sqrt(abs({}))",          # sqrt確保非負輸入
]

# 雙變數運算符 - 使用官方標準算子，強制維度對齊
OPERATORS_2D: List[str] = [
    # 時間序列相關性 - 修正為官方語法
    "ts_corr({}, {}, 5)",     
    "ts_corr({}, {}, 10)", 
    "ts_corr({}, {}, 20)",
    "ts_corr({}, {}, 30)",
    
    # 安全的算術運算（維度對齊）
    "rank({}) + rank({})",     # 強制 rank 對齊
    "rank({}) - rank({})",     # 強制 rank 對齊
    "{} * {}",
    "{} / {}",
    "max({}, {})",
    "min({}, {})",
    
    # 複合表達式（維度安全）
    "(rank({}) + rank({})) / 2",
    "ts_zscore({}, 10) - ts_zscore({}, 10)",  # zscore 維度對齊
    "{} / {} - 1",           # 比例差異
]

# 群組運算符 - 按照官方手冊修正參數
GROUP_OPS: List[str] = [
    "group_neutralize({}, subindustry)",
    "group_neutralize({}, industry)",
    "group_neutralize({}, sector)",
    "group_rank({}, subindustry)",
    "group_rank({}, industry)",
    "group_zscore({}, subindustry)",
    "group_zscore({}, industry)",
    # 注意：group_mean 需要 3 個參數，較複雜，暫時移除
]

# 數值常數
CONSTANTS: List[str] = [
    "1", "2", "3", "5", "10", "20", "30",
    "0.1", "0.5", "0.01", "0.05",
    "-1", "-0.1", "-0.5"
]

# 時間窗口參數（用於突變）
TIME_WINDOWS: List[int] = [1, 2, 3, 5, 7, 10, 15, 20, 30, 60, 120]

# 運算符權重 - 策略轉型：強制中立化，提高群組運算符權重
OPERATOR_WEIGHTS: Dict[str, float] = {
    'data_field': 0.3,      # 30% - 基礎數據字段 (降低)
    'operator_1d': 0.25,    # 25% - 單變數運算符 (降低)
    'operator_2d': 0.25,    # 25% - 雙變數運算符 (提高)
    'group_op': 0.2,        # 20% - 群組運算符 (大幅提高支持中立化)
}

# 表達式複雜度控制 - 策略轉型：提高深度限制
COMPLEXITY_LIMITS: Dict[str, int] = {
    'max_depth': 4,         # 最大嵌套深度 (從3提高到4)
    'max_length': 250,      # 最大表達式長度 (略微提高)
    'min_elements': 2,      # 最少元素數量
    'max_elements': 10,     # 最多元素數量 (提高以支持更複雜公式)
}

# 突變參數
MUTATION_PARAMS: Dict[str, float] = {
    'field_mutation_rate': 0.3,        # 字段突變率
    'operator_mutation_rate': 0.2,     # 運算符突變率
    'parameter_mutation_rate': 0.4,    # 參數突變率
    'structure_mutation_rate': 0.1,    # 結構突變率
}

def get_all_operators() -> List[str]:
    """獲取所有運算符"""
    return OPERATORS_1D + OPERATORS_2D + GROUP_OPS

def get_weighted_choice_pools() -> Dict[str, List[str]]:
    """獲取加權選擇池"""
    return {
        'data_field': DATA_FIELDS,
        'operator_1d': OPERATORS_1D,
        'operator_2d': OPERATORS_2D,
        'group_op': GROUP_OPS,
        'constant': CONSTANTS
    }

def validate_expression_complexity(expression: str) -> bool:
    """
    驗證表達式複雜度是否在允許範圍內
    
    Args:
        expression: Alpha 表達式字符串
        
    Returns:
        是否符合複雜度限制
    """
    # 檢查長度
    if len(expression) > COMPLEXITY_LIMITS['max_length']:
        return False
    
    # 檢查嵌套深度
    max_depth = 0
    current_depth = 0
    
    for char in expression:
        if char == '(':
            current_depth += 1
            max_depth = max(max_depth, current_depth)
        elif char == ')':
            current_depth -= 1
    
    if max_depth > COMPLEXITY_LIMITS['max_depth']:
        return False
    
    # 檢查括號是否平衡
    if current_depth != 0:
        return False
    
    return True

def extract_parameters_from_expression(expression: str) -> List[str]:
    """
    從表達式中提取參數（數字）
    
    Args:
        expression: Alpha 表達式字符串
        
    Returns:
        表達式中的參數列表
    """
    import re
    
    # 找出所有數字參數
    pattern = r'\b\d+\.?\d*\b'
    parameters = re.findall(pattern, expression)
    
    return parameters

def extract_fields_from_expression(expression: str) -> List[str]:
    """
    從表達式中提取數據字段
    
    Args:
        expression: Alpha 表達式字符串
        
    Returns:
        表達式中的數據字段列表
    """
    fields = []
    
    for field in DATA_FIELDS:
        if field in expression:
            fields.append(field)
    
    return fields

def get_compatible_operators(num_args: int) -> List[str]:
    """
    根據參數數量獲取兼容的運算符
    
    Args:
        num_args: 參數數量
        
    Returns:
        兼容的運算符列表
    """
    if num_args == 1:
        return OPERATORS_1D + GROUP_OPS
    elif num_args == 2:
        return OPERATORS_2D
    else:
        return []

# 策略轉型：基本面導向 Alpha 模板 - 具備經濟邏輯
ALPHA_TEMPLATES: List[str] = [
    # === 強制中立化模板 (80% 機率使用) ===
    "group_neutralize(rank({field}), industry)",
    "group_neutralize(rank({field}), subindustry)", 
    "group_neutralize(ts_rank({field}, {window}), industry)",
    "group_neutralize({field1} / {field2}, industry)",
    "group_neutralize(ts_delta({field}, {window}), subindustry)",
    
    # === 基本面與價格結合模板 (經濟邏輯) ===
    "group_neutralize(close / group_mean(equity, 1, industry), industry)",      # P/B 比相對估值
    "group_neutralize(rank(net_income / equity), subindustry)",                 # ROE 產業排名
    "group_neutralize(ts_rank(sales / equity, {window}), industry)",           # 營收效率時序排名
    "group_neutralize(cash_flow / group_mean(cash_flow, 1, sector), sector)",  # 現金流相對強度
    
    # === 基本面動態變化模板 ===
    "group_neutralize(ts_delta(net_income / sales, {window}), industry)",      # 利潤率變化
    "group_neutralize(ts_corr(close, equity, {window}), subindustry)",         # 股價資產相關性
    "group_neutralize(rank(sales) - rank(equity), industry)",                  # 規模效率落差
    
    # === 複合基本面指標模板 ===
    "group_neutralize(ts_zscore(close / sales, {window}), industry)",          # 股價營收比標準化
    "group_neutralize(rank(cash_flow / sales) - rank(net_income / sales), subindustry)", # 現金vs會計利潤
    
    # === 🔥 跨維度合成：效率類模板 (經濟邏輯核心) ===
    "group_neutralize(rank(net_income / equity), industry)",                   # ROE 排名
    "group_neutralize(ts_rank(net_income / equity, {window}), subindustry)",   # ROE 動態排名
    "group_neutralize(rank(sales / equity), industry)",                        # 資產週轉率排名
    "group_neutralize(ts_delta(net_income / sales, {window}), industry)",      # 淨利率變化
    "group_neutralize(rank(cash_flow / equity), subindustry)",                 # 現金流ROA排名
    "group_neutralize(ts_corr(close, net_income / equity, {window}), industry)", # 股價ROE相關性
    "group_neutralize(rank(sales / close), industry)",                         # 營收價值比（低估值指標）
    "group_neutralize(ts_rank(cash_flow / sales, {window}), subindustry)",     # 現金流利潤率動態
    "group_neutralize((close / equity) - rank(net_income / equity), industry)", # P/B與ROE落差
    "group_neutralize(ts_delta(sales / equity, {window}), subindustry)",       # 資產效率變化
    
    # === 跨維度價格基本面混合模板 ===
    "group_neutralize(rank(close * net_income / equity), industry)",           # 價格加權ROE
    "group_neutralize(ts_corr(close / ts_delay(close, 1) - 1, sales / equity, {window}), subindustry)", # 報酬與效率相關性
    "group_neutralize(rank(vwap / sales), industry)",                         # 成交均價營收比
    "group_neutralize(ts_rank(close / cash_flow, {window}), subindustry)",    # 股價現金流比動態
    
    # === 傳統技術分析模板 (保留少量) ===
    "group_neutralize(ts_corr({field1}, {field2}, {window}), industry)",
    "group_neutralize(rank(ts_mean({field}, {window})), subindustry)",
]

# 移除基本面欄位集合 - 策略轉型：回歸純量價數據
# FUNDAMENTAL_FIELDS 和 PRICE_FIELDS 已移除，避免API錯誤

def get_random_template() -> str:
    """
    獲取隨機 Alpha 模板
    
    Returns:
        隨機選擇的 Alpha 模板
    """
    import random
    return random.choice(ALPHA_TEMPLATES)