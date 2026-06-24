import json
import os
import urllib.request

from dotenv import load_dotenv


load_dotenv()

token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
if not token:
    raise SystemExit("TELEGRAM_BOT_TOKEN is missing in .env")

url = f"https://api.telegram.org/bot{token}/getUpdates"
with urllib.request.urlopen(url, timeout=15) as response:
    data = json.loads(response.read().decode("utf-8"))

if not data.get("ok"):
    raise SystemExit(data)

updates = data.get("result", [])
if not updates:
    raise SystemExit("No updates yet. Send /start or any message to your bot, then run this again.")

seen = set()
for update in updates:
    message = update.get("message") or update.get("edited_message") or update.get("channel_post") or {}
    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    if chat_id is None or chat_id in seen:
        continue
    seen.add(chat_id)
    name = " ".join(
        part for part in [
            chat.get("title"),
            chat.get("first_name"),
            chat.get("last_name"),
            chat.get("username"),
        ]
        if part
    )
    print(f"{chat_id}  {name}".strip())
