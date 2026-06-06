import json
from datetime import datetime, timezone

import httpx
import pytest

from api_credit_budgeter.providers.elevenlabs import ElevenLabsAdapter
from api_credit_budgeter.providers.anthropic import AnthropicAdapter
from api_credit_budgeter.providers.openai import OpenAIAdapter
from api_credit_budgeter.providers.base import ProviderError


def _client(handler):
    transport = httpx.MockTransport(handler)
    return httpx.AsyncClient(transport=transport)


async def test_elevenlabs_normalizes():
    payload = {
        "character_count": 12345,
        "character_limit": 100000,
        "next_character_count_reset_unix": int(
            datetime(2026, 7, 1, tzinfo=timezone.utc).timestamp()
        ),
    }

    def handler(req):
        assert "xi-api-key" in req.headers
        return httpx.Response(200, json=payload)

    async with _client(handler) as c:
        snap = await ElevenLabsAdapter(api_key="k").fetch(c)
    assert snap.provider == "elevenlabs"
    assert snap.used == 12345
    assert snap.limit == 100000
    assert snap.units == "characters"
    assert snap.pct() == pytest.approx(12.345)


async def test_elevenlabs_missing_key():
    async with _client(lambda r: httpx.Response(200, json={})) as c:
        with pytest.raises(ProviderError):
            await ElevenLabsAdapter().fetch(c)


async def test_anthropic_admin_sums_tokens():
    payload = {
        "data": [
            {"results": [
                {"input_tokens": 100, "output_tokens": 50,
                 "cache_creation_input_tokens": 0, "cache_read_input_tokens": 10},
            ]},
            {"results": [
                {"input_tokens": 200, "output_tokens": 75,
                 "cache_creation_input_tokens": 5, "cache_read_input_tokens": 0},
            ]},
        ]
    }

    def handler(req):
        assert req.headers["x-api-key"] == "admin"
        return httpx.Response(200, json=payload)

    async with _client(handler) as c:
        snap = await AnthropicAdapter(
            api_key="admin", options={"monthly_cap_tokens": 1_000_000}
        ).fetch(c)
    assert snap.used == 440  # 100+50+0+10 + 200+75+5+0
    assert snap.limit == 1_000_000


async def test_anthropic_manual_mode_skips_network():
    async with _client(lambda r: httpx.Response(500)) as c:
        snap = await AnthropicAdapter(
            options={
                "mode": "manual",
                "manual_used": 42,
                "manual_limit": 100,
                "units": "usd",
            }
        ).fetch(c)
    assert snap.used == 42 and snap.limit == 100
    assert snap.units == "usd"


async def test_openai_admin_sums_tokens():
    payload = {
        "data": [
            {"results": [{"input_tokens": 1000, "output_tokens": 500}]},
            {"results": [{"input_tokens": 2000, "output_tokens": 750}]},
        ]
    }

    def handler(req):
        assert req.headers["Authorization"] == "Bearer admin"
        return httpx.Response(200, json=payload)

    async with _client(handler) as c:
        snap = await OpenAIAdapter(
            api_key="admin", options={"monthly_cap_tokens": 50_000_000}
        ).fetch(c)
    assert snap.used == 4250
