import type { ProjectTask } from '../../types/project'
const DAY = 86400000
function time(value: string | null | undefined): number {
  if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return NaN
  const result = Date.parse(value + 'T00:00:00Z')
  return Number.isFinite(result) && new Date(result).toISOString().slice(0,10) === value ? result : NaN
}
export function buildSchedule(tasks: ProjectTask[]) {
  const dated = tasks.flatMap(task => {
    const start = time(task.plannedStart), end = time(task.plannedEnd)
    return Number.isFinite(start) && Number.isFinite(end) && end >= start ? [{ task, start, end }] : []
  })
  if (!dated.length) return null
  const min = Math.min(...dated.map(row => row.start)), max = Math.max(...dated.map(row => row.end)) + DAY
  return { start: new Date(min).toISOString().slice(0,10), end: new Date(max-DAY).toISOString().slice(0,10), rows: dated.sort((a,b)=>a.start-b.start).map(row=>({ task:row.task, left:(row.start-min)/(max-min)*100, width:(row.end-row.start+DAY)/(max-min)*100 })), undated: tasks.length-dated.length }
}
