import logging

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError, ConnectTimeoutError, ReadTimeoutError

from common.config import StoreSettings
from common.contracts import Upload
from common.errors import ErrorCode, UseCaseError
from store.core.submissions import ArtifactBody

logger = logging.getLogger(__name__)


def s3_error(error: BotoCoreError | ClientError) -> UseCaseError:
    aws_code = error.response["Error"]["Code"] if isinstance(error, ClientError) else None
    logger.warning("S3 operation failed: %s", aws_code or type(error).__name__)
    if isinstance(error, (ConnectTimeoutError, ReadTimeoutError)) or aws_code in {
        "RequestTimeout",
        "RequestTimeoutException",
    }:
        return UseCaseError(
            ErrorCode.STORAGE_TIMEOUT, "Истёк срок ожидания S3", stage="store", retryable=True
        )
    return UseCaseError(
        ErrorCode.STORAGE_UNAVAILABLE, "Хранилище S3 недоступно", stage="store", retryable=True
    )


class S3Artifacts:
    def __init__(self, settings: StoreSettings) -> None:
        self.bucket = settings.s3_bucket
        self.region = settings.s3_region
        self.create_bucket = settings.s3_create_bucket
        self.client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            region_name=self.region,
            aws_access_key_id=settings.s3_access_key_id,
            aws_secret_access_key=(
                settings.s3_secret_access_key.get_secret_value()
                if settings.s3_secret_access_key is not None
                else None
            ),
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
                request_checksum_calculation="when_required",
                connect_timeout=3,
                read_timeout=settings.s3_read_timeout_seconds,
                retries={"total_max_attempts": 1, "mode": "standard"},
            ),
        )

    def _create_bucket(self) -> None:
        options = {}
        if self.region != "us-east-1":
            options["CreateBucketConfiguration"] = {"LocationConstraint": self.region}
        try:
            self.client.create_bucket(Bucket=self.bucket, **options)
        except ClientError as error:
            if error.response["Error"]["Code"] not in {"BucketAlreadyOwnedByYou", "BucketAlreadyExists"}:
                raise

    def _put_once(self, key: str, upload: Upload, sha256: str) -> None:
        upload.file.seek(0)
        try:
            self.client.put_object(
                Bucket=self.bucket,
                Key=key,
                Body=upload.file,
                ContentLength=upload.size_bytes,
                ContentType=upload.content_type,
                Metadata={"sha256": sha256},
                IfNoneMatch="*",
            )
        except ClientError as error:
            if error.response["ResponseMetadata"]["HTTPStatusCode"] != 412:
                raise
            existing = self.client.head_object(Bucket=self.bucket, Key=key)
            if (
                existing["ContentLength"] != upload.size_bytes
                or existing.get("Metadata", {}).get("sha256") != sha256
            ):
                raise UseCaseError(
                    ErrorCode.STORAGE_UNAVAILABLE,
                    "Сохранённый объект не соответствует данным сдачи",
                    stage="store",
                ) from error

    def put(self, key: str, upload: Upload, *, sha256: str) -> None:
        try:
            try:
                self._put_once(key, upload, sha256)
            except ClientError as error:
                if not self.create_bucket or error.response["Error"]["Code"] != "NoSuchBucket":
                    raise
                self._create_bucket()
                self._put_once(key, upload, sha256)
        except (BotoCoreError, ClientError) as error:
            raise s3_error(error) from error

    def open(self, key: str) -> ArtifactBody:
        try:
            return self.client.get_object(Bucket=self.bucket, Key=key)["Body"]
        except (BotoCoreError, ClientError) as error:
            raise s3_error(error) from error

    def close(self) -> None:
        self.client.close()

