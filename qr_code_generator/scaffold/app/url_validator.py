from urllib.parse import urlparse, urlunparse

MAX_URL_LENGTH = 2048

BLOCKED_DOMAINS = {
    "evil.com",
    "malware.example.com",
    "phishing.example.com",
}


def is_blocked_domain(hostname: str | None) -> bool:
    if hostname is None:
        return True
    return hostname.lower() in BLOCKED_DOMAINS


def validate_url(url: str) -> str:
    """
    Format check, normalization, and blocklist validation.
    
    Args:
        url (str): The input URL to validate.
        
    Returns:
        str: The normalized URL.
        
    Raises:
        ValueError: If the URL fails any validation criteria.
    """
    # 1. 長度檢查 (Length check)
    if len(url) >= MAX_URL_LENGTH:
        raise ValueError(f"URL exceeds maximum length of {MAX_URL_LENGTH} characters.")

    # 解析 URL
    try:
        parsed = urlparse(url)
    except Exception as e:
        raise ValueError(f"Invalid URL format: {e}")

    # 2. 協議檢查 (Protocol check)
    if not parsed.scheme or parsed.scheme.lower() not in ("http", "https"):
        raise ValueError("Only 'http' and 'https' protocols are allowed.")

    # 3. 封鎖清單檢查 (Blocklist check)
    if is_blocked_domain(parsed.netloc):
        raise ValueError(f"Access to domain '{parsed.netloc}' is blocked.")

    # 4. 正規化 (Normalization)
    new_scheme = parsed.scheme.lower()
    new_netloc = parsed.netloc.lower()
    
    # 將 http 升級為 https
    if new_scheme == "http":
        new_scheme = "https"

    # 重組 URL
    normalized_url = urlunparse((
        new_scheme,
        new_netloc,
        parsed.path,
        parsed.params,
        parsed.query,
        parsed.fragment
    ))

    # 移除結尾的斜槓 (Remove trailing slash)
    if normalized_url.endswith('/') and len(normalized_url) > len("https://"):
        normalized_url = normalized_url.rstrip('/')

    return normalized_url
