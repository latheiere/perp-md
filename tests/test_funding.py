from __future__ import annotations

import asyncio
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from cdm import DerivationKind, FundingIntervalKind, FundingRateKind, TemporalMode

from perp_md import (
    ContractDirection,
    FundingClient,
    HistoryRange,
    Instrument,
    InvalidInstrument,
    InvalidResponse,
)
from perp_md.adapters import funding as funding_module
from perp_md.adapters.ccxt_funding import CcxtFundingAdapter
from perp_md.adapters.funding import (
    BitfinexFundingAdapter,
    BinanceFundingAdapter,
    BingxFundingAdapter,
    BybitFundingAdapter,
    DeepcoinFundingAdapter,
    GateFundingAdapter,
    HtxFundingAdapter,
    HyperliquidFundingAdapter,
    BtseFundingAdapter,
    GrvtFundingAdapter,
    KrakenFundingAdapter,
    KucoinFundingAdapter,
    LighterFundingAdapter,
    MexcFundingAdapter,
    OkxFundingAdapter,
    ToobitFundingAdapter,
    XtFundingAdapter,
    native_funding_adapters,
)

FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "native_funding.json").read_text()
)
ADDED_VENUES = json.loads(
    (Path(__file__).parent / "fixtures" / "native_added_venues.json").read_text()
)
BINGX = json.loads(
    (Path(__file__).parent / "fixtures" / "native_bingx.json").read_text()
)

FUNDING_EDGE_CASES = json.loads(
    (Path(__file__).parent / "fixtures" / "funding_edge_cases.json").read_text()
)


def test_native_funding_preserves_current_and_bounded_settled_history():
    async def handler(method, url, params):
        return (
            BINGX["funding_history"]
            if url.endswith("/fundingRate")
            else BINGX["premium_linear"]
        )

    adapter = BingxFundingAdapter(
        StubTransport(handler), request_interval_seconds=0
    )
    result = asyncio.run(
        adapter.fetch(
            instrument(
                "BINGX",
                symbol="BASE-QUOTE",
                contract_direction=ContractDirection.LINEAR,
            ),
            HistoryRange(1788220800000, 1788249600000),
            include_history=True,
        )
    )

    assert result.current.kind is FundingRateKind.INDICATIVE
    assert result.current.rate == 0.0001
    assert result.current.interval.duration_seconds == 28_800
    assert [point.rate for point in result.history] == [0.0002, 0.0003]
    assert result.history[1].interval.duration_seconds == 28_800
    assert result.history_issue is None


def test_native_malformed_funding_history_preserves_valid_current():
    async def handler(method, url, params):
        return (
            BINGX["malformed_history"]
            if url.endswith("/fundingRate")
            else BINGX["premium_linear"]
        )

    result = asyncio.run(
        BingxFundingAdapter(
            StubTransport(handler), request_interval_seconds=0
        ).fetch(
            instrument(
                "BINGX",
                symbol="BASE-QUOTE",
                contract_direction=ContractDirection.LINEAR,
            ),
            None,
            include_history=True,
        )
    )

    assert result.current.rate == 0.0001
    assert result.history == ()
    assert result.history_issue is not None


class StubTransport:
    def __init__(self, handler):
        self.handler = handler
        self.requests: list[tuple[str, str, dict[str, Any] | None]] = []

    async def get(self, url, params=None):
        self.requests.append(("GET", url, params))
        return await self.handler("GET", url, params)

    async def post(self, url, payload):
        self.requests.append(("POST", url, payload))
        return await self.handler("POST", url, payload)

    async def close(self):
        return None


class FakePacerTime:
    def __init__(self) -> None:
        self.current = 0.0
        self.sleep_durations: list[float] = []

    def clock(self) -> float:
        return self.current

    async def sleep(self, duration: float) -> None:
        self.sleep_durations.append(duration)
        self.current += duration
        await asyncio.sleep(0)


def instrument(venue: str, **values: Any) -> Instrument:
    defaults = {
        "venue": venue,
        "symbol": "BASEQUOTE",
        "base_currency": "BASE",
        "quote_currency": "QUOTE",
        "settlement_currency": "QUOTE",
        "contract_direction": ContractDirection.LINEAR,
        "contract_multiplier": 1,
    }
    return Instrument(**{**defaults, **values})


@pytest.mark.parametrize(
    ("adapter", "venue", "symbol", "fixture_key"),
    [
        (ToobitFundingAdapter, "TOOBIT", "BASE-SWAP-QUOTE", "toobit"),
        (LighterFundingAdapter, "LIGHTER", "7", "lighter"),
        (GrvtFundingAdapter, "GRVT", "BASE_QUOTE_Perp", "grvt"),
        (BtseFundingAdapter, "BTSE", "BASE-PERP-QUOTE", "btse"),
    ],
)
def test_ranked_native_funding_preserves_current_and_settled_protocol_semantics(
    adapter, venue, symbol, fixture_key
):
    fixture = ADDED_VENUES[fixture_key]

    async def handler(method, url, params):
        return fixture["funding_history"] if "history" in url.lower() or url.endswith("/funding") or url.endswith("/fundings") else fixture["funding_current" if "funding_current" in fixture else "current"]

    result = asyncio.run(
        adapter(StubTransport(handler), lambda: 1_700_000_100).fetch(
            instrument(venue, symbol=symbol), None, include_history=True
        )
    )

    assert result.current.rate == pytest.approx(0.0001)
    assert result.history[0].rate == pytest.approx(0.00008)
    assert result.history[0].kind is FundingRateKind.SETTLED


