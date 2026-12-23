import json
import logging
import os
import time
from bot.config import get_redis_client

logger = logging.getLogger(__name__)

DB_FILE = "db.json"
REDIS_DB_KEY = os.environ.get("REDIS_DB_KEY", "movie_bot:db")


def _default_db():
    return {"admins": [], "requests": {}, "request_counter": 0}


def _read_local_db():
    if not os.path.exists(DB_FILE):
        return _default_db()
    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                data.setdefault("admins", [])
                data.setdefault("requests", {})
                data.setdefault("request_counter", 0)
                return data
    except Exception as exc:
        logger.warning("Failed to read %s: %s", DB_FILE, exc)
    return _default_db()


class Database:
    @staticmethod
    def load():
        client = get_redis_client()
        if client is not None:
            try:
                raw = client.get(REDIS_DB_KEY)
                if raw:
                    data = json.loads(raw)
                    if isinstance(data, dict):
                        data.setdefault("admins", [])
                        data.setdefault("requests", {})
                        data.setdefault("request_counter", 0)
                        return data
                # Seed Redis from local db.json on first run if present.
                seed = _read_local_db()
                client.set(REDIS_DB_KEY, json.dumps(seed))
                return seed
            except Exception as exc:
                logger.error("Failed to load database from Redis: %s", exc)

        return _read_local_db()

    @staticmethod
    def save(data):
        client = get_redis_client()
        if client is not None:
            try:
                client.set(REDIS_DB_KEY, json.dumps(data))
            except Exception as exc:
                logger.error("Failed to save database to Redis: %s", exc)

        try:
            with open(DB_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4)
        except Exception as exc:
            logger.warning("Failed to write %s: %s", DB_FILE, exc)

    @staticmethod
    def is_admin(user_id, owner_id):
        data = Database.load()
        return user_id == owner_id or user_id in data.get("admins", [])

    @staticmethod
    def add_admin(user_id):
        data = Database.load()
        if user_id not in data["admins"]:
            data["admins"].append(user_id)
            Database.save(data)

    @staticmethod
    def remove_admin(user_id):
        data = Database.load()
        if user_id in data.get("admins", []):
            data["admins"].remove(user_id)
            Database.save(data)

    @staticmethod
    def create_request(req_data):
        data = Database.load()
        data["request_counter"] += 1
        req_id = str(data["request_counter"])
        req_data["req_id"] = req_id
        req_data["status"] = "Open"
        req_data["timestamp"] = time.time()
        data["requests"][req_id] = req_data
        Database.save(data)
        return req_id

    @staticmethod
    def get_request(req_id):
        data = Database.load()
        return data["requests"].get(str(req_id))

    @staticmethod
    def update_request(req_id, key, value):
        data = Database.load()
        if str(req_id) in data["requests"]:
            data["requests"][str(req_id)][key] = value
            Database.save(data)


db = Database()
