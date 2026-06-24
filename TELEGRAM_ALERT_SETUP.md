# Telegram Alert Setup

Telegram is the simplest demo alert channel because it avoids business template approval and daily sandbox limits.

## Step 1: Create A Bot

1. Open Telegram.
2. Search for `@BotFather`.
3. Send:

```text
/newbot
```

4. Follow the prompts.
5. Copy the bot token. It looks like:

```text
123456789:ABCDEF_your_token_here
```

Keep this token private.

## Step 2: Start Your Bot

1. Open the bot you created.
2. Press **Start**, or send:

```text
/start
```

The bot cannot message anyone until that person starts the bot first.

## Step 3: Add Rescuers As Recipients

For any rescuer who should receive alerts:

1. Send them the bot username or invite link.
2. Ask them to open the bot.
3. Ask them to press **Start** or send `/start`.
4. In the DRS system, send any alert or sync subscribers from the API:

```bash
curl -X POST http://127.0.0.1:5000/api/alerts/telegram/subscribers \
  -H "Authorization: Bearer YOUR_LOGIN_TOKEN"
```

The app stores discovered Telegram chat IDs in:

```text
data/telegram_subscribers.json
```

Future alerts are sent to both `.env` chat IDs and discovered subscribers.

## Step 4: Get Your Own Chat ID Manually

Important: your chat ID is not your bot username. For a private Telegram chat, it is normally a number.

Open this URL in the browser, replacing `YOUR_BOT_TOKEN`:

```text
https://api.telegram.org/botYOUR_BOT_TOKEN/getUpdates
```

Look for:

```json
"chat":{"id":123456789}
```

That number is your `TELEGRAM_CHAT_ID`.

If `result` is empty, send another message to your bot in Telegram, then refresh the `getUpdates` URL.

You can also run:

```bash
./venv/bin/python get_telegram_chat_id.py
```

This reads `TELEGRAM_BOT_TOKEN` from `.env` and prints the latest chat IDs that messaged your bot.

## Step 5: Add Values To `.env`

```env
ALERT_PROVIDER=telegram
TELEGRAM_BOT_TOKEN=your_bot_token
TELEGRAM_CHAT_ID=your_chat_id
```

You can send to multiple Telegram chats by using commas:

```env
TELEGRAM_CHAT_IDS=123456789,987654321
```

This manual list is optional once subscriber discovery is working, but keeping your own `TELEGRAM_CHAT_ID` is useful as a fallback.

## Step 6: Restart Flask And Test

Restart Flask, then submit a new incident from the Incident page.

Expected result:

- Incident is created.
- Alert is created automatically.
- Telegram message is sent to your chat.

If the Incident page says Telegram credentials are missing, check that `.env` has both `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.
