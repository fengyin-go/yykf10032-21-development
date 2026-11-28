"""补考预约（定位回执）领域服务：从巡检缺项开出，经限额预约/候补到签认合格的全过程记录。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.qualification import (
    BOOKING_CANCELLED,
    BOOKING_PASSED,
    BOOKING_RESERVED,
    BOOKING_WAITING,
    RECEIPT_OPEN,
)


class RetakeBookingService(BaseModuleService):
    MODULE = "retake_booking"
    ENTITY = "补考预约"
    OPERATION_TERM = "提交预约"
    LIST_FIELDS = [
        "回执编号", "人员姓名", "工种", "来源任务", "关联计划",
        "补考场次", "预约状态", "候补序号", "办理说明",
    ]
    REQUIRED_FIELDS = ["回执编号", "人员姓名", "工种"]
    STATUS_ORDER = [RECEIPT_OPEN, BOOKING_RESERVED, BOOKING_WAITING, BOOKING_PASSED, BOOKING_CANCELLED]
    # 领域动作实际由 /api/qualification 路由承接，这里保留只读登记口径
    ACTION_RULES: dict[str, str] = {}
    NEGATIVE_ACTIONS = []
