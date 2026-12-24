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


class DiagnosisCodesPath(BaseModel):
    diagnosis_codes: str = Field(
        min_length=1,
        description="Comma-separated diagnosis codes.",
        examples=["A00,B01"],
    )


def _get_diagnosis_codes(diagnosis_codes: list[str]) -> dict[str, str]:
    assert diagnosis_codes, "diagnosis_codes must not be empty"

    diagnoses = (
        read_azure_csv_file("api/diagnoses.csv")
        .filter(pl.col("diagnosis_code").is_in(diagnosis_codes))
        .select("diagnosis_code", "diagnosis_description")
        .collect()
    )

    return dict(diagnoses.rows())


@bp.route("v1/reference/diagnosis_codes/{diagnosis_codes}", methods=["GET"])
@openapi(
    summary="List diagnosis codes",
    description="Returns the diagnosis codes and their descriptions for the requested codes.",
    tags=["Reference"],
    path=DiagnosisCodesPath,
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
def route_diagnosis_codes(req: func.HttpRequest) -> func.HttpResponse:
    path = DiagnosisCodesPath.model_validate(
        {"diagnosis_codes": req.route_params.get("diagnosis_codes")}
    )
    diagnosis_codes_list = path.diagnosis_codes.split(",")
    diagnoses = _get_diagnosis_codes(diagnosis_codes_list)
    return func.HttpResponse(json.dumps(diagnoses), mimetype="application/json")
