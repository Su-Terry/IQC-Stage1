"""
Alpha Factory Dispatcher - 主控節點
使用 ZeroMQ PUSH/PULL 模式派發 Alpha 公式並收集結果
"""
import json
import logging
import os
import sys
import time
import signal
import threading
from typing import Optional, Dict, Any
from contextlib import contextmanager

import zmq
from dotenv import load_dotenv

# Add src to Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from shared.database import DatabaseManager, Alpha, AlphaStatus, get_db_session
from alpha_generation.generator import AlphaGenerator

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class AlphaDispatcher:
    """
    Alpha 公式派發器，負責管理任務分配與結果收集
    """
    
    def __init__(
        self,
        task_port: int = 5555,
        result_port: int = 5556,
        db_path: Optional[str] = None,
        use_generator: bool = True
    ):
        """
        初始化 Dispatcher
        
        Args:
            task_port: 任務派發端口 (PUSH socket)
            result_port: 結果收集端口 (PULL socket)
            db_path: 資料庫檔案路徑
            use_generator: 是否使用 Alpha 生成器
        """
        load_dotenv()
        
        self.task_port = task_port
        self.result_port = result_port
        self.running = False
        self.use_generator = use_generator
        self.db_manager = DatabaseManager(db_path)
        
        # Alpha 生成器
        if self.use_generator:
            self.alpha_generator = AlphaGenerator()
            logger.info("Alpha generator initialized")
        else:
            self.alpha_generator = None
        
        # ZeroMQ context and sockets
        self.context = zmq.Context()
        self.task_socket = None  # PUSH socket for sending tasks
        self.result_socket = None  # PULL socket for receiving results
        
        # Statistics
        self.tasks_sent = 0
        self.results_received = 0
        self.alphas_stored = 0
        
        # Signal handling for graceful shutdown
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)
    
    def _signal_handler(self, signum, frame):
        """處理中斷信號，優雅關閉"""
        logger.info(f"Received signal {signum}, shutting down gracefully...")
        self.running = False
    
    def setup_sockets(self):
        """設置 ZeroMQ sockets"""
        logger.info("Setting up ZeroMQ sockets...")
        
        # Task distribution socket (PUSH)
        self.task_socket = self.context.socket(zmq.PUSH)
        self.task_socket.bind(f"tcp://*:{self.task_port}")
        logger.info(f"Task socket bound to port {self.task_port}")
        
        # Result collection socket (PULL)
        self.result_socket = self.context.socket(zmq.PULL)
        self.result_socket.bind(f"tcp://*:{self.result_port}")
        logger.info(f"Result socket bound to port {self.result_port}")
        
        # Set socket options
        self.result_socket.setsockopt(zmq.RCVTIMEO, 1000)  # 1 second timeout
    
    def initialize_database(self):
        """初始化資料庫"""
        logger.info("Initializing database...")
        self.db_manager.create_tables()
        logger.info("Database initialized successfully")
    
    def send_alpha_task(self, alpha_expression: str) -> bool:
        """
        發送 Alpha 公式任務給 Workers
        
        Args:
            alpha_expression: Alpha 公式字串
            
        Returns:
            是否發送成功
        """
        try:
            task = {
                'id': f"alpha_{int(time.time() * 1000)}",
                'expression': alpha_expression,
                'timestamp': time.time()
            }
            
            message = json.dumps(task)
            self.task_socket.send_string(message, zmq.NOBLOCK)
            
            self.tasks_sent += 1
            logger.info(f"Sent task {task['id']}: {alpha_expression[:50]}...")
            return True
            
        except zmq.Again:
            logger.warning("Task queue is full, could not send task")
            return False
        except Exception as e:
            logger.error(f"Error sending task: {e}")
            return False
    
    def process_result(self, result_data: Dict[str, Any]) -> bool:
        """
        處理從 Worker 收到的結果
        
        Args:
            result_data: 包含回測結果的字典
            
        Returns:
            是否處理成功
        """
        try:
            task_id = result_data.get('task_id')
            expression = result_data.get('expression')
            status = result_data.get('status', 'UNKNOWN')
            
            logger.info(f"Processing result for task {task_id}: {expression[:50]}...")
            
            # 🚨 修改為存儲所有驗證通過的結果（COMPLETED 和 PENDING）
            if status == 'COMPLETED':
                fitness = result_data.get('fitness')
                sharpe = result_data.get('sharpe')
                
                # 存儲WorldQuant BRAIN官方結果
                logger.info(f"Storing WorldQuant BRAIN official result - fitness: {fitness}, sharpe: {sharpe}")
                return self._store_alpha(result_data, status='APPROVED')
            elif status == 'PENDING':
                # 存儲驗證通過但未測試的表達式，供後續批次測試
                logger.info(f"Storing validated expression for batch testing: {expression[:80]}...")
                return self._store_alpha(result_data, status='PENDING')
            elif status == 'FAILED':
                logger.warning(f"Task {task_id} failed: {result_data.get('error', 'Unknown error')}")
                return True
            else:
                logger.warning(f"Unknown task status: {status}")
                return False
                
        except Exception as e:
            logger.error(f"Error processing result: {e}")
            return False
    
    def _store_alpha(self, result_data: Dict[str, Any], status: str = 'APPROVED') -> bool:
        """
        儲存 Alpha 到資料庫
        
        Args:
            result_data: 回測結果資料
            status: Alpha 狀態 ('APPROVED' 或 'PENDING')
            
        Returns:
            是否儲存成功
        """
        try:
            session = self.db_manager.get_session()
            
            try:
                # 根據狀態設置對應的 AlphaStatus
                if status == 'PENDING':
                    alpha_status = AlphaStatus.PENDING
                else:
                    alpha_status = AlphaStatus.APPROVED
                
                alpha = Alpha(
                    expression=result_data['expression'],
                    fitness=result_data.get('fitness'),
                    sharpe=result_data.get('sharpe'),
                    turnover=result_data.get('turnover'),
                    margin=result_data.get('margin'),
                    status=alpha_status
                )
                
                session.add(alpha)
                session.commit()
                
                # 在 session 關閉前記錄信息和更新統計
                fitness_value = alpha.fitness
                alpha_id = alpha.id
                expression = alpha.expression[:50]
                
                self.alphas_stored += 1
                logger.info(f"Stored Alpha #{alpha_id}: {expression}... (fitness: {fitness_value:.3f})")
                
                return True
                
            except Exception as e:
                session.rollback()
                raise e
            finally:
                session.close()
            
        except Exception as e:
            logger.error(f"Error storing alpha to database: {e}")
            return False
    
    def listen_for_results(self):
        """監聽並處理 Workers 回傳的結果"""
        logger.info("Starting result listener...")
        
        while self.running:
            try:
                # 接收結果（帶超時）
                message = self.result_socket.recv_string(zmq.NOBLOCK)
                result_data = json.loads(message)
                
                self.results_received += 1
                self.process_result(result_data)
                
            except zmq.Again:
                # Timeout, continue loop
                continue
            except json.JSONDecodeError as e:
                logger.error(f"Invalid JSON received: {e}")
            except Exception as e:
                logger.error(f"Error in result listener: {e}")
                time.sleep(0.1)
        
        logger.info("Result listener stopped")
    
    def generate_and_send_alpha(self) -> bool:
        """
        生成並發送一個 Alpha 任務
        
        Returns:
            是否成功發送
        """
        if self.alpha_generator:
            alpha_expression = self.alpha_generator.generate()
            return self.send_alpha_task(alpha_expression)
        else:
            logger.warning("Alpha generator not available")
            return False
    
    def run_continuous_generation(self, generation_interval: float = 2.0):
        """
        持續生成並派發 Alpha 任務
        
        Args:
            generation_interval: 生成間隔（秒）
        """
        if not self.alpha_generator:
            logger.warning("Cannot run continuous generation without Alpha generator")
            return
        
        logger.info(f"Starting continuous Alpha generation with {generation_interval}s interval")
        
        while self.running:
            try:
                success = self.generate_and_send_alpha()
                if not success:
                    logger.warning("Failed to generate or send Alpha task")
                
                # 每生成 10 個 Alpha 印出統計資訊
                if self.tasks_sent % 10 == 0 and self.tasks_sent > 0:
                    self.print_generation_statistics()
                
                time.sleep(generation_interval)
                
            except Exception as e:
                logger.error(f"Error in continuous generation: {e}")
                time.sleep(generation_interval)
    
    def run_sample_tasks(self, num_tasks: int = 5):
        """
        運行示例任務（用於測試）
        
        Args:
            num_tasks: 要發送的任務數量
        """
        if self.use_generator and self.alpha_generator:
            logger.info(f"Generating {num_tasks} Alpha tasks using generator...")
            
            for i in range(num_tasks):
                success = self.generate_and_send_alpha()
                if not success:
                    logger.warning(f"Failed to generate/send task {i+1}")
                time.sleep(0.5)  # Brief delay between tasks
        else:
            # 使用固定樣本（向後兼容）
            sample_alphas = [
                "close",
                "volume", 
                "close / volume",
                "ts_rank(close, 10)",
                "delta(close, 5)",
            ]
            
            logger.info(f"Sending {num_tasks} sample tasks...")
            
            for i in range(num_tasks):
                alpha = sample_alphas[i % len(sample_alphas)]
                if not self.send_alpha_task(alpha):
                    logger.warning(f"Failed to send task {i+1}")
                time.sleep(0.5)  # Brief delay between tasks
    
    def print_statistics(self):
        """印出統計資訊"""
        logger.info("=" * 50)
        logger.info("DISPATCHER STATISTICS")
        logger.info("=" * 50)
        logger.info(f"Tasks sent: {self.tasks_sent}")
        logger.info(f"Results received: {self.results_received}")
        logger.info(f"Alphas stored: {self.alphas_stored}")
        logger.info("=" * 50)
    
    def print_generation_statistics(self):
        """印出生成器統計資訊"""
        if self.alpha_generator:
            stats = self.alpha_generator.get_statistics()
            logger.info("=" * 50)
            logger.info("ALPHA GENERATION STATISTICS")
            logger.info("=" * 50)
            logger.info(f"Total generated: {stats['total_generated']}")
            logger.info(f"Valid ratio: {stats['valid_ratio']:.2%}")
            logger.info(f"Template usage: {stats['template_usage_ratio']:.2%}")
            logger.info(f"AST usage: {stats['ast_usage_ratio']:.2%}")
            logger.info("=" * 50)
    
    def start(self, run_sample: bool = False):
        """
        啟動 Dispatcher
        
        Args:
            run_sample: 是否運行示例任務
        """
        try:
            logger.info("Starting Alpha Factory Dispatcher...")
            
            # 初始化
            self.initialize_database()
            self.setup_sockets()
            
            self.running = True
            
            # 啟動結果監聽線程
            result_thread = threading.Thread(target=self.listen_for_results)
            result_thread.daemon = True
            result_thread.start()
            
            # 如果需要，發送示例任務
            if run_sample:
                time.sleep(1)  # 等待 workers 連接
                self.run_sample_tasks()
            
            logger.info("Dispatcher is running. Press Ctrl+C to stop.")
            
            # 主循環
            while self.running:
                time.sleep(1)
                
                # 每10秒印出統計資訊
                if int(time.time()) % 10 == 0:
                    self.print_statistics()
            
        except KeyboardInterrupt:
            logger.info("Received interrupt signal")
        except Exception as e:
            logger.error(f"Error in dispatcher: {e}")
        finally:
            self.stop()
    
    def stop(self):
        """停止 Dispatcher"""
        logger.info("Stopping dispatcher...")
        self.running = False
        
        if self.task_socket:
            self.task_socket.close()
        if self.result_socket:
            self.result_socket.close()
        if self.context:
            self.context.term()
        
        self.print_statistics()
        logger.info("Dispatcher stopped")


