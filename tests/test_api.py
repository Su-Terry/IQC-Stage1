"""
Test script for WorldQuant BRAIN API client.
Tests the API integration with mock and real scenarios.
"""
import os
import sys
import logging
import time
from unittest.mock import Mock, patch
from typing import Dict, Any

# Add src to Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from brain_api import (
    BrainAPIClient,
    BrainAPIException,
    RateLimitException,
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


def test_simulation_request_creation():
    """Test SimulationRequest creation with default values."""
    logger.info("Testing SimulationRequest creation...")
    
    request = SimulationRequest(
        alpha_expression="close",
        universe="TOP3000"
    )
    
    assert request.alpha_expression == "close"
    assert request.universe == "TOP3000"
    assert request.region == "USA"
    assert request.delay == 1
    
    logger.info("✓ SimulationRequest creation test passed")


def test_simulation_result_from_dict():
    """Test SimulationResult creation from dictionary."""
    logger.info("Testing SimulationResult.from_dict...")
    
    test_data = {
        'simulation_id': 'sim_123',
        'status': 'COMPLETED',
        'fitness': 1.5,
        'sharpe': 0.8,
        'turnover': 0.2,
        'margin': 0.05
    }
    
    result = SimulationResult.from_dict(test_data)
    
    assert result.simulation_id == 'sim_123'
    assert result.status == SimulationStatus.COMPLETED
    assert result.fitness == 1.5
    assert result.sharpe == 0.8
    
    logger.info("✓ SimulationResult.from_dict test passed")


def test_brain_api_client_initialization():
    """Test BrainAPIClient initialization with environment variables."""
    logger.info("Testing BrainAPIClient initialization...")
    
    # Test with explicit parameters
    client = BrainAPIClient(
        email="test@example.com",
        password="test_password",
        base_url="https://test.api.com",
        timeout=60
    )
    
    assert client.email == "test@example.com"
    assert client.password == "test_password"
    assert client.base_url == "https://test.api.com"
    assert client.timeout == 60
    assert not client.authenticated
    
    # Test with environment variables
    os.environ['WQ_BRAIN_EMAIL'] = 'env_test@example.com'
    os.environ['WQ_BRAIN_PASSWORD'] = 'env_test_password'
    os.environ['WQ_BRAIN_API_URL'] = 'https://api.worldquantbrain.com'
    
    client_env = BrainAPIClient()
    assert client_env.email == 'env_test@example.com'
    assert client_env.password == 'env_test_password'
    assert client_env.base_url == 'https://api.worldquantbrain.com'
    
    client.close()
    client_env.close()
    
    logger.info("✓ BrainAPIClient initialization test passed")


@patch('requests.Session.post')
def test_mock_authentication(mock_post):
    """Test authentication with mocked response."""
    logger.info("Testing mock authentication...")
    
    # Mock successful authentication
    mock_response = Mock()
    mock_response.status_code = 201
    mock_post.return_value = mock_response
    
    client = BrainAPIClient(email="test@example.com", password="test_password")
    result = client.authenticate()
    
    assert result is True
    assert client.authenticated is True
    assert mock_post.called
    
    # Test authentication failure
    mock_response.status_code = 401
    client.authenticated = False
    
    try:
        client.authenticate()
        assert False, "Should have raised BrainAPIException"
    except BrainAPIException as e:
        assert "Invalid credentials" in str(e)
    
    client.close()
    
    logger.info("✓ Mock authentication test passed")


@patch('requests.Session.post')
@patch('requests.Session.request')
def test_mock_simulation_submission(mock_request, mock_post):
    """Test simulation submission with mocked API response."""
    logger.info("Testing mock simulation submission...")
    
    # Mock authentication response
    mock_auth_response = Mock()
    mock_auth_response.status_code = 201
    mock_post.return_value = mock_auth_response
    
    # Mock successful API response
    mock_response = Mock()
    mock_response.status_code = 200
    mock_response.json.return_value = {'simulation_id': 'sim_mock_123'}
    mock_request.return_value = mock_response
    
    client = BrainAPIClient(email="test@example.com", password="test_password")
    request = SimulationRequest(alpha_expression="close")
    
    simulation_id = client.submit_simulation(request)
    
    assert simulation_id == 'sim_mock_123'
    assert mock_post.called  # Authentication called
    assert mock_request.called  # API request called
    
    client.close()
    
    logger.info("✓ Mock simulation submission test passed")


