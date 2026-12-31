from datetime import datetime

import pytest

from app.periods import get_period


@pytest.mark.parametrize("moment, period", [
    (datetime(2026, 12, 28, 9), "weekday"),
    (datetime(2026, 12, 26, 14), "saturday"),
    (datetime(2026, 12, 27, 14), "sunday"),
    (datetime(2026, 12, 28, 23), "night"),
    (datetime(2026, 12, 27, 2), "night"),
])
def test_picks_the_right_period(moment, period):
    assert get_period(moment) == period