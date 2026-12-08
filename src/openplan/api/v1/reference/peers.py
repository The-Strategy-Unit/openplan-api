import json
import logging

import azure.functions as func
from azure_functions_openapi import openapi
from packaging.version import Version

from openplan.api.v1.data import read_azure_json_file
from openplan.api.v1.handle_route_errors import handle_route_errors
from openplan.api.v1.models.version import VersionQuery
from openplan.api.v1.reference.local_authorities import (
    LocalAuthorityPath,
    local_authority_path_validate,
)
from openplan.api.v1.reference.providers import ProviderPath, provider_path_validate

bp = func.Blueprint()
logger = logging.getLogger(__name__)


def _get_peers(
    geography_type: str, geography_code: str, version: Version | str | None = None
) -> list[str]:
    peers: dict[str, dict[str, dict[str, list[str]]]] = read_azure_json_file(
        "api/peers.json"
    )

    if version is None or version == "dev":
        compare_version = lambda _: True
    else:
        if isinstance(version, str):
            version = Version(version)
        compare_version = lambda v: Version(v) <= version

    matching_peers = [
        (Version(k2), v2)
        for k2, v2 in peers[geography_type][geography_code].items()
        if compare_version(k2)
    ]
    if not matching_peers:
        return []
    return max(matching_peers, key=lambda x: x[0])[1]


@bp.route("v1/reference/peers/provider/{provider}", methods=["GET"])
@openapi(
    summary="List peer organisations for a provider",
    description="Returns the peer organisations available for the requested provider and version.",
    tags=["Reference"],
    path=ProviderPath,
    querystring=VersionQuery,
    responses={
        200: {
            "description": "Successful response",
            "content": {"application/json": {"schema": {"type": "string"}}},
        },
        400: {"description": "Invalid request parameters"},
    },
)
@handle_route_errors
def route_peers_provider(req: func.HttpRequest) -> func.HttpResponse:
    provider, version = provider_path_validate(req)

    peers = _get_peers("provider", provider, version)
    return func.HttpResponse(json.dumps(peers), mimetype="application/json")


@bp.route("v1/reference/peers/local_authority/{local_authority}", methods=["GET"])
@openapi(
    summary="List peer organisations for a local authority",
    description="Returns the peer organisations available for the requested local authority and version.",
    tags=["Reference"],
    path=LocalAuthorityPath,
    querystring=VersionQuery,
    responses={
        200: {
              "description": "Successful response",
              "content": {
                  "application/json": {
                      "schema": {
                          "type": "array",
                          "items": {"type": "string"},
                      }
                  }
              },
          },
        400: {"description": "Invalid request parameters"},
    },
)
@handle_route_errors
def route_peers_local_authority(req: func.HttpRequest) -> func.HttpResponse:
    local_authority, version = local_authority_path_validate(req)

    peers = _get_peers("local_authority", local_authority, version)
    return func.HttpResponse(json.dumps(peers), mimetype="application/json")
