import pytest
from pydantic import ValidationError

from tps.schemas import changesets, evidence, inventory, snapshot  # noqa: F401
from tps.schemas.common import LABELS, StrictModel
from tps.schemas.inventory import OperationalAssessment, SoftwareInstallation


def test_assessments_default_to_not_assessed():
    a = OperationalAssessment()
    assert {v.value for k, v in a if k not in {"notes", "assessed_at"}} == {
        "not_assessed"
    }
    assert not hasattr(a, "change_difficulty")


def test_local_notes_dropped():
    with pytest.raises(ValidationError):
        SoftwareInstallation(installation_id="i", product_id="p", local_notes="x")


def test_every_assessment_value_has_a_label():
    for field in OperationalAssessment.model_fields.values():
        enum = field.annotation
        if isinstance(enum, type) and issubclass(enum, str) and enum is not str:
            assert set(LABELS[enum]) == {m.value for m in enum}


def test_strict_models_forbid_extra():
    assert StrictModel.model_config["extra"] == "forbid"


def test_labels_cover_every_member_without_collisions():
    for enum, labels in LABELS.items():
        assert set(labels) == {m.value for m in enum}
    from tps.schemas.common import ObservabilityCoverage, label

    assert label(ObservabilityCoverage.BASIC) == "Basic (up/down)"