@pytest.mark.parametrize(
    ("adapter", "venue", "symbol", "fixture_key"),
    [
        (ToobitFundingAdapter, "TOOBIT", "BASE-SWAP-QUOTE", "toobit"),
        (LighterFundingAdapter, "LIGHTER", "7", "lighter"),
        (GrvtFundingAdapter, "GRVT", "BASE_QUOTE_Perp", "grvt"),
        (BtseFundingAdapter, "BTSE", "BASE-PERP-QUOTE", "btse"),
    ],
)
def test_ranked_native_funding_keeps_valid_current_when_history_is_malformed(
    adapter, venue, symbol, fixture_key
):
    fixture = ADDED_VENUES[fixture_key]

    async def handler(method, url, params):
        if "history" in url.lower() or url.endswith("/funding") or url.endswith("/fundings"):
            return {"unexpected": []}
        return fixture["funding_current" if "funding_current" in fixture else "current"]

    result = asyncio.run(
        adapter(StubTransport(handler), lambda: 1_700_000_100).fetch(
            instrument(venue, symbol=symbol), None, include_history=True
        )
    )

    assert result.current.rate == pytest.approx(0.0001)
    assert result.history == ()
    assert result.history_issue is not None


def test_identifier_cursor_history_uses_the_older_page_direction(monkeypatch):
    fixture = ADDED_VENUES["toobit"]
    pages = fixture["funding_history_pages"]
    monkeypatch.setattr(funding_module, "TOOBIT_FUNDING_HISTORY_LIMIT", 2)

    async def handler(method, url, params):
        if url.endswith("fundingRate"):
            return fixture["funding_current"]
        return pages[1] if params.get("fromId") == 3 else pages[0]

    transport = StubTransport(handler)
    result = asyncio.run(
        ToobitFundingAdapter(transport, lambda: 1_700_000_100).fetch(
            instrument("TOOBIT", symbol="BASE-SWAP-QUOTE"),
            HistoryRange(1_699_940_000_000),
            include_history=True,
        )
    )

    history_requests = [request for request in transport.requests if "history" in request[1]]
    assert history_requests[1][2] == {
        "symbol": "BASE-SWAP-QUOTE",
        "limit": 2,
        "fromId": 3,
    }
    assert [point.timestamp_ms for point in result.history] == [
        1_699_942_400_000,
        1_699_971_200_000,
        1_700_000_000_000,
    ]
    assert result.history_issue is None


def test_relative_current_and_settled_history_preserve_temporal_semantics():
    async def handler(method, url, params):
        if url.endswith("premiumIndex"):
            return FIXTURE["binance"]["current"]
        if url.endswith("fundingInfo"):
            return FIXTURE["binance"]["funding_info"]
        return FIXTURE["binance"]["history"]

    result = asyncio.run(
        BinanceFundingAdapter(StubTransport(handler)).fetch(
            instrument("BINANCE"), None, include_history=True
        )
    )

    assert result.current.kind is FundingRateKind.INDICATIVE
    assert result.current.sample.observed_at is not None
    assert result.current.sample.effective_at is None
    assert result.history[0].kind is FundingRateKind.SETTLED
    assert result.history[0].sample.effective_at is not None
    assert result.history[0].sample.observed_at is None
    assert result.current.interval.kind is FundingIntervalKind.EXPLICIT_DURATION
    assert result.current.interval.duration_seconds == 14_400
    assert result.history[0].interval.kind is FundingIntervalKind.UNSPECIFIED


def test_settlement_spacing_is_preserved_as_observed_window_evidence():
    history = [
        {"fundingTime": 1_000, "fundingRate": "0.1"},
        {"fundingTime": 2_000, "fundingRate": "0.2"},
    ]

    async def handler(method, url, params):
        if url.endswith("premiumIndex"):
            return {"lastFundingRate": "0.3", "time": 3_000}
        if url.endswith("fundingInfo"):
            return []
        return history

    result = asyncio.run(
        BinanceFundingAdapter(StubTransport(handler)).fetch(
            instrument("BINANCE"), None, include_history=True
        )
    )

    assert result.current.interval.kind is FundingIntervalKind.UNSPECIFIED
    assert result.history[0].interval.kind is FundingIntervalKind.UNSPECIFIED
    assert result.history[1].interval.kind is FundingIntervalKind.OBSERVED_WINDOW
    assert result.history[1].interval.duration_seconds == 1
    assert result.history[1].interval.window_start is not None


def test_current_settlement_boundaries_supply_cycle_duration_when_adjustment_is_absent():
    async def handler(method, url, params):
        if url.endswith("premiumIndex"):
            return {
                "lastFundingRate": "0.0001",
                "time": 28_900_000,
                "nextFundingTime": 57_600_000,
            }
        if url.endswith("fundingInfo"):
            return []
        return [{"fundingTime": 28_800_000, "fundingRate": "0.00009"}]

    result = asyncio.run(
        BinanceFundingAdapter(StubTransport(handler)).fetch(
            instrument("BINANCE"), None, include_history=False
        )
    )

    assert result.current.interval.kind is FundingIntervalKind.EXPLICIT_DURATION
    assert result.current.interval.duration_seconds == 28_800


def test_bounded_boundary_jitter_preserves_current_cycle_duration():
    fixture = FIXTURE["boundary_windows"]["current_with_bounded_jitter"]

    async def handler(method, url, params):
        if url.endswith("premiumIndex"):
            return fixture["snapshot"]
        if url.endswith("fundingInfo"):
            return []
        return fixture["latest_history"]

    result = asyncio.run(
        BinanceFundingAdapter(StubTransport(handler)).fetch(
            instrument("BINANCE"), None, include_history=False
        )
    )

    assert result.current.interval.kind is FundingIntervalKind.EXPLICIT_DURATION
    assert result.current.interval.duration_seconds == 14_400


