"""Creates the Flask application."""
import atexit
import logging
import mimetypes
from datetime import timedelta

from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

from .config import Config
from .errors import register_error_handlers
from .pipeline import Services
from .platform import Platform
from .security import add_security_headers, check_origin

# Some Windows computers report .js files as plain text, and browsers then refuse to run them.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("font/ttf", ".ttf")
mimetypes.add_type("font/woff2", ".woff2")


def create_app(config: Config | None = None) -> Flask:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)s  %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    config = config or Config()
    app = Flask(__name__)
    if config.TRUST_PROXY:                       # behind hosting proxies, which pass on the visitor's address
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=config.TRUST_PROXY, x_proto=1, x_host=1)
    app.config.update(
        SECRET_KEY=config.SECRET_KEY,
        SESSION_COOKIE_NAME="aisub",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=config.COOKIE_SECURE,
        PERMANENT_SESSION_LIFETIME=timedelta(days=365),
        MAX_CONTENT_LENGTH=max(32, config.UPLOAD_CHUNK_MB + 1) * 1024 * 1024,   # one request, not one video
    )
    services = Services(config)
    app.extensions["aisub"] = services
    app.extensions["platform"] = platform = Platform(config)

    from .routes import admin, auth, billing, export, jobs, media, pages, subtitles, uploads, voices
    for module in (auth, voices, billing, admin, uploads, jobs, subtitles, export, media, pages):
        app.register_blueprint(module.bp)
    register_error_handlers(app)
    app.before_request(check_origin)
    app.after_request(add_security_headers)

    services.cleaner.start()
    atexit.register(services.manager.shutdown)
    atexit.register(platform.close)
    return app
