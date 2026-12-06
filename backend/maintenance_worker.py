#!/usr/bin/env python3
"""Run due maintenance jobs independently of monitoring and provisioning."""
import json
from app import app, maintenance

if __name__ == '__main__':
    with app.app_context():
        print(json.dumps({'ran': maintenance.tick()}))
