import json
import runpy

import azure.functions as func
import polars as pl
import pytest
from azure_functions_openapi import get_openapi_json

from openplan.api.v1 import expat_repat


@pytest.mark.parametrize(
    "reader, geography, filename, expected",
    [
        (
            expat_repat.get_expat_data,
            "R00",
            "expat.parquet",
            {"fyear": [202324, 202425], "count": [10, 20]},
        ),
        (
            expat_repat.get_repat_nonlocal_data,
            "R00",
            "repat_nonlocal.parquet",
            {
                "fyear": [202425, 202324],
                "icb": ["I01", "I01"],
                "is_main_icb": [True, True],
                "count": [20, 10],
                "pcnt": [0.2, 0.1],
            },
        ),
        (
            expat_repat.get_repat_local_data,
            "I01",
            "repat_local.parquet",
            {
                "fyear": [202425, 202324],
                "provider": ["R00", "R00"],
                "icb": ["I01", "I01"],
                "count": [20, 10],
                "pcnt": [0.2, 0.1],
            },
        ),
    ],
)
def test_read_data_filters_and_selects(mocker, reader, geography, filename, expected):
    # arrange
    data = pl.DataFrame(
        {
            "provider": ["R00", "R00", "R01", "R00", "R00", "R00"],
            "icb": ["I01", "I01", "I02", "I01", "I01", "I01"],
            "activity_type": ["ip", "ip", "ip", "op", "ip", "ip"],
            "group": [
                "elective",
                "elective",
                "elective",
                "elective",
                "other",
                "elective",
            ],
            "tretspef": ["100", "100", "100", "100", "100", "200"],
            "fyear": [202425, 202324, 202425, 202425, 202425, 202425],
            "is_main_icb": [True] * 6,
            "count": [20, 10, 30, 40, 50, 60],
            "pcnt": [0.2, 0.1, 0.3, 0.4, 0.5, 0.6],
            "unused": [1] * 6,
        }
    ).lazy()
    read_parquet = mocker.patch.object(
        expat_repat, "read_azure_parquet_file", return_value=data
    )

    # act
    actual = reader("v1.0", geography, "ip", "elective", "100")

    # assert
    assert actual.to_dict(as_series=False) == expected
    read_parquet.assert_called_once_with(f"v1.0/provider/{filename}")


def test_local_trend_and_year_filter_correctly():
    # arrange
    local = pl.DataFrame(
        {
            "provider": ["R00", "R01", "R00"],
            "icb": ["I01", "I02", "I01"],
            "fyear": [202425, 202425, 202324],
            "count": [20, 30, 10],
            "pcnt": [0.2, 0.3, 0.1],
        }
    )

    # act
    trend = expat_repat.get_repat_local_trend(local, "R00")
    fyear = expat_repat.get_repat_local_fyear(local, 202425)
    missing = expat_repat.get_repat_local_fyear(local, 202526)

    # assert
    assert list(trend.items()) == [(202324, 0.1), (202425, 0.2)]
    assert fyear == {
        "I01": {"count": 20, "pcnt": 0.2},
        "I02": {"count": 30, "pcnt": 0.3},
    }
    assert missing == {}


def test_nonlocal_trend_and_year_apply_threshold_and_exclude_main_icb():
    # arrange
    nonlocal_data = pl.DataFrame(
        {
            "fyear": [202425, 202425, 202425, 202425, 202324, 202324],
            "icb": ["MAIN", "LOW", "EDGE", "HIGH", "OLD", "MAIN"],
            "is_main_icb": [True, False, False, False, False, True],
            "count": [100, 9, 10, 20, 5, 100],
            "pcnt": [0.9, 0.1, 0.2, 0.3, 0.4, 0.8],
        }
    )

    # act
    trend = expat_repat.get_repat_nonlocal_trend(nonlocal_data)
    fyear = expat_repat.get_repat_nonlocal_fyear(nonlocal_data, 202425)
    missing = expat_repat.get_repat_nonlocal_fyear(nonlocal_data, 202526)

    # assert
    assert list(trend) == [202324, 202425]
    assert trend[202324] == {"count": 5, "pcnt": 0.4}
    assert trend[202425]["count"] == 39
    assert trend[202425]["pcnt"] == pytest.approx(0.6)
    assert fyear == {"EDGE": 0.2, "HIGH": 0.3}
    assert missing == {}


