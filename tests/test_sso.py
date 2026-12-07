import base64
import json
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, urlsplit

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from flask import Flask, session, render_template_string

from venomshadows_ui.sso import SSOClient
from venomshadows_ui.sso_store import SSOStore
from venomshadows_ui.sso_tokens import (TokenError, generate_keypair, load_private_key,
                                        load_public_key, new_id, sign, verify)


def payload(**changes):
    now = int(time.time())
    data = dict(v=1, typ='ticket', iss='auth', aud='site', sid=new_id(), jti=new_id(),
                iat=now, exp=now+60, state=new_id(), exp_session=now+43200)
    data.update(changes)
    if data['typ'] == 'logout':
        data.pop('state', None)
        data.pop('exp_session', None)
    return data


def test_keys(tmp_path):
    pem, public = generate_keypair()
    path = tmp_path / 'key.pem'
    path.write_bytes(pem)
    key = load_private_key(path)
    data = payload()
    assert verify(public, sign(key, data), typ='ticket', aud='site', max_age=60) == data
    from cryptography.hazmat.primitives import serialization
    raw = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                            serialization.NoEncryption())
    assert sign(load_private_key(base64.urlsafe_b64encode(raw).decode().rstrip('=')), data) == sign(key, data)


@pytest.mark.parametrize('changes', [dict(v=True), dict(iss='other'), dict(aud='dep'),
    dict(typ='logout'), dict(extra=1), dict(iat='1'), dict(sid='x'), dict(state='x'),
    dict(exp_session=0), dict(iat=1100), dict(exp=900),
    dict(exp=2000), dict(jti=None)])
def test_bad_fields(changes):
    key = Ed25519PrivateKey.generate()
    with pytest.raises(TokenError):
        data = payload(iat=1000, exp=1060, exp_session=50000)
        data.update(changes)
        verify(key.public_key(), sign(key, data), typ='ticket', aud='site', max_age=60, now=1000)


def test_bad_tokens():
    key = Ed25519PrivateKey.generate()
    token = sign(key, payload())
    for value in (token[:-5]+'abcde', sign(Ed25519PrivateKey.generate(), payload()),
                  'a'*4097, '', None, 'a.b.c', sign(key, [])):
        with pytest.raises(TokenError):
            verify(key.public_key(), value, typ='ticket', aud='site', max_age=60)
    raw = b'{"v":1,"v":1}'
    part = base64.urlsafe_b64encode(raw).rstrip(b'=')
    duplicate = part.decode()+'.'+base64.urlsafe_b64encode(key.sign(part)).decode().rstrip('=')
    with pytest.raises(TokenError):
        verify(key.public_key(), duplicate, typ='ticket', aud='site', max_age=60)


@pytest.fixture
def sso(tmp_path, monkeypatch):
    monkeypatch.delenv('VENOM_SSO_PUBLIC_KEY', raising=False)
    monkeypatch.setenv('VENOM_SSO_DB', str(tmp_path/'sso.db'))
    app = Flask(__name__)
    app.secret_key = 'test'
    app.config['TESTING'] = True
    app.add_url_rule('/', 'home', lambda: str(bool(session.get('logged_in'))))
    app.add_url_rule('/login', 'login', lambda: 'direct')
    app.extensions['service_calls'] = []
    app.before_request(lambda: app.extensions['service_calls'].append('service'))
    key = Ed25519PrivateKey.generate()
    client = SSOClient(app, service='SITE', is_authenticated=lambda: bool(session.get('logged_in')),
                       establish=lambda: session.update(logged_in=True), clear=lambda: session.clear(),
                       login_endpoint='login', home_endpoint='home', public_key=key.public_key())
    monkeypatch.setattr(client, '_probe_health', lambda: True)
    return app, client, key


def begin(browser, key, next_path='/private', **changes):
    response = browser.get('/sso/start', query_string={'next': next_path})
    query = parse_qs(urlsplit(response.location).query)
    assert query['service'] == ['site']
    data = payload(state=query['state'][0])
    data.update(changes)
    return data, dict(ticket=sign(key, data), state=query['state'][0])


def test_callback_logout(sso):
    app, client, key = sso
    browser = app.test_client()
    data, query = begin(browser, key)
    response = browser.get('/sso/callback', query_string=query)
    assert response.status_code == 303 and response.location == '/private'
    with browser.session_transaction() as saved:
        assert saved['sso_sid'] == data['sid']
        assert saved['sso_expires_at'] <= data['exp_session']
        assert 'sso_state' not in saved
    assert browser.get('/sso/callback', query_string=query).status_code == 400
    logout = sign(key, payload(typ='logout', sid=data['sid']))
    assert browser.post('/sso/logout', json={'token': logout}).json == {'ok': True}
    assert browser.get('/').status_code == 303
    assert browser.post('/sso/logout', json={'token': logout}).status_code == 200
    assert browser.post('/sso/logout', json={'token': 'bad'}).status_code == 400
    assert browser.post('/sso/logout', json=[]).status_code == 400


