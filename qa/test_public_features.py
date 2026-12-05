import base64
import json
import time
import unittest
from unittest.mock import patch

import test_backend
from account_security import digest, totp
from automation import deliver_webhook

panel = test_backend.panel


class PublicFeatureTests(unittest.TestCase):
    setUp = test_backend.BackendFeatureTests.setUp
    tearDown = test_backend.BackendFeatureTests.tearDown
    login_as = test_backend.BackendFeatureTests.login_as

    def post(self, path, data=None):
        return self.client.post(path, json=data or {}, headers={'X-CSRF-Token': 'token'})

    def test_rfc6238_vector(self):
        secret = base64.b32encode(b'12345678901234567890').decode()
        self.assertEqual(totp(secret, 59 // 30, 8), '94287082')
        self.assertEqual(totp(secret, 20000000000 // 30, 8), '65353130')

    def test_old_cookies_and_disabled_accounts_are_rejected(self):
        with self.client.session_transaction() as s:
            s.update(username='admin', role='admin', csrf='token')
        self.assertEqual(self.client.get('/api/users').status_code, 401)
        self.login_as('alice', 'client', 'alice')
        with panel.db() as c:
            c.execute("UPDATE accounts SET active=0 WHERE username='alice'")
        self.assertEqual(self.client.get('/api/domains').status_code, 401)

    def test_revoked_session_cannot_be_replayed(self):
        self.login_as('alice', 'client', 'alice')
        cookie = self.client.get_cookie('masspanel_session').value
        result = self.client.delete('/api/account/sessions/all', headers={'X-CSRF-Token': 'token'})
        self.assertEqual(result.status_code, 200)
        self.client.set_cookie('masspanel_session', cookie)
        self.assertEqual(self.client.get('/api/session').status_code, 401)

    def test_mfa_enrollment_consumption_and_recovery(self):
        self.login_as('alice', 'client', 'alice')
        result = self.post('/api/account/security/enroll', {'password': 'ValidPassword123!'}).get_json()
        secret = result['secret']
        code = totp(secret, int(time.time()) // 30)
        confirmed = self.post('/api/account/security/confirm', {'code': code})
        self.assertEqual(confirmed.status_code, 200)
        recovery = confirmed.get_json()['recovery_codes']
        with panel.db() as c:
            row = c.execute("SELECT * FROM authenticators WHERE username='alice'").fetchone()
            self.assertNotIn(secret, row['secret'])
            self.assertNotIn(recovery[0], row['recovery'])
        self.assertFalse(panel.security.verify('alice', code))
        self.assertTrue(panel.security.verify('alice', recovery[0]))
        self.assertFalse(panel.security.verify('alice', recovery[0]))
        fresh = panel.app.test_client()
        denied = fresh.post('/api/login', json={'username': 'alice', 'password': 'ValidPassword123!'})
        self.assertEqual(denied.status_code, 401)
        self.assertTrue(denied.get_json()['mfa_required'])
        accepted = fresh.post('/api/login', json={'username': 'alice', 'password': 'ValidPassword123!', 'code': recovery[1]})
        self.assertEqual(accepted.status_code, 200)
        self.assertEqual(fresh.get('/api/session').status_code, 200)

    def test_confirmation_requires_csrf_and_pending_enrollment(self):
        self.login_as('alice', 'client', 'alice')
        self.assertEqual(self.client.post('/api/account/security/enroll', json={'password': 'ValidPassword123!'}).status_code, 403)
        self.assertEqual(self.post('/api/account/security/confirm', {'code': '123456'}).status_code, 400)

    def test_session_isolation_and_impersonation(self):
        self.login_as('bob', 'client', 'bob')
        self.login_as('alice', 'client', 'alice')
        self.client.delete('/api/account/sessions/' + digest('test-bob'), headers={'X-CSRF-Token': 'token'})
        with panel.db() as c:
            self.assertIsNotNone(c.execute('SELECT 1 FROM browser_sessions WHERE username="bob"').fetchone())
        self.login_as('admin', 'admin')
        self.post('/api/users/alice/impersonate')
        self.assertEqual(self.client.get('/api/account/security').status_code, 403)
        self.assertEqual(self.post('/api/account/security/enroll', {'password': 'ValidPassword123!'}).status_code, 403)
        self.assertEqual(self.post('/api/impersonation/stop').status_code, 200)

    def test_scoped_tokens_expire_revoke_and_require_reauth(self):
        self.login_as('admin', 'admin')
        self.assertEqual(self.post('/api/automation/tokens', {'name': 'test', 'scopes': ['sites:read']}).status_code, 403)
        created = self.post('/api/automation/tokens', {'name': 'test', 'scopes': ['sites:read'], 'password': 'ValidPassword123!'})
        self.assertEqual(created.status_code, 201)
        token = created.get_json()['token']
        headers = {'Authorization': 'Bearer ' + token}
        self.assertEqual(self.client.get('/api/v1/domains', headers=headers).status_code, 200)
        self.assertEqual(self.client.get('/api/v1/alerts', headers=headers).status_code, 403)
        with panel.db() as c:
            row = c.execute('SELECT * FROM automation_tokens WHERE token_hash=?', (digest(token),)).fetchone()
            self.assertNotEqual(token, row['token_hash'])
            c.execute('UPDATE automation_tokens SET expires_at=0 WHERE id=?', (row['id'],))
        self.assertEqual(self.client.get('/api/v1/domains', headers=headers).status_code, 401)

    def test_jobs_are_idempotent_and_token_revocation_cancels_queued_job(self):
        self.login_as('admin', 'admin')
        created = self.post('/api/automation/tokens', {'name': 'provision', 'scopes': ['provision:write'], 'password': 'ValidPassword123!'}).get_json()
        headers = {'Authorization': 'Bearer ' + created['token'], 'Idempotency-Key': 'unique-idempotency-key'}
        data = {'operation': 'create_domain', 'domain': 'new.example.com', 'owner': 'alice'}
        first = self.client.post('/api/v1/jobs', json=data, headers=headers)
        again = self.client.post('/api/v1/jobs', json=data, headers=headers)
        self.assertEqual(first.status_code, 202)
        self.assertEqual(first.get_json()['id'], again.get_json()['id'])
        changed = self.client.post('/api/v1/jobs', json={**data, 'owner': 'bob'}, headers=headers)
        self.assertEqual(changed.status_code, 409)
        with panel.db() as c:
            c.execute('DELETE FROM automation_tokens')
        panel.automation.process_job()
        with panel.db() as c:
            self.assertEqual(c.execute('SELECT status FROM provisioning_jobs WHERE id=?', (first.get_json()['id'],)).fetchone()[0], 'failed')

    def test_onboarding_and_diagnostics_are_tenant_scoped(self):
        self.login_as('alice', 'client', 'alice')
        data = self.client.get('/api/onboarding').get_json()
        self.assertEqual([row['domain'] for row in data['domains']], ['alice.example.com'])
        with patch('operations.dns_query') as query:
            self.assertEqual(self.post('/api/mail/diagnostics', {'domain': 'bob.example.com'}).status_code, 404)
            query.assert_not_called()
        self.assertEqual(self.client.get('/api/operations/support-bundle').status_code, 403)

    def test_support_export_never_contains_customer_names_or_credentials(self):
        self.login_as('admin', 'admin')
        response = self.client.get('/api/operations/support-bundle')
        body = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        for private in ('alice', 'bob', 'ValidPassword', 'password_hash', 'example.com', '/home/'):
            self.assertNotIn(private, body)

    def test_webhooks_block_private_addresses_and_redirect_targets(self):
        for url in ('http://example.com', 'https://user:pass@example.com', 'https://example.com:8443', 'https://example.com/#x'):
            with self.assertRaises(ValueError):
                deliver_webhook(url, 'secret', {})
        with patch('automation.socket.getaddrinfo', return_value=[(2, 1, 6, '', ('127.0.0.1', 443))]):
            with self.assertRaises(ValueError):
                deliver_webhook('https://example.com/hook', 'secret', {})

    def test_s3_destination_validation_keeps_credentials_private(self):
        payload = {'destination_type': 's3', 'remote_path': 'my-bucket/backups', 'destination_config': {'endpoint': 'https://s3.example.com', 'region': 'us-east-1', 'access_key_id': 'access', 'secret_access_key': 'secret'}}
        kind, config, path = panel._validate_backup_destination(payload)
        self.assertEqual(kind, 's3')
        self.assertEqual(path, 'my-bucket/backups')
        encrypted = panel._encrypt_backup_destination(config)
        self.assertNotIn('secret_access_key', encrypted)
        self.assertEqual(panel._decrypt_backup_destination(encrypted), config)
        with self.assertRaises(ValueError):
            panel._validate_backup_destination({**payload, 'destination_config': {**config, 'endpoint': 'http://s3.example.com'}})
