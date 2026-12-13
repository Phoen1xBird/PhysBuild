from typing import Annotated

from fastapi import Depends, Request

from analyze.core.reports import AnalyzeSubmissions


def get_analyze_service(request: Request) -> AnalyzeSubmissions:
    return request.app.state.analysis


AnalyzeService = Annotated[AnalyzeSubmissions, Depends(get_analyze_service)]