def test_get_expat_repat_data_combines_data_from_main_icb(mocker):
    # arrange
    get_expat = mocker.patch.object(
        expat_repat,
        "get_expat_data",
        return_value=pl.DataFrame({"fyear": [202324, 202425], "count": [4, 8]}),
    )
    get_nonlocal = mocker.patch.object(
        expat_repat,
        "get_repat_nonlocal_data",
        return_value=pl.DataFrame(
            {
                "fyear": [202425, 202425, 202324],
                "icb": ["MAIN", "OTHER", "OTHER"],
                "is_main_icb": [True, False, False],
                "count": [50, 10, 5],
                "pcnt": [0.5, 0.2, 0.1],
            }
        ),
    )
    get_local = mocker.patch.object(
        expat_repat,
        "get_repat_local_data",
        return_value=pl.DataFrame(
            {
                "fyear": [202324, 202425],
                "provider": ["R00", "R00"],
                "icb": ["MAIN", "MAIN"],
                "count": [10, 20],
                "pcnt": [0.1, 0.2],
            }
        ),
    )

    # act
    actual = expat_repat.get_expat_repat_data(
        "v1.0", "R00", 202425, "ip", "elective", "100"
    )

    # assert
    assert actual == {
        "expat": {"trend": {202324: 4, 202425: 8}},
        "repat": {
            "local": {
                "trend": {202324: 0.1, 202425: 0.2},
                "fyear": {"MAIN": {"count": 20, "pcnt": 0.2}},
            },
            "nonlocal": {
                "trend": {
                    202324: {"count": 5, "pcnt": 0.1},
                    202425: {"count": 10, "pcnt": 0.2},
                },
                "fyear": {"OTHER": 0.2},
            },
        },
    }
    get_expat.assert_called_once_with("v1.0", "R00", "ip", "elective", "100")
    get_nonlocal.assert_called_once_with("v1.0", "R00", "ip", "elective", "100")
    get_local.assert_called_once_with("v1.0", "MAIN", "ip", "elective", "100")


@pytest.mark.parametrize(
    "route, route_params, activity_type, group, tretspef",
    [
        (
            expat_repat.route_expat_repat_ip,
            {"group": "elective", "tretspef": "100"},
            "ip",
            "elective",
            "100",
        ),
        (expat_repat.route_expat_repat_op, {"tretspef": "200"}, "op", "", "200"),
        (
            expat_repat.route_expat_repat_aae,
            {"group": "walk-in"},
            "aae",
            "walk-in",
            "Other",
        ),
    ],
)
def test_routes_validate_and_return_json(
    mocker, route, route_params, activity_type, group, tretspef
):
    # arrange
    provider_validate = mocker.patch(
        "openplan.api.v1.reference.geographies.is_valid_provider", return_value=True
    )
    data = {
        "expat": {"trend": {202425: 10}},
        "repat": {
            "local": {"trend": {}, "fyear": {}},
            "nonlocal": {"trend": {}, "fyear": {}},
        },
    }
    get_data = mocker.patch.object(
        expat_repat, "get_expat_repat_data", return_value=data
    )
    req = func.HttpRequest(
        method="GET",
        url="/api/v1/expat_repat",
        body=b"",
        params={"version": "v1.0"},
        route_params={"provider": "R00", "fyear": "202425", **route_params},
    )

    # act
    response = route(req)

    # assert
    assert response.status_code == 200
    assert response.mimetype == "application/json"
    assert json.loads(response.get_body()) == {
        "expat": {"trend": {"202425": 10}},
        "repat": data["repat"],
    }
    provider_validate.assert_called_once_with("R00", "v1.0")
    get_data.assert_called_once_with(
        "v1.0", "R00", 202425, activity_type, group, tretspef
    )


@pytest.mark.parametrize(
    "params, route_params, invalid_field",
    [
        ({}, {"provider": "bad"}, "provider"),
        ({}, {"fyear": "202426"}, "fyear"),
        ({"version": "invalid"}, {}, "version"),
    ],
)
def test_route_invalid_parameters_return_400(
    mocker, params, route_params, invalid_field
):
    # arrange
    mocker.patch(
        "openplan.api.v1.reference.geographies.is_valid_provider", return_value=True
    )
    get_data = mocker.patch.object(expat_repat, "get_expat_repat_data")
    req = func.HttpRequest(
        method="GET",
        url="/api/v1/expat_repat",
        body=b"",
        params=params,
        route_params={
            "provider": "R00",
            "fyear": "202425",
            "group": "elective",
            "tretspef": "100",
            **route_params,
        },
    )

    # act
    response = expat_repat.route_expat_repat_ip(req)

    # assert
    assert response.status_code == 400
    body = json.loads(response.get_body())
    assert body["error"] == "Invalid request parameters"
    assert any(detail["field"] == invalid_field for detail in body["details"])
    get_data.assert_not_called()


def test_all_routes_are_registered():
    # arrange
    app = runpy.run_path("function_app.py")["app"]

    # act
    spec = json.loads(
        get_openapi_json(
            title="OpenPlan API", openapi_version="3.2.0", app=app, route_prefix=""
        )
    )

    # assert
    assert (
        "get"
        in spec["paths"]["/v1/expat_repat/{provider}/{fyear}/ip/{group}/{tretspef}"]
    )
    assert "get" in spec["paths"]["/v1/expat_repat/{provider}/{fyear}/op/{tretspef}"]
    assert "get" in spec["paths"]["/v1/expat_repat/{provider}/{fyear}/aae/{group}"]