@pytest.mark.parametrize('next_path', ['//evil', 'https://evil', '/\\evil', '/%2fevil', '/\nevil', 'a'*2049])
def test_next(sso, next_path):
    app, client, key = sso
    browser = app.test_client()
    _, query = begin(browser, key, next_path)
    assert browser.get('/sso/callback', query_string=query).location == '/'


@pytest.mark.parametrize('changes', [dict(state=new_id()), dict(aud='dep'), dict(exp=1)])
def test_callback_reject(sso, changes):
    app, client, key = sso
    browser = app.test_client()
    data, query = begin(browser, key, **changes)
    if 'state' in changes:
        assert verify(key.public_key(), query['ticket'], typ='ticket', aud='site', max_age=60) == data
        assert data['state'] != query['state']
    else:
        with browser.session_transaction() as saved:
            assert saved['sso_state'] == data['state'] == query['state']
        with pytest.raises(TokenError):
            verify(key.public_key(), query['ticket'], typ='ticket', aud='site', max_age=60)
    response = browser.get('/sso/callback', query_string=query)
    assert response.status_code == 400
    assert 'Вход не удался' in response.text
    assert '/login?direct=1' in response.text


def test_disabled(tmp_path, monkeypatch):
    monkeypatch.delenv('VENOM_SSO_PUBLIC_KEY', raising=False)
    app = Flask(__name__)
    client = SSOClient(app, service='site', is_authenticated=lambda: False,
                       establish=lambda: None, clear=lambda: None,
                       login_endpoint='login', home_endpoint='home')
    assert not client.enabled and client.login_redirect('/') is None
    assert not any(r.rule.startswith('/sso') for r in app.url_map.iter_rules())


@pytest.mark.parametrize('healthy', [True, False])
def test_health_cache(sso, monkeypatch, healthy):
    app, client, key = sso
    calls = []
    monkeypatch.setattr(client, '_probe_health', lambda: calls.append(1) or healthy)
    with app.test_request_context('/'):
        for _ in range(2):
            assert (client.login_redirect('/') is not None) == healthy
        assert client.unavailable == (not healthy)
        client._health_until = 0
        client.login_redirect('/')
    assert len(calls) == 2
    if not healthy:
        assert 'sso_unavailable=1' in app.test_client().get('/sso/start').location


def test_expired_and_direct_sessions(sso):
    app, client, key = sso
    browser = app.test_client()
    with browser.session_transaction() as saved:
        saved.update(logged_in=True)
    assert browser.get('/').data == b'True'
    with browser.session_transaction() as saved:
        saved.update(sso_sid=new_id(), sso_expires_at=1)
    assert browser.get('/').status_code == 303


def test_concurrent_and_skew(tmp_path):
    path = tmp_path/'sso.db'
    store = SSOStore(path)
    data = payload()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: SSOStore(path).consume(data, data['iat']), range(16)))
    assert sum(results) == 1
    assert not store.consume(data, data['exp']+29)


def test_ticket_of_revoked_sid_is_not_spent(tmp_path):
    # Отзыв и погашение билета проверяются в одной транзакции.
    store = SSOStore(tmp_path/'sso.db')
    ticket = payload()
    logout = dict(ticket, jti='f' * 32, typ='logout')
    assert store.consume(logout, ticket['iat'], revoke=True)
    assert not store.consume(ticket, ticket['iat'])
    assert store.revoked(ticket['sid'], ticket['iat'])
    import sqlite3
    with sqlite3.connect(tmp_path/'sso.db') as db:
        assert db.execute('SELECT 1 FROM used_jti WHERE jti = ?', (ticket['jti'],)).fetchone() is None


def test_template_and_csrf(sso):
    app, client, key = sso
    with app.test_request_context('/login?sso_unavailable=1'):
        html = render_template_string('{% import "venom_ui/macros.html" as ui %}{{ ui.sso_login_button() }}')
        assert 'Войти через единый вход' in html
        assert 'Единый вход недоступен' in html
    class CSRF:
        def exempt(self, view):
            self.view = view
    csrf = CSRF()
    client.exempt_csrf(csrf)
    assert csrf.view == app.view_functions[client.logout_endpoint]


