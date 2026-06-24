# routes/alerts.py
import json
import os
import urllib.error
import urllib.request
from datetime import datetime

from flask import jsonify, request

from ..models.alert import Alert
from ..models.telegram_subscriber import TelegramBotState, TelegramSubscriber
from ..models.user import db
from .auth import login_required


ALERT_PROFILES = {
    "high": {
        "title": "CRITICAL DISPATCH ALERT",
        "urgency": "IMMEDIATE RESPONSE REQUIRED",
        "classification": "Life safety or major industrial hazard risk. Treat as urgent until verified otherwise.",
        "actions": [
            "Mobilise the nearest response team immediately.",
            "Establish scene safety, access control and casualty triage.",
            "Coordinate with fire, police and medical responders as required.",
            "Acknowledge receipt and update field status in the DRS dashboard.",
        ],
    },
    "medium": {
        "title": "PRIORITY INCIDENT ALERT",
        "urgency": "PRIORITY RESPONSE",
        "classification": "Confirmed incident requiring responder assessment and operational monitoring.",
        "actions": [
            "Dispatch or prepare the nearest available response team.",
            "Verify incident conditions and assess escalation risk.",
            "Review nearby emergency responders and shelter options.",
            "Update acknowledgement and response notes in the DRS dashboard.",
        ],
    },
    "low": {
        "title": "ADVISORY INCIDENT NOTICE",
        "urgency": "MONITOR AND VERIFY",
        "classification": "Low-severity report requiring verification, monitoring and readiness.",
        "actions": [
            "Verify the report and monitor for escalation.",
            "Keep nearest responders on standby if conditions change.",
            "Record verification outcome in the DRS dashboard.",
        ],
    },
}


def _alert_profile(alert_type):
    return ALERT_PROFILES.get((alert_type or "").lower(), ALERT_PROFILES["medium"])


def build_telegram_message(alert):
    severity = (alert.alert_type or "medium").lower()
    profile = _alert_profile(severity)
    risk = severity.upper()
    location = alert.location_name or "Unknown location"
    details = alert.message or "No additional incident details were provided."
    reported_at = alert.created_at.strftime("%Y-%m-%d %H:%M") if alert.created_at else datetime.utcnow().strftime("%Y-%m-%d %H:%M")
    navigation_link = (
        f"https://www.google.com/maps?q={alert.latitude:.6f},{alert.longitude:.6f}"
        if alert.latitude is not None and alert.longitude is not None
        else "Not available"
    )
    victim_density = alert.victim_density if alert.victim_density is not None else "Not assessed"
    actions = "\n".join(f"{index}. {action}" for index, action in enumerate(profile["actions"], start=1))

    return (
        f"{profile['title']}\n"
        "Industrial Disaster Response Management System\n"
        "----------------------------------------\n"
        f"Alert Level: {risk}\n"
        f"Urgency: {profile['urgency']}\n"
        f"Classification: {profile['classification']}\n\n"
        "Incident Details\n"
        f"Incident Location: {location}\n"
        f"Navigation Link: {navigation_link}\n"
        f"Reported Time: {reported_at}\n"
        f"Victim Density Indicator: {victim_density}\n\n"
        "Situation Summary\n"
        f"{details}\n\n"
        "Responder Action Required\n"
        f"{actions}"
    )


def send_alert_for_alert(alert):
    return send_telegram_for_alert(alert)


def send_telegram_for_alert(alert):
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    subscribers = sync_telegram_subscribers(token) if token else _load_telegram_registry()
    chat_ids = _telegram_recipient_ids(subscribers)
    message = build_telegram_message(alert)

    if not token or not chat_ids:
        return {
            "mode": "telegram",
            "sent_count": 0,
            "failed_count": 0,
            "recipient_count": len(chat_ids),
            "message": message,
            "note": "Telegram sending is selected, but TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_IDS are required.",
            "results": [],
        }

    results = []
    for chat_id in chat_ids:
        payload = json.dumps({
            "chat_id": chat_id,
            "text": message,
            "disable_web_page_preview": True,
        }).encode("utf-8")
        request_obj = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        results.append(_send_request(request_obj, chat_id, subscribers))

    return _delivery_summary(message, chat_ids, results)


def _configured_chat_ids():
    return [
        chat_id.strip()
        for chat_id in (os.getenv("TELEGRAM_CHAT_IDS") or os.getenv("TELEGRAM_CHAT_ID") or "").split(",")
        if chat_id.strip()
    ]


