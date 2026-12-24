import json
from unittest.mock import Mock

import azure.functions as func
import polars as pl
import pytest
from pydantic import ValidationError

from openplan.api.v1.reference.geographies import GeographyType
from openplan.api.v1.tpmas import procedures


@pytest.mark.parametrize(
    "geography_type, geography_code, validator",
    [
        ("provider", "R00", "is_valid_provider"),
        ("local_authority", "E06000001", "is_valid_local_authority"),
        ("icb", "R00", "is_valid_icb"),
    ],
)
def test_path_validate(mocker, geography_type, geography_code, validator):
    # arrange
    version_validate = mocker.patch(
        "openplan.api.v1.tpmas.version_query_validate", return_value="dev"
    )
    geography_validate = mocker.patch(
        f"openplan.api.v1.reference.geographies.{validator}", return_value=True
    )
    tpma_validate = mocker.patch(
        "openplan.api.v1.tpmas.is_valid_tpma", return_value=True
    )
    req = Mock(
        route_params={
            "geography_type": geography_type,
            "geography_code": geography_code,
            "fyear": "202425",
            "tpma": "IP-AA-001",
        }
    )

    # act
    path, version = procedures.tpma_geography_fyear_path_validate(req)

    # assert
    assert path.geography_type == GeographyType(geography_type)
    assert path.geography_code == geography_code
    assert path.fyear == "202425"
    assert path.tpma == "IP-AA-001"
    assert version == "dev"
    version_validate.assert_called_once_with(req)
    geography_validate.assert_called_once_with(geography_code, "dev")
    tpma_validate.assert_called_once_with("IP-AA-001", "dev")


@pytest.mark.parametrize(
    "invalid_params, invalid_field",
    [
        ({"geography_type": "unknown"}, "geography_type"),
        ({"geography_code": "bad"}, "geography_code"),
        ({"fyear": "202426"}, "fyear"),
        ({"tpma": "invalid"}, "tpma"),
        ({"fyear": None}, "fyear"),
    ],
)
def test_path_validate_rejects_invalid_parameters(
    mocker, invalid_params, invalid_field
):
    # arrange
    mocker.patch("openplan.api.v1.tpmas.version_query_validate", return_value="dev")
    mocker.patch(
        "openplan.api.v1.reference.geographies.is_valid_provider", return_value=True
    )
    mocker.patch("openplan.api.v1.tpmas.is_valid_tpma", return_value=True)
    req = Mock(
        route_params={
            "geography_type": "provider",
            "geography_code": "R00",
            "fyear": "202425",
            "tpma": "IP-AA-001",
            **invalid_params,
        }
    )

    # act and assert
    with pytest.raises(ValidationError) as exc:
        procedures.tpma_geography_fyear_path_validate(req)

    assert invalid_field in [error["loc"][0] for error in exc.value.errors()]


@pytest.mark.parametrize(
    "geography_type, geography_code, filepath",
    [
        (GeographyType.PROVIDER, "A", "provider"),
        (GeographyType.LOCAL_AUTHORITY, "E", "lad23cd"),
        (GeographyType.ICB, "I", "icb"),
    ],
)
def test_get_records_filters_sorts_and_selects(
    mocker, geography_type, geography_code, filepath
):
    # arrange
    data = pl.DataFrame(
        {
            "provider": ["A", "A", "B", "A", "A", "A"],
            "lad23cd": ["E", "E", "F", "E", "E", "E"],
            "icb": ["I", "I", "J", "I", "I", "I"],
            "tpma_code": ["tpma1", "tpma1", "tpma1", "tpma2", "tpma1", "tpma1"],
            "fyear": [202425, 202425, 202425, 202425, 202324, 202425],
            "procedure_code": [101, 102, 103, 104, 105, 106],
            "n": [1, 2, 3, 4, 5, 6],
            "total": [10, 10, 10, 10, 10, 10],
            "pcnt": [0.1, 0.2, 0.9, 0.8, 0.7, 0.6],
            "other_column": [1, 2, 3, 4, 5, 6],
        }
    ).lazy()
    read_parquet = mocker.patch.object(
        procedures, "read_azure_parquet_file", return_value=data
    )
    reference = pl.DataFrame(
        {
            "procedure_code": ["101", "102", "103", "104", "105"],
            "procedure_description": ["First", "Second", "Third", "Fourth", "Fifth"],
        }
    ).lazy()
    read_csv = mocker.patch.object(
        procedures, "read_azure_csv_file", return_value=reference
    )

    # act
    actual = procedures.get_tpma_procedures_for_geography_and_year(
        "v1", geography_type, geography_code, 202425, "tpma1"
    )

    # assert
    assert actual == [
        {
            "procedure_code": "102",
            "procedure_description": "Second",
            "n": 2,
            "total": 10,
            "pcnt": 0.2,
        },
        {
            "procedure_code": "101",
            "procedure_description": "First",
            "n": 1,
            "total": 10,
            "pcnt": 0.1,
        },
    ]
    read_parquet.assert_called_once_with(f"v1/{filepath}/procedures.parquet")
    read_csv.assert_called_once_with("api/procedures.csv")


