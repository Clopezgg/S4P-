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
export function SignatureSchedule({ tasks }: { tasks: ProjectTask[] }) {
  const schedule = buildSchedule(tasks)
  if (!schedule) return <p className="nx-field__hint">El cronograma requiere tareas con inicio y fin planificados válidos.</p>
  return <section className="nx-signature-schedule" aria-label="Cronograma de ejecución">
    <div className="nx-signature-schedule__axis"><span>Período planificado</span><div><time>{schedule.start}</time><time>{schedule.end}</time></div></div>
    {schedule.rows.map(row=><div key={row.task.id} className="nx-signature-schedule__row"><span>{row.task.name}<small>{row.task.plannedStart} → {row.task.plannedEnd}</small></span><div className="nx-signature-schedule__track"><span className="nx-signature-schedule__bar" style={{left:row.left+'%',width:row.width+'%'}} title={row.task.name+' · '+row.task.plannedStart+' a '+row.task.plannedEnd}/></div></div>)}
    {schedule.undated>0 ? <p className="nx-field__hint">{schedule.undated} tarea(s) sin rango válido se conservan en el listado.</p> : null}
  </section>
}
