import sys
import pytest


@pytest.fixture(autouse=True)
def forget_sign_in_addresses():
    """The per-address sign-in limit lives in memory; every test client shares one address."""
    if 'accounts' in sys.modules:
        sys.modules['accounts']._by_address.clear()
