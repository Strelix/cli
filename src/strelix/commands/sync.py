import os
from pathlib import Path

import click
import requests

from strelix import cli
from strelix.cli import sync
from strelix.config import get_base_url
from strelix.oauth import get_valid_access_token

@click.group(name="sync")
def sync_group():
    """Sync files with your Strelix cloud."""
    pass


def sha256(s):
    import hashlib
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

@sync.command()
@click.argument("key")
@click.argument("local_path")
@click.option("--override", is_flag=True)
@click.option("--dry-run", is_flag=True)
def pull(key, local_path, override, dry_run):
    """Pull remote file and write to local path."""
    token = get_valid_access_token()
    if not token:
        return

    base_url = get_base_url()

    resp = requests.get(
        f"{base_url}/api/files/{key}/",
        headers={"Authorization": f"Bearer {token}"}
    )

    if resp.status_code == 404:
        click.echo(f"No remote file stored under key '{key}'.")
        return

    remote = resp.json()["content"]

    # if local doesn't exist
    if not os.path.exists(local_path):
        if not dry_run:
            Path(local_path).write_text(remote)
        click.echo(f"Downloaded -> {local_path}")
        return

    local = Path(local_path).read_text()

    if local == remote:
        click.echo("Local and remote are identical.")
        return

    # Conflict
    click.echo("Local and remote differ.")

    if dry_run:
        print_diff(local, remote)
        return

    if not override:
        click.confirm("Overwrite local file?", abort=True)

    Path(local_path).write_text(remote)
    click.echo("Local file updated.")


@click.command()
@click.argument("key")
@click.argument("local_path")
@click.option("--override", is_flag=True)
@click.option("--dry-run", is_flag=True)
@click.pass_context
def push(ctx, key, local_path, override, dry_run):
    """Push a local file to a remote key."""
    click.echo(f"PUSH key={key} path={local_path}")


def init_sync_commands(sync_group):
    """Register sync subcommands with the sync group."""
    sync_group.add_command(pull)
    sync_group.add_command(push)

    print(sync_group)
