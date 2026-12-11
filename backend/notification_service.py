from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import logging
import os
import smtplib

import requests

logger = logging.getLogger(__name__)


class NotificationService:
    """Multi-channel alerting via Email (SMTP), Telegram, and Slack/Discord/Custom Webhooks."""

    def __init__(self):
        # Email configuration
        self.smtp_server = os.environ.get("SMTP_SERVER", "smtp.gmail.com")
        self.smtp_port = int(os.environ.get("SMTP_PORT", "587"))
        self.email_user = os.environ.get("EMAIL_USER")
        self.email_password = os.environ.get("EMAIL_PASSWORD")
        self.admin_email = os.environ.get("ADMIN_EMAIL")

        # Telegram configuration
        self.telegram_token = os.environ.get("TELEGRAM_BOT_TOKEN")
        self.telegram_chat_id = os.environ.get("TELEGRAM_CHAT_ID")

        # Webhook configuration (Slack / Discord / Generic)
        self.webhook_url = os.environ.get("WEBHOOK_URL", "").strip()

        self.email_enabled = bool(self.email_user and self.email_password and self.admin_email)
        self.telegram_enabled = bool(self.telegram_token and self.telegram_chat_id)
        self.webhook_enabled = bool(self.webhook_url)

        if not (self.email_enabled or self.telegram_enabled or self.webhook_enabled):
            logger.info("No external notification channels configured (alerts remain visible in dashboard)")

    def send_email(self, subject, body, is_html=False):
        if not self.email_enabled:
            logger.debug("Email not configured")
            return False

        try:
            msg = MIMEMultipart()
            msg["From"] = self.email_user
            msg["To"] = self.admin_email
            msg["Subject"] = subject
            msg.attach(MIMEText(body, "html" if is_html else "plain"))

            with smtplib.SMTP(self.smtp_server, self.smtp_port) as server:
                server.starttls()
                server.login(self.email_user, self.email_password)
                server.send_message(msg)

            logger.info(f"Email sent: {subject}")
            return True
        except Exception as e:
            logger.error(f"Failed to send email: {e}")
            return False

    def send_telegram(self, message):
        if not self.telegram_enabled:
            logger.debug("Telegram not configured")
            return False

        try:
            url = f"https://api.telegram.org/bot{self.telegram_token}/sendMessage"
            data = {
                "chat_id": self.telegram_chat_id,
                "text": message,
                "parse_mode": "HTML",
            }
            response = requests.post(url, data=data, timeout=10)
            response.raise_for_status()
            logger.info("Telegram message sent")
            return True
        except Exception as e:
            logger.error(f"Failed to send telegram: {e}")
            return False

    def send_webhook(self, title, message, severity="info", target_url=None):
        """Send formatted alert to Slack, Discord, or generic JSON webhook."""
        if not self.webhook_enabled:
            return False

        try:
            lower_url = self.webhook_url.lower()
            color_map = {"critical": 15548997, "warning": 16705372, "resolved": 3066993, "info": 6513649}

            if "discord.com/api/webhooks" in lower_url or "discordapp.com/api/webhooks" in lower_url:
                payload = {
                    "username": "SitePulse AI",
                    "embeds": [
                        {
                            "title": title,
                            "description": message,
                            "color": color_map.get(severity, 6513649),
                            "fields": ([{"name": "Target", "value": target_url, "inline": False}] if target_url else []),
                            "timestamp": datetime.utcnow().isoformat() + "Z",
                        }
                    ],
                }
            elif "hooks.slack.com" in lower_url:
                payload = {
                    "text": f"*{title}*\n{message}" + (f"\nTarget: {target_url}" if target_url else ""),
                }
            else:
                payload = {
                    "service": "SitePulse AI",
                    "title": title,
                    "message": message,
                    "severity": severity,
                    "target_url": target_url,
                    "timestamp": datetime.utcnow().isoformat() + "Z",
                }

            response = requests.post(self.webhook_url, json=payload, timeout=10)
            response.raise_for_status()
            logger.info(f"Webhook delivered: {title}")
            return True
        except Exception as e:
            logger.error(f"Failed to send webhook: {e}")
            return False

    def notify_server_down(self, deployment_url, downtime_duration=None):
        subject = "🚨 SitePulse AI - Service Down Alert"
        duration_text = f" (Down for {downtime_duration})" if downtime_duration else ""

        email_body = f"""
        <h2>🚨 SitePulse AI Alert</h2>
        <p><strong>Status:</strong> Service is DOWN{duration_text}</p>
        <p><strong>URL:</strong> {deployment_url}</p>
        <p><strong>Time:</strong> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
        <p>Automated diagnostics and self-healing checks have been triggered.</p>
        """
        telegram_msg = f"🚨 <b>Service Down</b>\n\nURL: {deployment_url}{duration_text}\nTime: {datetime.now().strftime('%H:%M:%S')}"

        self.send_email(subject, email_body, is_html=True)
        self.send_telegram(telegram_msg)
        self.send_webhook("🚨 Service Down", f"Monitor became unreachable{duration_text}.", severity="critical", target_url=deployment_url)

    def notify_server_recovered(self, deployment_url):
        subject = "✅ SitePulse AI - Service Recovered"
        email_body = f"""
        <h2>✅ Service Recovery Notification</h2>
        <p><strong>Status:</strong> Service is back OPERATIONAL</p>
        <p><strong>URL:</strong> {deployment_url}</p>
        <p><strong>Time:</strong> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
        """
        telegram_msg = f"✅ <b>Service Recovered</b>\n\nURL: {deployment_url}\nTime: {datetime.now().strftime('%H:%M:%S')}"

        self.send_email(subject, email_body, is_html=True)
        self.send_telegram(telegram_msg)
        self.send_webhook("✅ Service Recovered", "Monitor is back operational.", severity="resolved", target_url=deployment_url)

    def notify_low_funds(self, current_balance, threshold):
        subject = "💰 SitePulse AI - Low Balance Alert"
        email_body = f"""
        <h2>💰 Low Funds Warning</h2>
        <p><strong>Current Balance:</strong> ${current_balance:.2f}</p>
        <p><strong>Threshold:</strong> ${threshold:.2f}</p>
        <p><strong>Time:</strong> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
        """
        telegram_msg = f"💰 <b>Low Funds Alert</b>\n\nBalance: ${current_balance:.2f}\nThreshold: ${threshold:.2f}"

        self.send_email(subject, email_body, is_html=True)
        self.send_telegram(telegram_msg)
        self.send_webhook("💰 Low Funds Warning", f"Balance ${current_balance:.2f} below ${threshold:.2f}", severity="warning")

    def send_weekly_report(self, report_data):
        subject = f"📊 SitePulse AI Weekly Report - {report_data['week_start']} to {report_data['week_end']}"
        email_body = f"""
        <h2>📊 Weekly Observability Report</h2>
        <ul>
            <li><strong>Uptime:</strong> {report_data['uptime_percentage']:.1f}%</li>
            <li><strong>Average Latency:</strong> {report_data['avg_latency']:.1f}ms</li>
            <li><strong>Total Incidents:</strong> {report_data['total_incidents']}</li>
            <li><strong>Auto-fixes:</strong> {report_data['auto_fixes']}</li>
        </ul>
        """
        self.send_email(subject, email_body, is_html=True)

    def send_test_email(self):
        if not self.email_enabled:
            raise Exception("Email not configured")
        subject = "🚀 SitePulse AI - Email Test"
        body = f"""
        <h2>🚀 SitePulse AI</h2>
        <p>Email notifications are configured and working properly.</p>
        <p><strong>Generated at:</strong> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
        """
        self.send_email(subject, body, is_html=True)
        logger.info("Test email sent successfully")


notification_service = NotificationService()


def reinitialize_notifications():
    global notification_service
    notification_service = NotificationService()
    return notification_service
