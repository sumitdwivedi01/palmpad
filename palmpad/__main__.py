from __future__ import annotations

import argparse
import asyncio
import logging
import signal
import socket
import sys
from urllib.parse import urlencode

import segno
from aiohttp import web

from . import config
from .direct import DirectEndpoint, fingerprint, load_certificate
from .server import Laptop, page_app
from .uinput import KeyboardDevice, TouchpadDevice, UinputUnavailable, check_access

WEBSITE = "https://palmpad.vercel.app/app/"


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="palmpad", description="Use your phone as this laptop's touchpad and keyboard."
    )
    parser.add_argument("--port", type=int, default=47800)
    parser.add_argument("--ip", help="address to put in the QR code (default: detected)")
    parser.add_argument("--new-key", action="store_true", help="forget every phone paired so far")
    parser.add_argument(
        "--local",
        action="store_true",
        help="open the page from this laptop instead of from the PalmPad website: "
        "works without internet, but the browser shows a warning the first time",
    )
    parser.add_argument(
        "--http",
        action="store_true",
        help="like --local without encryption: no browser warning, but anyone on the same "
        "Wi-Fi could read the pairing key. Only for your own hotspot.",
    )
    args = parser.parse_args()
    args.local |= args.http
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
    for noisy in ("aiohttp.access", "aiortc", "aioice"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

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
    try:
        asyncio.run(_run(args, addresses, key))
    except OSError as error:
        print(f"Could not use port {args.port}: {error.strerror}. Is PalmPad already running?", file=sys.stderr)
        return 1
    return 0


async def _run(args: argparse.Namespace, addresses: list[str], key: str) -> None:
    laptop = Laptop(key, TouchpadDevice, KeyboardDevice)
    loop = asyncio.get_running_loop()
    stop = asyncio.Event()
    for name in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(name, stop.set)

    if not args.local:
        pem = config.identity()
        _, endpoint = await loop.create_datagram_endpoint(
            lambda: DirectEndpoint(key, load_certificate(pem), laptop.serve),
            local_addr=("0.0.0.0", args.port),
        )
        close = endpoint.stop
        pairing = {
            "k": key,
            "f": fingerprint(pem),
            "a": ",".join(addresses),
            "p": args.port,
            "n": socket.gethostname(),
        }
        urls = [f"{WEBSITE}#{urlencode(pairing, safe=',')}"]
    else:
        runner = web.AppRunner(page_app(laptop))
        await runner.setup()
        tls = None if args.http else config.tls_context()
        await web.TCPSite(runner, "0.0.0.0", args.port, ssl_context=tls).start()
        close = runner.cleanup
        scheme = "http" if args.http else "https"
        urls = [f"{scheme}://{address}:{args.port}/#{key}" for address in addresses]

    _show(urls, args.local, args.http)
    try:
        await stop.wait()
    finally:
        await laptop.stop()
        await close()


def _show(urls: list[str], local: bool, http: bool) -> None:
    # The part after # stays in the phone's browser and is never sent in a request.
    print("\nScan this with your phone's camera (same Wi-Fi or hotspot):\n")
    segno.make(urls[0], error="l").terminal(compact=True, border=2)
    print(f"\n  {urls[0]}")
    for url in urls[1:]:
        print(f"  or {url}")
    if not local:
        print("\nDoes it not connect? Stop PalmPad and start it with --local.")
    elif not http:
        print("\nThe first time, the browser warns that the connection is not private, because")
        print("this laptop made its own certificate. Choose Advanced, then Proceed.")
    print("\nKeep the link to yourself: it gives control of this laptop. Ctrl+C stops PalmPad.\n")


if __name__ == "__main__":
    sys.exit(main())
