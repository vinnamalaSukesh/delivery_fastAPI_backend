from abc import ABC, abstractmethod
from ..common.models.globals import Config, EmailProvider


class EmailService(ABC):
    """Abstract base class for email providers."""

    @abstractmethod
    async def send(self, to: str, subject: str, html_body: str) -> None:
        pass


class SmtpEmailService(EmailService):
    """Generic SMTP - covers Gmail, Outlook, Zoho, or any custom mail server."""

    def __init__(self, config: Config):
        if not config.smtp_host:
            raise ValueError("smtp_host must be set in admin config when email_provider is SMTP")
        if not config.smtp_username or not config.smtp_password:
            raise ValueError("smtp_username and smtp_password must be set in admin config when email_provider is SMTP")
        self.config = config

    async def send(self, to: str, subject: str, html_body: str) -> None:
        from fastapi_mail import FastMail, MessageSchema, ConnectionConfig, MessageType

        mail_conf = ConnectionConfig(
            MAIL_USERNAME=self.config.smtp_username,
            MAIL_PASSWORD=self.config.smtp_password,
            MAIL_FROM=self.config.email_from_address or self.config.smtp_username,
            MAIL_FROM_NAME=self.config.email_from_name or self.config.app_name,
            MAIL_PORT=self.config.smtp_port,
            MAIL_SERVER=self.config.smtp_host,
            MAIL_STARTTLS=self.config.smtp_use_tls,
            MAIL_SSL_TLS=not self.config.smtp_use_tls,
            USE_CREDENTIALS=True,
            VALIDATE_CERTS=True,
        )
        message = MessageSchema(subject=subject, recipients=[to], body=html_body, subtype=MessageType.html)
        await FastMail(mail_conf).send_message(message)


class SendGridEmailService(EmailService):
    def __init__(self, config: Config):
        if not config.sendgrid_api_key:
            raise ValueError("sendgrid_api_key must be set in admin config when email_provider is SENDGRID")
        self.config = config

    async def send(self, to: str, subject: str, html_body: str) -> None:
        from sendgrid import SendGridAPIClient
        from sendgrid.helpers.mail import Mail

        message = Mail(
            from_email=self.config.email_from_address,
            to_emails=to,
            subject=subject,
            html_content=html_body,
        )
        SendGridAPIClient(self.config.sendgrid_api_key).send(message)


class SesEmailService(EmailService):
    def __init__(self, config: Config):
        if not config.ses_access_key or not config.ses_secret_key or not config.ses_region:
            raise ValueError("ses_access_key, ses_secret_key and ses_region must be set in admin config when email_provider is SES")
        self.config = config

    async def send(self, to: str, subject: str, html_body: str) -> None:
        import boto3

        client = boto3.client(
            "ses",
            aws_access_key_id=self.config.ses_access_key,
            aws_secret_access_key=self.config.ses_secret_key,
            region_name=self.config.ses_region,
        )
        client.send_email(
            Source=self.config.email_from_address,
            Destination={"ToAddresses": [to]},
            Message={
                "Subject": {"Data": subject},
                "Body": {"Html": {"Data": html_body}},
            },
        )


def get_email_service(config: Config) -> EmailService:
    """Factory - returns the correct EmailService based on admin config."""
    if config.email_provider == EmailProvider.SMTP:
        return SmtpEmailService(config)
    elif config.email_provider == EmailProvider.SENDGRID:
        return SendGridEmailService(config)
    elif config.email_provider == EmailProvider.SES:
        return SesEmailService(config)
    raise ValueError(f"Unsupported email provider: {config.email_provider}")