def test_replay_with_restored_state_and_revoked_ticket(sso):
    app, client, key = sso
    browser = app.test_client()
    data, query = begin(browser, key)
    assert browser.get('/sso/callback', query_string=query).status_code == 303
    with browser.session_transaction() as saved:
        saved['sso_state'] = data['state']
    assert browser.get('/sso/callback', query_string=query).status_code == 400
    browser = app.test_client()
    data, query = begin(browser, key)
    client.store.consume(payload(typ='logout', sid=data['sid']), time.time(), revoke=True)
    assert browser.get('/sso/callback', query_string=query).status_code == 400


def test_clock_boundaries():
    key = Ed25519PrivateKey.generate()
    data = payload(iat=100, exp=160, exp_session=1000)
    token = sign(key, data)
    for now in (70, 189):
        assert verify(key.public_key(), token, typ='ticket', aud='site', max_age=60, now=now) == data
    for now in (69, 190):
        with pytest.raises(TokenError):
            verify(key.public_key(), token, typ='ticket', aud='site', max_age=60, now=now)


def test_keygen_cli(tmp_path):
    import os
    import subprocess
    import sys
    path = tmp_path/'private.pem'
    command = [sys.executable, '-m', 'venomshadows_ui.sso_keygen', str(path)]
    result = subprocess.run(command, capture_output=True, text=True)
    assert result.returncode == 0 and result.stderr == ''
    public = load_public_key(result.stdout.strip())
    data = payload()
    assert verify(public, sign(load_private_key(path), data), typ='ticket', aud='site', max_age=60) == data
    original = path.read_bytes()
    assert 'PRIVATE' not in result.stdout
    if os.name == 'posix':
        assert path.stat().st_mode & 0o777 == 0o600
    assert subprocess.run(command, capture_output=True).returncode != 0
    assert path.read_bytes() == original


def test_health_transport(sso, monkeypatch):
    app, client, key = sso
    # Restore the real probe; transport is replaced so no external request is made.
    observed = []
    def unavailable(url, timeout):
        observed.append((url, timeout))
        raise TimeoutError()
    class Opener:
        open = staticmethod(unavailable)
    monkeypatch.setattr('venomshadows_ui.sso.build_opener', lambda *args: Opener())
    assert not SSOClient._probe_health(client)
    assert observed == [('https://auth.venomshadows.ru/healthz', 1.5)]

@pytest.mark.parametrize('method', ['get', 'post'])
@pytest.mark.parametrize('reason', ['expired', 'revoked', 'database'])
def test_guard_precedes_service(sso, monkeypatch, method, reason):
    import sqlite3
    app, client, key = sso
    calls = app.extensions['service_calls']
    assert app.before_request_funcs[None][0] == client._check_session
    app.add_url_rule('/protected', 'protected', lambda: calls.append('view') or 'unsafe', methods=['GET', 'POST'])
    sid = new_id()
    if reason == 'revoked':
        client.store.consume(payload(typ='logout', sid=sid), time.time(), revoke=True)
    if reason == 'database':
        def broken(*args):
            raise sqlite3.OperationalError('locked')
        monkeypatch.setattr(client.store, 'revoked', broken)
    browser = app.test_client()
    with browser.session_transaction() as saved:
        saved.update(logged_in=True, sso_sid=sid, sso_expires_at=1 if reason == 'expired' else time.time()+500)
    response = getattr(browser, method)('/protected?x=1')
    assert response.status_code == (303 if method == 'get' else 401)
    assert calls == []
    if method == 'get':
        assert parse_qs(urlsplit(response.location).query)['next'] == ['/protected?x=1']
    with browser.session_transaction() as saved:
        assert not saved


def test_session_reset_and_headers(sso):
    app, client, key = sso
    browser = app.test_client()
    _, query = begin(browser, key, '/a?b=c')
    with browser.session_transaction() as saved:
        saved.update(foreign='value', csrf_token='old')
    def establish():
        assert 'foreign' not in session and 'csrf_token' not in session
        session.update(logged_in=True, csrf_token=new_id())
    client.establish = establish
    response = browser.get('/sso/callback', query_string=query)
    assert response.location == '/a?b=c'
    with browser.session_transaction() as saved:
        assert saved['csrf_token'] != 'old'
    for response in (response, browser.get('/sso/callback'), browser.get('/missing?ticket=secret')):
        assert response.headers['Referrer-Policy'] == 'no-referrer'
        assert response.headers['Cache-Control'] == 'no-store'