def test_get_records_no_matches(mocker):
    # arrange
    data = pl.DataFrame(
        {
            "provider": ["A"],
            "tpma_code": ["tpma1"],
            "fyear": [202425],
            "procedure_code": [101],
            "n": [1],
            "total": [10],
            "pcnt": [0.1],
        }
    ).lazy()
    mocker.patch.object(procedures, "read_azure_parquet_file", return_value=data)
    mocker.patch.object(
        procedures,
        "read_azure_csv_file",
        return_value=pl.DataFrame(
            {"procedure_code": ["101"], "procedure_description": ["First"]}
        ).lazy(),
    )

    # act
    actual = procedures.get_tpma_procedures_for_geography_and_year(
        "v1", GeographyType.PROVIDER, "B", 202425, "tpma1"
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
    validate_mock = mocker.patch.object(
        procedures, "tpma_geography_fyear_path_validate", return_value=(path, "dev")
    )
    records = [
        {
            "procedure_code": "101",
            "procedure_description": "First",
            "n": 1,
            "total": 10,
            "pcnt": 0.1,
        }
    ]
    get_mock = mocker.patch.object(
        procedures, "get_tpma_procedures_for_geography_and_year", return_value=records
    )
    req = func.HttpRequest(method="GET", url="/api/v1/tpmas", body=b"", params={})

    # act
    response = procedures.route_tpma_procedures_for_geography_and_fyear(req)

    # assert
    assert response.status_code == 200
    assert response.mimetype == "application/json"
    assert json.loads(response.get_body()) == records
    validate_mock.assert_called_once_with(req)
    get_mock.assert_called_once_with(
        "dev", GeographyType.PROVIDER, "R00", 202425, "IP-AA-001"
    )


def test_route_invalid_parameters_return_400(mocker):
    # arrange
    mocker.patch("openplan.api.v1.tpmas.version_query_validate", return_value="dev")
    mocker.patch(
        "openplan.api.v1.reference.geographies.is_valid_provider", return_value=True
    )
    mocker.patch("openplan.api.v1.tpmas.is_valid_tpma", return_value=True)
    get_mock = mocker.patch.object(
        procedures, "get_tpma_procedures_for_geography_and_year"
    )
    req = func.HttpRequest(
        method="GET",
        url="/api/v1/tpmas",
        body=b"",
        route_params={
            "geography_type": "provider",
            "geography_code": "R00",
            "fyear": "202426",
            "tpma": "IP-AA-001",
        },
    )

    # act
    response = procedures.route_tpma_procedures_for_geography_and_fyear(req)

    # assert
    assert response.status_code == 400
    body = json.loads(response.get_body())
    assert body["error"] == "Invalid request parameters"
    assert any(detail["field"] == "fyear" for detail in body["details"])
    get_mock.assert_not_called()


def test_response_model_and_schema():
    # arrange
    record = {
        "procedure_code": "101",
        "procedure_description": "First",
        "n": 1.0,
        "total": 10.0,
        "pcnt": 0.1,
    }

    # act and assert
    assert procedures.Procedure.model_validate(record).model_dump() == record
    with pytest.raises(ValidationError):
        procedures.Procedure.model_validate({**record, "extra": 1})
    schema = procedures.ProceduresResponse
    assert schema["type"] == "array"
    item_schema = schema["$defs"]["Procedure"]
    assert set(item_schema["properties"]) == set(record)
    assert item_schema["additionalProperties"] is False
