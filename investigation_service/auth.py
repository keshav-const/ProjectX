"""Short-lived server-to-server HMAC identity assertions, never browser tokens."""
import base64
import hashlib
import hmac
import json
import re
import time

OWNER = re.compile(r"[A-Za-z0-9_-]{1,128}")
TTL = 60
AUDIENCE = "projectx-investigation-v1"

def encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")

def issue(secret: bytes, owner: str, now=None) -> str:
    if not OWNER.fullmatch(owner): raise ValueError("Invalid owner")
    now = int(time.time()) if now is None else now
    payload = encode(json.dumps({"sub": owner, "aud": AUDIENCE, "iat": now, "exp": now+TTL},
                                separators=(",", ":")).encode())
    return payload+"."+encode(hmac.digest(secret,payload.encode(),"sha256"))

def verify(secret: bytes, token: str, now=None) -> str:
    try:
        if len(token)>1024 or token.count(".")!=1: raise ValueError()
        payload, signature = token.split(".")
        if not hmac.compare_digest(encode(hmac.digest(secret,payload.encode(),"sha256")),signature): raise ValueError()
        data = json.loads(base64.urlsafe_b64decode(payload+"="*(-len(payload)%4)))
        now = int(time.time()) if now is None else now
        if (set(data)!={"sub","aud","iat","exp"} or data["aud"]!=AUDIENCE or
            type(data["iat"]) is not int or type(data["exp"]) is not int or
            not 0 < data["exp"]-data["iat"] <= TTL or not data["iat"]-5 <= now < data["exp"] or
            not isinstance(data["sub"],str) or not OWNER.fullmatch(data["sub"])):
            raise ValueError()
        return data["sub"]
    except (ValueError,TypeError,KeyError,UnicodeError,AttributeError) as e:
        raise ValueError("Invalid service identity") from e
