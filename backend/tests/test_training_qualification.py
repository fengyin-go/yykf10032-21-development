"""培训缺项与补考联动集成测试。

覆盖剧情：
1. 巡检任务按计划要求工种 + 实际执行人资质定位培训缺项（新增「培训缺项」筛选）；
2. 调度从待签到任务开出补考定位回执，人员培训模块凭回执办理限额补考；
3. 同一场限额补考的并发收口：签认合格后旧候选不能再取得新考试资格；
4. 已占名额可单独取消（释放）或交接给候补/指定人员；
5. 签认合格后资质释放，原班次可接续核对与签到；
6. 仅有机修培训记录的人员执行电工任务，签到时资格校验失败。
"""
from __future__ import annotations

import importlib
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _reload_all():
    import app.seed
    importlib.reload(app.seed)
    import app.store
    importlib.reload(app.store)
    import app.services.qualification
    importlib.reload(app.services.qualification)
    from app.store import store as fresh
    return fresh


@pytest.fixture()
def store():
    fresh = _reload_all()
    yield fresh


ELECTRICIAN_SESSION = 1   # RT-2026-001 电工，名额 1
ELECTRICIAN_SESSION_2 = 2  # RT-2026-002 电工，名额 3
TASK_LI = 2               # 李四，PLAN-002 电工，待签到
TASK_ZHAO = 6             # 赵六，PLAN-006 电工，待签到


class TestTrainingGap:
    def test_gap_filter_finds_pending_signin_tasks(self, store):
        """缺项只来自待签到任务，且按计划要求工种对照实际执行人。"""
        from app.services.qualification import list_gaps
        from app.services import service_for

        gaps = list_gaps()
        gap_task_ids = {item["task_id"] for item in gaps}
        # 两名巡检员（李四、赵六）都缺电工资质
        assert gap_task_ids == {TASK_LI, TASK_ZHAO}
        assert all(item["要求工种"] == "电工" for item in gaps)

        # 巡检任务列表服务支持「培训缺项」虚拟筛选，并保留分页结构
        svc = service_for("patrol_task")
        items, total = svc.list_entries(filters={"培训缺项": "是"}, page=1, size=1)
        assert total == 2
        assert len(items) == 1  # 第一页只放一条，模拟翻到第二页
        items_p2, _ = svc.list_entries(filters={"培训缺项": "是"}, page=2, size=1)
        assert len(items_p2) == 1
        assert {items[0]["id"], items_p2[0]["id"]} == {TASK_LI, TASK_ZHAO}

    def test_gap_filter_by_person(self, store):
        from app.services.qualification import list_gaps
        only = list_gaps(person="赵六")
        assert len(only) == 1
        assert only[0]["执行人员"] == "赵六"

    def test_qualified_executor_is_not_gap(self, store):
        """王五持机修工资质执行要求机修工的任务，不构成缺项。"""
        from app.services.qualification import task_gap
        # 任务3 是巡检中（非待签到），先置为待签到再判断
        task3 = store.find("patrol_task", 3)
        task3["status"] = "待签到"
        assert task_gap(task3) is None

    def test_gap_uses_actual_executor_and_plan_job_type(self, store):
        """缺项以该班计划要求工种和任务上的实际执行人为准。"""
        from app.services.qualification import task_gap
        task = store.find("patrol_task", TASK_LI)
        task["执行人员"] = "周八"  # 周八持电工证
        assert task_gap(task) is None
        task["执行人员"] = "孙七"  # 孙七仅机修
        gap = task_gap(task)
        assert gap is not None
        assert gap["执行人员"] == "孙七"
        assert gap["要求工种"] == "电工"


