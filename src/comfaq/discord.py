import json
import subprocess
from typing import Any
from urllib.request import Request, urlopen

from comfaq.changelog import changed_entries_between, entry_snapshot
from comfaq.entries import ENTRIES_DIR

MAX_MESSAGE_LENGTH = 1900
USER_AGENT = "DiscordBot (https://github.com/ncarrara/comfaq, 1.0)"
DISCORD_API_URL = "https://discord.com/api/v10"
CHANNEL_NAME = "comfaq-updates"
GUILD_TEXT_CHANNEL_TYPE = 0
STATUS_LABELS = {"added": "Added", "modified": "Modified", "deleted": "Deleted"}
ENTRY_SOURCES = {"faq": "comfaq", "clarification": "clarification", "gw_faq": "faq"}


def diff_base(before: str, after: str) -> str:
    is_ancestor = subprocess.run(["git", "merge-base", "--is-ancestor", before, after], capture_output=True, cwd=ENTRIES_DIR.parent)
    return before if is_ancestor.returncode == 0 else f"{after}^"


def entry_url(site_url: str, sheet: str, snapshot: dict) -> str:
    source = ENTRY_SOURCES[snapshot["type"]]
    return f"{site_url}/faq/entry/{source}:{'faq' if source == 'faq' else sheet}:{snapshot['id']}"


def build_message(before: str, after: str, branch: str, sheet: str, repo: str, site_url: str) -> dict | None:
    base = diff_base(before, after)
    changes = changed_entries_between(base, after)
    if not changes:
        return None
    lines = [f"ComFAQ updated on **{branch}**"]
    for status, label in STATUS_LABELS.items():
        snapshots = sorted(
            (entry_snapshot(base if status == "deleted" else after, path) for change_status, path in changes if change_status == status),
            key=lambda snapshot: snapshot["id"],
        )
        if snapshots:
            lines.append(f"**{label}**")
            lines.extend(f"<{entry_url(site_url, sheet, snapshot)}>" for snapshot in snapshots)
    content = "\n".join(lines)
    if len(content) <= MAX_MESSAGE_LENGTH:
        return {"content": content}
    overflow_template = f"… and {{}} more: <https://github.com/{repo}/compare/{base}...{after}>"
    kept = content[:MAX_MESSAGE_LENGTH - len(overflow_template.format(len(changes)))].rsplit("\n", 1)[0]
    hidden = len(changes) - kept.count("\n<")
    return {"content": kept + "\n" + overflow_template.format(hidden)}


def discord_api(bot_token: str, method: str, path: str, payload: dict | None) -> Any:
    request = Request(
        f"{DISCORD_API_URL}{path}",
        data=None if payload is None else json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT, "Authorization": f"Bot {bot_token}"},
        method=method,
    )
    with urlopen(request) as response:
        return json.loads(response.read())


def comfaq_channel_ids(bot_token: str) -> list[str]:
    return [
        channel["id"]
        for guild in discord_api(bot_token, "GET", "/users/@me/guilds", None)
        for channel in discord_api(bot_token, "GET", f"/guilds/{guild['id']}/channels", None)
        if channel["type"] == GUILD_TEXT_CHANNEL_TYPE and channel["name"] == CHANNEL_NAME
    ]


def send_discord(bot_token: str, before: str, after: str, branch: str, sheet: str, repo: str, site_url: str) -> None:
    message = build_message(before, after, branch, sheet, repo, site_url)
    if message is None:
        print("no entry changes, nothing sent")
        return
    failed = []
    channel_ids = comfaq_channel_ids(bot_token)
    for channel_id in channel_ids:
        try:
            discord_api(bot_token, "POST", f"/channels/{channel_id}/messages", message)
        except Exception as e:
            print(f"failed to post in channel {channel_id}: {e}")
            failed.append(channel_id)
    print(f"posted in {len(channel_ids) - len(failed)}/{len(channel_ids)} #{CHANNEL_NAME} channels")
    if failed:
        raise RuntimeError(f"failed to post in channels {failed}")
