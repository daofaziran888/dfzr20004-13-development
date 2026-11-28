<template>
  <section class="page" data-module="release-board">
    <header class="page-head">
      <div>
        <h2>航段恢复放行看板</h2>
        <p class="page-desc">
          值班员按航段核实清障结果与仍在生效的禁令后出具复核回执；局部申请可先行办理，
          整条航线须等各段回执齐备。事件结案不自动解除仍有效的禁令。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" data-testid="board-refresh" type="button" @click="reload">刷新看板</button>
      </div>
    </header>

    <ul class="rule-notes">
      <li v-for="note in board?.rule_notes ?? []" :key="note" class="rule-note">{{ note }}</li>
    </ul>

    <p v-if="message" :class="['board-message', messageOk ? 'ok-text' : 'error-text']" data-testid="board-message">
      {{ message }}
    </p>

    <!-- 一、航段放行准备度 -->
    <h3 class="board-section">一、航段放行准备度（逐航段复核）</h3>
    <table class="data-table" data-testid="segment-table">
      <thead>
        <tr>
          <th>航段</th>
          <th>实际清障</th>
          <th>生效禁令</th>
          <th>有效回执</th>
          <th>准备度</th>
          <th>复核操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="seg in board?.segments ?? []" :key="seg.id" :data-testid="`segment-row-${seg.id}`">
          <td>
            <strong>{{ seg.航段名称 }}</strong>
            <span class="muted">（{{ seg.起点 }}→{{ seg.终点 }}）</span>
          </td>
          <td>
            <template v-if="seg.clearance">
              <span class="badge badge-ok">已清障</span>
              <div class="cell-sub">{{ seg.clearance.清障批次 }}｜{{ seg.clearance.完成时间 }}</div>
              <div class="cell-sub muted">{{ seg.clearance.清障结果 }}</div>
            </template>
            <span v-else class="badge badge-blocked">无清障记录</span>
          </td>
          <td>
            <template v-if="seg.active_bans.length">
              <div v-for="ban in seg.active_bans" :key="ban.id" class="ban-line">
                <span class="badge badge-blocked">{{ ban.status }}</span>
                <span class="cell-sub">{{ ban.登记编号 }}｜{{ ban.禁航原因 }}</span>
                <button
                  class="link"
                  type="button"
                  :data-testid="`review-ban-${ban.id}`"
                  @click="onReviewBan(ban.id)"
                >
                  禁令复核解除
                </button>
              </div>
            </template>
            <span v-else class="badge badge-ok">无生效禁令</span>
          </td>
          <td>
            <template v-if="seg.valid_receipt">
              <span class="badge badge-ok">{{ seg.valid_receipt.回执编号 }}</span>
              <div class="cell-sub muted">{{ seg.valid_receipt.有效起始 }} 至 {{ seg.valid_receipt.有效截止 }}</div>
            </template>
            <span v-else class="badge badge-idle">未出具</span>
          </td>
          <td>
            <span :class="['badge', readinessClass(seg.readiness)]">{{ seg.readiness }}</span>
          </td>
          <td>
            <button
              class="btn primary"
              type="button"
              :disabled="!seg.can_release || !!seg.valid_receipt"
              :data-testid="`issue-receipt-${seg.id}`"
              @click="onIssueReceipt(seg.id)"
            >
              出具复核回执
            </button>
            <div v-if="!seg.can_release && !seg.valid_receipt" class="cell-sub error-text">
              {{ seg.active_bans.length ? '须先复核解除禁令' : '等待实际清障完成' }}
            </div>
          </td>
        </tr>
      </tbody>
    </table>

    <!-- 二、整段恢复申请进度 -->
    <h3 class="board-section">二、恢复放行申请进度（整段申请，未办完不下线）</h3>
    <table class="data-table" data-testid="application-table">
      <thead>
        <tr>
          <th>申请编号</th>
          <th>申请航段 / 类型</th>
          <th>清障批次</th>
          <th>逐航段复核</th>
          <th>进度</th>
          <th>当前状态</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="app in board?.applications ?? []" :key="app.id" :data-testid="`application-row-${app.id}`">
          <td>{{ app.申请编号 }}</td>
          <td>
            {{ app.申请航段 }}
            <div class="cell-sub muted">{{ app.申请类型 }}</div>
          </td>
          <td>{{ app.清障批次 }}</td>
          <td>
            <span v-for="ps in app.per_segment" :key="ps.segment_id" class="segment-pill" :data-testid="`app-seg-${app.id}-${ps.segment_id}`">
              <span :class="['badge', ps.has_valid_receipt ? 'badge-ok' : ps.blocked_by_ban ? 'badge-blocked' : 'badge-idle']">
                {{ ps.航段名称 }}：{{ ps.has_valid_receipt ? `回执#${ps.receipt_id}` : ps.blocked_by_ban ? '禁令待复核' : '待回执' }}
              </span>
            </span>
          </td>
          <td>{{ app.released_count }} / {{ app.total_count }} 段已放行</td>
          <td>
            <span :class="['badge', applicationClass(app)]">{{ app.status }}</span>
          </td>
        </tr>
      </tbody>
    </table>

    <!-- 三、现班核定：局部先行 vs 整段待办 -->
    <h3 class="board-section">三、现班核定（区分可先行办理的局部申请与未办完的整段申请）</h3>
    <div class="approval-columns">
      <article class="approval-col">
        <h4 class="col-title col-title-local">局部航段 · 可先行办理（含已办结凭证）</h4>
        <table class="data-table">
          <thead>
            <tr><th>船舶 / 申请</th><th>航段</th><th>状态</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="item in localApprovals" :key="item.id" :data-testid="`local-approval-${item.id}`">
              <td>
                {{ item.船舶名称 }}
                <div class="cell-sub muted">{{ item.申请编号 }}</div>
              </td>
              <td>
                {{ item.申请航段 }}
                <div v-for="m in item.matched_receipts" :key="m.segment_id" class="cell-sub">
                  <span class="badge badge-ok">{{ m.航段名称 }}：回执#{{ m.receipt_id }}</span>
                </div>
              </td>
              <td><span class="badge badge-ok">{{ item.status }}</span></td>
              <td>
                <button
                  v-if="item.status !== '已核定'"
                  class="btn primary"
                  type="button"
                  :data-testid="`mark-local-${item.id}`"
                  @click="onMarkLocal(item.id)"
                >
                  标记先行办理
                </button>
                <button
                  v-if="item.status !== '已核定'"
                  class="btn"
                  type="button"
                  :data-testid="`process-local-${item.id}`"
                  @click="onProcess(item.id)"
                >
                  办理核定
                </button>
                <span v-else class="cell-sub muted">已取得有效回执并办结</span>
              </td>
            </tr>
            <tr v-if="!localApprovals.length">
              <td colspan="4" class="empty-state">当前没有回执齐备、可先行办理的局部申请</td>
            </tr>
          </tbody>
        </table>
      </article>

      <article class="approval-col">
        <h4 class="col-title col-title-whole">整条航线 · 待整段复核（含已办结凭证）</h4>
        <table class="data-table">
          <thead>
            <tr><th>船舶 / 申请</th><th>途经航段与回执</th><th>状态</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="item in wholeApprovals" :key="item.id" :data-testid="`whole-approval-${item.id}`">
              <td>
                {{ item.船舶名称 }}
                <div class="cell-sub muted">{{ item.申请编号 }}｜{{ item.关联航线 }}</div>
              </td>
              <td>
                <div v-for="m in item.matched_receipts" :key="m.segment_id" class="cell-sub">
                  <span class="badge badge-ok">{{ m.航段名称 }}：回执#{{ m.receipt_id }}</span>
                </div>
                <div v-for="miss in item.missing_segments" :key="miss.segment_id" class="cell-sub">
                  <span class="badge badge-blocked">{{ miss.航段名称 }}：缺有效回执</span>
                </div>
              </td>
              <td>
                <span :class="['badge', item.status === '已核定' ? 'badge-ok' : 'badge-idle']">{{ item.status }}</span>
                <div v-if="item.暂缓原因" class="cell-sub error-text">{{ item.暂缓原因 }}</div>
              </td>
              <td>
                <button
                  class="btn"
                  type="button"
                  :disabled="!item.can_process_now"
                  :data-testid="`process-whole-${item.id}`"
                  @click="onProcess(item.id)"
                >
                  办理核定
                </button>
              </td>
            </tr>
            <tr v-if="!wholeApprovals.length">
              <td colspan="4" class="empty-state">整段申请均已办结</td>
            </tr>
          </tbody>
        </table>
      </article>
    </div>

    <!-- 四、复核回执台账（固化凭证） -->
    <h3 class="board-section">四、复核回执台账（适用区段、有效时间及当时依据留痕）</h3>
    <table class="data-table" data-testid="receipt-table">
      <thead>
        <tr>
          <th>回执编号</th>
          <th>适用区段</th>
          <th>有效时间</th>
          <th>放行结论</th>
          <th>当时依据</th>
          <th>出具人</th>
          <th>状态</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="receipt in board?.receipts ?? []" :key="receipt.id" :data-testid="`receipt-row-${receipt.id}`">
          <td>{{ receipt.回执编号 }}</td>
          <td>{{ receipt.适用区段 }}</td>
          <td>{{ receipt.有效起始 }} 至 {{ receipt.有效截止 }}</td>
          <td><span class="badge badge-ok">{{ receipt.放行结论 }}</span></td>
          <td class="basis-cell">{{ receipt.当时依据 }}</td>
          <td>{{ receipt.负责人 }}</td>
          <td><span class="badge badge-ok">{{ receipt.status }}</span></td>
        </tr>
        <tr v-if="!(board?.receipts?.length)">
          <td colspan="7" class="empty-state">尚未出具复核回执</td>
        </tr>
      </tbody>
    </table>

    <footer class="page-foot">
      <span>看板生成时间：{{ board?.generated_at ?? '—' }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  issueSegmentReceipt,
  loadReleaseBoard,
  markLocalReady,
  processShiftApproval,
  reviewSegmentBan,
  type ApprovalCard,
  type ReleaseBoardOverview,
  type ApplicationCard,
} from '@/api/backend-service'

