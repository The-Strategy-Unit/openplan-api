import pytest
from pydantic import ValidationError

from openplan.api.v1.models.activity import (
    AccidentAndEmergencyGroup,
    Activity,
    ActivityType,
    InpatientsActivityGroup,
    OutpatientsActivityGroup,
)


@pytest.mark.parametrize(
    "activity_type, group",
    [(ActivityType.INPATIENTS, group) for group in InpatientsActivityGroup]
    + [(ActivityType.OUTPATIENTS, group) for group in OutpatientsActivityGroup]
    + [
        (ActivityType.ACCIDENT_AND_EMERGENCY, group)
        for group in AccidentAndEmergencyGroup
    ],
)
def test_activity_accepts_matching_group(activity_type, group):
    # arrange
    data = {"activity_type": activity_type.value, "group": group.value}

    # act
    activity = Activity.model_validate(data)

    # assert
    assert activity.activity_type is activity_type
    assert activity.group is group


@pytest.mark.parametrize(
    "activity_type, group",
    [
        (ActivityType.INPATIENTS, OutpatientsActivityGroup.FIRST),
        (ActivityType.INPATIENTS, AccidentAndEmergencyGroup.AMBULANCE),
        (ActivityType.OUTPATIENTS, InpatientsActivityGroup.ELECTIVE),
        (ActivityType.OUTPATIENTS, AccidentAndEmergencyGroup.AMBULANCE),
        (ActivityType.ACCIDENT_AND_EMERGENCY, InpatientsActivityGroup.ELECTIVE),
        (ActivityType.ACCIDENT_AND_EMERGENCY, OutpatientsActivityGroup.FIRST),
    ],
)
def test_activity_rejects_mismatched_groups(activity_type, group):
    # arrange
    data = {"activity_type": activity_type.value, "group": group.value}

    # act and assert
    with pytest.raises(ValidationError) as exc:
        Activity.model_validate(data)
    assert exc.value.errors()[0]["loc"] == ("group",)


@pytest.mark.parametrize(
    "data",
    [
        {"activity_type": "unknown", "group": "elective"},
        {"activity_type": "ip", "group": "unknown"},
        {"activity_type": "ip"},
        {"group": "elective"},
    ],
)
def test_activity_rejects_invalid_or_missing_fields(data):
    # act and assert
    with pytest.raises(ValidationError):
        Activity.model_validate(data)
