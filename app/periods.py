from datetime import datetime
from zoneinfo import ZoneInfo


NEW_YORK = ZoneInfo("America/New_York")
NAMES = {
    "weekday": "weekday",
    "saturday": "Saturday",
    "sunday": "Sunday",
    "night": "night",
}


def get_period(moment=None):
    moment = moment or datetime.now(NEW_YORK)

    # Night trains run the same way all week, from 11 pm to 6 am
    if moment.hour >= 23 or moment.hour < 6:
        return "night"

    if moment.weekday() == 5:
        return "saturday"

    if moment.weekday() == 6:
        return "sunday"

    return "weekday"