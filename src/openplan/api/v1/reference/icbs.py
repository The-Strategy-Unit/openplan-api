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


def _get_icbs() -> dict[str, dict[str, str]]:
    return read_azure_json_file("api/icbs.json")


def get_icbs(version: Version | str | None = None) -> dict[str, str]:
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

    return {k: v["name"] for k, v in _get_icbs().items() if compare_version(v)}


def is_valid_icb(icb: str, version: Version | str | None = None) -> bool:
    return icb in get_icbs(version)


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


@bp.route("v1/reference/icbs", methods=["GET"])
@openapi(
    summary="List available ICBs",
    description="Returns the ICBs available for the requested API version.",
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
def route_icbs(req: func.HttpRequest) -> func.HttpResponse:
    version = version_query_validate(req)

    icbs = get_icbs(version)
    return func.HttpResponse(json.dumps(icbs), mimetype="application/json")
