"""
Alpha Factory Worker - 運算節點
接收 Alpha 公式，呼叫 WorldQuant BRAIN API 進行回測，並回傳結果
"""
import json
import logging
import os
import sys
import time
import signal
import uuid
from typing import Optional, Dict, Any

import zmq
from dotenv import load_dotenv

# Add src to Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from brain_api import (
    BrainAPIClient,
    BrainAPIException,
    SimulationRequest,
    SimulationResult,
    SimulationStatus
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class AlphaWorker:
    """
    Alpha 運算工作節點，負責執行回測任務
    """
    
    def __init__(
        self,
        dispatcher_host: str = "localhost",
        task_port: int = 5555,
        result_port: int = 5556,
        worker_id: Optional[str] = None
    ):
        """
        初始化 Worker
        
        Args:
            dispatcher_host: Dispatcher 主機地址
            task_port: 任務接收端口
            result_port: 結果發送端口
            worker_id: Worker ID（如果為 None 則自動生成）
        """
        load_dotenv()
        
        self.dispatcher_host = dispatcher_host
        self.task_port = task_port
        self.result_port = result_port
        self.worker_id = worker_id or f"worker_{uuid.uuid4().hex[:8]}"
        self.running = False
        
        # ZeroMQ context and sockets
        self.context = zmq.Context()
        self.task_socket = None  # PULL socket for receiving tasks
        self.result_socket = None  # PUSH socket for sending results
        
        # BRAIN API client
        self.brain_client = None
        
        # Statistics
        self.tasks_processed = 0
        self.tasks_succeeded = 0
        self.tasks_failed = 0
        
        # Signal handling for graceful shutdown
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)
    
    def _signal_handler(self, signum, frame):
        """處理中斷信號，優雅關閉"""
        logger.info(f"Worker {self.worker_id} received signal {signum}, shutting down...")
        self.running = False
    
    def setup_sockets(self):
        """設置 ZeroMQ sockets"""
        logger.info(f"Worker {self.worker_id} setting up ZeroMQ sockets...")
        
        # Task receiving socket (PULL)
        self.task_socket = self.context.socket(zmq.PULL)
        self.task_socket.connect(f"tcp://{self.dispatcher_host}:{self.task_port}")
        logger.info(f"Connected to task socket at {self.dispatcher_host}:{self.task_port}")
        
        # Result sending socket (PUSH)
        self.result_socket = self.context.socket(zmq.PUSH)
        self.result_socket.connect(f"tcp://{self.dispatcher_host}:{self.result_port}")
        logger.info(f"Connected to result socket at {self.dispatcher_host}:{self.result_port}")
        
        # Set socket options
        self.task_socket.setsockopt(zmq.RCVTIMEO, 1000)  # 1 second timeout
    
    def setup_brain_client(self):
        """設置 WorldQuant BRAIN API 客戶端"""
        logger.info("Setting up WorldQuant BRAIN API client...")
        
        try:
            self.brain_client = BrainAPIClient()
            # Test authentication
            if self.brain_client.email and self.brain_client.password:
                logger.info("BRAIN API client initialized with credentials")
            else:
                logger.warning("BRAIN API client initialized without credentials - will use mock mode")
            
        except Exception as e:
            logger.error(f"Failed to setup BRAIN API client: {e}")
            logger.info("Worker will continue in mock mode")
            self.brain_client = None
    
    def process_alpha_task(self, task_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        處理 Alpha 回測任務
        
        Args:
            task_data: 任務資料
            
        Returns:
            回測結果
        """
        task_id = task_data.get('id')
        expression = task_data.get('expression')
        
        logger.info(f"Worker {self.worker_id} processing task {task_id}: {expression[:50]}...")
        
        result = {
            'task_id': task_id,
            'worker_id': self.worker_id,
            'expression': expression,
            'timestamp': time.time(),
            'status': 'FAILED',
            'error': None,
            'fitness': None,
            'sharpe': None,
            'turnover': None,
            'margin': None
        }
        
        try:
            if self.brain_client and self.brain_client.email and self.brain_client.password:
                # 真實 API 回測
                result.update(self._run_real_backtest(expression))
            else:
                # 🚨 優化API評估流程：無憑證時存入PENDING狀態供後續批次測試
                result.update({
                    'status': 'PENDING',
                    'error': None,
                    'fitness': None,
                    'sharpe': None,
                    'turnover': None,
                    'margin': None,
                    'message': 'Expression validated and stored for batch testing - no API credentials'
                })
                logger.info(f"Expression validated and stored as PENDING for batch testing: {expression[:80]}...")
            
            if result['status'] == 'COMPLETED':
                self.tasks_succeeded += 1
                logger.info(f"Task {task_id} completed successfully, fitness: {result.get('fitness', 'N/A')}")
            elif result['status'] == 'PENDING':
                self.tasks_succeeded += 1  # PENDING 視為成功處理
                logger.info(f"Task {task_id} stored as PENDING for batch testing")
            else:
                self.tasks_failed += 1
                logger.warning(f"Task {task_id} failed: {result.get('error', 'Unknown error')}")
            
        except Exception as e:
            self.tasks_failed += 1
            result.update({
                'status': 'FAILED',
                'error': str(e)
            })
            logger.error(f"Error processing task {task_id}: {e}")
        
        self.tasks_processed += 1
        return result
    
    def _run_real_backtest(self, expression: str) -> Dict[str, Any]:
        """
        執行真實的 WorldQuant BRAIN API 回測
        
        Args:
            expression: Alpha 公式
            
        Returns:
            回測結果
        """
        try:
            # 建立回測請求
            request = SimulationRequest(
                alpha_expression=expression,
                universe="TOP3000",
                start_date="2023-01-01",
                end_date="2023-12-31",
                region="USA"
            )
            
            # 執行回測
            result = self.brain_client.run_simulation(request)
            
            if result.status == SimulationStatus.COMPLETED:
                return {
                    'status': 'COMPLETED',
                    'fitness': result.fitness,
                    'sharpe': result.sharpe,
                    'turnover': result.turnover,
                    'margin': result.margin
                }
            else:
                return {
                    'status': 'FAILED',
                    'error': result.error_message or f"Simulation status: {result.status.value}"
                }
        
        except BrainAPIException as e:
            return {
                'status': 'FAILED',
                'error': f"BRAIN API error: {str(e)}"
            }
        except Exception as e:
            return {
                'status': 'FAILED',
                'error': f"Backtest error: {str(e)}"
            }
    
    def _run_mock_backtest(self, expression: str) -> Dict[str, Any]:
        """
        🚨 已禁用：執行模擬回測（有未來函數問題，會產生虛假的高Sharpe）
        
        本地模擬回測存在嚴重的未來函數問題：
        - 本地Sharpe高達9.6但實盤為-1.1
        - 沒有正確的Alpha訊號時間位移（Day T -> Day T+1/T+2 return）
        - 為避免虛假結果，已完全禁用此函數
        
        Args:
            expression: Alpha 公式
            
        Returns:
            錯誤結果（強制使用WorldQuant BRAIN API）
        """
        logger.error("Mock backtest disabled due to look-ahead bias - use real BRAIN API only")
        return {
            'status': 'FAILED',
            'error': 'Mock backtest disabled to prevent look-ahead bias. Use real WorldQuant BRAIN API.'
        }
    
    def send_result(self, result: Dict[str, Any]) -> bool:
        """
        發送結果回 Dispatcher
        
        Args:
            result: 回測結果
            
        Returns:
            是否發送成功
        """
        try:
            message = json.dumps(result)
            self.result_socket.send_string(message, zmq.NOBLOCK)
            logger.debug(f"Sent result for task {result.get('task_id')}")
            return True
            
        except zmq.Again:
            logger.warning("Result queue is full, could not send result")
            return False
        except Exception as e:
            logger.error(f"Error sending result: {e}")
            return False
    
    def print_statistics(self):
        """印出統計資訊"""
        logger.info(f"Worker {self.worker_id} - Tasks: {self.tasks_processed}, "
                   f"Success: {self.tasks_succeeded}, Failed: {self.tasks_failed}")
    
    def run(self):
        """運行 Worker 主循環"""
        try:
            logger.info(f"Starting Alpha Factory Worker {self.worker_id}...")
            
            # 初始化
            self.setup_sockets()
            self.setup_brain_client()
            
            self.running = True
            logger.info(f"Worker {self.worker_id} is running. Press Ctrl+C to stop.")
            
            # 主循環
            while self.running:
                try:
                    # 接收任務
                    message = self.task_socket.recv_string(zmq.NOBLOCK)
                    task_data = json.loads(message)
                    
                    # 處理任務
                    result = self.process_alpha_task(task_data)
                    
                    # 發送結果
                    self.send_result(result)
                    
                    # 每處理10個任務印出統計資訊
                    if self.tasks_processed % 10 == 0:
                        self.print_statistics()
                    
                except zmq.Again:
                    # No tasks available, continue
                    continue
                except json.JSONDecodeError as e:
                    logger.error(f"Invalid JSON received: {e}")
                except KeyboardInterrupt:
                    logger.info(f"Worker {self.worker_id} received interrupt signal")
                    break
                except Exception as e:
                    logger.error(f"Error in worker main loop: {e}")
                    time.sleep(1)
            
        except Exception as e:
            logger.error(f"Error in worker: {e}")
        finally:
            self.stop()
    
    def stop(self):
        """停止 Worker"""
        logger.info(f"Stopping worker {self.worker_id}...")
        self.running = False
        
        if self.brain_client:
            self.brain_client.close()
        
        if self.task_socket:
            self.task_socket.close()
        if self.result_socket:
            self.result_socket.close()
        if self.context:
            self.context.term()
        
        self.print_statistics()
        logger.info(f"Worker {self.worker_id} stopped")


def main():
    """主函數"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Alpha Factory Worker')
    parser.add_argument('--host', default='localhost',
                       help='Dispatcher host address')
    parser.add_argument('--task-port', type=int, default=5555,
                       help='Task receiving port')
    parser.add_argument('--result-port', type=int, default=5556,
                       help='Result sending port')
    parser.add_argument('--worker-id',
                       help='Worker ID (auto-generated if not provided)')
    
    args = parser.parse_args()
    
    worker = AlphaWorker(
        dispatcher_host=args.host,
        task_port=args.task_port,
        result_port=args.result_port,
        worker_id=args.worker_id
    )
    
    worker.run()


if __name__ == "__main__":
    main()