@pytest.mark.parametrize('value', ['', '   \t'])
def test_disabled_clears_only_sso(monkeypatch, value):
    app = Flask(__name__)
    app.secret_key = 'test'
    app.add_url_rule('/', 'home', lambda: str(session.get('logged_in')))
    app.add_url_rule('/login', 'login', lambda: 'login')
    observed = []
    app.before_request(lambda: observed.append('service'))
    client = SSOClient(app, service='site', is_authenticated=lambda: False,
                       establish=lambda: None, clear=lambda: None, public_key=value,
                       login_endpoint='login', home_endpoint='home')
    assert app.before_request_funcs[None][0] == client._check_session
    browser = app.test_client()
    with browser.session_transaction() as saved:
        saved.update(logged_in=True)
    assert browser.get('/').data == b'True'
    observed.clear()
    with browser.session_transaction() as saved:
        saved['sso_sid'] = None
    assert browser.get('/').status_code == 303
    assert observed == []
    with browser.session_transaction() as saved:
        assert not saved


@pytest.mark.parametrize('url', ['http://auth.example', 'file:///tmp', 'https://host/path',
    'https://host/', 'https://host?x=1', 'https://host#x', 'https://user@host', 'https://', 'https://host:bad',
    'https://host?', 'https://host#', 'https://host:'])
def test_auth_origin(url):
    with pytest.raises(ValueError):
        SSOClient(Flask(__name__), service='site', is_authenticated=lambda: False,
                  establish=lambda: None, clear=lambda: None, login_endpoint='login',
                  home_endpoint='home', public_key='', auth_url=url)


def test_http_explicit_flag():
    assert not SSOClient(Flask(__name__), service='site', is_authenticated=lambda: False,
        establish=lambda: None, clear=lambda: None, login_endpoint='login', home_endpoint='home',
        public_key='', auth_url='http://localhost:8000', allow_http=True).enabled


@pytest.mark.parametrize('status', [200, 503, 'http_error', 'protocol_error'])
def test_real_health_with_fake_transport(sso, monkeypatch, status):
    from http.client import HTTPException
    from urllib.error import HTTPError
    app, client, key = sso
    class Response:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
    Response.status = status
    class Opener:
        def open(self, url, timeout):
            assert timeout == 1.5
            if status == 'http_error':
                raise HTTPError(url, 302, 'redirect', {}, None)
            if status == 'protocol_error':
                raise HTTPException('bad response')
            return Response()
    def opener(handler):
        assert handler.redirect_request(None, None, 302, '', {}, 'https://elsewhere') is None
        return Opener()
    monkeypatch.setattr('venomshadows_ui.sso.build_opener', opener)
    monkeypatch.setattr(client, '_probe_health', lambda: SSOClient._probe_health(client))
    assert client._healthy() == (status == 200)


def test_health_deadline_single_flight(sso, monkeypatch):
    import threading
    app, client, key = sso
    entered, release = threading.Event(), threading.Event()
    calls = []
    def stuck():
        calls.append(1)
        entered.set()
        release.wait(5)
        return True
    monkeypatch.setattr(client, '_probe_health', stuck)
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            start = time.monotonic()
            result = pool.submit(client._healthy)
            assert entered.wait(1)
            other = time.monotonic()
            assert not client._healthy()
            assert time.monotonic() - other < .3
            assert not result.result(timeout=2)
            assert time.monotonic() - start < 2
            assert not client._healthy()
            assert calls == [1]
    finally:
        release.set()


@pytest.mark.parametrize('operation', ['callback', 'logout'])
def test_database_failure_retry(sso, monkeypatch, operation):
    import sqlite3
    app, client, key = sso
    browser = app.test_client()
    data, query = begin(browser, key)
    original = client.store.consume
    def broken(*args, **kwargs):
        raise sqlite3.OperationalError('locked')
    monkeypatch.setattr(client.store, 'consume', broken)
    def send():
        if operation == 'callback':
            return browser.get('/sso/callback', query_string=query)
        return browser.post('/sso/logout', json={'token': sign(key, payload(typ='logout'))})
    assert send().status_code == 503
    monkeypatch.setattr(client.store, 'consume', original)
    assert send().status_code == (303 if operation == 'callback' else 200)


def test_logout_limits_and_isolation(sso):
    app, client, key = sso
    browser = app.test_client()
    data, query = begin(browser, key)
    browser.get('/sso/callback', query_string=query)
    for token in (sign(key, payload(typ='logout', aud='dep')), sign(key, payload())):
        assert browser.post('/sso/logout', json={'token': token}).status_code == 400
    other = payload(typ='logout')
    for _ in range(2):
        assert browser.post('/sso/logout', json={'token': sign(key, other)}).json == {'ok': True}
    other['jti'] = new_id()
    assert browser.post('/sso/logout', json={'token': sign(key, other)}).status_code == 200
    assert browser.get('/').data == b'True'
    assert browser.post('/sso/logout', data=b' '*4097).status_code == 413
    assert browser.post('/sso/logout', data=b' '*4096).status_code == 400


