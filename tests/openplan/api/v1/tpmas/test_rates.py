from unittest.mock import Mock

import azure.functions as func
import polars as pl
import pytest

from openplan.api.v1.reference.geographies import GeographyType
from openplan.api.v1.tpmas import rates


@pytest.mark.parametrize(
    "geography_type, geography_code, validator",
    [
        (
            "provider",
            "R00",
            "openplan.api.v1.reference.geographies.is_valid_provider",
        ),
        (
            "local_authority",
            "E06000001",
            "openplan.api.v1.reference.geographies.is_valid_local_authority",
        ),
        ("icb", "R00", "openplan.api.v1.reference.geographies.is_valid_icb"),
    ],
)
def test_tpma_geography_path_validate(
    mocker, geography_type, geography_code, validator
):
    mock_version_query_validate = mocker.patch(
        "openplan.api.v1.tpmas.rates.version_query_validate",
        return_value="dev",
    )
    mock_validate_geography = mocker.patch(validator, return_value=True)
    mock_validate_tpma = mocker.patch(
        "openplan.api.v1.tpmas.is_valid_tpma",
        return_value=True,
    )
    req = Mock(
        route_params={
            "geography_type": geography_type,
            "geography_code": geography_code,
            "tpma": "IP-AA-001",
        }
    )

    path, version = rates.tpma_geography_path_validate(req)

    assert path.geography_type == GeographyType(geography_type)
    assert path.geography_code == geography_code
    assert path.tpma == "IP-AA-001"
    assert version == "dev"
    mock_version_query_validate.assert_called_once_with(req)
    mock_validate_geography.assert_called_once_with(geography_code, "dev")
    mock_validate_tpma.assert_called_once_with("IP-AA-001", "dev")


@pytest.mark.parametrize("geography_type", ["provider", "local_authority", "icb"])
def test_tpma_geography_fyear_path_validate(mocker, geography_type):
    mock_version_query_validate = mocker.patch(
        "openplan.api.v1.tpmas.rates.version_query_validate",
        return_value="dev",
    )
    mock_validate_tpma = mocker.patch(
        "openplan.api.v1.tpmas.is_valid_tpma",
        return_value=True,
    )
    req = Mock(
        route_params={
            "geography_type": geography_type,
            "fyear": "202425",
            "tpma": "IP-AA-001",
        }
    )

    path, version = rates.tpma_geography_fyear_path_validate(req)

    assert path.geography_type == GeographyType(geography_type)
    assert path.fyear == "202425"
    assert path.tpma == "IP-AA-001"
    assert version == "dev"
    mock_version_query_validate.assert_called_once_with(req)
    mock_validate_tpma.assert_called_once_with("IP-AA-001", "dev")


@pytest.mark.parametrize(
    "geography_type, geography_code, expected_data, expected_file",
    [
        (
            GeographyType.PROVIDER,
            "A",
            [
                {"fyear": "202324", "denominator": 1, "rate": 0.1},
                {"fyear": "202425", "denominator": 2, "rate": 0.2},
            ],
            "v1/provider/rates.parquet",
        ),
        (
            GeographyType.PROVIDER,
            "B",
            [
                {"fyear": "202324", "denominator": 3, "rate": 0.3},
                {"fyear": "202425", "denominator": 4, "rate": 0.4},
            ],
            "v1/provider/rates.parquet",
        ),
        (
            GeographyType.LOCAL_AUTHORITY,
            "G",
            [
                {"fyear": "202324", "denominator": 5, "rate": 0.5},
                {"fyear": "202425", "denominator": 6, "rate": 0.6},
            ],
            "v1/lad23cd/rates.parquet",
        ),
    ],
)
def test_get_tpma_rates_for_geography(
    mocker, geography_type, geography_code, expected_data, expected_file
):
    # arrange
    df = pl.DataFrame(
        {
            "provider": ["A", "A", "B", "B", "C", "C", "D", "D"],
            "lad23cd": ["E", "E", "F", "F", "G", "G", "H", "H"],
            "fyear": [202324, 202425, 202324, 202425, 202324, 202425, 202324, 202425],
            "denominator": [1, 2, 3, 4, 5, 6, 7, 8],
            "std_rate": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8],
            "other_column": [5, 6, 7, 8, 9, 10, 11, 12],
            "tpma_code": [
                "tpma1",
                "tpma1",
                "tpma1",
                "tpma1",
                "tpma1",
                "tpma1",
                "tpma2",
                "tpma2",
            ],
        }
    ).lazy()

    mock_read_azure_parquet_file = mocker.patch(
        "openplan.api.v1.tpmas.rates.read_azure_parquet_file", return_value=df
    )

    # act
    actual = rates.get_tpma_rates_for_geography(
        "v1", geography_type, geography_code, "tpma1"
    )

    # assert
    mock_read_azure_parquet_file.assert_called_once_with(expected_file)

    assert actual == expected_data


