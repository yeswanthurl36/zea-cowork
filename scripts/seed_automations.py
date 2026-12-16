"""Create starter automations (paused). Usage:

docker cp scripts/seed_automations.py open-webui:/tmp/seed_automations.py
docker exec -e OWUI_API_KEY=sk-... -e MODEL_ID=<model id> open-webui python /tmp/seed_automations.py
"""

import json
import os
import urllib.error
import urllib.request

MODEL = os.environ['MODEL_ID']
WEEKDAYS = 'FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR;BYHOUR={h};BYMINUTE={m}'

AUTOMATIONS = [
    (
        'Morning inbox digest',
        WEEKDAYS.format(h=8, m=30),
        'Use the Email tool to list my unread emails (up to 25). Summarize them as: 1) Urgent / needs reply today, 2) FYI, 3) Can ignore. For each urgent one give sender, subject, a one-line summary and a suggested short reply.',
    ),
    (
        'Daily action items from email',
        WEEKDAYS.format(h=17, m=0),
        "Use the Email tool to read today's recent emails. Extract every task, request or deadline addressed to me and list them as a table: task, who asked, deadline, priority. End with the three things I should do first tomorrow.",
    ),
    (
        'Weekly status email draft',
        'FREQ=WEEKLY;BYDAY=FR;BYHOUR=16;BYMINUTE=0',
        'Draft a concise weekly status update (accomplishments, in progress, blockers, next week) based on our recent chats. Then use the Email tool to send the draft to myself so I can review and forward it.',
    ),
    (
        'Daily briefing',
        WEEKDAYS.format(h=9, m=0),
        "Give me a daily briefing: today's date and weekday, the 3 most important priorities to focus on based on my recent chats, a suggested time-blocked plan for the day, and one thing I may be forgetting.",
    ),
    (
        'Weekly recap',
        'FREQ=WEEKLY;BYDAY=FR;BYHOUR=17;BYMINUTE=0',
        'Recap my week from my recent chats: what I worked on, decisions made, open questions, and a prioritized list of next steps for Monday.',
    ),
    (
        'Monthly goals review',
        'FREQ=MONTHLY;BYMONTHDAY=1;BYHOUR=9;BYMINUTE=0',
        'Run a monthly review: ask me to list my goals, then help me assess progress on each, identify what is blocking me, and set 3 concrete targets for the month ahead.',
    ),
]

for name, rrule, prompt in AUTOMATIONS:
    body = {'name': name, 'is_active': False, 'data': {'prompt': prompt, 'model_id': MODEL, 'rrule': rrule}}
    req = urllib.request.Request(
        'http://127.0.0.1:8080/api/v1/automations/create',
        method='POST',
        data=json.dumps(body).encode(),
        headers={'Authorization': 'Bearer ' + os.environ['OWUI_API_KEY'], 'Content-Type': 'application/json'},
    )
    try:
        print(name, urllib.request.urlopen(req, timeout=60).status)
    except urllib.error.HTTPError as e:
        print(name, e.code, e.read().decode()[:300])
