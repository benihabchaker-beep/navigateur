"""Database module for browser data persistence.

Handles storage of history, bookmarks, and cookies in SQLite database.
"""

import sqlite3
import os
from datetime import datetime
from typing import List, Tuple, Optional


class BrowserDatabase:
    """Manages browser data storage in SQLite."""
    
    def __init__(self, db_path: str = None):
        """Initialize database connection.
        
        Args:
            db_path: Path to SQLite database file
        """
        if db_path is None:
            # Default to user's home directory
            home = os.path.expanduser("~")
            db_dir = os.path.join(home, ".standalone_browser")
            os.makedirs(db_dir, exist_ok=True)
            db_path = os.path.join(db_dir, "browser_data.db")
        
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()
    
    def _create_tables(self):
        """Create database tables if they don't exist."""
        cursor = self.conn.cursor()
        
        # History table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT NOT NULL,
                title TEXT,
                visited_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Bookmarks table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS bookmarks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT NOT NULL UNIQUE,
                title TEXT,
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Cookies table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS cookies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                host TEXT NOT NULL,
                path TEXT NOT NULL,
                name TEXT NOT NULL,
                value TEXT,
                expires TIMESTAMP,
                secure INTEGER DEFAULT 0,
                UNIQUE(host, path, name)
            )
        """)
        
        self.conn.commit()
    
    # History methods
    def add_history(self, url: str, title: str = None):
        """Add a URL to browsing history.
        
        Args:
            url: URL visited
            title: Page title
        """
        cursor = self.conn.cursor()
        cursor.execute(
            "INSERT INTO history (url, title) VALUES (?, ?)",
            (url, title)
        )
        self.conn.commit()
    
    def get_history(self, limit: int = 100) -> List[Tuple]:
        """Get browsing history.
        
        Args:
            limit: Maximum number of entries to return
            
        Returns:
            List of (url, title, visited_at) tuples
        """
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT url, title, visited_at FROM history ORDER BY visited_at DESC LIMIT ?",
            (limit,)
        )
        return cursor.fetchall()
    
    def clear_history(self):
        """Clear all browsing history."""
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM history")
        self.conn.commit()
    
    # Bookmark methods
    def add_bookmark(self, url: str, title: str = None) -> bool:
        """Add a bookmark.
        
        Args:
            url: URL to bookmark
            title: Page title
            
        Returns:
            True if added, False if already exists
        """
        try:
            cursor = self.conn.cursor()
            cursor.execute(
                "INSERT INTO bookmarks (url, title) VALUES (?, ?)",
                (url, title)
            )
            self.conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False
    
    def remove_bookmark(self, url: str):
        """Remove a bookmark.
        
        Args:
            url: URL to remove from bookmarks
        """
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM bookmarks WHERE url = ?", (url,))
        self.conn.commit()
    
    def get_bookmarks(self) -> List[Tuple]:
        """Get all bookmarks.
        
        Returns:
            List of (url, title, added_at) tuples
        """
        cursor = self.conn.cursor()
        cursor.execute("SELECT url, title, added_at FROM bookmarks ORDER BY added_at DESC")
        return cursor.fetchall()
    
    def is_bookmarked(self, url: str) -> bool:
        """Check if URL is bookmarked.
        
        Args:
            url: URL to check
            
        Returns:
            True if bookmarked
        """
        cursor = self.conn.cursor()
        cursor.execute("SELECT 1 FROM bookmarks WHERE url = ? LIMIT 1", (url,))
        return cursor.fetchone() is not None
    
    # Cookie methods
    def save_cookie(self, host: str, path: str, name: str, value: str, 
                   expires: Optional[str] = None, secure: bool = False):
        """Save a cookie.
        
        Args:
            host: Cookie host
            path: Cookie path
            name: Cookie name
            value: Cookie value
            expires: Expiration timestamp
            secure: Whether cookie is secure-only
        """
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO cookies (host, path, name, value, expires, secure)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (host, path, name, value, expires, 1 if secure else 0))
        self.conn.commit()
    
    def get_cookies(self, host: str, path: str = "/") -> List[Tuple]:
        """Get cookies for a host/path.
        
        Args:
            host: Cookie host
            path: Cookie path
            
        Returns:
            List of (name, value) tuples
        """
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT name, value FROM cookies 
            WHERE host = ? AND (path = ? OR ? LIKE path || '%')
            AND (expires IS NULL OR expires > datetime('now'))
        """, (host, path, path))
        return cursor.fetchall()
    
    def clear_cookies(self):
        """Clear all cookies."""
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM cookies")
        self.conn.commit()
    
    def close(self):
        """Close database connection."""
        self.conn.close()
