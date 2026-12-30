"""Start the app:  python run.py"""
import logging
import signal
import threading
import webbrowser

from waitress import create_server

from app import create_app
from app.config import Config
from app.media import ffmpeg


def main():
    config = Config()
    app = create_app(config)
    try:
        server = create_server(app, host=config.HOST, port=config.PORT, threads=32, channel_timeout=300,
                               max_request_body_size=app.config["MAX_CONTENT_LENGTH"],
                               clear_untrusted_proxy_headers=not config.TRUST_PROXY)
    except OSError:
        raise SystemExit(f"\nPort {config.PORT} is already in use. Close the other window, or set PORT=5051 in the .env file.\n")
    logging.getLogger("waitress").setLevel(logging.ERROR)
    address = f"http://{'127.0.0.1' if config.HOST == '0.0.0.0' else config.HOST}:{config.PORT}"
    print(f"\n  {config.BRAND_NAME} is running at {address}\n  Keep this window open. Press Ctrl+C to stop.\n")
    if not ffmpeg.find("ffmpeg") or not ffmpeg.find("ffprobe"):
        print("  FFmpeg was not found. Follow the FFmpeg steps in README.md, then start the app again.\n")
    empty = config.missing()
    if empty["accounts"]:
        print("  Accounts and voices aren't set up yet, so only the subtitle editor works. See README.md.\n")
    elif empty["voice"] or empty["payments"]:
        print(f"  Still empty in .env: {', '.join(empty['voice'] + empty['payments'])}\n")
    if config.OPEN_BROWSER:
        threading.Timer(1.0, webbrowser.open, args=(address,)).start()

    def stop(*_):
        raise KeyboardInterrupt

    # Closing the window or stopping the service ends running FFmpeg work too, just like Ctrl+C.
    for name in ("SIGTERM", "SIGHUP", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), stop)
    try:
        server.run()
    except KeyboardInterrupt:
        pass
    finally:
        app.extensions["aisub"].manager.shutdown()
        app.extensions["platform"].close()
        print("Stopped.")


if __name__ == "__main__":
    main()
