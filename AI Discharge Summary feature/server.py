"""Run the frontend-facing discharge summary HTTP API on localhost."""

import os
import sys
from http.server import ThreadingHTTPServer

from discharge_summary.http_api import DischargeSummaryHandler, ENDPOINT_PATH


def main():
    host = os.environ.get("DISCHARGE_SUMMARY_HOST", "127.0.0.1")
    try:
        port = int(os.environ.get("DISCHARGE_SUMMARY_PORT", "8000"))
        if not 0 < port < 65536:
            raise ValueError
    except ValueError:
        print("DISCHARGE_SUMMARY_PORT must be an integer from 1 through 65535.", file=sys.stderr)
        return 2

    server = ThreadingHTTPServer((host, port), DischargeSummaryHandler)
    print(
        f"Discharge summary API listening at http://{host}:{port}{ENDPOINT_PATH}",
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
