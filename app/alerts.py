import json
import time
from datetime import datetime

import pytz

from app.mta_client import get_feed
from app.redis_client import redis_client


ALERTS_URL = "https://api-endpoint.mta.info/Dataservice/mtagtfsfeeds/camsys%2Fsubway-alerts"
CACHE_KEY = "service_alerts"
CACHE_SECONDS = 60
UPCOMING_DAYS = 7

ny_tz = pytz.timezone("America/New_York")


def get_english_text(field):
    for translation in field.translation:
        if translation.language in ("en", ""):
            return translation.text

    return ""


def find_period(periods, now):
    # An alert can have several periods, so use the current one or the next one
    limit = now + UPCOMING_DAYS * 24 * 60 * 60
    upcoming = []

    for period in periods:
        # An end time of 0 means the alert has no end yet
        if period.start <= now and (period.end == 0 or period.end > now):
            return "current", period

        if now < period.start <= limit:
            upcoming.append(period)

    if upcoming:
        return "upcoming", min(upcoming, key=lambda period: period.start)

    return None, None


def format_time(timestamp):
    if not timestamp:
        return None

    return datetime.fromtimestamp(timestamp, ny_tz).isoformat()


def extract_alerts(feed, now):
    alerts = []

    for entity in feed.entity:
        if not entity.HasField("alert"):
            continue

        status, period = find_period(entity.alert.active_period, now)

        if status is None:
            continue

        routes = {
            item.route_id
            for item in entity.alert.informed_entity
            if item.route_id
        }

        alerts.append({
            "status": status,
            "planned": "planned_work" in entity.id,
            "routes": sorted(routes),
            "title": get_english_text(entity.alert.header_text),
            "details": get_english_text(entity.alert.description_text),
            "starts": format_time(period.start),
            "ends": format_time(period.end),
        })

    return sorted(alerts, key=lambda alert: alert["starts"] or "")


def get_alerts():
    cached = redis_client.get(CACHE_KEY)

    if cached is not None:
        return json.loads(cached)

    alerts = extract_alerts(get_feed(url=ALERTS_URL), int(time.time()))
    redis_client.set(CACHE_KEY, json.dumps(alerts), ex=CACHE_SECONDS)

    return alerts