"""HTTP-клиент для ss.lv: по одному запросу, с паузой, с проверкой robots.txt.

Ограничения сайта не обходятся: при запрете или признаках блокировки поднимается исключение.
"""
import re
import time
from urllib.parse import urlsplit

import requests

USER_AGENT = "ss-rent-parser/1.0 (personal apartment search; sequential requests)"
CAPTCHA_MARKERS = ("captcha", "cf-challenge", "access denied")


class RobotsForbidden(RuntimeError):
    """robots.txt запрещает адрес."""


class SiteBlocked(RuntimeError):
    """Сайт отказал в доступе: останавливаемся, а не обходим."""


class RobotsRules:
    """Правила для «User-agent: *» с поддержкой «*» и «$» (urllib.robotparser их не понимает)."""

    def __init__(self, text):
        self.rules, self.crawl_delay = [], None
        agents, in_rules = [], False
        for line in text.splitlines():
            name, _, value = line.split("#", 1)[0].partition(":")
            name, value = name.strip().lower(), value.strip()
            if name == "user-agent":
                if in_rules:
                    agents, in_rules = [], False
                agents.append(value)
            elif name in ("allow", "disallow", "crawl-delay"):
                in_rules = True
                if "*" not in agents:
                    continue
                if name == "crawl-delay":
                    self.crawl_delay = float(value)
                elif value:
                    pattern = re.escape(value).replace(r"\*", ".*").replace(r"\$", "$")
                    self.rules.append((len(value), name == "allow", re.compile(pattern)))

    def allowed(self, url):
        parts = urlsplit(url)
        path = parts.path + (f"?{parts.query}" if parts.query else "")
        matches = [(length, allow) for length, allow, regex in self.rules if regex.match(path)]
        return max(matches)[1] if matches else True


class PoliteClient:
    def __init__(self, base_url, delay=2.0, timeout=30):
        self.base_url = base_url.rstrip("/")
        self.host = urlsplit(base_url).netloc
        self.delay = delay
        self.timeout = timeout
        self.requests_made = 0
        self._last = 0.0
        self._robots = None
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "ru,lv;q=0.8"})

    def _raw_get(self, url):
        for attempt in (1, 2):
            wait = self._last + self.delay - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            try:
                response = self._session.get(url, timeout=self.timeout)
                self.requests_made += 1
                return response
            except (requests.ConnectionError, requests.Timeout):
                if attempt == 2:
                    raise
            finally:
                self._last = time.monotonic()

    def _load_robots(self):
        response = self._raw_get(self.base_url + "/robots.txt")
        if response.status_code == 200:
            robots = RobotsRules(response.text)
        elif response.status_code in (404, 410):
            robots = RobotsRules("")
        else:
            raise SiteBlocked(f"robots.txt недоступен: HTTP {response.status_code}")
        if robots.crawl_delay:
            self.delay = max(self.delay, robots.crawl_delay)
        self._robots = robots

    def get(self, url):
        """HTML страницы и её итоговый адрес (после перенаправлений)."""
        if urlsplit(url).netloc != self.host:
            raise ValueError(f"Чужой адрес: {url}")
        if self._robots is None:
            self._load_robots()
        if not self._robots.allowed(url):
            raise RobotsForbidden(f"robots.txt запрещает {url}")
        response = self._raw_get(url)
        if response.status_code in (401, 403, 429, 503):
            raise SiteBlocked(f"Сайт ответил HTTP {response.status_code} на {url}")
        if response.status_code in (404, 410):
            return None, response.url
        response.raise_for_status()
        response.encoding = "utf-8"
        if len(response.text) < 20000 and any(m in response.text.lower() for m in CAPTCHA_MARKERS):
            raise SiteBlocked(f"Похоже на проверку «вы не робот»: {url}")
        return response.text, response.url
