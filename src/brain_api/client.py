"""
WorldQuant BRAIN API client with exponential backoff retry mechanism.
"""
import asyncio
import json
import logging
import os
import time
from typing import Dict, Optional, Any
from dataclasses import dataclass
from enum import Enum

import requests
from requests.auth import HTTPBasicAuth
from dotenv import load_dotenv
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    before_sleep_log
)

logger = logging.getLogger(__name__)


class SimulationStatus(Enum):
    """Simulation status enumeration."""
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    TIMEOUT = "TIMEOUT"


@dataclass
class SimulationRequest:
    """Simulation request data structure."""
    alpha_expression: str
    universe: str = "TOP3000"
    start_date: str = "2020-01-01"
    end_date: str = "2023-12-31"
    region: str = "USA"
    delay: int = 1
    truncation: float = 0.01
    neutralization: str = "SUBINDUSTRY"
    pasteurization: str = "ON"
    nan_handling: str = "OFF"


@dataclass 
class SimulationResult:
    """Simulation result data structure."""
    simulation_id: str
    status: SimulationStatus
    fitness: Optional[float] = None
    sharpe: Optional[float] = None
    turnover: Optional[float] = None
    margin: Optional[float] = None
    pnl: Optional[float] = None
    drawdown: Optional[float] = None
    error_message: Optional[str] = None
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'SimulationResult':
        """Create SimulationResult from dictionary."""
        return cls(
            simulation_id=data.get('simulation_id', ''),
            status=SimulationStatus(data.get('status', 'PENDING')),
            fitness=data.get('fitness'),
            sharpe=data.get('sharpe'),
            turnover=data.get('turnover'),
            margin=data.get('margin'),
            pnl=data.get('pnl'),
            drawdown=data.get('drawdown'),
            error_message=data.get('error_message')
        )


class BrainAPIException(Exception):
    """Custom exception for BRAIN API errors."""
    pass


class RateLimitException(BrainAPIException):
    """Exception for rate limit (429) errors."""
    pass


