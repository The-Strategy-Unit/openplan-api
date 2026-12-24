import json

import azure.functions as func
import polars as pl
import pytest
from azure_functions_openapi import get_openapi_json

from openplan.api.v1.reference import diagnosis_codes


def test_get_diagnosis_codes(mocker):
    # arrange
    data = pl.DataFrame(
        {
            "diagnosis_code": ["A00", "B01", "C02"],
            "diagnosis_description": ["First", "Second", "Third"],
            "extra": [1, 2, 3],
        }
    ).lazy()
    read_csv = mocker.patch.object(
        diagnosis_codes, "read_azure_csv_file", return_value=data
    )

    # act
    result = diagnosis_codes._get_diagnosis_codes(["A00", "C02", "missing"])

    # assert
    assert result == {"A00": "First", "C02": "Third"}
    read_csv.assert_called_once_with("api/diagnoses.csv")


def test_route_diagnosis_codes(mocker):
    # arrange
    get_codes = mocker.patch.object(
        diagnosis_codes, "_get_diagnosis_codes", return_value={"A00": "Cholera"}
    )
    req = func.HttpRequest(
        method="GET",
        url="/v1/reference/diagnosis_codes/A00,B01",
        body=b"",
        route_params={"diagnosis_codes": "A00,B01"},
    )

    # act
    response = diagnosis_codes.route_diagnosis_codes(req)

    # assert
    assert response.status_code == 200
    assert json.loads(response.get_body()) == {"A00": "Cholera"}
    get_codes.assert_called_once_with(["A00", "B01"])


@pytest.mark.parametrize("route_params", [{}, {"diagnosis_codes": ""}])
def test_route_diagnosis_codes_requires_parameter(mocker, route_params):
    # arrange
    get_codes = mocker.patch.object(diagnosis_codes, "_get_diagnosis_codes")
    req = func.HttpRequest(
        method="GET",
        url="/v1/reference/diagnosis_codes/",
        body=b"",
        params={"diagnosis_codes": "A00"},
        route_params=route_params,
    )

    # act
    response = diagnosis_codes.route_diagnosis_codes(req)

    # assert
    assert response.status_code == 400
    body = json.loads(response.get_body())
    assert body["error"] == "Invalid request parameters"
    assert body["details"][0]["field"] == "diagnosis_codes"
    get_codes.assert_not_called()


def test_openapi_documents_diagnosis_codes_path():
    # arrange
    app = func.FunctionApp()
    app.register_blueprint(diagnosis_codes.bp)

    # act
    spec = json.loads(
        get_openapi_json(
            title="OpenPlan API", openapi_version="3.2.0", app=app, route_prefix=""
        )
    )
    operation = spec["paths"]["/v1/reference/diagnosis_codes/{diagnosis_codes}"]["get"]

    # assert
    assert len(operation["parameters"]) == 1
    parameter = operation["parameters"][0]
    assert parameter["name"] == "diagnosis_codes"
    assert parameter["in"] == "path"
    assert parameter["required"] is True
    assert parameter["schema"]["type"] == "string"
    assert parameter["schema"]["minLength"] == 1
    assert parameter["description"] == "Comma-separated diagnosis codes."
