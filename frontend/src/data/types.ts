/** 纯前端数据层的公共类型：与全栈版后端返回的结构保持一致，换回后端时页面不用改。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  [field: string]: any
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  metrics: string[]
  gapFilter?: string
}

export type PageResult<T = EntryRow> = {
  items: T[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
  entry?: EntryRow | null
}

export type TrainingGap = {
  task_id: number
  关联计划: string
  巡检设备: string
  任务日期: string
  执行人员: string
  要求工种: string
}

export type GapDetail = {
  task: EntryRow
  gap: TrainingGap | null
  is_gap: boolean
  要求工种: string
  执行人员: string
  has_qualification: boolean
  next_session: EntryRow | null
  remaining_seats: number
  active_booking: EntryRow | null
  can_check_in: boolean
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}
