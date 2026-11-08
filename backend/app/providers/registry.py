"""Builds the configured providers and resolves which one serves a given asset."""
from __future__ import annotations

from ..config import Settings
from .base import DataProvider
from .forexcom import ForexComProvider
from .oanda import OandaProvider
from .twelvedata import TwelveDataProvider


def build_providers(s: Settings) -> list[DataProvider]:
    available: dict[str, DataProvider] = {
        "oanda": OandaProvider(s.oanda_api_token, s.oanda_env, s.oanda_account_id),
        "forexcom": ForexComProvider(s.forexcom_username, s.forexcom_password, s.forexcom_app_key,
                                     s.forexcom_base_url, s.forexcom_auth_url),
        "twelvedata": TwelveDataProvider(s.twelvedata_api_key, s.twelvedata_credits_per_minute),
    }
    return [available[n.strip()] for n in s.providers if n.strip() in available]


def candidates_for(asset: dict, providers: list[DataProvider]) -> list[tuple[DataProvider, str]]:
    """Configured providers that have a symbol mapping for this asset, in priority order."""
    mapping = asset.get("provider_symbols") or {}
    out = []
    for p in providers:
        sym = mapping.get(p.name)
        if sym and p.configured():
            out.append((p, sym))
    return out
