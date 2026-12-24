from tps.auth import LOCAL_USER_ID, get_current_user


def test_current_user_is_fixed_local_user() -> None:
    user = get_current_user()
    assert user.id == LOCAL_USER_ID
    assert get_current_user() == user
