import os
import requests
import logging
import time
from typing import Dict, Any, Optional, Tuple
from urllib.parse import urlparse

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class BypassScraper:
    """
    Handles website access bypassing with cache detection and ScraperAPI integration.
    """
    
    def __init__(self):
        self.scraperapi_key = os.getenv('SCRAPERAPI_API_KEY')
        self.scraperapi_url = 'http://api.scraperapi.com'
        self.timeout = 10
        self.max_retries = 3
    
    def _is_cached_response(self, response: requests.Response, url: str) -> bool:
        """
        Detect if response indicates caching issues (403, 429, cache headers).
        
        Args:
            response: HTTP response object
            url: The URL that was accessed
            
        Returns:
            True if caching/blocking is detected
        """
        # Check for blocking status codes
        if response.status_code in [403, 429, 503]:
            logger.warning(f"Blocking detected for {url}: Status {response.status_code}")
            return True
        
        # Check cache control headers indicating aggressive caching
        cache_control = response.headers.get('Cache-Control', '').lower()
        if 'private' in cache_control and 'max-age' in cache_control:
            logger.warning(f"Aggressive cache detected for {url}")
            return True
        
        # Check for cloudflare/similar protection
        server = response.headers.get('Server', '').lower()
        if 'cloudflare' in server or 'amazon' in server:
            logger.info(f"Protected server detected for {url}: {server}")
            return False  # These aren't caching issues, but may need bypass
        
        return False
    
    def _detect_accessibility(self, url: str) -> Tuple[bool, str]:
        """
        Check if a URL is currently accessible with HTTPS.
        
        Args:
            url: URL to check
            
        Returns:
            Tuple of (is_accessible, status_message)
        """
        try:
            # Ensure HTTPS
            if not url.startswith(('http://', 'https://')):
                url = 'https://' + url
            elif url.startswith('http://'):
                url = url.replace('http://', 'https://', 1)
            
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            }
            
            response = requests.head(url, timeout=self.timeout, headers=headers, allow_redirects=True)
            
            if response.status_code == 200:
                logger.info(f"✓ {url} is accessible (Status: {response.status_code})")
                return True, "Accessible"
            elif response.status_code in [403, 429, 503]:
                logger.warning(f"✗ {url} blocked/cached (Status: {response.status_code})")
                return False, f"Blocked - Status {response.status_code}"
            else:
                logger.warning(f"✗ {url} returned {response.status_code}")
                return False, f"Status {response.status_code}"
                
        except requests.exceptions.Timeout:
            logger.warning(f"✗ {url} timed out")
            return False, "Timeout"
        except requests.exceptions.ConnectionError:
            logger.warning(f"✗ {url} connection error")
            return False, "Connection Error"
        except Exception as e:
            logger.warning(f"✗ {url} error: {str(e)}")
            return False, f"Error: {str(e)}"
    
    def bypass_with_scraperapi(self, url: str) -> Optional[Dict[str, Any]]:
        """
        Attempt to bypass cache/blocking using ScraperAPI.
        
        Args:
            url: URL to fetch
            
        Returns:
            Dictionary with 'success', 'content', 'status_code', 'message' keys
        """
        if not self.scraperapi_key:
            logger.error("SCRAPERAPI_KEY not configured")
            return {
                'success': False,
                'message': 'ScraperAPI key not configured',
                'content': None,
                'status_code': None
            }
        
        try:
            # Ensure HTTPS
            if not url.startswith(('http://', 'https://')):
                url = 'https://' + url
            elif url.startswith('http://'):
                url = url.replace('http://', 'https://', 1)
            
            logger.info(f"Attempting ScraperAPI bypass for {url}")
            
            payload = {
                'api_key': self.scraperapi_key,
                'url': url,
                'render': 'false'
            }
            
            response = requests.get(self.scraperapi_url, params=payload, timeout=30)
            
            if response.status_code == 200:
                logger.info(f"✓ ScraperAPI succeeded for {url}")
                return {
                    'success': True,
                    'content': response.text,
                    'status_code': 200,
                    'message': 'Successfully bypassed with ScraperAPI'
                }
            else:
                logger.warning(f"ScraperAPI returned {response.status_code} for {url}")
                return {
                    'success': False,
                    'message': f'ScraperAPI returned status {response.status_code}',
                    'content': None,
                    'status_code': response.status_code
                }
                
        except requests.exceptions.Timeout:
            logger.warning(f"ScraperAPI timeout for {url}")
            return {
                'success': False,
                'message': 'ScraperAPI timeout',
                'content': None,
                'status_code': None
            }
        except Exception as e:
            logger.error(f"ScraperAPI error for {url}: {str(e)}")
            return {
                'success': False,
                'message': f'ScraperAPI error: {str(e)}',
                'content': None,
                'status_code': None
            }
    
    def fetch_url_with_bypass(self, url: str) -> Dict[str, Any]:
        """
        Attempt to fetch URL with automatic bypass strategies.
        
        1. Try direct HTTPS fetch
        2. If cached/blocked, try ScraperAPI
        3. If both fail, return status for manual bypass
        
        Args:
            url: URL to fetch
            
        Returns:
            Dictionary with fetch results and bypass status
        """
        # Ensure HTTPS
        if not url.startswith(('http://', 'https://')):
            url = 'https://' + url
        elif url.startswith('http://'):
            url = url.replace('http://', 'https://', 1)
        
        logger.info(f"Fetching {url} with bypass logic")
        
        # Step 1: Check accessibility
        is_accessible, accessibility_msg = self._detect_accessibility(url)
        
        if is_accessible:
            logger.info(f"Direct access successful for {url}")
            return {
                'success': True,
                'url': url,
                'method': 'direct_https',
                'message': 'Successfully accessed directly via HTTPS',
                'needs_manual_bypass': False,
                'accessibility_status': 'Accessible'
            }
        
        logger.warning(f"Direct access failed for {url}: {accessibility_msg}")
        
        # Step 2: Try ScraperAPI
        if self.scraperapi_key:
            logger.info(f"Attempting ScraperAPI for {url}")
            scraper_result = self.bypass_with_scraperapi(url)
            
            if scraper_result.get('success'):
                logger.info(f"ScraperAPI successful for {url}")
                return {
                    'success': True,
                    'url': url,
                    'method': 'scraperapi',
                    'message': 'Successfully accessed via ScraperAPI',
                    'needs_manual_bypass': False,
                    'content_preview': scraper_result.get('content', '')[:200],
                    'accessibility_status': 'Accessible via ScraperAPI'
                }
            else:
                logger.warning(f"ScraperAPI failed: {scraper_result.get('message')}")
        
        # Step 3: Manual bypass needed
        logger.warning(f"Automatic bypass failed for {url}, manual intervention needed")
        return {
            'success': False,
            'url': url,
            'method': 'manual_bypass_required',
            'message': f'Automatic access failed: {accessibility_msg}. Manual bypass required.',
            'needs_manual_bypass': True,
            'accessibility_status': accessibility_msg
        }
    
    def poll_accessibility(self, url: str, max_attempts: int = 60, interval: int = 5) -> Tuple[bool, str]:
        """
        Poll URL for accessibility after manual cache clearing.
        
        Args:
            url: URL to poll
            max_attempts: Maximum number of polling attempts (default 60 = 5 minutes)
            interval: Seconds between attempts (default 5)
            
        Returns:
            Tuple of (is_accessible, final_status)
        """
        logger.info(f"Starting accessibility polling for {url}")
        
        for attempt in range(1, max_attempts + 1):
            is_accessible, status_msg = self._detect_accessibility(url)
            
            if is_accessible:
                logger.info(f"✓ {url} is now accessible after {attempt} attempts")
                return True, f"Accessible after {attempt * interval}s"
            
            remaining = max_attempts - attempt
            if remaining > 0:
                logger.info(f"Attempt {attempt}/{max_attempts}: {status_msg}. Retrying in {interval}s...")
                time.sleep(interval)
        
        logger.error(f"✗ {url} remained inaccessible after {max_attempts} polling attempts")
        return False, f"Still inaccessible after {max_attempts * interval}s"


bypass_scraper = BypassScraper()
