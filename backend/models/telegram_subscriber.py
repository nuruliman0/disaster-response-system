from datetime import datetime

from .user import db


class TelegramSubscriber(db.Model):
    __tablename__ = "telegram_subscribers"

    id = db.Column(db.Integer, primary_key=True)
    chat_id = db.Column(db.String(80), unique=True, nullable=False)
    chat_type = db.Column(db.String(30), default="unknown")
    name = db.Column(db.String(160))
    username = db.Column(db.String(120))
    last_seen = db.Column(db.DateTime, default=datetime.utcnow)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "chat_id": self.chat_id,
            "chat_type": self.chat_type,
            "name": self.name,
            "username": self.username,
            "last_seen": self.last_seen.isoformat() if self.last_seen else None,
        }


class TelegramBotState(db.Model):
    __tablename__ = "telegram_bot_state"

    id = db.Column(db.Integer, primary_key=True)
    bot_key = db.Column(db.String(80), unique=True, nullable=False, default="default")
    update_offset = db.Column(db.Integer)
    last_synced_at = db.Column(db.DateTime)
    last_sync_error = db.Column(db.Text)
