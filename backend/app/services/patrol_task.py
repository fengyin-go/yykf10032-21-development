"""巡检任务领域服务：待签到任务按计划要求工种与实际执行人资质做培训缺项定位，签到前校验资格。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.qualification import (
    list_gaps,
    required_job_type,
    task_gap,
    valid_qualification,
)


class PatrolTaskService(BaseModuleService):
    MODULE = "patrol_task"
    ENTITY = "任务单"
    OPERATION_TERM = "签到巡检"
    LIST_FIELDS = ["关联计划", "巡检设备", "任务日期", "执行人员", "开始时间", "结束时间", "任务状态", "备注说明"]
    REQUIRED_FIELDS = ["关联计划", "巡检设备", "任务日期"]
    STATUS_ORDER = ["草稿", "待签到", "巡检中", "已完成"]
    ACTION_RULES = {"签到巡检": "巡检中", "申请延期": "待签到", "提交结果": "已完成"}
    NEGATIVE_ACTIONS = []
    # 虚拟筛选字段：不在任务表上，但由领域服务解释
    GAP_FILTER = "培训缺项"
    EXTRA_FILTERS = (GAP_FILTER,)

    def list_entries(
        self,
        *,
        filters: dict[str, str] | None = None,
        keyword: str | None = None,
        status: str | None = None,
        page: int = 1,
        size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        gap_only = False
        gap_person = ""
        base_filters: dict[str, str] = {}
        for field, value in (filters or {}).items():
            if field == self.GAP_FILTER and value.strip():
                gap_only = value.strip() in ("是", "true", "True", "1", "缺项", "有")
            elif field == "执行人员" and value.strip():
                gap_person = value.strip()
                base_filters[field] = value
            else:
                base_filters[field] = value

        if gap_only:
            gaps = list_gaps(person=gap_person or None)
            gap_ids = {item["task_id"] for item in gaps}
            rows = [row for row in self._sorted_rows() if int(row.get("id", 0)) in gap_ids]
            total = len(rows)
            start = (page - 1) * size
            return rows[start:start + size], total

        return super().list_entries(
            filters=base_filters, keyword=keyword, status=status, page=page, size=size)

    def _sorted_rows(self) -> list[dict[str, Any]]:
        from app.store import store
        return list(store.rows(self.MODULE))

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        if action == "签到巡检":
            task = self.get_entry(entry_id)
            if task is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            job_type = required_job_type(task)
            person = str(task.get("执行人员", "")).strip()
            if job_type and person and valid_qualification(person, job_type) is None:
                gap = task_gap(task)
                hint = "，可通过培训缺项筛选开出补考定位回执" if gap else ""
                return None, (
                    f"签到校验失败：执行人{person}缺少本班次要求的「{job_type}」有效资质{hint}"
                )
        return super().run_action(entry_id, action)
