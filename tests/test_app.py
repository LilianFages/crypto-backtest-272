"""Web application, tested without a browser and in a temporary home folder."""

import json
import os
import sys
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from streamlit.testing.v1 import AppTest

from crypto_backtest.__main__ import APP, main
from crypto_backtest.app.charts import to_excel
from crypto_backtest.exceptions import ApiError

DAILY_GROWTH = {"rising": 1.01, "falling": 0.99, "stable": 1.0}
CAPS = {"rising": 10, "falling": 30, "stable": 20}


def write_dataset(folder: Path) -> None:
    """Create a data set with three fictional coins."""
    days = pd.date_range("2026-01-01", "2026-03-31")
    folder.mkdir(parents=True)
    pd.DataFrame({"coin_id": list(CAPS), "first_close": days[0]}).to_csv(folder / "assets.csv", index=False)
    pd.concat([
        pd.DataFrame({"date": days, "coin_id": coin, "close": [100 * growth**i for i in range(len(days))]})
        for coin, growth in DAILY_GROWTH.items()
    ]).to_csv(folder / "prices.csv", index=False)
    pd.concat([
        pd.DataFrame({"available_date": days, "coin_id": coin, "cap_usd": cap}) for coin, cap in CAPS.items()
    ]).to_csv(folder / "caps.csv", index=False)
    (folder / "dataset.json").write_text(json.dumps({
        "name": "Demo", "start": "2026-03-01", "end": "2026-03-31", "universe": {"coins": list(CAPS)},
        "downloaded_date": "2026-04-01",
    }), encoding="utf-8")


class TestApp(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name) / "crypto-backtest" / "demo"
        patcher = patch("pathlib.Path.home", return_value=Path(temporary.name))
        patcher.start()
        self.addCleanup(patcher.stop)

    def open_app(self, first_page):
        app = AppTest.from_file(APP, default_timeout=60)
        app.session_state["first_page"] = first_page
        return app.run()

    def click(self, app, label):
        button, = [button for button in app.button if button.label == label]
        button.click().run()
        self.assertFalse(app.exception)

    def test_run_two_backtests(self):
        write_dataset(self.folder)
        app = self.open_app("backtest")
        app.slider(key="setting_top_n_demo").set_value(1).run()
        self.click(app, "Lancer le backtest")
        self.assertEqual(app.metric[0].value, "-26,0 %")  # Largest coin: 0.99 ** 30 - 1.
        app.radio(key="setting_signal").set_value("momentum").run()
        self.click(app, "Lancer le backtest")
        self.assertEqual(app.metric[0].value, "34,8 %")   # Rising coin: 1.01 ** 30 - 1.
        self.assertEqual(len(app.session_state["runs"]), 2)

    def test_error_is_shown_in_the_page(self):
        write_dataset(self.folder)
        app = self.open_app("backtest")
        app.slider(key="setting_max_weight").set_value(10).run()  # 2 coins at 10% cannot reach 100%.
        self.click(app, "Lancer le backtest")
        self.assertIn("n'a pas pu être lancé", app.error[0].value)

    def test_application_opens_without_data(self):
        for page in ["data", "backtest"]:
            with self.subTest(page=page):
                self.assertFalse(self.open_app(page).exception)

    def test_status_of_the_key(self):
        with patch.dict(os.environ, {"COINGECKO_API_KEY": ""}):
            self.assertIn("Aucune clé", self.open_app("data").error[0].value)
        with patch.dict(os.environ, {"COINGECKO_API_KEY": "my-key"}):
            self.assertIn("détectée", self.open_app("data").success[0].value)

    def test_themes_are_not_available(self):
        with patch("crypto_backtest.app.data_page.CoinGecko.themes", side_effect=ApiError("no answer")):
            app = self.open_app("data")
            app.segmented_control[0].set_value("Un thème").run()
        self.assertFalse(app.exception)
        self.assertIn("CoinGecko ne répond pas", app.error[-1].value)

    def test_deletion_needs_a_confirmation(self):
        write_dataset(self.folder)
        app = self.open_app("data")
        self.click(app, "Supprimer")
        self.assertIn("Supprimer définitivement", [button.label for button in app.button])
        self.assertTrue(self.folder.exists())

    def test_excel_file_contains_the_table(self):
        table = pd.DataFrame({"coin": [0.25, 0.75]}, index=["a", "b"])
        pd.testing.assert_frame_equal(pd.read_excel(BytesIO(to_excel(table)), index_col=0), table)

    def test_command_starts_streamlit(self):
        with patch("crypto_backtest.__main__.cli.main", return_value=0), patch.object(sys, "argv", []):
            with self.assertRaises(SystemExit):
                main()
            self.assertEqual(sys.argv[:3], ["streamlit", "run", str(APP)])


if __name__ == "__main__":
    unittest.main()
