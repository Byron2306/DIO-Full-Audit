"""Vesper v10: fail-closed SMTP readiness.

Does not send email, issue credentials or modify customer sessions.
"""
import argparse
import os
import re
import smtplib
import ssl

REQUIRED = (
    "DIO_SMTP_HOST",
    "DIO_SMTP_PORT",
    "DIO_SMTP_USERNAME",
    "DIO_SMTP_PASSWORD",
    "DIO_SMTP_SENDER",
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--probe", action="store_true")
    args = parser.parse_args()

    print("=== VESPER V10 PROVIDER READINESS ===")

    present = {
        name: bool(os.environ.get(name, "").strip())
        for name in REQUIRED
    }

    for name, exists in present.items():
        print(f"{name}: {'PRESENT' if exists else 'MISSING'}")

    if not all(present.values()):
        print("SMTP_CONFIGURATION: INCOMPLETE")
        print("PROVIDER_CONNECTION: NOT_ATTEMPTED")
        print("REAL_EMAIL_SENT: NO")
        print("PRODUCTION_DELIVERY: REFUSE")
        return 0

    host = os.environ["DIO_SMTP_HOST"].strip()
    port = os.environ["DIO_SMTP_PORT"].strip()
    username = os.environ["DIO_SMTP_USERNAME"]
    password = os.environ["DIO_SMTP_PASSWORD"]
    sender = os.environ["DIO_SMTP_SENDER"].strip()

    if (
        port != "587"
        or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", sender)
        or not re.fullmatch(r"[A-Za-z0-9.-]+", host)
        or len(host) > 253
    ):
        print("SMTP_CONFIGURATION: REFUSED")
        return 1

    print("SMTP_CONFIGURATION: VALIDATED")
    print("SENDER_PROVIDER_VERIFICATION: NOT_ESTABLISHED")

    if not args.probe:
        print("PROVIDER_CONNECTION: NOT_ATTEMPTED")
        print("REAL_EMAIL_SENT: NO")
        return 0

    try:
        with smtplib.SMTP(host, 587, timeout=10) as smtp:
            smtp.ehlo()

            if not smtp.has_extn("starttls"):
                raise RuntimeError("STARTTLS unavailable")

            smtp.starttls(
                context=ssl.create_default_context()
            )
            smtp.ehlo()

            smtp.login(username, password)

            print("TLS_CERTIFICATE_VALIDATION: PASS")
            print("SMTP_AUTHENTICATION: PASS")

    except (smtplib.SMTPException, OSError, RuntimeError) as exc:
        print("SMTP_CONNECTION: REFUSED")
        print("ERROR_TYPE:", type(exc).__name__)
        return 1

    finally:
        print("REAL_EMAIL_SENT: NO")
        print("CUSTOMER_CREDENTIALS_ISSUED: NO")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
