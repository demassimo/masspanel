"""Verify imported Unix hashes without changing customers' passwords."""
import hmac
import re
import ctypes
import ctypes.util
import threading
_LOCK = threading.Lock()

def unix_crypt(password, salt):
    library = ctypes.util.find_library("crypt")
    if not library: return None
    with _LOCK:
        function = ctypes.CDLL(library).crypt
        function.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
        function.restype = ctypes.c_char_p
        value = function(password.encode(), salt.encode())
        return value.decode() if value else None
from argon2.exceptions import VerificationError, InvalidHashError

SHA512 = re.compile(r"\$6\$(?:rounds=([0-9]{4,7})\$)?[./A-Za-z0-9]{1,16}\$[./A-Za-z0-9]{86}")


def supported_legacy_hash(value):
    match = SHA512.fullmatch(value) if isinstance(value, str) else None
    return bool(match and (not match[1] or 1000 <= int(match[1]) <= 1000000))


def verify_password(hasher, encoded, password):
    if not isinstance(password, str) or not 1 <= len(password) <= 256:
        return False
    if supported_legacy_hash(encoded):
        # Use the OS libcrypt on Python 3.13+ too; crypt was removed from stdlib.
        try:
            actual = unix_crypt(password, encoded)
        except (ImportError, ValueError, OSError):
            return False
        return bool(actual and hmac.compare_digest(actual, encoded))
    try:
        return hasher.verify(encoded, password)
    except (VerificationError, InvalidHashError, TypeError):
        return False