def test_bounded_boundary_jitter_preserves_observed_history_duration():
    fixture = FIXTURE["boundary_windows"]["history_with_bounded_jitter"]

    async def handler(method, url, params):
        if url.endswith("premiumIndex"):
            return FIXTURE["binance"]["current"]
        if url.endswith("fundingInfo"):
            return []
        return fixture

    result = asyncio.run(
        BinanceFundingAdapter(StubTransport(handler)).fetch(
            instrument("BINANCE"), None, include_history=True
        )
    )

    assert result.history[1].interval.kind is FundingIntervalKind.OBSERVED_WINDOW
    assert result.history[1].interval.duration_seconds == 14_400
    assert result.history[1].timestamp_ms == fixture[1]["fundingTime"]
    assert result.history[1].interval.window_start is not None
    assert (
        int(result.history[1].interval.window_start.timestamp() * 1_000)
        == fixture[0]["fundingTime"]
    )


def test_current_cycle_boundary_jitter_outside_bound_remains_unspecified():
    fixture = FIXTURE["boundary_windows"]["current_outside_tolerance"]

    async def handler(method, url, params):
        if url.endswith("premiumIndex"):
            return fixture["snapshot"]
        if url.endswith("fundingInfo"):
            return []
        return fixture["latest_history"]

    result = asyncio.run(
        BinanceFundingAdapter(StubTransport(handler)).fetch(
            instrument("BINANCE"), None, include_history=False
        )
    )

    assert result.current.interval.kind is FundingIntervalKind.UNSPECIFIED


def test_ambiguous_history_window_is_rejected_as_partial_history():
    fixture = FIXTURE["boundary_windows"]["ambiguous_history"]

    async def handler(method, url, params):
        if url.endswith("premiumIndex"):
            return FIXTURE["binance"]["current"]
        if url.endswith("fundingInfo"):
            return []
        return fixture

    result = asyncio.run(
        BinanceFundingAdapter(StubTransport(handler)).fetch(
            instrument("BINANCE"), None, include_history=True
        )
    )

    assert result.history == ()
    assert result.history_issue is not None
    assert "unambiguous" in result.history_issue.message


def test_unavailable_interval_metadata_preserves_valid_current_snapshot():
    async def handler(method, url, params):
        if url.endswith("premiumIndex"):
            return FIXTURE["binance"]["current"]
        raise RuntimeError("interval endpoint unavailable")

    result = asyncio.run(
        BinanceFundingAdapter(StubTransport(handler)).fetch(
            instrument("BINANCE"), None, include_history=False
        )
    )

    assert result.current.rate == pytest.approx(0.0001)
    assert result.current.interval.kind is FundingIntervalKind.UNSPECIFIED


def test_malformed_history_preserves_current_funding():
    async def handler(method, url, params):
        if url.endswith("premiumIndex"):
            return FIXTURE["binance"]["current"]
        if url.endswith("fundingInfo"):
            return FIXTURE["binance"]["funding_info"]
        return FIXTURE["binance"]["malformed_history"]

    result = asyncio.run(
        BinanceFundingAdapter(StubTransport(handler)).fetch(
            instrument("BINANCE"), None, include_history=True
        )
    )

    assert result.current.rate == pytest.approx(0.0001)
    assert result.history == ()
    assert result.history_issue is not None
    assert result.history_issue.code == "history_unavailable"


def test_provider_reported_interval_is_not_applied_to_history_retroactively():
    async def handler(method, url, params):
        if url.endswith("tickers"):
            return FIXTURE["bybit"]["current"]
        return FIXTURE["bybit"]["history"]

    result = asyncio.run(
        BybitFundingAdapter(StubTransport(handler)).fetch(
            instrument("BYBIT"), None, include_history=True
        )
    )

    assert result.current.interval.kind is FundingIntervalKind.EXPLICIT_DURATION
    assert result.current.interval.duration_seconds == 28_800
    assert result.history[0].interval.kind is FundingIntervalKind.UNSPECIFIED


def test_rejected_history_is_structured_partial_success():
    async def handler(method, url, params):
        if url.endswith("tickers"):
            return FIXTURE["bybit"]["current"]
        return FIXTURE["bybit"]["rejected_history"]

    result = asyncio.run(
        BybitFundingAdapter(StubTransport(handler)).fetch(
            instrument("BYBIT"), None, include_history=True
        )
    )

    assert result.current.rate == pytest.approx(0.0001)
    assert result.history == ()
    assert result.history_issue is not None


def test_retrieval_timestamp_and_provider_interval_are_explicit():
    async def handler(method, url, params):
        if url.endswith("funding_rate"):
            return FIXTURE["gate"]["history"]
        return FIXTURE["gate"]["current"]

    result = asyncio.run(
        GateFundingAdapter(StubTransport(handler), lambda: 1_700_000_100).fetch(
            instrument("GATE"), None, include_history=True
        )
    )

    assert result.current.sample.observed_at is None
    assert (
        int(result.current.provider_evidence.retrieved_at.timestamp()) == 1_700_000_100
    )
    assert result.current.interval.kind is FundingIntervalKind.EXPLICIT_DURATION
    assert result.current.interval.duration_seconds == 28_800
    assert result.history[0].rate == pytest.approx(0.00009)


def test_endpoint_identity_requires_explicit_settlement_currency():
    adapter = GateFundingAdapter(StubTransport(None))
    with pytest.raises(InvalidInstrument, match="settlement_currency"):
        asyncio.run(
            adapter.fetch(
                instrument("GATE", settlement_currency=None),
                None,
                include_history=False,
            )
        )


def test_current_and_historical_provider_boundaries_preserve_distinct_evidence():
    async def handler(method, url, params):
        if url.endswith("funding-rate-history"):
            return FIXTURE["okx"]["history"]
        return FIXTURE["okx"]["current"]

    transport = StubTransport(handler)
    result = asyncio.run(
        OkxFundingAdapter(transport).fetch(
            instrument("OKX"), None, include_history=True
        )
    )

    assert result.current.kind is FundingRateKind.INDICATIVE
    assert result.current.sample.lineage.output.temporal_mode is TemporalMode.CURRENT
    assert result.current.timestamp_ms == 1_699_999_900_000
    assert result.current.interval.kind is FundingIntervalKind.EXPLICIT_DURATION
    assert result.current.interval.duration_seconds == 14_400
    assert result.history[0].interval.kind is FundingIntervalKind.UNSPECIFIED
    assert result.history[1].interval.kind is FundingIntervalKind.OBSERVED_WINDOW
    assert result.history[1].interval.duration_seconds == 28_800
    assert result.history == tuple(
        sorted(result.history, key=lambda point: point.timestamp_ms)
    )
    assert all(
        url.startswith("https://openapi.okx.com/")
        for _, url, _ in transport.requests
    )


