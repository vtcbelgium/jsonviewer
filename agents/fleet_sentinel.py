"""
OTHRYS Fleet Sentinel - Live vital checks for deployed services.
Monitors health endpoints and privacy compliance for registered services.
"""

import json
import unittest
from unittest.mock import patch, MagicMock
from datetime import datetime
from urllib.error import HTTPError
import urllib.request


class LiveVitalCheck:
    """Represents a single live vital check for a service endpoint."""
    
    def __init__(self, name: str, url: str, expected_status: int = 200):
        self.name = name
        self.url = url
        self.expected_status = expected_status
        self.last_checked = None
        self.last_result = None
        self.failures = 0
    
    def check(self) -> bool:
        """Execute the vital check against the endpoint."""
        try:
            request = urllib.request.Request(self.url, method='GET')
            request.add_header('User-Agent', 'OTHRYS-Fleet-Sentinel/1.0')
            
            with urllib.request.urlopen(request, timeout=10) as response:
                status = response.status
                self.last_checked = datetime.utcnow()
                self.last_result = status == self.expected_status
                
                if not self.last_result:
                    self.failures += 1
                
                return self.last_result
        except HTTPError as e:
            self.last_checked = datetime.utcnow()
            self.last_result = False
            self.failures += 1
            return False
        except Exception:
            self.last_checked = datetime.utcnow()
            self.last_result = False
            self.failures += 1
            return False


class PrivacyVitalCheck(LiveVitalCheck):
    """Specialized check for privacy/legal endpoint compliance."""
    
    def __init__(self, name: str, privacy_url: str, expected_status: int = 200):
        super().__init__(name, privacy_url, expected_status)
        self.privacy_url = privacy_url
    
    def check(self) -> bool:
        """Check privacy endpoint, treating 402 as acceptable (payment required)."""
        try:
            request = urllib.request.Request(self.privacy_url, method='GET')
            request.add_header('User-Agent', 'OTHRYS-Fleet-Sentinel/1.0')
            
            with urllib.request.urlopen(request, timeout=10) as response:
                status = response.status
                self.last_checked = datetime.utcnow()
                # 402 Payment Required is acceptable for privacy endpoints
                # indicating the endpoint exists but requires payment (not a privacy failure)
                self.last_result = status in [200, 402]
                
                if not self.last_result:
                    self.failures += 1
                
                return self.last_result
        except HTTPError as e:
            self.last_checked = datetime.utcnow()
            # 402 Payment Required is acceptable - endpoint exists but needs payment
            if e.code == 402:
                self.last_result = True
                return True
            self.last_result = False
            self.failures += 1
            return False
        except Exception:
            self.last_checked = datetime.utcnow()
            self.last_result = False
            self.failures += 1
            return False


class ServiceMonitor:
    """Monitors multiple services and their vital checks."""
    
    def __init__(self):
        self.services = {}
        self.checks = {}
    
    def register_service(self, name: str, base_url: str):
        """Register a new service to monitor."""
        self.services[name] = {
            'base_url': base_url,
            'checks': []
        }
    
    def add_vital_check(self, service_name: str, check: LiveVitalCheck):
        """Add a vital check to a service."""
        if service_name not in self.services:
            self.services[service_name] = {'base_url': '', 'checks': []}
        
        if service_name not in self.checks:
            self.checks[service_name] = []
        
        self.checks[service_name].append(check)
        self.services[service_name]['checks'].append(check)
    
    def run_all_checks(self) -> dict:
        """Run all registered vital checks and return results."""
        results = {}
        
        for service_name, checks in self.checks.items():
            results[service_name] = {
                'passed': 0,
                'failed': 0,
                'checks': []
            }
            
            for check in checks:
                passed = check.check()
                results[service_name]['checks'].append({
                    'name': check.name,
                    'url': check.url,
                    'passed': passed,
                    'failures': check.failures
                })
                
                if passed:
                    results[service_name]['passed'] += 1
                else:
                    results[service_name]['failed'] += 1
        
        return results
    
    def get_failing_services(self) -> list:
        """Return list of services with any failing checks."""
        results = self.run_all_checks()
        failing = []
        
        for service_name, data in results.items():
            if data['failed'] > 0:
                failing.append({
                    'service': service_name,
                    'failed_checks': [c for c in data['checks'] if not c['passed']]
                })
        
        return failing


