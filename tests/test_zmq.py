"""
ZeroMQ 整合測試腳本
測試 Dispatcher 與 Worker 之間的 ZeroMQ 通訊
"""
import json
import logging
import os
import sys
import time
import threading
import signal
from typing import List, Dict, Any

import zmq

# Add src to Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from dispatcher.main import AlphaDispatcher
from worker.main import AlphaWorker

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class ZMQIntegrationTest:
    """
    ZeroMQ 整合測試類別
    """
    
    def __init__(self, task_port: int = 5557, result_port: int = 5558):
        """
        初始化測試
        
        Args:
            task_port: 測試用任務端口
            result_port: 測試用結果端口
        """
        self.task_port = task_port
        self.result_port = result_port
        self.test_results = {
            'messages_sent': 0,
            'messages_received': 0,
            'test_passed': False,
            'errors': []
        }
        
        # Components
        self.dispatcher = None
        self.worker = None
        self.running = False
    
    def test_basic_zmq_communication(self):
        """測試基本的 ZeroMQ 通訊"""
        logger.info("=" * 60)
        logger.info("Testing basic ZeroMQ communication...")
        logger.info("=" * 60)
        
        context = zmq.Context()
        
        try:
            # Setup test sockets
            sender = context.socket(zmq.PUSH)
            receiver = context.socket(zmq.PULL)
            
            sender.bind(f"tcp://*:{self.task_port}")
            receiver.connect(f"tcp://localhost:{self.task_port}")
            
            time.sleep(0.5)  # Allow connection to establish
            
            # Send test message
            test_message = {"test": "hello", "timestamp": time.time()}
            sender.send_string(json.dumps(test_message))
            logger.info("✓ Test message sent")
            
            # Receive test message
            receiver.setsockopt(zmq.RCVTIMEO, 5000)  # 5 second timeout
            received_data = receiver.recv_string()
            received_message = json.loads(received_data)
            
            logger.info("✓ Test message received")
            
            # Verify message content
            if received_message["test"] == "hello":
                logger.info("✓ Message content verified")
                return True
            else:
                logger.error("✗ Message content mismatch")
                return False
                
        except zmq.Again:
            logger.error("✗ Timeout waiting for message")
            return False
        except Exception as e:
            logger.error(f"✗ ZMQ communication test failed: {e}")
            return False
        finally:
            sender.close()
            receiver.close()
            context.term()
    
    def test_dispatcher_worker_integration(self):
        """測試 Dispatcher 與 Worker 的整合"""
        logger.info("=" * 60)
        logger.info("Testing Dispatcher-Worker integration...")
        logger.info("=" * 60)
        
        try:
            # Create temporary database for testing
            test_db_path = "/tmp/test_alpha_factory.db"
            if os.path.exists(test_db_path):
                os.remove(test_db_path)
            
            # Initialize Dispatcher
            self.dispatcher = AlphaDispatcher(
                task_port=self.task_port,
                result_port=self.result_port,
                db_path=test_db_path
            )
            
            self.dispatcher.initialize_database()
            self.dispatcher.setup_sockets()
            
            # Start dispatcher result listener in background
            self.running = True
            dispatcher_thread = threading.Thread(
                target=self._run_dispatcher_listener
            )
            dispatcher_thread.daemon = True
            dispatcher_thread.start()
            
            # Initialize Worker
            self.worker = AlphaWorker(
                dispatcher_host="localhost",
                task_port=self.task_port,
                result_port=self.result_port,
                worker_id="test_worker"
            )
            
            self.worker.setup_sockets()
            self.worker.setup_brain_client()
            
            # Start worker in background
            worker_thread = threading.Thread(target=self._run_worker)
            worker_thread.daemon = True
            worker_thread.start()
            
            time.sleep(1)  # Allow connections to establish
            
            # Send test tasks
            test_alphas = [
                "close",
                "volume",
                "close / volume"
            ]
            
            logger.info(f"Sending {len(test_alphas)} test tasks...")
            
            for i, alpha in enumerate(test_alphas):
                task_sent = self.dispatcher.send_alpha_task(alpha)
                if task_sent:
                    self.test_results['messages_sent'] += 1
                    logger.info(f"✓ Task {i+1} sent: {alpha}")
                else:
                    self.test_results['errors'].append(f"Failed to send task {i+1}")
            
            # Wait for results
            logger.info("Waiting for worker to process tasks...")
            wait_time = 10  # seconds
            start_time = time.time()
            
            while (time.time() - start_time) < wait_time:
                if self.test_results['messages_received'] >= len(test_alphas):
                    break
                time.sleep(0.5)
            
            # Check results
            logger.info("=" * 60)
            logger.info("TEST RESULTS:")
            logger.info("=" * 60)
            logger.info(f"Tasks sent: {self.test_results['messages_sent']}")
            logger.info(f"Results received: {self.test_results['messages_received']}")
            logger.info(f"Alphas stored: {self.dispatcher.alphas_stored}")
            
            if self.test_results['errors']:
                logger.info("Errors:")
                for error in self.test_results['errors']:
                    logger.info(f"  - {error}")
            
            # Determine if test passed
            expected_tasks = len(test_alphas)
            self.test_results['test_passed'] = (
                self.test_results['messages_sent'] == expected_tasks and
                self.test_results['messages_received'] == expected_tasks and
                len(self.test_results['errors']) == 0
            )
            
            if self.test_results['test_passed']:
                logger.info("✓ Integration test PASSED")
            else:
                logger.info("✗ Integration test FAILED")
            
            return self.test_results['test_passed']
            
        except Exception as e:
            logger.error(f"Integration test error: {e}")
            self.test_results['errors'].append(str(e))
            return False
        finally:
            self._cleanup()
    
    def _run_dispatcher_listener(self):
        """運行 Dispatcher 結果監聽器"""
        while self.running:
            try:
                # 接收結果
                message = self.dispatcher.result_socket.recv_string(zmq.NOBLOCK)
                result_data = json.loads(message)
                
                self.test_results['messages_received'] += 1
                logger.info(f"✓ Received result for task: {result_data.get('task_id')}")
                
                # 處理結果
                self.dispatcher.process_result(result_data)
                
            except zmq.Again:
                time.sleep(0.1)
            except Exception as e:
                logger.error(f"Error in dispatcher listener: {e}")
                self.test_results['errors'].append(f"Dispatcher error: {str(e)}")
                break
    
    def _run_worker(self):
        """運行 Worker"""
        try:
            processed = 0
            max_tasks = 10  # Safety limit
            
            while self.running and processed < max_tasks:
                try:
                    # 接收任務
                    message = self.worker.task_socket.recv_string(zmq.NOBLOCK)
                    task_data = json.loads(message)
                    
                    logger.info(f"✓ Worker received task: {task_data.get('id')}")
                    
                    # 處理任務
                    result = self.worker.process_alpha_task(task_data)
                    
                    # 發送結果
                    self.worker.send_result(result)
                    
                    processed += 1
                    
                except zmq.Again:
                    time.sleep(0.1)
                except Exception as e:
                    logger.error(f"Worker error: {e}")
                    self.test_results['errors'].append(f"Worker error: {str(e)}")
                    break
                    
        except Exception as e:
            logger.error(f"Error in worker thread: {e}")
            self.test_results['errors'].append(f"Worker thread error: {str(e)}")
    
    def _cleanup(self):
        """清理資源"""
        logger.info("Cleaning up test resources...")
        self.running = False
        
        if self.dispatcher:
            self.dispatcher.stop()
        if self.worker:
            self.worker.stop()
        
        time.sleep(0.5)  # Allow cleanup to complete
    
    def run_all_tests(self) -> bool:
        """運行所有測試"""
        logger.info("Starting ZeroMQ Integration Tests...")
        
        all_passed = True
        
        # Test 1: Basic ZMQ Communication
        try:
            basic_test_passed = self.test_basic_zmq_communication()
            if not basic_test_passed:
                all_passed = False
        except Exception as e:
            logger.error(f"Basic ZMQ test failed with exception: {e}")
            all_passed = False
        
        # Test 2: Dispatcher-Worker Integration
        try:
            integration_test_passed = self.test_dispatcher_worker_integration()
            if not integration_test_passed:
                all_passed = False
        except Exception as e:
            logger.error(f"Integration test failed with exception: {e}")
            all_passed = False
        
        # Final results
        logger.info("=" * 60)
        if all_passed:
            logger.info("🎉 ALL TESTS PASSED!")
            logger.info("ZeroMQ communication is working correctly.")
        else:
            logger.info("❌ SOME TESTS FAILED!")
            logger.info("Please check the error messages above.")
        logger.info("=" * 60)
        
        return all_passed


def main():
    """主函數"""
    import argparse
    
    parser = argparse.ArgumentParser(description='ZeroMQ Integration Tests')
    parser.add_argument('--task-port', type=int, default=5557,
                       help='Task port for testing (default: 5557)')
    parser.add_argument('--result-port', type=int, default=5558,
                       help='Result port for testing (default: 5558)')
    
    args = parser.parse_args()
    
    # Handle Ctrl+C gracefully
    def signal_handler(signum, frame):
        logger.info("Test interrupted by user")
        sys.exit(1)
    
    signal.signal(signal.SIGINT, signal_handler)
    
    # Run tests
    test_runner = ZMQIntegrationTest(
        task_port=args.task_port,
        result_port=args.result_port
    )
    
    success = test_runner.run_all_tests()
    
    # Exit with appropriate code
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()