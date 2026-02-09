from fastapi import Request
from typing import Optional
import urllib.parse

def make_full_media_url(request: Request, relative_path: Optional[str]) -> Optional[str]:
    """
    Converts a relative path (from DB) to a full https URL using the current request's base.
    
    Handles:
    - 'static/uploads/...' 
    - '/uploads/...'
    - 'uploads/...' (without leading /)
    - Already full URLs (rare) - returns as-is
    - URL-encoded full URLs - decodes and returns as-is
    """
    if not relative_path:
        return None
    
    # Check if it's a full URL (including URL-encoded versions)
    decoded_path = urllib.parse.unquote(relative_path)
    if decoded_path.startswith(('http://', 'https://')):
        return decoded_path  # Return decoded URL as-is, don't modify
    
    # Normalize path: ensure it starts with /
    path = relative_path.strip()
    if not path.startswith('/'):
        path = '/' + path
    
    # Get base URL from current request (https://your-ngrok-url.ngrok-free.app/)
    base_url = str(request.base_url).rstrip('/')
    
    return base_url + path