class TestReceiptAndQuotaBooking:
    def test_create_receipt_from_pending_task(self, store):
        from app.services import qualification as q
        booking, msg = q.create_receipt(TASK_LI)
        assert booking is not None
        assert booking["预约状态"] == "待定位"
        assert booking["人员姓名"] == "李四"
        assert booking["工种"] == "电工"
        assert booking["来源任务"] == TASK_LI
        assert "定位回执" in msg

    def test_duplicate_receipt_rejected(self, store):
        from app.services import qualification as q
        first, _ = q.create_receipt(TASK_LI)
        second, msg = q.create_receipt(TASK_LI)
        assert second["id"] == first["id"]
        assert "已存在" in msg

    def test_receipt_requires_pending_signin(self, store):
        from app.services import qualification as q
        booking, _ = q.create_receipt(3)  # 任务3 是巡检中
        assert booking is None

    def test_quota_booking_takes_last_seat(self, store):
        from app.services import qualification as q
        receipt, _ = q.create_receipt(TASK_LI)
        booking, msg = q.submit_booking(receipt["id"], ELECTRICIAN_SESSION)
        assert booking["预约状态"] == "已预约"
        session = store.find("retake_session", ELECTRICIAN_SESSION)
        assert session["已预约名额"] == 1
        assert session["名额上限"] - session["已预约名额"] == 0
        assert "剩余0席" in msg

    def test_full_session_moves_second_person_to_waiting(self, store):
        """下一场只剩一席：第一人占住后，第二人提交进入候补。"""
        from app.services import qualification as q
        li_receipt, _ = q.create_receipt(TASK_LI)
        q.submit_booking(li_receipt["id"], ELECTRICIAN_SESSION)

        zhao_receipt, _ = q.create_receipt(TASK_ZHAO)
        booking, msg = q.submit_booking(zhao_receipt["id"], ELECTRICIAN_SESSION)
        assert booking["预约状态"] == "候补"
        assert booking["候补序号"] == 1
        assert "候补" in msg
        # 候补不占名额
        session = store.find("retake_session", ELECTRICIAN_SESSION)
        assert session["已预约名额"] == 1

    def test_wrong_job_type_session_rejected(self, store):
        from app.services import qualification as q
        receipt, _ = q.create_receipt(TASK_LI)
        # 场次3 是机修工
        booking, _ = q.submit_booking(receipt["id"], 3)
        assert booking is None


