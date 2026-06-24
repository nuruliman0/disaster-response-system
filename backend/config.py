import os
from dotenv import load_dotenv


load_dotenv()


def normalise_database_url(raw_url):
    if not raw_url:
        return None

    url = raw_url.strip().strip('"').strip("'")

    if url.startswith("DATABASE_URL="):
        url = url.split("=", 1)[1].strip()
    elif url.startswith("DATABASE_URL"):
        url = url.replace("DATABASE_URL", "", 1).strip()

    if url.startswith("${{") and url.endswith("}}"):
        url = url[3:-2].strip()

    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)

    return url


class Config:
    # Database
    SQLALCHEMY_DATABASE_URI = normalise_database_url(os.getenv('DATABASE_URL'))

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Security
    SECRET_KEY = os.getenv('SECRET_KEY')

    # Fail fast if missing (better than silently using weak defaults)
    if not SQLALCHEMY_DATABASE_URI:
        raise ValueError("DATABASE_URL is not set in environment variables")

    if not SQLALCHEMY_DATABASE_URI.startswith(("postgresql://", "sqlite:///")):
        raise ValueError("DATABASE_URL must start with postgresql://")

    if not SECRET_KEY:
        raise ValueError("SECRET_KEY is not set in environment variables")
