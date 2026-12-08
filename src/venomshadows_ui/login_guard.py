"""Trusted client addresses and shared, restart-safe login reservations."""
import ipaddress
import os
import secrets
import sqlite3
import time
from pathlib import Path

from flask import request
from werkzeug.middleware.proxy_fix import ProxyFix

from ._sqlite import connection, initialize

__all__ = ['trust_proxy', 'client_ip', 'address_key', 'LoginLimiter']


def trust_proxy(app, hops=None):
    if 'venom_proxy' in app.extensions:
        raise RuntimeError('trust_proxy already called')
    wrapped = app.wsgi_app
    for _ in range(20):
        if isinstance(wrapped, ProxyFix):
            raise RuntimeError("ProxyFix already installed: remove the service's own ProxyFix")
        wrapped = getattr(wrapped, 'app', None)
        if wrapped is None:
            break
    if hops is None:
        try:
            hops = int(os.environ.get('VENOM_PROXY_HOPS', '').strip() or '1')
        except ValueError:
            raise ValueError('VENOM_PROXY_HOPS must be an integer from 0 to 3') from None
    if type(hops) is not int or not 0 <= hops <= 3:
        raise ValueError('hops must be an integer from 0 to 3')
    if hops:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=hops, x_proto=hops,
                                x_host=0, x_port=0, x_prefix=0)
    app.extensions['venom_proxy'] = hops


def address_key(address):
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return 'unknown'
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network(f'{ip}/64', strict=False))
    return str(ip)


def client_ip():
    return address_key(request.remote_addr)


class LoginLimiter:
    message = 'Слишком много попыток входа. Вход временно заблокирован; попробуйте через 5 минут.'

    def __init__(self, app, path=None, *, per_address=5, total=50, window=300, block=300):
        if 'venom_proxy' not in app.extensions:
            raise RuntimeError('Call trust_proxy before LoginLimiter')
        self.app = app
        self.path = str(path or os.environ.get('VENOM_LOGIN_DB') or Path(app.instance_path) / 'venom_login.db')
        self.per_address, self.total = per_address, total
        self.window, self.block = window, block
        initialize(self.path)
        with connection(self.path) as db:
            db.execute('CREATE TABLE IF NOT EXISTS venom_login_attempts '
                       '(id TEXT PRIMARY KEY, address TEXT NOT NULL, stamp REAL NOT NULL)')
            db.execute('CREATE INDEX IF NOT EXISTS venom_login_stamp ON venom_login_attempts(stamp)')
            db.execute('CREATE TABLE IF NOT EXISTS venom_login_block '
                       '(id INTEGER PRIMARY KEY CHECK(id=1), until REAL NOT NULL)')
            db.execute('INSERT OR IGNORE INTO venom_login_block VALUES (1, 0)')
        app.extensions['venom_login_limiter'] = self

    def reserve(self):
        marker, key = secrets.token_hex(16), client_ip()
        try:
            with connection(self.path) as db:
                db.execute('BEGIN IMMEDIATE')
                now = time.time()  # After the lock: waiting for it must not age the window.
                db.execute('DELETE FROM venom_login_attempts WHERE stamp<=?', (now - self.window,))
                if db.execute('SELECT until FROM venom_login_block WHERE id=1').fetchone()[0] > now:
                    return None
                total = db.execute('SELECT count(*) FROM venom_login_attempts').fetchone()[0]
                local = db.execute('SELECT count(*) FROM venom_login_attempts WHERE address=?', (key,)).fetchone()[0]
                # Pending requests occupy capacity too.
                if total >= self.total or local >= self.per_address:
                    return None
                db.execute('INSERT INTO venom_login_attempts VALUES (?, ?, ?)', (marker, key, now))
            return marker
        except sqlite3.Error:
            self.app.logger.exception('Login reservation failed')
            return None

    def finish(self, marker, *, success):
        try:
            self._finish(marker, success)
        except sqlite3.Error:
            # The reservation stays and expires with the window: fail closed, but
            # never turn a correct password into a server error.
            self.app.logger.exception('Login attempt bookkeeping failed')

    def _finish(self, marker, success):
        with connection(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            now = time.time()
            if success:
                db.execute('DELETE FROM venom_login_attempts WHERE id=?', (marker,))
            else:
                total = db.execute('SELECT count(*) FROM venom_login_attempts WHERE stamp>?',
                                   (now - self.window,)).fetchone()[0]
                if total >= self.total:
                    if db.execute('SELECT until FROM venom_login_block WHERE id=1').fetchone()[0] <= now:
                        self.app.logger.warning('Login blocked for everyone: %d failed attempts in %d s',
                                                total, self.window)
                    db.execute('UPDATE venom_login_block SET until=max(until, ?) WHERE id=1',
                               (now + self.block,))
