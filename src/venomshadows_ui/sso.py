"""Opt-in Flask client for venomshadows SSO."""
import hmac
import os
import math
import json
import sqlite3
import threading
import time
from pathlib import Path
from urllib.parse import urlencode, urlsplit, unquote
from urllib.request import build_opener, HTTPRedirectHandler


from flask import Blueprint, g, jsonify, redirect, render_template, request, session, url_for

from . import EXTENSION_KEY
from .sso_store import SSOStore
from .sso_tokens import (SERVICE_KEYS, SESSION_AGE, TICKET_AGE, LOGOUT_AGE,
                         TokenError, load_public_key, new_id, verify)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class SSOClient:
    logout_endpoint = 'venom_sso.logout'
    csrf_exempt_endpoints = frozenset({logout_endpoint})
    public_endpoints = frozenset({'venom_sso.start', 'venom_sso.callback', logout_endpoint})

    def __init__(self, app, *, service, is_authenticated, establish, clear,
                 login_endpoint, home_endpoint, auth_url='https://auth.venomshadows.ru',
                 public_key=None, allow_http=False, extra_public_endpoints=(),
                 machine_paths=('/api/', '/healthz'), logout_endpoints=None):
        self.service = service.lower()
        if self.service not in SERVICE_KEYS:
            raise ValueError('Unknown SSO service')
        parts = urlsplit(auth_url)
        if (parts.scheme not in ({'https', 'http'} if allow_http else {'https'})
                or not parts.hostname or parts.username is not None or parts.password is not None
                or parts.path or parts.query or parts.fragment
                or any(c.isspace() for c in auth_url) or '\\' in auth_url
                or '?' in auth_url or '#' in auth_url or parts.netloc.endswith(':')):
            raise ValueError('auth_url must be an HTTPS origin without path or query')
        parts.port  # Reject malformed ports at startup.
        self.auth_url = auth_url
        self.is_authenticated, self.establish, self.clear = is_authenticated, establish, clear
        self.login_endpoint, self.home_endpoint = login_endpoint, home_endpoint
        if isinstance(logout_endpoints, (str, bytes)):
            raise TypeError('logout_endpoints must be a sequence of endpoint names, not a string')
        self.logout_endpoints = None if logout_endpoints is None else frozenset(logout_endpoints)
        if isinstance(extra_public_endpoints, (str, bytes)):
            raise TypeError('extra_public_endpoints must be a sequence of endpoint names, not a string')
        self.public_endpoints = (self.public_endpoints
                                 | frozenset({login_endpoint, 'static'})
                                 | frozenset(extra_public_endpoints))
        if isinstance(machine_paths, (str, bytes)):
            raise TypeError('machine_paths must be a sequence of path prefixes, not a string')
        self.machine_paths = tuple(machine_paths)
        if any(not isinstance(prefix, str) or not prefix.startswith('/') or prefix.strip('/') == ''
               for prefix in self.machine_paths):
            raise ValueError('machine_paths: each prefix starts with "/" and is not the root')
        key = public_key if public_key is not None else os.environ.get('VENOM_SSO_PUBLIC_KEY')
        key = key.strip() if isinstance(key, str) else key
        self.enabled = bool(key)
        self.app = app
        app.before_request_funcs.setdefault(None, []).insert(0, self._check_session)
        app.after_request(self._protect_response)
        app.extensions['venom_sso'] = self
        app.add_template_global(self, 'venom_sso')
        if not self.enabled:
            return
        self.public_key = load_public_key(key)
        self.store = SSOStore(os.environ.get('VENOM_SSO_DB') or Path(app.instance_path) / 'venom_sso.db')
        self._health_until, self._health_ok = 0, False
        self._health_lock = threading.Lock()
        self._health_running = False
        bp = Blueprint('venom_sso', __name__, template_folder='templates')
        bp.add_url_rule('/sso/start', 'start', self._start, methods=['GET'])
        bp.add_url_rule('/sso/callback', 'callback', self._callback, methods=['GET'])
        bp.add_url_rule('/sso/logout', 'logout', self._logout, methods=['POST'])
        app.register_blueprint(bp)

    def exempt_csrf(self, csrf):
        """Register Flask-WTF exemption; custom guards use csrf_exempt_endpoints."""
        if self.enabled:
            csrf.exempt(self.app.view_functions[self.logout_endpoint])

    @property
    def unavailable(self):
        return bool(getattr(g, 'venom_sso_unavailable', False) or request.args.get('sso_unavailable') == '1')

    def _safe_next(self, value):
        if isinstance(value, str) and len(value) <= 2048:
            decoded = unquote(value)
            if (decoded.startswith('/') and not decoded.startswith('//') and '\\' not in decoded
                    and not any(ord(c) < 32 or ord(c) == 127 for c in decoded)):
                try:
                    parts = urlsplit(decoded)
                    if not parts.scheme and not parts.netloc:
                        return value
                except ValueError:
                    pass
        return url_for(self.home_endpoint)

    def _probe_health(self):
        try:
            with build_opener(_NoRedirect()).open(self.auth_url + '/healthz', timeout=1.5) as response:
                return response.status == 200
        except Exception:
            return False

    def _healthy(self):
        started = time.monotonic()
        with self._health_lock:
            if started < self._health_until or self._health_running:
                return self._health_ok if started < self._health_until else False
            self._health_running = True

        def probe():
            ok = False
            try:
                ok = bool(self._probe_health())
            except Exception:
                pass
            finally:
                with self._health_lock:
                    self._health_ok = ok and time.monotonic() - started < 1.5
                    self._health_until = time.monotonic() + 30
                    self._health_running = False

        worker = threading.Thread(target=probe, daemon=True)
        worker.start()
        worker.join(max(0, 1.5 - (time.monotonic() - started)))
        with self._health_lock:
            return self._health_ok if not self._health_running else False

    def _protect_response(self, response):
        if request.endpoint == 'venom_sso.callback' or 'ticket' in request.args:
            response.headers['Referrer-Policy'] = 'no-referrer'
            response.headers['Cache-Control'] = 'no-store'
        return response

    def login_redirect(self, next_path=None):
        if not self.enabled:
            return None
        if not self._healthy():
            g.venom_sso_unavailable = True
            return None
        state = new_id()
        session['sso_state'] = state
        session['sso_next'] = self._safe_next(next_path)
        return redirect(self.auth_url + '/authorize?' + urlencode({'service': self.service, 'state': state}))

    def _start(self):
        next_path = self._safe_next(request.args.get('next'))
        if self.is_authenticated():
            return redirect(next_path)
        return self.login_redirect(next_path) or redirect(url_for(self.login_endpoint, direct=1, sso_unavailable=1))

    def logout_url(self):
        return self.auth_url + '/logout?' + urlencode({'service': self.service})

    def _callback(self):
        now = time.time()
        try:
            payload = verify(self.public_key, request.args.get('ticket'), typ='ticket',
                             aud=self.service, max_age=TICKET_AGE, now=now)
            state = session.get('sso_state')
            supplied = request.args.get('state')
            if (not isinstance(state, str) or supplied != state
                    or not hmac.compare_digest(payload['state'], state)):
                raise TokenError('Invalid state')
            if not self.store.consume(payload, now):
                raise TokenError('Replay or revoked session')
            next_path = self._safe_next(session.pop('sso_next', None))
            session.clear()
            g.pop('csrf_token', None)
            self.establish()
            session['sso_sid'] = payload['sid']
            session['sso_expires_at'] = min(now + SESSION_AGE, payload['exp_session'])
            return redirect(next_path, code=303)
        except sqlite3.Error:
            return 'SSO temporarily unavailable', 503
        except TokenError:
            self.app.logger.warning('SSO callback rejected: invalid ticket, state or replay')
            return render_template('venom_ui/sso_error.html',
                                   fallback_url=url_for(self.login_endpoint, direct=1)), 400

    def _logout(self):
        if request.content_length is not None and request.content_length > 4096:
            return jsonify(ok=False), 413
        raw = request.stream.read(4097)
        if len(raw) > 4096:
            return jsonify(ok=False), 413
        now = time.time()
        try:
            data = json.loads(raw)
            payload = verify(self.public_key, data.get('token') if isinstance(data, dict) else None,
                             typ='logout', aud=self.service, max_age=LOGOUT_AGE, now=now)
            self.store.consume(payload, now, revoke=True)
        except sqlite3.Error:
            return jsonify(ok=False), 503
        except (ValueError, UnicodeError, RecursionError):
            self.app.logger.warning('SSO logout rejected: invalid token')
            return jsonify(ok=False), 400
        return jsonify(ok=True)

    def _is_machine_path(self, path):
        """Prefix match on a whole path segment: /healthz and /healthz/x, not /healthzx."""
        for prefix in self.machine_paths:
            base = prefix.rstrip('/')
            if path == base or path.startswith(base + '/'):
                return True
        return False

    def logout_response(self):
        # An empty session must stay untouched: clearing it would send a deleting
        # Set-Cookie, and a cross-site POST arrives without the Lax cookie.
        if session:
            self.clear()
            session.clear()
        if self.enabled and self._healthy():
            return redirect(self.logout_url(), 303)
        return None

    def _logout_redirect(self):
        # No full login left: nothing for CSRF to protect, only a confirmation page on auth.
        return self.logout_response() or redirect(url_for(self.login_endpoint, direct=1), 303)

    def _check_session(self):
        endpoints = self.logout_endpoints
        if endpoints is None:
            ui = self.app.extensions.get(EXTENSION_KEY)
            endpoints = (ui.logout_endpoint,) if ui else ()
        logout = self.enabled and request.endpoint in endpoints
        if 'sso_sid' not in session:
            if logout and not self.is_authenticated():
                return self._logout_redirect()
            return None
        sid = session.get('sso_sid')
        now = time.time()
        expires = session.get('sso_expires_at')
        try:
            invalid = (not self.enabled or type(sid) is not str
                       or type(expires) not in (int, float) or not math.isfinite(expires)
                       or expires <= now or self.store.revoked(sid, now))
        except sqlite3.Error:
            invalid = True
        if invalid:
            if logout:
                return self._logout_redirect()
            self.clear()
            session.clear()
            # Clear stale browser credentials even on public and machine routes.
            # Their own authentication and CSRF guards still run normally.
            if (request.endpoint in self.public_endpoints
                    or self._is_machine_path(request.path)):
                return None
            if request.method == 'GET':
                next_path = self._safe_next(request.full_path[:-1] if request.full_path.endswith('?') and not request.query_string else request.full_path)
                return redirect(url_for(self.login_endpoint, next=next_path), code=303)
            mode = request.headers.get('Sec-Fetch-Mode')
            if (mode == 'navigate' if mode else
                    'X-Requested-With' not in request.headers
                    and request.accept_mimetypes['text/html'] > request.accept_mimetypes['application/json']):
                return redirect(url_for(self.login_endpoint, next=url_for(self.home_endpoint)), 303)
            return jsonify(ok=False), 401
