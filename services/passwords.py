import base64
import hashlib
import hmac
import os
from typing import Optional


def _encode(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


class PasswordHasher:
    def __init__(self, n: int = 2**14, r: int = 8, p: int = 1) -> None:
        self.n = n
        self.r = r
        self.p = p
        self._dummy = self.hash("password used only to keep timing equal")

    @staticmethod
    def _derive(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
        return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=32)

    def hash(self, password: str) -> str:
        salt = os.urandom(16)
        digest = self._derive(password, salt, self.n, self.r, self.p)
        return f"scrypt${self.n}${self.r}${self.p}${_encode(salt)}${_encode(digest)}"

    def verify(self, password: str, stored: Optional[str]) -> bool:
        try:
            _, n, r, p, salt, digest = (stored or self._dummy).split("$")
            expected = base64.b64decode(digest)
            actual = self._derive(password, base64.b64decode(salt), int(n), int(r), int(p))
        except (ValueError, UnicodeEncodeError):
            return False
        return stored is not None and hmac.compare_digest(actual, expected)