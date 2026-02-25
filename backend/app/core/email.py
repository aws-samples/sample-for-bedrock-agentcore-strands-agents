"""Email service using AWS SES with calendar event (.ics) support."""

import logging
from datetime import datetime, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from typing import Optional

import boto3
from botocore.exceptions import ClientError

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def _generate_ics(
    summary: str,
    description: str,
    start: datetime,
    duration_minutes: int = 30,
    organizer_email: str = "",
    attendee_email: str = "",
    uid: Optional[str] = None,
    timezone: str = "Asia/Shanghai",
) -> str:
    """Generate an .ics calendar event string."""
    end = start + timedelta(minutes=duration_minutes)
    now = datetime.utcnow()

    def fmt_utc(dt: datetime) -> str:
        return dt.strftime("%Y%m%dT%H%M%SZ")

    def fmt_local(dt: datetime) -> str:
        return dt.strftime("%Y%m%dT%H%M%S")

    # If datetime has no tzinfo, treat as user's timezone
    use_tz = start.tzinfo is None
    tz_id = timezone

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Zmead AI//Task Reminder//EN",
        "METHOD:REQUEST",
        "BEGIN:VTIMEZONE",
        f"TZID:{tz_id}",
        "BEGIN:STANDARD",
        "DTSTART:19700101T000000",
        "TZOFFSETFROM:+0800",
        "TZOFFSETTO:+0800",
        "END:STANDARD",
        "END:VTIMEZONE",
        "BEGIN:VEVENT",
        f"UID:{uid or start.isoformat()}@zmead.com",
        f"DTSTAMP:{fmt_utc(now)}",
    ]
    if use_tz:
        lines.append(f"DTSTART;TZID={tz_id}:{fmt_local(start)}")
        lines.append(f"DTEND;TZID={tz_id}:{fmt_local(end)}")
    else:
        lines.append(f"DTSTART:{fmt_utc(start)}")
        lines.append(f"DTEND:{fmt_utc(end)}")
    lines.extend([
        f"SUMMARY:{summary}",
        f"DESCRIPTION:{description}",
    ])
    if organizer_email:
        lines.append(f"ORGANIZER;CN=Zmead AI:mailto:{organizer_email}")
    if attendee_email:
        lines.append(
            f"ATTENDEE;ROLE=REQ-PARTICIPANT;PARTSTAT=NEEDS-ACTION;"
            f"RSVP=TRUE:mailto:{attendee_email}"
        )
    # Reminder at event creation time (immediate)
    lines += [
        "BEGIN:VALARM",
        "TRIGGER:PT0S",
        "ACTION:DISPLAY",
        "DESCRIPTION:Task reminder from Zmead AI",
        "END:VALARM",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "\r\n".join(lines)


async def send_task_reminder_email(
    to_email: str,
    task_description: str,
    client: Optional[str],
    due_date: datetime,
    task_id: str,
    priority: str = "medium",
    timezone: str = "Asia/Shanghai",
) -> bool:
    """Send a task reminder email with .ics calendar invite via SES.

    Returns True on success, False on failure (never raises).
    """
    settings = get_settings()
    sender = settings.ses_sender_email
    if not sender:
        logger.warning("SES_SENDER_EMAIL not configured, skipping email reminder")
        return False

    # Build subject & body
    client_str = f" — {client}" if client else ""
    subject = f"[Zmead] Task Reminder: {task_description[:60]}{client_str}"

    due_str = due_date.strftime("%Y-%m-%d %H:%M UTC")
    priority_emoji = {"low": "🟢", "medium": "🔵", "high": "🟠", "urgent": "🔴"}.get(priority, "🔵")

    html_body = f"""
    <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; max-width: 520px; margin: 0 auto;">
      <div style="background: #4F46E5; color: white; padding: 20px 24px; border-radius: 12px 12px 0 0;">
        <h2 style="margin: 0; font-size: 18px;">📋 Task Reminder</h2>
      </div>
      <div style="background: #ffffff; border: 1px solid #E2E8F0; border-top: none; padding: 24px; border-radius: 0 0 12px 12px;">
        <p style="font-size: 16px; color: #1E293B; margin: 0 0 16px;"><strong>{task_description}</strong></p>
        <table style="width: 100%; font-size: 14px; color: #475569;">
          {"<tr><td style='padding: 4px 0;'>👥 Client</td><td>" + client + "</td></tr>" if client else ""}
          <tr><td style="padding: 4px 0;">📅 Due</td><td>{due_str}</td></tr>
          <tr><td style="padding: 4px 0;">{priority_emoji} Priority</td><td>{priority.capitalize()}</td></tr>
        </table>
        <p style="font-size: 13px; color: #94A3B8; margin: 20px 0 0;">A calendar event is attached. Accept it to add this reminder to your calendar.</p>
      </div>
    </div>
    """

    text_body = (
        f"Task Reminder: {task_description}\n"
        f"{'Client: ' + client + chr(10) if client else ''}"
        f"Due: {due_str}\n"
        f"Priority: {priority}\n\n"
        f"A calendar event (.ics) is attached."
    )

    # Generate .ics
    ics_description = f"Task: {task_description}"
    if client:
        ics_description += f"\\nClient: {client}"
    ics_description += f"\\nPriority: {priority}"

    ics_content = _generate_ics(
        summary=f"[Zmead] {task_description[:80]}",
        description=ics_description,
        start=due_date,
        duration_minutes=30,
        organizer_email=sender,
        attendee_email=to_email,
        uid=f"task-{task_id}@zmead.com",
        timezone=timezone,
    )

    # Build MIME message
    msg = MIMEMultipart("mixed")
    msg["Subject"] = subject
    msg["From"] = f"Zmead AI <{sender}>"
    msg["To"] = to_email

    # Alternative part (text + html)
    alt = MIMEMultipart("alternative")
    alt.attach(MIMEText(text_body, "plain", "utf-8"))
    alt.attach(MIMEText(html_body, "html", "utf-8"))
    msg.attach(alt)

    # .ics attachment
    ics_part = MIMEBase("text", "calendar", method="REQUEST")
    ics_part.set_payload(ics_content.encode("utf-8"))
    encoders.encode_base64(ics_part)
    ics_part.add_header("Content-Disposition", "attachment", filename="reminder.ics")
    msg.attach(ics_part)

    # Send via SES
    try:
        region = settings.ses_region or settings.aws_region
        ses = boto3.client("ses", region_name=region)
        ses.send_raw_email(
            Source=f"Zmead AI <{sender}>",
            Destinations=[to_email],
            RawMessage={"Data": msg.as_string()},
        )
        logger.info(f"Sent task reminder email to {to_email} for task {task_id}")
        return True
    except ClientError as e:
        logger.error(f"SES send failed: {e}")
        return False
    except Exception as e:
        logger.error(f"Email send error: {e}", exc_info=True)
        return False
