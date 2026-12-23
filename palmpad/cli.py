"""The palmpad command."""

from __future__ import annotations

import argparse
import asyncio
import logging
import signal
import sys
from collections.abc import Awaitable, Callable

from aiohttp import web

from . import __version__, pairing, platforms
from .connections.direct import DirectEndpoint, fingerprint, load_certificate
from .connections.local import page_app
from .laptop import Laptop
from .network import local_addresses
from .platforms import NotReady, Platform
from .store import Store

Close = Callable[[], Awaitable[None]]


def main() -> int:
    args = _parser().parse_args()
    args.local |= args.http
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
    for noisy in ("aiohttp.access", "aiortc", "aioice"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    addresses = [args.ip] if args.ip else local_addresses()
    try:
        platform = platforms.current()
        platform.prepare()
        if not addresses:
            raise NotReady("No network found. Connect the laptop to your phone's hotspot first.")
        asyncio.run(_run(args, platform, addresses))
    except NotReady as error:
        print(error, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        pass
    return 0


def _parser() -> argparse.ArgumentParser:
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
    parser.add_argument("--version", action="version", version=f"PalmPad {__version__}")
    return parser


async def _run(args: argparse.Namespace, platform: Platform, addresses: list[str]) -> None:
    store = Store()
    key = store.pairing_key(reset=args.new_key)
    laptop = Laptop(key, platform)
    start = _serve_page if args.local else _serve_direct
    try:
        links, notes, close = await start(args, laptop, store, key, addresses)
    except OSError as error:
        reason = error.strerror or error
        raise NotReady(f"Could not use port {args.port}: {reason}. Is PalmPad already running?")

    try:
        stop = _stop_requested()
        pairing.show(links, [*notes, *([platform.hint] if platform.hint else [])])
        await stop.wait()
    finally:
        await laptop.stop()
        await close()


async def _serve_direct(
    args: argparse.Namespace, laptop: Laptop, store: Store, key: str, addresses: list[str]
) -> tuple[list[str], list[str], Close]:
    """Phones open the page from the website and connect to this port directly."""
    pem = store.identity()
    _, endpoint = await asyncio.get_running_loop().create_datagram_endpoint(
        lambda: DirectEndpoint(key, load_certificate(pem), laptop.serve),
        local_addr=("0.0.0.0", args.port),
    )
    link = pairing.website_link(key, fingerprint(pem), addresses, args.port)
    note = "Does it not connect? Stop PalmPad and start it with --local."
    return [link], [note], endpoint.stop


async def _serve_page(
    args: argparse.Namespace, laptop: Laptop, store: Store, key: str, addresses: list[str]
) -> tuple[list[str], list[str], Close]:
    """Phones get the page from this laptop too."""
    runner = web.AppRunner(page_app(laptop.serve))
    await runner.setup()
    tls = None if args.http else store.tls_context()
    await web.TCPSite(runner, "0.0.0.0", args.port, ssl_context=tls).start()
    links = pairing.local_links(key, addresses, args.port, encrypted=not args.http)
    note = (
        "The first time, the browser warns that the connection is not private, because\n"
        "this laptop made its own certificate. Choose Advanced, then Proceed."
    )
    return links, [] if args.http else [note], runner.cleanup


def _stop_requested() -> asyncio.Event:
    """Set when the user presses Ctrl+C or the system asks PalmPad to stop."""
    loop, stop = asyncio.get_running_loop(), asyncio.Event()
    for name in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(name, stop.set)
        except NotImplementedError:
            # Only on Windows, whose event loop wakes up for signals by itself. Others
            # would sometimes sleep through one that comes just before they wait.
            signal.signal(name, lambda *_: loop.call_soon_threadsafe(stop.set))
    return stop
