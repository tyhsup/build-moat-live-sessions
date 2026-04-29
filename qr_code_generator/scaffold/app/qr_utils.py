import re
from urllib.parse import urlparse

def is_valid_url(url: str) -> bool:
    """
    驗證輸入的 URL 格式是否合法。
    需包含 scheme (http/https) 與 netloc。
    """
    try:
        result = urlparse(url)
        return all([result.scheme in ('http', 'https'), result.netloc])
    except ValueError:
        return False
