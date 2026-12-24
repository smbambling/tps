"""Single source of request identity.

v1 has no logins: every request is the fixed local user. Real authentication
replaces the body of `get_current_user` later; callers must not change.
"""

from pydantic import BaseModel, ConfigDict

LOCAL_USER_ID = "local-user"


class CurrentUser(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    display_name: str


_LOCAL_USER = CurrentUser(id=LOCAL_USER_ID, display_name="Local user")


def get_current_user() -> CurrentUser:
    return _LOCAL_USER
