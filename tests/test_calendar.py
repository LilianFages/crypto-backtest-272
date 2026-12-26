from unittest import TestCase

import pandas as pd

from src.backtest.engine import rebalance_days
from src.exceptions import ConfigError


class TestCalendar(TestCase):
    def test_monthly_starts_immediately_and_rebalances_on_first_day(self):
        days = pd.date_range("2024-02-27", "2024-05-04")
        expected = {"2024-02-27", "2024-03-01", "2024-04-01", "2024-05-01"}
        self.assertEqual(rebalance_days(days, "monthly"), {pd.Timestamp(d) for d in expected})

    def test_monthly_does_not_duplicate_a_first_of_month_start(self):
        days = pd.date_range("2026-12-01", "2027-01-01")
        self.assertEqual(rebalance_days(days, "monthly"), {days[0], days[-1]})

    def test_weekly_is_anchored_to_the_first_day_including_end(self):
        days = pd.date_range("2026-12-29", "2027-01-12")
        self.assertEqual(rebalance_days(days, "weekly"), {days[0], days[7], days[-1]})

    def test_daily_includes_weekends_and_leap_day(self):
        days = pd.date_range("2024-02-27", "2024-03-04")
        self.assertEqual(rebalance_days(days, "daily"), set(days))
        self.assertEqual(len(rebalance_days(days, "daily")), 7)

    def test_unknown_frequency_is_rejected(self):
        with self.assertRaises(ConfigError):
            rebalance_days(pd.date_range("2026-03-01", periods=3), "hourly")
