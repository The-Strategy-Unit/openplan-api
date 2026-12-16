import json
import logging
from enum import StrEnum
from typing import Annotated

import azure.functions as func
from azure_functions_openapi import openapi
from packaging.version import Version
from pydantic import (
    AfterValidator,
    BaseModel,
    Field,
    TypeAdapter,
    ValidationInfo,
    model_validator,
)

from openplan.api.v1.data import read_azure_json_file
from openplan.api.v1.handle_route_errors import handle_route_errors
from openplan.api.v1.models.version import VersionQuery, version_query_validate

bp = func.Blueprint()
logger = logging.getLogger(__name__)


def get_geographies(
    geography_type: GeographyType,
    version: Version | str | None = None,
) -> dict[str, str]:
    filename = {
        GeographyType.PROVIDER: "providers",
        GeographyType.LOCAL_AUTHORITY: "local_authorities",
        GeographyType.ICB: "icbs",
    }[geography_type]
    geographies = read_azure_json_file(f"api/{filename}.json")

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
    PROVIDER = ("provider", "provider")
    LOCAL_AUTHORITY = ("local_authority", "lad23cd")
    ICB = ("icb", "icb")

    _filepath: str

    def __new__(cls, value: str, filepath: str):
        obj = str.__new__(cls, value)
        obj._value_ = value
        obj._filepath = filepath
        return obj

    @property
    def filepath(self) -> str:
        return self._filepath


# Provider codes and paths -------------------------------------------------------------------------
def is_valid_provider(provider: str, version: Version | str | None = None) -> bool:
    return provider in get_geographies(GeographyType.PROVIDER, version)


def validate_provider(value: str, info: ValidationInfo) -> str:
    version = info.context
    if not is_valid_provider(value, version):
        raise ValueError("Not recognised as a valid provider code")
    return value


ProviderCode = Annotated[
    str,
    Field(
        min_length=3,
        max_length=5,
        pattern=r"^[A-Z0-9]{3}|([A-Z][0-9]){2}[A-Z]$",
        description="Provider ODS code.",
    ),
    AfterValidator(validate_provider),
]


class ProviderPath(BaseModel):
    provider: ProviderCode


def provider_path_validate(req: func.HttpRequest) -> tuple[ProviderCode, str]:
    version = version_query_validate(req)
    provider = ProviderPath.model_validate(
        {"provider": req.route_params.get("provider")},
        context=version,
    ).provider
    return provider, version


# ICB codes and paths ------------------------------------------------------------------------------
def is_valid_icb(icb: str, version: Version | str | None = None) -> bool:
    return icb in get_geographies(GeographyType.ICB, version)


def validate_icb(value: str, info: ValidationInfo) -> str:
    version = info.context
    if not is_valid_icb(value, version):
        raise ValueError("Not recognised as a valid ICB code")
    return value


IcbCode = Annotated[
    str,
    Field(
        min_length=3,
        max_length=5,
        pattern=r"^[A-Z0-9]{3}|([A-Z][0-9]){2}[A-Z]$",
        description="ICB code.",
    ),
    AfterValidator(validate_icb),
]


class IcbPath(BaseModel):
    icb: IcbCode


def icb_path_validate(
    req: func.HttpRequest,
) -> tuple[IcbCode, str]:
    version = version_query_validate(req)
    icb = IcbPath.model_validate(
        {"icb": req.route_params.get("icb")},
        context=version,
    ).icb
    return icb, version


# Local authority codes and paths ------------------------------------------------------------------
def is_valid_local_authority(la: str, version: Version | str | None = None) -> bool:
    return la in get_geographies(GeographyType.LOCAL_AUTHORITY, version)


def validate_local_authority(value: str, info: ValidationInfo) -> str:
    version = info.context
    if not is_valid_local_authority(value, version):
        raise ValueError("Not recognised as a valid local authority code")
    return value


LocalAuthorityCode = Annotated[
    str,
    Field(
        min_length=9,
        max_length=9,
        pattern=r"^E0[6-9]\d{6}$",
        description="Local authority code.",
    ),
    AfterValidator(validate_local_authority),
]


class LocalAuthorityPath(BaseModel):
    local_authority: LocalAuthorityCode


def local_authority_path_validate(
    req: func.HttpRequest,
) -> tuple[LocalAuthorityCode, str]:
    version = version_query_validate(req)
    local_authority = LocalAuthorityPath.model_validate(
        {"local_authority": req.route_params.get("local_authority")},
        context=version,
    ).local_authority
    return local_authority, version


# Geography type and geography paths ---------------------------------------------------------------
class GeographyTypePath(BaseModel):
    geography_type: GeographyType


class GeographyPath(GeographyTypePath):
    geography_type: GeographyType
    geography_code: str

    @model_validator(mode="after")
    def validate_geography_code(self, info: ValidationInfo):
        code_type = {
            GeographyType.PROVIDER: ProviderCode,
            GeographyType.LOCAL_AUTHORITY: LocalAuthorityCode,
            GeographyType.ICB: IcbCode,
        }[self.geography_type]

        self.geography_code = TypeAdapter(code_type).validate_python(
            self.geography_code,
            context=info.context,
        )

        return self


def geography_type_path_validate(req: func.HttpRequest) -> tuple[GeographyType, str]:
    version = version_query_validate(req)
    path = GeographyTypePath.model_validate(
        {
            "geography_type": req.route_params.get("geography_type"),
        }
    )

    return path.geography_type, version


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


@bp.route("v1/reference/geographies/{geography_type}", methods=["GET"])
@openapi(
    summary="List available geographies",
    description="Returns the geographies available for the requested API version.",
    tags=["Reference"],
    path=GeographyTypePath,
    querystring=VersionQuery,
    responses={
        200: {
            "description": "Successful response",
            "content": {
                "application/json": {
                    "schema": TypeAdapter(dict[str, str]).json_schema(),
                }
            },
        },
        400: {"description": "Invalid request parameters"},
    },
)
@handle_route_errors
def route_geographies(req: func.HttpRequest) -> func.HttpResponse:
    geography_type, version = geography_type_path_validate(req)

    geographies = get_geographies(geography_type, version)
    return func.HttpResponse(json.dumps(geographies), mimetype="application/json")
