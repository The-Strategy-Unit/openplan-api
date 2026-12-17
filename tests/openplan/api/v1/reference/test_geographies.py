from unittest.mock import Mock, patch

import azure.functions as func
import pytest
from packaging.version import Version
from pydantic import TypeAdapter, ValidationError

from openplan.api.v1.reference import geographies
from openplan.api.v1.reference.geographies import (
    GeographyPath,
    GeographyType,
    geography_path_validate,
    geography_type_path_validate,
    get_geographies,
    route_geographies,
)


@pytest.mark.parametrize(
    "geography_type,geography_code,validator",
    [
        (
            "provider",
            "R00",
            "openplan.api.v1.reference.geographies.is_valid_provider",
        ),
        (
            "local_authority",
            "E06000000",
            "openplan.api.v1.reference.geographies.is_valid_local_authority",
        ),
        ("icb", "R00", "openplan.api.v1.reference.geographies.is_valid_icb"),
    ],
)
def test_GeographyPath_invalid_code(geography_type, geography_code, validator):
    with (
        patch(validator, return_value=False),
        pytest.raises(ValidationError) as exc_info,
    ):
        GeographyPath.model_validate(
            {
                "geography_type": geography_type,
                "geography_code": geography_code,
            },
            context="dev",
        )

    assert exc_info.value.errors()[0]["loc"] == ("geography_code",)


def test_GeographyPath_invalid_type():
    with pytest.raises(ValidationError) as exc_info:
        GeographyPath.model_validate(
            {"geography_type": "invalid", "geography_code": "R00"}
        )

    assert [error["loc"] for error in exc_info.value.errors()] == [("geography_type",)]


@pytest.mark.parametrize(
    "geography_type,geography_code,validator",
    [
        (
            "provider",
            "R00",
            "openplan.api.v1.reference.geographies.is_valid_provider",
        ),
        (
            "local_authority",
            "E06000000",
            "openplan.api.v1.reference.geographies.is_valid_local_authority",
        ),
        ("icb", "R00", "openplan.api.v1.reference.geographies.is_valid_icb"),
    ],
)
def test_geography_path_validate(mocker, geography_type, geography_code, validator):
    mock_version_query_validate = mocker.patch(
        "openplan.api.v1.reference.geographies.version_query_validate",
        return_value="dev",
    )
    mock_validate_geography = mocker.patch(validator, return_value=True)
    req = Mock(
        route_params={
            "geography_type": geography_type,
            "geography_code": geography_code,
        }
    )

    actual = geography_path_validate(req)

    assert actual == (GeographyType(geography_type), geography_code, "dev")
    mock_version_query_validate.assert_called_once_with(req)
    mock_validate_geography.assert_called_once_with(geography_code, "dev")


@pytest.mark.parametrize(
    "geography_type, filename",
    [
        (GeographyType.PROVIDER, "provider"),
        (GeographyType.ICB, "icb"),
        (GeographyType.LOCAL_AUTHORITY, "local_authority"),
    ],
)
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
def test_get_geographies(mocker, geography_type, filename, version, expected):
    # arrange
    geographies: dict[str, dict[str, str | None]] = {
        "a": {"name": "A", "valid_from": "v1.0.0", "valid_to": "v2.3.0"},
        "b": {"name": "B", "valid_from": "v1.0.0", "valid_to": None},
        "c": {"name": "C", "valid_from": "v2.0.0", "valid_to": None},
    }
    mock_read = mocker.patch(
        "openplan.api.v1.reference.geographies.read_azure_json_file",
        return_value=geographies,
    )

    # act
    actual = get_geographies(geography_type, version)

    # assert
    assert list(actual.keys()) == expected
    mock_read.assert_called_once_with(f"api/{filename}.json")


def test_get_geographies_replaces_missing_names_with_empty_strings(mocker):
    mocker.patch(
        "openplan.api.v1.reference.geographies.read_azure_json_file",
        return_value={
            "active": {"name": None, "valid_from": "v1.0.0", "valid_to": None},
            "inactive": {
                "name": "Inactive",
                "valid_from": "v1.0.0",
                "valid_to": "v2.0.0",
            },
        },
    )

    actual = get_geographies(GeographyType.PROVIDER)

    assert actual == {"active": ""}


@pytest.mark.parametrize(
    "geography_type, filepath",
    [
        (GeographyType.PROVIDER, "provider"),
        (GeographyType.LOCAL_AUTHORITY, "lad23cd"),
        (GeographyType.ICB, "icb"),
    ],
)
def test_geography_type_filepath(geography_type, filepath):
    assert geography_type.filepath == filepath


@pytest.mark.parametrize("geography_type", list(GeographyType))
def test_geography_type_path_validate(mocker, geography_type):
    mock_version = mocker.patch(
        "openplan.api.v1.reference.geographies.version_query_validate",
        return_value="dev",
    )
    req = Mock(route_params={"geography_type": geography_type.value})

    assert geography_type_path_validate(req) == (geography_type, "dev")
    mock_version.assert_called_once_with(req)