const board = ref<ReleaseBoardOverview | null>(null)
const message = ref('')
const messageOk = ref(true)

// 局部申请列：保留全部局部申请（含已办结），便于现场核对哪艘船已取得何种回执。
const localApprovals = computed<ApprovalCard[]>(() =>
  (board.value?.approvals ?? []).filter((item) => item.申请范围 === '局部航段'),
)

// 整段申请：走整条航线、还没办完的留在看板上；已办结的也展示最终凭证。
const wholeApprovals = computed<ApprovalCard[]>(() =>
  (board.value?.approvals ?? []).filter((item) => item.申请范围 === '整条航线'),
)

function readinessClass(readiness: string): string {
  if (readiness === '可恢复放行') return 'badge-ok'
  if (readiness === '待出具回执') return 'badge-ready'
  return 'badge-blocked'
}

function applicationClass(app: ApplicationCard): string {
  if (app.is_complete || app.status === '全部放行') return 'badge-ok'
  if (app.is_partial || app.status === '部分放行') return 'badge-ready'
  return 'badge-idle'
}

function flash(ok: boolean, text: string) {
  messageOk.value = ok
  message.value = text
}

async function reload() {
  try {
    board.value = await loadReleaseBoard()
  } catch (error) {
    flash(false, error instanceof Error ? error.message : '看板读取失败')
  }
}