def test_malformed_current_interval_boundaries_are_rejected():
    async def handler(method, url, params):
        return FIXTURE["okx"]["malformed_current"]

    with pytest.raises(InvalidResponse, match="interval boundaries"):
        asyncio.run(
            OkxFundingAdapter(StubTransport(handler)).fetch(
                instrument("OKX"), None, include_history=False
            )
        )


def test_malformed_settled_history_preserves_current_snapshot():
    async def handler(method, url, params):
        if url.endswith("funding-rate-history"):
            return FIXTURE["okx"]["malformed_history"]
        return FIXTURE["okx"]["current"]

    result = asyncio.run(
        OkxFundingAdapter(StubTransport(handler)).fetch(
            instrument("OKX"), None, include_history=True
        )
    )

    assert result.current.kind is FundingRateKind.INDICATIVE
    assert result.history == ()
    assert result.history_issue is not None
    assert result.history_issue.code == "history_unavailable"


def test_documented_hourly_frequency_is_explicit_interval_evidence():
    async def handler(method, url, params):
        return FIXTURE["hyperliquid"]

    result = asyncio.run(
        HyperliquidFundingAdapter(StubTransport(handler), lambda: 1_700_000_000).fetch(
            instrument("HYPERLIQUID"), None, include_history=True
        )
    )

    assert result.current.interval.kind is FundingIntervalKind.EXPLICIT_DURATION
    assert result.current.interval.duration_seconds == 3_600
    assert result.current.sample.lineage.output.temporal_mode is TemporalMode.SETTLED


def test_optional_abstraction_does_not_invent_time_or_numeric_interval_units():
    observation = CcxtFundingAdapter._observation(
        None,
        "0.0001",
        FundingRateKind.INDICATIVE,
        TemporalMode.CURRENT,
        CcxtFundingAdapter._reported_interval({"interval": 28_800_000}),
        retrieved_at_ms=1_700_000_000_000,
    )

    assert observation.sample.observed_at is None
    assert observation.sample.rate == Decimal("0.0001")
    assert observation.provider_evidence.retrieved_at is not None
    assert observation.interval.kind is FundingIntervalKind.UNSPECIFIED


def test_optional_raw_interval_with_explicit_minutes_is_preserved():
    interval = CcxtFundingAdapter._reported_interval(
        FIXTURE["optional"]["raw_interval_minutes"]
    )

    assert interval.kind is FundingIntervalKind.EXPLICIT_DURATION
    assert interval.duration_seconds == 28_800


@pytest.mark.parametrize(
    "value", FIXTURE["optional"]["malformed_interval_minutes"]
)
def test_optional_raw_interval_rejects_invalid_minute_values(value):
    with pytest.raises(InvalidResponse, match="invalid funding interval"):
        CcxtFundingAdapter._reported_interval(
            {"info": {"funding_interval_minutes": value}}
        )


def test_history_only_optional_runtime_keeps_settled_current_semantics():
    class Exchange:
        has = {
            "fetchFundingRate": False,
            "fetchFundingRateHistory": True,
        }

        async def fetch_funding_rate_history(self, symbol, *, since, limit):
            return [
                {
                    "timestamp": 1_700_000_000_000,
                    "fundingRate": "0.1234567890123456789",
                }
            ]

    class Adapter(CcxtFundingAdapter):
        async def _market(self, subject):
            return Exchange(), "EXACT-ENDPOINT-ID"

    result = asyncio.run(
        Adapter().fetch(
            instrument("DERIBIT"),
            None,
            include_history=False,
        )
    )

    assert result.current.kind is FundingRateKind.SETTLED
    assert result.current.sample.rate == Decimal("0.1234567890123456789")
    assert result.current.sample.lineage.output.temporal_mode is TemporalMode.SETTLED
    assert result.history == ()


def test_optional_history_normalization_failure_preserves_current_snapshot():
    class Exchange:
        has = {
            "fetchFundingRate": True,
            "fetchFundingRateHistory": True,
        }

        async def fetch_funding_rate(self, symbol):
            return {"timestamp": 1_700_000_000_000, "fundingRate": "0.0001"}

        async def fetch_funding_rate_history(self, symbol, *, since, limit):
            return [
                {"timestamp": 1_699_999_998_993, "fundingRate": "0.00008"},
                {"timestamp": 1_700_000_000_000, "fundingRate": "0.00009"},
            ]

    class Adapter(CcxtFundingAdapter):
        async def _market(self, subject):
            return Exchange(), "EXACT-ENDPOINT-ID"

    result = asyncio.run(
        Adapter().fetch(instrument("ASTER"), None, include_history=True)
    )

    assert result.current.sample.rate == Decimal("0.0001")
    assert result.history == ()
    assert result.history_issue is not None
    assert "unambiguous" in result.history_issue.message