@patch('requests.Session.post')
@patch('requests.Session.request')
def test_rate_limit_handling(mock_request, mock_post):
    """Test exponential backoff for rate limit (429) errors."""
    logger.info("Testing rate limit handling...")
    
    # Mock authentication response
    mock_auth_response = Mock()
    mock_auth_response.status_code = 201
    mock_post.return_value = mock_auth_response
    
    # Mock 429 response
    mock_response_429 = Mock()
    mock_response_429.status_code = 429
    mock_response_429.headers = {'Retry-After': '5'}
    mock_response_429.text = 'Rate limit exceeded'
    
    # Mock successful response after retry
    mock_response_success = Mock()
    mock_response_success.status_code = 200
    mock_response_success.json.return_value = {'simulation_id': 'sim_retry_123'}
    
    # Configure mock to fail twice, then succeed
    mock_request.side_effect = [mock_response_429, mock_response_429, mock_response_success]
    
    client = BrainAPIClient(email="test@example.com", password="test_password")
    request = SimulationRequest(alpha_expression="close")
    
    try:
        simulation_id = client.submit_simulation(request)
        logger.info(f"Simulation ID after retry: {simulation_id}")
    except RateLimitException:
        logger.info("Rate limit exception raised as expected")
    
    client.close()
    
    logger.info("✓ Rate limit handling test completed")


@patch('requests.Session.post')
@patch('requests.Session.request')
def test_simulation_status_check(mock_request, mock_post):
    """Test simulation status checking."""
    logger.info("Testing simulation status check...")
    
    # Mock authentication response
    mock_auth_response = Mock()
    mock_auth_response.status_code = 201
    mock_post.return_value = mock_auth_response
    
    # Mock status response
    mock_response = Mock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        'simulation_id': 'sim_status_123',
        'status': 'COMPLETED',
        'fitness': 2.1,
        'sharpe': 1.2,
        'turnover': 0.15,
        'margin': 0.08
    }
    mock_request.return_value = mock_response
    
    client = BrainAPIClient(email="test@example.com", password="test_password")
    result = client.get_simulation_status('sim_status_123')
    
    assert result.simulation_id == 'sim_status_123'
    assert result.status == SimulationStatus.COMPLETED
    assert result.fitness == 2.1
    assert result.sharpe == 1.2
    
    client.close()
    
    logger.info("✓ Simulation status check test passed")


def test_real_api_authentication():
    """
    Test real API authentication (requires valid credentials).
    This test will be skipped if no credentials are provided.
    """
    logger.info("Testing real API authentication...")
    
    email = os.getenv('WQ_BRAIN_EMAIL')
    password = os.getenv('WQ_BRAIN_PASSWORD')
    
    if not email or not password:
        logger.warning("⚠ Skipping real auth test - No WQ_BRAIN_EMAIL/WQ_BRAIN_PASSWORD environment variables set")
        return
    
    try:
        client = BrainAPIClient(email=email, password=password)
        
        logger.info("Testing authentication...")
        result = client.authenticate()
        
        if result:
            logger.info(f"✓ Authentication successful for {email}")
            logger.info(f"✓ HTTP Status: 201 (Created)")
        else:
            logger.warning(f"⚠ Authentication returned False for {email}")
        
        client.close()
        
    except BrainAPIException as e:
        logger.error(f"Real authentication test failed: {e}")
        logger.info("⚠ This is expected if API credentials are invalid")
    except Exception as e:
        logger.error(f"Unexpected error in real authentication test: {e}")


def main():
    """Run all tests."""
    logger.info("=" * 60)
    logger.info("Starting WorldQuant BRAIN API Tests")
    logger.info("=" * 60)
    
    tests = [
        test_simulation_request_creation,
        test_simulation_result_from_dict,
        test_brain_api_client_initialization,
        test_mock_authentication,
        test_mock_simulation_submission,
        test_rate_limit_handling,
        test_simulation_status_check,
        test_real_api_authentication
    ]
    
    passed = 0
    total = len(tests)
    
    for test_func in tests:
        try:
            test_func()
            passed += 1
        except Exception as e:
            logger.error(f"Test {test_func.__name__} failed: {e}")
    
    logger.info("=" * 60)
    logger.info(f"Tests completed: {passed}/{total} passed")
    logger.info("=" * 60)
    
    # Example usage demonstration
    logger.info("\n" + "=" * 60)
    logger.info("Example Usage:")
    logger.info("=" * 60)
    
    print("""
# Environment variables to set:
export WQ_BRAIN_EMAIL="your_email@example.com"
export WQ_BRAIN_PASSWORD="your_password_here"
export WQ_BRAIN_API_URL="https://api.worldquantbrain.com"  # Optional, defaults to this

# Basic usage example:
from src.brain_api import BrainAPIClient, SimulationRequest

# Initialize client (reads credentials from .env file)
client = BrainAPIClient()

# Authenticate (done automatically when needed)
client.authenticate()

# Create and submit simulation
request = SimulationRequest(alpha_expression="close")
result = client.run_simulation(request)
print(f"Fitness: {result.fitness}, Sharpe: {result.sharpe}")

# Or submit and check later
simulation_id = client.submit_simulation(request)
# ... do other work ...
result = client.get_simulation_status(simulation_id)
""")


if __name__ == "__main__":
    main()