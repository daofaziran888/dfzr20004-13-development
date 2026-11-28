"""航段恢复放行看板领域服务。

把「航行事件处置结果 → 清障工单 → 禁令复核 → 航段复核回执 → 现班核定」
串成一条可核实的放行链，核心规则：

1. 有效复核必须对应航段上实际完成的清障，且与限制范围一致；
   清障覆盖不到、或仍有生效禁令的航段，不能出具「恢复放行」回执，
   也不能把回执直接扩展到隔壁航段（回执一航段一份）。
2. 航行事件结案不会自动解除仍有效的禁令；禁令只有在禁令复核后
   （season_ban 的「复核解除」动作）才进入「已解除」。
3. 已出具的回执固化适用区段、有效时间及当时依据（清障工单 + 禁令
   快照），不允许事后改写或扩段。
4. 现班核定按申请航段逐段匹配有效回执：局部申请可在所属航段拿到
   回执后先行办理；整条航线必须等途经每一段都有有效回执才能办。
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from app.store import store

# 回执自出具起的有效期
RECEIPT_VALID_HOURS = 24
TIME_FMT = "%Y-%m-%d %H:%M"


def _now() -> datetime:
    return datetime.now()


def _fmt(dt: datetime) -> str:
    return dt.strftime(TIME_FMT)


def _next_id(module: str) -> int:
    rows = store.rows(module)
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1


class ReleaseBoardService:
    """看板领域服务：不继承通用骨架，所有写操作都在这里做业务判断。"""

    # ── 基础查询 ──────────────────────────────────────────────────────

    def segments(self) -> list[dict[str, Any]]:
        return list(store.rows("waterway_segment"))

    def _segment(self, segment_id: int) -> dict[str, Any] | None:
        return store.find("waterway_segment", segment_id)

    def clearances_for(self, segment_id: int) -> list[dict[str, Any]]:
        return [
            row for row in store.rows("clearance_work")
            if int(row.get("segment_id", 0)) == segment_id
        ]

    def completed_clearance(self, segment_id: int) -> dict[str, Any] | None:
        """返回该航段最近一条已完成的清障工单，没有则 None。"""
        done = [
            row for row in self.clearances_for(segment_id)
            if row.get("status") == "已完成"
        ]
        return done[-1] if done else None

    def active_bans_for(self, segment_id: int) -> list[dict[str, Any]]:
        """仍在生效（已确认/待确认且未解除、未撤回）的航段禁令。"""
        return [
            row for row in store.rows("season_ban")
            if int(row.get("segment_id", 0)) == segment_id
            and row.get("status") in ("已确认", "待确认")
        ]

    def receipts_for(self, segment_id: int) -> list[dict[str, Any]]:
        return [
            row for row in store.rows("release_receipt")
            if int(row.get("segment_id", 0)) == segment_id
        ]

    def valid_receipt(self, segment_id: int) -> dict[str, Any] | None:
        """该航段当前仍在有效期内的放行回执。"""
        now = _now()
        for row in self.receipts_for(segment_id):
            if row.get("status") != "有效" or row.get("放行结论") != "恢复放行":
                continue
            try:
                end = datetime.strptime(str(row.get("有效截止")), TIME_FMT)
            except (TypeError, ValueError):
                continue
            if end >= now:
                return row
        return None

    def applications(self) -> list[dict[str, Any]]:
        return list(store.rows("release_application"))

    def approvals(self) -> list[dict[str, Any]]:
        return list(store.rows("shift_approval"))

    # ── 看板聚合视图 ──────────────────────────────────────────────────

    def board_overview(self) -> dict[str, Any]:
        segments_view = [self._segment_card(seg) for seg in self.segments()]
        applications_view = [self._application_card(app) for app in self.applications()]
        approvals_view = [self._approval_card(item) for item in self.approvals()]
        return {
            "generated_at": _fmt(_now()),
            "rule_notes": [
                "有效复核必须对应实际清障且与限制范围一致，回执一航段一份，不得扩到隔壁航段",
                "航行事件结案不自动解除仍有效的禁令，禁令须经复核解除后方可恢复放行",
                "已出具回执固化适用区段、有效时间及当时依据，不可改写",
                "现班核定按申请航段匹配有效回执：局部可先行，整条航线须各段齐备",
            ],
            "segments": segments_view,
            "applications": applications_view,
            "approvals": approvals_view,
            "receipts": list(store.rows("release_receipt")),
            "local_ready": [a for a in approvals_view if a.get("can_process_now") and a.get("申请范围") == "局部航段"],
            "whole_pending": [a for a in approvals_view if a.get("申请范围") == "整条航线" and a.get("status") != "已核定"],
        }

    def _segment_card(self, seg: dict[str, Any]) -> dict[str, Any]:
        segment_id = int(seg.get("id", 0))
        clearance = self.completed_clearance(segment_id)
        active_bans = self.active_bans_for(segment_id)
        receipt = self.valid_receipt(segment_id)
        can_release = clearance is not None and not active_bans
        if can_release:
            readiness = "可恢复放行" if receipt else "待出具回执"
        elif not clearance:
            readiness = "等待清障"
        else:
            readiness = "禁令待复核"
        return {
            **seg,
            "clearance": clearance,
            "active_bans": active_bans,
            "valid_receipt": receipt,
            "can_release": can_release,
            "readiness": readiness,
        }

    def _application_card(self, app: dict[str, Any]) -> dict[str, Any]:
        covered = self._application_segment_ids(app)
        per_segment = []
        released = 0
        for segment_id in covered:
            seg = self._segment(segment_id)
            receipt = self.valid_receipt(segment_id)
            if receipt:
                released += 1
            per_segment.append({
                "segment_id": segment_id,
                "航段名称": seg.get("航段名称") if seg else f"航段{segment_id}",
                "has_valid_receipt": receipt is not None,
                "receipt_id": receipt.get("id") if receipt else None,
                "blocked_by_ban": bool(self.active_bans_for(segment_id)),
                "clearance_done": self.completed_clearance(segment_id) is not None,
            })
        return {
            **app,
            "covered_segment_ids": covered,
            "per_segment": per_segment,
            "released_count": released,
            "total_count": len(covered),
            "is_partial": 0 < released < len(covered),
            "is_complete": covered and released == len(covered),
        }

    def _approval_card(self, item: dict[str, Any]) -> dict[str, Any]:
        segment_ids = self._approval_segment_ids(item)
        matched = []
        missing = []
        for segment_id in segment_ids:
            seg = self._segment(segment_id)
            receipt = self.valid_receipt(segment_id)
            name = seg.get("航段名称") if seg else f"航段{segment_id}"
            if receipt:
                matched.append({"segment_id": segment_id, "航段名称": name, "receipt_id": receipt.get("id")})
            else:
                missing.append({"segment_id": segment_id, "航段名称": name})
        return {
            **item,
            "segment_ids": segment_ids,
            "matched_receipts": matched,
            "missing_segments": missing,
            "can_process_now": bool(segment_ids) and not missing,
        }

    # ── 航段名解析：申请/核定文本里的航段 → segment_id ────────────────

    def _application_segment_ids(self, app: dict[str, Any]) -> list[int]:
        text = str(app.get("申请航段", ""))
        return [int(seg["id"]) for seg in self.segments() if self._segment_in_text(seg, text)]

    def _approval_segment_ids(self, item: dict[str, Any]) -> list[int]:
        text = str(item.get("申请航段", ""))
        return [int(seg["id"]) for seg in self.segments() if self._segment_in_text(seg, text)]

    def _segment_in_text(self, seg: dict[str, Any], text: str) -> bool:
        name = str(seg.get("航段名称", ""))
        if name and name in text:
            return True
        try:
            short = f"{name[0]}{name.split('-')[1][0]}段"
        except IndexError:
            return False
        return short in text

    # ── 动作 1：出具航段复核回执 ──────────────────────────────────────

    def issue_receipt(
        self,
        segment_id: int,
        *,
        operator: str = "值班员",
        application_id: int | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        seg = self._segment(segment_id)
        if seg is None:
            return None, f"航段 {segment_id} 不存在，无法复核"

        # 规则 1a：必须有对应本航段、已完成的实际清障
        clearance = self.completed_clearance(segment_id)
        if clearance is None:
            return None, f"{seg.get('航段名称')} 尚无完成的清障工单，不能出具恢复放行回执"

        # 规则 1b/2：仍有生效禁令时禁止放行（事件结案不会自动解除禁令）
        active_bans = self.active_bans_for(segment_id)
        if active_bans:
            ban = active_bans[0]
            return None, (
                f"{seg.get('航段名称')} 仍有生效禁令 {ban.get('登记编号')}（{ban.get('禁航原因')}），"
                "须先完成禁令复核解除，不能恢复放行"
            )

        # 已存在有效回执则直接返回，避免重复出具、保持凭证唯一
        existing = self.valid_receipt(segment_id)
        if existing is not None:
            return existing, f"{seg.get('航段名称')} 已持有有效回执 {existing.get('回执编号')}，无需重复出具"

        now = _now()
        receipt_id = _next_id("release_receipt")
        code = f"RCPT-{receipt_id:04d}"
        # 当时依据：把清障与禁令状态快照固化进回执，事后上游变更不影响本回执
        basis = (
            f"清障工单 {clearance.get('登记编号')}（批次 {clearance.get('清障批次')}，"
            f"{clearance.get('完成时间')} 完成：{clearance.get('清障结果')}）；"
            f"出具时无生效禁令（已核对禁限航台账）"
        )
        entry = {
            "id": receipt_id,
            "status": "有效",
            "pending": False,
            "abnormal": False,
            "segment_id": segment_id,
            "clearance_work_id": clearance.get("id"),
            "release_application_id": application_id,
            "season_ban_id": None,
            "回执编号": code,
            "适用区段": seg.get("航段名称"),
            "放行结论": "恢复放行",
            "有效起始": _fmt(now),
            "有效截止": _fmt(now + timedelta(hours=RECEIPT_VALID_HOURS)),
            "出具时间": _fmt(now),
            "当时依据": basis,
            "登记编号": code,
            "负责人": operator,
            "生效版本": "v1.0",
            "备注说明": "仅限适用区段，不延伸至相邻航段",
        }
        store.rows("release_receipt").append(entry)
        self._refresh_application_status(application_id)
        return entry, f"已为{seg.get('航段名称')}出具复核回执 {code}（恢复放行）"

    def _refresh_application_status(self, application_id: int | None) -> None:
        if application_id is None:
            return
        app = store.find("release_application", application_id)
        if app is None:
            return
        card = self._application_card(app)
        if card["is_complete"]:
            app["status"] = "全部放行"
            app["pending"] = False
        elif card["released_count"] > 0:
            app["status"] = "部分放行"
            app["pending"] = True
        else:
            app["status"] = "待复核"
            app["pending"] = True

    def refresh_application(self, application_id: int) -> tuple[dict[str, Any] | None, str]:
        """按各航段实际有效回执重算申请进度，供通用资源动作复用，避免人工误标。"""
        app = store.find("release_application", application_id)
        if app is None:
            return None, f"恢复放行申请 {application_id} 不存在或已归档"
        self._refresh_application_status(application_id)
        card = self._application_card(app)
        return app, (
            f"申请进度已按实际回执重算：{card['released_count']}/{card['total_count']} 段放行，"
            f"当前状态「{app['status']}」"
        )

    # ── 动作 2：禁令复核解除（事件结案不会走到这里，必须人工复核） ────

    def review_ban(self, ban_id: int, *, operator: str = "值班员") -> tuple[dict[str, Any] | None, str]:
        ban = store.find("season_ban", ban_id)
        if ban is None:
            return None, f"禁令 {ban_id} 不存在或已归档"
        if ban.get("status") == "已解除":
            return ban, f"禁令 {ban.get('登记编号')} 已解除，无需重复复核"
        if ban.get("status") not in ("已确认", "待确认"):
            return None, f"禁令 {ban.get('登记编号')} 当前状态 {ban.get('status')}，不在可复核范围"
        ban["status"] = "已解除"
        ban["pending"] = False
        ban["abnormal"] = False
        ban["复核人"] = operator
        ban["复核时间"] = _fmt(_now())
        return ban, f"禁令 {ban.get('登记编号')} 经复核已解除，对应航段可进入放行复核"

    # ── 动作 3：现班核定（按关联回执判定可办局部一段还是整条航线） ────

    def process_approval(self, approval_id: int) -> tuple[dict[str, Any] | None, str]:
        item = store.find("shift_approval", approval_id)
        if item is None:
            return None, f"现班核定 {approval_id} 不存在或已归档"
        if item.get("status") == "已核定":
            return item, f"核定 {item.get('申请编号')} 已办结，凭证保持不变"

        card = self._approval_card(item)
        segment_ids = card["segment_ids"]
        if not segment_ids:
            return None, f"核定 {item.get('申请编号')} 未匹配到任何在册航段，无法办理"

        if card["missing_segments"]:
            missing_names = "、".join(seg["航段名称"] for seg in card["missing_segments"])
            item["status"] = "暂缓办理"
            item["pending"] = True
            item["abnormal"] = False
            item["暂缓原因"] = f"以下航段尚无有效放行回执：{missing_names}"
            return item, (
                f"{item.get('船舶名称')} 的申请途经 {missing_names} 暂无有效回执，暂缓办理；"
                "局部申请可在所属航段取得回执后先行办理"
            )

        # 全部途经航段均有有效回执 → 出具核定，逐段登记所依据的回执
        now = _now()
        receipt_refs = "；".join(
            f"{m['航段名称']}←回执#{m['receipt_id']}" for m in card["matched_receipts"]
        )
        item["status"] = "已核定"
        item["pending"] = False
        item["abnormal"] = False
        item["核定时间"] = _fmt(now)
        item["核定依据"] = receipt_refs
        item["关联回执"] = [m["receipt_id"] for m in card["matched_receipts"]]
        scope = "整条航线" if item.get("申请范围") == "整条航线" else "局部航段"
        return item, (
            f"{item.get('船舶名称')}（{scope}）核定通过，依据回执：{receipt_refs}"
        )

    def mark_local_ready(self, approval_id: int) -> tuple[dict[str, Any] | None, str]:
        """看板区分：把已具备回执、可先行办理的局部申请标记出来。"""
        item = store.find("shift_approval", approval_id)
        if item is None:
            return None, f"现班核定 {approval_id} 不存在或已归档"
        card = self._approval_card(item)
        if item.get("申请范围") != "局部航段":
            return None, "仅局部航段申请可标记为先行办理，整条航线申请须等待整段复核"
        if not card["can_process_now"]:
            missing = "、".join(seg["航段名称"] for seg in card["missing_segments"])
            return None, f"所属航段（{missing}）尚无有效回执，暂不能先行办理"
        item["status"] = "可先行办理"
        item["pending"] = True
        return item, f"{item.get('船舶名称')} 已标记为可先行办理（局部航段回执齐备）"


release_board = ReleaseBoardService()
