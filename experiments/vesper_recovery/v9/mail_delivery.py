"""Vesper v9: STARTTLS-only recovery challenge delivery.

Staging adapter. No production configuration or automatic sending.
"""
import re
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage


class DeliveryRefused(Exception):
    pass


@dataclass(frozen=True)
class SMTPConfig:
    host: str
    port: int
    username: str
    password: str
    sender: str


class RecoveryMailDelivery:
    def __init__(self, config, smtp_factory=None):
        if not isinstance(config, SMTPConfig):
            raise DeliveryRefused("SMTP configuration required")

        if (
            not config.host
            or config.port != 587
            or not config.username
            or not config.password
            or not config.sender
        ):
            raise DeliveryRefused(
                "authenticated STARTTLS configuration required"
            )

        if not re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+", config.sender
        ):
            raise DeliveryRefused("valid sender required")

        self.config = config
        self.smtp_factory = smtp_factory or smtplib.SMTP

    def __call__(self, recipient, code):
        if not isinstance(recipient, str) or not re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+", recipient
        ):
            raise DeliveryRefused("invalid recipient")

        if (
            not isinstance(code, str)
            or len(code) != 8
            or not code.isascii()
            or not code.isdigit()
        ):
            raise DeliveryRefused("invalid challenge")

        message = EmailMessage()
        message["From"] = self.config.sender
        message["To"] = recipient
        message["Subject"] = "DIO Vesper verification code"
        message.set_content(
            "Your DIO Vesper verification code is:\n\n"
            f"{code}\n\n"
            "This code expires after 15 minutes.\n"
            "If you did not request this verification, "
            "you can ignore this message.\n"
        )

        try:
            with self.smtp_factory(
                self.config.host,
                self.config.port,
                timeout=10,
            ) as smtp:
                smtp.ehlo()

                if not smtp.has_extn("starttls"):
                    raise DeliveryRefused(
                        "encrypted delivery unavailable"
                    )

                smtp.starttls(
                    context=ssl.create_default_context()
                )
                smtp.ehlo()

                smtp.login(
                    self.config.username,
                    self.config.password,
                )

                smtp.send_message(message)

        except DeliveryRefused:
            raise
        except (
            OSError,
            smtplib.SMTPException,
            TimeoutError,
        ) as exc:
            raise DeliveryRefused(
                "recovery email delivery unavailable"
            ) from exc

        return {"submitted_to_provider": True}
