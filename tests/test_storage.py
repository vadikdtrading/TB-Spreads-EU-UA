import pandas as pd
from storage import write_cache, read_cache


def test_cache_roundtrip(tmp_path, monkeypatch):
    import storage
    monkeypatch.setattr(storage.settings, "cache_dir", tmp_path)
    df = pd.DataFrame({"a": [1, 2], "b": ["x", "y"]})
    write_cache("unit_test", df)
    got = read_cache("unit_test", ttl_hours=24)
    assert got is not None
    assert got.shape == (2, 2)
    assert got["a"].tolist() == [1, 2]
