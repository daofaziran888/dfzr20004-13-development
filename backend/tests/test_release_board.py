"""航段恢复放行看板业务测试。

覆盖场景：甲乙/乙丙两段同次清障、乙丙另有独立限航令；
清障组申请两段一并恢复；现班同时收到只走甲乙的局部核定与走全程的整段核定。

核心规则：
- 事件结案不自动解除仍有效的禁令；
- 有效复核必须对应实际清障且与限制范围一致，回执不能扩到隔壁航段；
- 回执固化适用区段、有效时间及当时依据；
- 局部申请可先行办理，整条航线必须等各段回执齐备；
- 现场最终核对：只走甲乙的船拿到甲乙有效回执并完成核定，全程船随后完成。
"""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.services.release_board import release_board

client = TestClient(app)

SEG_JIAYI = 1   # 甲港-乙港段
SEG_YIBING = 2  # 乙港-丙港段
BAN_YIBING = 4  # SEAS-0004 乙丙独立限航令
APP_WHOLE = 1   # 两段一并恢复申请
APPROVAL_LOCAL = 1  # 川江先行06号，只走甲乙
APPROVAL_WHOLE = 2  # 川江全程08号，走全程


def _post(path: str, payload: dict | None = None) -> dict:
    resp = client.post(path, json=payload or {})
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_board_seed_state():
    """看板初始：两段清障均完成；乙丙禁令生效；尚无回执；两份核定待办。"""
    overview = client.get("/api/release-board/overview").json()
    cards = {seg["id"]: seg for seg in overview["segments"]}

    jiayi = cards[SEG_JIAYI]
    yibing = cards[SEG_YIBING]
    assert jiayi["clearance"]["status"] == "已完成"
    assert yibing["clearance"]["status"] == "已完成"
    # 同次清障：两条工单同一批次
    assert jiayi["clearance"]["清障批次"] == yibing["clearance"]["清障批次"]

    assert jiayi["active_bans"] == []
    assert jiayi["can_release"] is True
    assert len(yibing["active_bans"]) == 1
    assert yibing["active_bans"][0]["id"] == BAN_YIBING
    assert yibing["can_release"] is False
    assert yibing["readiness"] == "禁令待复核"

    # 事件已结案，但禁令没有被自动解除
    ban = client.get(f"/api/season_ban/{BAN_YIBING}").json()
    assert ban["status"] == "已确认"

    assert overview["receipts"] == []
    statuses = {a["id"]: a["status"] for a in overview["approvals"]}
    assert statuses[APPROVAL_LOCAL] == "待核定"
    assert statuses[APPROVAL_WHOLE] == "待核定"


def test_cannot_release_yibing_while_ban_active():
    """乙丙段禁令生效期间，出具恢复放行回执必须被拒，且不得扩段。"""
    result = _post(f"/api/release-board/segments/{SEG_YIBING}/receipts", {"segment_id": SEG_YIBING})
    assert result["ok"] is False
    assert "禁令" in result["message"]
    # 未产生任何乙丙回执
    assert release_board.valid_receipt(SEG_YIBING) is None


def test_issue_receipt_requires_actual_clearance():
    """没有实际清障的航段不能出具回执（复核必须对应实际清障）。"""
    # 新建一条无清障工单的航段
    resp = client.post("/api/waterway_segment", json={"values": {
        "航段名称": "丙港-丁港段", "起点": "丙港", "终点": "丁港",
    }})
    new_id = resp.json()["entry"]["id"]
    result = _post(f"/api/release-board/segments/{new_id}/receipts", {"segment_id": new_id})
    assert result["ok"] is False
    assert "清障" in result["message"]


def test_receipt_does_not_extend_to_neighbor_segment():
    """甲乙段回执只适用甲乙，不能让乙丙或全程申请放行。"""
    result = _post(f"/api/release-board/segments/{SEG_JIAYI}/receipts",
                   {"segment_id": SEG_JIAYI, "application_id": APP_WHOLE})
    assert result["ok"] is True
    receipt = result["entry"]
    assert receipt["适用区段"] == "甲港-乙港段"
    assert receipt["放行结论"] == "恢复放行"
    assert receipt["segment_id"] == SEG_JIAYI

    # 隔壁乙丙段仍然没有有效回执
    assert release_board.valid_receipt(SEG_YIBING) is None

    # 整段申请进入「部分放行」而非全部放行
    app_row = client.get(f"/api/release_application/{APP_WHOLE}").json()
    assert app_row["status"] == "部分放行"

    overview = client.get("/api/release-board/overview").json()
    app_card = next(a for a in overview["applications"] if a["id"] == APP_WHOLE)
    assert app_card["is_partial"] is True
    assert app_card["is_complete"] is False