class BrainAPIClient:
    """
    WorldQuant BRAIN API client with authentication and automatic retry.
    
    Handles login authentication, HTTP 429 (Too Many Requests) and network 
    timeout errors with exponential backoff retry mechanism.
    """
    
    def __init__(
        self,
        email: Optional[str] = None,
        password: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout: int = 30,
        max_retries: int = 5
    ):
        """
        Initialize BRAIN API client.
        
        Args:
            email: WorldQuant BRAIN email (from env var if None)
            password: WorldQuant BRAIN password (from env var if None)
            base_url: API base URL (from env var if None)
            timeout: Request timeout in seconds
            max_retries: Maximum number of retry attempts
        """
        # Load environment variables
        load_dotenv()
        
        self.email = email or os.getenv('WQ_BRAIN_EMAIL')
        self.password = password or os.getenv('WQ_BRAIN_PASSWORD')
        self.base_url = base_url or os.getenv('WQ_BRAIN_API_URL', 'https://api.worldquantbrain.com')
        self.timeout = timeout
        self.max_retries = max_retries
        self.authenticated = False
        
        if not self.email or not self.password:
            logger.warning("BRAIN credentials not provided. Authentication will fail.")
            
        self.session = requests.Session()
        self.session.headers.update({
            'Content-Type': 'application/json',
            'User-Agent': 'AlphaFactory/1.0'
        })
    
    @retry(
        retry=retry_if_exception_type((RateLimitException, requests.exceptions.Timeout, requests.exceptions.ConnectionError)),
        wait=wait_exponential(multiplier=1, min=4, max=60),
        stop=stop_after_attempt(5),
        before_sleep=before_sleep_log(logger, logging.INFO),
        reraise=True
    )
    def _make_request(
        self,
        method: str,
        endpoint: str,
        data: Optional[Dict[str, Any]] = None,
        params: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Make HTTP request with exponential backoff retry.
        
        Args:
            method: HTTP method (GET, POST, etc.)
            endpoint: API endpoint
            data: Request body data
            params: Query parameters
            
        Returns:
            Response JSON data
            
        Raises:
            RateLimitException: For HTTP 429 errors
            BrainAPIException: For other API errors
        """
        url = f"{self.base_url.rstrip('/')}/{endpoint.lstrip('/')}"
        
        try:
            response = self.session.request(
                method=method,
                url=url,
                json=data,
                params=params,
                timeout=self.timeout
            )
            
            if response.status_code == 429:
                retry_after = response.headers.get('Retry-After', '60')
                logger.warning(f"Rate limit exceeded. Retry after {retry_after} seconds")
                raise RateLimitException(f"Rate limit exceeded (HTTP 429)")
                
            elif response.status_code >= 400:
                error_msg = f"API request failed with status {response.status_code}: {response.text}"
                logger.error(error_msg)
                raise BrainAPIException(error_msg)
                
            return response.json()
            
        except requests.exceptions.Timeout as e:
            logger.warning(f"Request timeout: {e}")
            raise
        except requests.exceptions.ConnectionError as e:
            logger.warning(f"Connection error: {e}")
            raise
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON response: {e}")
            raise BrainAPIException(f"Invalid JSON response: {e}")
    
    @retry(
        retry=retry_if_exception_type((RateLimitException, requests.exceptions.Timeout, requests.exceptions.ConnectionError)),
        wait=wait_exponential(multiplier=1, min=4, max=60),
        stop=stop_after_attempt(5),
        before_sleep=before_sleep_log(logger, logging.INFO),
        reraise=True
    )
    def authenticate(self) -> bool:
        """
        Authenticate with WorldQuant BRAIN API using email/password.
        
        Returns:
            True if authentication successful, False otherwise
            
        Raises:
            BrainAPIException: If authentication fails
        """
        if not self.email or not self.password:
            raise BrainAPIException("Email and password are required for authentication")
            
        logger.info(f"Authenticating with WorldQuant BRAIN API as {self.email}")
        
        auth_url = f"{self.base_url.rstrip('/')}/authentication"
        
        try:
            response = self.session.post(
                auth_url,
                auth=HTTPBasicAuth(self.email, self.password),
                timeout=self.timeout
            )
            
            if response.status_code == 429:
                retry_after = response.headers.get('Retry-After', '60')
                logger.warning(f"Rate limit exceeded during authentication. Retry after {retry_after} seconds")
                raise RateLimitException(f"Authentication rate limit exceeded (HTTP 429)")
                
            elif response.status_code == 201:
                logger.info("Authentication successful")
                self.authenticated = True
                return True
                
            elif response.status_code == 401:
                error_msg = "Authentication failed: Invalid credentials"
                logger.error(error_msg)
                raise BrainAPIException(error_msg)
                
            else:
                error_msg = f"Authentication failed with status {response.status_code}: {response.text}"
                logger.error(error_msg)
                raise BrainAPIException(error_msg)
                
        except requests.exceptions.Timeout as e:
            logger.warning(f"Authentication timeout: {e}")
            raise
        except requests.exceptions.ConnectionError as e:
            logger.warning(f"Authentication connection error: {e}")
            raise
    
    def ensure_authenticated(self):
        """Ensure client is authenticated, authenticate if not."""
        if not self.authenticated:
            self.authenticate()
    
    def submit_simulation(self, request: SimulationRequest) -> str:
        """
        Submit a simulation request to BRAIN API.
        
        Args:
            request: Simulation request parameters
            
        Returns:
            Simulation ID string
            
        Raises:
            BrainAPIException: If submission fails
        """
        self.ensure_authenticated()
        logger.info(f"Submitting simulation for alpha: {request.alpha_expression[:50]}...")
        
        payload = {
            'type': 'SIMULATION',
            'settings': {
                'alpha': request.alpha_expression,
                'universe': request.universe,
                'start_date': request.start_date,
                'end_date': request.end_date,
                'region': request.region,
                'delay': request.delay,
                'truncation': request.truncation,
                'neutralization': request.neutralization,
                'pasteurization': request.pasteurization,
                'nan_handling': request.nan_handling
            }
        }
        
        response_data = self._make_request('POST', '/v1/simulations', data=payload)
        simulation_id = response_data.get('simulation_id')
        
        if not simulation_id:
            raise BrainAPIException("No simulation ID returned from API")
            
        logger.info(f"Simulation submitted successfully. ID: {simulation_id}")
        return simulation_id
    
    def get_simulation_status(self, simulation_id: str) -> SimulationResult:
        """
        Get simulation status and results.
        
        Args:
            simulation_id: Simulation ID to check
            
        Returns:
            SimulationResult object with current status and metrics
        """
        self.ensure_authenticated()
        logger.debug(f"Checking status for simulation: {simulation_id}")
        
        response_data = self._make_request('GET', f'/v1/simulations/{simulation_id}')
        return SimulationResult.from_dict(response_data)
    
    def wait_for_completion(
        self,
        simulation_id: str,
        polling_interval: int = 10,
        max_wait_time: int = 600
    ) -> SimulationResult:
        """
        Wait for simulation completion with polling.
        
        Args:
            simulation_id: Simulation ID to monitor
            polling_interval: Seconds between status checks
            max_wait_time: Maximum time to wait in seconds
            
        Returns:
            Final SimulationResult
            
        Raises:
            BrainAPIException: If simulation fails or times out
        """
        start_time = time.time()
        logger.info(f"Waiting for simulation {simulation_id} to complete...")
        
        while time.time() - start_time < max_wait_time:
            result = self.get_simulation_status(simulation_id)
            
            if result.status in [SimulationStatus.COMPLETED, SimulationStatus.FAILED]:
                logger.info(f"Simulation {simulation_id} finished with status: {result.status.value}")
                return result
            
            logger.debug(f"Simulation {simulation_id} status: {result.status.value}")
            time.sleep(polling_interval)
        
        logger.error(f"Simulation {simulation_id} timed out after {max_wait_time} seconds")
        raise BrainAPIException(f"Simulation timeout after {max_wait_time} seconds")
    
    def run_simulation(self, request: SimulationRequest) -> SimulationResult:
        """
        Submit simulation and wait for completion.
        
        Args:
            request: Simulation request parameters
            
        Returns:
            Final SimulationResult with metrics
        """
        simulation_id = self.submit_simulation(request)
        return self.wait_for_completion(simulation_id)
    
    def close(self):
        """Close the HTTP session."""
        self.session.close()