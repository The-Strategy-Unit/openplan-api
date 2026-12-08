import json
import sys
from io import BytesIO
from threading import Condition, RLock

import polars as pl
from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobServiceClient
from cachetools import LRUCache, cached

from openplan.api.v1 import settings

__CREDENTIAL: DefaultAzureCredential | None = None

__CACHE = LRUCache(
    maxsize=settings.CACHE_SIZE_BYTES,
    getsizeof=sys.getsizeof,
)

__CACHE_LOCK = RLock()
__CACHE_CONDITION = Condition(__CACHE_LOCK)


@cached(__CACHE, lock=__CACHE_LOCK, condition=__CACHE_CONDITION)
def _read_azure_file(file: str) -> bytes:
    global __CREDENTIAL
    if __CREDENTIAL is None:
        __CREDENTIAL = DefaultAzureCredential()

    blob_service_client = BlobServiceClient(
        account_url=f"https://{settings.BLOB_STORAGE_ACCOUNT}.blob.core.windows.net",
        credential=__CREDENTIAL,
    )

    container_client = blob_service_client.get_container_client(
        settings.BLOB_STORAGE_CONTAINER
    )
    blob_client = container_client.get_blob_client(file)
    download_stream = blob_client.download_blob()

    return download_stream.readall()


def read_azure_parquet_file(file: str) -> pl.LazyFrame:
    content = _read_azure_file(file)
    with BytesIO(content) as f:
        return pl.scan_parquet(f)


def read_azure_csv_file(file: str) -> pl.LazyFrame:
    content = _read_azure_file(file)
    with BytesIO(content) as f:
        return pl.scan_csv(f)


def read_azure_json_file(file: str) -> dict:
    content = _read_azure_file(file)
    with BytesIO(content) as f:
        return json.load(f)
