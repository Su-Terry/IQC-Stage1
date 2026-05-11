"""
Alpha 表達式生成器 - 基於 AST 和基因演算法的 Alpha 公式生成引擎
"""
import random
import re
import logging
from typing import List, Dict, Any, Optional, Tuple
from abc import ABC, abstractmethod

from .genes import (
    DATA_FIELDS, OPERATORS_1D, OPERATORS_2D, GROUP_OPS, CONSTANTS,
    TIME_WINDOWS, OPERATOR_WEIGHTS, COMPLEXITY_LIMITS, MUTATION_PARAMS,
    ALPHA_TEMPLATES, get_weighted_choice_pools, validate_expression_complexity,
    extract_parameters_from_expression, extract_fields_from_expression,
    get_compatible_operators, get_random_template
)

logger = logging.getLogger(__name__)


class ExpressionNode(ABC):
    """抽象語法樹節點基類"""
    
    @abstractmethod
    def generate(self) -> str:
        """生成表達式字符串"""
        pass
    
    @abstractmethod
    def depth(self) -> int:
        """計算節點深度"""
        pass


class DataFieldNode(ExpressionNode):
    """數據字段節點"""
    
    def __init__(self, field: str):
        self.field = field
    
    def generate(self) -> str:
        return self.field
    
    def depth(self) -> int:
        return 1


class ConstantNode(ExpressionNode):
    """常數節點"""
    
    def __init__(self, value: str):
        self.value = value
    
    def generate(self) -> str:
        return self.value
    
    def depth(self) -> int:
        return 1


class UnaryOperatorNode(ExpressionNode):
    """單變數運算符節點"""
    
    def __init__(self, operator: str, operand: ExpressionNode):
        self.operator = operator
        self.operand = operand
    
    def generate(self) -> str:
        return self.operator.format(self.operand.generate())
    
    def depth(self) -> int:
        return 1 + self.operand.depth()


class BinaryOperatorNode(ExpressionNode):
    """雙變數運算符節點"""
    
    def __init__(self, operator: str, left: ExpressionNode, right: ExpressionNode):
        self.operator = operator
        self.left = left
        self.right = right
    
    def generate(self) -> str:
        return self.operator.format(self.left.generate(), self.right.generate())
    
    def depth(self) -> int:
        return 1 + max(self.left.depth(), self.right.depth())


