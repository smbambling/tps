from tps.maintenance.environments_to_one import first_environment


def test_first_value_is_kept_and_the_rest_reported():
    assert first_environment(["  prod ", "staging"]) == ("prod", ["staging"])
    assert first_environment([]) == (None, [])
    assert first_environment(None) == (None, [])
    assert first_environment(["", " "]) == (None, [])
