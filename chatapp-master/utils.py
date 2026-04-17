"""
Utility functions for the chat application
"""
from datetime import datetime
from typing import Optional, Union
import pytz
import os

# Indian Standard Time (IST) timezone
IST = pytz.timezone('Asia/Kolkata')

# API Base URL for media and profile pictures
BASE_URL = os.getenv("API_BASE_URL", "https://chatapp.webspidy.in")
WEBHOOK_URL = os.getenv("WEBHOOK_URL", "https://chatapp.webspidy.in/webhook")

def get_full_url(path: Optional[str]) -> Optional[str]:
    """
    Convert a relative path to a full URL (or a comma-separated string of relative paths).
    
    Args:
        path: Relative path (e.g., "/uploads/photo.jpg") or comma-separated paths
        
    Returns:
        Full URL (e.g., "https://chatapp.webspidy.in/uploads/photo.jpg") or joined URLs
    """
    if not path:
        return None
        
    if "," in path:
        paths = [p.strip() for p in path.split(",") if p.strip()]
        urls = []
        for p in paths:
            if p.startswith("http"):
                urls.append(p)
            else:
                if not p.startswith("/"):
                    p = f"/{p}"
                urls.append(f"{BASE_URL}{p}")
        return ",".join(urls) if urls else None
        
    if path.startswith("http"):
        return path
    # Ensure path starts with /
    if not path.startswith("/"):
        path = f"/{path}"
    return f"{BASE_URL}{path}"

def to_ist(dt: Optional[datetime]) -> Optional[datetime]:
    """
    Convert a datetime object to Indian Standard Time (IST).
    
    Args:
        dt: datetime object (can be naive or timezone-aware)
        
    Returns:
        datetime object in IST timezone, or None if input is None
    """
    if dt is None:
        return None
    
    # If datetime is naive (no timezone info), assume it's UTC
    if dt.tzinfo is None:
        dt = pytz.utc.localize(dt)
    
    # Convert to IST
    return dt.astimezone(IST)

def to_ist_isoformat(dt: Optional[datetime]) -> Optional[str]:
    """
    Convert a datetime object to IST and return as ISO format string.
    
    Args:
        dt: datetime object (can be naive or timezone-aware)
        
    Returns:
        ISO format string in IST timezone, or None if input is None
    """
    ist_dt = to_ist(dt)
    if ist_dt is None:
        return None
    return ist_dt.isoformat()

def safe_mobile(mobile: Optional[str]) -> Optional[Union[int, str]]:
    """
    Safely convert mobile string to integer if possible, otherwise return the string.
    This handles cases where the mobile field is used as a username.
    """
    if mobile is None:
        return None
    try:
        return int(mobile)
    except (ValueError, TypeError):
        return mobile
