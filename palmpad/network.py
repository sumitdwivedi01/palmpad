"""Finds the addresses a phone can reach this laptop at."""

from __future__ import annotations

import ipaddress
import socket

import ifaddr

# Networks between this laptop and its own virtual machines, containers and VPNs.
VIRTUAL = (
    "docker", "br-", "veth", "virbr", "lxc", "lxd", "tun", "tap", "wg", "utun", "bridge",
    "vethernet", "virtualbox", "vmware", "hyper-v", "wsl", "tailscale", "zerotier",
)  # fmt: skip


def local_addresses() -> list[str]:
    """IPv4 addresses, the main network first."""
    addresses = []
    for adapter in ifaddr.get_adapters():
        names = f"{adapter.nice_name} {adapter.name}".lower()
        if any(name.startswith(VIRTUAL) for name in names.split()) or "virtual" in names:
            continue
        addresses += [ip.ip for ip in adapter.ips if ip.is_IPv4 and _reachable(ip.ip)]

    main = _main_address()
    if main in addresses:
        addresses.remove(main)
    return [main, *addresses] if main else addresses


def _reachable(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    return not (ip.is_loopback or ip.is_link_local)


def _main_address() -> str | None:
    # Connecting a UDP socket sends nothing; it only asks which address would be used.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))
        except OSError:
            return None
        address = probe.getsockname()[0]
    return address if _reachable(address) else None
