"""人员资质领域服务：记录人员持有的有效工种资质，是巡检签到资格校验的唯一数据源。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class PersonQualificationService(BaseModuleService):
    MODULE = "person_qualification"
    ENTITY = "人员资质"
    OPERATION_TERM = "登记资质"
    LIST_FIELDS = ["人员姓名", "工种", "资质来源", "取得日期", "有效期至", "资质状态", "备注说明"]
    REQUIRED_FIELDS = ["人员姓名", "工种"]
    STATUS_ORDER = ["有效", "失效"]
    ACTION_RULES = {"登记资质": "有效", "登记失效": "失效"}
    NEGATIVE_ACTIONS = ["登记失效"]
