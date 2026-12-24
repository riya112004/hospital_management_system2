"""Run the frontend-facing discharge summary HTTP API on localhost."""

import sys
from http.server import ThreadingHTTPServer

from discharge_summary.config import API_ENDPOINT_PATH, get_api_host, get_api_port
from discharge_summary.http_api import DischargeSummaryHandler


def main():
    try:
        host = get_api_host()
        port = get_api_port()
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    server = ThreadingHTTPServer((host, port), DischargeSummaryHandler)
    print(
        f"Discharge summary API listening at http://{host}:{port}{API_ENDPOINT_PATH}",
        file=sys.stderr,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
