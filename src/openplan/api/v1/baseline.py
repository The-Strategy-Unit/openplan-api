import json
import logging

import azure.functions as func
import polars as pl
from azure_functions_openapi import openapi
from pydantic import TypeAdapter

from openplan.api.v1.data import read_azure_parquet_file
from openplan.api.v1.handle_route_errors import handle_route_errors
from openplan.api.v1.models.fyear import FinancialYearPath
from openplan.api.v1.models.version import VersionQuery, version_query_validate
from openplan.api.v1.reference.geographies import GeographyPath, GeographyType

bp = func.Blueprint()
logger = logging.getLogger(__name__)


class BaselinePath(GeographyPath, FinancialYearPath):
    pass


Baseline = dict[str, dict[str, dict[str, int]]]
BaselineResponse = TypeAdapter(Baseline).json_schema()


def get_baseline_for_geography_and_year(
    version: str,
    geography_type: GeographyType,
    geography_code: str,
    fyear: int,
) -> Baseline:
    geography_column = geography_type.filepath
    filename = f"{version}/{geography_column}/baseline.parquet"
    records = (
        read_azure_parquet_file(filename)
        .filter(pl.col(geography_column) == geography_code)
        .filter(pl.col("fyear") == fyear)
        .select("activity_type", "group", "tretspef", "count")
        .collect()
    )

    baseline: Baseline = {}
    for activity_type, group, tretspef, count in records.iter_rows():
        baseline.setdefault(activity_type, {}).setdefault(group, {})[tretspef] = count
    return baseline


@bp.route(
    route="v1/baseline/{geography_type}/{geography_code}/{fyear}",
    methods=["GET"],
)
@openapi(
    summary="Get baseline activity for a geography and year",
    description="Returns counts nested by activity type, group, and treatment specialty.",
    tags=["Baseline"],
    path=BaselinePath,
    querystring=VersionQuery,
    responses={
        200: {
            "description": "Successful response",
            "content": {"application/json": {"schema": BaselineResponse}},
        },
        400: {"description": "Invalid request parameters"},
    },
)
@handle_route_errors
def route_baseline_for_geography_and_fyear(req: func.HttpRequest) -> func.HttpResponse:
    version = version_query_validate(req)
    path = BaselinePath.model_validate(req.route_params, context=version)

    logger.info(
        "Request for baseline by geography: version=%s, geography_type=%s, "
        "geography_code=%s, fyear=%s",
        version,
        path.geography_type,
        path.geography_code,
        path.fyear,
    )

    baseline = get_baseline_for_geography_and_year(
        version,
        path.geography_type,
        path.geography_code,
        int(path.fyear),
    )
    return func.HttpResponse(json.dumps(baseline), mimetype="application/json")