@pytest.mark.parametrize(
    "geography_type, fyear, expected_data, expected_file",
    [
        (
            GeographyType.PROVIDER,
            202324,
            [
                {
                    "provider": "A",
                    "denominator": 1,
                    "rate": 0.1,
                },
                {
                    "provider": "B",
                    "denominator": 3,
                    "rate": 0.3,
                },
                {
                    "provider": "C",
                    "denominator": 5,
                    "rate": 0.5,
                },
            ],
            "v1/provider/rates.parquet",
        ),
        (
            GeographyType.PROVIDER,
            202425,
            [
                {
                    "provider": "A",
                    "denominator": 2,
                    "rate": 0.2,
                },
                {
                    "provider": "B",
                    "denominator": 4,
                    "rate": 0.4,
                },
                {
                    "provider": "C",
                    "denominator": 6,
                    "rate": 0.6,
                },
            ],
            "v1/provider/rates.parquet",
        ),
        (
            GeographyType.LOCAL_AUTHORITY,
            202425,
            [
                {
                    "lad23cd": "E",
                    "denominator": 2,
                    "rate": 0.2,
                },
                {
                    "lad23cd": "F",
                    "denominator": 4,
                    "rate": 0.4,
                },
                {
                    "lad23cd": "G",
                    "denominator": 6,
                    "rate": 0.6,
                },
            ],
            "v1/lad23cd/rates.parquet",
        ),
    ],
)
def test_get_tpma_rates_for_fyear(
    mocker, geography_type, fyear, expected_data, expected_file
):
    # arrange
    df = pl.DataFrame(
        {
            "provider": ["A", "A", "B", "B", "C", "C", "D", "D"],
            "lad23cd": ["E", "E", "F", "F", "G", "G", "H", "H"],
            "fyear": [
                202324,
                202425,
                202324,
                202425,
                202324,
                202425,
                202324,
                202425,
            ],
            "denominator": [1, 2, 3, 4, 5, 6, 7, 8],
            "std_rate": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8],
            "other_column": [5, 6, 7, 8, 9, 10, 11, 12],
            "tpma_code": [
                "tpma1",
                "tpma1",
                "tpma1",
                "tpma1",
                "tpma1",
                "tpma1",
                "tpma2",
                "tpma2",
            ],
        }
    ).lazy()

    mock_read_azure_parquet_file = mocker.patch(
        "openplan.api.v1.tpmas.rates.read_azure_parquet_file", return_value=df
    )

    # act
    actual = rates.get_tpma_rates_for_fyear("v1", geography_type, fyear, "tpma1")

    # assert
    mock_read_azure_parquet_file.assert_called_once_with(expected_file)

    assert actual == expected_data