def test_receipt_preserves_scope_time_and_basis():
    """已出具回执保留适用区段、有效时间及当时依据，重复出具返回原凭证。"""
    receipt = release_board.valid_receipt(SEG_JIAYI)
    assert receipt is not None
    assert receipt["适用区段"]
    assert receipt["有效起始"] and receipt["有效截止"]
    assert "清障工单" in receipt["当时依据"]
    assert receipt["status"] == "有效"

    # 重复出具不产生第二条，凭证保持
    again = _post(f"/api/release-board/segments/{SEG_JIAYI}/receipts", {"segment_id": SEG_JIAYI})
    assert again["entry"]["id"] == receipt["id"]
    assert client.get("/api/release_receipt").json()["total"] == 1


def test_local_approval_can_process_first():
    """只走甲乙的现班申请：回执齐备，可先行办理并完成核定。"""
    # 看板先区分出可先行办理的局部申请
    mark = _post(f"/api/release-board/approvals/{APPROVAL_LOCAL}/mark-local-ready")
    assert mark["ok"] is True
    assert mark["entry"]["status"] == "可先行办理"

    processed = _post(f"/api/release-board/approvals/{APPROVAL_LOCAL}/process")
    assert processed["ok"] is True
    entry = processed["entry"]
    assert entry["status"] == "已核定"
    assert entry["关联回执"] == [release_board.valid_receipt(SEG_JIAYI)["id"]]
    assert "甲港-乙港段" in entry["核定依据"]


def test_whole_route_approval_blocked_until_ban_reviewed():
    """走全程的船：乙丙禁令未复核前必须暂缓，不能随甲乙回执一起办。"""
    blocked = _post(f"/api/release-board/approvals/{APPROVAL_WHOLE}/process")
    assert blocked["ok"] is False
    assert blocked["entry"]["status"] == "暂缓办理"
    assert "乙港-丙港段" in blocked["message"]

    # 仅解除禁令还不够：乙丙仍缺回执，整段核定继续暂缓
    ban_review = _post(f"/api/release-board/bans/{BAN_YIBING}/review")
    assert ban_review["ok"] is True
    assert client.get(f"/api/season_ban/{BAN_YIBING}").json()["status"] == "已解除"

    still_blocked = _post(f"/api/release-board/approvals/{APPROVAL_WHOLE}/process")
    assert still_blocked["ok"] is False
    assert still_blocked["entry"]["status"] == "暂缓办理"


def test_full_flow_after_ban_review_and_second_receipt():
    """禁令复核解除 → 乙丙回执出具 → 整段申请全部放行 → 全程船核定通过。"""
    # 乙丙清障已在 seed 完成，禁令已在上一用例解除，此时可出回执
    result = _post(f"/api/release-board/segments/{SEG_YIBING}/receipts",
                   {"segment_id": SEG_YIBING, "application_id": APP_WHOLE})
    assert result["ok"] is True
    yibing_receipt = result["entry"]
    assert yibing_receipt["适用区段"] == "乙港-丙港段"
    # 当时依据记录清障工单；且出具时禁令已解除、无生效禁令
    assert "清障工单" in yibing_receipt["当时依据"]

    # 整段申请转为全部放行
    app_row = client.get(f"/api/release_application/{APP_WHOLE}").json()
    assert app_row["status"] == "全部放行"

    # 全程船核定通过，核定依据逐段挂回执
    done = _post(f"/api/release-board/approvals/{APPROVAL_WHOLE}/process")
    assert done["ok"] is True
    entry = done["entry"]
    assert entry["status"] == "已核定"
    assert len(entry["关联回执"]) == 2

    overview = client.get("/api/release-board/overview").json()
    # 看板区分：已无未办完的整段申请，局部/整段均已办结
    assert overview["whole_pending"] == []
    finalized = {a["id"]: a["status"] for a in overview["approvals"]}
    assert finalized[APPROVAL_LOCAL] == "已核定"
    assert finalized[APPROVAL_WHOLE] == "已核定"