def main():
    """主函數"""
    # 檢查命令列參數
    import argparse
    parser = argparse.ArgumentParser(description='Alpha Factory Dispatcher')
    parser.add_argument('--sample', action='store_true', 
                       help='Run with sample tasks for testing')
    parser.add_argument('--continuous', action='store_true',
                       help='Run continuous Alpha generation')
    parser.add_argument('--generation-interval', type=float, default=2.0,
                       help='Interval between Alpha generation (seconds)')
    parser.add_argument('--task-port', type=int, default=5555,
                       help='Port for task distribution')
    parser.add_argument('--result-port', type=int, default=5556,
                       help='Port for result collection')
    parser.add_argument('--no-generator', action='store_true',
                       help='Disable Alpha generator (use fixed samples)')
    
    args = parser.parse_args()
    
    dispatcher = AlphaDispatcher(
        task_port=args.task_port,
        result_port=args.result_port,
        use_generator=not args.no_generator
    )
    
    if args.continuous:
        # 啟動持續生成模式
        try:
            dispatcher.initialize_database()
            dispatcher.setup_sockets()
            dispatcher.running = True
            
            # 啟動結果監聽線程
            result_thread = threading.Thread(target=dispatcher.listen_for_results)
            result_thread.daemon = True
            result_thread.start()
            
            logger.info("Starting continuous Alpha generation mode...")
            dispatcher.run_continuous_generation(args.generation_interval)
            
        except KeyboardInterrupt:
            logger.info("Received interrupt signal")
        finally:
            dispatcher.stop()
    else:
        # 啟動一般模式
        dispatcher.start(run_sample=args.sample)


if __name__ == "__main__":
    main()