#!/usr/bin/env python3
"""MassPanel installer CLI. plan/check/status are read-only."""
import argparse
import json
import os
import platform
import sys
from pathlib import Path

from config import read_password, validate
from platforms import installation_plan, platform_for, read_os_release
from preflight import inspect_host


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    plan = sub.add_parser('plan', help='Print OS-specific installation plan; no changes')
    plan.add_argument('--os', help='Preview an explicit target, e.g. rocky:9')
    plan.add_argument('--arch', default=platform.machine())
    sub.add_parser('check', help='Run read-only host checks; never install packages')
    sub.add_parser('status', help='Show persistent install status without secrets')
    install = sub.add_parser('install', help='Install on a clean supported server')
    install.add_argument('--config', required=True, type=Path, help='JSON file with hostnames, admin username, company, certificate email and public_ip')
    install.add_argument('--password-file', required=True, type=Path, help='Root-owned 0600 password file; password is never a CLI argument')
    install.add_argument('--accept-changes', action='store_true', help='Confirm that this is a clean disposable server; inspect plan and check first')
    args = parser.parse_args(argv)
    try:
        if args.command == 'plan':
            info = dict(zip(('ID','VERSION_ID'), args.os.split(':',1))) if args.os else read_os_release()
            if not info.get('VERSION_ID'): raise ValueError('--os must be ID:VERSION')
            print(json.dumps(installation_plan(platform_for(info,args.arch)),indent=2))
            return 0
        if args.command == 'check':
            result = inspect_host()
            print(json.dumps(result,indent=2))
            return 0 if result['ok'] else 2
        if args.command == 'status':
            state = Path('/var/lib/masspanel-installer/state.json')
            print(state.read_text() if state.exists() else json.dumps({'phase':'not-started'}))
            return 0
        if not args.accept_changes: raise ValueError('Review plan and check, then pass --accept-changes to install.')
        result = inspect_host()
        if not result['ok']:
            print(json.dumps(result,indent=2)); return 2
        data = json.loads(args.config.read_text())
        data['admin_password'] = read_password(args.password_file)
        data = validate(data)
        from engine import install_server
        install_server(data,Path(__file__).resolve().parents[1])
        return 0
    except (ValueError, OSError, RuntimeError) as exc:
        print('MassPanel: '+str(exc),file=sys.stderr)
        return 2


if __name__ == '__main__': sys.exit(main())
