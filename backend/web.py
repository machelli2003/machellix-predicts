"""One shared downloader. It reuses a few connections and tries again when the network drops one."""

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

session = requests.Session()
session.headers["User-Agent"] = "Mozilla/5.0"
_retry = Retry(total=3, backoff_factor=0.5, status_forcelist=(429, 500, 502, 503, 504), allowed_methods=("GET",))
# At most 5 connections per site; anything more waits its turn
session.mount("https://", HTTPAdapter(max_retries=_retry, pool_maxsize=5, pool_block=True))
session.mount("http://", HTTPAdapter(max_retries=_retry, pool_maxsize=5, pool_block=True))


def fetch(url: str, timeout=10) -> requests.Response:
    r = session.get(url, timeout=timeout)
    r.raise_for_status()
    return r


def reason(exc: Exception) -> str:
    """A short, readable cause for the log."""
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        return f"the site answered {exc.response.status_code}"
    if isinstance(exc, requests.Timeout):
        return "too slow to answer"
    if isinstance(exc, requests.RequestException):
        return "connection dropped"
    return f"{type(exc).__name__}: {exc}"
