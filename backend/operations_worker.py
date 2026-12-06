#!/usr/bin/env python3
"""One bounded worker tick. systemd prevents overlapping runs."""
import json
from app import app, automation, db, operations, analytics, website_analytics, hosting_health


def main():
    with app.app_context():
        with db() as c:
            previous = {r['key']: r['severity'] for r in c.execute('SELECT key,severity FROM operational_alerts WHERE resolved_at IS NULL')}
        hosting_health.tick()
        current = operations.collect_alerts()
        analytics.tick()
        website_analytics.tick()
        for key, (severity, summary) in current.items():
            if previous.get(key) != severity:
                automation.event('alert.opened', {'key': key, 'severity': severity, 'summary': summary})
        for key in previous.keys() - current.keys():
            automation.event('alert.resolved', {'key': key})
        automation.process_job()
        automation.process_webhook()
    print(json.dumps({'ok': True}))


if __name__ == '__main__':
    main()