@pytest.mark.parametrize(
    ("symbol", "direction", "expected_rate", "method_id"),
    [
        (
            "LINEAR-PERP",
            ContractDirection.LINEAR,
            0.0001,
            "perp_md.funding.absolute_to_relative.linear.v1",
        ),
        (
            "INVERSE-PERP",
            ContractDirection.INVERSE,
            -0.125,
            "perp_md.funding.absolute_to_relative.inverse.v1",
        ),
    ],
)
def test_absolute_current_funding_preserves_normalization_evidence(
    symbol, direction, expected_rate, method_id
):
    async def handler(method, url, params):
        return FIXTURE["kraken"]["current"]

    result = asyncio.run(
        KrakenFundingAdapter(StubTransport(handler)).fetch(
            instrument("KRAKEN", symbol=symbol, contract_direction=direction),
            None,
            include_history=False,
        )
    )

    assert result.current.rate == pytest.approx(expected_rate)
    assert result.current.interval.kind is FundingIntervalKind.EXPLICIT_DURATION
    assert result.current.interval.duration_seconds == 3_600
    final_step = result.current.sample.lineage.steps[-1]
    assert final_step.kind is DerivationKind.PROVIDER_FORMULA
    assert final_step.method_id == method_id
    assert result.current.provider_evidence.mark_price is not None


def test_full_retained_history_requires_start_without_losing_current():
    async def handler(method, url, params):
        return FIXTURE["kraken"]["current"]

    result = asyncio.run(
        KrakenFundingAdapter(StubTransport(handler)).fetch(
            instrument("KRAKEN", symbol="LINEAR-PERP"),
            None,
            include_history=True,
        )
    )

    assert result.current.rate == pytest.approx(0.0001)
    assert result.history_issue is not None
    assert result.history_issue.code == "history_range_required"


def test_sparse_full_retained_history_preserves_documented_funding_frequency():
    async def handler(method, url, params):
        if url.endswith("tickers"):
            return FIXTURE["kraken"]["current"]
        return FIXTURE["kraken"]["history"]

    result = asyncio.run(
        KrakenFundingAdapter(StubTransport(handler)).fetch(
            instrument("KRAKEN", symbol="LINEAR-PERP"),
            HistoryRange(1_699_970_000_000),
            include_history=True,
        )
    )

    assert [point.rate for point in result.history] == [0.00008, 0.00007, 0.00009]
    assert all(
        point.interval.kind is FundingIntervalKind.EXPLICIT_DURATION
        for point in result.history
    )
    assert all(point.interval.duration_seconds == 3_600 for point in result.history)


def test_funding_client_is_independent_from_open_interest_client():
    class Adapter:
        closed = False

        def supports(self, subject):
            return True

        def capabilities(self, subject):
            return BybitFundingAdapter(StubTransport(None)).capabilities(subject)

        async def fetch(self, subject, history, *, include_history):
            return await BybitFundingAdapter(StubTransport(handler)).fetch(
                subject, history, include_history=include_history
            )

        async def close(self):
            self.closed = True

    async def handler(method, url, params):
        return (
            FIXTURE["bybit"]["current"]
            if url.endswith("tickers")
            else FIXTURE["bybit"]["history"]
        )

    adapter = Adapter()
    client = FundingClient(
        adapters={"BYBIT": adapter}, transport=StubTransport(handler)
    )
    result = asyncio.run(client.fetch(instrument("BYBIT"), include_history=False))
    asyncio.run(client.close())

    assert result.current.rate == pytest.approx(0.0001)
    assert adapter.closed is True


@pytest.mark.parametrize(
    ("adapter", "venue", "symbol", "current_kind"),
    [
        (DeepcoinFundingAdapter, "DEEPCOIN", "BASE-QUOTE-SWAP", FundingRateKind.INDICATIVE),
        (KucoinFundingAdapter, "KUCOIN", "BASEQUOTEM", FundingRateKind.INDICATIVE),
        (HtxFundingAdapter, "HTX", "BASE-QUOTE", FundingRateKind.NEXT),
    ],
)
def test_added_native_funding_preserves_current_and_settled_history(
    adapter, venue, symbol, current_kind
):
    fixture = ADDED_VENUES[venue.lower()]

    async def handler(method, url, params):
        is_history = (
            "histor" in url
            or "fund-rate/history" in url
            or "contract/funding-rates" in url
        )
        return fixture["funding_history"] if is_history else fixture["funding_current"]

    result = asyncio.run(
        adapter(StubTransport(handler), lambda: 1_700_000_100).fetch(
            instrument(venue, symbol=symbol),
            HistoryRange(1_699_000_000_000, 1_700_100_000_000),
            include_history=True,
        )
    )

    assert result.current.kind is current_kind
    assert result.current.rate == pytest.approx(0.0001)
    assert result.history[0].kind is FundingRateKind.SETTLED
    assert result.history[0].rate == pytest.approx(0.00008)


@pytest.mark.parametrize(
    ("adapter", "venue", "symbol"),
    [
        (DeepcoinFundingAdapter, "DEEPCOIN", "BASE-QUOTE-SWAP"),
        (KucoinFundingAdapter, "KUCOIN", "BASEQUOTEM"),
        (HtxFundingAdapter, "HTX", "BASE-QUOTE"),
    ],
)
def test_added_native_malformed_funding_is_rejected(adapter, venue, symbol):
    async def handler(method, url, params):
        return ADDED_VENUES[venue.lower()]["malformed"]

    with pytest.raises((InvalidResponse, TypeError)):
        asyncio.run(
            adapter(StubTransport(handler)).fetch(
                instrument(venue, symbol=symbol), None, include_history=False
            )
        )


