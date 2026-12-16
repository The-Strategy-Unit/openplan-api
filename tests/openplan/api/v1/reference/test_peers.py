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


def test_route_peers_provider(mocker):
    # arrange
    mock_get_peers = mocker.patch(
        "openplan.api.v1.reference.peers._get_peers",
        return_value=["b", "c", "d"],
    )
    mock_provider_validate = mocker.patch(
        "openplan.api.v1.reference.peers.provider_path_validate",
        return_value=("a", "dev"),
    )

    req = func.HttpRequest(
        method="GET",
        url="/api/v1/reference/peers/a",
        body=b"",
        params={"version": "dev"},
    )

    # act
    resp = peers.route_peers_provider(req)

    # assert
    assert resp.status_code == 200
    assert resp.get_body() == b'["b", "c", "d"]'
    mock_get_peers.assert_called_once_with("provider", "a", "dev")
    mock_provider_validate.assert_called_once_with(req)


def test_route_peers_local_authority(mocker):
    # arrange
    mock_get_peers = mocker.patch(
        "openplan.api.v1.reference.peers._get_peers",
        return_value=["b", "c", "d"],
    )
    mock_local_authority_validate = mocker.patch(
        "openplan.api.v1.reference.peers.local_authority_path_validate",
        return_value=("a", "dev"),
    )

    req = func.HttpRequest(
        method="GET",
        url="/api/v1/reference/peers/local_authority/a",
        body=b"",
        params={"version": "dev"},
    )

    # act
    resp = peers.route_peers_local_authority(req)

    # assert
    assert resp.status_code == 200
    assert resp.get_body() == b'["b", "c", "d"]'
    mock_get_peers.assert_called_once_with("local_authority", "a", "dev")
    mock_local_authority_validate.assert_called_once_with(req)


@pytest.mark.parametrize(
    "route, geography_type, code",
    [
        (peers.route_peers_provider, "provider", "R00"),
        (peers.route_peers_local_authority, "local_authority", "E06000000"),
    ],
)
def test_route_peers_validates_geography(mocker, route, geography_type, code):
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
        route_params={geography_type: code},
    )

    resp = route(req)

    assert resp.status_code == 200
    assert resp.get_body() == b'["peer"]'
    mock_read.assert_called_once()
    mock_get_peers.assert_called_once_with(geography_type, code, "dev")
