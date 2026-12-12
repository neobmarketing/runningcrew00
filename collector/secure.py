"""잠금 파일 만들기·풀기 — 화면(index.html)의 WebCrypto와 같은 방식이어야 한다.

비밀번호 → PBKDF2-SHA256(무작위 salt, 200,000회) → 256비트 열쇠 → AES-GCM.
파일 모양: {"v":1, "it":200000, "salt":"base64", "iv":"base64", "ct":"base64"}  (ct 끝 16바이트가 GCM 태그)
"""
import base64
import hashlib
import json
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ITER = 200_000


def _key(password, salt, it):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, it, 32)


def lock(obj, password):
    salt, iv = os.urandom(16), os.urandom(12)
    ct = AESGCM(_key(password, salt, ITER)).encrypt(iv, json.dumps(obj, ensure_ascii=False).encode("utf-8"), None)
    b = lambda x: base64.b64encode(x).decode()
    return {"v": 1, "it": ITER, "salt": b(salt), "iv": b(iv), "ct": b(ct)}


def unlock(box, password):
    d = lambda k: base64.b64decode(box[k])
    plain = AESGCM(_key(password, d("salt"), box["it"])).decrypt(d("iv"), d("ct"), None)
    return json.loads(plain)
