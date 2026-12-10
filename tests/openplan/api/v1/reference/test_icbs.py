from unittest.mock import Mock

import azure.functions as func
import pytest
from packaging.version import Version
from pydantic import TypeAdapter, ValidationError

from openplan.api.v1.reference import icbs


def test__get_icbs(mocker):
    # arrange
    expected = {"a": {"name": "A"}, "b": {"name": "B"}}
    mock_read_azure_json_file = mocker.patch(
        "openplan.api.v1.reference.icbs.read_azure_json_file",
        return_value=expected,
    )

    # act
    actual = icbs._get_icbs()

    # assert
    assert actual == expected
    mock_read_azure_json_file.assert_called_once_with("api/icbs.json")


@pytest.mark.parametrize(
    "version, expected",
    [
        (None, ["b", "c"]),
        ("dev", ["b", "c"]),
        ("v1.0.0", ["a", "b"]),
        ("v2.0.0", ["a", "b", "c"]),
        ("v2.3.0", ["b", "c"]),
        (Version("v1.0.0"), ["a", "b"]),
    ],
)
def test_get_icbs(mocker, version, expected):
    # arrange
    mocker.patch(
        "openplan.api.v1.reference.icbs._get_icbs",
        return_value={
            "a": {"name": "A", "valid_from": "v1.0.0", "valid_to": "v2.3.0"},
            "b": {"name": "B", "valid_from": "v1.0.0", "valid_to": None},
            "c": {"name": "C", "valid_from": "v2.0.0", "valid_to": None},
        },
    )

    # act
    actual = icbs.get_icbs(version)

    # assert
    assert list(actual.keys()) == expected


def test_is_valid_icb(mocker):
    # arrange
    mock_get_icbs = mocker.patch(
        "openplan.api.v1.reference.icbs.get_icbs",
        return_value={"a": "A", "b": "B", "c": "C"},
    )

    # act
    actual = [icbs.is_valid_icb(value, "dev") for value in ["a", "b", "c", "d"]]

    # assert
    assert actual == [True, True, True, False]
    assert mock_get_icbs.call_count == 4
    mock_get_icbs.assert_any_call("dev")


def test_validate_icb(mocker):
    # arrange
    mocker.patch(
        "openplan.api.v1.reference.icbs.is_valid_icb",
        side_effect=lambda value, _version: value in ["a", "b", "c"],
    )
    info = Mock()
    info.context = "dev"

    # act & assert
    for value in ["a", "b", "c"]:
        assert icbs.validate_icb(value, info) == value

    with pytest.raises(ValueError):
        icbs.validate_icb("d", info)


def test_IcbCode(mocker):
    # arrange
    icb_code_adapter = TypeAdapter(icbs.IcbCode)
    valid_codes = ["R00", "A0A0A"]
    mocker.patch(
        "openplan.api.v1.reference.icbs.is_valid_icb",
        side_effect=lambda value, _version: value in valid_codes,
    )

    # act & assert
    for value in valid_codes:
        assert icb_code_adapter.validate_python(value) == value
    for invalid in ("b", "AB", "A0A0AA", "r00", "XYZ"):
        with pytest.raises(ValidationError):
            icb_code_adapter.validate_python(invalid)


def test_icb_path_validate(mocker):
    # arrange
    mock_version_validate = mocker.patch(
        "openplan.api.v1.reference.icbs.version_query_validate",
        return_value="dev",
    )
    mock_validate_icb = mocker.patch(
        "openplan.api.v1.reference.icbs.is_valid_icb",
        return_value=True,
    )
    req = Mock()
    req.route_params = {"icb": "R00"}

    # act
    actual = icbs.icb_path_validate(req)

    # assert
    assert actual == ("R00", "dev")
    mock_version_validate.assert_called_once_with(req)
    mock_validate_icb.assert_called_once_with("R00", "dev")


def test_route_icbs(mocker):
    # arrange
    expected = {"a": "A", "b": "B", "c": "C"}
    mock_get_icbs = mocker.patch(
        "openplan.api.v1.reference.icbs.get_icbs",
        return_value=expected,
    )
    mock_version_validate = mocker.patch(
        "openplan.api.v1.reference.icbs.version_query_validate",
        return_value="dev",
    )

    req = func.HttpRequest(
        method="GET",
        url="/api/v1/reference/icbs",
        body=b"",
        params={},
    )

    # act
    resp = icbs.route_icbs(req)

    # assert
    assert resp.status_code == 200
    assert resp.get_body() == b'{"a": "A", "b": "B", "c": "C"}'
    mock_get_icbs.assert_called_once_with("dev")
    mock_version_validate.assert_called_once_with(req)
