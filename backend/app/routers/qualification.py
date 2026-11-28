"""培训资质与补考路由：缺项筛选、定位回执、限额预约/候补、取消/交接、签认合格。

路由固定在 /api/qualification/... 下，且先于通用资源路由注册，避免被 /api/{module} 抢占。
"""
from __future__ import annotations

from fastapi import APIRouter, Query

from app.schemas import (
    ActionResult,
    BookingHandoverPayload,
    BookingSubmitPayload,
    GapReceiptPayload,
)
from app.services import qualification as qual

router = APIRouter(prefix="/api/qualification", tags=["培训资质与补考"])


@router.get("/gaps", response_model=dict)
def list_gaps(
    person: str | None = Query(default=None),
    job_type: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=200),
) -> dict:
    """培训缺项列表：待签到任务中执行人缺计划要求工种资质的候选，支持分页与人员/工种过滤。"""
    gaps = qual.list_gaps(person=person, job_type=job_type)
    total = len(gaps)
    start = (page - 1) * size
    return {"items": gaps[start:start + size], "total": total, "page": page, "size": size}


@router.get("/gaps/{task_id}", response_model=dict)
def gap_detail(task_id: int) -> dict:
    """原候选详情：缺项、资质状态、下一场余位、该人办理中的回执与是否可签到。"""
    detail = qual.gap_detail(task_id)
    if detail is None:
        return ActionResult(ok=False, message=f"巡检任务 {task_id} 不存在").model_dump()
    return detail


@router.post("/gaps/receipt", response_model=ActionResult)
def create_receipt(payload: GapReceiptPayload) -> ActionResult:
    """调度从待签到缺项开出补考定位回执，直接交人员培训模块办理。"""
    entry, message = qual.create_receipt(payload.task_id, payload.person)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/bookings/{booking_id}/submit", response_model=ActionResult)
def submit_booking(booking_id: int, payload: BookingSubmitPayload) -> ActionResult:
    """凭定位回执向限额场次提交预约；满员转候补，已合格则拒绝发放新考试资格。"""
    entry, message = qual.submit_booking(booking_id, payload.session_id)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/bookings/{booking_id}/cancel", response_model=ActionResult)
def cancel_booking(booking_id: int) -> ActionResult:
    """单独取消已占名额并释放，不自动递补候补。"""
    entry, message = qual.cancel_booking(booking_id)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/bookings/{booking_id}/handover", response_model=ActionResult)
def handover_booking(booking_id: int, payload: BookingHandoverPayload) -> ActionResult:
    """名额交接：交给指定人员；未指定时交给同场次最靠前候补。"""
    entry, message = qual.handover_booking(booking_id, payload.target_person)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/bookings/{booking_id}/sign-pass", response_model=ActionResult)
def sign_pass(booking_id: int) -> ActionResult:
    """培训员签认补考合格：发放有效资质并释放占用名额，巡检签到即可读到。"""
    entry, message = qual.sign_pass(booking_id)
    return ActionResult(ok=entry is not None, message=message, entry=entry)
