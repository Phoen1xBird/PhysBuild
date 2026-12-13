from uuid import uuid4

import pytest

from analyze.core.inspection import Inspection
from analyze.core.reports import AnalysisClaim
from analyze.services import sqlite_reports
from common.contracts import CheckStatus
from common.errors import ErrorCode, UseCaseError


def test_expired_analysis_attempt_cannot_commit_over_its_successor(reports, monkeypatch):
    now = 100.0
    monkeypatch.setattr(sqlite_reports, "time", lambda: now)
    submission_id, artifact_id = uuid4(), uuid4()
    old_attempt = reports.claim(submission_id, artifact_id)
    assert isinstance(old_attempt, AnalysisClaim)
    assert reports.states([submission_id])[submission_id].status == CheckStatus.CHECKING

    with pytest.raises(UseCaseError) as in_progress:
        reports.claim(submission_id, artifact_id)
    assert in_progress.value.code == ErrorCode.ANALYSIS_IN_PROGRESS

    now += 60
    new_attempt = reports.claim(submission_id, artifact_id)
    assert isinstance(new_attempt, AnalysisClaim)
    with pytest.raises(UseCaseError) as expired:
        reports.finish(old_attempt, Inspection(False, "EMPTY_FILE", "Пустой файл"))
    assert expired.value.code == ErrorCode.ANALYZE_TIMEOUT

    report = reports.finish(new_attempt, Inspection(True, "NON_EMPTY_FILE", "Файл содержит данные"))
    assert report.status == CheckStatus.PASSED
    assert reports.claim(submission_id, artifact_id) == report

