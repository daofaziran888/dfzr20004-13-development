"""清障工单领域服务：记录每段航道的实际清障结果，是恢复放行复核的现场依据。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ClearanceWorkService(BaseModuleService):
    MODULE = "clearance_work"
    ENTITY = "清障工单"
    OPERATION_TERM = "完成清障"
    LIST_FIELDS = ["清障批次", "障碍类型", "完成时间", "清障结果", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["清障批次", "障碍类型", "完成时间", "清障结果"]
    STATUS_ORDER = ["草稿", "清障中", "已完成", "已撤回"]
    ACTION_RULES = {"完成清障": "已完成", "开工清障": "清障中", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []

    REF_FIELDS = ["segment_id", "incident_log_id"]
