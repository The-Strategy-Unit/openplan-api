import json
import logging
from typing import Any

import azure.functions as func
import polars as pl
from azure_functions_openapi import openapi
from pydantic import BaseModel, ConfigDict, TypeAdapter

from openplan.api.v1.data import read_azure_parquet_file
from openplan.api.v1.handle_route_errors import handle_route_errors
from openplan.api.v1.models.version import VersionQuery
from openplan.api.v1.reference.geographies import GeographyType
from openplan.api.v1.tpmas import (
    TPMAGeographyFYearPath,
    tpma_geography_fyear_path_validate,
)

bp = func.Blueprint()
logger = logging.getLogger(__name__)


class AgeSex(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sex: int
    age_group: str
    n: float


AgeSexResponse = TypeAdapter(list[AgeSex]).json_schema()


def get_tpma_age_sex_for_geography_and_year(
    version: str,
    geography_type: GeographyType,
    geography_code: str,
    fyear: int,
    tpma: str,
) -> list[dict[str, Any]]:
    geography_column = geography_type.filepath
    filename = f"{version}/{geography_column}/age_sex.parquet"

    return (
        read_azure_parquet_file(filename)
        .filter(pl.col(geography_column) == geography_code)
        .filter(pl.col("tpma_code") == tpma)
        .filter(pl.col("fyear") == fyear)
        .select("sex", "age_group", "n")
        .collect()
        .to_dicts()
    )


@bp.route(
    route="v1/tpmas/age_sex/{geography_type}/{geography_code}/{fyear}/{tpma}",
    methods=["GET"],
)
@openapi(
    summary="Get TPMA age and sex for a geography and year",
    description="Returns age and sex counts for the specified geography, financial year, and TPMA.",
    tags=["TPMAs"],
    path=TPMAGeographyFYearPath,
    querystring=VersionQuery,
    responses={
        200: {
            "description": "Successful response",
            "content": {
                "application/json": {
                    "schema": AgeSexResponse,
                }
            },
        },
        400: {"description": "Invalid request parameters"},
    },
)
@handle_route_errors
def route_tpma_age_sex_for_geography_and_fyear(
    req: func.HttpRequest,
) -> func.HttpResponse:
    path, version = tpma_geography_fyear_path_validate(req)

    logger.info(
        "Request for age and sex by geography: version=%s, geography_type=%s, "
        "geography_code=%s, fyear=%s, tpma=%s",
        version,
        path.geography_type,
        path.geography_code,
        path.fyear,
        path.tpma,
    )

    age_sex = get_tpma_age_sex_for_geography_and_year(
        version,
        path.geography_type,
        path.geography_code,
        int(path.fyear),
        path.tpma,
    )
    return func.HttpResponse(json.dumps(age_sex), mimetype="application/json")