@pytest.mark.parametrize(
    ("adapter", "venue", "fixture_key"),
    [
        (MexcFundingAdapter, "MEXC", "mexc_funding"),
        (XtFundingAdapter, "XT", "xt"),
    ],
)
def test_native_next_rate_and_settled_history_preserve_provider_intervals(
    adapter, venue, fixture_key
):
    fixture = ADDED_VENUES[fixture_key]

    async def handler(method, url, params):
        if "history" in url or url.endswith("funding-rate-record"):
            if "page_num" in params:
                page = params["page_num"]
            else:
                page = 1 if "id" not in params else 2
            key = "history_pages" if venue == "MEXC" else "funding_history_pages"
            return fixture[key][page - 1]
        return fixture["current" if venue == "MEXC" else "funding_current"]

    transport = StubTransport(handler)
    result = asyncio.run(
        adapter(transport, lambda: 1_700_000_100).fetch(
            instrument(venue, symbol="BASE_QUOTE"),
            HistoryRange(1_699_900_000_000, 1_700_100_000_000),
            include_history=True,
        )
    )

    assert result.current.kind is FundingRateKind.NEXT
    assert result.current.sample.lineage.output.temporal_mode is TemporalMode.NEXT
    assert result.current.timestamp_ms == 1_700_028_800_000
    assert result.current.interval.kind is FundingIntervalKind.EXPLICIT_DURATION
    assert result.current.interval.duration_seconds == 28_800
    assert [point.kind for point in result.history] == [FundingRateKind.SETTLED] * 3
    assert [point.timestamp_ms for point in result.history] == [
        1_699_942_400_000,
        1_699_971_200_000,
        1_700_000_000_000,
    ]
    assert all(point.interval.duration_seconds == 28_800 for point in result.history)
    assert result.history_issue is None
    history_requests = [
        request
        for request in transport.requests
        if "history" in request[1] or request[1].endswith("funding-rate-record")
    ]
    assert len(history_requests) == 2
    if venue == "MEXC":
        assert [request[2]["page_num"] for request in history_requests] == [1, 2]
    else:
        assert history_requests[0][2] == {"symbol": "BASE_QUOTE", "limit": 200}
        assert history_requests[1][2] == {
            "symbol": "BASE_QUOTE",
            "limit": 200,
            "direction": "NEXT",
            "id": 3,
        }


def test_native_status_funding_is_current_only_and_uses_exact_endpoint_identity():
    fixture = ADDED_VENUES["bitfinex"]

    async def handler(method, url, params):
        assert url.endswith("/status/deriv")
        assert params == {"keys": "tBASEF0:QUOTEF0"}
        return fixture["funding_current"]

    transport = StubTransport(handler)
    adapter = BitfinexFundingAdapter(transport, lambda: 1_700_000_100)
    subject = instrument(
        "BITFINEX", symbol="BASEQUOTE", pair_symbol="tBASEF0:QUOTEF0"
    )
    result = asyncio.run(
        adapter.fetch(subject, HistoryRange(1_699_000_000_000), include_history=True)
    )

    assert result.current.kind is FundingRateKind.INDICATIVE
    assert result.current.sample.lineage.output.temporal_mode is TemporalMode.CURRENT
    assert result.current.timestamp_ms == 1_700_000_100_000
    assert result.current.interval.duration_seconds == 28_800
    assert result.history == ()
    assert result.history_issue is None
    assert len(transport.requests) == 1
    assert adapter.capabilities(subject).history is False


def test_proven_native_funding_routes_are_registered_without_optional_runtime():
    adapters = native_funding_adapters(StubTransport(None))

    assert isinstance(adapters["MEXC"], MexcFundingAdapter)
    assert isinstance(adapters["BINGX"], BingxFundingAdapter)
    assert isinstance(adapters["XT"], XtFundingAdapter)
    assert isinstance(adapters["BITFINEX"], BitfinexFundingAdapter)


@pytest.mark.parametrize(
    ("adapter", "venue", "fixture_key", "symbol", "fixture_name"),
    [
        (MexcFundingAdapter, "MEXC", "mexc_funding", "BASE_QUOTE", "malformed"),
        (XtFundingAdapter, "XT", "xt", "BASE_QUOTE", "funding_malformed"),
        (
            BitfinexFundingAdapter,
            "BITFINEX",
            "bitfinex",
            "BASEQUOTE",
            "funding_malformed",
        ),
    ],
)
def test_native_funding_rejects_mismatched_endpoint_identity(
    adapter, venue, fixture_key, symbol, fixture_name
):
    fixture = ADDED_VENUES[fixture_key]

    async def handler(method, url, params):
        return fixture[fixture_name]

    subject = instrument(
        venue,
        symbol=symbol,
        pair_symbol="tBASEF0:QUOTEF0" if venue == "BITFINEX" else None,
    )
    with pytest.raises(InvalidResponse):
        asyncio.run(adapter(StubTransport(handler)).fetch(subject, None, include_history=False))


@pytest.mark.parametrize(
    ("adapter", "venue", "current_fixture", "malformed_history"),
    [
        (
            MexcFundingAdapter,
            "MEXC",
            ADDED_VENUES["mexc_funding"]["current"],
            {"success": True, "code": 0, "data": {"resultList": "invalid"}},
        ),
        (
            XtFundingAdapter,
            "XT",
            ADDED_VENUES["xt"]["funding_current"],
            {"returnCode": 0, "result": {"items": "invalid"}},
        ),
    ],
)
def test_native_malformed_history_preserves_valid_current(
    adapter, venue, current_fixture, malformed_history
):
    async def handler(method, url, params):
        is_history = (params and "limit" in params) or "history" in url
        return malformed_history if is_history else current_fixture

    result = asyncio.run(
        adapter(StubTransport(handler)).fetch(
            instrument(venue, symbol="BASE_QUOTE"), None, include_history=True
        )
    )

    assert result.current.kind is FundingRateKind.NEXT
    assert result.history == ()
    assert result.history_issue is not None
    assert result.history_issue.code == "history_unavailable"


def test_page_number_history_accepts_zero_pages_for_an_empty_result():
    fixture = ADDED_VENUES["mexc_funding"]

    async def handler(method, url, params):
        return fixture["history_empty"] if "history" in url else fixture["current"]

    result = asyncio.run(
        MexcFundingAdapter(StubTransport(handler)).fetch(
            instrument("MEXC", symbol="BASE_QUOTE"),
            HistoryRange(1_699_000_000_000, 1_699_100_000_000),
            include_history=True,
        )
    )

    assert result.history == ()
    assert result.history_issue is None


