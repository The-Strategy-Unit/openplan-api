from enum import StrEnum

import azure.functions as func
from packaging.version import Version
from pydantic import BaseModel, TypeAdapter, ValidationInfo, model_validator

from openplan.api.v1.models.version import version_query_validate
from openplan.api.v1.reference.icbs import IcbCode
from openplan.api.v1.reference.local_authorities import LocalAuthorityCode
from openplan.api.v1.reference.providers import ProviderCode


def get_geographies(
    geographies: dict[str, dict[str, str | None]],
    version: Version | str | None = None,
) -> dict[str, str]:

    if version is None or version == "dev":

        def compare_version(v):
            return v.get("valid_to") is None

    else:
        if isinstance(version, str):
            version = Version(version)

        def compare_version(v):
            v1 = Version(v["valid_from"])
            v2 = v.get("valid_to")

            return v1 <= version and (v2 is None or version < Version(v2))

    return {
        code: geography["name"] or ""
        for code, geography in geographies.items()
        if compare_version(geography)
    }


class GeographyType(StrEnum):
    PROVIDER = "provider"
    LOCAL_AUTHORITY = "local_authority"
    ICB = "icb"


GEOGRAPHY_CODE_TYPES = {
    GeographyType.PROVIDER: ProviderCode,
    GeographyType.LOCAL_AUTHORITY: LocalAuthorityCode,
    GeographyType.ICB: IcbCode,
}


class GeographyPath(BaseModel):
    geography_type: GeographyType
    geography_code: str

    @model_validator(mode="after")
    def validate_geography_code(self, info: ValidationInfo):
        code_type = GEOGRAPHY_CODE_TYPES[self.geography_type]

        self.geography_code = TypeAdapter(code_type).validate_python(
            self.geography_code,
            context=info.context,
        )

        return self


def geography_path_validate(
    req: func.HttpRequest,
) -> tuple[GeographyType, str, str]:

    version = version_query_validate(req)

    path = GeographyPath.model_validate(
        {
            "geography_type": req.route_params.get("geography_type"),
            "geography_code": req.route_params.get("geography_code"),
        },
        context=version,
    )

    return (
        path.geography_type,
        path.geography_code,
        version,
    )
