"""
Alpha 生成器單元測試
測試基因演算法生成引擎的功能
"""
import pytest
import os
import sys
import random
from typing import List

# Add src to Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from alpha_generation.generator import AlphaGenerator
from alpha_generation.genes import (
    DATA_FIELDS, OPERATORS_1D, OPERATORS_2D, GROUP_OPS,
    COMPLEXITY_LIMITS, validate_expression_complexity,
    extract_parameters_from_expression, extract_fields_from_expression
)


class TestAlphaGenerator:
    """Alpha 生成器測試類別"""
    
    def setup_method(self):
        """每個測試方法前的設置"""
        # 使用固定種子確保測試可重現
        self.generator = AlphaGenerator(seed=42)
    
    def test_generator_initialization(self):
        """測試生成器初始化"""
        generator = AlphaGenerator(max_depth=2, max_length=100)
        assert generator.max_depth == 2
        assert generator.max_length == 100
        assert generator.generation_stats['total_generated'] == 0
    
    def test_basic_generation(self):
        """測試基本生成功能"""
        expression = self.generator.generate()
        
        # 檢查生成的表達式不為空
        assert expression is not None
        assert len(expression) > 0
        assert isinstance(expression, str)
        
        print(f"Generated expression: {expression}")
    
    def test_multiple_generation(self):
        """測試多次生成"""
        expressions = []
        
        for i in range(10):
            expression = self.generator.generate()
            expressions.append(expression)
            assert expression is not None
            assert len(expression) > 0
        
        # 檢查生成的表達式不完全相同（雖然可能偶爾重複）
        unique_expressions = set(expressions)
        assert len(unique_expressions) >= 3, "Should generate some variety"
        
        print(f"Generated {len(expressions)} expressions, {len(unique_expressions)} unique")
        for expr in expressions[:5]:
            print(f"  - {expr}")
    
    def test_expression_validity(self):
        """測試生成的表達式有效性"""
        for _ in range(20):
            expression = self.generator.generate()
            
            # 檢查表達式複雜度
            assert validate_expression_complexity(expression), f"Invalid complexity: {expression}"
            
            # 檢查包含數據字段
            fields = extract_fields_from_expression(expression)
            assert len(fields) > 0, f"No data fields found in: {expression}"
            
            # 檢查沒有明顯錯誤
            assert '{}' not in expression, f"Unfilled placeholder in: {expression}"
            assert expression.count('(') == expression.count(')'), f"Unbalanced parentheses: {expression}"
    
    def test_mutation_functionality(self):
        """測試突變功能"""
        original = "ts_mean(close, 10)"
        
        mutations = []
        for _ in range(10):
            mutated = self.generator.mutate(original)
            mutations.append(mutated)
            
            # 突變後的表達式應該仍然有效
            assert mutated is not None
            assert len(mutated) > 0
        
        # 檢查至少有一些突變改變了原始表達式
        different_mutations = [m for m in mutations if m != original]
        assert len(different_mutations) > 0, "Mutations should change the expression sometimes"
        
        print(f"Original: {original}")
        print("Mutations:")
        for mutation in mutations[:5]:
            print(f"  - {mutation}")
    
    def test_mutation_preserves_structure(self):
        """測試突變保持結構完整性"""
        test_expressions = [
            "close",
            "rank(close)",
            "ts_mean(volume, 5)",
            "correlation(close, volume, 10)",
            "rank(ts_mean(close, 20))"
        ]
        
        for original in test_expressions:
            for _ in range(5):
                mutated = self.generator.mutate(original)
                
                # 檢查括號平衡
                assert mutated.count('(') == mutated.count(')'), f"Unbalanced after mutation: {original} -> {mutated}"
                
                # 檢查基本有效性
                assert validate_expression_complexity(mutated), f"Invalid after mutation: {original} -> {mutated}"
    
    def test_batch_generation(self):
        """測試批量生成"""
        batch_size = 15
        expressions = self.generator.generate_batch(batch_size)
        
        assert len(expressions) == batch_size
        
        for expression in expressions:
            assert expression is not None
            assert len(expression) > 0
            assert validate_expression_complexity(expression)
        
        print(f"Generated batch of {batch_size} expressions")
    
    def test_evolution_functionality(self):
        """測試演化功能"""
        population_size = 10
        population = self.generator.generate_batch(population_size)
        
        # 模擬適應度分數（隨機）
        fitness_scores = [random.uniform(0, 3) for _ in range(population_size)]
        
        evolved_population = self.generator.evolve_population(
            population, fitness_scores, elite_ratio=0.3, mutation_ratio=0.4
        )
        
        assert len(evolved_population) == population_size
        
        for expression in evolved_population:
            assert expression is not None
            assert len(expression) > 0
    
    def test_statistics_tracking(self):
        """測試統計功能"""
        # 重置統計
        self.generator.reset_statistics()
        stats = self.generator.get_statistics()
        assert stats['total_generated'] == 0
        
        # 生成一些表達式
        for _ in range(5):
            self.generator.generate()
        
        # 檢查統計更新
        stats = self.generator.get_statistics()
        assert stats['total_generated'] == 5
        assert 0 <= stats['valid_ratio'] <= 1
        assert 0 <= stats['template_usage_ratio'] <= 1
        assert 0 <= stats['ast_usage_ratio'] <= 1
    
    def test_empty_mutation(self):
        """測試空字符串突變"""
        mutated = self.generator.mutate("")
        assert mutated is not None
        assert len(mutated) > 0
    
    def test_field_mutation(self):
        """測試字段突變"""
        original = "close"
        
        mutated_count = 0
        for _ in range(20):
            mutated = self.generator.mutate(original)
            if mutated != original:
                mutated_count += 1
                # 檢查突變結果是否為有效字段
                assert mutated in DATA_FIELDS or any(field in mutated for field in DATA_FIELDS)
        
        # 應該有一些突變發生
        assert mutated_count > 0, "Should have some mutations"
    
    def test_parameter_mutation(self):
        """測試參數突變"""
        original = "ts_mean(close, 10)"
        
        mutated_count = 0
        for _ in range(20):
            mutated = self.generator.mutate(original)
            if mutated != original:
                mutated_count += 1
                # 檢查仍包含基本結構（可能運算符會改變）
                assert "(" in mutated and ")" in mutated  # 仍有函數結構
                assert "close" in mutated or any(field in mutated for field in DATA_FIELDS)
        
        assert mutated_count > 0, "Should have some mutations"
    
    def test_complex_expression_generation(self):
        """測試複雜表達式生成"""
        # 使用更高的深度限制
        complex_generator = AlphaGenerator(max_depth=3, seed=123)
        
        complex_expressions = []
        for _ in range(10):
            expression = complex_generator.generate()
            if len(expression) > 20:  # 認為長度大於20的為複雜表達式
                complex_expressions.append(expression)
        
        # 至少應該生成一些複雜表達式
        assert len(complex_expressions) > 0, "Should generate some complex expressions"
        
        for expression in complex_expressions:
            assert validate_expression_complexity(expression)
            print(f"Complex expression: {expression}")
    
    def test_specific_operators(self):
        """測試特定運算符的使用"""
        expressions = []
        
        for _ in range(50):
            expression = self.generator.generate()
            expressions.append(expression)
        
        # 檢查是否使用了不同類型的運算符
        has_rank = any('rank' in expr for expr in expressions)
        has_ts_mean = any('ts_mean' in expr for expr in expressions)
        has_correlation = any('correlation' in expr for expr in expressions)
        has_data_fields = any(any(field in expr for field in DATA_FIELDS) for expr in expressions)
        
        assert has_data_fields, "Should use data fields"
        
        # 至少應該使用一些常見運算符
        operator_usage = has_rank + has_ts_mean + has_correlation
        assert operator_usage > 0, "Should use some operators"
        
        print(f"Operator usage - rank: {has_rank}, ts_mean: {has_ts_mean}, correlation: {has_correlation}")


