"""Process-safe replay and revocation storage."""
from ._sqlite import connection, initialize

from .sso_tokens import CLOCK_SKEW


class SSOStore:
    def __init__(self, path):
        self.path = str(path)
        initialize(self.path)
        with self.connection() as db:
            db.execute('CREATE TABLE IF NOT EXISTS used_jti (jti TEXT PRIMARY KEY, exp INTEGER NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS revoked_sid (sid TEXT PRIMARY KEY, until INTEGER NOT NULL)')

    def connection(self):
        return connection(self.path)

    def consume(self, payload, now, *, revoke=False):
        with self.connection() as db:
            # One write transaction: a concurrent logout cannot slip in between
            # the revocation check and spending the ticket.
            db.execute('BEGIN IMMEDIATE')
            # Keep replay records throughout the verifier's clock tolerance.
            db.execute('DELETE FROM used_jti WHERE exp <= ?', (now - CLOCK_SKEW,))
            db.execute('DELETE FROM revoked_sid WHERE until <= ?', (now,))
            if not revoke and db.execute('SELECT 1 FROM revoked_sid WHERE sid = ? AND until > ?',
                                         (payload['sid'], now)).fetchone():
                return False
            inserted = db.execute('INSERT INTO used_jti VALUES (?, ?) '
                                  'ON CONFLICT(jti) DO NOTHING',
                                  (payload['jti'], payload['exp'])).rowcount
            if not revoke and not inserted:
                return False
            if revoke:
                db.execute('INSERT INTO revoked_sid VALUES (?, ?) ON CONFLICT(sid) DO UPDATE '
                           'SET until = MAX(until, excluded.until)', (payload['sid'], now + 13 * 3600))
        return True

    def revoked(self, sid, now):
        with self.connection() as db:
            return db.execute('SELECT 1 FROM revoked_sid WHERE sid = ? AND until > ?',
                              (sid, now)).fetchone() is not None
