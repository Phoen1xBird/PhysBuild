import json
from io import BytesIO
from sqlite3 import OperationalError as SQLiteError
from typing import Any, BinaryIO
from uuid import uuid4
from zipfile import ZipFile

import httpx
import pytest
from sqlalchemy.exc import OperationalError

from analyze.core.inspection import Inspection
from store.core.submissions import UploadClaim

pytestmark = pytest.mark.anyio


async def upload(
    client: httpx.AsyncClient,
    key: str,
    *,
    contents: bytes = b"print(42)\n",
    filename: str = "solution.py",
    accept: str = "application/json",
) -> httpx.Response:
    return await client.post(
        "/submissions",
        headers={"Idempotency-Key": key, "Accept": accept},
        data={"student_id": "student-01", "assignment_id": "lab-01"},
        files={"file": (filename, contents)},
    )


def zip_archive(source: bytes | None) -> bytes:
    destination = BytesIO()
    with ZipFile(destination, "w") as archive:
        if source is not None:
            archive.writestr("main.py", source)
    return destination.getvalue()


def stream_events(response: httpx.Response) -> list[tuple[str, dict[str, Any]]]:
    assert response.status_code == 200
    assert response.headers["Content-Type"].startswith("text/event-stream")
    events = []
    for block in response.text.replace("\r\n", "\n").split("\n\n"):
        fields = {}
        for line in block.splitlines():
            if line.startswith(("event: ", "data: ")):
                name, value = line.split(": ", 1)
                fields[name] = value
        if "event" in fields:
            events.append((fields["event"], json.loads(fields["data"])))
    return events


async def test_submission_stream_returns_the_same_report_as_get_and_rollup(system):
    response = await upload(
        system.client,
        "first",
        contents=zip_archive(b"print(42)"),
        filename="solution.zip",
        accept="text/event-stream",
    )
    events = stream_events(response)

    assert [name for name, _ in events] == ["accepted", "stored", "checking", "completed"]
    submission_id = events[1][1]["submission_id"]
    completed = events[-1][1]
    assert completed["submission_id"] == submission_id
    assert completed["status"] == "passed"
    assert completed["report"]["code"] == "NON_EMPTY_ARCHIVE"
    assert (await system.client.get(f"/submissions/{submission_id}")).json() == completed

    rollup = (await system.client.get("/assignments/lab-01/reports")).json()
    assert rollup == [
        {
            "submission_id": submission_id,
            "student_id": "student-01",
            "submitted_at": completed["submitted_at"],
            "status": "passed",
            "success": True,
        }
    ]


@pytest.mark.parametrize(
    ("filename", "contents", "expected_code"),
    [
        ("empty.py", b"", "EMPTY_FILE"),
        ("empty.zip", zip_archive(None), "EMPTY_ARCHIVE"),
        ("broken.zip", b"invalid ZIP", "INVALID_ZIP"),
    ],
)
async def test_negative_build_is_saved_as_a_report(system, filename, contents, expected_code):
    response = await upload(system.client, "red", filename=filename, contents=contents)

    assert response.status_code == 201
    result = response.json()
    assert response.headers["Location"] == f"/submissions/{result['submission_id']}"
    assert result["status"] == "failed"
    assert result["report"]["success"] is False
    assert result["report"]["code"] == expected_code
    assert (await system.client.get(response.headers["Location"])).json() == result


def reject_non_empty_file(filename: str, file: BinaryIO, size_bytes: int) -> Inspection:
    assert filename == "solution.py"
    assert size_bytes == len(b"print(42)\n")
    assert file.read() == b"print(42)\n"
    return Inspection(False, "CUSTOM_REJECTION", "Работа отклонена по тестовому правилу")


@pytest.mark.parametrize("inspection_rule", [reject_non_empty_file])
async def test_submission_uses_the_configured_inspection_rule(system):
    response = await upload(system.client, "custom-rule")

    assert response.status_code == 201
    result = response.json()
    assert result["status"] == "failed"
    assert result["report"]["code"] == "CUSTOM_REJECTION"
    assert (await system.client.get(response.headers["Location"])).json() == result


async def test_same_key_replays_while_changed_payload_conflicts(system):
    created = await upload(system.client, "same")
    assert created.status_code == 201
    replay = stream_events(await upload(system.client, "same", accept="text/event-stream"))
    assert replay[-1] == ("completed", created.json())
    assert len(system.storage.objects) == 1

    conflict = await upload(system.client, "same", contents=b"different")
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "IDEMPOTENCY_CONFLICT"
    assert len(system.storage.objects) == 1

    another = await upload(system.client, "new")
    assert another.status_code == 201
    assert another.json()["submission_id"] != created.json()["submission_id"]