def test_route_tpma_rates_for_geography(mocker):
    # arrange
    provider, tpma = "R00", "IP-AA-001"
    mock_path = Mock(
        geography_type=GeographyType.PROVIDER,
        geography_code=provider,
        tpma=tpma,
    )
    mock_tpma_geography_path_validate = mocker.patch(
        "openplan.api.v1.tpmas.rates.tpma_geography_path_validate",
        return_value=(mock_path, "dev"),
    )
    mock_get_tpma_rates_for_geography = mocker.patch(
        "openplan.api.v1.tpmas.rates.get_tpma_rates_for_geography",
        return_value=[{"fyear": "202425", "denominator": 1, "rate": 0.1}],
    )

    req = func.HttpRequest(
        method="GET",
        url=f"/api/v1/tpmas/rates/by_geography/provider/{provider}/{tpma}",
        body=b"",
        params={},
    )

    # act
    resp = rates.route_tpma_rates_for_geography(req)

    # assert
    assert resp.status_code == 200
    assert resp.get_body() == b'[{"fyear": "202425", "denominator": 1, "rate": 0.1}]'
    mock_get_tpma_rates_for_geography.assert_called_once_with(
        "dev", "provider", provider, tpma
    )
    mock_tpma_geography_path_validate.assert_called_once_with(req)


def test_route_tpma_rates_for_fyear(mocker):
    # arrange
    fyear, tpma = "202425", "IP-AA-001"
    mock_path = Mock(
        geography_type=GeographyType.PROVIDER,
        fyear=fyear,
        tpma=tpma,
    )
    mock_tpma_geography_fyear_path_validate = mocker.patch(
        "openplan.api.v1.tpmas.rates.tpma_geography_fyear_path_validate",
        return_value=(mock_path, "dev"),
    )
    mock_get_tpma_rates_for_fyear = mocker.patch(
        "openplan.api.v1.tpmas.rates.get_tpma_rates_for_fyear",
        return_value=[{"provider": "R00", "denominator": 1, "rate": 0.1}],
    )

    req = func.HttpRequest(
        method="GET",
        url=f"/api/v1/tpmas/rates/provider/by_fyear/{fyear}/{tpma}",
        body=b"",
        params={},
    )

    # act
    resp = rates.route_tpma_rates_for_fyear(req)

    # assert
    assert resp.status_code == 200
    assert resp.get_body() == b'[{"provider": "R00", "denominator": 1, "rate": 0.1}]'
    mock_get_tpma_rates_for_fyear.assert_called_once_with(
        "dev", "provider", int(fyear), tpma
    )
    mock_tpma_geography_fyear_path_validate.assert_called_once_with(req)


@pytest.mark.parametrize(
    "record, expected_model",
    [
        (
            {"provider": "R00", "rate": 0.1, "denominator": 1},
            rates.RatesByProvider,
        ),
        (
            {"icb": "E54000001", "rate": 0.2, "denominator": 2},
            rates.RatesByICB,
        ),
        (
            {"lad23cd": "E06000001", "rate": 0.3, "denominator": 3},
            rates.RatesByLAD,
        ),
    ],
)
def test_rates_by_geography_schema(record, expected_model):
    schema = rates.RatesByGeographyResponse

    assert schema["type"] == "array"
    assert schema["items"]["anyOf"] == [
        {"$ref": f"#/$defs/{rates.RatesByProvider.__name__}"},
        {"$ref": f"#/$defs/{rates.RatesByICB.__name__}"},
        {"$ref": f"#/$defs/{rates.RatesByLAD.__name__}"},
    ]
    assert set(schema["$defs"][expected_model.__name__]["properties"]) == set(record)
    assert expected_model.model_validate(record).model_dump() == record


def test_rates_by_fyear_schema():
    schema = rates.RatesByFyearResponse

    assert schema["type"] == "array"
    item_schema = schema["$defs"][rates.RateByFyear.__name__]
    assert set(item_schema["properties"]) == {"rate", "denominator", "fyear"}
    assert item_schema["properties"]["fyear"]["type"] == "string"
    assert item_schema["additionalProperties"] is False
