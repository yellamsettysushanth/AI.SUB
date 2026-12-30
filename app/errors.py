"""Errors that are safe to show to the user, and the JSON handlers for them."""
import logging

from flask import jsonify, request
from werkzeug.exceptions import HTTPException

log = logging.getLogger(__name__)


class AppError(Exception):
    """An expected problem. `message` is written for the user and holds no file paths."""

    def __init__(self, code: str, message: str, status: int = 400, details=None):
        super().__init__(message)
        self.code, self.message, self.status, self.details = code, message, status, details


class Cancelled(Exception):
    """Raised inside a background task when the user cancels it."""


def error_response(code: str, message: str, status: int, details=None):
    body = {"ok": False, "error": {"code": code, "message": message}}
    if details is not None:
        body["error"]["details"] = details
    return jsonify(body), status


def register_error_handlers(app):
    @app.errorhandler(AppError)
    def handle_app_error(err):
        return error_response(err.code, err.message, err.status, err.details)

    @app.errorhandler(HTTPException)
    def handle_http_error(err):
        if not request.path.startswith("/api/"):
            return err
        messages = {
            404: "That address does not exist.",
            405: "That action is not allowed here.",
            413: "The request is larger than the server accepts.",
            415: "Send this request as JSON.",
        }
        return error_response(
            f"http_{err.code}", messages.get(err.code, "The request could not be handled."), err.code
        )

    @app.errorhandler(Exception)
    def handle_unexpected(err):
        log.exception("Unexpected error on %s %s", request.method, request.path)
        return error_response(
            "server_error", "Something went wrong on the server. Check the app window for details.", 500
        )
