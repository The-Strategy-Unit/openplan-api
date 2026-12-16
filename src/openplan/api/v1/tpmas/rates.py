import json
import logging
from typing import Any

import azure.functions as func
import polars as pl
from azure_functions_openapi import openapi
from pydantic import BaseModel, ConfigDict, RootModel, TypeAdapter

from openplan.api.v1.data import read_azure_parquet_file
from openplan.api.v1.handle_route_errors import handle_route_errors
from openplan.api.v1.models.fyear import FinancialYearPath, financial_year_path_validate
from openplan.api.v1.models.version import VersionQuery
from openplan.api.v1.reference.providers import ProviderPath, provider_path_validate
from openplan.api.v1.tpmas import tpma_path_validate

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


def get_tpma_rates_for_geography(
    version: str,
    geography_type: str,
    geography_code: str,
    tpma: str,
) -> list[dict[str, Any]]:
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


@bp.route(route="v1/tpmas/rates/provider/provider={provider}/{tpma}", methods=["GET"])
@openapi(
    summary="Get TPMA rates for a provider",
    description="Returns rates for the specified provider and TPMA.",
    tags=["TPMA Rates"],
    path=ProviderPath,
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
def route_tpma_rates_for_provider(req: func.HttpRequest) -> func.HttpResponse:
    provider, version = provider_path_validate(req)

    tpma = tpma_path_validate(req)[0]

    logger.info(
        "Request for rates by provider: version=%s, provider=%s, tpma=%s",
        version,
        provider,
        tpma,
    )

    rates = get_tpma_rates_for_geography(version, "provider", provider, tpma)
    return func.HttpResponse(json.dumps(rates), mimetype="application/json")


@bp.route(route="v1/tpmas/rates/provider/fyear={fyear}/{tpma}", methods=["GET"])
@openapi(
    summary="Get TPMA rates for a financial year",
    description="Returns rates for the specified financial year and TPMA.",
    tags=["TPMA Rates"],
    path=FinancialYearPath,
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
    fyear = financial_year_path_validate(req)
    tpma, version = tpma_path_validate(req)

    fyear_int = int(fyear)

    logger.info(
        "Request for rates by fyear: version=%s, fyear=%s, tpma=%s",
        version,
        fyear_int,
        tpma,
    )

    rates = get_tpma_rates_for_fyear(version, "provider", fyear_int, tpma)
    return func.HttpResponse(json.dumps(rates), mimetype="application/json")
