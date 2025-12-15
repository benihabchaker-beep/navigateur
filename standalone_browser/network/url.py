"""
Network module for HTTP/HTTPS requests and URL handling.
"""

import socket
import ssl
from typing import Optional, Tuple, Dict


class URL:
    """
    Represents and handles HTTP/HTTPS URLs with support for redirects.

    Attributes:
        scheme: URL scheme (http or https)
        host: Hostname
        port: Port number
        path: Path component of URL
    """

    def __init__(self, url: str):
        """
        Parse a URL string into components.

        Args:
            url: URL string to parse
        """
        try:
            # Extract fragment first (everything after #)
            if "#" in url:
                url, self.fragment = url.split("#", 1)
            else:
                self.fragment = None

            self.scheme, url = url.split("://", 1)
            assert self.scheme in ["http", "https", "file", "data", "about"]

            if self.scheme in ["http", "https"]:
                if "/" not in url:
                    url = url + "/"
                self.host, url = url.split("/", 1)
                self.path = "/" + url

                if self.scheme == "http":
                    self.port = 80
                elif self.scheme == "https":
                    self.port = 443

                if ":" in self.host:
                    self.host, port = self.host.rsplit(":", 1)
                    self.port = int(port)
            else:
                # For file://, data://, about:// URLs
                self.host = ""
                self.port = None
                self.path = url
        except Exception as e:
            print(f"Malformed URL found: {url}, error: {e}")
            print("Falling back to the WBE home page.")
            self.__init__("https://browser.engineering")

    def request(
        self, referrer: Optional["URL"] = None, payload: Optional[str] = None
    ) -> Tuple[Dict[str, str], bytes]:
        """
        Make an HTTP request with redirect support.

        Args:
            referrer: Referring URL for cookie handling
            payload: POST data payload

        Returns:
            Tuple of (response_headers dict, response body bytes)
        """
        from .cookies import COOKIE_JAR

        # Handle special URL schemes
        if self.scheme == "file":
            return self._request_file()
        elif self.scheme == "data":
            return self._request_data()
        elif self.scheme == "about":
            return self._request_about()

        # Follow redirects (max 10)
        max_redirects = 10
        redirect_count = 0
        current_url = self

        while redirect_count < max_redirects:
            headers, body, status = current_url._do_request(referrer, payload)

            # Check for redirect status codes
            if status in [301, 302, 307, 308]:
                if "location" not in headers:
                    break

                # Follow the redirect
                location = headers["location"]
                current_url = current_url.resolve(location)
                redirect_count += 1

                # For 301 and 302, convert POST to GET
                if status in [301, 302]:
                    payload = None
            else:
                # Not a redirect, return the response
                return headers, body

        # If we've exhausted redirects, return what we have
        return headers, body

    def _do_request(
        self, referrer: Optional["URL"], payload: Optional[str]
    ) -> Tuple[Dict[str, str], bytes, int]:
        """
        Perform the actual HTTP request.

        Returns:
            Tuple of (headers dict, body bytes, status code int)
        """
        from .cookies import COOKIE_JAR

        s = socket.socket(
            family=socket.AF_INET,
            type=socket.SOCK_STREAM,
            proto=socket.IPPROTO_TCP,
        )
        s.connect((self.host, self.port))

        if self.scheme == "https":
            ctx = ssl.create_default_context()
            s = ctx.wrap_socket(s, server_hostname=self.host)

        method = "POST" if payload else "GET"
        body = "{} {} HTTP/1.0\r\n".format(method, self.path)
        body += "Host: {}\r\n".format(self.host)
        body += "User-Agent: StandaloneBrowser/1.0\r\n"

        if self.host in COOKIE_JAR:
            cookie, params = COOKIE_JAR[self.host]
            allow_cookie = True
            if referrer and params.get("samesite", "none") == "lax":
                if method != "GET":
                    allow_cookie = self.host == referrer.host
            if allow_cookie:
                body += "Cookie: {}\r\n".format(cookie)

        if payload:
            content_length = len(payload.encode("utf8"))
            body += "Content-Length: {}\r\n".format(content_length)

        body += "\r\n" + (payload or "")
        s.send(body.encode("utf8"))

        response = s.makefile("b")

        statusline = response.readline().decode("utf8")
        version, status, explanation = statusline.split(" ", 2)
        status = int(status)

        response_headers = {}
        while True:
            line = response.readline().decode("utf8")
            if line == "\r\n":
                break
            header, value = line.split(":", 1)
            response_headers[header.casefold()] = value.strip()

        if "set-cookie" in response_headers:
            cookie = response_headers["set-cookie"]
            params = {}
            if ";" in cookie:
                cookie, rest = cookie.split(";", 1)
                for param in rest.split(";"):
                    if "=" in param:
                        param, value = param.split("=", 1)
                    else:
                        value = "true"
                    params[param.strip().casefold()] = value.casefold()
            COOKIE_JAR[self.host] = (cookie, params)

        # assert "transfer-encoding" not in response_headers
        assert "content-encoding" not in response_headers

        body = response.read()
        s.close()

        return response_headers, body, status

    def _request_file(self) -> Tuple[Dict[str, str], bytes]:
        """Handle file:// URLs."""
        # Simple file reading
        with open(self.path, "rb") as f:
            return {}, f.read()

    def _request_data(self) -> Tuple[Dict[str, str], bytes]:
        """Handle data:// URLs."""
        # data:text/html,<html>...</html>
        if "," in self.path:
            _, data = self.path.split(",", 1)
            return {}, data.encode("utf8")
        return {}, b""

    def _request_about(self) -> Tuple[Dict[str, str], bytes]:
        """Handle about:// URLs."""
        # about:blank, about:bookmarks, etc.
        if self.path == "blank":
            return {}, b"<html></html>"
        return {}, b"<html><body><h1>About Page</h1></body></html>"

    def resolve(self, url: str) -> "URL":
        """
        Resolve a relative URL against this URL.

        Args:
            url: Relative or absolute URL string

        Returns:
            New URL object
        """
        if "://" in url:
            return URL(url)
        if not url.startswith("/"):
            dir, _ = self.path.rsplit("/", 1)
            while url.startswith("../"):
                _, url = url.split("/", 1)
                if "/" in dir:
                    dir, _ = dir.rsplit("/", 1)
            url = dir + "/" + url
        if url.startswith("//"):
            return URL(self.scheme + ":" + url)
        else:
            # Handle file:// URLs specially (no host/port)
            if self.scheme == "file":
                return URL(self.scheme + "://" + url)
            else:
                return URL(
                    self.scheme
                    + "://"
                    + self.host
                    + ":"
                    + str(self.port)
                    + url
                )

    def origin(self) -> str:
        """
        Get the origin (scheme://host:port) of this URL.

        Returns:
            Origin string
        """
        return self.scheme + "://" + self.host + ":" + str(self.port)

    def __str__(self) -> str:
        """String representation of the URL."""
        # Handle file:// URLs (no host/port)
        if self.scheme == "file":
            return self.scheme + "://" + self.path

        port_part = ":" + str(self.port)
        if self.scheme == "https" and self.port == 443:
            port_part = ""
        if self.scheme == "http" and self.port == 80:
            port_part = ""
        return self.scheme + "://" + self.host + port_part + self.path

    def __repr__(self) -> str:
        return f"URL(scheme={self.scheme}, host={self.host}, port={self.port}, path={self.path!r})"
