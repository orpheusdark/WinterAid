"""Loopback fixture for the browser's QR verification scenario."""
import argparse
from http.server import ThreadingHTTPServer
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import local
from service import Service


class VerifiedFixtureService(Service):
    def _apply(self, rows, member, actor, action, body):
        updates, result = super()._apply(rows, member, actor, action, body)
        if action == 'approve':
            for key, task in updates.items():
                if key.startswith('TASK#'):
                    task['verificationRequired'] = True
        return updates, result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8000)
    args = parser.parse_args()
    local.Service = VerifiedFixtureService
    ThreadingHTTPServer(('127.0.0.1', args.port), local.Handler).serve_forever()
