from unittest.mock import Mock

import azure.functions as func
import pytest
from packaging.version import Version
from pydantic import TypeAdapter, ValidationError

from openplan.api.v1.reference import local_authorities


def test__get_local_authorities(mocker):
    # arrange
    v = {"a": "A", "b": "B"}
    mock_read_azure_json_file = mocker.patch(
        "openplan.api.v1.reference.local_authorities.read_azure_json_file",
        return_value=v,
    )

    # act
    actual = local_authorities._get_local_authorities()

    # assert
    assert actual == v
    mock_read_azure_json_file.assert_called_once_with("api/local_authorities.json")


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
def test_get_local_authorities(mocker, version, expected):
    # arrange
    mocker.patch(
        "openplan.api.v1.reference.local_authorities._get_local_authorities",
        return_value={
            "a": {"name": "A", "valid_from": "v1.0.0", "valid_to": "v2.3.0"},
            "b": {"name": "B", "valid_from": "v1.0.0", "valid_to": None},
            "c": {"name": "C", "valid_from": "v2.0.0", "valid_to": None},
        },
    )

    # act
    actual = local_authorities.get_local_authorities(version)

    # assert
    assert list(actual.keys()) == expected


def test_is_valid_local_authority(mocker):
    # arrange
    mock_get_local_authorities = mocker.patch(
        "openplan.api.v1.reference.local_authorities.get_local_authorities",
        return_value=["a", "b", "c"],
    )

    # act
    actual = [
        local_authorities.is_valid_local_authority(v, "dev")
        for v in ["a", "b", "c", "d"]
    ]

    # assert
    assert actual == [True, True, True, False]
    assert mock_get_local_authorities.call_count == 4
    mock_get_local_authorities.assert_any_call("dev")


def test_validate_local_authority(mocker):
    # arrange
    mocker.patch(
        "openplan.api.v1.reference.local_authorities.is_valid_local_authority",
        side_effect=lambda value, _info: value in ["a", "b", "c"],
    )
    info = Mock()
    info.context = "dev"

    # act & assert
    for value in ["a", "b", "c"]:
        assert local_authorities.validate_local_authority(value, info) == value

    with pytest.raises(ValueError):
        local_authorities.validate_local_authority("d", info)


def test_local_authorityCode(mocker):
    # arrange
    local_authority_code_adapter = TypeAdapter(local_authorities.LocalAuthorityCode)
    valid_codes = ["E06000000", "E07000001", "E08000002", "E09000003"]
    mocker.patch(
        "openplan.api.v1.reference.local_authorities.is_valid_local_authority",
        side_effect=lambda value, _info: value in valid_codes,
    )
    # act & assert
    for i in valid_codes:
        assert local_authority_code_adapter.validate_python(i) == i
    for invalid in ("b", "E05000004", "E10000005", "E0600006", "W06000007"):
        with pytest.raises(ValidationError):
            local_authority_code_adapter.validate_python(invalid)


def test_local_authority_path_validate(mocker):
    # arrange
    mock_version_validate = mocker.patch(
        "openplan.api.v1.reference.local_authorities.version_query_validate",
        return_value="dev",
    )
    mock_validate_local_authority = mocker.patch(
        "openplan.api.v1.reference.local_authorities.is_valid_local_authority",
        return_value=True,
    )
    req = Mock()
    req.route_params = {"local_authority": "E06000000"}

    # act
    actual = local_authorities.local_authority_path_validate(req)

    # assert
    assert actual == ("E06000000", "dev")
    mock_version_validate.assert_called_once_with(req)
    mock_validate_local_authority.assert_called_once_with("E06000000", "dev")


def test_route_local_authorities(mocker):
    # arrange
    mock_get_local_authorities = mocker.patch(
        "openplan.api.v1.reference.local_authorities.get_local_authorities",
        return_value=["a", "b", "c"],
    )
    mock_version_validate = mocker.patch(
        "openplan.api.v1.reference.local_authorities.version_query_validate",
        return_value="dev",
    )

    req = func.HttpRequest(
        method="GET", url="/api/v1/reference/local_authorities", body=b"", params={}
    )

    # act
    resp = local_authorities.route_local_authorities(req)

    # assert
    assert resp.status_code == 200
    assert resp.get_body() == b'["a", "b", "c"]'
    mock_get_local_authorities.assert_called_once_with("dev")
    mock_version_validate.assert_called_once_with(req)