class TestGenesFunctionality:
    """測試基因庫相關功能"""
    
    def test_complexity_validation(self):
        """測試複雜度驗證"""
        # 有效表達式
        valid_expressions = [
            "close",
            "rank(close)",
            "ts_mean(close, 10)",
            "correlation(close, volume, 5)"
        ]
        
        for expression in valid_expressions:
            assert validate_expression_complexity(expression), f"Should be valid: {expression}"
        
        # 無效表達式（不平衡括號）
        invalid_expressions = [
            "rank(close",  # 缺少右括號
            "rank close)",  # 缺少左括號
            "((rank(close)", # 不平衡
        ]
        
        for expression in invalid_expressions:
            assert not validate_expression_complexity(expression), f"Should be invalid: {expression}"
    
    def test_parameter_extraction(self):
        """測試參數提取"""
        test_cases = [
            ("ts_mean(close, 10)", ["10"]),
            ("correlation(close, volume, 5)", ["5"]),
            ("ts_rank(close, 20)", ["20"]),
            ("delta(close, 1)", ["1"]),
            ("close", []),
            ("rank(close)", []),
        ]
        
        for expression, expected in test_cases:
            parameters = extract_parameters_from_expression(expression)
            assert parameters == expected, f"Expected {expected}, got {parameters} for {expression}"
    
    def test_field_extraction(self):
        """測試字段提取"""
        test_cases = [
            ("close", ["close"]),
            ("rank(close)", ["close"]),
            ("correlation(close, volume, 5)", ["close", "volume"]),
            ("ts_mean(open, 10)", ["open"]),
            ("high + low", ["high", "low"]),
        ]
        
        for expression, expected_fields in test_cases:
            fields = extract_fields_from_expression(expression)
            for field in expected_fields:
                assert field in fields, f"Expected field {field} in {expression}"


def test_integration():
    """整合測試"""
    generator = AlphaGenerator(seed=999)
    
    # 生成一批表達式
    expressions = generator.generate_batch(20)
    
    # 對每個表達式進行突變
    mutations = []
    for expression in expressions:
        mutated = generator.mutate(expression)
        mutations.append(mutated)
    
    # 驗證所有表達式和突變都有效
    all_expressions = expressions + mutations
    
    for expr in all_expressions:
        assert expr is not None
        assert len(expr) > 0
        assert validate_expression_complexity(expr)
    
    print(f"Integration test passed with {len(all_expressions)} valid expressions")


if __name__ == "__main__":
    # 可以直接運行此檔案進行基本測試
    generator = AlphaGenerator(seed=42)
    
    print("=== Alpha Generator Test ===")
    
    print("\n1. Basic generation:")
    for i in range(5):
        expr = generator.generate()
        print(f"  {i+1}. {expr}")
    
    print("\n2. Mutation test:")
    original = "ts_mean(close, 10)"
    print(f"  Original: {original}")
    for i in range(5):
        mutated = generator.mutate(original)
        print(f"  Mutated {i+1}: {mutated}")
    
    print("\n3. Statistics:")
    stats = generator.get_statistics()
    for key, value in stats.items():
        print(f"  {key}: {value}")
    
    print("\n=== All tests completed ===")