def test_malformed_native_funding_history_preserves_current_snapshot():
    async def handler(method, url, params):
        return (
            ADDED_VENUES["deepcoin"]["malformed"]
            if url.endswith("fund-rate/history")
            else ADDED_VENUES["deepcoin"]["funding_current"]
        )

    result = asyncio.run(
        DeepcoinFundingAdapter(StubTransport(handler)).fetch(
            instrument("DEEPCOIN", symbol="BASE-QUOTE-SWAP"),
            None,
            include_history=True,
        )
    )

    assert result.current.rate == pytest.approx(0.0001)
    assert result.history == ()
    assert result.history_issue is not None
    assert result.history_issue.code == "history_unavailable"


@pytest.mark.parametrize(
    ("adapter", "venue", "symbol", "history_fixture"),
    [
        (
            DeepcoinFundingAdapter,
            "DEEPCOIN",
            "BASE-QUOTE-SWAP",
            "funding_history_empty",
        ),
        (
            KucoinFundingAdapter,
            "KUCOIN",
            "BASEQUOTEM",
            "funding_history_empty",
        ),
    ],
)
def test_successful_empty_native_funding_slice_is_not_a_history_failure(
    adapter, venue, symbol, history_fixture
):
    fixture = ADDED_VENUES[venue.lower()]

    async def handler(method, url, params):
        is_history = "fund-rate/history" in url or "contract/funding-rates" in url
        return fixture[history_fixture] if is_history else fixture["funding_current"]

    result = asyncio.run(
        adapter(StubTransport(handler), lambda: 1_700_000_100).fetch(
            instrument(venue, symbol=symbol),
            HistoryRange(1_699_000_000_000, 1_699_100_000_000),
            include_history=True,
        )
    )

    assert result.history == ()
    assert result.history_issue is None


def test_missing_native_funding_history_member_is_reported():
    fixture = ADDED_VENUES["kucoin"]

    async def handler(method, url, params):
        if "contract/funding-rates" in url:
            return {"code": "200000"}
        return fixture["funding_current"]

    result = asyncio.run(
        KucoinFundingAdapter(StubTransport(handler), lambda: 1_700_000_100).fetch(
            instrument("KUCOIN", symbol="BASEQUOTEM"),
            HistoryRange(1_699_000_000_000, 1_699_100_000_000),
            include_history=True,
        )
    )

    assert result.current.rate == pytest.approx(0.0001)
    assert result.history == ()
    assert result.history_issue is not None
    assert result.history_issue.code == "history_unavailable"


def test_flat_successful_native_funding_envelope_is_accepted():
    fixture = ADDED_VENUES["deepcoin"]

    async def handler(method, url, params):
        return (
            fixture["funding_history_flat"]
            if url.endswith("fund-rate/history")
            else fixture["funding_current"]
        )

    result = asyncio.run(
        DeepcoinFundingAdapter(StubTransport(handler), lambda: 1_700_000_100).fetch(
            instrument("DEEPCOIN", symbol="BASE-QUOTE-SWAP"),
            HistoryRange(1_699_000_000_000, 1_700_100_000_000),
            include_history=True,
        )
    )

    assert [point.sample.rate for point in result.history] == [Decimal("0.00008")]
    assert result.history_issue is None


def test_concurrent_funding_history_requests_do_not_overlap_or_bunch():
    fake_time = FakePacerTime()
    current_starts: list[float] = []
    history_starts: list[float] = []
    history_completions: list[float] = []
    active_history_requests = 0
    maximum_active_history_requests = 0

    async def handler(method, url, params):
        nonlocal active_history_requests, maximum_active_history_requests
        if url.endswith("fund-rate/history"):
            history_starts.append(fake_time.clock())
            active_history_requests += 1
            maximum_active_history_requests = max(
                maximum_active_history_requests, active_history_requests
            )
            await asyncio.sleep(0)
            fake_time.current += 0.05
            history_completions.append(fake_time.clock())
            active_history_requests -= 1
            return {
                "code": "0",
                "data": [
                    {
                        "rate": "0.00008",
                        "CreateTime": 1_699_971_200,
                    }
                ],
            }
        current_starts.append(fake_time.clock())
        return ADDED_VENUES["deepcoin"]["funding_current"]

    async def run_concurrently():
        adapter = DeepcoinFundingAdapter(
            StubTransport(handler), lambda: 1_700_000_100
        )
        adapter._history_pacer = funding_module.RequestPacer(
            funding_module.DEEPCOIN_FUNDING_HISTORY_REQUEST_INTERVAL_SECONDS,
            clock=fake_time.clock,
            sleep=fake_time.sleep,
        )
        return await asyncio.gather(
            adapter.fetch(
                instrument("DEEPCOIN", symbol="BASE-QUOTE-SWAP"),
                None,
                include_history=True,
            ),
            adapter.fetch(
                instrument("DEEPCOIN", symbol="ALT-QUOTE-SWAP"),
                None,
                include_history=True,
            ),
        )

    results = asyncio.run(run_concurrently())

    assert current_starts == pytest.approx([0.0, 0.0])
    assert maximum_active_history_requests == 1
    assert history_starts == pytest.approx([0.0, 0.25])
    assert history_completions == pytest.approx([0.05, 0.3])
    assert history_starts[1] - history_completions[0] == pytest.approx(0.2)
    assert fake_time.sleep_durations == pytest.approx([0.2])
    assert [[point.sample.rate for point in result.history] for result in results] == [
        [Decimal("0.00008")],
        [Decimal("0.00008")],
    ]


