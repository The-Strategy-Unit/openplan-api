from unittest.mock import Mock, patch

import pytest
from packaging.version import Version

from openplan.api.v1.reference.geographies import (
    GeographyPath,
    GeographyType,
    geography_path_validate,
    get_geographies,
)


@pytest.mark.parametrize(
    "geography_type,geography_code,validator",
    [
        (
            "provider",
            "R00",
            "openplan.api.v1.reference.providers.is_valid_provider",
        ),
        (
            "local_authority",
            "E06000000",
            "openplan.api.v1.reference.local_authorities.is_valid_local_authority",
        ),
        ("icb", "R00", "openplan.api.v1.reference.icbs.is_valid_icb"),
    ],
)
def test_GeographyPath_invalid_code(geography_type, geography_code, validator):
    with (
        patch(validator, return_value=False),
        pytest.raises(ValueError),
    ):
        GeographyPath.model_validate(
            {
                "geography_type": geography_type,
                "geography_code": geography_code,
            },
            context="dev",
        )


@pytest.mark.parametrize(
    "geography_type,geography_code,validator",
    [
        (
            "provider",
            "R00",
            "openplan.api.v1.reference.providers.is_valid_provider",
        ),
        (
            "local_authority",
            "E06000000",
            "openplan.api.v1.reference.local_authorities.is_valid_local_authority",
        ),
        ("icb", "R00", "openplan.api.v1.reference.icbs.is_valid_icb"),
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
def test_get_geographies(mocker, version, expected):
    # arrange
    geographies: dict[str, dict[str, str | None]] = {
        "a": {"name": "A", "valid_from": "v1.0.0", "valid_to": "v2.3.0"},
        "b": {"name": "B", "valid_from": "v1.0.0", "valid_to": None},
        "c": {"name": "C", "valid_from": "v2.0.0", "valid_to": None},
    }

    # act
    actual = get_geographies(geographies, version)

    # assert
    assert list(actual.keys()) == expected


def test_get_geographies_replaces_missing_names_with_empty_strings():
    actual = get_geographies(
        {
            "active": {"name": None, "valid_from": "v1.0.0", "valid_to": None},
            "inactive": {
                "name": "Inactive",
                "valid_from": "v1.0.0",
                "valid_to": "v2.0.0",
            },
        }
    )

    assert actual == {"active": ""}
