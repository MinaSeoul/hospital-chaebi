"""Run source/integration checks with outbound sockets blocked (no Azure access)."""
import argparse
import asyncio
import ipaddress
import os
from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    if sys.platform == 'win32':
        # The suite uses in-process ASGI and needs no Windows IOCP transport.
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--server-only', action='store_true')
    args = parser.parse_args()
    os.chdir(ROOT)
    for name in list(os.environ):
        if name.startswith(('AZURE_', 'BLOB_', 'DI_', 'SPEECH_', 'VISION_')) or name in {'API_KEY', 'PLAN_EXAMPLE_PATH'}:
            os.environ.pop(name, None)
    blocked = []
    original_connect, original_connect_ex = socket.socket.connect, socket.socket.connect_ex
    original_resolve = socket.getaddrinfo
    original_pair = socket.socketpair
    recovered_pairs = []

    def local_pair(*positional, **keywords):
        # Some Windows hosts intermittently reject the loopback listener used
        # by asyncio's wakeup pipe (WSAEFAULT). Retry only this local primitive;
        # never retry an API request or suppress a test failure.
        for attempt in range(20):
            try:
                return original_pair(*positional, **keywords)
            except OSError as error:
                if sys.platform != 'win32' or error.winerror != 10014 or attempt == 19:
                    raise
                recovered_pairs.append(1)

    def allowed(host):
        if host == 'localhost':
            return True
        try:
            return ipaddress.ip_address(host).is_loopback
        except (ValueError, TypeError):
            return False

    def connect(sock, address):
        if isinstance(address, tuple) and not allowed(address[0]):
            blocked.append(1)
            raise OSError('Outbound network disabled for offline checks')
        return original_connect(sock, address)

    def connect_ex(sock, address):
        if isinstance(address, tuple) and not allowed(address[0]):
            blocked.append(1)
            raise OSError('Outbound network disabled for offline checks')
        return original_connect_ex(sock, address)

    def resolve(host, *positional, **keywords):
        if not allowed(host):
            blocked.append(1)
            raise OSError('External DNS disabled for offline checks')
        return original_resolve(host, *positional, **keywords)

    suite = unittest.TestSuite()
    with patch.object(socket.socket, 'connect', connect), patch.object(socket.socket, 'connect_ex', connect_ex), patch.object(socket, 'getaddrinfo', resolve), patch.object(socket, 'socketpair', local_pair):
        suite.addTests(unittest.TestLoader().discover(str(ROOT / 'server/tests'), pattern='test_*.py'))
        if not args.server_only:
            suite.addTests(unittest.TestLoader().discover(str(ROOT / 'eval'), pattern='test_*.py'))
        result = unittest.TextTestRunner(verbosity=2).run(suite)
    print(f'Outbound network attempts: {len(blocked)}')
    print(f'Windows local wakeup-pipe retries: {len(recovered_pairs)}')
    return 0 if result.wasSuccessful() and not blocked else 1


if __name__ == '__main__':
    raise SystemExit(main())