def test_paced_funding_history_pagination_preserves_every_page(monkeypatch):
    monkeypatch.setattr(funding_module, "DEEPCOIN_FUNDING_HISTORY_LIMIT", 2)
    fake_time = FakePacerTime()
    history_starts: list[float] = []
    requested_pages: list[int] = []

    async def handler(method, url, params):
        if not url.endswith("fund-rate/history"):
            return ADDED_VENUES["deepcoin"]["funding_current"]
        history_starts.append(fake_time.clock())
        requested_pages.append(params["page"])
        rows = {
            1: [
                {"rate": "0.00003", "CreateTime": 1_700_000_002},
                {"rate": "0.00002", "CreateTime": 1_700_000_001},
            ],
            2: [{"rate": "0.00001", "CreateTime": 1_700_000_000}],
        }[params["page"]]
        return {"code": "0", "data": rows}

    async def run_paginated_fetch():
        adapter = DeepcoinFundingAdapter(
            StubTransport(handler), lambda: 1_700_000_100
        )
        adapter._history_pacer = funding_module.RequestPacer(
            funding_module.DEEPCOIN_FUNDING_HISTORY_REQUEST_INTERVAL_SECONDS,
            clock=fake_time.clock,
            sleep=fake_time.sleep,
        )
        return await adapter.fetch(
            instrument("DEEPCOIN", symbol="BASE-QUOTE-SWAP"),
            None,
            include_history=True,
        )

    result = asyncio.run(run_paginated_fetch())

    assert requested_pages == [1, 2]
    assert history_starts == pytest.approx([0.0, 0.2])
    assert fake_time.sleep_durations == pytest.approx([0.2])
    assert [point.timestamp_ms for point in result.history] == [
        1_700_000_000_000,
        1_700_000_001_000,
        1_700_000_002_000,
    ]
    assert [point.sample.rate for point in result.history] == [
        Decimal("0.00001"),
        Decimal("0.00002"),
        Decimal("0.00003"),
    ]



def test_nanosecond_funding_timestamps_preserve_millisecond_buckets_without_float_rounding():
    fixture = FUNDING_EDGE_CASES["grvt"]
    async def handler(method, url, params):
        return fixture["submillisecond_history"] if url.endswith("/funding") else fixture["submillisecond_current"]
    result = asyncio.run(GrvtFundingAdapter(StubTransport(handler)).fetch(
        instrument("GRVT", symbol="BASE_QUOTE_Perp"), None, include_history=True
    ))
    assert result.current.timestamp_ms == 1700000000123
    assert result.history[0].timestamp_ms == 1699942400456
    assert result.history_issue is None


@pytest.mark.parametrize("value", [True, -1, "-1", "", "1.5", "NaN", "Infinity", 1700000000123999999.0])
def test_nanosecond_timestamp_validation_rejects_malformed_or_lossy_inputs(value):
    with pytest.raises(InvalidResponse, match="invalid source timestamp"):
        funding_module._nanoseconds_to_ms(value)


def test_invalid_nanosecond_current_is_rejected_and_partial_history_preserves_current():
    fixture = FUNDING_EDGE_CASES["grvt"]
    async def invalid_current(method, url, params):
        return fixture["malformed_timestamp"]
    with pytest.raises(InvalidResponse, match="invalid source timestamp"):
        asyncio.run(GrvtFundingAdapter(StubTransport(invalid_current)).fetch(
            instrument("GRVT", symbol="BASE_QUOTE_Perp"), None, include_history=False
        ))
    async def partial_history(method, url, params):
        if url.endswith("/funding"):
            return {"result": [{"instrument": "BASE_QUOTE_Perp", "funding_time": "invalid"}]}
        return fixture["submillisecond_current"]
    result = asyncio.run(GrvtFundingAdapter(StubTransport(partial_history)).fetch(
        instrument("GRVT", symbol="BASE_QUOTE_Perp"), None, include_history=True
    ))
    assert result.current.timestamp_ms == 1700000000123
    assert result.history == ()
    assert result.history_issue is not None


def test_current_and_history_funding_requests_share_one_paced_budget():
    fake = FakePacerTime()
    times = []
    fixture = ADDED_VENUES["mexc_funding"]
    async def handler(method, url, params):
        times.append(fake.clock())
        if url.endswith('/history'):
            return fixture['history_empty']
        return fixture['current']
    async def scenario():
        adapter = MexcFundingAdapter(StubTransport(handler), request_clock=fake.clock, sleep=fake.sleep)
        await asyncio.gather(*[
            adapter.fetch(instrument('MEXC', symbol='BASE_QUOTE'), None, include_history=True)
            for _ in range(3)
        ])
    asyncio.run(scenario())
    assert len(times) == 6
    assert all(b-a >= .15-1e-9 for a,b in zip(times,times[1:]))


def test_http_success_with_provider_throttling_is_retryable_and_not_cached():
    import httpx
    from perp_md.errors import RequestError
    from perp_md.transport import HttpxTransport
    fixture = ADDED_VENUES["mexc_funding"]
    async def scenario():
        calls = 0
        async def handler(request):
            nonlocal calls
            calls += 1
            return httpx.Response(200,json=FUNDING_EDGE_CASES['rate_limited'] if calls==1 else fixture['current'])
        transport=HttpxTransport()
        transport._http=httpx.AsyncClient(transport=httpx.MockTransport(handler))
        adapter=MexcFundingAdapter(transport,request_interval_seconds=0)
        subject=instrument('MEXC',symbol='BASE_QUOTE')
        with pytest.raises(RequestError) as error:
            await adapter.fetch(subject,None,include_history=False)
        assert error.value.provider_code=='510'
        result=await adapter.fetch(subject,None,include_history=False)
        assert result.current.rate==pytest.approx(.0001)
        assert calls==2
        await transport.close()
    asyncio.run(scenario())


def test_history_throttling_keeps_valid_current_and_a_retryable_provider_code():
    fixture=ADDED_VENUES['mexc_funding']
    async def handler(method,url,params):
        return FUNDING_EDGE_CASES['rate_limited'] if url.endswith('/history') else fixture['current']
    result=asyncio.run(MexcFundingAdapter(StubTransport(handler),request_interval_seconds=0).fetch(
        instrument('MEXC',symbol='BASE_QUOTE'),None,include_history=True
    ))
    assert result.current.rate==pytest.approx(.0001)
    assert result.history==()
    assert result.history_issue.retryable
    assert 'code=510' in result.history_issue.message
