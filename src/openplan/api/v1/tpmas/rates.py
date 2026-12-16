import json
import logging
from typing import Any

import azure.functions as func
import polars as pl
from azure_functions_openapi import openapi
from pydantic import BaseModel, ConfigDict, RootModel, TypeAdapter

from openplan.api.v1.data import read_azure_parquet_file
from openplan.api.v1.handle_route_errors import handle_route_errors
from openplan.api.v1.models.fyear import FinancialYearPath
from openplan.api.v1.models.version import VersionQuery, version_query_validate
from openplan.api.v1.reference.geographies import GeographyPath, GeographyType
from openplan.api.v1.tpmas import TPMAPath

bp = func.Blueprint()
logger = logging.getLogger(__name__)


class _Rates(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rate: float
    denominator: int


class RatesByProvider(_Rates):
    provider: str


class RatesByICB(_Rates):
    icb: str


class RatesByLAD(_Rates):
    lad23cd: str


class RatesByGeography(RootModel[list[RatesByProvider | RatesByICB | RatesByLAD]]):
    pass


RatesByGeographyResponse = TypeAdapter(RatesByGeography).json_schema()


class RateByFyear(_Rates):
    fyear: str


RatesByFyearResponse = TypeAdapter(list[RateByFyear]).json_schema()


class TPMAGeographyPath(GeographyPath, TPMAPath):
    pass


class TPMAFyearPath(FinancialYearPath, TPMAPath):
    geography_type: GeographyType


def tpma_geography_path_validate(
    req: func.HttpRequest,
) -> tuple[TPMAGeographyPath, str]:
    version = version_query_validate(req)
    path = TPMAGeographyPath.model_validate(
        {
            "geography_type": req.route_params.get("geography_type"),
            "geography_code": req.route_params.get("geography_code"),
            "tpma": req.route_params.get("tpma"),
        },
        context=version,
    )
    return path, version


def tpma_geography_fyear_path_validate(
    req: func.HttpRequest,
) -> tuple[TPMAFyearPath, str]:
    version = version_query_validate(req)
    path = TPMAFyearPath.model_validate(
        {
            "geography_type": req.route_params.get("geography_type"),
            "fyear": req.route_params.get("fyear"),
            "tpma": req.route_params.get("tpma"),
        },
        context=version,
    )
    return path, version


def get_tpma_rates_for_geography(
    version: str,
    geography_type: str,
    geography_code: str,
    tpma: str,
) -> list[dict[str, Any]]:
    if geography_type == "local_authority":
        geography_type = "lad23cd"
    filename = f"{version}/{geography_type}/rates.parquet"
    return (
        read_azure_parquet_file(filename)
        .filter(pl.col(geography_type) == geography_code)
        .filter(pl.col("tpma_code") == tpma)
        .select(
            pl.col("fyear").cast(pl.String),
            pl.col("denominator"),
            pl.col("std_rate").alias("rate"),
        )
        .collect()
        .to_dicts()
    )


def get_tpma_rates_for_fyear(
    version: str,
    geography_type: str,
    fyear: int,
    tpma: str,
) -> list[dict[str, Any]]:
    if geography_type == "local_authority":
        geography_type = "lad23cd"
    filename = f"{version}/{geography_type}/rates.parquet"
    return (
        read_azure_parquet_file(filename)
        .filter(pl.col("fyear") == fyear)
        .filter(pl.col("tpma_code") == tpma)
        .select(
            pl.col(geography_type),
            pl.col("denominator"),
            pl.col("std_rate").alias("rate"),
        )
        .collect()
        .to_dicts()
    )


@bp.route(
    route="v1/tpmas/rates/{geography_type}/by_geography/{geography_code}/{tpma}",
    methods=["GET"],
)
@openapi(
    summary="Get TPMA rates for a geography",
    description="Returns rates for the specified geography and TPMA.",
    tags=["TPMA Rates"],
    path=TPMAGeographyPath,
    querystring=VersionQuery,
    responses={
        200: {
            "description": "Successful response",
            "content": {
                "application/json": {
                    "schema": RatesByFyearResponse,
                }
            },
        },
        400: {"description": "Invalid request parameters"},
    },
)
@handle_route_errors
def route_tpma_rates_for_geography(req: func.HttpRequest) -> func.HttpResponse:
    path, version = tpma_geography_path_validate(req)

    logger.info(
        "Request for rates by geography: version=%s, geography_type=%s, "
        "geography_code=%s, tpma=%s",
        version,
        path.geography_type,
        path.geography_code,
        path.tpma,
    )

    rates = get_tpma_rates_for_geography(
        version,
        path.geography_type.value,
        path.geography_code,
        path.tpma,
    )
    return func.HttpResponse(json.dumps(rates), mimetype="application/json")


@bp.route(
    route="v1/tpmas/rates/{geography_type}/by_fyear/{fyear}/{tpma}", methods=["GET"]
)
@openapi(
    summary="Get TPMA rates for a financial year",
    description="Returns rates for the specified financial year and TPMA.",
    tags=["TPMA Rates"],
    path=TPMAFyearPath,
    querystring=VersionQuery,
    responses={
        200: {
            "description": "Successful response",
            "content": {"application/json": {"schema": RatesByGeographyResponse}},
        },
        400: {"description": "Invalid request parameters"},
    },
)
@handle_route_errors
def route_tpma_rates_for_fyear(req: func.HttpRequest) -> func.HttpResponse:
    path, version = tpma_geography_fyear_path_validate(req)
    fyear = int(path.fyear)

    logger.info(
        "Request for rates by fyear: version=%s, geography_type=%s, fyear=%s, tpma=%s",
        version,
        path.geography_type,
        fyear,
        path.tpma,
    )

    rates = get_tpma_rates_for_fyear(
        version,
        path.geography_type.value,
        fyear,
        path.tpma,
    )
    return func.HttpResponse(json.dumps(rates), mimetype="application/json")
