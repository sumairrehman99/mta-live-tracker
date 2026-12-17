import os
import time
import json
from confluent_kafka import Producer

from app.mta_client import get_feed, FEEDS
from app.parser import extract_arrivals

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
TOPIC = "train-updates"


def create_producer():
    while True:
        try:
            producer = Producer({
                "bootstrap.servers": KAFKA_BOOTSTRAP_SERVERS
            })
            print("Kafka producer created")
            return producer
        except Exception as e:
            print("Kafka not ready:", e)
            time.sleep(5)


producer = create_producer()


def send_arrivals():
    for feed_name, url in FEEDS.items():
        try:
            feed = get_feed(url=url)
            arrivals = extract_arrivals(feed)
        except Exception as e:
            print(f"{feed_name} feed failed, skipping: {e}", flush=True)
            continue

        for arrival in arrivals:
            producer.produce(
                topic=TOPIC,
                key=arrival["stop_id"],
                value=json.dumps(arrival),
            )
            producer.poll(0)

        producer.flush()
        print(f"{feed_name}: sent {len(arrivals)} arrivals", flush=True)
       



if __name__ == "__main__":
    while True:
        send_arrivals()
        time.sleep(30)
