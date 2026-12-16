import json
from unittest.mock import Mock

import azure.functions as func
import polars as pl
import pytest

from openplan.api.v1.demographics import (
    DemographicFactorsPath,
    get_demographic_factors,
    route_demographic_factors,
)
from openplan.api.v1.reference.geographies import GeographyPath, GeographyType


@pytest.mark.parametrize(
    "geography_type,geography_code,start_year,end_year",
    [
        ("provider", "R00", 2023, 2024),
        ("local_authority", "E06000000", 2024, 2025),
        ("icb", "R00", 2024, 2047),
    ],
)
def test_DemographicFactorsPath_valid(
    geography_type, geography_code, start_year, end_year
):
    DemographicFactorsPath(
        geography_type=geography_type,
        geography_code=geography_code,
        start_year=start_year,
        end_year=end_year,
        variant="some_variant",
    )


@pytest.mark.parametrize(
    "start_year,end_year",
    [
        (2024, 2023),
        (2025, 2024),
        (2022, 2027),
        (2023, 2023),
        (2023, 2090),
        (2024, 2024),
    ],
)
def test_DemographicFactorsPath_invalid_years(start_year, end_year):
    with pytest.raises(ValueError):
        DemographicFactorsPath(
            geography_type="provider",
            geography_code="R00",
            start_year=start_year,
            end_year=end_year,
            variant="some_variant",
        )


@pytest.mark.parametrize(
    "geography_type,expected_file_path",
    [
        (GeographyType.PROVIDER, "dev/provider/demographics/population/202425/a/b.csv"),
        (
            GeographyType.LOCAL_AUTHORITY,
            "dev/lad23cd/demographics/population/202425/a/b.csv",
        ),
    ],
)
def test_get_demographic_factors(mocker, geography_type, expected_file_path):
    # arrange
    df = pl.DataFrame(
        {
            "sex": [1] * 10 + [2] * 10,
            "age": list(range(10)) * 2,
            "2024": range(1, 21),
            "2047": range(21, 41),
        }
    ).lazy()

    mock_read_azure_csv_file = mocker.patch(
        "openplan.api.v1.demographics.read_azure_csv_file", return_value=df
    )

    # act
    actual = get_demographic_factors(
        "dev", "population", 202425, geography_type, "a", "b", 2024, 2047
    )

    # assert
    mock_read_azure_csv_file.assert_called_once_with(expected_file_path)
    assert actual == {
        "baseline": {
            1: {i: i + 1 for i in range(10)},
            2: {i: i + 11 for i in range(10)},
        },
        "horizon": {
            1: {i: i + 21 for i in range(10)},
            2: {i: i + 31 for i in range(10)},
        },
    }


def test_route_demographic_factors(mocker):
    # arrange
    req = func.HttpRequest(
        method="GET",
        url="",
        body=b"",
        params={"version": "v1.0"},
        route_params={
            "geography_type": "provider",
            "geography_code": "R00",
            "start_year": "2024",
            "end_year": "2047",
            "variant": "migration_category",
        },
    )
    mocker.patch(
        "openplan.api.v1.demographics.get_demographic_factors",
        side_effect=["population", "births"],
    )

    m = Mock()
    m.geography_type = "provider"
    m.geography_code = "R00"

    mock_validate_geography = mocker.patch.object(
        GeographyPath, "model_validate", return_value=m
    )

    # act
    resp = route_demographic_factors(req)

    # assert
    assert resp.status_code == 200
    assert resp.get_body() == b'{"population": "population", "births": "births"}'
    mock_validate_geography.assert_called_once_with(
        {
            "geography_type": "provider",
            "geography_code": "R00",
        },
        context="v1.0",
    )


@pytest.mark.parametrize("geography_code", ["x", "R00"])
def test_route_demographic_factors_invalid_geography_code(mocker, geography_code):
    mocker.patch(
        "openplan.api.v1.reference.geographies.is_valid_provider", return_value=False
    )
    req = func.HttpRequest(
        method="GET",
        url="",
        body=b"",
        params={"version": "v1.0"},
        route_params={
            "geography_type": "provider",
            "geography_code": geography_code,
            "start_year": "2024",
            "end_year": "2047",
            "variant": "migration_category",
        },
    )

    resp = route_demographic_factors(req)

    assert resp.status_code == 400
    assert json.loads(resp.get_body())["details"][0]["field"] == "geography_code"
