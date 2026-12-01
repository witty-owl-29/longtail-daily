"""Environment-driven configuration (stdlib only)."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass
class Config:
    coingecko_api_key: str = ""
    coingecko_plan: str = "demo"  # pro | demo
    coingecko_rpm: int = 12
    solana_rpc_url: str = "https://api.mainnet-beta.solana.com"
    cache_dir: str = ".cache"
    site_dir: str = "site"

    @classmethod
    def from_env(cls) -> "Config":
        key = os.environ.get("COINGECKO_API_KEY", "").strip()
        plan = os.environ.get("COINGECKO_PLAN", "").strip().lower()
        if plan not in ("pro", "demo"):
            plan = "pro" if key else "demo"
        rpm_env = os.environ.get("COINGECKO_RPM", "").strip()
        rpm = int(rpm_env) if rpm_env.isdigit() else (300 if plan == "pro" else 12)
        return cls(
            coingecko_api_key=key,
            coingecko_plan=plan,
            coingecko_rpm=rpm,
            solana_rpc_url=os.environ.get("SOLANA_RPC_URL", "").strip() or cls.solana_rpc_url,
            cache_dir=os.environ.get("LONGTAIL_DAILY_CACHE", "").strip() or ".cache",
            site_dir=os.environ.get("LONGTAIL_DAILY_SITE", "").strip() or "site",
        )

    @property
    def coingecko_base(self) -> str:
        return "https://pro-api.coingecko.com/api/v3" if self.coingecko_plan == "pro" else "https://api.coingecko.com/api/v3"

    @property
    def mode_label(self) -> str:
        return "CoinGecko Pro API" if self.coingecko_plan == "pro" else "CoinGecko Demo API (keyless, throttled)"