@pytest.mark.parametrize(
    ("transport_error", "error_code", "http_status"),
    [
        (httpx.ConnectError, "STORE_UNAVAILABLE", 503),
        (httpx.ConnectTimeout, "STORE_TIMEOUT", 504),
    ],
)
async def test_store_outage_allows_reupload_with_the_same_key(
    system, monkeypatch, transport_error, error_code, http_status
):
    async def unavailable(request: httpx.Request) -> httpx.Response:
        raise transport_error("Could not connect to Store", request=request)

    async def unexpected_analysis(_request: httpx.Request) -> httpx.Response:
        pytest.fail("Gateway called Analyze before Store confirmed the submission")

    key = "store-outage"
    with monkeypatch.context() as patch:
        patch.setattr(system.store_transport, "handle_async_request", unavailable)
        patch.setattr(system.analyze_transport, "handle_async_request", unexpected_analysis)

        events = stream_events(await upload(system.client, key, accept="text/event-stream"))
        assert [name for name, _ in events] == ["accepted", "operation_error"]
        assert events[0][1]["stage"] == "store"
        failure = events[-1][1]
        assert failure["code"] == error_code
        assert failure["stage"] == "store"
        assert failure["retryable"] is True
        assert "submission_id" not in failure

        response = await upload(system.client, key)
        assert response.status_code == http_status
        assert response.json() == failure
        assert system.storage.objects == {}

    retry = await upload(system.client, key)
    assert retry.status_code == 201
    result = retry.json()
    assert result["status"] == "passed"
    assert len(system.storage.objects) == 1
    rollup = (await system.client.get("/assignments/lab-01/reports")).json()
    assert [row["submission_id"] for row in rollup] == [result["submission_id"]]


@pytest.mark.parametrize(
    ("transport_error", "error_code", "http_status"),
    [
        (httpx.ConnectError, "ANALYZE_UNAVAILABLE", 503),
        (httpx.ReadTimeout, "ANALYZE_TIMEOUT", 504),
    ],
)
async def test_analyze_outage_can_be_retried_without_uploading_again(
    system, monkeypatch, transport_error, error_code, http_status
):
    async def unavailable(request: httpx.Request) -> httpx.Response:
        raise transport_error("Analyze failed to respond", request=request)

    key = "outage"
    with monkeypatch.context() as patch:
        patch.setattr(system.analyze_transport, "handle_async_request", unavailable)

        created = await upload(system.client, key, accept="*/*")
        assert created.status_code == 201
        pending = created.json()
        submission_id = pending["submission_id"]
        location = f"/submissions/{submission_id}"
        assert created.headers["Location"] == location
        assert pending["status"] == "not_checked"
        assert pending["report"] is None
        assert pending["analysis_error"] == error_code

        stored = await system.client.get(location)
        assert stored.status_code == 200
        assert stored.json() == pending

        repeated = await upload(system.client, key)
        assert repeated.status_code == 200
        assert repeated.json() == pending
        events = stream_events(await upload(system.client, key, accept="text/event-stream"))
        assert [name for name, _ in events] == ["accepted", "stored", "checking", "completed"]
        assert events[1][1]["submission_id"] == submission_id
        assert events[-1][1] == pending

        retry = await system.client.post(f"{location}/analysis")
        assert retry.status_code == http_status
        retry_error = retry.json()
        assert retry_error["code"] == error_code
        assert retry_error["submission_id"] == submission_id
        assert retry_error["retryable"] is True

    unchecked = (await system.client.get(location)).json()
    assert unchecked["status"] == "not_checked"
    assert unchecked["report"] is None
    assert "analysis_error" not in unchecked
    rollup = (await system.client.get("/assignments/lab-01/reports")).json()
    assert rollup[0]["status"] == "not_checked"
    assert rollup[0]["success"] is None

    retry = await system.client.post(f"{location}/analysis")
    assert retry.status_code == 200
    assert retry.json()["status"] == "passed"
    repeated = await system.client.post(f"{location}/analysis")
    assert repeated.json() == retry.json()
    assert (await system.client.get(location)).json() == retry.json()
    assert len(system.storage.objects) == 1


async def test_upload_recovers_after_object_write_and_failed_confirmation(system, monkeypatch):
    def fail_confirmation(_claim: UploadClaim):
        raise OperationalError("UPDATE submissions", {}, SQLiteError("database is locked"))

    with monkeypatch.context() as patch:
        patch.setattr(system.submissions, "finish", fail_confirmation)
        events = stream_events(await upload(system.client, "interrupted", accept="text/event-stream"))
        assert [name for name, _ in events] == ["accepted", "operation_error"]
        assert events[-1][1]["code"] == "DATABASE_UNAVAILABLE"
        assert (await system.client.get("/assignments/lab-01/reports")).json() == []
        assert len(system.storage.objects) == 1
        object_key = next(iter(system.storage.objects))

    confirmed = await upload(system.client, "interrupted")
    assert confirmed.status_code == 201
    assert confirmed.json()["status"] == "passed"
    assert list(system.storage.objects) == [object_key]
    assert len((await system.client.get("/assignments/lab-01/reports")).json()) == 1


async def test_missing_key_and_unknown_submission_get_http_errors(system):
    invalid = await system.client.post(
        "/submissions",
        headers={"Accept": "text/event-stream"},
        data={"student_id": "student-01", "assignment_id": "lab-01"},
        files={"file": ("source.py", b"print(42)")},
    )
    assert invalid.status_code == 422
    assert invalid.json()["code"] == "INVALID_REQUEST"
    assert system.storage.objects == {}
    assert (await system.client.get(f"/submissions/{uuid4()}")).status_code == 404
    assert (await system.client.get("/assignments/unused/reports")).json() == []

