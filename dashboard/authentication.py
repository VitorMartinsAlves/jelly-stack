"""Bounded, single-operator local sessions; no passwords stored in plaintext."""
from collections import deque
from dataclasses import dataclass
import hashlib
import hmac
import json
import secrets
import stat
import threading
import time

ITERATIONS = 600_000
SESSION_SECONDS = 1800
COOKIE = "jelly_stack_session"
MAX_SESSIONS = 128
MAX_ATTEMPTS = 5
ATTEMPT_WINDOW = 60


def derive(password, salt):
    if not isinstance(password, str):
        raise ValueError("Invalid password")
    value = password.encode("utf-8")
    if len(password) < 12 or not 12 <= len(value) <= 512:
        raise ValueError("Invalid password length")
    return hashlib.pbkdf2_hmac("sha256", value, salt, ITERATIONS)


def make_verifier(password):
    salt = secrets.token_bytes(32)
    return {"schema": 1, "salt": salt.hex(), "digest": derive(password, salt).hex()}


@dataclass(frozen=True)
class Verifier:
    salt: bytes
    digest: bytes

    @property
    def identity(self):
        return hashlib.sha256(self.salt + self.digest).digest()

    def verify(self, password):
        try:
            return hmac.compare_digest(derive(password, self.salt), self.digest)
        except (ValueError, UnicodeError):
            return False


def parse_verifier(value):
    if not isinstance(value, dict) or value.get("schema") != 1:
        raise ValueError("Invalid credential schema")
    salt, digest = bytes.fromhex(value["salt"]), bytes.fromhex(value["digest"])
    if len(salt) != 32 or len(digest) != 32:
        raise ValueError("Invalid credential length")
    return Verifier(salt, digest)


def load_verifier(path):
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o027 or info.st_size > 1024:
            return None
        return parse_verifier(json.loads(path.read_text()))
    except (OSError, ValueError, KeyError, TypeError):
        return None


@dataclass(frozen=True)
class Session:
    csrf: str
    expires: float
    verifier_id: bytes


class Sessions:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.lock = threading.Lock()
        self.sessions = {}
        self.attempts = deque()

    @staticmethod
    def token_id(token):
        if not isinstance(token, str) or len(token) != 43 or not token.isascii():
            return None
        return hashlib.sha256(token.encode()).digest()

    def prune(self, now, identity):
        self.sessions = {key: s for key, s in self.sessions.items()
                         if s.expires > now and s.verifier_id == identity}
        while self.attempts and now - self.attempts[0] >= ATTEMPT_WINDOW:
            self.attempts.popleft()

    def login(self, verifier, password, old_token=None):
        with self.lock:
            now = self.clock()
            self.prune(now, verifier.identity)
            if len(self.attempts) >= MAX_ATTEMPTS:
                return "limited", None, None
            self.attempts.append(now)
            if not verifier.verify(password):
                return "invalid", None, None
            self.sessions.pop(self.token_id(old_token), None)
            if len(self.sessions) >= MAX_SESSIONS:
                self.sessions.pop(next(iter(self.sessions)))
            token = secrets.token_urlsafe(32)
            session = Session(secrets.token_urlsafe(32), now + SESSION_SECONDS, verifier.identity)
            self.sessions[self.token_id(token)] = session
            return "ok", token, session

    def get(self, verifier, token):
        with self.lock:
            self.prune(self.clock(), verifier.identity)
            return self.sessions.get(self.token_id(token))

    def logout(self, verifier, token, csrf):
        with self.lock:
            self.prune(self.clock(), verifier.identity)
            key = self.token_id(token)
            session = self.sessions.get(key)
            if not session or not isinstance(csrf, str) or not csrf.isascii() or not hmac.compare_digest(session.csrf, csrf):
                return False
            del self.sessions[key]
            return True
