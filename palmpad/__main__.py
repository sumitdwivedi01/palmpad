from __future__ import annotations

import argparse
import logging
import sys

import segno
from aiohttp import web

from . import config
from .server import PalmPadServer
from .uinput import UinputSink, UinputUnavailable, check_access


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="palmpad", description="Use your phone as this laptop's touchpad."
    )
    parser.add_argument("--port", type=int, default=47800)
    parser.add_argument("--ip", help="address to put in the QR code (default: detected)")
    parser.add_argument(
        "--http",
        action="store_true",
        help="no encryption: skips the browser warning, but anyone on the same Wi-Fi "
        "could read the pairing key. Only for your own hotspot.",
    )
    parser.add_argument(
        "--new-key", action="store_true", help="forget every phone paired so far"
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)

    if sys.platform != "linux":
        print("PalmPad only supports Linux so far.", file=sys.stderr)
        return 1
    try:
        check_access()
    except UinputUnavailable as error:
        print(error, file=sys.stderr)
        return 1

    addresses = [args.ip] if args.ip else config.local_addresses()
    if not addresses:
        print("No network found. Connect the laptop to your phone's hotspot first.", file=sys.stderr)
        return 1

    key = config.load_key(reset=args.new_key)
    scheme = "http" if args.http else "https"
    # The part after # stays in the phone's browser and is never sent in a request.
    urls = [f"{scheme}://{address}:{args.port}/#{key}" for address in addresses]

    print("\nScan this with your phone's camera (same Wi-Fi or hotspot):\n")
    segno.make(urls[0], error="l").terminal(compact=True, border=2)
    print(f"\n  {urls[0]}")
    for url in urls[1:]:
        print(f"  or {url}")
    if not args.http:
        print("\nThe first time, the browser warns that the connection is not private, because")
        print("this laptop made its own certificate. Choose Advanced, then Proceed.")
    print("\nKeep the link to yourself: it gives control of this laptop. Ctrl+C stops PalmPad.\n")

    web.run_app(
        PalmPadServer(key, UinputSink).app(),
        host="0.0.0.0",
        port=args.port,
        ssl_context=None if args.http else config.tls_context(),
        print=None,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
