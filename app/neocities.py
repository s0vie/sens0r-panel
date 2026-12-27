# ----- neocities: view counter -----

import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque

API = "https://neocities.org/api/info?sitename={}"
# the default python agent gets a 403
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) s0vie-sensor/2.1"
MIN_INTERVAL = 60
USERNAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")


def clean_username(text):
    return (text or "").strip()


def valid_username(text):
    return bool(USERNAME_RE.match(clean_username(text)))


def fetch_info(username, timeout=10):
    """site info, raises LookupError / OSError"""
    url = API.format(urllib.parse.quote(username))
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as exc:
        if exc.code in (400, 404):
            raise LookupError(f"no Neocities site named '{username}'") from None
        raise OSError(f"Neocities API error {exc.code}") from None
    except (urllib.error.URLError, TimeoutError) as exc:
        raise OSError(f"network: {getattr(exc, 'reason', exc)}") from None
    except ValueError:
        raise OSError("bad response from Neocities") from None
    if data.get("result") != "success" or "info" not in data:
        raise LookupError(data.get("message") or f"no Neocities site named '{username}'")
    return data["info"]


class NeoWatcher:
    """state: off | idle | fetching | ok | error"""

    def __init__(self, settings):
        self.settings = settings
        self.state = "off"
        self.error = ""
        self.username = ""
        self.info = {}
        self.views = None
        self.hits = None
        self.fetched_at = 0.0
        self.session_start = None
        self.history = deque(maxlen=720)        # (t, views)
        self.version = 0
        self.username = clean_username(settings.get("neo_user"))
        cache = settings.get("neo_cache") or {}
        if self.username and cache.get("user") == self.username:
            self.views, self.hits = cache.get("views"), cache.get("hits")
            self.info = cache.get("info") or {}
            self.fetched_at = cache.get("ts", 0.0)
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="neocities", daemon=True)
        self._thread.start()

    def configure(self):
        """call after the username or toggle changes"""
        user = clean_username(self.settings.get("neo_user"))
        if user != self.username:
            self.username = user
            self.views = self.hits = None
            self.info = {}
            self.session_start = None
            self.history.clear()
            self.fetched_at = 0.0
            self.version += 1
        self._wake.set()

    def refresh_now(self):
        self.fetched_at = 0.0
        self._wake.set()

    def stop(self):
        self._stop.set()
        self._wake.set()

    def cache_entry(self):
        return {"user": self.username, "views": self.views, "hits": self.hits,
                "info": self.info, "ts": self.fetched_at}

    def _loop(self):
        while not self._stop.is_set():
            s = self.settings
            user = clean_username(s.get("neo_user"))
            interval = max(MIN_INTERVAL, int(s.get("neo_interval", 120)))
            if not s.get("neo_enabled") or not user:
                self._set_state("off")
                self._wait(None)
                continue
            if not valid_username(user):
                self._set_state("error", "usernames are letters, numbers, - and _ only")
                self._wait(None)
                continue
            due = self.fetched_at + interval - time.time()
            if due > 0 and self.views is not None:
                self._set_state("ok" if self.state != "error" else "error", self.error)
                self._wait(due)
                continue
            self._set_state("fetching", self.error)
            try:
                info = fetch_info(user)
                if user != clean_username(self.settings.get("neo_user")):
                    continue                     # username changed mid-request
                self.info = info
                self.views = int(info.get("views") or 0)
                self.hits = int(info.get("hits") or 0)
                self.fetched_at = time.time()
                if self.session_start is None:
                    self.session_start = self.views
                self.history.append((self.fetched_at, self.views))
                self._set_state("ok")
                self._wait(interval)
            except (LookupError, OSError) as exc:
                self.fetched_at = time.time()
                self._set_state("error", str(exc))
                self._wait(interval if isinstance(exc, OSError) else None)

    def _set_state(self, state, error=""):
        if (state, error) != (self.state, self.error):
            self.state, self.error = state, error
            self.version += 1
        elif state == "ok":
            self.version += 1

    def _wait(self, seconds):
        self._wake.wait(seconds)
        self._wake.clear()
