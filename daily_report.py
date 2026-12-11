import os
import smtplib
import time
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import schedule

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from app import check_availability, validate_resources


def send_email(subject, body):
    sender_email = os.environ.get("EMAIL_USER")
    receiver_email = os.environ.get("ADMIN_EMAIL")
    password = os.environ.get("EMAIL_PASSWORD")
    smtp_server = os.environ.get("SMTP_SERVER", "smtp.gmail.com")
    smtp_port = int(os.environ.get("SMTP_PORT", "587"))

    if not all([sender_email, receiver_email, password]):
        raise RuntimeError(
            "EMAIL_USER, ADMIN_EMAIL, and EMAIL_PASSWORD environment variables must be set."
        )

    message = MIMEMultipart()
    message["From"] = sender_email
    message["To"] = receiver_email
    message["Subject"] = subject
    message.attach(MIMEText(body, "plain"))

    with smtplib.SMTP(smtp_server, smtp_port) as server:
        server.starttls()
        server.login(sender_email, password)
        server.sendmail(sender_email, receiver_email, message.as_string())


def daily_status_report():
    url = os.environ.get("DEPLOYMENT_URL", "https://google.com")
    is_available = check_availability(url)
    is_resources_valid, resource_message = validate_resources()

    status = "Online" if is_available else "Offline"
    resource_status = "Healthy" if is_resources_valid else "Unhealthy"

    subject = "SitePulse AI - Daily Deployment Status Report"
    body = (
        f"SitePulse AI Daily Report\n"
        f"Target URL: {url}\n"
        f"Deployment Status: {status}\n"
        f"Resource Status: {resource_status}\n"
        f"{resource_message}"
    )

    send_email(subject, body)


if __name__ == "__main__":
    # Schedule the daily status report
    schedule.every().day.at("08:00").do(daily_status_report)

    while True:
        schedule.run_pending()
        time.sleep(1)