def _load_telegram_registry():
    state = TelegramBotState.query.filter_by(bot_key="default").first()
    subscribers = {
        subscriber.chat_id: subscriber.to_dict()
        for subscriber in TelegramSubscriber.query.order_by(TelegramSubscriber.name.asc()).all()
    }
    return {
        "offset": state.update_offset if state else None,
        "last_synced_at": state.last_synced_at.isoformat() if state and state.last_synced_at else None,
        "last_sync_error": state.last_sync_error if state else None,
        "subscribers": subscribers,
    }


def _save_telegram_registry(registry):
    state = TelegramBotState.query.filter_by(bot_key="default").first()
    if state is None:
        state = TelegramBotState(bot_key="default")
        db.session.add(state)

    state.update_offset = registry.get("offset")
    state.last_sync_error = registry.get("last_sync_error")
    if registry.get("last_synced_at"):
        state.last_synced_at = datetime.utcnow()

    for chat_id, data in (registry.get("subscribers") or {}).items():
        subscriber = TelegramSubscriber.query.filter_by(chat_id=str(chat_id)).first()
        if subscriber is None:
            subscriber = TelegramSubscriber(chat_id=str(chat_id))
            db.session.add(subscriber)
        subscriber.chat_type = data.get("chat_type") or "unknown"
        subscriber.name = data.get("name") or data.get("username") or f"Telegram chat {chat_id}"
        subscriber.username = data.get("username") or ""
        subscriber.last_seen = datetime.utcnow()

    db.session.commit()


def _telegram_recipient_ids(registry):
    ids = []
    for chat_id in _configured_chat_ids():
        if chat_id not in ids:
            ids.append(chat_id)
    for chat_id in sorted((registry.get("subscribers") or {}).keys()):
        if chat_id not in ids:
            ids.append(chat_id)
    return ids


def _subscriber_name(chat_id, registry):
    if chat_id in _configured_chat_ids():
        return f"Configured Telegram chat {chat_id}"
    subscriber = (registry.get("subscribers") or {}).get(str(chat_id), {})
    name = subscriber.get("name") or subscriber.get("username")
    return name or f"Telegram chat {chat_id}"


def sync_telegram_subscribers(token):
    registry = _load_telegram_registry()
    if not token:
        return registry

    payload = {"timeout": 0, "allowed_updates": ["message"]}
    if registry.get("offset") is not None:
        payload["offset"] = registry["offset"]

    try:
        response = _telegram_api_request(token, "getUpdates", payload)
    except Exception as error:
        registry["last_sync_error"] = str(error)
        return registry

    if not response.get("ok"):
        registry["last_sync_error"] = str(response)[:500]
        return registry

    subscribers = registry.setdefault("subscribers", {})
    max_update_id = registry.get("offset")
    for update in response.get("result", []):
        update_id = update.get("update_id")
        if update_id is not None:
            max_update_id = max(max_update_id or update_id, update_id + 1)

        message = update.get("message") or update.get("edited_message") or {}
        chat = message.get("chat") or {}
        chat_id = chat.get("id")
        if chat_id is None:
            continue

        chat_id = str(chat_id)
        first_name = chat.get("first_name") or ""
        last_name = chat.get("last_name") or ""
        title = chat.get("title") or ""
        subscribers[chat_id] = {
            "chat_id": chat_id,
            "chat_type": chat.get("type") or "unknown",
            "name": title or " ".join(part for part in [first_name, last_name] if part).strip() or chat.get("username") or f"Telegram chat {chat_id}",
            "username": chat.get("username") or "",
            "last_seen": datetime.utcnow().isoformat(),
        }

    registry["offset"] = max_update_id
    registry["last_synced_at"] = datetime.utcnow().isoformat()
    registry.pop("last_sync_error", None)
    _save_telegram_registry(registry)
    return registry


def _telegram_api_request(token, method, payload):
    request_obj = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request_obj, timeout=12) as response:
        return json.loads(response.read().decode("utf-8", errors="replace"))


