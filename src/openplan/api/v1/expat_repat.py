import json
import logging

import azure.functions as func
import polars as pl
from azure_functions_openapi import openapi
from pydantic import BaseModel, TypeAdapter

from openplan.api.v1.data import read_azure_parquet_file
from openplan.api.v1.handle_route_errors import handle_route_errors
from openplan.api.v1.models.activity import ActivityType
from openplan.api.v1.models.fyear import FinancialYearPath
from openplan.api.v1.models.version import VersionQuery, version_query_validate
from openplan.api.v1.reference.geographies import ProviderPath

bp = func.Blueprint()
logger = logging.getLogger(__name__)


class ExpatRepatPath(ProviderPath, FinancialYearPath):
    activity_type: ActivityType
    group: str
    tretspef: str


RepatData = dict[str | int, dict[int, float]]


class ExpatRepat(BaseModel):
    expat: dict[str, dict]
    repat: dict[str, RepatData]


ExpatRepatResponse = TypeAdapter(ExpatRepat).json_schema()


def get_expat_data(
    version: str,
    provider: str,
    activity_type: str,
    group: str,
    tretspef: str,
) -> pl.DataFrame:
    return (
        read_azure_parquet_file(f"{version}/provider/expat.parquet")
        .filter(pl.col("provider") == provider)
        .filter(pl.col("activity_type") == activity_type)
        .filter(pl.col("group") == group)
        .filter(pl.col("tretspef") == tretspef)
        .select("fyear", "count")
        .sort("fyear")
        .collect()
    )


def get_repat_nonlocal_data(
    version: str,
    provider: str,
    activity_type: str,
    group: str,
    tretspef: str,
) -> pl.DataFrame:
    return (
        read_azure_parquet_file(f"{version}/provider/repat_nonlocal.parquet")
        .filter(pl.col("provider") == provider)
        .filter(pl.col("activity_type") == activity_type)
        .filter(pl.col("group") == group)
        .filter(pl.col("tretspef") == tretspef)
        .select("fyear", "icb", "is_main_icb", "count", "pcnt")
        .collect()
    )


def get_repat_local_data(
    version: str,
    icb: str,
    activity_type: str,
    group: str,
    tretspef: str,
) -> pl.DataFrame:
    return (
        read_azure_parquet_file(f"{version}/provider/repat_local.parquet")
        .filter(pl.col("icb") == icb)
        .filter(pl.col("activity_type") == activity_type)
        .filter(pl.col("group") == group)
        .filter(pl.col("tretspef") == tretspef)
        .select("fyear", "provider", "icb", "count", "pcnt")
        .collect()
    )


def get_repat_local_trend(repat_local: pl.DataFrame, provider: str) -> dict[int, float]:
    df = (
        repat_local.filter(pl.col("provider") == provider)
        .select("fyear", "pcnt")
        .sort("fyear")
    )
    return dict(df.rows())


def get_repat_local_fyear(
    repat_local: pl.DataFrame, fyear: int
) -> dict[str, dict[str, int | float]]:
    df = repat_local.filter(pl.col("fyear") == fyear).select("icb", "count", "pcnt")
    return {icb: row[0] for icb, row in df.rows_by_key("icb", named=True).items()}


def get_repat_nonlocal_trend(
    repat_nonlocal: pl.DataFrame,
) -> dict[int, dict[str, int | float]]:
    df = (
        repat_nonlocal.filter(~pl.col("is_main_icb"))
        .group_by("fyear")
        .agg(pl.col("count").sum(), pl.col("pcnt").sum())
        .sort("fyear")
    )

    return {year: row[0] for year, row in df.rows_by_key("fyear", named=True).items()}


def get_repat_nonlocal_fyear(
    repat_nonlocal: pl.DataFrame, fyear: int
) -> dict[str, float]:
    df = (
        repat_nonlocal.filter(pl.col("fyear") == fyear)
        .filter(pl.col("count") >= 10)
        .filter(~pl.col("is_main_icb"))
        .select("icb", "pcnt")
    )
    return dict(df.rows())


