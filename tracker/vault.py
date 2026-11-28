"""Encryption with the owner's PRIVATE_KEY: the private view of the public website and the database
kept on the public repository's ``data`` branch.

Stdlib-only, and reversible in any modern browser with WebCrypto:
  enc_key, mac_key = HMAC-SHA256(key, "enc"), HMAC-SHA256(key, "mac")   (key: 32 random bytes)
  keystream        = PBKDF2-HMAC-SHA256(enc_key, nonce || chunk_no, 1 iteration, 16 KiB per chunk)
                     (one PBKDF2 iteration is HMAC-SHA256 in counter mode)
  data             = plaintext XOR keystream;  tag = HMAC-SHA256(mac_key, nonce || data)
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import secrets
import sys

CHUNK = 16384


def new_key() -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()


def _b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _keys(key: str):
    raw = _b64d(key.strip())
    if len(raw) != 32:
        raise ValueError("khoá bản riêng phải dài 32 byte")
    return (hmac.new(raw, b"enc", hashlib.sha256).digest(), hmac.new(raw, b"mac", hashlib.sha256).digest())


def _xor(data: bytes, enc_key: bytes, nonce: bytes) -> bytes:
    chunks = (len(data) + CHUNK - 1) // CHUNK
    stream = b"".join(hashlib.pbkdf2_hmac("sha256", enc_key, nonce + i.to_bytes(4, "big"), 1, CHUNK)
                      for i in range(chunks))[:len(data)]
    return (int.from_bytes(data, "big") ^ int.from_bytes(stream, "big")).to_bytes(len(data), "big")


def seal(obj, key: str) -> dict:
    enc_key, mac_key = _keys(key)
    nonce = os.urandom(16)
    data = _xor(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), enc_key, nonce)
    tag = hmac.new(mac_key, nonce + data, hashlib.sha256).digest()
    b64 = lambda b: base64.b64encode(b).decode()
    return {"v": 1, "nonce": b64(nonce), "data": b64(data), "tag": b64(tag)}


def unseal(box: dict, key: str):
    enc_key, mac_key = _keys(key)
    nonce, data = base64.b64decode(box["nonce"]), base64.b64decode(box["data"])
    if not hmac.compare_digest(hmac.new(mac_key, nonce + data, hashlib.sha256).digest(), base64.b64decode(box["tag"])):
        raise ValueError("sai khoá hoặc dữ liệu bị sửa")
    return json.loads(_xor(data, enc_key, nonce).decode("utf-8"))


# Files (the database kept on the public repo's ``data`` branch): MAGIC + nonce + tag + ciphertext.
MAGIC = b"STV1"


def seal_bytes(data: bytes, key: str) -> bytes:
    enc_key, mac_key = _keys(key)
    nonce = os.urandom(16)
    body = _xor(data, enc_key, nonce)
    return MAGIC + nonce + hmac.new(mac_key, nonce + body, hashlib.sha256).digest() + body


def unseal_bytes(blob: bytes, key: str) -> bytes:
    if not blob.startswith(MAGIC):
        raise ValueError("không phải dữ liệu đã mã hoá")
    nonce, tag, body = blob[4:20], blob[20:52], blob[52:]
    enc_key, mac_key = _keys(key)
    if not hmac.compare_digest(hmac.new(mac_key, nonce + body, hashlib.sha256).digest(), tag):
        raise ValueError("sai khoá hoặc dữ liệu bị sửa")
    return _xor(body, enc_key, nonce)


def main(argv=None) -> int:
    """python3 -m tracker.vault encrypt|decrypt SRC DST   (key from the PRIVATE_KEY environment variable)"""
    p = argparse.ArgumentParser(description="Mã hoá / giải mã file dữ liệu bằng PRIVATE_KEY.")
    p.add_argument("action", choices=("encrypt", "decrypt"))
    p.add_argument("src")
    p.add_argument("dst")
    args = p.parse_args(argv)
    key = os.environ.get("PRIVATE_KEY")
    if not key:
        p.error("thiếu biến môi trường PRIVATE_KEY")
    with open(args.src, "rb") as f:
        data = f.read()
    out = seal_bytes(data, key) if args.action == "encrypt" else unseal_bytes(data, key)
    tmp = args.dst + ".tmp"
    with open(tmp, "wb") as f:
        f.write(out)
    os.replace(tmp, args.dst)
    return 0


if __name__ == "__main__":
    sys.exit(main())