class TestConcurrentSignOff:
    def test_sign_pass_releases_qualification_and_seat(self, store):
        """培训员签认合格：发资质、释放名额，巡检签到随即可读。"""
        from app.services import qualification as q
        from app.services import service_for

        receipt, _ = q.create_receipt(TASK_LI)
        q.submit_booking(receipt["id"], ELECTRICIAN_SESSION)

        signed, msg = q.sign_pass(receipt["id"])
        assert signed["预约状态"] == "合格"
        assert "有效资质" in msg
        # 名额释放
        session = store.find("retake_session", ELECTRICIAN_SESSION)
        assert session["已预约名额"] == 0
        # 资质写入
        assert q.valid_qualification("李四", "电工") is not None
        # 原班次可接续签到
        svc = service_for("patrol_task")
        task, sign_msg = svc.run_action(TASK_LI, "签到巡检")
        assert task is not None
        assert task["status"] == "巡检中"

    def test_old_candidate_cannot_get_new_quota_after_pass(self, store):
        """签认合格以后，旧候选不能再给这人发新的考试资格。"""
        from app.services import qualification as q

        # 李四在第二场（另一场）已有一条待定位回执
        li_receipt, _ = q.create_receipt(TASK_LI)
        # 培训员签认他已补考合格（走第二场的预约路径，模拟另一场考试）
        q.submit_booking(li_receipt["id"], ELECTRICIAN_SESSION_2)
        q.sign_pass(li_receipt["id"])
        assert q.valid_qualification("李四", "电工") is not None

        # 旧候选（限额场 RT-2026-001 的待办）再提交，必须被拦下
        stale, _ = q.create_receipt(TASK_LI)  # 已合格，开不出新回执
        assert stale is None

        # 直接对一条已存在的待定位记录（人为构造）提交也应被拦
        rows = store.rows("retake_booking")
        rows.append({
            "id": 99, "status": "待定位", "pending": True, "abnormal": False,
            "回执编号": "RCPT-STALE", "人员姓名": "李四", "工种": "电工",
            "来源任务": TASK_LI, "关联计划": "PLAN-002", "补考场次": "",
            "预约状态": "待定位", "候补序号": "", "办理说明": "",
        })
        booking, msg = q.submit_booking(99, ELECTRICIAN_SESSION)
        assert booking is None
        assert "不能再发放新的考试资格" in msg
        # 没有新资质产生，也没有占名额
        session = store.find("retake_session", ELECTRICIAN_SESSION)
        assert session["已预约名额"] == 0

    def test_cancel_then_handover_full_narrative(self, store):
        """完整剧情：赵六候补 → 李四另一场合格并在限额场取消释放 → 赵六从原缺项定位顶席 → 合格签到。"""
        from app.services import qualification as q
        from app.services import service_for

        # 调度翻页：先给李四（第一页候选）预约限额场，赵六进候补
        li_receipt, _ = q.create_receipt(TASK_LI)
        li_booking, _ = q.submit_booking(li_receipt["id"], ELECTRICIAN_SESSION)
        zhao_receipt, _ = q.create_receipt(TASK_ZHAO)
        zhao_booking, _ = q.submit_booking(zhao_receipt["id"], ELECTRICIAN_SESSION)
        assert zhao_booking["预约状态"] == "候补"

        # 给已翻到的第二人（赵六）送预约的同时，李四在另一场已合格
        # （李四在第二场另开回执并完成补考签认）
        li_alt_rows = store.rows("retake_booking")
        li_alt_rows.append({
            "id": 91, "status": "待定位", "pending": True, "abnormal": False,
            "回执编号": "RCPT-LI-ALT", "人员姓名": "李四", "工种": "电工",
            "来源任务": TASK_LI, "关联计划": "PLAN-002", "补考场次": "",
            "预约状态": "待定位", "候补序号": "", "办理说明": "另一场补考",
        })
        q.submit_booking(91, ELECTRICIAN_SESSION_2)
        q.sign_pass(91)
        assert q.valid_qualification("李四", "电工") is not None

        # 李四在限额场的旧预约仍占着席：办理取消，名额单独释放（不自动递补）
        cancelled, cancel_msg = q.cancel_booking(li_booking["id"])
        assert cancelled["预约状态"] == "已取消"
        assert "释放" in cancel_msg
        session = store.find("retake_session", ELECTRICIAN_SESSION)
        assert session["已预约名额"] == 0
        # 赵六仍是候补，未被自动递补
        assert store.find("retake_booking", zhao_booking["id"])["预约状态"] == "候补"

        # 详情页核对：赵六当前还不能签到，仍须等释放后的名额办理
        detail = q.gap_detail(TASK_ZHAO)
        assert detail["is_gap"] is True
        assert detail["can_check_in"] is False
        assert detail["active_booking"]["预约状态"] == "候补"
        assert detail["remaining_seats"] == 1  # 下一场（限额场）现已空出一席

        # 赵六申请那席补考：先取消候补，再从原缺项重开回执定位名额交接
        q.cancel_booking(zhao_booking["id"])
        new_receipt, receipt_msg = q.create_receipt(TASK_ZHAO)
        assert new_receipt is not None
        assert "定位回执" in receipt_msg
        seated, seat_msg = q.submit_booking(new_receipt["id"], ELECTRICIAN_SESSION)
        assert seated["预约状态"] == "已预约"
        assert "剩余0席" in seat_msg

        # 补考办理完成：赵六合格，原班次（任务6）接续核对与签到
        q.sign_pass(seated["id"])
        assert q.valid_qualification("赵六", "电工") is not None
        detail_after = q.gap_detail(TASK_ZHAO)
        assert detail_after["is_gap"] is False
        assert detail_after["can_check_in"] is True
        svc = service_for("patrol_task")
        task, _ = svc.run_action(TASK_ZHAO, "签到巡检")
        assert task["status"] == "巡检中"

    def test_handover_to_waitlist_promotes_first_waiting(self, store):
        """已占名额交接：未指定人员时交给同场次最靠前候补。"""
        from app.services import qualification as q

        li_receipt, _ = q.create_receipt(TASK_LI)
        li_booking, _ = q.submit_booking(li_receipt["id"], ELECTRICIAN_SESSION)
        zhao_receipt, _ = q.create_receipt(TASK_ZHAO)
        zhao_booking, _ = q.submit_booking(zhao_receipt["id"], ELECTRICIAN_SESSION)
        assert zhao_booking["预约状态"] == "候补"

        handed, msg = q.handover_booking(li_booking["id"])  # 不指定人，交候补第一
        assert handed["id"] == zhao_booking["id"]
        assert handed["预约状态"] == "已预约"
        assert "赵六" in msg
        # 原办理已取消，名额仍只占一席
        assert store.find("retake_booking", li_booking["id"])["预约状态"] == "已取消"
        session = store.find("retake_session", ELECTRICIAN_SESSION)
        assert session["已预约名额"] == 1

    def test_handover_to_named_person_from_gap(self, store):
        """从原缺项定位把名额交给指定人员。"""
        from app.services import qualification as q
        li_receipt, _ = q.create_receipt(TASK_LI)
        li_booking, _ = q.submit_booking(li_receipt["id"], ELECTRICIAN_SESSION)

        handed, msg = q.handover_booking(li_booking["id"], target_person="赵六")
        assert handed["人员姓名"] == "赵六"
        assert handed["预约状态"] == "已预约"
        assert handed["补考场次"] == "RT-2026-001"

    def test_cancel_only_releases_without_auto_promotion(self, store):
        """单独取消只释放名额，不自动递补候补。"""
        from app.services import qualification as q
        li_receipt, _ = q.create_receipt(TASK_LI)
        li_booking, _ = q.submit_booking(li_receipt["id"], ELECTRICIAN_SESSION)
        zhao_receipt, _ = q.create_receipt(TASK_ZHAO)
        zhao_booking, _ = q.submit_booking(zhao_receipt["id"], ELECTRICIAN_SESSION)

        q.cancel_booking(li_booking["id"])
        session = store.find("retake_session", ELECTRICIAN_SESSION)
        assert session["已预约名额"] == 0
        assert store.find("retake_booking", zhao_booking["id"])["预约状态"] == "候补"