@pytest.mark.parametrize('changes', [dict(iat=True), dict(exp=False), dict(iat=1.5),
    dict(exp=1.5), dict(state='я'*32), dict(sid='я'*32)])
def test_strict_types_and_ascii(changes):
    key = Ed25519PrivateKey.generate()
    with pytest.raises(TokenError):
        verify(key.public_key(), sign(key, payload(**changes)), typ='ticket', aud='site', max_age=60)


@pytest.mark.parametrize('raw', [b'{"iat":NaN}', b'['*1100+b']'*1100])
def test_hostile_json(raw):
    key = Ed25519PrivateKey.generate()
    part = base64.urlsafe_b64encode(raw).rstrip(b'=')
    token = part.decode()+'.'+base64.urlsafe_b64encode(key.sign(part)).decode().rstrip('=')
    with pytest.raises(TokenError):
        verify(key.public_key(), token, typ='ticket', aud='site', max_age=60)


def test_noncanonical_signature():
    key = Ed25519PrivateKey.generate()
    token = sign(key, payload())
    alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_'
    token = token[:-1] + alphabet[alphabet.index(token[-1])+1]
    with pytest.raises(TokenError):
        verify(key.public_key(), token, typ='ticket', aud='site', max_age=60)


@pytest.mark.parametrize('path', ['/a?b=c', '/a%20b'])
def test_next_positive(sso, path):
    app, client, key = sso
    browser = app.test_client()
    _, query = begin(browser, key, path)
    assert browser.get('/sso/callback', query_string=query).location == path


def test_shared_now(sso, monkeypatch):
    import venomshadows_ui.sso as module
    app, client, key = sso
    browser = app.test_client()
    _, query = begin(browser, key)
    observed = []
    original_verify, original_consume = module.verify, client.store.consume
    def verifying(*args, **kwargs):
        observed.append(kwargs['now'])
        return original_verify(*args, **kwargs)
    def consuming(data, now, **kwargs):
        assert observed[-1] == now
        return original_consume(data, now, **kwargs)
    monkeypatch.setattr(module, 'verify', verifying)
    monkeypatch.setattr(client.store, 'consume', consuming)
    assert browser.get('/sso/callback', query_string=query).status_code == 303
    assert browser.post('/sso/logout', json={'token': sign(key, payload(typ='logout'))}).status_code == 200
    assert len(observed) == 2


def test_keygen_failure_cleanup(tmp_path, monkeypatch):
    import os
    import sys
    from venomshadows_ui import sso_keygen
    target = tmp_path / 'private.pem'
    monkeypatch.setattr(sys, 'argv', ['keygen', str(target)])
    def fail(*args):
        raise OSError('write failed')
    monkeypatch.setattr(os, 'fsync', fail)
    with pytest.raises(OSError):
        sso_keygen.main()
    assert list(tmp_path.iterdir()) == []


def test_posix_permissions(tmp_path, caplog):
    import os
    if os.name != 'posix':
        pytest.skip('POSIX permission bits are not Windows ACLs')
    path = tmp_path / 'private' / 'sso.db'
    SSOStore(path)
    assert path.stat().st_mode & 0o777 == 0o600
    assert path.parent.stat().st_mode & 0o777 == 0o700
    key_path = tmp_path / 'private.pem'
    key_path.write_bytes(generate_keypair()[0])
    key_path.chmod(0o644)
    load_private_key(key_path)
    assert 'broader than 0600' in caplog.text


def test_logout_unknown_length_and_deep_json(sso):
    import io
    app, client, key = sso
    browser = app.test_client()
    assert browser.post('/sso/logout', data=b'['*1100+b']'*1100).status_code == 400
    response = browser.open('/sso/logout', method='POST', environ_overrides={
        'wsgi.input': io.BytesIO(b' '*4097), 'wsgi.input_terminated': True,
        'CONTENT_LENGTH': ''})
    assert response.status_code == 413


def test_logout_database_integrity_failure(sso):
    app, client, key = sso
    with client.store.connection() as db:
        db.execute("CREATE TRIGGER fail_revocation BEFORE INSERT ON revoked_sid "
                   "BEGIN SELECT RAISE(ABORT, 'storage failure'); END")
    response = app.test_client().post('/sso/logout', json={'token': sign(key, payload(typ='logout'))})
    assert response.status_code == 503
