"""Daily closing prices from Binance."""

import pandas as pd
from binance.client import Client
from binance.exceptions import BinanceAPIException, BinanceRequestException
from requests.exceptions import RequestException

from crypto_backtest.data.retry import retry
from crypto_backtest.exceptions import ApiError, DataError

# Position of the useful fields in a Binance candle.
CLOSE_PRICE = 4
CLOSE_TIME = 6


def to_milliseconds(day: pd.Timestamp) -> int:
    """Convert a UTC day into a Binance timestamp."""
    return int(day.timestamp() * 1000)


def to_day(timestamp: int) -> pd.Timestamp:
    """Convert a Binance timestamp into a UTC day."""
    return pd.Timestamp(timestamp, unit="ms").normalize()


@retry(ApiError, attempts=3, wait=5)
def daily_closes(client: Client, pair: str, first_day: pd.Timestamp,
                 end: pd.Timestamp) -> tuple[pd.Timestamp, pd.DataFrame]:
    """Return the listing date of a pair and a table of its closing prices (date, close).

    :param client: python-binance client, no key needed
    :param pair: for example BTCUSDT
    :param first_day: first day to download
    :param end: last day to download
    """
    interval = Client.KLINE_INTERVAL_1DAY
    try:
        first_candle = client.get_klines(symbol=pair, interval=interval, startTime=0, limit=1)
        candles = client.get_historical_klines(
            pair, interval, to_milliseconds(first_day), to_milliseconds(end))
    except (BinanceAPIException, BinanceRequestException, RequestException) as error:
        raise ApiError(f"Binance request failed for {pair}: {error}") from error
    if not first_candle or not candles:
        raise DataError(f"No price for {pair} during the period")

    first_close = to_day(first_candle[0][CLOSE_TIME])
    closes = pd.DataFrame({
        "date": [to_day(candle[CLOSE_TIME]) for candle in candles],
        "close": [float(candle[CLOSE_PRICE]) for candle in candles],
    })
    expected_days = pd.date_range(max(first_day, first_close), end)
    if list(closes["date"]) != list(expected_days):
        raise DataError(f"Missing daily price for {pair}")
    return first_close, closes
