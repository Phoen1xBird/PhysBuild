from collections.abc import Iterator
from contextlib import contextmanager
from email.message import EmailMessage
from tempfile import SpooledTemporaryFile
from time import monotonic
from uuid import UUID

import httpx

from analyze.core.reports import DownloadedArtifact, analysis_timeout
from common.errors import ErrorCode, UseCaseError
from common.http_client import dependency_error, ensure_success


class StoreArtifacts:
    def __init__(self, client: httpx.Client, max_bytes: int) -> None:
        self.client = client
        self.max_bytes = max_bytes

    @contextmanager
    def download(self, artifact_id: UUID, deadline: float) -> Iterator[DownloadedArtifact]:
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise analysis_timeout()
        try:
            with SpooledTemporaryFile(max_size=1024 * 1024, mode="w+b") as file:
                with self.client.stream(
                    "GET",
                    f"/internal/artifacts/{artifact_id}",
                    timeout=httpx.Timeout(remaining, connect=min(3, remaining)),
                ) as response:
                    if not response.is_success:
                        response.read()
                        ensure_success(response, "store")
                    headers = EmailMessage()
                    headers["Content-Disposition"] = response.headers.get("Content-Disposition", "")
                    filename = headers.get_filename()
                    if not filename:
                        raise UseCaseError(
                            ErrorCode.BAD_UPSTREAM_RESPONSE,
                            "Store вернул артефакт без имени файла",
                            stage="store",
                        )
                    size = 0
                    for chunk in response.iter_bytes(chunk_size=64 * 1024):
                        if monotonic() >= deadline:
                            raise analysis_timeout()
                        size += len(chunk)
                        if size > self.max_bytes:
                            raise UseCaseError(
                                ErrorCode.FILE_TOO_LARGE,
                                "Артефакт превышает лимит размера проверки",
                                stage="analyze",
                            )
                        file.write(chunk)
                file.seek(0)
                yield DownloadedArtifact(filename=filename, file=file, size_bytes=size)
        except httpx.TimeoutException as error:
            raise dependency_error("store", timed_out=True) from error
        except httpx.RequestError as error:
            raise dependency_error("store", timed_out=False) from error

