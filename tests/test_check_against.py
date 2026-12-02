from ahr.cli import _differences


def test_last_bit_float_noise_is_not_a_difference():
    assert _differences({"m": [0.22, 6, "rules"]}, {"m": [0.22 + 1e-15, 6, "rules"]}) == []


def test_real_changes_are_reported_with_their_path():
    assert _differences({"m": {"lift": 6.55}}, {"m": {"lift": 6.56}}) == ["/m/lift: 6.55 != 6.56"]
    assert _differences({"m": [1, 2]}, {"m": [1]}) == ["/m: length 2 != 1"]
    assert _differences({"a": 1}, {"a": 1, "b": 2}) == ["/b: missing"]
    assert _differences({"a": 0.5}, {"a": None}) == ["/a: 0.5 != None"]
