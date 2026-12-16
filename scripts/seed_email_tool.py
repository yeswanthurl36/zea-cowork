"""Add an Email (SMTP/IMAP) tool. Credentials are set afterwards in the tool's Valves in the UI.

docker cp scripts/seed_email_tool.py open-webui:/tmp/seed_email_tool.py
docker exec -e OWUI_API_KEY=sk-... open-webui python /tmp/seed_email_tool.py
"""

import json
import os
import urllib.error
import urllib.request

CONTENT = '''"""
title: Email (SMTP / IMAP)
description: Send emails and read/search the inbox. Set credentials in this tool's Valves (use an app password).
version: 1.0.0
"""

import email
import imaplib
import smtplib
from email.header import decode_header, make_header
from email.message import EmailMessage

from pydantic import BaseModel, Field


class Tools:
    class Valves(BaseModel):
        smtp_host: str = Field("smtp.gmail.com", description="SMTP server")
        smtp_port: int = Field(587, description="SMTP port (587 STARTTLS)")
        imap_host: str = Field("imap.gmail.com", description="IMAP server")
        username: str = Field("", description="Email address / login")
        password: str = Field("", description="App password (not your normal password)")
        from_name: str = Field("", description="Optional display name")
        allow_send: bool = Field(True, description="Disable to make the tool read-only")

    def __init__(self):
        self.valves = self.Valves()

    def _ready(self):
        return bool(self.valves.username and self.valves.password)

    def send_email(self, to: str, subject: str, body: str, cc: str = "") -> str:
        """
        Send a plain-text email.
        :param to: Recipient address(es), comma separated.
        :param subject: Subject line.
        :param body: Message body.
        :param cc: Optional CC address(es), comma separated.
        :return: Confirmation or error.
        """
        if not self.valves.allow_send:
            return "Sending is disabled in this tool's Valves."
        if not self._ready():
            return "Email credentials are not configured in the tool's Valves."
        msg = EmailMessage()
        msg["From"] = f"{self.valves.from_name} <{self.valves.username}>" if self.valves.from_name else self.valves.username
        msg["To"], msg["Subject"] = to, subject
        if cc:
            msg["Cc"] = cc
        msg.set_content(body)
        try:
            with smtplib.SMTP(self.valves.smtp_host, self.valves.smtp_port, timeout=30) as s:
                s.starttls()
                s.login(self.valves.username, self.valves.password)
                s.send_message(msg)
        except Exception as e:
            return f"Failed to send: {e}"
        return f"Email sent to {to}."

    def list_recent_emails(self, count: int = 10, unread_only: bool = True, search: str = "") -> str:
        """
        List recent emails from the inbox.
        :param count: How many to return (max 25).
        :param unread_only: Only unread messages.
        :param search: Optional text to search for in the subject or sender.
        :return: Sender, subject, date and a short preview for each message.
        """
        if not self._ready():
            return "Email credentials are not configured in the tool's Valves."
        count = max(1, min(25, count))
        crit = ["UNSEEN"] if unread_only else ["ALL"]
        if search:
            crit = ["OR", "SUBJECT", f'"{search}"', "FROM", f'"{search}"'] if not unread_only else ["UNSEEN", "SUBJECT", f'"{search}"']
        try:
            m = imaplib.IMAP4_SSL(self.valves.imap_host)
            m.login(self.valves.username, self.valves.password)
            m.select("INBOX", readonly=True)
            _, data = m.search(None, *crit)
            ids = data[0].split()[-count:][::-1]
            out = []
            for i in ids:
                _, d = m.fetch(i, "(BODY.PEEK[])")
                msg = email.message_from_bytes(d[0][1])
                subj = str(make_header(decode_header(msg.get("Subject", ""))))
                preview = ""
                part = msg.get_body(preferencelist=("plain",))
                if part:
                    preview = " ".join(part.get_content().split())[:300]
                out.append(f"From: {msg.get('From')}\\nDate: {msg.get('Date')}\\nSubject: {subj}\\n{preview}\\n")
            m.logout()
        except Exception as e:
            return f"Failed to read mail: {e}"
        return "\\n---\\n".join(out) or "No matching emails."
'''

req = urllib.request.Request(
    'http://127.0.0.1:8080/api/v1/tools/create',
    method='POST',
    data=json.dumps(
        {
            'id': 'email_tool',
            'name': 'Email (SMTP / IMAP)',
            'content': CONTENT,
            'meta': {'description': 'Send emails and read the inbox.'},
            'access_grants': [],
        }
    ).encode(),
    headers={'Authorization': 'Bearer ' + os.environ['OWUI_API_KEY'], 'Content-Type': 'application/json'},
)
try:
    print(urllib.request.urlopen(req, timeout=60).status)
except urllib.error.HTTPError as e:
    print(e.code, e.read().decode()[:300])
