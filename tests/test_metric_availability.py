import asyncio

import pytest

from perp_md import DataUnavailable, Instrument, InstrumentUnavailable, InvalidResponse
from perp_md.adapters.ccxt import CcxtAdapter
from perp_md.adapters.funding import DeepcoinFundingAdapter
from perp_md.adapters.native.deepcoin import DeepcoinAdapter


class PublicTransport:
    def __init__(self, code):
        self.code = code

    async def get(self, url, params):
        return {"code": self.code, "data": []}


@pytest.mark.parametrize("adapter", [DeepcoinAdapter, DeepcoinFundingAdapter])
@pytest.mark.parametrize("code,exception", [
    (51001, InstrumentUnavailable), ("51002", InstrumentUnavailable), ("500", InvalidResponse)
])
def test_rejected_native_ids_are_distinct_from_invalid_responses(adapter, code, exception):
    with pytest.raises(exception):
        asyncio.run(adapter(PublicTransport(code)).fetch(
            Instrument("DEEPCOIN", "BASE-QUOTE-SWAP"), None, include_history=False
        ))


def test_delayed_ticker_cannot_supply_current_quantity():
    adapter = CcxtAdapter()
    market = Instrument("DERIBIT", "BASE-PERPETUAL")
    assert not adapter.capabilities(market).current
    assert not asyncio.run(adapter.runtime_features(market))
    with pytest.raises(DataUnavailable, match="eight-hour delay"):
        asyncio.run(adapter.fetch(market, None, include_history=False))
