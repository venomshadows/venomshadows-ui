"""Shared Ed25519 wire format for auth and service clients."""
import base64
import json
import logging
import os
import stat
import re
import secrets
import time
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from . import SERVICES

CLOCK_SKEW = 30
TICKET_AGE = 60
LOGOUT_AGE = 300
SESSION_AGE = 12 * 3600
SERVICE_KEYS = frozenset(s.key for s in SERVICES)


class TokenError(ValueError):
    """Invalid signed message (intentionally no public diagnostics)."""


def new_id():
    return secrets.token_hex(16)


def _encode(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def _decode(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]+', value):
        raise ValueError('base64url')
    data = base64.b64decode(value + '=' * (-len(value) % 4), altchars=b'-_', validate=True)
    if _encode(data) != value:
        raise ValueError('noncanonical base64url')
    return data


def load_public_key(value):
    if isinstance(value, Ed25519PublicKey):
        return value
    return Ed25519PublicKey.from_public_bytes(_decode(value))


def load_private_key(value):
    if isinstance(value, Ed25519PrivateKey):
        return value
    if isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_-]{43}', value):
        return Ed25519PrivateKey.from_private_bytes(_decode(value))
    path = Path(value)
    if os.name == 'posix' and stat.S_IMODE(path.stat().st_mode) & ~0o600:
        logging.getLogger(__name__).warning('SSO private key permissions are broader than 0600: %s', path)
    key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError('Expected Ed25519 key')
    return key


def generate_keypair():
    """Return (private PKCS8 PEM bytes, public base64url string)."""
    key = Ed25519PrivateKey.generate()
    return (key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                              serialization.NoEncryption()),
            _encode(key.public_key().public_bytes(serialization.Encoding.Raw,
                                                  serialization.PublicFormat.Raw)))


def sign(private_key, payload):
    part = _encode(json.dumps(payload, separators=(',', ':'), ensure_ascii=True,
                              allow_nan=False).encode('utf-8'))
    return part + '.' + _encode(load_private_key(private_key).sign(part.encode('ascii')))


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate field')
        result[key] = value
    return result


def verify(public_key, token, *, typ, aud, max_age, now=None):
    try:
        if type(token) is not str or len(token) > 4096:
            raise ValueError()
        part, signature = token.split('.')
        load_public_key(public_key).verify(_decode(signature), part.encode('ascii'))
        payload = json.loads(_decode(part), object_pairs_hook=_object)
        fields = dict(v=int, typ=str, iss=str, aud=str, sid=str, jti=str, iat=int, exp=int)
        if typ == 'ticket':
            fields.update(state=str, exp_session=int)
        elif typ != 'logout':
            raise ValueError()
        if type(payload) is not dict or payload.keys() != fields.keys():
            raise ValueError()
        if any(type(payload[k]) is not t for k, t in fields.items()):
            raise ValueError()
        if (payload['v'] != 1 or payload['iss'] != 'auth' or payload['typ'] != typ
                or payload['aud'] not in SERVICE_KEYS or payload['aud'] != aud):
            raise ValueError()
        if any(not re.fullmatch(r'[0-9a-f]{32}', payload[k]) for k in ('sid', 'jti')):
            raise ValueError()
        now = time.time() if now is None else now
        iat, exp = payload['iat'], payload['exp']
        if not (0 < exp - iat <= max_age) or iat > now + CLOCK_SKEW or exp <= now - CLOCK_SKEW:
            raise ValueError()
        if typ == 'ticket' and (not re.fullmatch(r'[A-Za-z0-9_-]{16,64}', payload['state'])
                                or payload['exp_session'] <= now):
            raise ValueError()
        return payload
    except Exception:
        raise TokenError('Invalid token') from None
