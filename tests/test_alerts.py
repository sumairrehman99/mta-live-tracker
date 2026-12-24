from google.transit import gtfs_realtime_pb2

from app.alerts import extract_alerts




NOW = 1767225600
HOUR = 60 * 60
DAY = 24 * HOUR


def make_feed():
    feed = gtfs_realtime_pb2.FeedMessage()
    feed.header.gtfs_realtime_version = "2.0"
    return feed


def add_alert(feed, alert_id, route_id, title, periods):
    entity = feed.entity.add()
    entity.id = alert_id
    entity.alert.informed_entity.add().route_id = route_id

    # The same text can appear twice, once with HTML
    html = entity.alert.header_text.translation.add()
    html.text = f"<p>{title}</p>"
    html.language = "en-html"

    plain = entity.alert.header_text.translation.add()
    plain.text = title
    plain.language = "en"

    for start, end in periods:
        period = entity.alert.active_period.add()
        period.start = start

        if end:
            period.end = end


def test_current_alert_without_an_end():
    feed = make_feed()
    add_alert(feed, "lmm:alert:1", "A", "A trains are delayed", [(NOW - HOUR, None)])

    alerts = extract_alerts(feed, NOW)

    assert len(alerts) == 1
    assert alerts[0]["status"] == "current"
    assert alerts[0]["planned"] is False
    assert alerts[0]["title"] == "A trains are delayed"
    assert alerts[0]["ends"] is None


def test_planned_work_uses_the_next_period():
    feed = make_feed()
    add_alert(feed, "lmm:planned_work:2", "L", "No L trains this weekend", [
        (NOW - 7 * DAY, NOW - 5 * DAY),
        (NOW + 2 * DAY, NOW + 4 * DAY),
    ])

    alerts = extract_alerts(feed, NOW)

    assert len(alerts) == 1
    assert alerts[0]["status"] == "upcoming"
    assert alerts[0]["planned"] is True
    assert alerts[0]["starts"].startswith("2026-01-02")


def test_old_and_distant_alerts_are_left_out():
    feed = make_feed()
    add_alert(feed, "lmm:alert:3", "G", "Finished", [(NOW - 2 * DAY, NOW - DAY)])
    add_alert(feed, "lmm:planned_work:4", "G", "Next month", [(NOW + 30 * DAY, None)])

    assert extract_alerts(feed, NOW) == []