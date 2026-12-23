import pytest

from .fakes import FakePlatform


@pytest.fixture
def platform():
    return FakePlatform()