class TestSignInGuard:
    def test_machine_repair_only_person_fails_electrician_checkin(self, store):
        """只具机修培训记录的孙七执行电工任务，签到查出对应工种资格校验失败。"""
        from app.services import service_for
        # 孙七仅有机修工资质
        from app.services.qualification import valid_qualification
        assert valid_qualification("孙七", "机修工") is not None
        assert valid_qualification("孙七", "电工") is None

        task = store.find("patrol_task", TASK_LI)
        task["执行人员"] = "孙七"
        svc = service_for("patrol_task")
        entry, msg = svc.run_action(TASK_LI, "签到巡检")
        assert entry is None
        assert "签到校验失败" in msg
        assert "电工" in msg
        # 任务状态保持待签到
        assert store.find("patrol_task", TASK_LI)["status"] == "待签到"

    def test_checkin_blocked_then_pass_after_retake(self, store):
        """缺项人员补考合格前签到被拦，合格后同一条任务可签到。"""
        from app.services import qualification as q
        from app.services import service_for
        svc = service_for("patrol_task")

        blocked, _ = svc.run_action(TASK_ZHAO, "签到巡检")
        assert blocked is None

        receipt, _ = q.create_receipt(TASK_ZHAO)
        booking, _ = q.submit_booking(receipt["id"], ELECTRICIAN_SESSION)
        q.sign_pass(booking["id"])

        task, _ = svc.run_action(TASK_ZHAO, "签到巡检")
        assert task["status"] == "巡检中"