@pytest.mark.parametrize("geography_type", list(GeographyType))
def test_route_geographies(mocker, geography_type):
    mock_read = mocker.patch(
        "openplan.api.v1.reference.geographies.read_azure_json_file",
        return_value={"a": {"name": "A", "valid_from": "v1.0.0", "valid_to": None}},
    )
    req = func.HttpRequest(
        method="GET",
        url=f"/api/v1/reference/geographies/{geography_type.value}",
        body=b"",
        params={"version": "dev"},
        route_params={"geography_type": geography_type.value},
    )

    resp = route_geographies(req)

    assert resp.status_code == 200
    assert resp.get_body() == b'{"a": "A"}'
    assert mock_read.call_count == 1


def test_route_geographies_rejects_invalid_geography_type(mocker):
    mock_read = mocker.patch(
        "openplan.api.v1.reference.geographies.read_azure_json_file"
    )
    req = func.HttpRequest(
        method="GET",
        url="/api/v1/reference/geographies/invalid",
        body=b"",
        params={"version": "dev"},
        route_params={"geography_type": "invalid"},
    )

    resp = route_geographies(req)

    assert resp.status_code == 400
    mock_read.assert_not_called()


@pytest.mark.parametrize(
    "validator, geography_type",
    [
        (geographies.is_valid_provider, GeographyType.PROVIDER),
        (geographies.is_valid_icb, GeographyType.ICB),
        (geographies.is_valid_local_authority, GeographyType.LOCAL_AUTHORITY),
    ],
)
def test_is_valid_geography_code(mocker, validator, geography_type):
    mock_get_geographies = mocker.patch(
        "openplan.api.v1.reference.geographies.get_geographies",
        return_value={"a": "A", "b": "B", "c": "C"},
    )

    assert [validator(value, "dev") for value in ["a", "b", "c", "d"]] == [
        True,
        True,
        True,
        False,
    ]
    assert mock_get_geographies.call_count == 4
    mock_get_geographies.assert_called_with(geography_type, "dev")


@pytest.mark.parametrize(
    "validator, checker",
    [
        (geographies.validate_provider, "is_valid_provider"),
        (geographies.validate_icb, "is_valid_icb"),
        (geographies.validate_local_authority, "is_valid_local_authority"),
    ],
)
def test_validate_geography_code(mocker, validator, checker):
    mocker.patch(
        f"openplan.api.v1.reference.geographies.{checker}",
        side_effect=lambda value, _version: value in ["a", "b", "c"],
    )
    info = Mock(context="dev")

    for value in ["a", "b", "c"]:
        assert validator(value, info) == value
    with pytest.raises(ValueError):
        validator("d", info)


@pytest.mark.parametrize(
    "code_type, checker, valid_codes, invalid_codes",
    [
        (
            geographies.ProviderCode,
            "is_valid_provider",
            ["R00", "A0A0A"],
            ["b", "R01", "A0A0AA"],
        ),
        (
            geographies.IcbCode,
            "is_valid_icb",
            ["R00", "A0A0A"],
            ["b", "AB", "A0A0AA", "r00", "XYZ"],
        ),
        (
            geographies.LocalAuthorityCode,
            "is_valid_local_authority",
            ["E06000000", "E07000001", "E08000002", "E09000003"],
            ["b", "E05000004", "E10000005", "E0600006", "W06000007"],
        ),
    ],
)
def test_geography_code(mocker, code_type, checker, valid_codes, invalid_codes):
    mocker.patch(
        f"openplan.api.v1.reference.geographies.{checker}",
        side_effect=lambda value, _version: value in valid_codes,
    )
    adapter = TypeAdapter(code_type)

    for value in valid_codes:
        assert adapter.validate_python(value) == value
    for value in invalid_codes:
        with pytest.raises(ValidationError):
            adapter.validate_python(value)


@pytest.mark.parametrize(
    "validator, checker, path_key, code",
    [
        (geographies.provider_path_validate, "is_valid_provider", "provider", "R00"),
        (geographies.icb_path_validate, "is_valid_icb", "icb", "R00"),
        (
            geographies.local_authority_path_validate,
            "is_valid_local_authority",
            "local_authority",
            "E06000000",
        ),
    ],
)
def test_specific_geography_path_validate(mocker, validator, checker, path_key, code):
    mock_version = mocker.patch(
        "openplan.api.v1.reference.geographies.version_query_validate",
        return_value="dev",
    )
    mock_validate = mocker.patch(
        f"openplan.api.v1.reference.geographies.{checker}",
        return_value=True,
    )
    req = Mock(route_params={path_key: code})

    assert validator(req) == (code, "dev")
    mock_version.assert_called_once_with(req)
    mock_validate.assert_called_once_with(code, "dev")
