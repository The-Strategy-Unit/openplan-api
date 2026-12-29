import json

import azure.functions as func
import polars as pl
import pytest
from azure_functions_openapi import get_openapi_json

from openplan.api.v1.reference import procedure_codes


def test_get_procedure_codes(mocker):
    # arrange
    data = pl.DataFrame(
        {
            "procedure_code": ["W371", "W381", "W391"],
            "procedure_description": ["First", "Second", "Third"],
            "extra": [1, 2, 3],
        }
    ).lazy()
    read_csv = mocker.patch.object(
        procedure_codes, "read_azure_csv_file", return_value=data
    )

    # act
    result = procedure_codes._get_procedure_codes(["W371", "W391", "missing"])

    # assert
    assert result == {"W371": "First", "W391": "Third"}
    read_csv.assert_called_once_with("api/procedures.csv")


def test_route_procedure_codes(mocker):
    # arrange
    get_codes = mocker.patch.object(
        procedure_codes, "_get_procedure_codes", return_value={"W371": "First"}
    )
    req = func.HttpRequest(
        method="GET",
        url="/v1/reference/procedure_codes/W371,W381",
        body=b"",
        route_params={"procedure_codes": "W371,W381"},
    )

    # act
    response = procedure_codes.route_procedure_codes(req)

    # assert
    assert response.status_code == 200
    assert json.loads(response.get_body()) == {"W371": "First"}
    get_codes.assert_called_once_with(["W371", "W381"])


@pytest.mark.parametrize("route_params", [{}, {"procedure_codes": ""}])
def test_route_procedure_codes_requires_parameter(mocker, route_params):
    # arrange
    get_codes = mocker.patch.object(procedure_codes, "_get_procedure_codes")
    req = func.HttpRequest(
        method="GET",
        url="/v1/reference/procedure_codes/",
        body=b"",
        params={"procedure_codes": "W371"},
        route_params=route_params,
    )

    # act
    response = procedure_codes.route_procedure_codes(req)

    # assert
    assert response.status_code == 400
    body = json.loads(response.get_body())
    assert body["error"] == "Invalid request parameters"
    assert body["details"][0]["field"] == "procedure_codes"
    get_codes.assert_not_called()


def test_openapi_documents_procedure_codes_path():
    # arrange
    app = func.FunctionApp()
    app.register_blueprint(procedure_codes.bp)

    # act
    spec = json.loads(
        get_openapi_json(
            title="OpenPlan API", openapi_version="3.2.0", app=app, route_prefix=""
        )
    )
    operation = spec["paths"]["/v1/reference/procedure_codes/{procedure_codes}"]["get"]

    # assert
    assert len(operation["parameters"]) == 1
    parameter = operation["parameters"][0]
    assert parameter["name"] == "procedure_codes"
    assert parameter["in"] == "path"
    assert parameter["required"] is True
    assert parameter["schema"]["type"] == "string"
    assert parameter["schema"]["minLength"] == 1
    assert parameter["description"] == "Comma-separated procedure codes."
