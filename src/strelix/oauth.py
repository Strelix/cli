import json
import time
import requests
import click
import urllib.parse
from http.server import HTTPServer, BaseHTTPRequestHandler
import secrets
import hashlib
import base64

from .config import load_config, save_config, CLIENT_ID, TOKEN_ENDPOINT, get_base_url

REDIRECT_PORT = 22005
REDIRECT_PATH = "/auth/callback/"

def log(verbose, *msg):
    if verbose:
        click.echo("[debug] " + " ".join(str(m) for m in msg))

def generate_pkce_pair():
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
    return verifier, challenge

def token_expired(cfg):
    return not cfg.get("expires_at") or time.time() > cfg.get("expires_at")

def get_valid_access_token():
    cfg = load_config()

    if not cfg.get("access_token"):
        click.echo("No access token found. Run `strelix login` to log in.")
        return None

    if not token_expired(cfg):
        return cfg["access_token"]

    refresh_token = cfg.get("refresh_token")

    if not refresh_token:
        click.echo("No refresh token found. Run `strelix login` to log in.")
        return None

    resp = requests.post(
        f"{get_base_url()}{TOKEN_ENDPOINT}",
        headers={"Content-Type": "application/json"},
        data=json.dumps({
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": CLIENT_ID,
        })
    )

    if resp.status_code != 200:
        click.echo(f"Failed to refresh token. Please run `strelix login` again")
        return None

    tk = resp.json()
    cfg["access_token"] = tk["access_token"]

    if refresh_token := tk.get("refresh_token"):
        cfg["refresh_token"] = refresh_token

    cfg["expires_at"] = time.time() + tk.get("expires_in", 3600)

    save_config(cfg)

    return cfg["access_token"]

class OAuthCallbackHandler(BaseHTTPRequestHandler):
    code = None
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != REDIRECT_PATH:
            click.echo(f"Unexpected redirect path: {parsed.path}")
            print(parsed.path)
            self.send_response(405)
            self.end_headers()
            return

        qs = urllib.parse.parse_qs(parsed.query)
        OAuthCallbackHandler.code = qs.get("code", [None])[0]

        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"<h1>Login complete! You can close this tab.</h1>")

    def log_message(self, format, *args):
        return  # suppress default logging

def wait_for_code(verbose=False):
    server = HTTPServer(("127.0.0.1", REDIRECT_PORT), OAuthCallbackHandler)
    log(verbose, f"Started temporary redirect listener on port {REDIRECT_PORT}")

    try:
        # This will block until one GET request is received
        server.handle_request()
    finally:
        server.server_close()
        log(verbose, "Temporary redirect listener stopped")

    code = OAuthCallbackHandler.code
    if not code:
        raise RuntimeError("No authorization code received")
    return code


def login(verbose=False, base_url_override=None):
    base_url = get_base_url(base_url_override)
    log(verbose, f"Using base URL {base_url}")

    verifier, challenge = generate_pkce_pair()
    redirect_uri = f"http://127.0.0.1:{REDIRECT_PORT}{REDIRECT_PATH}"

    auth_url = (
        f"{base_url}/o/authorize/"
        f"?response_type=code&client_id={CLIENT_ID}"
        f"&redirect_uri={urllib.parse.quote(redirect_uri)}"
        f"&code_challenge={challenge}&code_challenge_method=S256"
    )

    click.echo("\n=== Login Required ===")
    click.echo(f"Open this URL in your browser:\n{auth_url}\n")
    click.echo("After login, the browser will redirect to a temporary local server.")

    code = wait_for_code(verbose)
    log(verbose, "Received authorization code:", code)

    resp = requests.post(
        f"{base_url}{TOKEN_ENDPOINT}",
        headers={"Content-Type": "application/json"},
        data=json.dumps({
            "grant_type": "authorization_code",
            "code": code,
            "client_id": CLIENT_ID,
            "redirect_uri": redirect_uri,
            "code_verifier": verifier,
        })
    )

    if resp.status_code != 200:
        click.echo(f"Failed to exchange code for token: {resp.text}")
        return None

    tk = resp.json()
    cfg = load_config()
    cfg["access_token"] = tk["access_token"]
    cfg["refresh_token"] = tk.get("refresh_token")
    cfg["expires_at"] = time.time() + tk.get("expires_in", 3600)
    save_config(cfg)

    click.echo("Login successful!")
    return tk["access_token"]
