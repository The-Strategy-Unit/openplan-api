import json
import runpy

import azure.functions as func
import polars as pl
import pytest
from azure_functions_openapi import get_openapi_json

from openplan.api.v1 import baseline
from openplan.api.v1.reference.geographies import GeographyType


@pytest.mark.parametrize(
    "geography_type, geography_code, filepath",
    [
        (GeographyType.PROVIDER, "A", "provider"),
        (GeographyType.LOCAL_AUTHORITY, "E", "lad23cd"),
        (GeographyType.ICB, "I", "icb"),
    ],
)
def test_get_baseline_filters_and_nests(
    mocker, geography_type, geography_code, filepath
):
    # arrange
    data = pl.DataFrame(
        {
            "provider": ["A", "A", "A", "A", "A", "B", "A", "A"],
            "lad23cd": ["E", "E", "E", "E", "E", "F", "E", "E"],
            "icb": ["I", "I", "I", "I", "I", "J", "I", "I"],
            "fyear": [202425] * 6 + [202324, 202425],
            "activity_type": ["IP", "IP", "IP", "OP", "IP", "IP", "IP", "IP"],
            "group": ["A", "A", "B", "A", "A", "A", "A", "A"],
            "tretspef": ["100", "200", "100", "100", "100", "100", "100", "300"],
            "count": [1, 2, 3, 4, 5, 6, 7, 0],
            "other_column": [0] * 8,
        }
    ).lazy()
    read_parquet = mocker.patch.object(
        baseline, "read_azure_parquet_file", return_value=data
    )

    # act
    actual = baseline.get_baseline_for_geography_and_year(
        "v1.0", geography_type, geography_code, 202425
    )

    # assert
    assert actual == {
        "IP": {"A": {"100": 5, "200": 2, "300": 0}, "B": {"100": 3}},
        "OP": {"A": {"100": 4}},
    }
    read_parquet.assert_called_once_with(f"v1.0/{filepath}/baseline.parquet")


def test_get_baseline_no_matches(mocker):
    # arrange
    data = pl.DataFrame(
        {
            "provider": ["A"],
            "fyear": [202425],
            "activity_type": ["IP"],
            "group": ["A"],
            "tretspef": ["100"],
            "count": [1],
        }
    ).lazy()
    mocker.patch.object(baseline, "read_azure_parquet_file", return_value=data)

    # act
    actual = baseline.get_baseline_for_geography_and_year(
        "dev", GeographyType.PROVIDER, "B", 202425
    )

    # assert
    assert actual == {}


def test_route_reads_requested_version(mocker):
    # arrange
    validate_geography = mocker.patch(
        "openplan.api.v1.reference.geographies.is_valid_provider", return_value=True
    )
    data = pl.DataFrame(
        {
            "provider": ["R00"],
            "fyear": [202425],
            "activity_type": ["IP"],
            "group": ["A"],
            "tretspef": ["100"],
            "count": [42],
        }
    ).lazy()
    read_parquet = mocker.patch.object(
        baseline, "read_azure_parquet_file", return_value=data
    )
    req = func.HttpRequest(
        method="GET",
        url="/api/v1/baseline/provider/R00/202425",
        body=b"",
        params={"version": "v1.0"},
        route_params={
            "geography_type": "provider",
            "geography_code": "R00",
            "fyear": "202425",
        },
    )

    # act
    response = baseline.route_baseline_for_geography_and_fyear(req)

    # assert
    assert response.status_code == 200
    assert response.mimetype == "application/json"
    assert json.loads(response.get_body()) == {"IP": {"A": {"100": 42}}}
    validate_geography.assert_called_once_with("R00", "v1.0")
    read_parquet.assert_called_once_with("v1.0/provider/baseline.parquet")


@pytest.mark.parametrize(
    "invalid_params, invalid_field",
    [
        ({"geography_type": "unknown"}, "geography_type"),
        ({"geography_code": "bad"}, "geography_code"),
        ({"fyear": "202426"}, "fyear"),
        ({"fyear": None}, "fyear"),
    ],
)
def test_route_invalid_parameters_return_400(mocker, invalid_params, invalid_field):
    # arrange
    mocker.patch(
        "openplan.api.v1.reference.geographies.is_valid_provider", return_value=True
    )
    read_parquet = mocker.patch.object(baseline, "read_azure_parquet_file")
    req = func.HttpRequest(
        method="GET",
        url="/api/v1/baseline",
        body=b"",
        route_params={
            "geography_type": "provider",
            "geography_code": "R00",
            "fyear": "202425",
            **invalid_params,
        },
    )

    # act
    response = baseline.route_baseline_for_geography_and_fyear(req)

    # assert
    assert response.status_code == 400
    body = json.loads(response.get_body())
    assert body["error"] == "Invalid request parameters"
    assert any(detail["field"] == invalid_field for detail in body["details"])
    read_parquet.assert_not_called()


def test_openapi_documents_registered_route():
    # arrange
    route = "/v1/baseline/{geography_type}/{geography_code}/{fyear}"
    app = runpy.run_path("function_app.py")["app"]

    # act
    spec = json.loads(
        get_openapi_json(
            title="OpenPlan API", openapi_version="3.2.0", app=app, route_prefix=""
        )
    )
    operation = spec["paths"][route]["get"]

    # assert
    assert {(param["name"], param["in"]) for param in operation["parameters"]} == {
        ("geography_type", "path"),
        ("geography_code", "path"),
        ("fyear", "path"),
        ("querystring", "querystring"),
    }
    schema = operation["responses"]["200"]["content"]["application/json"]["schema"]
    assert schema["type"] == "object"
    assert schema["additionalProperties"]["additionalProperties"][
        "additionalProperties"
    ] == {"type": "integer"}
