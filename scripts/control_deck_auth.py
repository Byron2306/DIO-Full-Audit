
import base64
import binascii
import hashlib
import hmac
import json
import stat
from pathlib import Path

AUTH_FILE = Path.home() / ".config/dio/control-deck-auth.json"

def deny(handler, code, message, challenge=False):
    data = message.encode("utf-8")
    handler.send_response(code)
    handler.send_header("Content-Type", "text/plain; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    if challenge:
        handler.send_header(
            "WWW-Authenticate",
            'Basic realm="DIO Control Deck", charset="UTF-8"'
        )
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    if handler.command != "HEAD":
        handler.wfile.write(data)
    return False

def authorize(handler, mutable=False):
    port = handler.server.server_address[1]
    host = handler.headers.get("Host", "")
    permitted_hosts = {
        f"127.0.0.1:{port}",
        f"localhost:{port}",
        f"[::1]:{port}",
    }

    if host not in permitted_hosts:
        return deny(handler, 403, "Invalid host")

    origin = handler.headers.get("Origin")
    if origin and origin != f"http://{host}":
        return deny(handler, 403, "Invalid origin")

    fetch_site = handler.headers.get("Sec-Fetch-Site")
    if fetch_site and fetch_site not in {"same-origin", "none"}:
        return deny(handler, 403, "Cross-site request refused")

    if mutable and origin != f"http://{host}":
        return deny(handler, 403, "POST requires same-origin Origin")

    try:
        if AUTH_FILE.is_symlink():
            raise ValueError("Credential symlink")

        metadata = AUTH_FILE.stat()
        if not stat.S_ISREG(metadata.st_mode):
            raise ValueError("Not a regular credential file")
        if metadata.st_mode & 0o077:
            raise ValueError("Credential permissions too broad")

        record = json.loads(AUTH_FILE.read_text("utf-8"))
        salt = bytes.fromhex(record["salt"])
        expected = bytes.fromhex(record["password_sha256"])
        rounds = int(record["iterations"])

        if (
            len(salt) < 16
            or len(expected) != 32
            or rounds < 260000
            or rounds > 2000000
        ):
            raise ValueError("Invalid credential configuration")
    except (OSError, ValueError, KeyError, TypeError):
        return deny(handler, 503, "Operator authentication unavailable")

    header = handler.headers.get("Authorization", "")
    if not header.startswith("Basic ") or len(header) > 2048:
        return deny(handler, 401, "Authentication required", True)

    try:
        raw = base64.b64decode(header[6:], validate=True)
        username, password = raw.decode("utf-8").split(":", 1)
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, rounds
        )
        valid = (
            hmac.compare_digest(username, "operator")
            and hmac.compare_digest(actual, expected)
        )
    except (ValueError, UnicodeError, binascii.Error):
        valid = False

    if not valid:
        return deny(handler, 401, "Invalid credentials", True)

    return True
