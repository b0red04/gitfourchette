import base64
import logging
import os
from contextlib import suppress

from gitfourchette.qt import *

logger = logging.getLogger(__name__)

KEYRING_SERVICE = "gitfourchette"


class TokenStore:
    _instance: "TokenStore | None" = None

    def __init__(self):
        self._keyring_available = False
        self._keyring = None
        try:
            import keyring
            keyring.get_keyring()
            self._keyring = keyring
            self._keyring_available = True
        except Exception:
            logger.info("keyring package not available, falling back to file storage")

    def is_available(self) -> bool:
        return True

    def uses_keyring(self) -> bool:
        return self._keyring_available

    def _key(self, provider: str, username: str) -> str:
        return f"gitfourchette/{provider}/{username}"

    def store(self, provider: str, username: str, token: str):
        if self._keyring_available:
            self._keyring.set_password(KEYRING_SERVICE, self._key(provider, username), token)
        else:
            self._storeToFile(provider, username, token)

    def retrieve(self, provider: str, username: str) -> str | None:
        if self._keyring_available:
            try:
                return self._keyring.get_password(KEYRING_SERVICE, self._key(provider, username))
            except Exception:
                return None
        else:
            return self._retrieveFromFile(provider, username)

    def delete(self, provider: str, username: str):
        if self._keyring_available:
            try:
                self._keyring.delete_password(KEYRING_SERVICE, self._key(provider, username))
            except Exception:
                pass
        else:
            self._deleteFromFile(provider, username)

    def _fallbackDir(self) -> str:
        configDir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppConfigLocation)
        return os.path.join(configDir, "tokens")

    def _fallbackPath(self, provider: str, username: str) -> str:
        tokenDir = self._fallbackDir()
        safeName = f"{provider}_{username}".replace("/", "_").replace("\\", "_")
        return os.path.join(tokenDir, f"{safeName}.token")

    def _storeToFile(self, provider: str, username: str, token: str):
        tokenDir = self._fallbackDir()
        os.makedirs(tokenDir, exist_ok=True)
        path = self._fallbackPath(provider, username)
        encoded = base64.b64encode(token.encode("utf-8")).decode("ascii")
        with open(path, "w", encoding="utf-8") as f:
            f.write(encoded)

    def _retrieveFromFile(self, provider: str, username: str) -> str | None:
        path = self._fallbackPath(provider, username)
        if not os.path.isfile(path):
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                encoded = f.read().strip()
            return base64.b64decode(encoded).decode("utf-8")
        except Exception:
            return None

    def _deleteFromFile(self, provider: str, username: str):
        path = self._fallbackPath(provider, username)
        with suppress(OSError):
            os.unlink(path)

    @classmethod
    def instance(cls) -> "TokenStore":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance
