"""Regression: provider query secrets must not enter captured application logs."""
import asyncio
import logging

import httpx

from app.logging_config import quiet_http_logging
from app.providers.twelvedata import TwelveDataProvider
from app.providers.base import ProviderError


def test_provider_request_does_not_log_api_key(caplog):
    secret = "regression-only-fake-provider-secret"

    async def run():
        transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"price": "123.45"}))
        async with httpx.AsyncClient(transport=transport) as client:
            provider = TwelveDataProvider(secret, client=client)
            quote = await provider.quote("XAU/USD")
            assert quote.last == 123.45

    with caplog.at_level(logging.DEBUG):
        quiet_http_logging()
        asyncio.run(run())
    assert secret not in caplog.text
    assert "apikey=" not in caplog.text
    assert logging.getLogger("httpx").level >= logging.WARNING
    assert logging.getLogger("httpcore").level >= logging.WARNING


def test_provider_network_error_does_not_repeat_secret():
    secret = "regression-only-fake-secret"

    async def run():
        def failure(request):
            raise httpx.RequestError("request failed " + str(request.url))
        async with httpx.AsyncClient(transport=httpx.MockTransport(failure)) as client:
            provider = TwelveDataProvider(secret, client=client)
            try:
                await provider.quote("XAU/USD")
            except ProviderError as error:
                assert secret not in str(error)
                assert error.__suppress_context__
            else:
                raise AssertionError("expected provider error")
    asyncio.run(run())
