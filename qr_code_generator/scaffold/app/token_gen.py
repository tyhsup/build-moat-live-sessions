import hashlib
import string
import time

from sqlalchemy.orm import Session

from .models import UrlMapping

BASE62_CHARS = string.ascii_letters + string.digits  # a-zA-Z0-9
TOKEN_LENGTH = 7
MAX_RETRIES = 10


def base62_encode(data: bytes) -> str:
    """Convert bytes to Base62 string."""
    num = int.from_bytes(data, "big")
    if num == 0:
        return BASE62_CHARS[0]
    result = []
    while num > 0:
        num, remainder = divmod(num, 62)
        result.append(BASE62_CHARS[remainder])
    return "".join(reversed(result))


def token_exists_in_db(db: Session, token: str) -> bool:
    return db.query(UrlMapping).filter(UrlMapping.token == token).first() is not None


def generate_token(url: str, db: Session) -> str:
    """
    使用 SHA-256 + nonce + Base62 產生 Token，並具備碰撞重試機制。
    
    Args:
        url (str): 原始的長網址。
        db (Session): SQLAlchemy 資料庫連線 Session。

    Returns:
        str: 產生的 7 位元短 Token。

    Raises:
        RuntimeError: 若達到最大重試次數仍無法產生不重複的 Token 時拋出。
    """
    for attempt in range(MAX_RETRIES):
        # 1. 產生 nonce：結合當前奈秒時間戳與嘗試次數，確保每次重試的輸入都不同
        nonce = f"{time.time_ns()}_{attempt}"
        
        # 2. 使用 SHA-256 雜湊 (url + nonce)
        payload = (url + nonce).encode('utf-8')
        hash_digest = hashlib.sha256(payload).digest()
        
        # 3. 將雜湊結果通過 base62_encode 轉換
        full_base62_str = base62_encode(hash_digest)
        
        # 4. 截斷至 TOKEN_LENGTH (7)
        token = full_base62_str[:TOKEN_LENGTH]
        
        # 5. 檢查資料庫中是否存在該 Token (碰撞檢查)
        if not token_exists_in_db(db, token):
            return token

    # 6. 若超過 MAX_RETRIES 次數仍未找到可用 Token，拋出錯誤
    raise RuntimeError(f"Failed to generate a unique token after {MAX_RETRIES} attempts.")
