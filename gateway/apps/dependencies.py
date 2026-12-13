from typing import Annotated

from fastapi import Depends, Header, Request

from gateway.core.submissions import Submissions


def get_submissions_service(request: Request) -> Submissions:
    return request.app.state.submissions


SubmissionsService = Annotated[Submissions, Depends(get_submissions_service)]
AcceptHeader = Annotated[str, Header()]
