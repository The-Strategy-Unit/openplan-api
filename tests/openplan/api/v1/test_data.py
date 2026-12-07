from io import BytesIO

from openplan.api.v1 import data, settings


def test_read_azure_file(mocker):
    # arrange
    data.__CREDENTIAL = None
    data.__CACHE.clear()

    settings.BLOB_STORAGE_ACCOUNT = "test_account"
    settings.BLOB_STORAGE_CONTAINER = "test_container"

    mock_credential = mocker.patch(
        "openplan.api.v1.data.DefaultAzureCredential", return_value="credential"
    )
    blob_service_client_mock = mocker.patch("openplan.api.v1.data.BlobServiceClient")
    container_client_mock = blob_service_client_mock().get_container_client
    blob_client_mock = container_client_mock().get_blob_client
    download_blob_mock = blob_client_mock().download_blob
    download_blob_mock().readall.return_value = b"file content"

    blob_service_client_mock.reset_mock()

    # act
    actual1 = data._read_azure_file("file")
    # call a second time to test caching
    actual2 = data._read_azure_file("file")

    # assert
    # functions should only be called once because we cache
    mock_credential.assert_called_once()
    blob_service_client_mock.assert_called_once_with(
        account_url=f"https://{settings.BLOB_STORAGE_ACCOUNT}.blob.core.windows.net",
        credential="credential",
    )
    container_client_mock.assert_called_once_with(settings.BLOB_STORAGE_CONTAINER)
    blob_client_mock.assert_called_once_with("file")
    download_blob_mock.assert_called_once()

    assert actual1 == b"file content"
    assert actual2 == b"file content"


def test_read_azure_file_uses_cached_credential(mocker):
    # arrange
    data.__CACHE.clear()

    data.__CREDENTIAL = "credential"  # ty: ignore[invalid-assignment]
    mock_credential = mocker.patch("openplan.api.v1.data.DefaultAzureCredential")
    blob_service_client_mock = mocker.patch("openplan.api.v1.data.BlobServiceClient")
    container_client_mock = blob_service_client_mock().get_container_client
    blob_client_mock = container_client_mock().get_blob_client
    download_blob_mock = blob_client_mock().download_blob
    download_blob_mock().readall.return_value = b"file content"

    mocker.patch("openplan.api.v1.data.BytesIO", return_value="bytes")

    blob_service_client_mock.reset_mock()

    # act
    data._read_azure_file("file")

    # assert
    mock_credential.assert_not_called()


def test_read_azure_parquet_file(mocker):
    # arrange
    mock_scan_parquet = mocker.patch(
        "openplan.api.v1.data.pl.scan_parquet", return_value="lazyframe"
    )
    mock_read_azure_file = mocker.patch(
        "openplan.api.v1.data._read_azure_file", return_value=b"file content"
    )
    mock_bytes_io = mocker.patch(
        "openplan.api.v1.data.BytesIO",
    )
    mock_bytes_io.return_value.__enter__.return_value = "bytes"

    # act
    actual = data.read_azure_parquet_file("file")

    # assert
    mock_read_azure_file.assert_called_once_with("file")
    mock_bytes_io.assert_called_once_with(b"file content")
    mock_scan_parquet.assert_called_once_with("bytes")
    assert actual == "lazyframe"


def test_read_azure_csv_file(mocker):
    # arrange
    mock_scan_csv = mocker.patch(
        "openplan.api.v1.data.pl.scan_csv", return_value="lazyframe"
    )
    mock_read_azure_file = mocker.patch(
        "openplan.api.v1.data._read_azure_file", return_value=b"file content"
    )
    mock_bytes_io = mocker.patch(
        "openplan.api.v1.data.BytesIO",
    )
    mock_bytes_io.return_value.__enter__.return_value = "bytes"

    # act
    actual = data.read_azure_csv_file("file")

    # assert
    mock_read_azure_file.assert_called_once_with("file")
    mock_bytes_io.assert_called_once_with(b"file content")
    mock_scan_csv.assert_called_once_with("bytes")
    assert actual == "lazyframe"


def test_read_azure_json_file(mocker):
    # arrange
    mock_read_azure_file = mocker.patch(
        "openplan.api.v1.data._read_azure_file", return_value=b"file content"
    )
    mock_bytes_io = mocker.patch(
        "openplan.api.v1.data.BytesIO",
    )
    mock_bytes_io.return_value.__enter__.return_value.read.return_value = (
        b'{"key": "value"}'
    )

    # act
    actual = data.read_azure_json_file("file")

    # assert
    mock_read_azure_file.assert_called_once_with("file")
    mock_bytes_io.assert_called_once_with(b"file content")
    assert actual == {"key": "value"}
