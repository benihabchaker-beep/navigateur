"""Tests for network module."""

import pytest
from standalone_browser.network.url import URL
from standalone_browser.network.cookies import COOKIE_JAR


class TestURL:
    """Tests for URL class."""
    
    def test_http_url_parsing(self):
        """Test parsing HTTP URL."""
        url = URL("http://example.com/path")
        assert url.scheme == "http"
        assert url.host == "example.com"
        assert url.port == 80
        assert url.path == "/path"
    
    def test_https_url_parsing(self):
        """Test parsing HTTPS URL."""
        url = URL("https://example.com:443/path")
        assert url.scheme == "https"
        assert url.host == "example.com"
        assert url.port == 443
        assert url.path == "/path"
    
    def test_url_with_custom_port(self):
        """Test URL with custom port."""
        url = URL("http://example.com:8080/")
        assert url.port == 8080
    
    def test_url_origin(self):
        """Test URL origin."""
        url = URL("https://example.com:443/path")
        assert url.origin() == "https://example.com:443"
    
    def test_url_resolve_absolute(self):
        """Test resolving absolute URL."""
        base = URL("http://example.com/page")
        resolved = base.resolve("https://other.com/path")
        assert str(resolved) == "https://other.com/path"
    
    def test_url_resolve_relative(self):
        """Test resolving relative URL."""
        base = URL("http://example.com/dir/page.html")
        resolved = base.resolve("../other.html")
        assert str(resolved) == "http://example.com/other.html"
    
    def test_url_resolve_path(self):
        """Test resolving path-based URL."""
        base = URL("http://example.com/dir/page.html")
        resolved = base.resolve("/absolute/path.html")
        assert str(resolved) == "http://example.com/absolute/path.html"


class TestCookies:
    """Tests for cookie handling."""
    
    def setup_method(self):
        """Clear cookies before each test."""
        COOKIE_JAR.clear()
    
    def test_cookie_storage(self):
        """Test storing a cookie."""
        url = URL("http://example.com/")
        COOKIE_JAR[("example.com", "/")] = "session=abc123"
        assert ("example.com", "/") in COOKIE_JAR
        assert COOKIE_JAR[("example.com", "/")] == "session=abc123"
    
    def test_cookie_domain_matching(self):
        """Test that cookies match correct domain."""
        COOKIE_JAR[("example.com", "/")] = "test=value"
        COOKIE_JAR[("other.com", "/")] = "other=value"
        
        assert ("example.com", "/") in COOKIE_JAR
        assert ("other.com", "/") in COOKIE_JAR
        assert ("different.com", "/") not in COOKIE_JAR
