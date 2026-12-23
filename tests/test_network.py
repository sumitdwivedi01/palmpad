from types import SimpleNamespace as Fake

import pytest

from palmpad import network


def adapter(name, *addresses):
    return Fake(name=name, nice_name=name, ips=[Fake(ip=a, is_IPv4=True) for a in addresses])


@pytest.mark.parametrize(
    ("adapters", "main", "expected"),
    [
        ([adapter("eth0", "10.0.0.2"), adapter("wlan0", "192.168.1.5")], "192.168.1.5",
         ["192.168.1.5", "10.0.0.2"]),
        ([adapter("lo", "127.0.0.1"), adapter("docker0", "172.17.0.1"), adapter("wlp2s0", "10.1.1.1")],
         None, ["10.1.1.1"]),
        ([adapter("vEthernet (WSL)", "172.20.0.1"), adapter("Wi-Fi", "10.1.1.1"),
          adapter("VirtualBox Host-Only Ethernet Adapter", "192.168.56.1"),
          adapter("Ethernet", "169.254.3.4")], "10.1.1.1", ["10.1.1.1"]),
        ([adapter("wg0", "10.9.0.2")], "10.9.0.2", ["10.9.0.2"]),
        ([], None, []),
    ],
)  # fmt: skip
def test_addresses_a_phone_can_reach(monkeypatch, adapters, main, expected):
    monkeypatch.setattr(network.ifaddr, "get_adapters", lambda: adapters)
    monkeypatch.setattr(network, "_main_address", lambda: main)
    assert network.local_addresses() == expected


def test_real_network_does_not_crash():
    assert "127.0.0.1" not in network.local_addresses()
