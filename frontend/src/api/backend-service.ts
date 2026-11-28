import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}?${query}`)
  if (!response.ok) throw new Error('业务数据读取失败')
  return await response.json()
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

// ── 航段恢复放行看板 ──────────────────────────────────────────────────

export type BoardBan = {
  id: number
  登记编号: string
  禁航河段: string
  禁航原因: string
  status: string
  开始时间: string
  结束时间: string
}

export type BoardClearance = {
  id: number
  登记编号: string
  清障批次: string
  清障结果: string
  完成时间: string
  status: string
}

export type BoardReceipt = {
  id: number
  回执编号: string
  适用区段: string
  放行结论: string
  有效起始: string
  有效截止: string
  当时依据: string
  出具时间: string
  负责人: string
  status: string
  segment_id: number
}

export type SegmentCard = {
  id: number
  航段名称: string
  起点: string
  终点: string
  readiness: string
  can_release: boolean
  clearance: BoardClearance | null
  active_bans: BoardBan[]
  valid_receipt: BoardReceipt | null
}

export type ApplicationCard = {
  id: number
  申请编号: string
  申请航段: string
  申请类型: string
  清障批次: string
  status: string
  released_count: number
  total_count: number
  is_partial: boolean
  is_complete: boolean
  per_segment: {
    segment_id: number
    航段名称: string
    has_valid_receipt: boolean
    receipt_id: number | null
    blocked_by_ban: boolean
    clearance_done: boolean
  }[]
}

export type ApprovalCard = {
  id: number
  申请编号: string
  船舶名称: string
  申请航段: string
  申请范围: string
  关联航线: string
  status: string
  can_process_now: boolean
  matched_receipts: { segment_id: number; 航段名称: string; receipt_id: number }[]
  missing_segments: { segment_id: number; 航段名称: string }[]
  暂缓原因?: string
  核定依据?: string
}

export type ReleaseBoardOverview = {
  generated_at: string
  rule_notes: string[]
  segments: SegmentCard[]
  applications: ApplicationCard[]
  approvals: ApprovalCard[]
  receipts: BoardReceipt[]
  local_ready: ApprovalCard[]
  whole_pending: ApprovalCard[]
}

export async function loadReleaseBoard(): Promise<ReleaseBoardOverview> {
  const response = await request('/api/release-board/overview')
  if (!response.ok) throw new Error('航段恢复放行看板读取失败')
  return await response.json()
}

async function boardAction(path: string, body: Record<string, unknown> = {}): Promise<ActionResult> {
  const response = await request(path, { method: 'POST', body: JSON.stringify(body) })
  if (!response.ok) throw new Error('看板操作请求失败')
  return await response.json()
}

export function issueSegmentReceipt(segmentId: number, applicationId?: number): Promise<ActionResult> {
  return boardAction(`/api/release-board/segments/${segmentId}/receipts`, {
    segment_id: segmentId,
    application_id: applicationId ?? null,
    operator: '值班员',
  })
}

export function reviewSegmentBan(banId: number): Promise<ActionResult> {
  return boardAction(`/api/release-board/bans/${banId}/review`, { operator: '值班员' })
}

export function processShiftApproval(approvalId: number): Promise<ActionResult> {
  return boardAction(`/api/release-board/approvals/${approvalId}/process`, { operator: '值班员' })
}

export function markLocalReady(approvalId: number): Promise<ActionResult> {
  return boardAction(`/api/release-board/approvals/${approvalId}/mark-local-ready`, { operator: '值班员' })
}
