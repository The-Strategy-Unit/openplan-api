import json
import logging
from typing import Annotated

import azure.functions as func
from azure_functions_openapi import openapi
from packaging.version import Version
from pydantic import AfterValidator, BaseModel, Field, TypeAdapter, ValidationInfo

from openplan.api.v1.data import read_azure_json_file
from openplan.api.v1.handle_route_errors import handle_route_errors
from openplan.api.v1.models.version import VersionQuery, version_query_validate

bp = func.Blueprint()
logger = logging.getLogger(__name__)


def _get_local_authorities() -> dict[str, dict[str, str]]:
    return read_azure_json_file("api/local_authorities.json")


def get_local_authorities(version: Version | str | None = None) -> dict[str, str]:
    if version is None or version == "dev":

        def compare_version(v):
            v2 = v.get("valid_to")
            return v2 is None
    else:
        if isinstance(version, str):
            version = Version(version)

        def compare_version(v):
            v1 = v["valid_from"]
            v2 = v.get("valid_to")
            return Version(v1) <= version and (v2 is None or version < Version(v2))

    return {
        k: v["name"] for k, v in _get_local_authorities().items() if compare_version(v)
    }


def is_valid_local_authority(la: str, version: Version | str | None = None) -> bool:
    return la in get_local_authorities(version)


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


@bp.route("v1/reference/local_authorities", methods=["GET"])
@openapi(
    summary="List available local authorities",
    description="Returns the local authorities available for the requested API version.",
    tags=["Reference"],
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
def route_local_authorities(req: func.HttpRequest) -> func.HttpResponse:
    version = version_query_validate(req)

    local_authorities = get_local_authorities(version)
    return func.HttpResponse(json.dumps(local_authorities), mimetype="application/json")
