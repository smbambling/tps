import pytest

from evidence_recorded import recorded, run_with


@pytest.fixture
def fetch():
    """fetch(lambda http: provider(http, ...), routes=None) → provider result."""

    def _fetch(fn, routes=None, calls=None):
        return run_with(recorded(routes, calls=calls), fn)

    return _fetch
