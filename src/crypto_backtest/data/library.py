"""Data library: the data sets already downloaded by the user."""

import json
import shutil
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import pandas as pd

from crypto_backtest.data.api_source import ApiSource, utc_today
from crypto_backtest.data.universe import build_universe

DAY = pd.Timedelta(days=1)
HISTORY_DAYS = 360  # CoinGecko keeps 365 days of market caps.
WARM_UP_DAYS = 31   # Prices needed before the first backtest: 30 daily returns require 31 prices.


@dataclass(frozen=True)
class Dataset:
    """Description of one data set. The prices and market caps are in CSV files.

    name:            name shown to the user
    start, end:      first and last possible days of a backtest
    universe:        same dictionary as in the configuration of a backtest
    downloaded_date: day of the download
    folder:          name of the folder in the library
    """

    name: str
    start: str
    end: str
    universe: dict
    downloaded_date: str
    folder: str


class DataLibrary:
    """Folder that contains the data sets, outside of the package.

    By default, it is the folder crypto-backtest in the home folder of the user.
    """

    def __init__(self, directory: Path | None = None):
        self.directory = directory or Path.home() / "crypto-backtest"

    def path(self, dataset: Dataset) -> Path:
        """Return the folder of a data set."""
        return self.directory / dataset.folder

    def datasets(self) -> list[Dataset]:
        """Return the available data sets, the most recent first."""
        datasets = []
        for file in self.directory.glob("*/dataset.json"):
            description = json.loads(file.read_text(encoding="utf-8"))
            datasets.append(Dataset(folder=file.parent.name, **description))
        return sorted(datasets, key=lambda dataset: (dataset.downloaded_date, dataset.folder), reverse=True)

    def coins(self, dataset: Dataset) -> list[str]:
        """Return the IDs of the coins of a data set."""
        return sorted(pd.read_csv(self.path(dataset) / "assets.csv")["coin_id"])

    def download(self, name: str, universe: dict,
                 on_progress: Callable[[int, int], None] | None = None) -> Dataset:
        """Download the last 360 days of a universe in a new folder.

        :param name: name shown to the user
        :param universe: for example {"coins": ["bitcoin", "ethereum"]}
        :param on_progress: function called after each coin with the number of coins done and the total
        """
        end = utc_today() - DAY
        start = end - HISTORY_DAYS * DAY
        folder = f"{datetime.now():%Y-%m-%d_%Hh%Mm%S}"
        source = ApiSource(self.directory / folder, on_progress)
        source.load(build_universe(universe), start - WARM_UP_DAYS * DAY, start, end, need_caps=True)

        dataset = Dataset(name, f"{start:%Y-%m-%d}", f"{end:%Y-%m-%d}", universe,
                          f"{utc_today():%Y-%m-%d}", folder)
        description = asdict(dataset)
        del description["folder"]
        (self.path(dataset) / "dataset.json").write_text(json.dumps(description, indent=2), encoding="utf-8")
        return dataset

    def delete(self, dataset: Dataset) -> None:
        """Delete the files of a data set."""
        shutil.rmtree(self.path(dataset))
