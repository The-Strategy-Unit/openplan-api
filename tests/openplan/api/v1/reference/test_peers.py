import azure.functions as func
import pytest
from packaging.version import Version

from openplan.api.v1.reference import peers


@pytest.fixture
def mock_peers():
    return {"provider": {"a": {"v1.0.0": ["b", "c", "d"], "v2.0.0": ["e", "f", "g"]}}}


@pytest.mark.parametrize(
    "version, expected",
    (
        (None, ["e", "f", "g"]),
        ("v1.0.0", ["b", "c", "d"]),
        ("v1.9.0", ["b", "c", "d"]),
        ("v2.0.0", ["e", "f", "g"]),
        (Version("v2.0.0"), ["e", "f", "g"]),
        (Version("v0.0.1"), []),
    ),
)
def test__get_peers(mocker, version, expected, mock_peers):
    # arrange
    mock_read_azure_json_file = mocker.patch(
        "openplan.api.v1.reference.peers.read_azure_json_file",
        return_value=mock_peers,
    )

    # act
    result = peers._get_peers("provider", "a", version)

    # assert
    assert result == expected
    mock_read_azure_json_file.assert_called_once_with("api/peers.json")


@pytest.mark.parametrize(
    "geography_type, code, filename, expected",
    [
        ("provider", "R00", "providers", b'["peer"]'),
        ("local_authority", "E06000000", "local_authorities", b'["peer"]'),
        ("icb", "R00", "icbs", b"[]"),
    ],
)
def test_route_peers_validates_geography(
    mocker, geography_type, code, filename, expected
):
    mock_read = mocker.patch(
        "openplan.api.v1.reference.geographies.read_azure_json_file",
        return_value={code: {"name": "Name", "valid_to": None}},
    )
    mock_get_peers = mocker.patch(
        "openplan.api.v1.reference.peers._get_peers",
        return_value=["peer"],
    )
    req = func.HttpRequest(
        method="GET",
        url=f"/api/v1/reference/peers/{geography_type}/{code}",
        body=b"",
        params={"version": "dev"},
        route_params={"geography_type": geography_type, "geography_code": code},
    )

    resp = peers.route_peers(req)

    assert resp.status_code == 200
    assert resp.get_body() == expected
    mock_read.assert_called_once_with(f"api/{filename}.json")
    if geography_type == "icb":
        mock_get_peers.assert_not_called()
    else:
        mock_get_peers.assert_called_once_with(geography_type, code, "dev")


@pytest.mark.parametrize(
    "geography_type, code",
    [("invalid", "R00"), ("provider", "bad"), ("icb", "bad")],
)
def test_route_peers_rejects_invalid_geography(mocker, geography_type, code):
    mock_get_peers = mocker.patch("openplan.api.v1.reference.peers._get_peers")
    req = func.HttpRequest(
        method="GET",
        url=f"/api/v1/reference/peers/{geography_type}/{code}",
        body=b"",
        params={"version": "dev"},
        route_params={"geography_type": geography_type, "geography_code": code},
    )

    resp = peers.route_peers(req)

    assert resp.status_code == 400
    mock_get_peers.assert_not_called()
