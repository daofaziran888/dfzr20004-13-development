"""航段领域服务：恢复放行复核的最小地理单元，回执与禁令都按航段登记。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class WaterwaySegmentService(BaseModuleService):
    MODULE = "waterway_segment"
    ENTITY = "航段"
    OPERATION_TERM = "登记航段"
    LIST_FIELDS = ["航段名称", "起点", "终点", "里程公里", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["航段名称", "起点", "终点"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"登记航段": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []

    REF_FIELDS: list[str] = []
