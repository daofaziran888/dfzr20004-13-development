"""航段恢复放行复核回执领域服务。

回执是看板出具的核心凭证，只按单个航段登记，且一经出具即为历史凭证：
必须保留适用区段、有效时间及当时依据（清障工单 + 禁令状态快照），
不允许通过通用动作改写到别的航段或扩展适用范围。

回执只能由「航段恢复放行看板」在清障与禁令校验通过后出具
（见 release_board.ReleaseBoardService.issue_receipt），
本服务关闭通用登记与通用动作，避免绕过业务校验直接造凭证。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService


class ReleaseReceiptService(BaseModuleService):
    MODULE = "release_receipt"
    ENTITY = "复核回执"
    OPERATION_TERM = "出具回执"
    LIST_FIELDS = [
        "回执编号", "适用区段", "有效起始", "有效截止", "放行结论",
        "当时依据", "出具时间", "登记编号", "负责人", "生效版本", "备注说明",
    ]
    REQUIRED_FIELDS = ["回执编号", "适用区段", "有效起始", "放行结论", "当时依据"]
    # 回执出具后即固化，状态只随有效期自然失效，不提供人工改写动作。
    STATUS_ORDER = ["有效", "已失效"]
    ACTION_RULES: dict[str, str] = {}
    NEGATIVE_ACTIONS: list[str] = []

    REF_FIELDS = ["segment_id", "clearance_work_id", "release_application_id", "season_ban_id"]

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        """禁止通用登记：回执必须经看板校验后由 release_board 出具。"""
        return None, ["复核回执只能在航段恢复放行看板经清障与禁令校验后出具，不支持通用登记"]

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        """回执固化，不提供任何人工改写动作。"""
        return None, "复核回执出具后即固化（适用区段、有效时间及当时依据不可改写）"
