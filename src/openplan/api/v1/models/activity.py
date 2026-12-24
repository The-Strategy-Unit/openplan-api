from enum import StrEnum

from pydantic import BaseModel, ValidationInfo, field_validator


class ActivityType(StrEnum):
    INPATIENTS = "ip"
    OUTPATIENTS = "op"
    ACCIDENT_AND_EMERGENCY = "aae"


class InpatientsActivityGroup(StrEnum):
    ELECTIVE = "elective"
    NON_ELECTIVE = "non-elective"
    MATERNITY = "maternity"


class OutpatientsActivityGroup(StrEnum):
    FIRST = "first"
    FOLLOWUP = "followup"
    PROCEDURE = "procedure"


class AccidentAndEmergencyGroup(StrEnum):
    AMBULANCE = "ambulance"
    WALK_IN = "walk-in"


type ActivityGroup = (
    InpatientsActivityGroup | OutpatientsActivityGroup | AccidentAndEmergencyGroup
)


class Activity(BaseModel):
    activity_type: ActivityType
    group: ActivityGroup

    @field_validator("group")
    @classmethod
    def validate_group(
        cls,
        value: ActivityGroup,
        info: ValidationInfo,
    ) -> ActivityGroup:
        activity_type = info.data.get("activity_type")
        group_types = {
            ActivityType.INPATIENTS: InpatientsActivityGroup,
            ActivityType.OUTPATIENTS: OutpatientsActivityGroup,
            ActivityType.ACCIDENT_AND_EMERGENCY: AccidentAndEmergencyGroup,
        }
        if activity_type is not None and not isinstance(
            value, group_types[activity_type]
        ):
            raise ValueError(f"Group is not valid for activity type {activity_type}")
        return value
