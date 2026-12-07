"""Generate a private key without overwriting existing files."""
import argparse
import os
import tempfile
from pathlib import Path

from .sso_tokens import generate_keypair


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path')
    args = parser.parse_args()
    private, public = generate_keypair()
    target = Path(args.path).absolute()
    fd, temporary = tempfile.mkstemp(prefix='.sso-key-', dir=target.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(private)
            stream.flush()
            os.fsync(stream.fileno())
        if os.name == 'nt':
            os.rename(temporary, target)  # Windows rename refuses existing targets.
        else:
            # Atomic publication without clobbering a concurrent file or symlink.
            os.link(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    print(public)


if __name__ == '__main__':
    main()
