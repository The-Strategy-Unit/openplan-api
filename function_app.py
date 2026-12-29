import logging

import azure.functions as func
from azure_functions_openapi import get_openapi_json, render_swagger_ui

from openplan.api.v1 import baseline, demographics, expat_repat, tpmas
from openplan.api.v1.reference import (
    diagnosis_codes,
    geographies,
    peers,
    procedure_codes,
)
from openplan.api.v1.tpmas import age_sex, diagnoses, procedures, rates

app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)
logger = logging.getLogger(__name__)


@app.route(route="openapi.json", methods=["GET"])
def openapi_json(req: func.HttpRequest) -> func.HttpResponse:
    return func.HttpResponse(
        get_openapi_json(
            title="OpenPlan API", openapi_version="3.2.0", app=app, route_prefix=""
        ),
        mimetype="application/json",
    )


@app.route(route="docs", methods=["GET"])
def swagger_ui(req: func.HttpRequest) -> func.HttpResponse:
    return render_swagger_ui(openapi_url="/openapi.json")


app.register_blueprint(geographies.bp)
app.register_blueprint(peers.bp)
app.register_blueprint(diagnosis_codes.bp)
app.register_blueprint(procedure_codes.bp)

app.register_blueprint(demographics.bp)
app.register_blueprint(baseline.bp)
app.register_blueprint(expat_repat.bp)

app.register_blueprint(tpmas.bp)

app.register_blueprint(rates.bp)
app.register_blueprint(age_sex.bp)
app.register_blueprint(diagnoses.bp)
app.register_blueprint(procedures.bp)
