"""工种目录领域服务：维护巡检班次可要求的工种与资质口径。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class JobTypeService(BaseModuleService):
    MODULE = "job_type"
    ENTITY = "工种"
    OPERATION_TERM = "维护工种"
    LIST_FIELDS = ["工种名称", "工种编码", "资质要求", "有效期要求", "备注说明"]
    REQUIRED_FIELDS = ["工种名称", "工种编码"]
    STATUS_ORDER = ["有效", "停用"]
    ACTION_RULES = {"停用工种": "停用", "启用工种": "有效"}
    NEGATIVE_ACTIONS = []
