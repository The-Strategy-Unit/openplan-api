import json
import runpy
from unittest.mock import Mock

import azure.functions as func
import polars as pl
import pytest
from azure_functions_openapi import get_openapi_json
from pydantic import ValidationError

from openplan.api.v1.reference.geographies import GeographyType
from openplan.api.v1.tpmas import age_sex


@pytest.mark.parametrize(
    "geography_type, geography_code, filepath",
    [
        (GeographyType.PROVIDER, "A", "provider"),
        (GeographyType.LOCAL_AUTHORITY, "E", "lad23cd"),
        (GeographyType.ICB, "I", "icb"),
    ],
)
def test_get_records_filters_and_selects(
    mocker, geography_type, geography_code, filepath
):
    # arrange
    data = pl.DataFrame(
        {
            "provider": ["A", "A", "B", "A", "A"],
            "lad23cd": ["E", "E", "F", "E", "E"],
            "icb": ["I", "I", "J", "I", "I"],
            "tpma_code": ["tpma1", "tpma1", "tpma1", "tpma2", "tpma1"],
            "fyear": [202425, 202425, 202425, 202425, 202324],
            "sex": [1, 2, 1, 1, 2],
            "age_group": ["0-4", "5-9", "10-14", "15-19", "20-24"],
            "n": [1.5, 2.0, 3.0, 4.0, 5.0],
            "other_column": [1, 2, 3, 4, 5],
        }
    ).lazy()
    read_parquet = mocker.patch.object(
        age_sex, "read_azure_parquet_file", return_value=data
    )

    # act
    actual = age_sex.get_tpma_age_sex_for_geography_and_year(
        "v1.0", geography_type, geography_code, 202425, "tpma1"
    )

    # assert
    assert actual == [
        {"sex": 1, "age_group": "0-4", "n": 1.5},
        {"sex": 2, "age_group": "5-9", "n": 2.0},
    ]
    read_parquet.assert_called_once_with(f"v1.0/{filepath}/age_sex.parquet")


def test_get_records_no_matches(mocker):
    # arrange
    data = pl.DataFrame(
        {
            "provider": ["A"],
            "tpma_code": ["tpma1"],
            "fyear": [202425],
            "sex": [1],
            "age_group": ["0-4"],
            "n": [1.0],
        }
    ).lazy()
    mocker.patch.object(age_sex, "read_azure_parquet_file", return_value=data)

    # act
    actual = age_sex.get_tpma_age_sex_for_geography_and_year(
        "dev", GeographyType.PROVIDER, "B", 202425, "tpma1"
    )

    # assert
    assert actual == []


def test_route_returns_records(mocker):
    # arrange
    path = Mock(
        geography_type=GeographyType.PROVIDER,
        geography_code="R00",
        fyear="202425",
        tpma="IP-AA-001",
    )
    validate = mocker.patch.object(
        age_sex, "tpma_geography_fyear_path_validate", return_value=(path, "dev")
    )
    records = [{"sex": 1, "age_group": "0-4", "n": 1.5}]
    get_records = mocker.patch.object(
        age_sex, "get_tpma_age_sex_for_geography_and_year", return_value=records
    )
    req = func.HttpRequest(method="GET", url="/api/v1/tpmas/age_sex", body=b"")

    # act
    response = age_sex.route_tpma_age_sex_for_geography_and_fyear(req)

    # assert
    assert response.status_code == 200
    assert response.mimetype == "application/json"
    assert json.loads(response.get_body()) == records
    validate.assert_called_once_with(req)
    get_records.assert_called_once_with(
        "dev", GeographyType.PROVIDER, "R00", 202425, "IP-AA-001"
    )


def test_route_reads_requested_version(mocker):
    # arrange
    mocker.patch(
        "openplan.api.v1.reference.geographies.is_valid_provider", return_value=True
    )
    mocker.patch("openplan.api.v1.tpmas.is_valid_tpma", return_value=True)
    data = pl.DataFrame(
        {
            "provider": ["R00"],
            "tpma_code": ["IP-AA-001"],
            "fyear": [202425],
            "sex": [1],
            "age_group": ["0-4"],
            "n": [1.5],
        }
    ).lazy()
    read_parquet = mocker.patch.object(
        age_sex, "read_azure_parquet_file", return_value=data
    )
    req = func.HttpRequest(
        method="GET",
        url="/api/v1/tpmas/age_sex",
        body=b"",
        params={"version": "v1.0"},
        route_params={
            "geography_type": "provider",
            "geography_code": "R00",
            "fyear": "202425",
            "tpma": "IP-AA-001",
        },
    )

    # act
    response = age_sex.route_tpma_age_sex_for_geography_and_fyear(req)

    # assert
    assert response.status_code == 200
    assert json.loads(response.get_body()) == [{"sex": 1, "age_group": "0-4", "n": 1.5}]
    read_parquet.assert_called_once_with("v1.0/provider/age_sex.parquet")


def test_route_invalid_parameters_return_400(mocker):
    # arrange
    mocker.patch("openplan.api.v1.tpmas.version_query_validate", return_value="dev")
    mocker.patch(
        "openplan.api.v1.reference.geographies.is_valid_provider", return_value=True
    )
    mocker.patch("openplan.api.v1.tpmas.is_valid_tpma", return_value=True)
    get_records = mocker.patch.object(
        age_sex, "get_tpma_age_sex_for_geography_and_year"
    )
    req = func.HttpRequest(
        method="GET",
        url="/api/v1/tpmas/age_sex",
        body=b"",
        route_params={
            "geography_type": "provider",
            "geography_code": "R00",
            "fyear": "202426",
            "tpma": "IP-AA-001",
        },
    )

    # act
    response = age_sex.route_tpma_age_sex_for_geography_and_fyear(req)

    # assert
    assert response.status_code == 400
    body = json.loads(response.get_body())
    assert body["error"] == "Invalid request parameters"
    assert any(detail["field"] == "fyear" for detail in body["details"])
    get_records.assert_not_called()


def test_openapi_documents_registered_route():
    # arrange
    route = "/v1/tpmas/age_sex/{geography_type}/{geography_code}/{fyear}/{tpma}"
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
        ("tpma", "path"),
        ("querystring", "querystring"),
    }
    schema = operation["responses"]["200"]["content"]["application/json"]["schema"]
    assert schema["type"] == "array"
    assert schema["items"]["$ref"] == "#/components/schemas/AgeSex"
    item_schema = spec["components"]["schemas"]["AgeSex"]
    assert set(item_schema["properties"]) == {"sex", "age_group", "n"}
    query = next(
        param for param in operation["parameters"] if param["in"] == "querystring"
    )
    assert query["content"]["application/x-www-form-urlencoded"]["schema"] == {
        "$ref": "#/components/schemas/VersionQuery"
    }


def test_response_model_rejects_extra_fields():
    # arrange
    record = {"sex": 1, "age_group": "0-4", "n": 1.5}

    # act and assert
    assert age_sex.AgeSex.model_validate(record).model_dump() == record
    with pytest.raises(ValidationError):
        age_sex.AgeSex.model_validate({**record, "extra": 1})