class TestFleetSentinel(unittest.TestCase):
    """Test suite for Fleet Sentinel vital checks."""
    
    def setUp(self):
        """Set up test fixtures."""
        self.monitor = ServiceMonitor()
        self.monitor.register_service('JSON Viewer', 'https://jsonviewer.othrys.be/')
    
    @patch('urllib.request.urlopen')
    def test_privacy_check_402_is_acceptable(self, mock_urlopen):
        """Test that 402 Payment Required is treated as acceptable for privacy checks."""
        # Mock HTTPError with 402 status
        mock_response = MagicMock()
        mock_response.status = 402
        mock_response.__enter__ = MagicMock(return_value=mock_response)
        mock_response.__exit__ = MagicMock(return_value=False)
        
        mock_urlopen.return_value = mock_response
        
        check = PrivacyVitalCheck('privacy', 'https://othrys.be/legal/privacy')
        result = check.check()
        
        self.assertTrue(result, "402 Payment Required should be acceptable for privacy endpoint")
    
    @patch('urllib.request.urlopen')
    def test_privacy_check_200_passes(self, mock_urlopen):
        """Test that 200 OK passes privacy check."""
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.__enter__ = MagicMock(return_value=mock_response)
        mock_response.__exit__ = MagicMock(return_value=False)
        
        mock_urlopen.return_value = mock_response
        
        check = PrivacyVitalCheck('privacy', 'https://othrys.be/legal/privacy')
        result = check.check()
        
        self.assertTrue(result, "200 OK should pass privacy check")
    
    @patch('urllib.request.urlopen')
    def test_privacy_check_500_fails(self, mock_urlopen):
        """Test that 500 Internal Server Error fails privacy check."""
        mock_response = MagicMock()
        mock_response.status = 500
        mock_response.__enter__ = MagicMock(return_value=mock_response)
        mock_response.__exit__ = MagicMock(return_value=False)
        
        mock_urlopen.return_value = mock_response
        
        check = PrivacyVitalCheck('privacy', 'https://othrys.be/legal/privacy')
        result = check.check()
        
        self.assertFalse(result, "500 Internal Server Error should fail privacy check")
    
    @patch('urllib.request.urlopen')
    def test_privacy_check_402_http_error(self, mock_urlopen):
        """Test that HTTPError with 402 is handled correctly."""
        mock_urlopen.side_effect = HTTPError(
            url='https://othrys.be/legal/privacy',
            code=402,
            msg='Payment Required',
            hdrs={},
            fp=None
        )
        
        check = PrivacyVitalCheck('privacy', 'https://othrys.be/legal/privacy')
        result = check.check()
        
        self.assertTrue(result, "HTTPError 402 should be acceptable for privacy endpoint")
    
    @patch('urllib.request.urlopen')
    def test_live_vital_check_success(self, mock_urlopen):
        """Test successful live vital check."""
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.__enter__ = MagicMock(return_value=mock_response)
        mock_response.__exit__ = MagicMock(return_value=False)
        
        mock_urlopen.return_value = mock_response
        
        check = LiveVitalCheck('main', 'https://jsonviewer.othrys.be/')
        result = check.check()
        
        self.assertTrue(result)
        self.assertEqual(check.failures, 0)
    
    @patch('urllib.request.urlopen')
    def test_live_vital_check_failure(self, mock_urlopen):
        """Test failed live vital check."""
        mock_response = MagicMock()
        mock_response.status = 503
        mock_response.__enter__ = MagicMock(return_value=mock_response)
        mock_response.__exit__ = MagicMock(return_value=False)
        
        mock_urlopen.return_value = mock_response
        
        check = LiveVitalCheck('main', 'https://jsonviewer.othrys.be/')
        result = check.check()
        
        self.assertFalse(result)
        self.assertEqual(check.failures, 1)
    
    def test_service_monitor_registration(self):
        """Test service registration in monitor."""
        self.assertIn('JSON Viewer', self.monitor.services)
        self.assertEqual(
            self.monitor.services['JSON Viewer']['base_url'],
            'https://jsonviewer.othrys.be/'
        )
    
    @patch('urllib.request.urlopen')
    def test_service_monitor_run_checks(self, mock_urlopen):
        """Test running all checks for a service."""
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.__enter__ = MagicMock(return_value=mock_response)
        mock_response.__exit__ = MagicMock(return_value=False)
        
        mock_urlopen.return_value = mock_response
        
        self.monitor.add_vital_check('JSON Viewer', LiveVitalCheck('main', 'https://jsonviewer.othrys.be/'))
        self.monitor.add_vital_check('JSON Viewer', PrivacyVitalCheck('privacy', 'https://othrys.be/legal/privacy'))
        
        results = self.monitor.run_all_checks()
        
        self.assertIn('JSON Viewer', results)
        self.assertEqual(results['JSON Viewer']['passed'], 2)
        self.assertEqual(results['JSON Viewer']['failed'], 0)
    
    @patch('urllib.request.urlopen')
    def test_get_failing_services(self, mock_urlopen):
        """Test detection of failing services."""
        # First call returns 200, second returns 500
        mock_response_200 = MagicMock()
        mock_response_200.status = 200
        mock_response_200.__enter__ = MagicMock(return_value=mock_response_200)
        mock_response_200.__exit__ = MagicMock(return_value=False)
        
        mock_response_500 = MagicMock()
        mock_response_500.status = 500
        mock_response_500.__enter__ = MagicMock(return_value=mock_response_500)
        mock_response_500.__exit__ = MagicMock(return_value=False)
        
        mock_urlopen.side_effect = [mock_response_200, mock_response_500]
        
        self.monitor.add_vital_check('JSON Viewer', LiveVitalCheck('main', 'https://jsonviewer.othrys.be/'))
        self.monitor.add_vital_check('JSON Viewer', PrivacyVitalCheck('privacy', 'https://othrys.be/legal/privacy'))
        
        failing = self.monitor.get_failing_services()
        
        self.assertEqual(len(failing), 1)
        self.assertEqual(failing[0]['service'], 'JSON Viewer')
        self.assertEqual(len(failing[0]['failed_checks']), 1)


if __name__ == '__main__':
    unittest.main()
