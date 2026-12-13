from fastapi import APIRouter

from analyze.apps.reports.get_report_app import get_report_router
from analyze.apps.reports.post_reports_query_app import post_reports_query_router
from analyze.apps.reports.put_report_app import put_report_router

reports_router = APIRouter(prefix="/reports")
reports_router.include_router(put_report_router)
reports_router.include_router(get_report_router)
reports_router.include_router(post_reports_query_router)
