"""恢复放行申请领域服务：清障组就一段或多段航段提交的一并恢复申请。

申请本身不直接产生放行结论，必须由值班员逐航段出具《复核回执》。
通用的「标记部分/全部放行」动作改为按各航段实际有效回执重算，
避免在回执未齐时人工把进度标记成「全部放行」。
"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ReleaseApplicationService(BaseModuleService):
    MODULE = "release_application"
    ENTITY = "恢复放行申请"
    OPERATION_TERM = "提交申请"
    LIST_FIELDS = ["申请编号", "申请航段", "申请类型", "清障批次", "提交时间", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["申请编号", "申请航段", "申请类型", "清障批次", "提交时间"]
    STATUS_ORDER = ["待复核", "部分放行", "全部放行", "已驳回"]
    ACTION_RULES = {"提交申请": "待复核", "标记部分放行": "部分放行", "标记全部放行": "全部放行", "驳回申请": "已驳回"}
    NEGATIVE_ACTIONS = ["驳回申请"]

    REF_FIELDS: list[str] = []

    def run_action(self, entry_id: int, action: str):
        # 放行进度类动作一律按实际回执重算，不接受人工直标
        if action in ("标记部分放行", "标记全部放行"):
            from app.services.release_board import release_board

            return release_board.refresh_application(entry_id)
        # 「提交申请 / 驳回申请」沿用通用流转
        return super().run_action(entry_id, action)
