import os
import ssl

import pytest

from palmpad.store import Store


def test_key_and_identity_are_permanent(tmp_path):
    store = Store(tmp_path / "new" / "folder")
    key, identity = store.pairing_key(), store.identity()
    again = Store(store.directory)
    assert (again.pairing_key(), again.identity()) == (key, identity)
    assert again.pairing_key(reset=True) != key


@pytest.mark.skipif(os.name == "nt", reason="Windows keeps the whole profile folder private")
def test_secrets_are_private(tmp_path):
    store = Store(tmp_path)
    store.pairing_key(), store.identity(), store.tls_context()
    assert all(file.stat().st_mode & 0o077 == 0 for file in [tmp_path, *tmp_path.iterdir()])


def test_local_certificate_is_kept_until_it_runs_out(tmp_path, monkeypatch):
    store = Store(tmp_path)
    assert isinstance(store.tls_context(), ssl.SSLContext)
    first = (tmp_path / "cert.pem").read_bytes()
    store.tls_context()
    assert (tmp_path / "cert.pem").read_bytes() == first
    monkeypatch.setattr("palmpad.store._still_valid", lambda _: False)
    store.tls_context()
    assert (tmp_path / "cert.pem").read_bytes() != first