def _send_request(request_obj, chat_id, registry=None):
    try:
        with urllib.request.urlopen(request_obj, timeout=12) as response:
            body = response.read().decode("utf-8", errors="replace")
        return {
            "chat_id": chat_id,
            "name": _subscriber_name(str(chat_id), registry or {}),
            "status": "sent",
            "provider_status": response.status,
            "provider_response": body[:500],
        }
    except urllib.error.HTTPError as error:
        return {
            "chat_id": chat_id,
            "name": _subscriber_name(str(chat_id), registry or {}),
            "status": "failed",
            "provider_status": error.code,
            "error": error.read().decode("utf-8", errors="replace")[:500],
        }
    except Exception as error:
        return {
            "chat_id": chat_id,
            "name": _subscriber_name(str(chat_id), registry or {}),
            "status": "failed",
            "error": str(error),
        }


def _delivery_summary(message, chat_ids, results):
    sent_count = sum(1 for result in results if result.get("status") == "sent")
    failed_count = len(results) - sent_count
    return {
        "mode": "telegram",
        "sent_count": sent_count,
        "failed_count": failed_count,
        "recipient_count": len(chat_ids),
        "message": message,
        "results": results,
    }


def register_alert_routes(app):

    @app.route("/api/alerts", methods=["GET"])
    @login_required
    def get_alerts():
        alerts = Alert.query.order_by(Alert.created_at.desc()).all()
        return jsonify([alert.to_dict() for alert in alerts])

    @app.route("/api/alerts/active", methods=["GET"])
    @login_required
    def get_active_alerts():
        alerts = Alert.query.filter_by(status="active").order_by(Alert.created_at.desc()).all()
        return jsonify([alert.to_dict() for alert in alerts])

    @app.route("/api/alerts", methods=["POST"])
    @login_required
    def create_alert():
        data = request.get_json()

        new_alert = Alert(
            alert_type=data["alert_type"],
            location_name=data.get("location_name", ""),
            latitude=data.get("latitude"),
            longitude=data.get("longitude"),
            message=data.get("message", ""),
            victim_density=data.get("victim_density"),
            status="active",
        )

        db.session.add(new_alert)
        db.session.commit()

        alert_delivery = send_alert_for_alert(new_alert)

        return jsonify({
            "message": "Alert created",
            "alert": new_alert.to_dict(),
            "alert_delivery": alert_delivery,
        }), 201

    @app.route("/api/alerts/<int:alert_id>/acknowledge", methods=["PUT"])
    @login_required
    def acknowledge_alert(alert_id):
        alert = Alert.query.get(alert_id)
        if not alert:
            return jsonify({"error": "Alert not found"}), 404

        alert.status = "acknowledged"
        alert.acknowledged_by = request.current_user.get("username")
        alert.acknowledged_at = datetime.utcnow()

        db.session.commit()
        return jsonify({"message": "Alert acknowledged", "alert": alert.to_dict()})

    @app.route("/api/alerts/<int:alert_id>/telegram", methods=["GET", "POST"])
    @login_required
    def telegram_alert(alert_id):
        alert = Alert.query.get(alert_id)
        if not alert:
            return jsonify({"error": "Alert not found"}), 404

        if request.method == "POST":
            return jsonify(send_alert_for_alert(alert))

        registry = _load_telegram_registry()
        chat_ids = _telegram_recipient_ids(registry)
        return jsonify({
            "mode": "telegram",
            "message": build_telegram_message(alert),
            "recipient_count": len(chat_ids),
            "recipients": [{"chat_id": chat_id, "name": _subscriber_name(chat_id, registry)} for chat_id in chat_ids],
            "note": "Users must open the bot and press Start before Telegram allows this system to send them alerts. POST this endpoint to sync subscribers and send the dispatch notice.",
        })

    @app.route("/api/alerts/telegram/subscribers", methods=["GET", "POST"])
    @login_required
    def telegram_subscribers():
        token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
        registry = sync_telegram_subscribers(token) if request.method == "POST" else _load_telegram_registry()
        chat_ids = _telegram_recipient_ids(registry)
        return jsonify({
            "mode": "telegram",
            "token_configured": bool(token),
            "recipient_count": len(chat_ids),
            "configured_recipient_count": len(_configured_chat_ids()),
            "subscriber_count": len(registry.get("subscribers") or {}),
            "recipients": [{"chat_id": chat_id, "name": _subscriber_name(chat_id, registry)} for chat_id in chat_ids],
            "last_synced_at": registry.get("last_synced_at"),
            "last_sync_error": registry.get("last_sync_error"),
            "instruction": "Ask each rescuer to open the Telegram bot and press Start. Then use POST /api/alerts/telegram/subscribers or send any alert to refresh the recipient list.",
        })