def test_ban_review_idempotent_and_guarded():
    """禁令复核接口对不存在/已解除的情形有明确守卫。"""
    # 上一用例已解除，重复复核返回原凭证而非报错
    again = _post(f"/api/release-board/bans/{BAN_YIBING}/review")
    assert again["ok"] is True
    missing = _post("/api/release-board/bans/9999/review")
    assert missing["ok"] is False


def test_generic_endpoints_cannot_bypass_board_rules():
    """通用资源接口不能绕看看板校验：回执禁通用登记，核定/禁令仍走看板规则。"""
    # 1. 复核回执不允许通用登记（避免无清障/无视禁令直接造凭证）
    resp = client.post("/api/release_receipt", json={"values": {
        "回执编号": "FAKE", "适用区段": "甲港-乙港段", "有效起始": "2026-11-28 12:00",
        "放行结论": "恢复放行", "当时依据": "无",
    }})
    data = resp.json()
    assert data["ok"] is False
    assert "看板" in data["message"]

    # 2. 回执无通用动作可改写
    act = client.post("/api/release_receipt/1/actions", json={"action": "核定通航"})
    assert act.json()["ok"] is False

    # 3. 通用「复核解除」同样委托看板规则，并写入复核留痕
    # 先新登记一条生效禁令再解除
    ban_id = client.post("/api/season_ban", json={"values": {
        "禁航河段": "测试段(临时)", "禁航原因": "演练",
        "开始时间": "2026-11-28 08:00", "结束时间": "另行通知",
        "segment_id": SEG_JIAYI,
    }}).json()["entry"]["id"]
    client.post(f"/api/season_ban/{ban_id}/actions", json={"action": "发布禁令"})
    review = client.post(f"/api/season_ban/{ban_id}/actions", json={"action": "复核解除"})
    assert review.json()["ok"] is True
    ban = client.get(f"/api/season_ban/{ban_id}").json()
    assert ban["status"] == "已解除"
    assert ban.get("复核时间")


def test_generic_application_action_recomputes_from_receipts():
    """通用「标记全部放行」不能绕过回执：进度必须按实际有效回执重算。"""
    # 此时 seed 申请已在前面的用例走到全部放行；新建一个只覆盖甲乙的申请验证
    app_id = client.post("/api/release_application", json={"values": {
        "申请编号": "RLS-APP-GUARD", "申请航段": "甲港-乙港段",
        "申请类型": "单段恢复", "清障批次": "CLR-2026-1128", "提交时间": "2026-11-28 12:00",
    }}).json()["entry"]["id"]
    # 甲乙段已有有效回执 → 重算应为全部放行
    r = client.post(f"/api/release_application/{app_id}/actions",
                    json={"action": "标记全部放行"}).json()
    assert r["ok"] is True
    assert r["entry"]["status"] == "全部放行"

    # 人工再点「标记部分放行」也不会把已全部放行的进度改回去（仍按回执重算）
    r2 = client.post(f"/api/release_application/{app_id}/actions",
                     json={"action": "标记部分放行"}).json()
    assert r2["entry"]["status"] == "全部放行"


def test_generic_approval_action_still_requires_receipts():
    """即使走通用资源动作「核定通航」，也必须满足看板回执校验。"""
    # 新建一条走全程的核定，乙丙回执虽已出具但这里用一个无清障的新航段制造缺口
    new_seg = client.post("/api/waterway_segment", json={"values": {
        "航段名称": "丁港-戊港段", "起点": "丁港", "终点": "戊港",
    }}).json()["entry"]["id"]
    approval_id = client.post("/api/shift_approval", json={"values": {
        "申请编号": "SHFT-GUARD-1", "船舶名称": "守卫测试船",
        "申请航段": "甲港-乙港段、丁港-戊港段", "申请范围": "整条航线",
        "关联航线": "甲港→丁港", "提交时间": "2026-11-28 11:00",
    }}).json()["entry"]["id"]
    result = client.post(f"/api/shift_approval/{approval_id}/actions",
                         json={"action": "核定通航"}).json()
    # 委托看板：丁戊段无回执，不能核定（通用动作按约定返回 ok=False、entry=None）
    assert result["ok"] is False
    assert "丁港-戊港段" in result["message"]
    assert client.get(f"/api/shift_approval/{approval_id}").json()["status"] == "暂缓办理"
    assert new_seg  # 新航段已建立，供断言引用
