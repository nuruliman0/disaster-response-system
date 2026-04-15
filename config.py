import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    # Database
    SQLALCHEMY_DATABASE_URI = os.getenv('DATABASE_URL')
    
    # Recommended for PostgreSQL compatibility (fixes common Heroku/SQLAlchemy issue)
    if SQLALCHEMY_DATABASE_URI and SQLALCHEMY_DATABASE_URI.startswith("postgres://"):
        SQLALCHEMY_DATABASE_URI = SQLALCHEMY_DATABASE_URI.replace("postgres://", "postgresql://", 1)

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Security
    SECRET_KEY = os.getenv('SECRET_KEY')

    # Fail fast if missing (better than silently using weak defaults)
    if not SQLALCHEMY_DATABASE_URI:
        raise ValueError("DATABASE_URL is not set in environment variables")

    if not SECRET_KEY:
        raise ValueError("SECRET_KEY is not set in environment variables")