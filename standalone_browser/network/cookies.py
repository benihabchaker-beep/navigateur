"""Cookie management for the browser."""

from typing import Dict, Tuple

# Global cookie jar: {host: (cookie_string, params_dict)}
COOKIE_JAR: Dict[str, Tuple[str, Dict[str, str]]] = {}
