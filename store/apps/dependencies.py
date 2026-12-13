from typing import Annotated

from fastapi import Depends, Request

from store.core.submissions import StoreSubmissions


def get_store_service(request: Request) -> StoreSubmissions:
    return request.app.state.submissions


StoreService = Annotated[StoreSubmissions, Depends(get_store_service)]
