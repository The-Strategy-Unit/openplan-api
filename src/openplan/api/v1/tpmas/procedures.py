import json
import logging
from typing import Any

import azure.functions as func
import polars as pl
from azure_functions_openapi import openapi
from pydantic import BaseModel, ConfigDict, TypeAdapter

from openplan.api.v1.data import read_azure_csv_file, read_azure_parquet_file
from openplan.api.v1.handle_route_errors import handle_route_errors
from openplan.api.v1.models.fyear import FinancialYearPath
from openplan.api.v1.models.version import VersionQuery, version_query_validate
from openplan.api.v1.reference.geographies import GeographyPath, GeographyType
from openplan.api.v1.tpmas import TPMAPath

bp = func.Blueprint()
logger = logging.getLogger(__name__)


class Procedure(BaseModel):
    model_config = ConfigDict(extra="forbid")

    procedure_code: str
    procedure_description: str
    n: float
    total: float
    pcnt: float


ProceduresResponse = TypeAdapter(list[Procedure]).json_schema()


class ProceduresPath(GeographyPath, FinancialYearPath, TPMAPath):
    pass


def tpma_procedures_path_validate(
    req: func.HttpRequest,
) -> tuple[ProceduresPath, str]:
    version = version_query_validate(req)
    path = ProceduresPath.model_validate(
        {
            "geography_type": req.route_params.get("geography_type"),
            "geography_code": req.route_params.get("geography_code"),
            "fyear": req.route_params.get("fyear"),
            "tpma": req.route_params.get("tpma"),
        },
        context=version,
    )
    return path, version


def get_tpma_procedures_for_geography_and_year(
    version: str,
    geography_type: GeographyType,
    geography_code: str,
    fyear: int,
    tpma: str,
) -> list[dict[str, Any]]:
    geography_type: str = geography_type.filepath
    filename = f"{version}/{geography_type}/procedures.parquet"

    procedure_codes = read_azure_csv_file("api/procedures.csv")
    return (
        read_azure_parquet_file(filename)
        .filter(pl.col(geography_type) == geography_code)
        .filter(pl.col("tpma_code") == tpma)
        .filter(pl.col("fyear") == fyear)
        .with_columns(pl.col("procedure_code").cast(pl.String))
        .join(procedure_codes, on="procedure_code")
        .select(
            pl.col("procedure_code"),
            pl.col("procedure_description"),
            pl.col("n"),
            pl.col("total"),
            pl.col("pcnt"),
        )
        .sort(pl.col("pcnt"), descending=True)
        .collect()
        .to_dicts()
    )


@bp.route(
    route="v1/tpmas/procedures/{geography_type}/{geography_code}/{fyear}/{tpma}",
    methods=["GET"],
)
@openapi(
    summary="Get TPMA procedures for a geography and year",
    description="Returns procedures for the specified geography, financial year, and TPMA.",
    tags=["TPMAs"],
    path=ProceduresPath,
    querystring=VersionQuery,
    responses={
        200: {
            "description": "Successful response",
            "content": {
                "application/json": {
                    "schema": ProceduresResponse,
                }
            },
        },
        400: {"description": "Invalid request parameters"},
    },
)
@handle_route_errors
def route_tpma_procedures_for_geography_and_fyear(
    req: func.HttpRequest,
) -> func.HttpResponse:
    path, version = tpma_procedures_path_validate(req)

    logger.info(
        "Request for procedures by geography: version=%s, geography_type=%s, "
        "geography_code=%s, fyear=%s, tpma=%s",
        version,
        path.geography_type,
        path.geography_code,
        path.fyear,
        path.tpma,
    )

    procedures = get_tpma_procedures_for_geography_and_year(
        version,
        path.geography_type,
        path.geography_code,
        int(path.fyear),
        path.tpma,
    )
    return func.HttpResponse(json.dumps(procedures), mimetype="application/json")
