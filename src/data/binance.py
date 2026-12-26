"""Completed Binance spot candles, in UTC."""

import pandas as pd
from binance.exceptions import BinanceAPIException, BinanceRequestException
from requests.exceptions import RequestException

from ..exceptions import DataError
from .market import positive_values


def daily_closes(client, pair: str, first_day, end) -> tuple[pd.Timestamp, pd.Series]:
    """Distinguish a recent listing from a missing first observation."""
    interval = "1d"
    start_ms = int(first_day.tz_localize("UTC").timestamp() * 1000)
    stop_ms = int((end + pd.Timedelta(days=1)).tz_localize("UTC").timestamp() * 1000) - 1
    try:
        first = client.get_klines(symbol=pair, interval=interval, startTime=0, limit=1)
        if not first:
            raise DataError(f"No listing date for {pair}")
        first_close = pd.Timestamp(first[0][6], unit="ms").normalize()
        if pd.isna(first_close):
            raise DataError(f"Invalid listing date for {pair}")
        if first_close > end:
            return first_close, pd.Series(dtype=float)
        # Omitting limit lets python-binance paginate the full historical range.
        rows = client.get_historical_klines(pair, interval, start_ms, stop_ms)
        dates = pd.to_datetime([row[6] for row in rows], unit="ms", utc=True).tz_localize(None)
        closes = pd.Series([float(row[4]) for row in rows], index=dates.normalize(), dtype=float)
    except (BinanceAPIException, BinanceRequestException, RequestException) as error:
        raise DataError(f"Binance request failed for {pair}: {error}") from error
    except (IndexError, KeyError, TypeError, ValueError, OverflowError) as error:
        raise DataError(f"Invalid Binance candle for {pair}: {error}") from error
    expected = pd.date_range(max(first_day, first_close), end, freq="D")
    if not closes.index.as_unit("ns").equals(expected.as_unit("ns")):
        raise DataError(f"Missing, duplicate or out-of-order daily candles for {pair}")
    return first_close, positive_values(closes, pair)
