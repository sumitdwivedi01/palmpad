"""The link that pairs a phone, and how the terminal shows it.

The part after # stays in the phone's browser and is never sent in a request.
web/link.js reads it.
"""

from __future__ import annotations

from urllib.parse import urlencode

import segno

from .network import local_name

WEBSITE = "https://palmpad.vercel.app/app/"


def website_link(key: str, fingerprint: str, addresses: list[str], port: int) -> str:
    fields = {
        "k": key,
        "f": fingerprint,
        "a": ",".join(addresses),
        "p": port,
        "n": local_name(),
    }
    return f"{WEBSITE}#{urlencode(fields, safe=',')}"


def local_links(key: str, addresses: list[str], port: int, encrypted: bool) -> list[str]:
    scheme = "https" if encrypted else "http"
    return [f"{scheme}://{address}:{port}/#{key}" for address in addresses]


def show(links: list[str], notes: list[str]) -> None:
    print("\nScan this with your phone's camera (same Wi-Fi or hotspot):\n")
    segno.make(links[0], error="l").terminal(compact=True, border=2)
    print(f"\n  {links[0]}")
    for link in links[1:]:
        print(f"  or {link}")
    for note in notes:
        print(f"\n{note}")
    print("\nKeep the link to yourself: it gives control of this laptop. Ctrl+C stops PalmPad.\n")
