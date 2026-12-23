"""Optional account email over an operator-supplied SMTP server. TLS is required."""
import os, smtplib, ssl
from email.message import EmailMessage
from pathlib import Path


def configured():
    return bool(os.environ.get('CAREERPILOT_SMTP_HOST') and os.environ.get('CAREERPILOT_SMTP_FROM'))


def _password():
    path = os.environ.get('CAREERPILOT_SMTP_PASSWORD_FILE')
    return Path(path).read_text(encoding='utf-8').strip() if path else os.environ.get('CAREERPILOT_SMTP_PASSWORD', '')


def send(recipient, subject, body):
    host, port = os.environ['CAREERPILOT_SMTP_HOST'], int(os.environ.get('CAREERPILOT_SMTP_PORT', '587'))
    message = EmailMessage()
    message['From'], message['To'], message['Subject'] = os.environ['CAREERPILOT_SMTP_FROM'], recipient, subject
    message.set_content(body)
    context = ssl.create_default_context()
    connection = smtplib.SMTP_SSL(host, port, timeout=15, context=context) if port == 465 else smtplib.SMTP(host, port, timeout=15)
    with connection as smtp:
        if port != 465:
            smtp.starttls(context=context)
        user = os.environ.get('CAREERPILOT_SMTP_USER')
        if user:
            smtp.login(user, _password())
        smtp.send_message(message)
