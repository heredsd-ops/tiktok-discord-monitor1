
import asyncio
import json
import os
from pathlib import Path

import feedparser
import requests
from TikTokLive import TikTokLiveClient

WEBHOOK = os.environ.get("DISCORD_WEBHOOK_URL")
CREATORS_FILE = Path("creators.txt")
STATE_FILE = Path("state.json")
RSSHUB = "https://rsshub.rss3.workers.dev/tiktok/user/@{}"


def send_discord(message):
    response = requests.post(
        WEBHOOK,
        json={
            "content": message,
            "allowed_mentions": {"parse": []}
        },
        timeout=20
    )

    if not 200 <= response.status_code < 300:
        raise RuntimeError(
            f"Discord webhook failed: HTTP {response.status_code}"
        )


def load_creators():
    users = []

    for line in CREATORS_FILE.read_text(encoding="utf-8").splitlines():
        name = line.strip().lstrip("@")

        if name and not name.startswith("#"):
            users.append(name.lower())

    return list(dict.fromkeys(users))


def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))

    return {"live": {}, "videos": {}}


def save_state(state):
    STATE_FILE.write_text(
        json.dumps(state, indent=2),
        encoding="utf-8"
    )


async def check_live(username, state):
    try:
        client = TikTokLiveClient(unique_id="@" + username)

        print(f"Checking LIVE: @{username}")

        is_live = await asyncio.wait_for(
            client.is_live(),
            timeout=30
        )

        was_live = state["live"].get(username, False)

        if is_live and not was_live:
            send_discord(
                f"🔴 **@{username} is now LIVE!**\n"
                f"https://www.tiktok.com/@{username}/live"
            )

        print(
            f"LIVE: @{username}"
            if is_live
            else f"OFFLINE: @{username}"
        )

        state["live"][username] = is_live

    except Exception as error:
        print(f"LIVE check failed for @{username}: {error}")


def check_videos(username, state):
    try:
        response = requests.get(
            RSSHUB.format(username),
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=30
        )

        response.raise_for_status()

        feed = feedparser.parse(response.content)

        if not feed.entries:
            print(f"No video feed available for @{username}")
            return

        latest = feed.entries[0]
        latest_id = latest.get("id") or latest.get("link")

        if not latest_id:
            return

        previous = state["videos"].get(username)

        if previous is None:
            state["videos"][username] = latest_id
            print(f"Baseline saved for @{username}")
            return

        if latest_id != previous:
            new_entries = []

            for entry in feed.entries:
                entry_id = entry.get("id") or entry.get("link")

                if entry_id == previous:
                    break

                new_entries.append(entry)

            for entry in reversed(new_entries[:3]):
                link = entry.get("link", "")

                send_discord(
                    f"🎬 **@{username} uploaded a new video!**\n"
                    f"{link}"
                )

                print(f"NEW VIDEO: @{username}")

            state["videos"][username] = latest_id

    except Exception as error:
        print(f"Video check failed for @{username}: {error}")


async def main():
    if not WEBHOOK:
        raise RuntimeError("Discord webhook secret is missing.")

    creators = load_creators()

    if not creators:
        raise RuntimeError("No TikTok usernames found.")

    print(f"Monitoring {len(creators)} creators.")
    print(f"RSSHUB CONFIG: {RSSHUB}")

    state = load_state()

    for username in creators:
        await check_live(username, state)
        check_videos(username, state)

    save_state(state)

    print("Monitoring cycle completed.")


if __name__ == "__main__":
    asyncio.run(main())
