import type { ProjectTask } from '../../types/project'
import { buildSchedule } from './signatureScheduleModel'
export function SignatureSchedule({ tasks }: { tasks: ProjectTask[] }) {
  const schedule = buildSchedule(tasks)
  if (!schedule) return <p className="nx-field__hint">El cronograma requiere tareas con inicio y fin planificados válidos.</p>
  return <section className="nx-signature-schedule" aria-label="Cronograma de ejecución">
    <div className="nx-signature-schedule__axis"><span>Período planificado</span><div><time>{schedule.start}</time><time>{schedule.end}</time></div></div>
    {schedule.rows.map(row=><div key={row.task.id} className="nx-signature-schedule__row"><span>{row.task.name}<small>{row.task.plannedStart} → {row.task.plannedEnd}</small></span><div className="nx-signature-schedule__track"><span className="nx-signature-schedule__bar" style={{left:row.left+'%',width:row.width+'%'}} title={row.task.name+' · '+row.task.plannedStart+' a '+row.task.plannedEnd}/></div></div>)}
    {schedule.undated>0 ? <p className="nx-field__hint">{schedule.undated} tarea(s) sin rango válido se conservan en el listado.</p> : null}
  </section>
}
