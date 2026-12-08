from concurrent.futures import ThreadPoolExecutor
import os
import sqlite3

import pytest
from flask import request
from werkzeug.middleware.proxy_fix import ProxyFix

from venomshadows_ui.login_guard import LoginLimiter, address_key, client_ip, trust_proxy


@pytest.mark.parametrize('address,expected', [
    ('1.2.3.4', '1.2.3.4'), ('::ffff:1.2.3.4', '1.2.3.4'),
    ('2001:db8:1:2::1234', '2001:db8:1:2::/64'),
    ('garbage', 'unknown'), ('', 'unknown'), (None, 'unknown')])
def test_address(address, expected):
    assert address_key(address) == expected


@pytest.mark.parametrize('hops', [0, 1, 2, 3])
def test_proxy_env(app, monkeypatch, hops):
    monkeypatch.setenv('VENOM_PROXY_HOPS', str(hops))
    original = app.wsgi_app
    trust_proxy(app)
    app.add_url_rule('/address', 'address', lambda: [client_ip(), request.scheme, request.host])
    response = app.test_client().get('/address', headers={
        'X-Forwarded-For': 'fake, 1.2.3.4, 5.6.7.8',
        'X-Forwarded-Proto': 'https, https, https', 'X-Forwarded-Host': 'evil'})
    assert response.json == [
        ['127.0.0.1', '5.6.7.8', '1.2.3.4', 'unknown'][hops],
        'https' if hops else 'http', 'localhost']
    assert app.extensions['venom_proxy'] == hops
    if not hops:
        assert app.wsgi_app == original
    with pytest.raises(RuntimeError):
        trust_proxy(app, 0)


@pytest.mark.parametrize('value', ['bad', '-1', '4', '1.5'])
def test_bad_env(app, monkeypatch, value):
    monkeypatch.setenv('VENOM_PROXY_HOPS', value)
    with pytest.raises(ValueError):
        trust_proxy(app)


@pytest.mark.parametrize('value', [-1, 4, 1.0, True, '1'])
def test_bad_hops(app, value):
    with pytest.raises(ValueError):
        trust_proxy(app, value)


def test_existing_proxy(app):
    class Wrapper:
        def __init__(self, wrapped):
            self.app = wrapped
    app.wsgi_app = Wrapper(ProxyFix(app.wsgi_app))
    with pytest.raises(RuntimeError, match='ProxyFix already installed'):
        trust_proxy(app, 0)


@pytest.fixture
def limiter(app, tmp_path):
    trust_proxy(app, 1)
    return LoginLimiter(app, tmp_path / 'private' / 'login.db')


def reserve(app, limiter, address='1.2.3.4'):
    with app.test_request_context(environ_base={'REMOTE_ADDR': address}):
        return limiter.reserve()


def test_limit_and_spoofing(app, limiter):
    app.add_url_rule('/reserve', 'reserve', lambda: limiter.reserve() or 'blocked')
    browser = app.test_client()
    for i in range(6):
        response = browser.get('/reserve', headers={'X-Forwarded-For': f'10.0.0.{i}, 1.2.3.4'})
        assert (response.data == b'blocked') == (i == 5)
    assert reserve(app, limiter, '2.3.4.5')
    assert app.extensions['venom_login_limiter'] is limiter


def test_total_block(app, limiter, monkeypatch):
    clock = [1000]
    monkeypatch.setattr('venomshadows_ui.login_guard.time.time', lambda: clock[0])
    markers = [reserve(app, limiter, f'10.0.0.{i}') for i in range(50)]
    assert all(markers)
    assert reserve(app, limiter, '11.0.0.1') is None
    clock[0] += 10
    limiter.finish(markers[-1], success=False)
    clock[0] = 1300  # Attempts expired, but the failure's block is still active.
    assert reserve(app, limiter) is None
    clock[0] = 1310
    assert reserve(app, limiter)


def test_success_only_removes_own_attempt(app, limiter):
    markers = [reserve(app, limiter) for _ in range(5)]
    limiter.finish(markers[0], success=False)
    limiter.finish(markers[1], success=True)
    assert reserve(app, limiter)
    assert reserve(app, limiter) is None
    with sqlite3.connect(limiter.path) as db:
        assert db.execute('SELECT id FROM venom_login_attempts WHERE id=?', (markers[0],)).fetchone()


def test_concurrent_and_restart(app, limiter):
    other = LoginLimiter(app, limiter.path)
    with ThreadPoolExecutor(max_workers=12) as pool:
        markers = list(pool.map(lambda i: reserve(app, limiter if i % 2 else other), range(30)))
    assert sum(marker is not None for marker in markers) == 5
    restarted = LoginLimiter(app, limiter.path)
    assert reserve(app, restarted) is None


def test_requires_proxy(app, tmp_path):
    with pytest.raises(RuntimeError, match='trust_proxy'):
        LoginLimiter(app, tmp_path / 'login.db')


def test_database_error(app, limiter, caplog):
    with sqlite3.connect(limiter.path) as db:
        db.execute('DROP TABLE venom_login_attempts')
    assert reserve(app, limiter) is None
    assert 'Login reservation failed' in caplog.text


def test_paths_and_storage(app, tmp_path, monkeypatch):
    trust_proxy(app, 0)
    app.instance_path = str(tmp_path / 'instance')
    monkeypatch.delenv('VENOM_LOGIN_DB', raising=False)
    default = LoginLimiter(app)
    assert default.path == str(tmp_path / 'instance' / 'venom_login.db')
    monkeypatch.setenv('VENOM_LOGIN_DB', str(tmp_path / 'env.db'))
    assert LoginLimiter(app).path == str(tmp_path / 'env.db')
    explicit = LoginLimiter(app, tmp_path / 'explicit.db')
    assert explicit.path == str(tmp_path / 'explicit.db')
    with sqlite3.connect(default.path) as db:
        assert db.execute('PRAGMA journal_mode').fetchone()[0] == 'wal'
    if os.name == 'posix':
        assert os.stat(default.path).st_mode & 0o777 == 0o600
        assert os.stat(app.instance_path).st_mode & 0o777 == 0o700


def test_address_window_expires(app, limiter, monkeypatch):
    clock = [1000]
    monkeypatch.setattr('venomshadows_ui.login_guard.time.time', lambda: clock[0])
    for _ in range(5):
        limiter.finish(reserve(app, limiter), success=False)
    assert reserve(app, limiter) is None
    clock[0] = 1299
    assert reserve(app, limiter) is None
    clock[0] = 1301
    assert reserve(app, limiter)
    assert limiter.message.startswith('Слишком много попыток входа')


@pytest.mark.parametrize('value', ['', ' '])
def test_empty_env_is_default(app, monkeypatch, value):
    monkeypatch.setenv('VENOM_PROXY_HOPS', value)
    trust_proxy(app)
    assert app.extensions['venom_proxy'] == 1
