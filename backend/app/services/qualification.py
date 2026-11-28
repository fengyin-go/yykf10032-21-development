"""培训资质与补考领域：缺项定位、补考定位回执、限额预约/候补、名额交接与签认合格。

核心规则：
- 巡检任务的缺项按「关联计划要求的工种」对照「实际执行人的有效资质」计算，
  只统计状态为「待签到」的任务；已取得该工种有效资质的人员不再是缺项。
- 调度从待签到任务开出「补考定位回执」（retake_booking 的待定位记录），
  人员培训模块凭回执安排/核对补考。
- 补考场次带名额上限：提交预约时占满则进入候补；已合格人员不能再取得新的考试资格，
  已占用名额可单独取消（释放）或交接给候补/指定人员。
- 培训员签认补考合格后写入有效资质并释放该人占用的名额，巡检签到即可读到释放后的资格。
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from app.store import store

# 预约/回执的业务状态
RECEIPT_OPEN = "待定位"      # 已从缺项开出定位回执，尚未向具体场次提交
BOOKING_RESERVED = "已预约"  # 已占住补考场次名额
BOOKING_WAITING = "候补"     # 场次满员，排队等释放
BOOKING_CANCELLED = "已取消"
BOOKING_PASSED = "合格"      # 已签认补考合格，资质已释放
ACTIVE_BOOKING_STATES = (RECEIPT_OPEN, BOOKING_RESERVED, BOOKING_WAITING)


def _next_id(module: str) -> int:
    rows = store.rows(module)
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1


def plan_for_task(task: dict[str, Any]) -> dict[str, Any] | None:
    """按任务的关联计划编号找到对应巡检计划。"""
    plan_no = str(task.get("关联计划", "")).strip()
    if not plan_no:
        return None
    for plan in store.rows("patrol_plan"):
        if str(plan.get("计划编号", "")).strip() == plan_no:
            return plan
    return None


def required_job_type(task: dict[str, Any]) -> str:
    """返回该班次（任务）所属计划要求的工种。"""
    plan = plan_for_task(task)
    return str(plan.get("要求工种", "")).strip() if plan else ""


def valid_qualification(person: str, job_type: str) -> dict[str, Any] | None:
    """查询某人对某工种当前是否持有效资质（含有效期校验）。"""
    person = str(person or "").strip()
    job_type = str(job_type or "").strip()
    if not person or not job_type:
        return None
    today = date.today().isoformat()
    for row in store.rows("person_qualification"):
        if str(row.get("人员姓名", "")).strip() != person:
            continue
        if str(row.get("工种", "")).strip() != job_type:
            continue
        if str(row.get("资质状态", "")) != "有效":
            continue
        expire = str(row.get("有效期至", "")).strip()
        if expire and expire < today:
            continue
        return row
    return None


def task_gap(task: dict[str, Any]) -> dict[str, Any] | None:
    """若任务为待签到且执行人缺该班次要求工种的有效资质，返回缺项描述，否则 None。"""
    if str(task.get("status", "")) != "待签到":
        return None
    job_type = required_job_type(task)
    if not job_type:
        return None
    person = str(task.get("执行人员", "")).strip()
    if not person or valid_qualification(person, job_type) is not None:
        return None
    return {
        "task_id": int(task.get("id", 0)),
        "关联计划": str(task.get("关联计划", "")),
        "巡检设备": str(task.get("巡检设备", "")),
        "任务日期": str(task.get("任务日期", "")),
        "执行人员": person,
        "要求工种": job_type,
    }


def list_gaps(person: str | None = None, job_type: str | None = None) -> list[dict[str, Any]]:
    """列出全部待签到任务的培训缺项，可按人员/工种过滤。"""
    gaps: list[dict[str, Any]] = []
    for task in store.rows("patrol_task"):
        gap = task_gap(task)
        if gap is None:
            continue
        if person and person.strip() not in gap["执行人员"]:
            continue
        if job_type and job_type.strip() != gap["要求工种"]:
            continue
        gaps.append(gap)
    return gaps


def active_booking_for(person: str, job_type: str) -> dict[str, Any] | None:
    """某人在某工种上未办结的预约/回执（待定位、已预约、候补）。"""
    person = str(person or "").strip()
    job_type = str(job_type or "").strip()
    for row in store.rows("retake_booking"):
        if (
            str(row.get("人员姓名", "")).strip() == person
            and str(row.get("工种", "")).strip() == job_type
            and str(row.get("预约状态", "")) in ACTIVE_BOOKING_STATES
        ):
            return row
    return None


def _open_sessions(job_type: str) -> list[dict[str, Any]]:
    return [
        row for row in store.rows("retake_session")
        if str(row.get("工种", "")).strip() == job_type and str(row.get("status", "")) == "开放"
    ]


def _session_remaining(session: dict[str, Any]) -> int:
    return int(session.get("名额上限", 0)) - int(session.get("已预约名额", 0))


def next_available_session(job_type: str) -> dict[str, Any] | None:
    """该工种下一场仍有余位的开放场次。"""
    for session in sorted(_open_sessions(job_type), key=lambda row: str(row.get("考试日期", ""))):
        if _session_remaining(session) > 0:
            return session
    return None


# -----------------------------------------------------------------------------
# 1. 调度从待签到缺项开出补考定位回执
# -----------------------------------------------------------------------------

def create_receipt(task_id: int, person: str | None = None) -> tuple[dict[str, Any] | None, str]:
    task = store.find("patrol_task", task_id)
    if task is None:
        return None, f"巡检任务 {task_id} 不存在或已归档"
    if str(task.get("status", "")) != "待签到":
        return None, "仅待签到任务可开出补考定位回执"
    job_type = required_job_type(task)
    if not job_type:
        return None, "该任务所属计划未配置要求工种，无法定位培训缺项"

    target_person = str(person or task.get("执行人员", "")).strip()
    if not target_person:
        return None, "任务缺少实际执行人，无法定位培训缺项"

    if valid_qualification(target_person, job_type) is not None:
        return None, f"{target_person} 已具备{job_type}有效资质，不存在培训缺项"

    existing = active_booking_for(target_person, job_type)
    if existing is not None:
        return existing, f"{target_person} 的{job_type}补考回执已存在（{existing['预约状态']}），无需重复开具"

    receipt_no = f"RCPT-{date.today().strftime('%Y%m%d')}-{_next_id('retake_booking'):04d}"
    booking = {
        "id": _next_id("retake_booking"),
        "status": RECEIPT_OPEN,
        "pending": True,
        "abnormal": False,
        "回执编号": receipt_no,
        "人员姓名": target_person,
        "工种": job_type,
        "来源任务": task_id,
        "关联计划": str(task.get("关联计划", "")),
        "补考场次": "",
        "预约状态": RECEIPT_OPEN,
        "候补序号": "",
        "办理说明": f"由巡检任务 {task_id} 培训缺项定位生成",
    }
    store.rows("retake_booking").append(booking)
    return booking, f"已为{target_person}开出{job_type}补考定位回执 {receipt_no}，可到人员培训模块办理补考"


# -----------------------------------------------------------------------------
# 2. 凭定位回执向限额场次提交预约（满员转候补）
# -----------------------------------------------------------------------------

def submit_booking(booking_id: int, session_id: int) -> tuple[dict[str, Any] | None, str]:
    booking = store.find("retake_booking", booking_id)
    if booking is None:
        return None, f"补考预约 {booking_id} 不存在"
    if str(booking.get("预约状态", "")) != RECEIPT_OPEN:
        return None, f"回执当前为「{booking.get('预约状态')}」，不能重复提交预约"

    session = store.find("retake_session", session_id)
    if session is None:
        return None, f"补考场次 {session_id} 不存在"
    if str(session.get("status", "")) != "开放":
        return None, "该补考场次未开放报名"

    person = str(booking.get("人员姓名", "")).strip()
    job_type = str(booking.get("工种", "")).strip()
    if str(session.get("工种", "")).strip() != job_type:
        return None, f"该场次面向{session.get('工种')}，与回执要求的{job_type}不符"

    # 并发收口：签认合格后旧候选不能再给这人发新的考试资格
    if valid_qualification(person, job_type) is not None:
        booking["预约状态"] = BOOKING_PASSED
        booking["status"] = BOOKING_PASSED
        booking["pending"] = False
        booking["办理说明"] = "提交时该人员已具备有效资质，预约终止"
        return None, f"{person} 已具备{job_type}有效资质，不能再发放新的考试资格"

    other = active_booking_for(person, job_type)
    if other is not None and int(other.get("id", 0)) != booking_id:
        return None, f"{person} 在{job_type}上已有未办结预约（{other['预约状态']}）"

    booking["补考场次"] = str(session.get("场次编号", ""))
    if _session_remaining(session) > 0:
        session["已预约名额"] = int(session.get("已预约名额", 0)) + 1
        booking["预约状态"] = BOOKING_RESERVED
        booking["status"] = BOOKING_RESERVED
        booking["候补序号"] = ""
        return booking, f"预约成功：{person} 已占住{session.get('场次编号')}名额，剩余{_session_remaining(session)}席"

    wait_index = (
        sum(
            1
            for row in store.rows("retake_booking")
            if str(row.get("补考场次", "")) == str(session.get("场次编号", ""))
            and str(row.get("预约状态", "")) == BOOKING_WAITING
        )
        + 1
    )
    booking["预约状态"] = BOOKING_WAITING
    booking["status"] = BOOKING_WAITING
    booking["候补序号"] = wait_index
    return booking, f"{session.get('场次编号')}名额已满，{person} 进入候补（第{wait_index}位）"


def _release_session_seat(session_no: str) -> None:
    for session in store.rows("retake_session"):
        if str(session.get("场次编号", "")) == session_no:
            session["已预约名额"] = max(0, int(session.get("已预约名额", 0)) - 1)
            return


# -----------------------------------------------------------------------------
# 3. 已占名额单独取消（释放名额，不自动递补）
# -----------------------------------------------------------------------------

def cancel_booking(booking_id: int) -> tuple[dict[str, Any] | None, str]:
    booking = store.find("retake_booking", booking_id)
    if booking is None:
        return None, f"补考预约 {booking_id} 不存在"
    state = str(booking.get("预约状态", ""))
    if state not in ACTIVE_BOOKING_STATES:
        return None, f"预约当前为「{state}」，无需取消"

    if state == BOOKING_RESERVED:
        _release_session_seat(str(booking.get("补考场次", "")))
    booking["预约状态"] = BOOKING_CANCELLED
    booking["status"] = BOOKING_CANCELLED
    booking["pending"] = False
    booking["候补序号"] = ""
    booking["办理说明"] = "名额已单独取消并释放，可由候补或指定人员交接"
    return booking, f"已取消{booking.get('人员姓名')}的预约，占用名额已释放"


# -----------------------------------------------------------------------------
# 4. 名额交接：把已占名额交给候补/指定人员（从原缺项定位办理）
# -----------------------------------------------------------------------------

def handover_booking(booking_id: int, target_person: str | None = None) -> tuple[dict[str, Any] | None, str]:
    booking = store.find("retake_booking", booking_id)
    if booking is None:
        return None, f"补考预约 {booking_id} 不存在"
    if str(booking.get("预约状态", "")) != BOOKING_RESERVED:
        return None, "只有已占名额（已预约）的办理可交接名额"

    session_no = str(booking.get("补考场次", ""))
    job_type = str(booking.get("工种", ""))
    session = next(
        (row for row in store.rows("retake_session") if str(row.get("场次编号", "")) == session_no),
        None,
    )
    if session is None:
        return None, "关联补考场次不存在，无法交接"

    # 先释放原占用名额
    _release_session_seat(session_no)
    source_person = str(booking.get("人员姓名", ""))
    booking["预约状态"] = BOOKING_CANCELLED
    booking["status"] = BOOKING_CANCELLED
    booking["pending"] = False
    booking["办理说明"] = f"名额交接给候补/指定人员，原占用人 {source_person} 退出"

    target = str(target_person or "").strip()
    target_booking: dict[str, Any] | None = None
    if not target:
        # 默认交接给该场次候补序号最靠前、且仍未合格的候补
        waiting = sorted(
            (
                row
                for row in store.rows("retake_booking")
                if str(row.get("补考场次", "")) == session_no
                and str(row.get("预约状态", "")) == BOOKING_WAITING
            ),
            key=lambda row: int(row.get("候补序号", 0) or 0),
        )
        target_booking = waiting[0] if waiting else None
    else:
        # 指定人员：优先复用他在该工种上的待定位/候补记录
        for row in store.rows("retake_booking"):
            if (
                str(row.get("人员姓名", "")).strip() == target
                and str(row.get("工种", "")).strip() == job_type
                and str(row.get("预约状态", "")) in (RECEIPT_OPEN, BOOKING_WAITING)
            ):
                target_booking = row
                break

    if target_booking is None:
        if not target:
            return booking, f"{source_person} 的名额已释放，当前无候补可交接"
        if valid_qualification(target, job_type) is not None:
            return booking, f"{target} 已具备{job_type}资质，名额保留释放状态"
        # 为指定人员从原缺项新开一条已预约记录
        target_booking = {
            "id": _next_id("retake_booking"),
            "回执编号": f"RCPT-{date.today().strftime('%Y%m%d')}-{_next_id('retake_booking'):04d}",
            "人员姓名": target,
            "工种": job_type,
            "来源任务": booking.get("来源任务", ""),
            "关联计划": booking.get("关联计划", ""),
            "候补序号": "",
            "abnormal": False,
        }
        store.rows("retake_booking").append(target_booking)

    target_name = str(target_booking.get("人员姓名", ""))
    if valid_qualification(target_name, job_type) is not None:
        target_booking["预约状态"] = BOOKING_PASSED
        target_booking["status"] = BOOKING_PASSED
        target_booking["pending"] = False
        target_booking["候补序号"] = ""
        return booking, f"{target_name} 已具备{job_type}资质，不再占用名额，名额保持释放"

    session["已预约名额"] = int(session.get("已预约名额", 0)) + 1
    target_booking["补考场次"] = session_no
    target_booking["预约状态"] = BOOKING_RESERVED
    target_booking["status"] = BOOKING_RESERVED
    target_booking["pending"] = True
    target_booking["候补序号"] = ""
    target_booking["办理说明"] = f"由{source_person}释放的名额交接而来"
    return target_booking, f"名额已交接给{target_name}（{session_no}），原办理已取消"


# -----------------------------------------------------------------------------
# 5. 培训员签认补考合格：写入有效资质并释放该人占用的名额
# -----------------------------------------------------------------------------

def sign_pass(booking_id: int) -> tuple[dict[str, Any] | None, str]:
    booking = store.find("retake_booking", booking_id)
    if booking is None:
        return None, f"补考预约 {booking_id} 不存在"
    state = str(booking.get("预约状态", ""))
    if state in (BOOKING_PASSED, BOOKING_CANCELLED):
        return None, f"预约当前为「{state}」，不能再签认"

    person = str(booking.get("人员姓名", "")).strip()
    job_type = str(booking.get("工种", "")).strip()

    if valid_qualification(person, job_type) is not None:
        # 已在另一场合格：终止本候选，不再发放新资格；若占着名额则释放
        if state == BOOKING_RESERVED:
            _release_session_seat(str(booking.get("补考场次", "")))
        booking["预约状态"] = BOOKING_PASSED
        booking["status"] = BOOKING_PASSED
        booking["pending"] = False
        booking["候补序号"] = ""
        booking["办理说明"] = "签认时检测到该人员已持有效资质，未重复发证，名额已释放"
        return booking, f"{person} 已具备{job_type}有效资质，未重复发证；占用名额已释放"

    today_date = date.today()
    today = today_date.isoformat()
    qualification = {
        "id": _next_id("person_qualification"),
        "status": "有效",
        "pending": False,
        "abnormal": False,
        "人员姓名": person,
        "工种": job_type,
        "资质来源": f"补考合格（{booking.get('回执编号', '')}）",
        "取得日期": today,
        "有效期至": (today_date + timedelta(days=365 * 3)).isoformat(),
        "资质状态": "有效",
        "备注说明": f"培训员签认补考合格，关联场次 {booking.get('补考场次') or '另行安排'}",
    }
    store.rows("person_qualification").append(qualification)

    if state == BOOKING_RESERVED:
        _release_session_seat(str(booking.get("补考场次", "")))
    booking["预约状态"] = BOOKING_PASSED
    booking["status"] = BOOKING_PASSED
    booking["pending"] = False
    booking["候补序号"] = ""
    booking["办理说明"] = "补考合格已签认，有效资质已发放，名额已释放"
    return booking, f"已签认{person}{job_type}补考合格并发放有效资质，占用名额已释放"


def gap_detail(task_id: int) -> dict[str, Any] | None:
    """原候选/原缺项详情页：缺项信息 + 资质状态 + 下一场余位 + 该人办理中的回执。"""
    task = store.find("patrol_task", task_id)
    if task is None:
        return None
    gap = task_gap(task)
    job_type = required_job_type(task)
    person = str(task.get("执行人员", "")).strip()
    session = next_available_session(job_type) if job_type else None
    booking = active_booking_for(person, job_type) if person and job_type else None
    return {
        "task": task,
        "gap": gap,
        "is_gap": gap is not None,
        "要求工种": job_type,
        "执行人员": person,
        "has_qualification": bool(person and job_type and valid_qualification(person, job_type)),
        "next_session": session,
        "remaining_seats": _session_remaining(session) if session else 0,
        "active_booking": booking,
        "can_check_in": bool(person and job_type and valid_qualification(person, job_type)),
    }
