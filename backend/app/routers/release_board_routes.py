"""航段恢复放行看板路由：值班员复核放行、复核禁令、办理现班核定。

与通用资源路由不同，这里的每个写接口都承载跨模块业务判断，
状态流转全部委托 release_board 领域服务，路由层不做业务裁决。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services.release_board import release_board

router = APIRouter(prefix="/api/release-board", tags=["航段恢复放行看板"])


class BoardActionResult(BaseModel):
    ok: bool
    message: str
    entry: dict[str, Any] | None = None


class ReceiptPayload(BaseModel):
    segment_id: int
    operator: str = "值班员"
    application_id: int | None = None


class BanReviewPayload(BaseModel):
    operator: str = "值班员"


class OperatorPayload(BaseModel):
    operator: str = "值班员"
    remark: str | None = None


@router.get("/overview")
def board_overview() -> dict[str, Any]:
    """看板聚合：航段放行准备度、整段申请进度、现班核定可办状态、全部回执。"""
    return release_board.board_overview()


@router.post("/segments/{segment_id}/receipts", response_model=BoardActionResult)
def issue_receipt(segment_id: int, payload: ReceiptPayload) -> BoardActionResult:
    """按航段出具恢复放行复核回执（须有实际清障且无生效禁令）。"""
    entry, message = release_board.issue_receipt(
        segment_id, operator=payload.operator, application_id=payload.application_id)
    return BoardActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/bans/{ban_id}/review", response_model=BoardActionResult)
def review_ban(ban_id: int, payload: BanReviewPayload) -> BoardActionResult:
    """禁令复核解除：事件结案不会自动解除禁令，必须经此复核。"""
    entry, message = release_board.review_ban(ban_id, operator=payload.operator)
    return BoardActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/approvals/{approval_id}/process", response_model=BoardActionResult)
def process_approval(approval_id: int, payload: OperatorPayload) -> BoardActionResult:
    """办理现班核定：按关联航段回执判定可办局部一段或整条航线，否则暂缓。"""
    entry, message = release_board.process_approval(approval_id)
    return BoardActionResult(ok=entry is not None and entry.get("status") == "已核定",
                             message=message, entry=entry)


@router.post("/approvals/{approval_id}/mark-local-ready", response_model=BoardActionResult)
def mark_local_ready(approval_id: int, payload: OperatorPayload) -> BoardActionResult:
    """把回执齐备的局部申请标记为「可先行办理」，与未办完的整段申请区分开。"""
    entry, message = release_board.mark_local_ready(approval_id)
    return BoardActionResult(ok=entry is not None, message=message, entry=entry)
