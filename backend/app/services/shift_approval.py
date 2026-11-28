"""现班核定领域服务：航线编排/值班台对当前班次船舶通航申请的核定登记。

能否办理、可办局部一段还是整条航线，均由航段恢复放行看板按关联的
《复核回执》判定。通用资源动作也委托看板领域服务，避免绕过回执校验
直接把申请改成「已核定」。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.release_board import release_board


class ShiftApprovalService(BaseModuleService):
    MODULE = "shift_approval"
    ENTITY = "现班核定"
    OPERATION_TERM = "核定通航"
    LIST_FIELDS = [
        "申请编号", "船舶名称", "申请航段", "申请范围", "关联航线", "提交时间",
        "登记编号", "负责人", "生效版本", "备注说明",
    ]
    REQUIRED_FIELDS = ["申请编号", "船舶名称", "申请航段", "申请范围", "关联航线", "提交时间"]
    STATUS_ORDER = ["待核定", "可先行办理", "已核定", "暂缓办理"]
    ACTION_RULES = {
        "标记先行办理": "可先行办理",
        "核定通航": "已核定",
        "暂缓办理": "暂缓办理",
    }
    NEGATIVE_ACTIONS = ["暂缓办理"]

    REF_FIELDS: list[str] = []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        """状态流转委托看板：核定/先行标记都要按有效回执裁决。"""
        if action == "核定通航":
            entry, message = release_board.process_approval(entry_id)
            # 看板判定暂缓时，通用动作路径也要体现为失败（专用路由按最终状态判定）
            if entry is not None and entry.get("status") != "已核定":
                return None, message
            return entry, message
        if action == "标记先行办理":
            return release_board.mark_local_ready(entry_id)
        # 「暂缓办理」保留通用流转，作为值班员人工挂起手段
        return super().run_action(entry_id, action)
