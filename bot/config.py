import json
import os
import logging

try:
    import redis
except ImportError:
    redis = None

logger = logging.getLogger(__name__)

SETTINGS_FILE = "settings.json"
REDIS_SETTINGS_KEY = os.environ.get("REDIS_SETTINGS_KEY", "movie_bot:settings")

DEFAULT_SETTINGS = {
    "API_ID": 0,
    "API_HASH": "",
    "BOT_TOKEN": "",
    "OWNER_ID": 0,
    "GROUP_ID": 0,
    "TOPIC_ID": None,
    "REQ_PER_USER": 1,
    "REQ_PER_DAY": 5,
    "REQ_PER_MONTH": 50,
    "CANCEL_TIMER_ENABLED": False,
    "CANCEL_TIMER_MINS": 10,
}

# Environment variable keys that should always override stored values when set.
ENV_INT_KEYS = ("API_ID", "OWNER_ID", "GROUP_ID", "TOPIC_ID", "REQ_PER_USER", "REQ_PER_DAY", "REQ_PER_MONTH", "CANCEL_TIMER_MINS")
ENV_STR_KEYS = ("API_HASH", "BOT_TOKEN")
ENV_BOOL_KEYS = ("CANCEL_TIMER_ENABLED",)
CREDENTIAL_ENV_KEYS = ("API_ID", "API_HASH", "BOT_TOKEN", "OWNER_ID", "GROUP_ID", "TOPIC_ID")

_redis_client = None
_redis_init_attempted = False
_dotenv_loaded = False


def _load_dotenv(path=".env"):
    """Load simple KEY=VALUE pairs from .env without overriding existing env vars."""
    global _dotenv_loaded
    if _dotenv_loaded:
        return
    _dotenv_loaded = True
    if not os.path.exists(path):
        return
    try:
        with open(path, "r", encoding="utf-8") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key:
                    os.environ.setdefault(key, value)
    except Exception as exc:
        logger.warning("Failed to read %s: %s", path, exc)


def get_redis_client():
    """Return a cached Redis client if REDIS_URL is configured, else None."""
    global _redis_client, _redis_init_attempted
    _load_dotenv()
    if _redis_init_attempted:
        return _redis_client

    _redis_init_attempted = True
    redis_url = os.environ.get("REDIS_URL", "").strip()
    if not redis_url:
        logger.info("REDIS_URL not set; using local JSON file storage.")
        return None

    if redis is None:
        logger.warning("redis package is not installed; falling back to local JSON storage.")
        return None

    try:
        client = redis.from_url(redis_url, decode_responses=True, socket_connect_timeout=5, socket_timeout=5)
        client.ping()
        _redis_client = client
        logger.info("Connected to Redis successfully.")
    except Exception as exc:
        logger.error("Failed to connect to Redis (%s); falling back to local JSON storage.", exc)
        _redis_client = None

    return _redis_client


def _parse_bool(value):
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def _parse_optional_int(value):
    if value is None or str(value).strip().lower() in ("", "none", "null"):
        return None
    return int(value)


def _read_local_settings():
    if not os.path.exists(SETTINGS_FILE):
        return {}
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception as exc:
        logger.warning("Could not read %s: %s", SETTINGS_FILE, exc)
        return {}


def _apply_env_overrides(config, keys_only=None):
    for key in ENV_INT_KEYS:
        if keys_only and key not in keys_only:
            continue
        val = os.environ.get(key)
        if val is not None and val.strip() != "":
            config[key] = _parse_optional_int(val) if key == "TOPIC_ID" else int(val)

    for key in ENV_STR_KEYS:
        if keys_only and key not in keys_only:
            continue
        val = os.environ.get(key)
        if val is not None and val.strip() != "":
            config[key] = val.strip()

    for key in ENV_BOOL_KEYS:
        if keys_only and key not in keys_only:
            continue
        val = os.environ.get(key)
        if val is not None and val.strip() != "":
            config[key] = _parse_bool(val)


def load_settings():
    """Load settings from defaults, local settings.json, Redis, and env overrides."""
    _load_dotenv()
    config = dict(DEFAULT_SETTINGS)
    config.update(_read_local_settings())

    # Apply all env overrides as initial baseline (for first-time Redis seeding).
    _apply_env_overrides(config)

    client = get_redis_client()
    if client is not None:
        try:
            raw = client.get(REDIS_SETTINGS_KEY)
            if raw:
                stored = json.loads(raw)
                if isinstance(stored, dict):
                    config.update(stored)
            else:
                # Seed Redis on first run without storing secret credentials if avoidable,
                # or store runtime settings + non-empty config so restarts keep everything.
                client.set(REDIS_SETTINGS_KEY, json.dumps(config))
        except Exception as exc:
            logger.error("Failed to load settings from Redis: %s", exc)

    # Always let explicit credential/target env vars take precedence over stored values.
    _apply_env_overrides(config, keys_only=CREDENTIAL_ENV_KEYS)
    return config


def save_settings(data):
    """Persist settings to Redis when configured, else fall back to local settings.json."""
    client = get_redis_client()
    if client is not None:
        try:
            client.set(REDIS_SETTINGS_KEY, json.dumps(data))
            return
        except Exception as exc:
            logger.error("Failed to save settings to Redis: %s", exc)

    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
    except Exception as exc:
        logger.warning("Could not write %s: %s", SETTINGS_FILE, exc)
