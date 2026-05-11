#!/usr/bin/env python3
"""
Alpha 收割機 - 從資料庫中提取高品質 Alpha 公式
篩選出 fitness > 1.0 且 turnover < 0.3 的菁英 Alpha 並匯出
"""
import argparse
import csv
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional

# Add src to Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from shared.database import DatabaseManager, Alpha, AlphaStatus


class AlphaHarvester:
    """Alpha 收割機類別"""
    
    def __init__(self, db_path: Optional[str] = None):
        """
        初始化收割機
        
        Args:
            db_path: 資料庫路徑
        """
        self.db_path = db_path or os.path.join(os.getcwd(), 'data', 'alpha_results.db')
        self.db_manager = DatabaseManager(self.db_path)
        
        # 篩選條件
        self.min_fitness = 1.0
        self.max_turnover = 0.3
        self.min_sharpe = -999.0  # 不限制 Sharpe 最小值，但可調整
    
    def connect_database(self) -> bool:
        """
        連接資料庫
        
        Returns:
            連接是否成功
        """
        try:
            # 確保資料庫檔案存在
            if not os.path.exists(self.db_path):
                print(f"❌ 資料庫檔案不存在: {self.db_path}")
                return False
            
            # 測試連接
            session = self.db_manager.get_session()
            session.close()
            print(f"✅ 成功連接資料庫: {self.db_path}")
            return True
            
        except Exception as e:
            print(f"❌ 資料庫連接失敗: {e}")
            return False
    
    def fetch_elite_alphas(self) -> List[Alpha]:
        """
        獲取菁英 Alpha 公式
        
        Returns:
            符合條件的 Alpha 列表
        """
        try:
            session = self.db_manager.get_session()
            
            # 查詢條件：
            # 1. status == APPROVED 或
            # 2. fitness > min_fitness 且 turnover < max_turnover
            query = session.query(Alpha).filter(
                (Alpha.status == AlphaStatus.APPROVED) |
                (
                    (Alpha.fitness > self.min_fitness) &
                    (Alpha.turnover < self.max_turnover)
                )
            ).order_by(Alpha.fitness.desc())
            
            alphas = query.all()
            session.close()
            
            print(f"🔍 資料庫查詢完成，找到 {len(alphas)} 個符合條件的 Alpha")
            
            # 過濾維度不兼容的公式
            filtered_alphas = []
            removed_count = 0
            
            for alpha in alphas:
                if self._is_valid_expression(alpha.expression):
                    filtered_alphas.append(alpha)
                else:
                    removed_count += 1
            
            if removed_count > 0:
                print(f"🚫 過濾掉 {removed_count} 個維度不兼容的公式")
            
            # 🔥 跨維度合成：多樣性採樣過濾
            diverse_alphas = self._apply_diversity_filter(filtered_alphas)
            diversity_removed = len(filtered_alphas) - len(diverse_alphas)
            
            if diversity_removed > 0:
                print(f"🎯 多樣性過濾移除 {diversity_removed} 個邏輯相似的公式")
            
            print(f"✅ 最終篩選出 {len(diverse_alphas)} 個高品質多樣化 Alpha")
            return diverse_alphas
            
        except Exception as e:
            print(f"❌ 查詢失敗: {e}")
            return []
    
    def _is_valid_expression(self, expression: str) -> bool:
        """
        檢查表達式是否維度兼容，過濾無效公式
        
        Args:
            expression: Alpha 表達式字符串
            
        Returns:
            表達式是否有效
        """
        if not expression or expression.strip() == "":
            return False
        
        # 檢查是否包含維度不兼容的模式
        invalid_patterns = [
            # 直接的 close 減去 returns 類型操作
            "close -",
            "open -", 
            "high -",
            "low -",
            "volume -",
            "- close",
            "- open", 
            "- high",
            "- low",
            "- volume",
            
            # 價格和報酬率直接加減（維度不匹配）
            "close + open / ts_delay",
            "high + close / ts_delay", 
            "low + high / ts_delay",
            "volume + close / ts_delay",
            
            # 價格字段和 log 直接加減
            "close + log(",
            "open + log(",
            "high + log(",
            "low + log(",
            "log( + close",
            "log( + open",
            "log( + high", 
            "log( + low",
            
            # 沒有歸一化的直接加減
            "/ ts_delay(close, 1) - 1 + close",
            "/ ts_delay(open, 1) - 1 + open",
            "/ ts_delay(high, 1) - 1 + high",
            "/ ts_delay(low, 1) - 1 + low",
        ]
        
        # 檢查是否包含任何無效模式
        for pattern in invalid_patterns:
            if pattern in expression:
                return False
        
        # 檢查表達式是否過於簡單（缺乏 Alpha 信號）
        simple_patterns = [
            "ts_corr(1,", # 常數相關性
            "ts_corr(close, close,", # 自相關
            "ts_corr(open, open,",
            "ts_corr(high, high,", 
            "ts_corr(low, low,",
        ]
        
        for pattern in simple_patterns:
            if pattern in expression:
                return False
                
        # 表達式通過所有檢查
        return True
    
    def _apply_diversity_filter(self, alphas: List[Alpha]) -> List[Alpha]:
        """
        應用多樣性過濾，移除邏輯過於相似的公式
        
        Args:
            alphas: 原始 Alpha 列表
            
        Returns:
            多樣化過濾後的 Alpha 列表
        """
        if len(alphas) <= 10:  # 如果數量少於10個，不進行多樣性過濾
            return alphas
        
        diverse_alphas = []
        processed_patterns = set()
        
        for alpha in alphas:
            # 提取Alpha的核心模式
            core_pattern = self._extract_core_pattern(alpha.expression)
            
            # 如果此模式已存在，比較fitness選擇最佳的
            if core_pattern in processed_patterns:
                # 檢查是否有現存的相同模式Alpha需要替換
                should_replace = False
                replace_index = -1
                
                for i, existing_alpha in enumerate(diverse_alphas):
                    existing_pattern = self._extract_core_pattern(existing_alpha.expression)
                    if existing_pattern == core_pattern:
                        if alpha.fitness > existing_alpha.fitness:
                            should_replace = True
                            replace_index = i
                        break
                
                if should_replace and replace_index >= 0:
                    diverse_alphas[replace_index] = alpha
            else:
                # 新模式，直接添加
                diverse_alphas.append(alpha)
                processed_patterns.add(core_pattern)
        
        # 按fitness降序排序
        diverse_alphas.sort(key=lambda x: x.fitness or 0, reverse=True)
        
        return diverse_alphas
    
    def _extract_core_pattern(self, expression: str) -> str:
        """
        提取Alpha表達式的核心模式，用於相似性比較
        
        Args:
            expression: Alpha表達式
            
        Returns:
            標準化的核心模式字符串
        """
        import re
        
        # 移除所有數字參數，保留結構
        pattern = re.sub(r'\b\d+\b', 'N', expression)
        
        # 標準化常見的相似模式
        pattern = re.sub(r'ts_delay\([^,]+,\s*N\)', 'ts_delay_N', pattern)
        pattern = re.sub(r'ts_rank\([^,]+,\s*N\)', 'ts_rank_N', pattern)
        pattern = re.sub(r'ts_mean\([^,]+,\s*N\)', 'ts_mean_N', pattern)
        pattern = re.sub(r'ts_std_dev\([^,]+,\s*N\)', 'ts_std_dev_N', pattern)
        pattern = re.sub(r'ts_corr\([^,]+,\s*[^,]+,\s*N\)', 'ts_corr_N', pattern)
        pattern = re.sub(r'ts_delta\([^,]+,\s*N\)', 'ts_delta_N', pattern)
        pattern = re.sub(r'ts_zscore\([^,]+,\s*N\)', 'ts_zscore_N', pattern)
        
        # 移除空格以標準化比較
        pattern = re.sub(r'\s+', '', pattern)
        
        return pattern
    
    def display_table(self, alphas: List[Alpha]):
        """
        以表格形式顯示 Alpha 資訊
        
        Args:
            alphas: Alpha 列表
        """
        if not alphas:
            print("\n📊 === 菁英 Alpha 收割報告 ===")
            print("🔍 目前無達標 Alpha")
            print("   篩選條件:")
            print(f"   • Fitness > {self.min_fitness}")
            print(f"   • Turnover < {self.max_turnover}")
            print(f"   • Status = APPROVED")
            print("\n💡 建議:")
            print("   1. 啟動 Alpha Factory 開始生成更多候選")
            print("   2. 調整篩選條件 (fitness/turnover 門檻)")
            print("   3. 檢查資料庫是否有回測結果")
            return
        
        print("\n📊 === 菁英 Alpha 收割報告 ===")
        print(f"🎯 共找到 {len(alphas)} 個達標 Alpha")
        print("="*120)
        
        # 表頭
        header = f"{'ID':<4} {'Expression':<50} {'Fitness':<8} {'Sharpe':<7} {'Turnover':<9} {'Margin':<7} {'Status':<10} {'Created':<19}"
        print(header)
        print("-"*120)
        
        # 資料行
        for alpha in alphas:
            fitness_str = f"{alpha.fitness:.3f}" if alpha.fitness is not None else "N/A"
            sharpe_str = f"{alpha.sharpe:.3f}" if alpha.sharpe is not None else "N/A"
            turnover_str = f"{alpha.turnover:.3f}" if alpha.turnover is not None else "N/A"
            margin_str = f"{alpha.margin:.4f}" if alpha.margin is not None else "N/A"
            created_str = alpha.created_at.strftime("%Y-%m-%d %H:%M:%S") if alpha.created_at else "N/A"
            
            # 截斷過長的表達式
            expression_display = alpha.expression[:47] + "..." if len(alpha.expression) > 50 else alpha.expression
            
            row = (f"{alpha.id:<4} {expression_display:<50} {fitness_str:<8} {sharpe_str:<7} "
                   f"{turnover_str:<9} {margin_str:<7} {alpha.status.value:<10} {created_str:<19}")
            print(row)
        
        print("="*120)
        self._display_summary_stats(alphas)
    
    def _display_summary_stats(self, alphas: List[Alpha]):
        """顯示統計摘要"""
        if not alphas:
            return
        
        # 計算統計指標
        fitness_values = [a.fitness for a in alphas if a.fitness is not None]
        sharpe_values = [a.sharpe for a in alphas if a.sharpe is not None]
        turnover_values = [a.turnover for a in alphas if a.turnover is not None]
        
        print("\n📈 === 統計摘要 ===")
        
        if fitness_values:
            print(f"🎯 Fitness:  最高 {max(fitness_values):.3f}, 平均 {sum(fitness_values)/len(fitness_values):.3f}")
        
        if sharpe_values:
            print(f"📊 Sharpe:   最高 {max(sharpe_values):.3f}, 平均 {sum(sharpe_values)/len(sharpe_values):.3f}")
        
        if turnover_values:
            print(f"🔄 Turnover: 最低 {min(turnover_values):.3f}, 平均 {sum(turnover_values)/len(turnover_values):.3f}")
        
        # 按狀態統計
        status_counts = {}
        for alpha in alphas:
            status = alpha.status.value
            status_counts[status] = status_counts.get(status, 0) + 1
        
        print("📋 狀態分布:", end=" ")
        for status, count in status_counts.items():
            print(f"{status}: {count}", end="  ")
        print()
    
    def export_to_csv(self, alphas: List[Alpha], output_path: str = "data/elite_alphas.csv") -> bool:
        """
        匯出 Alpha 到 CSV 檔案
        
        Args:
            alphas: Alpha 列表
            output_path: 輸出檔案路徑
            
        Returns:
            匯出是否成功
        """
        if not alphas:
            print("⚠️  無 Alpha 可匯出")
            return False
        
        try:
            # 確保輸出目錄存在
            output_dir = os.path.dirname(output_path)
            if output_dir:
                os.makedirs(output_dir, exist_ok=True)
            
            with open(output_path, 'w', newline='', encoding='utf-8') as csvfile:
                fieldnames = [
                    'id', 'expression', 'fitness', 'sharpe', 'turnover', 
                    'margin', 'status', 'created_at', 'updated_at'
                ]
                writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
                
                # 寫入表頭
                writer.writeheader()
                
                # 寫入資料
                for alpha in alphas:
                    writer.writerow({
                        'id': alpha.id,
                        'expression': alpha.expression,
                        'fitness': alpha.fitness,
                        'sharpe': alpha.sharpe,
                        'turnover': alpha.turnover,
                        'margin': alpha.margin,
                        'status': alpha.status.value,
                        'created_at': alpha.created_at.isoformat() if alpha.created_at else None,
                        'updated_at': alpha.updated_at.isoformat() if alpha.updated_at else None,
                    })
            
            print(f"✅ 成功匯出 {len(alphas)} 個 Alpha 到: {output_path}")
            print(f"📁 檔案大小: {os.path.getsize(output_path)} bytes")
            return True
            
        except Exception as e:
            print(f"❌ 匯出失敗: {e}")
            return False
    
    def get_database_info(self) -> Dict[str, Any]:
        """
        獲取資料庫資訊
        
        Returns:
            資料庫統計資訊
        """
        try:
            session = self.db_manager.get_session()
            
            total_count = session.query(Alpha).count()
            status_counts = {}
            
            for status in AlphaStatus:
                count = session.query(Alpha).filter(Alpha.status == status).count()
                if count > 0:
                    status_counts[status.value] = count
            
            # 獲取 fitness 統計
            fitness_query = session.query(Alpha).filter(Alpha.fitness.isnot(None))
            fitness_alphas = fitness_query.all()
            
            fitness_stats = {}
            if fitness_alphas:
                fitness_values = [a.fitness for a in fitness_alphas]
                fitness_stats = {
                    'count': len(fitness_values),
                    'max': max(fitness_values),
                    'min': min(fitness_values),
                    'avg': sum(fitness_values) / len(fitness_values),
                    'above_1': len([f for f in fitness_values if f > 1.0])
                }
            
            session.close()
            
            return {
                'total_alphas': total_count,
                'status_distribution': status_counts,
                'fitness_stats': fitness_stats,
                'database_path': self.db_path,
                'database_exists': os.path.exists(self.db_path),
                'database_size': os.path.getsize(self.db_path) if os.path.exists(self.db_path) else 0
            }
            
        except Exception as e:
            return {'error': str(e)}
    
    def harvest(self, export_csv: bool = True, output_path: str = "data/elite_alphas.csv") -> bool:
        """
        執行收割流程
        
        Args:
            export_csv: 是否匯出 CSV
            output_path: CSV 輸出路徑
            
        Returns:
            收割是否成功
        """
        print("🚜 === Alpha Factory 收割機啟動 ===")
        print(f"⏰ 執行時間: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        
        # 1. 連接資料庫
        if not self.connect_database():
            return False
        
        # 2. 顯示資料庫概況
        print("\n📊 === 資料庫概況 ===")
        db_info = self.get_database_info()
        if 'error' in db_info:
            print(f"❌ 無法獲取資料庫資訊: {db_info['error']}")
            return False
        
        print(f"📁 資料庫位置: {db_info['database_path']}")
        print(f"💾 資料庫大小: {db_info['database_size']} bytes")
        print(f"📊 總 Alpha 數量: {db_info['total_alphas']}")
        
        if db_info['status_distribution']:
            print("📋 狀態分布:")
            for status, count in db_info['status_distribution'].items():
                print(f"   • {status}: {count}")
        
        if db_info['fitness_stats']:
            stats = db_info['fitness_stats']
            print(f"🎯 Fitness 統計: {stats['count']} 個有數據")
            print(f"   • 最高: {stats['max']:.3f}")
            print(f"   • 平均: {stats['avg']:.3f}")
            print(f"   • > 1.0: {stats['above_1']} 個")
        
        # 3. 獲取菁英 Alpha
        elite_alphas = self.fetch_elite_alphas()
        
        # 4. 顯示表格
        self.display_table(elite_alphas)
        
        # 5. 匯出 CSV
        if export_csv and elite_alphas:
            success = self.export_to_csv(elite_alphas, output_path)
            if success:
                print(f"\n💎 菁英 Alpha 已匯出，可直接複製貼上到 WorldQuant BRAIN!")
                print(f"📋 CSV 檔案: {os.path.abspath(output_path)}")
        
        print("\n🏁 收割完成!")
        return True


def main():
    """主函數"""
    parser = argparse.ArgumentParser(
        description='Alpha Factory 收割機 - 提取高品質 Alpha 公式',
        epilog="""
使用範例:
  uv run python scripts/harvest.py                    # 基本收割
  uv run python scripts/harvest.py --no-export       # 只顯示不匯出  
  uv run python scripts/harvest.py --fitness 1.5     # 提高 fitness 門檻
  uv run python scripts/harvest.py --output my.csv   # 指定輸出檔案
        """,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    
    parser.add_argument(
        '--db-path',
        help='資料庫檔案路徑 (預設: data/alpha_results.db)'
    )
    parser.add_argument(
        '--fitness',
        type=float,
        default=1.0,
        help='最小 fitness 門檻 (預設: 1.0)'
    )
    parser.add_argument(
        '--turnover',
        type=float,
        default=0.3,
        help='最大 turnover 門檻 (預設: 0.3)'
    )
    parser.add_argument(
        '--output',
        default='data/elite_alphas.csv',
        help='CSV 輸出檔案路徑 (預設: data/elite_alphas.csv)'
    )
    parser.add_argument(
        '--no-export',
        action='store_true',
        help='只顯示結果不匯出 CSV'
    )
    parser.add_argument(
        '--info-only',
        action='store_true',
        help='只顯示資料庫資訊'
    )
    
    args = parser.parse_args()
    
    # 初始化收割機
    harvester = AlphaHarvester(args.db_path)
    harvester.min_fitness = args.fitness
    harvester.max_turnover = args.turnover
    
    try:
        if args.info_only:
            # 只顯示資料庫資訊
            if harvester.connect_database():
                db_info = harvester.get_database_info()
                print("📊 === 資料庫資訊 ===")
                for key, value in db_info.items():
                    if key != 'error':
                        print(f"{key}: {value}")
        else:
            # 執行完整收割
            harvester.harvest(
                export_csv=not args.no_export,
                output_path=args.output
            )
            
    except KeyboardInterrupt:
        print("\n\n⚠️ 收割被使用者中斷")
    except Exception as e:
        print(f"\n❌ 收割過程發生錯誤: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()