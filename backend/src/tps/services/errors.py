from typing import Any

from tps.schemas.changesets import ChangePreview

STALE_MESSAGE = "This record changed. Reload it."


class ServiceError(Exception):
    status_code = 400

    def detail(self) -> Any:
        return str(self)


class NotFound(ServiceError):
    status_code = 404


class StaleRevision(ServiceError):
    """D-4: base revision no longer matches the stored one."""

    status_code = 409

    def __init__(self, current_revision: int | None) -> None:
        super().__init__(STALE_MESSAGE)
        self.current_revision = current_revision

    def detail(self) -> Any:
        return {"message": STALE_MESSAGE, "current_revision": self.current_revision}


class InvalidPayload(ServiceError):
    status_code = 422

    def __init__(self, errors: list[Any]) -> None:
        super().__init__("Invalid payload")
        self.errors = errors

    def detail(self) -> Any:
        return {"message": "Invalid payload", "errors": self.errors}


class Blocked(ServiceError):
    """The preview has blocking impacts; nothing was saved."""

    status_code = 422

    def __init__(self, preview: ChangePreview) -> None:
        super().__init__("Change is blocked")
        self.preview = preview

    def detail(self) -> Any:
        return {"message": "Change is blocked", "preview": self.preview.model_dump(mode="json")}