async function runBoardAction(action: () => Promise<{ ok: boolean; message: string }>) {
  try {
    const result = await action()
    flash(result.ok, result.message)
  } catch (error) {
    flash(false, error instanceof Error ? error.message : '看板操作失败')
  } finally {
    await reload()
  }
}

function onIssueReceipt(segmentId: number) {
  void runBoardAction(() => issueSegmentReceipt(segmentId))
}

function onReviewBan(banId: number) {
  void runBoardAction(() => reviewSegmentBan(banId))
}

function onProcess(approvalId: number) {
  void runBoardAction(() => processShiftApproval(approvalId))
}

function onMarkLocal(approvalId: number) {
  void runBoardAction(() => markLocalReady(approvalId))
}

onMounted(reload)
</script>

<style scoped>
.rule-notes {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  list-style: none;
  margin: 0 0 12px;
  padding: 0;
}
.rule-note {
  background: #eef4ff;
  border: 1px solid #c7dbff;
  border-radius: 6px;
  color: #1e4fa3;
  font-size: 12px;
  padding: 4px 10px;
}
.board-message {
  font-size: 13px;
  margin: 0 0 12px;
}
.ok-text { color: #067647; }
.board-section {
  font-size: 15px;
  margin: 20px 0 8px;
  padding-left: 8px;
  border-left: 4px solid var(--brand);
}
.badge {
  display: inline-block;
  border-radius: 999px;
  padding: 2px 10px;
  font-size: 12px;
  white-space: nowrap;
}
.badge-ok { background: #dcfae6; color: #067647; border: 1px solid #a6f4c5; }
.badge-ready { background: #fef0c7; color: #b54708; border: 1px solid #fedf89; }
.badge-blocked { background: #fee4e2; color: #b42318; border: 1px solid #fecdca; }
.badge-idle { background: #f2f4f7; color: #475467; border: 1px solid #e4e7ec; }
.cell-sub { font-size: 12px; margin-top: 2px; }
.muted { color: var(--muted); }
.ban-line { margin-bottom: 6px; }
.segment-pill { display: inline-block; margin: 0 6px 4px 0; }
.approval-columns {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}
.approval-col {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 10px;
}
.col-title { margin: 0 0 8px; font-size: 14px; }
.col-title-local { color: #067647; }
.col-title-whole { color: #b54708; }
.basis-cell { max-width: 320px; font-size: 12px; color: #344054; }
.btn:disabled { opacity: 0.5; cursor: not-allowed; }
</style>