class AlphaGenerator:
    """
    Alpha 表達式生成器
    使用基因演算法和抽象語法樹生成合法的 WorldQuant BRAIN Alpha 表達式
    """
    
    def __init__(
        self,
        seed: Optional[int] = None,
        max_depth: int = 4,            # 策略轉型：預設深度提高到4
        min_depth: int = 2,
        max_length: int = 250,         # 策略轉型：長度提高支持更複雜公式
        use_templates: bool = True,
        neutralize_ratio: float = 0.8,  # 策略轉型：80%強制中立化
        cross_dimensional_ratio: float = 0.3  # 跨維度合成：30%強制價格基本面混合
    ):
        """
        初始化 Alpha 生成器
        
        Args:
            seed: 隨機種子
            max_depth: 最大表達式深度
            min_depth: 最小表達式深度（預設2，確保至少有一層運算子）
            max_length: 最大表達式長度
            use_templates: 是否使用預定義模板
            neutralize_ratio: 強制中立化比例（預設0.8即80%）
            cross_dimensional_ratio: 強制跨維度混合比例（預設0.3即30%）
        """
        if seed is not None:
            random.seed(seed)
        
        self.max_depth = min(max_depth, COMPLEXITY_LIMITS['max_depth'])
        self.min_depth = max(min_depth, 2)  # 強制最小深度 >= 2
        self.max_length = min(max_length, COMPLEXITY_LIMITS['max_length'])
        self.use_templates = use_templates
        self.neutralize_ratio = neutralize_ratio  # 策略轉型：中立化比例
        self.cross_dimensional_ratio = cross_dimensional_ratio  # 跨維度合成：混合比例
        
        # 統計信息
        self.generation_stats = {
            'total_generated': 0,
            'valid_generated': 0,
            'template_used': 0,
            'ast_generated': 0,
        }
        
        logger.info(f"AlphaGenerator initialized with max_depth={self.max_depth}, min_depth={self.min_depth}, max_length={self.max_length}")
    
    def generate(self) -> str:
        """
        生成 Alpha 表達式
        
        Returns:
            生成的 Alpha 表達式字符串
        """
        self.generation_stats['total_generated'] += 1
        
        max_attempts = 10
        for attempt in range(max_attempts):
            try:
                # 策略轉型：強制80%中立化決策
                need_neutralization = random.random() < self.neutralize_ratio
                
                # 🔥 跨維度合成：30%強制價格基本面混合決策
                need_cross_dimensional = random.random() < self.cross_dimensional_ratio
                
                # 🚨 模板驅動生成：確保 100% 通過 Linter
                expression = self._generate_from_robust_template(
                    force_neutralization=need_neutralization,
                    force_cross_dimensional=need_cross_dimensional
                )
                self.generation_stats['template_used'] += 1
                
                # 後處理：如果需要中立化但表達式不包含，則包裝
                if need_neutralization and 'group_neutralize' not in expression:
                    expression = self._wrap_with_neutralization(expression)
                
                # 🔥 跨維度後處理：如果需要混合但不包含，則強制混合
                if need_cross_dimensional and not self._has_cross_dimensional_mix(expression):
                    expression = self._force_cross_dimensional_mix(expression)
                
                if self._validate_expression(expression):
                    # 🚨 實盤平滑化後處理：強制添加平滑機制
                    expression = self.apply_production_smoothing(expression)
                    
                    self.generation_stats['valid_generated'] += 1
                    logger.debug(f"Generated valid expression (with smoothing): {expression[:50]}...")
                    return expression
                else:
                    logger.debug(f"Generated invalid expression on attempt {attempt + 1}")
            
            except Exception as e:
                logger.warning(f"Error generating expression on attempt {attempt + 1}: {e}")
        
        # 如果所有嘗試都失敗，返回符合最小深度要求的基礎表達式
        fallback = self._generate_minimum_complexity_fallback()
        logger.warning(f"All generation attempts failed, using fallback: {fallback}")
        return fallback
    
    def _generate_from_template(self, force_cross_dimensional: bool = False) -> str:
        """
        從模板生成表達式
        
        Args:
            force_cross_dimensional: 是否強制選擇跨維度模板
        """
        if force_cross_dimensional:
            # 回復到純量價模板，移除基本面欄位
            cross_dimensional_templates = [
                "group_neutralize(rank(close / vwap), industry)",
                "group_neutralize(ts_corr(close, volume, {window}), industry)", 
                "group_neutralize(rank(close / open), subindustry)",
                "group_neutralize(ts_rank(high / low, {window}), industry)",
                "group_neutralize(close / ts_delay(close, 1) - 1, subindustry)",
                "group_neutralize(rank(volume / vwap), industry)",
                "group_neutralize(ts_corr(close / ts_delay(close, 1) - 1, volume / ts_delay(volume, 1) - 1, {window}), subindustry)",
                "group_neutralize(rank(vwap / open), industry)",
                "group_neutralize(ts_rank(close / volume, {window}), subindustry)",
            ]
            template = random.choice(cross_dimensional_templates)
        else:
            template = get_random_template()
        
        # 替換模板中的占位符
        while '{field}' in template:
            template = template.replace('{field}', random.choice(DATA_FIELDS), 1)
        
        while '{field1}' in template:
            template = template.replace('{field1}', random.choice(DATA_FIELDS), 1)
        
        while '{field2}' in template:
            template = template.replace('{field2}', random.choice(DATA_FIELDS), 1)
        
        while '{window}' in template:
            template = template.replace('{window}', str(random.choice(TIME_WINDOWS)), 1)
        
        return template
    
    def _generate_from_robust_template(
        self, 
        force_neutralization: bool = False,
        force_cross_dimensional: bool = False
    ) -> str:
        """
        🚨 強健模板驅動生成：內建維度正確且順序合法的骨架模板
        
        模板分類：
        - A類 (日內動能)：時序動能與橫截面標準化結合
        - B類 (量價背離)：相關性與變化率背離
        - C類 (回歸均值)：價格相對均值偏離
        - D類 (波動性)：價格波動與成交量關係
        - E類 (趨勢強度)：時序趨勢與橫截面排名
        
        Args:
            force_neutralization: 是否強制中立化
            force_cross_dimensional: 是否強制量價混合
        """
        # A類模板：日內動能 (時序在內，橫截面在外)
        momentum_templates = [
            "ts_mean(rank(group_zscore({PRICE} / ts_delay({PRICE}, 1) - 1, {GROUP})), {TIME})",
            "group_neutralize(ts_rank({PRICE}, {TIME}), {GROUP})",
            "ts_zscore(rank({UNITLESS}), {TIME})",
            "group_neutralize(rank(ts_delta({PRICE}, {TIME})), {GROUP})",
            "ts_mean(group_zscore({PRICE}, {GROUP}), {TIME})",
        ]
        
        # B類模板：量價背離 (確保維度一致)
        divergence_templates = [
            "group_neutralize(rank(ts_corr({PRICE}, {VOLUME}, {TIME})) - rank(ts_delta({PRICE}, {TIME})), {GROUP})",
            "group_neutralize(ts_corr({PRICE}, {VOLUME}, {TIME}) / ts_std_dev({PRICE}, {TIME}), {GROUP})",
            "rank(ts_corr({PRICE}, {VOLUME}, {TIME})) - rank(ts_corr({PRICE2}, {VOLUME}, {TIME}))",
            "group_neutralize(rank({PRICE} / {VOLUME}) - rank(ts_delay({PRICE} / {VOLUME}, {TIME})), {GROUP})",
        ]
        
        # C類模板：回歸均值 (價格相對位置)
        mean_reversion_templates = [
            "group_neutralize(({PRICE} - ts_mean({PRICE}, {TIME})) / ts_std_dev({PRICE}, {TIME}), {GROUP})",
            "rank({PRICE} / ts_mean({PRICE}, {TIME}) - 1)",
            "group_neutralize(rank({PRICE}) - rank(ts_delay({PRICE}, {TIME})), {GROUP})",
            "ts_zscore({PRICE} / ts_mean({PRICE}, {TIME}), {TIME})",
        ]
        
        # D類模板：波動性 (標準化處理)
        volatility_templates = [
            "group_neutralize(rank(ts_std_dev({PRICE}, {TIME})) / rank({VOLUME}), {GROUP})",
            "rank(ts_std_dev({PRICE}, {TIME})) - rank(ts_std_dev({PRICE2}, {TIME}))",
            "group_neutralize(ts_std_dev({PRICE} / ts_delay({PRICE}, 1) - 1, {TIME}), {GROUP})",
            "ts_rank(ts_std_dev({PRICE}, {TIME}) / ts_mean(abs({PRICE} - ts_delay({PRICE}, 1)), {TIME}), {TIME})",
        ]
        
        # E類模板：趨勢強度
        trend_templates = [
            "group_neutralize(ts_rank({PRICE}, {TIME}) / rank({PRICE}), {GROUP})",
            "rank(ts_corr({PRICE}, ts_rank({PRICE}, {TIME}), {TIME}))",
            "group_neutralize(ts_delta(rank({PRICE}), {TIME}), {GROUP})",
            "ts_mean(rank({PRICE} / ts_delay({PRICE}, {TIME}) - 1), {TIME})",
        ]
        
        # 根據需求選擇模板集合
        if force_cross_dimensional:
            # 量價混合模板
            template_pool = divergence_templates + [
                "group_neutralize(rank({PRICE} / {VOLUME}) - rank(ts_delay({PRICE} / {VOLUME}, {TIME})), {GROUP})",
                "ts_corr({PRICE} / ts_delay({PRICE}, 1) - 1, {VOLUME} / ts_delay({VOLUME}, 1) - 1, {TIME})",
                "group_neutralize(rank({PRICE}) / rank({VOLUME}), {GROUP})",
            ]
        elif force_neutralization:
            # 中立化模板
            template_pool = [t for t in momentum_templates + divergence_templates + mean_reversion_templates 
                           if 'group_neutralize' in t]
        else:
            # 全模板池
            template_pool = (momentum_templates + divergence_templates + 
                           mean_reversion_templates + volatility_templates + trend_templates)
        
        # 隨機選擇模板
        template = random.choice(template_pool)
        
        # 填入變數
        template = self._fill_template_variables(template)
        
        return template
    
    def _fill_template_variables(self, template: str) -> str:
        """
        填入模板變數，確保維度正確性
        
        Args:
            template: 模板字符串
            
        Returns:
            填入變數後的表達式
        """
        # 價格字段 (有量綱)
        price_fields = ["close", "open", "high", "low", "vwap"]
        
        # 成交量字段 (有量綱)  
        volume_fields = ["volume"]
        
        # 無量綱字段 (比率、對數收益等)
        unitless_fields = [
            "close / ts_delay(close, 1) - 1",
            "log(close / ts_delay(close, 1))",
            "volume / ts_delay(volume, 1) - 1", 
            "log(volume / ts_delay(volume, 1))",
            "high / low - 1",
            "close / open - 1",
            "vwap / close - 1",
        ]
        
        # 時間窗口
        time_windows = [5, 10, 15, 20, 30, 60]
        
        # 分組方式
        groups = ["industry", "subindustry"]
        
        # 替換變數
        template = template.replace("{PRICE}", random.choice(price_fields))
        template = template.replace("{PRICE2}", random.choice(price_fields))
        template = template.replace("{VOLUME}", random.choice(volume_fields))
        template = template.replace("{UNITLESS}", random.choice(unitless_fields))
        template = template.replace("{TIME}", str(random.choice(time_windows)))
        template = template.replace("{GROUP}", random.choice(groups))
        
        return template
    
    def _generate_from_ast(self, force_neutralize: bool = False) -> str:
        """
        從抽象語法樹生成表達式
        
        Args:
            force_neutralize: 是否強制生成包含group_neutralize的表達式
        """
        root_node = self._generate_node(current_depth=0, enforce_min_depth=True, force_neutralize=force_neutralize)
        expression = root_node.generate()
        
        # 驗證是否符合最小深度要求
        if self._calculate_ast_depth(root_node) < self.min_depth:
            # 重新生成以確保符合最小深度
            root_node = self._generate_complex_node(force_neutralize=force_neutralize)
            expression = root_node.generate()
        
        return expression
    
    def _wrap_with_neutralization(self, expression: str) -> str:
        """
        包裝表達式以添加group_neutralize
        
        Args:
            expression: 原始表達式
            
        Returns:
            包裝後的中立化表達式
        """
        # 隨機選擇分組方式
        groups = ['industry', 'subindustry']
        group = random.choice(groups)
        
        # 包裝為group_neutralize
        return f"group_neutralize({expression}, {group})"
    
    def _has_cross_dimensional_mix(self, expression: str) -> bool:
        """
        檢測表達式是否包含價格與成交量的混合運算 (改為量價混合)
        
        Args:
            expression: 表達式字符串
            
        Returns:
            是否包含跨維度混合
        """
        # 簡化為量價混合：檢查是否同時包含價格和成交量相關欄位
        price_fields = ['close', 'open', 'high', 'low', 'vwap']
        volume_fields = ['volume']
        
        # 檢查是否同時包含價格欄位和成交量欄位
        has_price = any(field in expression for field in price_fields)
        has_volume = any(field in expression for field in volume_fields)
        
        # 檢查是否存在比例運算（/ 符號）或相關性運算
        has_ratio_or_corr = ('/' in expression or 'ts_corr(' in expression)
        
        return has_price and has_volume and has_ratio_or_corr
    
    def _force_cross_dimensional_mix(self, expression: str) -> str:
        """
        強制將表達式轉換為跨維度混合 (改為量價混合)
        
        Args:
            expression: 原始表達式
            
        Returns:
            跨維度混合表達式
        """
        # 選擇一個價格欄位和成交量欄位
        price_field = random.choice(['close', 'open', 'high', 'low', 'vwap'])
        volume_field = 'volume'
        
        # 創建簡單的比例混合
        ratio_expression = f"{price_field} / {volume_field}"
        
        # 將原表達式與比例混合結合
        mixed_expression = f"rank({ratio_expression}) * rank({expression})"
        
        # 確保包含中立化
        groups = ['industry', 'subindustry']
        group = random.choice(groups)
        
        return f"group_neutralize({mixed_expression}, {group})"
    
    def _generate_node(self, current_depth: int, enforce_min_depth: bool = False, force_neutralize: bool = False) -> ExpressionNode:
        """
        生成 AST 節點
        
        Args:
            current_depth: 當前深度
            enforce_min_depth: 是否強制執行最小深度限制
            
        Returns:
            生成的節點
        """
        # 如果達到最大深度，只能生成葉子節點
        if current_depth >= self.max_depth:
            return self._generate_leaf_node()
        
        # 如果需要強制最小深度且當前深度不足，必須生成運算符節點
        if enforce_min_depth and current_depth < self.min_depth - 1:
            return self._generate_operator_node(current_depth)
        
        # 根據權重選擇節點類型
        choice = self._weighted_choice_with_depth_constraint(current_depth, enforce_min_depth)
        
        if choice == 'data_field':
            return DataFieldNode(random.choice(DATA_FIELDS))
        elif choice == 'constant':
            return ConstantNode(random.choice(CONSTANTS))
        elif choice == 'operator_1d':
            operator = random.choice(OPERATORS_1D)
            # 🚨 算子嵌套順序限制：TS函數不能包含CS函數
            operand = self._generate_ts_safe_operand(current_depth + 1, operator, enforce_min_depth)
            return UnaryOperatorNode(operator, operand)
        elif choice == 'operator_2d':
            operator = random.choice(OPERATORS_2D)
            left, right = self._generate_diverse_binary_operands(current_depth + 1, operator, enforce_min_depth)
            return BinaryOperatorNode(operator, left, right)
        elif choice == 'group_op':
            operator = random.choice(GROUP_OPS)
            operand = self._generate_node(current_depth + 1, enforce_min_depth)
            return UnaryOperatorNode(operator, operand)
        else:
            # 默認返回數據字段
            return DataFieldNode(random.choice(DATA_FIELDS))
    
    def _generate_leaf_node(self) -> ExpressionNode:
        """生成葉子節點（數據字段或常數）"""
        if random.random() < 0.8:
            return DataFieldNode(random.choice(DATA_FIELDS))
        else:
            return ConstantNode(random.choice(CONSTANTS))
    
    def _generate_operator_node(self, current_depth: int) -> ExpressionNode:
        """
        強制生成運算符節點（用於滿足最小深度要求）
        
        Args:
            current_depth: 當前深度
            
        Returns:
            運算符節點
        """
        operator_choices = ['operator_1d', 'operator_2d', 'group_op']
        choice = random.choice(operator_choices)
        
        if choice == 'operator_1d':
            operator = random.choice(OPERATORS_1D)
            operand = self._generate_node(current_depth + 1, enforce_min_depth=True)
            return UnaryOperatorNode(operator, operand)
        elif choice == 'operator_2d':
            operator = random.choice(OPERATORS_2D)
            left, right = self._generate_diverse_binary_operands(current_depth + 1, operator, enforce_min_depth=True)
            return BinaryOperatorNode(operator, left, right)
        else:  # group_op
            operator = random.choice(GROUP_OPS)
            operand = self._generate_node(current_depth + 1, enforce_min_depth=True)
            return UnaryOperatorNode(operator, operand)
    
    def _generate_complex_node(self) -> ExpressionNode:
        """
        生成保證符合最小深度的複雜節點
        
        Returns:
            複雜節點（深度 >= min_depth）
        """
        # 使用單變數運算符作為根節點以確保最小深度 >= 2
        operator = random.choice(OPERATORS_1D)
        operand = DataFieldNode(random.choice(DATA_FIELDS))
        return UnaryOperatorNode(operator, operand)
    
    def _weighted_choice_with_depth_constraint(self, current_depth: int, enforce_min_depth: bool) -> str:
        """
        根據權重和深度限制選擇操作類型
        
        Args:
            current_depth: 當前深度
            enforce_min_depth: 是否強制最小深度
            
        Returns:
            選擇的操作類型
        """
        # 如果需要強制最小深度且當前深度不足，優先選擇運算符
        if enforce_min_depth and current_depth < self.min_depth - 1:
            operator_choices = ['operator_1d', 'operator_2d', 'group_op']
            operator_weights = [0.5, 0.3, 0.2]
            return random.choices(operator_choices, weights=operator_weights, k=1)[0]
        
        # 否則使用正常權重
        return self._weighted_choice()
    
    def _calculate_ast_depth(self, node: ExpressionNode) -> int:
        """
        計算 AST 節點的深度
        
        Args:
            node: AST 節點
            
        Returns:
            節點深度
        """
        return node.depth()
    
    def _generate_minimum_complexity_fallback(self) -> str:
        """
        生成符合最小複雜度要求的備用表達式
        
        Returns:
            符合最小深度的表達式
        """
        # 產生一個簡單但符合最小深度的表達式
        data_field = random.choice(DATA_FIELDS)
        simple_operators = ["rank({})", "ts_rank({}, 5)", "ts_delta({}, 1)", "abs({})"]
        operator = random.choice(simple_operators)
        return operator.format(data_field)
    
    def _generate_diverse_binary_operands(self, depth: int, operator: str, enforce_min_depth: bool = False):
        """
        生成多樣性的二元操作數，避免 trivial cases
        
        Args:
            depth: 當前深度
            operator: 二元運算符
            enforce_min_depth: 是否強制最小深度
            
        Returns:
            (left_operand, right_operand): 多樣化的左右操作數
        """
        # 如果是相關性函數，強制使用不同的數據字段（且不能包含CS函數）
        if 'ts_corr(' in operator or 'ts_covariance(' in operator:
            return self._generate_ts_safe_correlation_operands(depth, enforce_min_depth)
        
        # 🚨 如果是min/max函數，強制使用維度安全的操作數
        if 'min({}, {})' in operator or 'max({}, {})' in operator:
            left = self._generate_dimension_safe_operand(depth, enforce_min_depth)
            right = self._generate_dimension_safe_operand(depth, enforce_min_depth)
            return left, right
        
        # 如果是加減法，強制使用 rank 包裝保證維度對齊
        if ('rank({}) +' in operator or 'rank({}) -' in operator or 
            'ts_zscore({}, 10) -' in operator):
            left = self._generate_rankable_operand(depth, enforce_min_depth)
            right = self._generate_rankable_operand(depth, enforce_min_depth) 
            return left, right
        
        # 一般情況：確保操作數不相同
        left = self._generate_node(depth, enforce_min_depth)
        right = self._generate_node(depth, enforce_min_depth)
        
        # 避免完全相同的操作數
        max_attempts = 3
        attempts = 0
        while (left.generate() == right.generate() and attempts < max_attempts):
            right = self._generate_node(depth, enforce_min_depth)
            attempts += 1
            
        return left, right
    
    def _generate_correlation_operands(self, depth: int, enforce_min_depth: bool = False):
        """
        為相關性函數生成不同的數據字段操作數
        
        Args:
            depth: 當前深度
            enforce_min_depth: 是否強制最小深度
            
        Returns:
            (left, right): 不同數據字段的操作數
        """
        # 基礎數據字段（去除衍生欄位避免過度複雜）
        base_fields = ["close", "open", "high", "low", "volume", "vwap"]
        
        # 選擇兩個不同的字段
        field1 = random.choice(base_fields)
        field2 = random.choice([f for f in base_fields if f != field1])
        
        left = DataFieldNode(field1)
        right = DataFieldNode(field2)
        
        return left, right
    
    def _generate_ts_safe_correlation_operands(self, depth: int, enforce_min_depth: bool = False):
        """
        為時間序列相關性函數生成安全的操作數（不包含CS函數）
        
        Args:
            depth: 當前深度
            enforce_min_depth: 是否強制最小深度
            
        Returns:
            (left, right): 時間序列安全的不同數據字段操作數
        """
        # 只使用基礎數據字段，避免CS函數
        base_fields = ["close", "open", "high", "low", "volume", "vwap"]
        
        # 選擇兩個不同的字段
        field1 = random.choice(base_fields)
        field2 = random.choice([f for f in base_fields if f != field1])
        
        left = DataFieldNode(field1)
        right = DataFieldNode(field2)
        
        return left, right
    
    def _generate_rankable_operand(self, depth: int, enforce_min_depth: bool = False):
        """
        生成適合 rank 操作的操作數
        
        Args:
            depth: 當前深度
            enforce_min_depth: 是否強制最小深度
            
        Returns:
            適合 rank 的操作數節點
        """
        # 避免對常數使用 rank（數學上無意義）
        operand = self._generate_node(depth, enforce_min_depth)
        
        # 如果是常數節點，換成數據字段
        if isinstance(operand, ConstantNode):
            return DataFieldNode(random.choice(DATA_FIELDS))
        
        return operand
    
    def _generate_dimension_safe_operand(self, depth: int, enforce_min_depth: bool = False):
        """
        生成維度安全的操作數（適用於min/max）
        
        Args:
            depth: 當前深度
            enforce_min_depth: 是否強制最小深度
            
        Returns:
            維度安全的操作數節點
        """
        # 優先選擇維度安全的操作
        safe_choices = [
            'rank_wrapped',    # rank包裝
            'zscore_wrapped',  # zscore包裝  
            'ratio_form',      # 比率形式
            'constant'         # 常數
        ]
        
        choice = random.choice(safe_choices)
        
        if choice == 'rank_wrapped':
            # 生成rank包裝的表達式
            inner_operand = self._generate_node(depth, enforce_min_depth)
            return UnaryOperatorNode("rank({})", inner_operand)
        
        elif choice == 'zscore_wrapped':
            # 生成zscore包裝的表達式  
            inner_operand = self._generate_node(depth, enforce_min_depth)
            return UnaryOperatorNode("zscore({})", inner_operand)
        
        elif choice == 'ratio_form':
            # 生成變動率形式
            field = random.choice(DATA_FIELDS[:6])  # 使用基礎price-volume欄位
            ratio_expr = f"{field} / ts_delay({field}, 1) - 1"
            return DataFieldNode(ratio_expr)
        
        else:  # constant
            return ConstantNode(random.choice(CONSTANTS))
    
    def _generate_ts_safe_operand(self, depth: int, operator: str, enforce_min_depth: bool = False):
        """
        生成時間序列函數安全的操作數（不包含橫截面函數）
        
        Args:
            depth: 當前深度
            operator: 運算符模板
            enforce_min_depth: 是否強制最小深度
            
        Returns:
            時間序列安全的操作數節點
        """
        # 檢查是否為時間序列函數
        ts_functions = [
            'ts_delay', 'ts_delta', 'ts_mean', 'ts_std_dev', 'ts_sum',
            'ts_rank', 'ts_zscore', 'ts_corr', 'ts_covariance'
        ]
        
        is_ts_function = any(ts_func in operator for ts_func in ts_functions)
        
        if is_ts_function:
            # 對於TS函數，只能使用原始數據字段、常數，或其他TS函數
            safe_choices = ['data_field', 'constant', 'ts_function']
            choice = random.choice(safe_choices)
            
            if choice == 'data_field':
                return DataFieldNode(random.choice(DATA_FIELDS))
            elif choice == 'constant':
                return ConstantNode(random.choice(CONSTANTS))
            elif choice == 'ts_function':
                # 嵌套另一個TS函數（深度控制）
                if depth < self.max_depth - 1:
                    ts_ops = [op for op in OPERATORS_1D if any(ts_func in op for ts_func in ts_functions)]
                    if ts_ops:
                        nested_operator = random.choice(ts_ops)
                        nested_operand = self._generate_ts_safe_operand(depth + 1, nested_operator, enforce_min_depth)
                        return UnaryOperatorNode(nested_operator, nested_operand)
                # 如果深度不夠，回到數據字段
                return DataFieldNode(random.choice(DATA_FIELDS))
        else:
            # 非TS函數，正常生成
            return self._generate_node(depth, enforce_min_depth)
    
    def _weighted_choice(self) -> str:
        """根據權重選擇操作類型"""
        choices = list(OPERATOR_WEIGHTS.keys())
        weights = list(OPERATOR_WEIGHTS.values())
        
        return random.choices(choices, weights=weights, k=1)[0]
    
    def _validate_expression(self, expression: str) -> bool:
        """
        驗證表達式是否有效
        
        Args:
            expression: 表達式字符串
            
        Returns:
            是否有效
        """
        # 檢查基本複雜度限制
        if not validate_expression_complexity(expression):
            return False
        
        # 檢查是否包含基礎數據字段
        if not any(field in expression for field in DATA_FIELDS):
            return False
        
        # 檢查是否有無效字符
        invalid_chars = ['@', '#', '$', '%', '^', '&', '`', '~']
        if any(char in expression for char in invalid_chars):
            return False
        
        # 檢查是否包含非法自定義變數名
        if not self._validate_no_custom_variables(expression):
            return False
        
        # 檢查是否符合最小深度要求（禁止單純的葉子節點）
        if not self._validate_minimum_depth(expression):
            return False
        
        # 檢查是否包含 trivial cases
        if not self._validate_logical_soundness(expression):
            return False
        
        # 🔥 特殊算子約束：檢查log/sqrt/power等數學函數的輸入
        if not self._validate_math_functions(expression):
            return False
        
        # 🚨 檢查min/max維度對齊
        if not self._validate_min_max_dimension_alignment(expression):
            return False
        
        # 🚨 檢查算子嵌套順序限制（TS在內，CS在外）
        if not self._validate_operation_ordering(expression):
            return False
        
        # 🚨 實盤降溫機制A：結構限制（防換手率過高）
        if not self._validate_production_structure_limits(expression):
            return False
        
        # 🚨 實盤防爆機制B：強制平滑（防權重集中）
        if not self._validate_production_safety_wrapping(expression):
            return False
        
        # 🚨 代碼膨脹防護A：禁止冗餘嵌套操作
        if not self._validate_no_redundant_nesting(expression):
            return False
        
        # 🚨 代碼膨脹防護B：禁止對常數的無意義操作
        if not self._validate_no_constant_operations(expression):
            return False
        
        return True
    
    def _validate_minimum_depth(self, expression: str) -> bool:
        """
        驗證表達式是否符合最小深度要求
        
        Args:
            expression: 表達式字符串
            
        Returns:
            是否符合最小深度
        """
        stripped_expr = expression.strip()
        
        # 定義真正的簡單數據字段（深度=1）
        simple_data_fields = ["close", "open", "high", "low", "volume", "vwap"]
        
        # 檢查是否為單純的簡單數據字段或常數
        if stripped_expr in simple_data_fields or stripped_expr in CONSTANTS:
            return False
        
        # DATA_FIELDS 中已包含運算符的字段（如 returns(...), log(...)) 應被視為符合深度要求
        # 檢查是否包含任何運算符
        has_operator = (
            '(' in expression or  # 函數呼叫
            '+' in expression or  # 二元運算
            '-' in expression or
            '*' in expression or
            '/' in expression or
            any(op_name in expression for op_name in [
                'rank', 'ts_rank', 'ts_mean', 'ts_std_dev', 'ts_sum', 
                'ts_delta', 'ts_delay', 'ts_zscore', 'ts_corr', 
                'abs', 'log', 'sign', 'reverse', 'power', 'max', 'min', 
                'group_neutralize', 'group_rank', 'group_zscore'
            ])
        )
        
        return has_operator
    
    def _validate_logical_soundness(self, expression: str) -> bool:
        """
        驗證表達式的邏輯合理性，過濾 trivial cases
        
        Args:
            expression: 表達式字符串
            
        Returns:
            表達式是否邏輯合理
        """
        # 檢查自相關（trivial correlation）
        if self._has_self_correlation(expression):
            return False
        
        # 檢查對常數的無意義操作
        if self._has_meaningless_constant_operations(expression):
            return False
        
        # 檢查維度不兼容的加減法
        if self._has_dimension_mismatch(expression):
            return False
            
        return True
    
    def _has_self_correlation(self, expression: str) -> bool:
        """檢查是否包含自相關"""
        import re
        
        # 尋找 ts_corr 模式
        corr_pattern = r'ts_corr\(([^,]+),\s*([^,]+),\s*\d+\)'
        matches = re.findall(corr_pattern, expression)
        
        for left, right in matches:
            # 去除空格比較
            left_clean = left.strip()
            right_clean = right.strip()
            if left_clean == right_clean:
                return True
        
        return False
    
    def _has_meaningless_constant_operations(self, expression: str) -> bool:
        """檢查對常數的無意義操作"""
        # 對常數使用 rank, zscore, ts_rank 等是數學上無意義的
        meaningless_patterns = [
            r'rank\(\s*[\d.-]+\s*\)',           # rank(常數)
            r'ts_rank\(\s*[\d.-]+\s*,',         # ts_rank(常數, ...)
            r'ts_zscore\(\s*[\d.-]+\s*,',       # ts_zscore(常數, ...)
            r'group_rank\(\s*[\d.-]+\s*,',      # group_rank(常數, ...)
            r'group_zscore\(\s*[\d.-]+\s*,',    # group_zscore(常數, ...)
        ]
        
        import re
        for pattern in meaningless_patterns:
            if re.search(pattern, expression):
                return True
        
        return False
    
    def _has_dimension_mismatch(self, expression: str) -> bool:
        """檢查是否有維度不匹配的加減法"""
        # 尋找沒有 rank 包裝的加減法
        import re
        
        # 危險模式：非 rank 包裝的加減法
        dimension_unsafe_patterns = [
            r'close\s*[\+\-]\s*volume',              # 價格 + 成交量
            r'volume\s*[\+\-]\s*close',              # 成交量 + 價格
            r'close\s*[\+\-]\s*log\(',               # 價格 + log
            r'log\([^)]+\)\s*[\+\-]\s*close',        # log + 價格
            r'vwap\s*[\+\-]\s*volume',               # vwap + 成交量
        ]
        
        for pattern in dimension_unsafe_patterns:
            if re.search(pattern, expression):
                # 檢查是否已經被 rank 包裝
                if not ('rank(' in expression):
                    return True
        
        return False
    
    def _validate_no_custom_variables(self, expression: str) -> bool:
        """
        驗證表達式中不包含非法的自定義變數名
        
        Args:
            expression: 表達式字符串
            
        Returns:
            是否不包含自定義變數
        """
        import re
        
        # 允許的官方基本欄位
        allowed_base_fields = {
            "close", "open", "high", "low", "volume", "vwap",
            "subindustry", "industry", "sector"
        }
        
        # 允許的官方算子前綴
        allowed_operators = {
            "rank", "ts_rank", "ts_mean", "ts_std_dev", "ts_sum", 
            "ts_delta", "ts_delay", "ts_zscore", "ts_corr", 
            "abs", "log", "sign", "reverse", "power", "max", "min", 
            "group_neutralize", "group_rank", "group_zscore", "group_mean"
        }
        
        # 禁止的自定義變數模式
        forbidden_patterns = [
            r'\w*_return\w*',          # 任何含有 _return 的變數名
            r'\w*return\w*',           # 任何含有 return 的變數名（不含官方算子）
            r'high_\w+',               # high_ 開頭的自定義變數
            r'close_\w+',              # close_ 開頭的自定義變數
            r'price_\w+',              # price_ 開頭的自定義變數
            r'\w+_diff',               # _diff 結尾的自定義變數
            r'\w+_change',             # _change 結尾的自定義變數
            r'custom_\w+',             # custom_ 開頭的自定義變數
        ]
        
        # 檢查是否包含禁止的模式
        for pattern in forbidden_patterns:
            matches = re.findall(pattern, expression)
            for match in matches:
                # 檢查是否為合法的算術表達式
                if not self._is_valid_arithmetic_expression(match, allowed_base_fields, allowed_operators):
                    logger.debug(f"Found forbidden custom variable pattern: {match}")
                    return False
        
        # 額外檢查：尋找可能的未定義變數
        # 提取表達式中的所有識別符
        identifiers = re.findall(r'\b[a-zA-Z_]\w*\b', expression)
        
        for identifier in identifiers:
            # 跳過數字、算子和基本欄位
            if (identifier in allowed_base_fields or 
                identifier in allowed_operators or
                identifier.isdigit()):
                continue
                
            # 如果不在允許的範圍內，標記為無效
            logger.debug(f"Found potentially invalid identifier: {identifier}")
            return False
        
        return True
    
    def _is_valid_arithmetic_expression(self, token: str, allowed_fields: set, allowed_operators: set) -> bool:
        """
        檢查 token 是否為有效的算術表達式元素
        
        Args:
            token: 要檢查的 token
            allowed_fields: 允許的欄位集合
            allowed_operators: 允許的算子集合
            
        Returns:
            是否為有效的算術表達式元素
        """
        # 基本欄位
        if token in allowed_fields:
            return True
            
        # 算子
        if token in allowed_operators:
            return True
            
        # 數字常數
        try:
            float(token)
            return True
        except ValueError:
            pass
            
        # 算術符號
        if token in {'+', '-', '*', '/', '(', ')', ',', ' '}:
            return True
            
        return False
    
    def _validate_math_functions(self, expression: str) -> bool:
        """
        驗證數學函數的輸入是否符合無單位要求
        
        Args:
            expression: 表達式字符串
            
        Returns:
            是否符合數學函數約束
        """
        import re
        
        # 檢查log函數的使用
        log_patterns = re.findall(r'log\([^)]+\)', expression)
        for log_expr in log_patterns:
            inner = log_expr[4:-1]  # 取出log()內的內容
            
            # 檢查是否為合法的無單位輸入
            if not self._is_unitless_input(inner):
                logger.debug(f"Invalid log input: {log_expr} - input must be unitless")
                return False
        
        # 檢查sqrt函數的使用  
        sqrt_patterns = re.findall(r'sqrt\([^)]+\)', expression)
        for sqrt_expr in sqrt_patterns:
            inner = sqrt_expr[5:-1]  # 取出sqrt()內的內容
            
            # sqrt應該用於非負的無單位數據
            if not self._is_safe_sqrt_input(inner):
                logger.debug(f"Invalid sqrt input: {sqrt_expr} - input should be non-negative unitless data")
                return False
        
        # 檢查power和signed_power的使用
        power_patterns = re.findall(r'(?:signed_)?power\([^,)]+,\s*[^)]+\)', expression)
        for power_expr in power_patterns:
            # power函數的底數應該是無單位的
            parts = power_expr.split('(')[1].rstrip(')').split(',')
            if len(parts) >= 2:
                base = parts[0].strip()
                if not self._is_unitless_input(base):
                    logger.debug(f"Invalid power base: {power_expr} - base should be unitless")
                    return False
        
        return True
    
    def _is_unitless_input(self, expr: str) -> bool:
        """
        檢查輸入是否為無單位數據
        
        Args:
            expr: 輸入表達式
            
        Returns:
            是否為無單位數據
        """
        expr = expr.strip()
        
        # 1. 比率形式：x / ts_delay(x, n) 或 x / y
        if '/' in expr and ('ts_delay(' in expr or any(field in expr for field in ['close', 'open', 'high', 'low', 'volume', 'vwap'])):
            return True
        
        # 2. 已經經過rank處理的數據
        if expr.startswith('rank(') or 'rank(' in expr:
            return True
        
        # 3. 已經經過zscore處理的數據
        if expr.startswith('zscore(') or 'zscore(' in expr:
            return True
        
        # 4. 時間序列標準化函數
        unitless_functions = ['ts_rank', 'ts_zscore']
        if any(func in expr for func in unitless_functions):
            return True
        
        # 5. 常數
        try:
            float(expr)
            return True
        except ValueError:
            pass
        
        # 6. 已經是比率的衍生欄位 (從DATA_FIELDS中來的比率表達式)
        ratio_patterns = [
            'close / ts_delay(close, 1) - 1',
            'volume / ts_delay(volume, 1) - 1', 
            'vwap / ts_delay(vwap, 1) - 1',
            '/ close', '/ open', '/ vwap'  # 量價比率
        ]
        if any(pattern in expr for pattern in ratio_patterns):
            return True
        
        return False
    
    def _is_safe_sqrt_input(self, expr: str) -> bool:
        """
        檢查sqrt輸入是否安全（非負且無單位）
        
        Args:
            expr: 輸入表達式
            
        Returns:
            是否為安全的sqrt輸入
        """
        # 首先檢查是否為無單位
        if not self._is_unitless_input(expr):
            return False
        
        # 確保非負：使用abs包裝或已知非負函數
        if expr.startswith('abs(') or 'abs(' in expr:
            return True
            
        # rank和其他標準化函數通常產生非負或可控範圍的值
        safe_functions = ['rank(', 'ts_rank(', 'power(', 'ts_std_dev(']
        if any(func in expr for func in safe_functions):
            return True
        
        # 常數檢查
        try:
            value = float(expr)
            return value >= 0
        except ValueError:
            pass
        
        return True  # 對於複雜表達式，假設安全（可能需要運行時檢查）
    
    def _validate_min_max_dimension_alignment(self, expression: str) -> bool:
        """
        🚨 檢查min/max算子的維度對齊
        
        Args:
            expression: 表達式字符串
            
        Returns:
            是否符合維度對齊要求
        """
        import re
        
        # 找出所有min/max函數調用
        min_max_patterns = [
            r'min\([^)]+\)',
            r'max\([^)]+\)'
        ]
        
        for pattern in min_max_patterns:
            matches = re.findall(pattern, expression)
            for match in matches:
                # 提取函數名和參數
                func_name = match.split('(')[0]
                params_str = match[len(func_name)+1:-1]  # 去掉函數名和括號
                
                # 分割參數（簡單處理，假設沒有嵌套括號）
                params = [p.strip() for p in params_str.split(',')]
                
                if len(params) >= 2:  # min/max至少需要兩個參數
                    # 檢查每對參數是否維度對齊
                    for i, param in enumerate(params):
                        if not self._is_dimensionally_safe_for_minmax(param):
                            logger.debug(f"min/max維度錯誤：參數 '{param}' 在 {match} 中未歸一化")
                            return False
        
        return True
    
    def _is_dimensionally_safe_for_minmax(self, param: str) -> bool:
        """
        檢查參數是否適用於min/max（維度安全）
        
        Args:
            param: 參數表達式
            
        Returns:
            是否維度安全
        """
        param = param.strip()
        
        # 1. 常數是維度安全的
        try:
            float(param)
            return True
        except ValueError:
            pass
        
        # 2. 已經rank/zscore包裝的是安全的
        if param.startswith('rank(') or param.startswith('zscore('):
            return True
        
        # 3. 時間序列標準化函數是安全的
        unitless_functions = ['ts_rank(', 'ts_zscore(']
        if any(param.startswith(func) for func in unitless_functions):
            return True
        
        # 4. 變動率形式是安全的
        if '/ ts_delay(' in param and ') - 1' in param:
            return True
        
        # 5. 比率形式是安全的
        if '/' in param and any(field in param for field in ['close', 'open', 'high', 'low', 'volume', 'vwap']):
            return True
        
        # 6. group標準化函數是安全的
        group_functions = ['group_rank(', 'group_zscore(', 'group_neutralize(']
        if any(param.startswith(func) for func in group_functions):
            return True
        
        # 7. 原始欄位（如close, volume等）不安全
        raw_fields = ['close', 'open', 'high', 'low', 'volume', 'vwap']
        if param in raw_fields:
            return False
        
        # 8. 對於其他複雜表達式，假設安全（可能包含內嵌的歸一化）
        return True
    
    def _validate_operation_ordering(self, expression: str) -> bool:
        """
        🚨 檢查算子嵌套順序限制（TS在內，CS在外）
        
        Args:
            expression: 表達式字符串
            
        Returns:
            是否符合算子嵌套順序要求
        """
        import re
        
        # 定義時間序列函數（TS）和橫截面函數（CS）
        ts_functions = [
            'ts_delay', 'ts_delta', 'ts_mean', 'ts_std_dev', 'ts_sum',
            'ts_rank', 'ts_zscore', 'ts_corr', 'ts_covariance', 'ts_product',
            'ts_quantile', 'ts_regression'
        ]
        
        cs_functions = [
            'rank', 'zscore', 'group_neutralize', 'group_rank', 
            'group_zscore', 'group_mean', 'group_scale'
        ]
        
        # 檢查是否有TS函數包含CS函數作為參數
        for ts_func in ts_functions:
            # 找出所有該TS函數的調用
            pattern = f'{ts_func}\\([^)]+\\)'
            ts_matches = re.findall(pattern, expression)
            
            for ts_match in ts_matches:
                # 提取TS函數內部的參數
                inner_content = ts_match[len(ts_func)+1:-1]  # 去掉函數名和括號
                
                # 檢查內部是否包含CS函數
                for cs_func in cs_functions:
                    if f'{cs_func}(' in inner_content:
                        logger.debug(f"算子順序錯誤：{ts_func} 包含橫截面函數 {cs_func} 在 {ts_match}")
                        return False
        
        return True
    
    def _validate_production_structure_limits(self, expression: str) -> bool:
        """
        🚨 實盤降溫機制A：結構限制（防換手率過高）
        
        Args:
            expression: 表達式字符串
            
        Returns:
            是否符合實盤結構限制
        """
        # 1. 禁止對基本面數據使用時間滾動算子
        fundamental_fields = ['equity', 'sales', 'net_income', 'cash_flow']  # 低頻基本面數據
        time_rolling_ops = ['ts_delay', 'ts_delta', 'ts_sum', 'ts_mean', 'ts_std_dev']
        
        for fund_field in fundamental_fields:
            if fund_field in expression:
                for time_op in time_rolling_ops:
                    # 檢查是否有基本面數據被時間算子包裹
                    if f'{time_op}({fund_field}' in expression or f'{time_op}(' in expression:
                        # 進一步檢查是否真的是基本面數據在時間算子內
                        if self._has_fundamental_in_time_operator(expression, time_op):
                            logger.debug(f"實盤違規：基本面數據 {fund_field} 使用時間滾動算子 {time_op}")
                            return False
        
        # 2. 限制 ts_rank 與 ts_zscore 嵌套深度不超過 1 層
        if not self._validate_ts_nesting_depth(expression):
            logger.debug("實盤違規：ts_rank/ts_zscore 嵌套深度超過1層")
            return False
            
        return True
    
    def _validate_production_safety_wrapping(self, expression: str) -> bool:
        """
        🚨 實盤防爆機制B：強制平滑（防權重集中）
        
        Args:
            expression: 表達式字符串
            
        Returns:
            是否符合實盤安全包裝要求
        """
        # 1. 檢查所有除法運算是否被 rank 或 winsorize 包裝
        if not self._validate_division_wrapping(expression):
            logger.debug("實盤違規：除法運算未被rank/winsorize包裝")
            return False
        
        # 2. 鼓勵最外層平滑機制（60%機率要求）
        if random.random() < 0.6:
            if not self._has_outer_smoothing(expression):
                # 自動包裝平滑
                return True  # 允許生成器後處理添加
        
        return True
    
    def _has_fundamental_in_time_operator(self, expression: str, time_op: str) -> bool:
        """檢查時間算子內是否包含基本面數據"""
        import re
        
        # 找出所有時間算子的調用
        pattern = f'{time_op}\\([^)]+\\)'
        matches = re.findall(pattern, expression)
        
        fundamental_fields = ['equity', 'sales', 'net_income', 'cash_flow']
        
        for match in matches:
            # 檢查該時間算子調用內是否包含基本面字段
            for fund_field in fundamental_fields:
                if fund_field in match:
                    return True
        
        return False
    
    def _validate_ts_nesting_depth(self, expression: str) -> bool:
        """驗證 ts_rank/ts_zscore 嵌套深度不超過1層"""
        import re
        
        # 找出所有 ts_rank 和 ts_zscore 調用
        ts_ops = ['ts_rank', 'ts_zscore']
        
        for ts_op in ts_ops:
            # 使用正則表達式找到該操作的所有匹配
            pattern = f'{ts_op}\\([^)]+\\)'
            matches = re.findall(pattern, expression)
            
            for match in matches:
                # 檢查該匹配內部是否還包含其他 ts_rank 或 ts_zscore
                inner_content = match[len(ts_op)+1:-1]  # 去掉函數名和括號
                for other_ts_op in ts_ops:
                    if other_ts_op in inner_content:
                        return False  # 發現嵌套，返回False
        
        return True
    
    def _validate_division_wrapping(self, expression: str) -> bool:
        """驗證除法運算是否被安全包裝"""
        import re
        
        # 找出所有除法運算
        division_patterns = [
            r'[\w\(\)]+\s*/\s*[\w\(\)]+',  # 基本除法模式
            r'[\w\s\(\)]+/[\w\s\(\)]+',   # 更複雜的除法模式
        ]
        
        for pattern in division_patterns:
            divisions = re.findall(pattern, expression)
            for division in divisions:
                # 檢查該除法是否被 rank、winsorize 或 group_* 包裹
                if not (self._is_wrapped_safely(expression, division)):
                    return False
        
        return True
    
    def _is_wrapped_safely(self, expression: str, division_expr: str) -> bool:
        """檢查除法表達式是否被安全包裝"""
        # 找到除法表達式在整個表達式中的位置
        start_pos = expression.find(division_expr)
        if start_pos == -1:
            return True  # 找不到，認為安全
        
        # 檢查前面是否有安全包裝函數
        prefix = expression[:start_pos]
        safe_wrappers = ['rank(', 'winsorize(', 'group_rank(', 'group_zscore(', 'group_neutralize(']
        
        for wrapper in safe_wrappers:
            if wrapper in prefix:
                return True
        
        return False
    
    def _has_outer_smoothing(self, expression: str) -> bool:
        """檢查是否有外層平滑機制"""
        smoothing_ops = ['ts_mean(', 'group_neutralize(', 'winsorize(']
        
        # 檢查表達式是否以平滑算子開頭
        for smooth_op in smoothing_ops:
            if expression.strip().startswith(smooth_op):
                return True
        
        return False
    
    def _validate_no_redundant_nesting(self, expression: str) -> bool:
        """
        🚨 代碼膨脹防護：檢查並防止冗餘嵌套操作
        
        禁止模式：
        - rank(rank(x))：連續相同橫截面排名
        - group_rank(group_rank(x, g), g)：重複群組排名
        - zscore(zscore(x))：重複標準化
        - ts_rank(ts_rank(x, n), m)：重複時序排名
        - neutralize(neutralize(x, g), g)：重複中性化
        
        Args:
            expression: Alpha 表達式
            
        Returns:
            是否無冗餘嵌套
        """
        redundant_patterns = [
            # 橫截面操作冗餘
            r'rank\(\s*rank\(',
            r'group_rank\(\s*group_rank\(',
            r'zscore\(\s*zscore\(',
            r'group_zscore\(\s*group_zscore\(',
            r'group_neutralize\(\s*group_neutralize\(',
            
            # 時序操作冗餘  
            r'ts_rank\(\s*ts_rank\(',
            r'ts_zscore\(\s*ts_zscore\(',
            r'ts_mean\(\s*ts_mean\(',
            r'ts_std_dev\(\s*ts_std_dev\(',
            
            # 數學函數冗餘
            r'abs\(\s*abs\(',
            r'log\(\s*log\(',
            r'sqrt\(\s*sqrt\(',
            r'power\(\s*power\(',
            
            # 邏輯操作冗餘
            r'max\(\s*max\(',
            r'min\(\s*min\(',
            
            # 特殊三重嵌套檢測（更嚴格）
            r'rank\(\s*[^)]*rank\(\s*[^)]*rank\(',
            r'group_\w+\(\s*[^)]*group_\w+\(\s*[^)]*group_\w+\('
        ]
        
        for pattern in redundant_patterns:
            if re.search(pattern, expression, re.IGNORECASE):
                logger.warning(f"🚨 Redundant nesting detected: {pattern} in {expression[:100]}...")
                return False
        
        return True
    
    def _validate_no_constant_operations(self, expression: str) -> bool:
        """
        🚨 代碼膨脹防護：檢查並防止對常數的無意義操作
        
        禁止模式：
        - rank(0.001)：對常數排名
        - group_rank(5, industry)：對常數進行群組操作
        - ts_mean(1, 20)：對常數進行時序操作
        - zscore(0.5)：對常數標準化
        - group_neutralize(3.14, sector)：中性化常數
        
        Args:
            expression: Alpha 表達式
            
        Returns:
            是否無常數操作
        """
        # 定義需要檢測的操作模式
        constant_operation_patterns = [
            # 橫截面操作應用於常數
            r'rank\(\s*[+-]?\d*\.?\d+\s*\)',
            r'zscore\(\s*[+-]?\d*\.?\d+\s*\)',
            r'group_rank\(\s*[+-]?\d*\.?\d+\s*,',
            r'group_zscore\(\s*[+-]?\d*\.?\d+\s*,',
            r'group_neutralize\(\s*[+-]?\d*\.?\d+\s*,',
            r'group_mean\(\s*[+-]?\d*\.?\d+\s*,',
            
            # 時序操作應用於常數
            r'ts_rank\(\s*[+-]?\d*\.?\d+\s*,',
            r'ts_mean\(\s*[+-]?\d*\.?\d+\s*,',
            r'ts_std_dev\(\s*[+-]?\d*\.?\d+\s*,',
            r'ts_zscore\(\s*[+-]?\d*\.?\d+\s*,',
            r'ts_corr\(\s*[+-]?\d*\.?\d+\s*,',
            r'ts_delta\(\s*[+-]?\d*\.?\d+\s*,',
            
            # 數學函數應用於零或負數（不安全）
            r'log\(\s*0\s*\)',
            r'log\(\s*-\d+\.?\d*\s*\)',
            r'sqrt\(\s*-\d+\.?\d*\s*\)',
            
            # min/max 用於同樣的常數
            r'max\(\s*([+-]?\d*\.?\d+)\s*,\s*\1\s*\)',
            r'min\(\s*([+-]?\d*\.?\d+)\s*,\s*\1\s*\)'
        ]
        
        for pattern in constant_operation_patterns:
            if re.search(pattern, expression, re.IGNORECASE):
                logger.warning(f"🚨 Constant operation detected: {pattern} in {expression[:100]}...")
                return False
        
        # 檢查整個表達式是否為純常數
        simplified_expr = re.sub(r'[+\-*/().\s]', '', expression)
        if simplified_expr.replace('.', '').isdigit():
            logger.warning(f"🚨 Pure constant expression detected: {expression}")
            return False
        
        return True
    
    def _calculate_expression_complexity_penalty(self, expression: str) -> float:
        """
        🚨 代碼膨脹防護：計算表達式複雜度懲罰
        
        懲罰機制：
        - AST 深度 > 5：每層額外深度 -0.1 fitness
        - 函數調用數 > 8：每個額外調用 -0.05 fitness  
        - 表達式長度 > 200：每100字符 -0.02 fitness
        - 嵌套括號深度 > 6：每層額外深度 -0.08 fitness
        
        Args:
            expression: Alpha 表達式
            
        Returns:
            複雜度懲罰值（負數，用於減少fitness）
        """
        penalty = 0.0
        
        # 1. AST 深度懲罰
        depth = self._calculate_ast_depth_from_string(expression)
        if depth > 5:
            penalty -= (depth - 5) * 0.1
            logger.debug(f"AST depth penalty: -{(depth - 5) * 0.1:.3f} (depth: {depth})")
        
        # 2. 函數調用數懲罰
        function_count = len(re.findall(r'\w+\(', expression))
        if function_count > 8:
            penalty -= (function_count - 8) * 0.05
            logger.debug(f"Function count penalty: -{(function_count - 8) * 0.05:.3f} (count: {function_count})")
        
        # 3. 表達式長度懲罰
        if len(expression) > 200:
            penalty -= ((len(expression) - 200) // 100) * 0.02
            logger.debug(f"Length penalty: -{((len(expression) - 200) // 100) * 0.02:.3f} (length: {len(expression)})")
        
        # 4. 括號嵌套深度懲罰
        max_paren_depth = self._calculate_parentheses_depth(expression)
        if max_paren_depth > 6:
            penalty -= (max_paren_depth - 6) * 0.08
            logger.debug(f"Parentheses depth penalty: -{(max_paren_depth - 6) * 0.08:.3f} (depth: {max_paren_depth})")
        
        if penalty < 0:
            logger.info(f"🚨 Complexity penalty applied: {penalty:.3f} for expression: {expression[:80]}...")
        
        return penalty
    
    def _calculate_ast_depth_from_string(self, expression: str) -> int:
        """從字符串計算 AST 深度（基於函數嵌套）"""
        max_depth = 0
        current_depth = 0
        
        i = 0
        while i < len(expression):
            if expression[i] == '(':
                current_depth += 1
                max_depth = max(max_depth, current_depth)
            elif expression[i] == ')':
                current_depth -= 1
            i += 1
        
        return max_depth
    
    def _calculate_parentheses_depth(self, expression: str) -> int:
        """計算表達式中括號的最大嵌套深度"""
        max_depth = 0
        current_depth = 0
        
        for char in expression:
            if char == '(':
                current_depth += 1
                max_depth = max(max_depth, current_depth)
            elif char == ')':
                current_depth -= 1
        
        return max_depth
    
    def apply_production_smoothing(self, expression: str) -> str:
        """
        🚨 實盤平滑化後處理：強制添加平滑機制
        
        Args:
            expression: 原始表達式
            
        Returns:
            平滑化後的表達式
        """
        # 如果已經有外層平滑，直接返回
        if self._has_outer_smoothing(expression):
            return expression
        
        # 隨機選擇平滑方式
        smoothing_choice = random.choice([
            'ts_mean',      # 時間平滑（降換手率）
            'winsorize',    # 極值處理（防權重集中）
            'group_neutralize'  # 產業中立（風險控制）
        ])
        
        if smoothing_choice == 'ts_mean':
            # 添加5日平滑
            return f"ts_mean({expression}, 5)"
        elif smoothing_choice == 'winsorize':
            # 添加極值處理
            return f"winsorize({expression})"
        else:
            # 添加產業中立化
            industry = random.choice(['industry', 'subindustry'])
            return f"group_neutralize({expression}, {industry})"
    
    def mutate(self, expression: str) -> str:
        """
        對表達式進行突變
        
        Args:
            expression: 原始表達式
            
        Returns:
            突變後的表達式
        """
        if not expression:
            return self.generate()
        
        mutation_type = self._choose_mutation_type()
        
        try:
            mutated_expression = None
            if mutation_type == 'field':
                mutated_expression = self._mutate_field(expression)
            elif mutation_type == 'parameter':
                mutated_expression = self._mutate_parameter(expression)
            elif mutation_type == 'operator':
                mutated_expression = self._mutate_operator(expression)
            elif mutation_type == 'structure':
                mutated_expression = self._mutate_structure(expression)
            else:
                mutated_expression = expression
            
            # 驗證突變結果是否仍然有效
            if mutated_expression and self._validate_expression(mutated_expression):
                return mutated_expression
            else:
                logger.debug(f"Mutated expression failed validation: {mutated_expression}")
                return expression
                
        except Exception as e:
            logger.warning(f"Mutation failed: {e}, returning original expression")
            return expression
    
    def _choose_mutation_type(self) -> str:
        """選擇突變類型"""
        mutation_types = ['field', 'parameter', 'operator', 'structure']
        weights = [
            MUTATION_PARAMS['field_mutation_rate'],
            MUTATION_PARAMS['parameter_mutation_rate'],
            MUTATION_PARAMS['operator_mutation_rate'],
            MUTATION_PARAMS['structure_mutation_rate']
        ]
        
        return random.choices(mutation_types, weights=weights, k=1)[0]
    
    def _mutate_field(self, expression: str) -> str:
        """突變數據字段"""
        fields = extract_fields_from_expression(expression)
        if not fields:
            return expression
        
        old_field = random.choice(fields)
        new_field = random.choice(DATA_FIELDS)
        
        # 確保新舊字段不同
        while new_field == old_field and len(DATA_FIELDS) > 1:
            new_field = random.choice(DATA_FIELDS)
        
        return expression.replace(old_field, new_field, 1)
    
    def _mutate_parameter(self, expression: str) -> str:
        """突變數值參數"""
        parameters = extract_parameters_from_expression(expression)
        if not parameters:
            return expression
        
        old_param = random.choice(parameters)
        
        # 嘗試智能替換（時間窗口參數）
        try:
            old_value = int(old_param)
            if old_value in TIME_WINDOWS:
                new_value = random.choice(TIME_WINDOWS)
                while new_value == old_value and len(TIME_WINDOWS) > 1:
                    new_value = random.choice(TIME_WINDOWS)
                return expression.replace(old_param, str(new_value), 1)
        except ValueError:
            pass
        
        # 隨機替換
        new_param = random.choice(CONSTANTS)
        return expression.replace(old_param, new_param, 1)
    
    def _mutate_operator(self, expression: str) -> str:
        """突變運算符"""
        # 簡單的運算符替換邏輯
        all_operators = OPERATORS_1D + OPERATORS_2D + GROUP_OPS
        
        for old_op_template in all_operators:
            # 提取運算符名稱（不含參數）
            old_op_name = old_op_template.split('(')[0]
            if old_op_name in expression:
                # 找到兼容的替換運算符
                compatible_ops = [op for op in all_operators 
                                if op.count('{}') == old_op_template.count('{}')]
                if compatible_ops:
                    new_op_template = random.choice(compatible_ops)
                    new_op_name = new_op_template.split('(')[0]
                    expression = expression.replace(old_op_name, new_op_name, 1)
                    break
        
        return expression
    
    def _mutate_structure(self, expression: str) -> str:
        """結構性突變（添加或移除運算符）"""
        if random.random() < 0.5:
            # 添加運算符，但要檢查複雜度
            operator = random.choice(OPERATORS_1D)
            new_expression = operator.format(expression)
            # 驗證新表達式不會超過複雜度限制
            if validate_expression_complexity(new_expression):
                return new_expression
            else:
                return expression  # 如果超過限制，返回原表達式
        else:
            # 嘗試簡化表達式（移除最外層運算符）
            if '(' in expression and ')' in expression:
                # 找到最外層括號內容
                start = expression.find('(')
                end = expression.rfind(')')
                if start < end:
                    inner = expression[start+1:end]
                    if inner and validate_expression_complexity(inner) and self._validate_minimum_depth(inner):
                        return inner
        
        return expression
    
    def generate_batch(self, batch_size: int) -> List[str]:
        """
        批量生成 Alpha 表達式
        
        Args:
            batch_size: 批次大小
            
        Returns:
            生成的表達式列表
        """
        expressions = []
        for _ in range(batch_size):
            expression = self.generate()
            expressions.append(expression)
        
        return expressions
    
    def evolve_population(
        self,
        population: List[str],
        fitness_scores: List[float],
        elite_ratio: float = 0.2,
        mutation_ratio: float = 0.3
    ) -> List[str]:
        """
        對種群進行演化
        
        Args:
            population: 當前種群
            fitness_scores: 適應度分數
            elite_ratio: 精英比例
            mutation_ratio: 突變比例
            
        Returns:
            演化後的種群
        """
        if len(population) != len(fitness_scores):
            raise ValueError("Population and fitness scores must have same length")
        
        # 🚨 代碼膨脹防護：對過度複雜公式進行 fitness 懲罰
        adjusted_fitness_scores = self._apply_complexity_penalties(population, fitness_scores)
        
        # 按調整後適應度排序
        sorted_pairs = sorted(zip(population, adjusted_fitness_scores), 
                            key=lambda x: x[1], reverse=True)
        sorted_population = [pair[0] for pair in sorted_pairs]
        
        new_population = []
        elite_count = int(len(population) * elite_ratio)
        mutation_count = int(len(population) * mutation_ratio)
        
        # 保留精英
        new_population.extend(sorted_population[:elite_count])
        
        # 突變一部分
        for i in range(mutation_count):
            parent = random.choice(sorted_population[:elite_count * 2])
            mutated = self.mutate(parent)
            new_population.append(mutated)
        
        # 隨機生成填充剩餘
        remaining = len(population) - len(new_population)
        new_population.extend(self.generate_batch(remaining))
        
        return new_population
    
    def _apply_complexity_penalties(self, population: List[str], fitness_scores: List[float]) -> List[float]:
        """
        🚨 代碼膨脹防護：對過度複雜公式進行適應度懲罰
        
        Args:
            population: 種群表達式列表
            fitness_scores: 原始適應度分數
            
        Returns:
            調整後的適應度分數（應用複雜度懲罰）
        """
        adjusted_scores = []
        
        for expression, original_score in zip(population, fitness_scores):
            penalty = self._calculate_expression_complexity_penalty(expression)
            adjusted_score = original_score + penalty  # penalty is negative
            
            # 記錄被懲罰的表達式
            if penalty < 0:
                logger.info(f"📉 Complexity penalty applied: {penalty:.3f} | "
                          f"Original: {original_score:.3f} → Adjusted: {adjusted_score:.3f} | "
                          f"Expression: {expression[:60]}...")
            
            adjusted_scores.append(adjusted_score)
        
        return adjusted_scores
    
    def get_statistics(self) -> Dict[str, Any]:
        """獲取生成統計信息"""
        total = max(self.generation_stats['total_generated'], 1)
        return {
            'total_generated': self.generation_stats['total_generated'],
            'valid_ratio': self.generation_stats['valid_generated'] / total,
            'template_usage_ratio': self.generation_stats['template_used'] / total,
            'ast_usage_ratio': self.generation_stats['ast_generated'] / total,
        }
    
    def reset_statistics(self):
        """重置統計信息"""
        self.generation_stats = {
            'total_generated': 0,
            'valid_generated': 0,
            'template_used': 0,
            'ast_generated': 0,
        }