"""补考场次领域服务：带名额上限的限额补考场次，名额由补考预约的提交/取消/交接维护。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class RetakeSessionService(BaseModuleService):
    MODULE = "retake_session"
    ENTITY = "补考场次"
    OPERATION_TERM = "开放场次"
    LIST_FIELDS = ["场次编号", "工种", "考试日期", "名额上限", "已预约名额", "报名截止", "场次说明"]
    REQUIRED_FIELDS = ["场次编号", "工种", "考试日期", "名额上限"]
    STATUS_ORDER = ["开放", "已关闭"]
    ACTION_RULES = {"开放场次": "开放", "关闭场次": "已关闭"}
    NEGATIVE_ACTIONS = ["关闭场次"]
