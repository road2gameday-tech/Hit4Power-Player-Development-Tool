import os, hashlib, random, string
from typing import Optional

def hash_password(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()

def verify_password(pw: str, hashed: str) -> bool:
    return hash_password(pw) == hashed

def generate_login_code(n: int = 6) -> str:
    return ''.join(random.choices(string.digits, k=n))

def get_env(name: str, default: Optional[str] = None) -> Optional[str]:
    return os.getenv(name, default)
