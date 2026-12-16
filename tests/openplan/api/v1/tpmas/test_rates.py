import azure.functions as func
import polars as pl
import pytest

from openplan.api.v1.tpmas import rates


@pytest.mark.parametrize(
    "provider, expected",
    [
        (
            "A",
            [
                {"fyear": "202324", "denominator": 1, "rate": 0.1},
                {"fyear": "202425", "denominator": 2, "rate": 0.2},
            ],
        ),
        (
            "B",
            [
                {"fyear": "202324", "denominator": 3, "rate": 0.3},
                {"fyear": "202425", "denominator": 4, "rate": 0.4},
            ],
        ),
    ],
)
def test_get_tpma_rates_for_provider(mocker, provider, expected):
    # arrange
    df = pl.DataFrame(
        {
            "provider": ["A", "A", "B", "B", "C", "C"],
            "fyear": [202324, 202425, 202324, 202425, 202324, 202425],
            "denominator": [1, 2, 3, 4, 5, 6],
            "std_rate": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6],
            "other_column": [5, 6, 7, 8, 9, 10],
            "tpma_code": ["tpma1", "tpma1", "tpma1", "tpma1", "tpma2", "tpma2"],
        }
    ).lazy()

    mock_read_azure_parquet_file = mocker.patch(
        "openplan.api.v1.tpmas.rates.read_azure_parquet_file", return_value=df
    )

    # act
    actual = rates.get_tpma_rates_for_geography("v1", "provider", provider, "tpma1")

    # assert
    mock_read_azure_parquet_file.assert_called_once_with("v1/provider/rates.parquet")

    assert actual == expected


@pytest.mark.parametrize(
    "fyear, expected",
    [
        (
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
            ],
        ),
        (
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
            ],
        ),
    ],
)
def test_get_tpma_rates_for_fyear(mocker, fyear, expected):
    # arrange
    df = pl.DataFrame(
        {
            "provider": ["A", "A", "B", "B", "C", "C"],
            "fyear": [202324, 202425, 202324, 202425, 202324, 202425],
            "denominator": [1, 2, 3, 4, 5, 6],
            "std_rate": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6],
            "other_column": [5, 6, 7, 8, 9, 10],
            "tpma_code": ["tpma1", "tpma1", "tpma1", "tpma1", "tpma2", "tpma2"],
        }
    ).lazy()

    mock_read_azure_parquet_file = mocker.patch(
        "openplan.api.v1.tpmas.rates.read_azure_parquet_file", return_value=df
    )

    # act
    actual = rates.get_tpma_rates_for_fyear("v1", "provider", fyear, "tpma1")

    # assert
    mock_read_azure_parquet_file.assert_called_once_with("v1/provider/rates.parquet")

    assert actual == expected


def test_route_tpma_rates_for_provider(mocker):
    # arrange
    provider, tpma = "R00", "IP-AA-001"
    mock_provider_path_validate = mocker.patch(
        "openplan.api.v1.tpmas.rates.provider_path_validate",
        return_value=(provider, "dev"),
    )
    mock_tpma_path_validate = mocker.patch(
        "openplan.api.v1.tpmas.rates.tpma_path_validate",
        return_value=(tpma, "dev"),
    )
    mock_get_tpma_rates_for_geography = mocker.patch(
        "openplan.api.v1.tpmas.rates.get_tpma_rates_for_geography",
        return_value=[{"fyear": "202425", "denominator": 1, "rate": 0.1}],
    )

    req = func.HttpRequest(
        method="GET",
        url=f"/api/v1/tpmas/provider/provider={provider}/{tpma}",
        body=b"",
        params={},
    )

    # act
    resp = rates.route_tpma_rates_for_provider(req)

    # assert
    assert resp.status_code == 200
    assert resp.get_body() == b'[{"fyear": "202425", "denominator": 1, "rate": 0.1}]'
    mock_get_tpma_rates_for_geography.assert_called_once_with(
        "dev", "provider", provider, tpma
    )
    mock_provider_path_validate.assert_called_once_with(req)
    mock_tpma_path_validate.assert_called_once_with(req)


def test_route_tpma_rates_for_fyear(mocker):
    # arrange
    fyear, tpma = "202425", "IP-AA-001"
    mock_financial_year_path_validate = mocker.patch(
        "openplan.api.v1.tpmas.rates.financial_year_path_validate",
        return_value="202425",
    )
    mock_tpma_path_validate = mocker.patch(
        "openplan.api.v1.tpmas.rates.tpma_path_validate",
        return_value=(tpma, "dev"),
    )
    mock_get_tpma_rates_for_fyear = mocker.patch(
        "openplan.api.v1.tpmas.rates.get_tpma_rates_for_fyear",
        return_value=[{"provider": "R00", "denominator": 1, "rate": 0.1}],
    )

    req = func.HttpRequest(
        method="GET",
        url=f"/api/v1/tpmas/provider/fyear={fyear}/{tpma}",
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
    mock_financial_year_path_validate.assert_called_once_with(req)
    mock_tpma_path_validate.assert_called_once_with(req)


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
