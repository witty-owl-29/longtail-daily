"""Data fetching: CoinGecko onchain/market data + one Solana RPC check.

Throttled (token bucket) and disk-cached with TTLs so regenerating an
edition is cheap and keyless demo limits are respected. Every fetch
records its source and timestamp for the briefing's source notes.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from .config import Config

USER_AGENT = "LongTailDaily/1.0 (+https://github.com/witty-owl-29/longtail-daily)"
GT_BASE = "https://api.geckoterminal.com/api/v2"
NETWORK = "solana"


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _f(v: Any) -> Optional[float]:
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


@dataclass
class Pool:
    address: str
    name: str = ""
    dex: str = ""
    base_token: str = ""
    quote_token: str = ""
    base_symbol: str = ""
    base_name: str = ""
    price_usd: Optional[float] = None
    reserve_usd: Optional[float] = None
    fdv_usd: Optional[float] = None
    created_at: str = ""
    age_hours: Optional[float] = None
    price_change: dict = field(default_factory=dict)
    volume_usd: dict = field(default_factory=dict)
    transactions: dict = field(default_factory=dict)
    source: str = ""

    @classmethod
    def from_payload(cls, item: dict, included: dict, source: str) -> "Pool":
        a = item.get("attributes", {}) or {}
        rel = item.get("relationships", {}) or {}

        def rel_id(key: str) -> str:
            rid = ((rel.get(key, {}) or {}).get("data", {}) or {}).get("id", "")
            return rid.split("_", 1)[1] if "_" in rid else rid

        base_id = rel_id("base_token")
        tok = included.get(f"solana_{base_id}") or included.get(base_id) or {}
        tok_attrs = tok.get("attributes", {}) if isinstance(tok, dict) else {}
        created = a.get("pool_created_at", "") or ""
        age = None
        if created:
            try:
                dt = datetime.strptime(created, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                age = (datetime.now(timezone.utc) - dt).total_seconds() / 3600.0
            except ValueError:
                age = None
        tx = {}
        for win, vals in (a.get("transactions", {}) or {}).items():
            if isinstance(vals, dict):
                tx[win] = {k: vals.get(k) for k in ("buys", "sells", "buyers", "sellers")}
        return cls(
            address=a.get("address", ""),
            name=a.get("name", "") or "",
            dex=((rel.get("dex", {}) or {}).get("data", {}) or {}).get("id", ""),
            base_token=base_id,
            quote_token=rel_id("quote_token"),
            base_symbol=(tok_attrs.get("symbol") or "").upper(),
            base_name=tok_attrs.get("name") or "",
            price_usd=_f(a.get("base_token_price_usd")),
            reserve_usd=_f(a.get("reserve_in_usd")),
            fdv_usd=_f(a.get("fdv_usd")),
            created_at=created,
            age_hours=age,
            price_change={k: _f(v) for k, v in (a.get("price_change_percentage", {}) or {}).items()},
            volume_usd={k: _f(v) for k, v in (a.get("volume_usd", {}) or {}).items()},
            transactions=tx,
            source=source,
        )

    def to_dict(self) -> dict:
        return {
            "address": self.address, "name": self.name, "dex": self.dex,
            "base_token": self.base_token, "base_symbol": self.base_symbol,
            "base_name": self.base_name, "price_usd": self.price_usd,
            "reserve_usd": self.reserve_usd, "fdv_usd": self.fdv_usd,
            "created_at": self.created_at, "age_hours": self.age_hours,
            "price_change": self.price_change, "volume_usd": self.volume_usd,
        }


class Fetcher:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self._interval = 60.0 / max(1, cfg.coingecko_rpm)
        self._lock = threading.Lock()
        self._next_at = 0.0
        self._cache = Path(cfg.cache_dir)
        self._cache.mkdir(parents=True, exist_ok=True)
        self.sources: list[str] = []

    # -- plumbing ---------------------------------------------------------
    def _throttle(self) -> None:
        with self._lock:
            now = time.monotonic()
            start = max(now, self._next_at)
            self._next_at = start + self._interval
            delay = start - now
        if delay > 0:
            time.sleep(delay)

    def _get(self, url: str, headers: dict, ttl: int) -> tuple[Any, str]:
        key = hashlib.sha256(url.encode()).hexdigest()
        cache_file = self._cache / f"{key}.json"
        if cache_file.exists():
            try:
                entry = json.loads(cache_file.read_text())
                if time.time() - entry["ts"] < ttl:
                    return entry["data"], entry["fetched_at"]
            except (json.JSONDecodeError, KeyError):
                pass
        fetched_at = utcnow_iso()
        last_err = ""
        for attempt in range(3):
            self._throttle()
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **headers})
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    data = json.loads(resp.read().decode("utf-8", "replace"))
                cache_file.write_text(json.dumps({"ts": time.time(), "fetched_at": fetched_at, "data": data}))
                return data, fetched_at
            except urllib.error.HTTPError as e:
                last_err = f"HTTP {e.code}"
                if e.code == 429:
                    time.sleep(4 * (attempt + 1))
                    continue
                break
            except Exception as e:  # connection errors etc.
                last_err = str(e)
                time.sleep(2 * (attempt + 1))
        raise RuntimeError(f"GET {url} failed: {last_err}")

    def _cg(self, path: str, ttl: int) -> tuple[Any, str]:
        headers = {"x-cg-pro-api-key": self.cfg.coingecko_api_key} if self.cfg.coingecko_plan == "pro" else {}
        return self._get(f"{self.cfg.coingecko_base}{path}", headers, ttl)

    def _onchain(self, path: str, ttl: int) -> tuple[Any, str, str]:
        """CoinGecko onchain first; GeckoTerminal keyless fallback on 401/403."""
        try:
            data, at = self._cg(f"/onchain{path}", ttl)
            return data, at, "CoinGecko API"
        except RuntimeError as e:
            if self.cfg.coingecko_plan == "pro" or ("401" not in str(e) and "403" not in str(e)):
                raise
            data, at = self._get(f"{GT_BASE}{path}", {}, ttl)
            return data, at, "GeckoTerminal API (CoinGecko onchain data, keyless fallback)"

    # -- endpoints ----------------------------------------------------------
    def pools(self, kind: str, pages: int) -> tuple[list[Pool], str]:
        """kind: new_pools | trending_pools"""
        out: list[Pool] = []
        fetched_at = ""
        for page in range(1, pages + 1):
            data, fetched_at, source = self._onchain(
                f"/networks/{NETWORK}/{kind}?page={page}&include=base_token,quote_token,dex", ttl=120)
            included = {}
            for inc in data.get("included", []) or []:
                if isinstance(inc, dict) and inc.get("id"):
                    included[inc["id"]] = inc
            for item in data.get("data", []) or []:
                out.append(Pool.from_payload(item, included, source))
            if source not in self.sources:
                self.sources.append(source)
        return out, fetched_at

    def pools_multi(self, addresses: list[str]) -> dict[str, Optional[float]]:
        """Current reserve for specific pools (survival re-check)."""
        if not addresses:
            return {}
        out: dict[str, Optional[float]] = {}
        for i in range(0, len(addresses), 30):
            chunk = addresses[i:i + 30]
            try:
                data, _, _ = self._onchain(
                    f"/networks/{NETWORK}/pools/multi/{','.join(chunk)}", ttl=120)
            except RuntimeError:
                continue
            for item in data.get("data", []) or []:
                a = item.get("attributes", {}) or {}
                if a.get("address"):
                    out[a["address"]] = _f(a.get("reserve_in_usd"))
        return out

    def categories(self) -> tuple[list[dict], str]:
        data, at = self._cg("/coins/categories", ttl=900)
        rows = []
        for row in data if isinstance(data, list) else []:
            if not isinstance(row, dict):
                continue
            rows.append({
                "id": row.get("id", ""), "name": row.get("name", ""),
                "market_cap": _f(row.get("market_cap")),
                "market_cap_change_24h": _f(row.get("market_cap_change_24h")),
                "volume_24h": _f(row.get("volume_24h")),
            })
        if "CoinGecko API" not in self.sources:
            self.sources.append("CoinGecko API")
        return rows, at

    def global_market(self) -> tuple[dict, str]:
        data, at = self._cg("/global", ttl=900)
        d = (data or {}).get("data", {}) if isinstance(data, dict) else {}
        return {
            "total_market_cap_usd": _f((d.get("total_market_cap") or {}).get("usd")),
            "market_cap_change_24h": _f(d.get("market_cap_change_percentage_24h_usd")),
            "btc_dominance": _f((d.get("market_cap_percentage") or {}).get("btc")),
            "active_cryptocurrencies": d.get("active_cryptocurrencies"),
        }, at

    def mint_authority(self, mint: str) -> dict:
        """Solana RPC spot-check: is the mint authority renounced?"""
        payload = {
            "jsonrpc": "2.0", "id": 1, "method": "getAccountInfo",
            "params": [mint, {"encoding": "jsonParsed"}],
        }
        req = urllib.request.Request(
            self.cfg.solana_rpc_url,
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                result = json.loads(resp.read().decode("utf-8", "replace")).get("result") or {}
            info = (((result.get("value") or {}).get("data") or {}).get("parsed") or {}).get("info") or {}
            return {
                "ok": True,
                "mint_authority": info.get("mintAuthority"),
                "freeze_authority": info.get("freezeAuthority"),
                "fetched_at": utcnow_iso(),
            }
        except Exception as e:
            return {"ok": False, "error": str(e), "fetched_at": utcnow_iso()}
