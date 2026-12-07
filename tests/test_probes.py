import pytest

from cicero.probes import PROBES_BY_MODE, advance_probe_pool, coerce_probe


@pytest.mark.parametrize("mode", ["argument", "technical"])
def test_rotation_and_invalid_probe(mode):
    used = []
    available = list(PROBES_BY_MODE[mode])
    assert coerce_probe(available, "not-a-probe") == available[0]
    used, available = advance_probe_pool(mode, used, available, "not-a-probe")
    for _ in range(7):
        previous = used[-1]
        chosen = available[0]
        assert chosen != previous
        used, available = advance_probe_pool(mode, used, available, chosen)
    assert len(set(used[:5])) == 5
    assert all(a != b for a, b in zip(used, used[1:]))
    assert len(used) == 8
