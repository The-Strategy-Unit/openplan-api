import json
import logging

import azure.functions as func
import polars as pl
from azure_functions_openapi import openapi
from pydantic import BaseModel, Field

from openplan.api.v1.data import read_azure_csv_file
from openplan.api.v1.handle_route_errors import handle_route_errors

bp = func.Blueprint()
logger = logging.getLogger(__name__)


class ProcedureCodesPath(BaseModel):
    procedure_codes: str = Field(
        min_length=1,
        description="Comma-separated procedure codes.",
        examples=["W371,W381"],
    )


def _get_procedure_codes(procedure_codes: list[str]) -> dict[str, str]:
    assert procedure_codes, "procedure_codes must not be empty"

    procedures = (
        read_azure_csv_file("api/procedures.csv")
        .filter(pl.col("procedure_code").is_in(procedure_codes))
        .select("procedure_code", "procedure_description")
        .collect()
    )

    return dict(procedures.rows())


@bp.route("v1/reference/procedure_codes/{procedure_codes}", methods=["GET"])
@openapi(
    summary="List procedure codes",
    description="Returns the procedure codes and their descriptions for the requested codes.",
    tags=["Reference"],
    path=ProcedureCodesPath,
    responses={
        200: {
            "description": "Successful response",
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "additionalProperties": {"type": "string"},
                    }
                }
            },
        },
        400: {"description": "Invalid request parameters"},
    },
)
@handle_route_errors
def route_procedure_codes(req: func.HttpRequest) -> func.HttpResponse:
    path = ProcedureCodesPath.model_validate(
        {"procedure_codes": req.route_params.get("procedure_codes")}
    )
    procedure_codes_list = path.procedure_codes.split(",")
    procedures = _get_procedure_codes(procedure_codes_list)
    return func.HttpResponse(json.dumps(procedures), mimetype="application/json")
