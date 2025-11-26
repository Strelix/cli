import click
import time
import requests
import random

from strelix.__version__ import __version__

from .config import load_config, save_config, get_base_url
from .oauth import get_valid_access_token

RANDOM_WORD_LIST = [
    "apple", "banana", "cherry", "dog", "cat", "fish",
    "blue", "red", "green", "sun", "moon", "star",
    "cloud", "sky", "tree", "rock", "river",
    "bird", "silver", "purple"
]


def generate_subdomain(num_words=3):
    return '-'.join(random.choices(RANDOM_WORD_LIST, k=num_words))

def debug(ctx, *msg):
    if ctx.obj.get("verbose"):
        click.echo("[DEBUG]" + " ".join(str(m) for m in msg))

@click.group()
@click.option('--base-url', help="Override the API base URL")
@click.option('-v', '--verbose', is_flag=True, help="Enable verbose debug logs")
@click.version_option(__version__, prog_name="strelix")
@click.pass_context
def cli(ctx, base_url, verbose):
    """strelix CLI for webhook forwarding"""
    ctx.obj = {
        "base_url": base_url,
        "verbose": verbose,
    }


@cli.group()
def sync():
    """Sync files with your Strelix cloud."""
    pass

from strelix.commands.sync import pull, push

sync.add_command(pull)
sync.add_command(push)

@cli.command()
@click.pass_context
def login(ctx):
    """Log in to Strelix via OAuth Device Flow."""
    base_url = ctx.obj.get("base_url")
    from .oauth import login
    login(base_url_override=base_url, verbose=ctx.obj.get("verbose"))


@cli.command()
@click.option('--subdomain', help="Subdomain to listen on")
@click.option('--port', type=int, help="Local port to forward deliveries to")
def listen(ctx, subdomain, port):
    base_url = ctx.obj.get("base_url")

    cfg = load_config()

    base_url = get_base_url(base_url)

    if subdomain:
        cfg["subdomain"] = subdomain
    elif "subdomain" not in cfg:
        cfg["subdomain"] = generate_subdomain()
        click.echo(f"Generated subdomain: {cfg['subdomain']}")
    subdomain = cfg["subdomain"]

    if port:
        cfg["port"] = port
    elif "port" not in cfg:
        click.echo("Port not set. Use --port to specify.")
        raise SystemExit(1)
    port = cfg["port"]

    save_config(cfg)

    click.echo(f"Listening on https://{subdomain}.hook.strelix.dev")
    click.echo(f"Forwarding -> localhost:{port}")
    click.echo("Press Ctrl+C to stop.\n")

    last_id = None

    while True:
        try:
            params = {}
            if last_id:
                params["since"] = str(last_id)

            r = requests.get(f"{base_url}/api/hooks/{subdomain}/pull/", params=params)
            r.raise_for_status()
            deliveries = r.json().get("deliveries", [])

            for d in deliveries:
                delivery_id = d["id"]
                path = d.get("path", "/")
                forward_url = f"http://localhost:{port}/{path}"

                click.echo(f"[{delivery_id}] Forwarding {d['method']} {path}")

                try:
                    resp = requests.request(
                        d["method"],
                        forward_url,
                        headers=d.get("headers", {}),
                        data=d.get("body", ""),
                        timeout=15
                    )
                    click.echo(f"  -> Delivered ({resp.status_code})")

                    requests.post(
                        f"{base_url}/api/hooks/{subdomain}/forwarded/",
                        json={"delivery_id": delivery_id}
                    )

                except Exception as e:
                    click.echo(f"  -> Failed: {e}")

                last_id = delivery_id

        except Exception as exc:
            click.echo(f"Polling failed: {exc}")

        time.sleep(2)


def main():
    cli()