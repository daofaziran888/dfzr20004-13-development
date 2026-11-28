"""禁限航管理领域服务：关联航段（segment）或航线（route）。

禁令只能通过「复核解除」动作进入「已解除」；航行事件结案、清障完成
都不会自动解除仍在生效的禁令（该约束在航段恢复放行看板服务里强制）。
"""
from __future__ import annotations

from app.services.base import BaseModuleService


class SeasonBanService(BaseModuleService):
    MODULE = "season_ban"
    ENTITY = "禁限航令"
    OPERATION_TERM = "发布禁令"
    LIST_FIELDS = ["禁航河段", "禁航原因", "开始时间", "结束时间", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["禁航河段", "禁航原因", "开始时间", "结束时间"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已解除", "已撤回"]
    ACTION_RULES = {
        "发布禁令": "已确认",
        "提交确认": "待确认",
        "复核解除": "已解除",
        "撤回记录": "已撤回",
    }
    NEGATIVE_ACTIONS = []

    REF_FIELDS = ["route_id", "segment_id"]

    def run_action(self, entry_id: int, action: str):
        """「复核解除」走看板统一规则并留复核人/复核时间；其余动作沿用通用流转。"""
        if action == "复核解除":
            # 延迟导入，避免与 release_board 模块形成加载期循环
            from app.services.release_board import release_board

            return release_board.review_ban(entry_id)
        return super().run_action(entry_id, action)
