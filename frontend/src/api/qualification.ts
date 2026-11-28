import { request } from './client'
import type { ActionResult, GapDetail, PageResult, TrainingGap } from '@/data/types'

async function asResult(response: Response): Promise<ActionResult> {
  if (!response.ok) throw new Error('资质补考接口请求失败')
  return await response.json()
}

/** 培训缺项列表：待签到任务中执行人缺计划要求工种资质的候选。 */
export async function listTrainingGaps(filters: { person?: string; job_type?: string } = {}): Promise<PageResult<TrainingGap>> {
  const query = new URLSearchParams()
  if (filters.person) query.set('person', filters.person)
  if (filters.job_type) query.set('job_type', filters.job_type)
  const response = await request(`/api/qualification/gaps?${query.toString()}`)
  if (!response.ok) throw new Error('培训缺项读取失败')
  return await response.json()
}

/** 原候选详情：缺项、资质状态、下一场余位、办理中回执、是否可签到。 */
export async function getGapDetail(taskId: number): Promise<GapDetail> {
  const response = await request(`/api/qualification/gaps/${taskId}`)
  if (!response.ok) throw new Error('缺项详情读取失败')
  return await response.json()
}

/** 从待签到缺项开出补考定位回执，直接交人员培训模块办理。 */
export async function createGapReceipt(taskId: number, person?: string): Promise<ActionResult> {
  const response = await request('/api/qualification/gaps/receipt', {
    method: 'POST',
    body: JSON.stringify({ task_id: taskId, person: person ?? null }),
  })
  return asResult(response)
}

/** 凭定位回执向限额场次提交预约；满员转候补。 */
export async function submitRetakeBooking(bookingId: number, sessionId: number): Promise<ActionResult> {
  const response = await request(`/api/qualification/bookings/${bookingId}/submit`, {
    method: 'POST',
    body: JSON.stringify({ session_id: sessionId }),
  })
  return asResult(response)
}

/** 单独取消已占名额并释放（不自动递补候补）。 */
export async function cancelRetakeBooking(bookingId: number): Promise<ActionResult> {
  const response = await request(`/api/qualification/bookings/${bookingId}/cancel`, { method: 'POST' })
  return asResult(response)
}

/** 名额交接：交给指定人员；不指定时交同场次最靠前候补。 */
export async function handoverRetakeBooking(bookingId: number, targetPerson?: string): Promise<ActionResult> {
  const response = await request(`/api/qualification/bookings/${bookingId}/handover`, {
    method: 'POST',
    body: JSON.stringify({ target_person: targetPerson ?? null }),
  })
  return asResult(response)
}

/** 培训员签认补考合格：发放有效资质并释放名额。 */
export async function signRetakePass(bookingId: number): Promise<ActionResult> {
  const response = await request(`/api/qualification/bookings/${bookingId}/sign-pass`, { method: 'POST' })
  return asResult(response)
}
