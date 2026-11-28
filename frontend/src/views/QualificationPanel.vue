<template>
  <section class="page qualification-panel">
    <header class="page-head">
      <div>
        <h2>{{ mode === 'gaps' ? '培训缺项定位' : '补考定位回执办理' }}</h2>
        <p class="page-desc">
          {{ mode === 'gaps'
            ? '待签到任务按计划要求工种与实际执行人资质定位缺项，调度可开出补考定位回执直接交人员培训模块办理。'
            : '凭定位回执向限额场次提交预约，满员转候补；已占名额可单独取消或交接，签认合格后释放资质并接续签到。' }}
        </p>
      </div>
      <div class="page-actions">
        <button v-if="mode === 'gaps'" class="btn" type="button" data-testid="goto-bookings" @click="$router.push('/retake_booking')">
          查看定位回执
        </button>
        <button v-else class="btn" type="button" data-testid="goto-gaps" @click="$router.push('/training-gaps')">
          返回培训缺项
        </button>
      </div>
    </header>

    <!-- ============ 模式一：培训缺项 ============ -->
    <template v-if="mode === 'gaps'">
      <div class="stat-row">
        <article class="stat-card">
          <span class="stat-label">培训缺项任务</span>
          <strong class="stat-value">{{ gaps.length }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">涉及缺证人员</span>
          <strong class="stat-value">{{ personCount }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">电工缺项</span>
          <strong class="stat-value">{{ electricianCount }}</strong>
        </article>
      </div>

      <form class="filter-bar" @submit.prevent="reloadGaps">
        <label class="filter-item">
          <span>执行人员</span>
          <input v-model="gapFilters.person" data-testid="gap-filter-person" placeholder="按人员检索" />
        </label>
        <label class="filter-item">
          <span>要求工种</span>
          <input v-model="gapFilters.job_type" data-testid="gap-filter-job" placeholder="按工种检索" />
        </label>
        <button class="btn" data-testid="gap-query" type="submit">查询</button>
        <button class="btn ghost" type="button" @click="resetGapFilters">重置条件</button>
      </form>

      <table class="data-table">
        <thead>
          <tr>
            <th>原巡检任务</th><th>关联计划</th><th>巡检设备</th><th>任务日期</th>
            <th>实际执行人</th><th>本班要求工种</th><th>下一场余位</th><th>办理操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="gap in gaps" :key="gap.task_id" :data-testid="`gap-row-${gap.task_id}`">
            <td>#{{ gap.task_id }}</td>
            <td>{{ gap.关联计划 }}</td>
            <td>{{ gap.巡检设备 }}</td>
            <td>{{ gap.任务日期 }}</td>
            <td>{{ gap.执行人员 }}</td>
            <td>{{ gap.要求工种 }}</td>
            <td>{{ remainingOf(gap.要求工种) }}</td>
            <td class="row-actions">
              <button class="link" type="button" :data-testid="`gap-detail-${gap.task_id}`" @click="openGapDetail(gap.task_id)">
                核对详情
              </button>
              <button class="link" type="button" :data-testid="`gap-receipt-${gap.task_id}`" @click="openReceipt(gap)">
                开补考定位回执
              </button>
            </td>
          </tr>
          <tr v-if="!gaps.length">
            <td colspan="8" class="empty-state">暂无培训缺项，待签到人员均具备本班要求工种资质</td>
          </tr>
        </tbody>
      </table>
    </template>

    <!-- ============ 模式二：定位回执办理 ============ -->
    <template v-else>
      <div class="stat-row">
        <article class="stat-card">
          <span class="stat-label">回执总数</span>
          <strong class="stat-value">{{ bookings.length }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">办理中（待定位/已预约/候补）</span>
          <strong class="stat-value">{{ activeCount }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">已合格</span>
          <strong class="stat-value">{{ passedCount }}</strong>
        </article>
      </div>

      <table class="data-table">
        <thead>
          <tr>
            <th>回执编号</th><th>人员</th><th>工种</th><th>来源任务</th>
            <th>补考场次</th><th>预约状态</th><th>候补序号</th><th>办理操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="booking in bookings" :key="String(booking.id)" :data-testid="`booking-row-${booking.id}`">
            <td>{{ booking.回执编号 }}</td>
            <td>{{ booking.人员姓名 }}</td>
            <td>{{ booking.工种 }}</td>
            <td>#{{ booking.来源任务 }}</td>
            <td>{{ booking.补考场次 || '—' }}</td>
            <td>{{ booking.预约状态 }}</td>
            <td>{{ booking.候补序号 || '—' }}</td>
            <td class="row-actions">
              <button
                v-if="booking.预约状态 === '待定位'"
                class="link" type="button"
                :data-testid="`booking-submit-${booking.id}`"
                @click="openSubmit(booking)"
              >提交预约</button>
              <button
                v-if="booking.预约状态 === '已预约' || booking.预约状态 === '候补' || booking.预约状态 === '待定位'"
                class="link" type="button"
                :data-testid="`booking-cancel-${booking.id}`"
                @click="onCancel(booking)"
              >取消名额</button>
              <button
                v-if="booking.预约状态 === '已预约'"
                class="link" type="button"
                :data-testid="`booking-handover-${booking.id}`"
                @click="openHandover(booking)"
              >名额交接</button>
              <button
                v-if="booking.预约状态 === '已预约' || booking.预约状态 === '待定位' || booking.预约状态 === '候补'"
                class="link" type="button"
                :data-testid="`booking-pass-${booking.id}`"
                @click="onSignPass(booking)"
              >签认合格</button>
            </td>
          </tr>
          <tr v-if="!bookings.length">
            <td colspan="8" class="empty-state">暂无定位回执，先到培训缺项为缺证人员开回执</td>
          </tr>
        </tbody>
      </table>
    </template>

    <!-- 缺项详情弹窗 -->
    <div v-if="gapDetail" class="modal-backdrop" data-testid="gap-detail-modal">
      <div class="modal">
        <h3>原候选详情 · 任务 #{{ gapDetail.task.id }}</h3>
        <dl class="dag-detail">
          <dt>实际执行人</dt><dd>{{ gapDetail.执行人员 }}</dd>
          <dt>本班要求工种</dt><dd>{{ gapDetail.要求工种 }}</dd>
          <dt>是否仍为缺项</dt><dd>{{ gapDetail.is_gap ? '是（缺有效资质）' : '否（资质已具备）' }}</dd>
          <dt>当前可否签到</dt>
          <dd data-testid="gap-detail-can-checkin">{{ gapDetail.can_check_in ? '可签到（资格已释放）' : '须等补考合格释放资格' }}</dd>
          <dt>下一场补考场次</dt><dd>{{ gapDetail.next_session ? gapDetail.next_session.场次编号 : '暂无开放场次' }}</dd>
          <dt>剩余名额</dt><dd>{{ gapDetail.remaining_seats }}</dd>
          <dt>办理中回执</dt><dd>{{ gapDetail.active_booking ? `${gapDetail.active_booking.回执编号}（${gapDetail.active_booking.预约状态}）` : '无' }}</dd>
        </dl>
        <div class="page-actions">
          <button class="btn" type="button" @click="gapDetail = null">关闭</button>
          <button v-if="gapDetail.is_gap" class="btn primary" type="button" data-testid="detail-open-receipt" @click="openReceiptFromDetail">
            开补考定位回执
          </button>
        </div>
      </div>
    </div>

    <!-- 开回执弹窗 -->
    <div v-if="receiptForm" class="modal-backdrop" data-testid="receipt-modal">
      <form class="modal" @submit.prevent="submitReceipt">
        <h3>开出补考定位回执</h3>
        <label class="create-field">
          <span>来源巡检任务</span>
          <input :value="`#${receiptForm.task_id}`" disabled />
        </label>
        <label class="create-field">
          <span>人员（默认为任务实际执行人）</span>
          <input v-model="receiptForm.person" data-testid="receipt-person" />
        </label>
        <p class="page-desc">回执开出后可到「补考定位回执」页向限额场次提交预约。</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="receiptForm = null">取消</button>
          <button class="btn primary" data-testid="receipt-submit" type="submit">确认开回执</button>
        </div>
      </form>
    </div>

    <!-- 提交预约弹窗 -->
    <div v-if="submitForm" class="modal-backdrop" data-testid="submit-modal">
      <form class="modal" @submit.prevent="submitBooking">
        <h3>提交限额补考预约 · {{ submitForm.booking.回执编号 }}</h3>
        <label class="create-field">
          <span>补考场次</span>
          <select v-model="submitForm.sessionId" data-testid="submit-session">
            <option v-for="session in availableSessions" :key="session.id" :value="session.id">
              {{ session.场次编号 }}｜{{ session.工种 }}｜{{ session.考试日期 }}｜余 {{ session.名额上限 - session.已预约名额 }} 席
            </option>
          </select>
        </label>
        <p class="page-desc">满员时自动转入候补，不占用名额。</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="submitForm = null">取消</button>
          <button class="btn primary" data-testid="submit-confirm" type="submit">确认提交</button>
        </div>
      </form>
    </div>

    <!-- 名额交接弹窗 -->
    <div v-if="handoverForm" class="modal-backdrop" data-testid="handover-modal">
      <form class="modal" @submit.prevent="submitHandover">
        <h3>名额交接 · {{ handoverForm.booking.回执编号 }}</h3>
        <p class="page-desc">
          当前占住 {{ handoverForm.booking.补考场次 }} 名额。留空则交接给该场次最靠前候补；
          也可填写指定人员，从原缺项定位交接名额。
        </p>
        <label class="create-field">
          <span>接手人员（留空交候补第一）</span>
          <input v-model="handoverForm.targetPerson" data-testid="handover-person" placeholder="如：赵六" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="handoverForm = null">取消</button>
          <button class="btn primary" data-testid="handover-confirm" type="submit">确认交接</button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>{{ mode === 'gaps' ? `共 ${gaps.length} 条培训缺项` : `共 ${bookings.length} 条定位回执` }}</span>
      <span v-if="message" :class="messageOk ? '' : 'error-text'" data-testid="qual-message">{{ message }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { listEntries } from '@/api/backend-service'
import {
  cancelRetakeBooking,
  createGapReceipt,
  getGapDetail,
  handoverRetakeBooking,
  listTrainingGaps,
  signRetakePass,
  submitRetakeBooking,
} from '@/api/qualification'
import type { ActionResult, EntryRow, GapDetail, TrainingGap } from '@/data/types'

const props = defineProps<{ mode: 'gaps' | 'bookings' }>()

const message = ref('')
const messageOk = ref(true)
function notify(result: ActionResult) {
  message.value = result.message
  messageOk.value = result.ok
}

// ---- 缺项模式 ----
const gaps = ref<TrainingGap[]>([])
const gapFilters = ref<{ person: string; job_type: string }>({ person: '', job_type: '' })
const gapDetail = ref<GapDetail | null>(null)
const receiptForm = ref<{ task_id: number; person: string } | null>(null)
const sessions = ref<EntryRow[]>([])

const personCount = computed(() => new Set(gaps.value.map((item) => item.执行人员)).size)
const electricianCount = computed(() => gaps.value.filter((item) => item.要求工种 === '电工').length)

function remainingOf(jobType: string): string {
  const session = sessions.value
    .filter((row) => String(row.工种) === jobType && String(row.status) === '开放')
    .sort((a, b) => String(a.考试日期).localeCompare(String(b.考试日期)))
    .find((row) => Number(row.名额上限) - Number(row.已预约名额) > 0)
  return session ? `${session.场次编号} 余 ${Number(session.名额上限) - Number(session.已预约名额)} 席` : '无余位'
}

async function reloadGaps() {
  const payload = await listTrainingGaps({
    person: gapFilters.value.person || undefined,
    job_type: gapFilters.value.job_type || undefined,
  })
  gaps.value = payload.items as TrainingGap[]
}

function resetGapFilters() {
  gapFilters.value = { person: '', job_type: '' }
  void reloadGaps()
}

async function openGapDetail(taskId: number) {
  gapDetail.value = await getGapDetail(taskId)
}

function openReceipt(gap: TrainingGap) {
  receiptForm.value = { task_id: gap.task_id, person: gap.执行人员 }
}

function openReceiptFromDetail() {
  if (!gapDetail.value) return
  const taskId = Number(gapDetail.value.task.id)
  const person = gapDetail.value.执行人员
  gapDetail.value = null
  receiptForm.value = { task_id: taskId, person }
}

async function submitReceipt() {
  if (!receiptForm.value) return
  const result = await createGapReceipt(receiptForm.value.task_id, receiptForm.value.person || undefined)
  notify(result)
  receiptForm.value = null
  await reloadGaps()
}

// ---- 回执办理模式 ----
const bookings = ref<EntryRow[]>([])
const submitForm = ref<{ booking: EntryRow; sessionId: number | '' } | null>(null)
const handoverForm = ref<{ booking: EntryRow; targetPerson: string } | null>(null)

const activeCount = computed(() =>
  bookings.value.filter((row) => ['待定位', '已预约', '候补'].includes(String(row.预约状态))).length,
)
const passedCount = computed(() => bookings.value.filter((row) => String(row.预约状态) === '合格').length)
const availableSessions = computed(() =>
  sessions.value.filter((row) => String(row.status) === '开放'),
)

async function reloadBookings() {
  const payload = await listEntries('retake_booking')
  bookings.value = payload.items
}

async function reloadSessions() {
  const payload = await listEntries('retake_session')
  sessions.value = payload.items
}

function openSubmit(booking: EntryRow) {
  const matched = availableSessions.value
    .filter((row) => String(row.工种) === String(booking.工种))
    .sort((a, b) => String(a.考试日期).localeCompare(String(b.考试日期)))
  submitForm.value = { booking, sessionId: matched.length ? Number(matched[0].id) : '' }
}

async function submitBooking() {
  if (!submitForm.value || submitForm.value.sessionId === '') {
    message.value = '该工种暂无开放补考场次'
    messageOk.value = false
    return
  }
  const result = await submitRetakeBooking(Number(submitForm.value.booking.id), Number(submitForm.value.sessionId))
  notify(result)
  submitForm.value = null
  await Promise.all([reloadBookings(), reloadSessions()])
}

async function onCancel(booking: EntryRow) {
  notify(await cancelRetakeBooking(Number(booking.id)))
  await Promise.all([reloadBookings(), reloadSessions()])
}

function openHandover(booking: EntryRow) {
  handoverForm.value = { booking, targetPerson: '' }
}

async function submitHandover() {
  if (!handoverForm.value) return
  const result = await handoverRetakeBooking(
    Number(handoverForm.value.booking.id),
    handoverForm.value.targetPerson || undefined,
  )
  notify(result)
  handoverForm.value = null
  await Promise.all([reloadBookings(), reloadSessions()])
}

async function onSignPass(booking: EntryRow) {
  notify(await signRetakePass(Number(booking.id)))
  await Promise.all([reloadBookings(), reloadSessions(), reloadGaps()])
}

onMounted(async () => {
  await reloadSessions()
  if (props.mode === 'gaps') {
    await reloadGaps()
  } else {
    await reloadBookings()
  }
})
</script>
