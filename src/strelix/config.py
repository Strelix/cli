import json
import time
from pathlib import Path

CONFIG_FILE = Path.home() / ".strelix" / ".strelix.json"
DEFAULT_BASE_URL = "https://hook.strelix.dev"

CLIENT_ID = "pCwiY3dHe8KDSqrSieaXDDyTk53LJrqDpEFRt7yJ"
DEVICE_CODE_ENDPOINT = f"/o/authorize/?client_id={CLIENT_ID}&response_type=code&redirect_uri=http://127.0.0.1:22005"
TOKEN_ENDPOINT = "/o/token/"

def load_config():
    if CONFIG_FILE.exists():
        return json.loads(CONFIG_FILE.read_text())
    return {}


def save_config(cfg):
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2))


def get_base_url(cli_provided=None):
    cfg = load_config()

    if cli_provided:
        cfg["base_url"] = cli_provided
        save_config(cfg)
        return cli_provided

    return cfg.get("base_url", DEFAULT_BASE_URL)

def token_expired(cfg):
    return time.time() > cfg.get("expires_at", 0)