def get_expat_repat_data(
    version: str,
    provider: str,
    fyear: int,
    activity_type: str,
    group: str,
    tretspef: str,
) -> dict:
    expat = get_expat_data(version, provider, activity_type, group, tretspef)
    repat_nonlocal = get_repat_nonlocal_data(
        version, provider, activity_type, group, tretspef
    )

    main_icb = repat_nonlocal.filter(pl.col("is_main_icb"))["icb"][0]
    repat_local = get_repat_local_data(
        version, main_icb, activity_type, group, tretspef
    )

    return {
        "expat": {"trend": dict(expat.rows())},
        "repat": {
            "local": {
                "trend": get_repat_local_trend(repat_local, provider),
                "fyear": get_repat_local_fyear(repat_local, fyear),
            },
            "nonlocal": {
                "trend": get_repat_nonlocal_trend(repat_nonlocal),
                "fyear": get_repat_nonlocal_fyear(repat_nonlocal, fyear),
            },
        },
    }


expat_repat_open_api = openapi(
    summary="Get expat/repat for a provider, financial year, and activity type/group/treatment specialty",
    description="Returns expat/repat data as dictionaries.",
    tags=["Expat/Repat"],
    path=ExpatRepatPath,
    querystring=VersionQuery,
    responses={
        200: {
            "description": "Successful response",
            "content": {"application/json": {"schema": ExpatRepatResponse}},
        },
        400: {"description": "Invalid request parameters"},
    },
)


@bp.route(
    route="v1/expat_repat/{provider}/{fyear}/ip/{group}/{tretspef}",
    methods=["GET"],
)
@expat_repat_open_api
@handle_route_errors
def route_expat_repat_ip(req: func.HttpRequest) -> func.HttpResponse:
    return route_expat_repat(ActivityType.INPATIENTS, req)


@bp.route(
    route="v1/expat_repat/{provider}/{fyear}/op/{tretspef}",
    methods=["GET"],
)
@expat_repat_open_api
@handle_route_errors
def route_expat_repat_op(req: func.HttpRequest) -> func.HttpResponse:
    return route_expat_repat(ActivityType.OUTPATIENTS, req)


@bp.route(
    route="v1/expat_repat/{provider}/{fyear}/aae/{group}",
    methods=["GET"],
)
@expat_repat_open_api
@handle_route_errors
def route_expat_repat_aae(req: func.HttpRequest) -> func.HttpResponse:
    return route_expat_repat(ActivityType.ACCIDENT_AND_EMERGENCY, req)


def route_expat_repat(
    activity_type: ActivityType, req: func.HttpRequest
) -> func.HttpResponse:
    version = version_query_validate(req)

    group = (
        "" if activity_type == ActivityType.OUTPATIENTS else req.route_params["group"]
    )
    tretspef = (
        "Other"
        if activity_type == ActivityType.ACCIDENT_AND_EMERGENCY
        else req.route_params["tretspef"]
    )

    path = ExpatRepatPath.model_validate(
        {
            "provider": req.route_params["provider"],
            "fyear": req.route_params["fyear"],
            "activity_type": activity_type,
            "group": group,
            "tretspef": tretspef,
        },
        context=version,
    )

    logger.info(
        "Request for expat/repat: version=%s, geography_code=%s, fyear=%s, "
        "activity_type=%s, group=%s, tretspef=%s",
        version,
        path.provider,
        path.fyear,
        path.activity_type,
        path.group,
        path.tretspef,
    )

    expat_repat = get_expat_repat_data(
        version,
        path.provider,
        int(path.fyear),
        path.activity_type.value,
        path.group,
        path.tretspef,
    )

    print(expat_repat)

    return func.HttpResponse(json.dumps(expat_repat), mimetype="application/json")
