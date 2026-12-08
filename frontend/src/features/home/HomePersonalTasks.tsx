import { useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Button, Card, LoadingState } from '../../design-system'
import { apiFetch, friendlyApiMessage } from '../../services/httpClient'

type Scope = 'PERSONAL' | 'BUSINESS' | 'THIRD_PARTY'
type Priority = 'LOW' | 'NORMAL' | 'HIGH'
type Status = 'OPEN' | 'DONE' | 'ARCHIVED'
interface Task {
  id: string; title: string; context: string | null; scope: Scope; priority: Priority
  dueDate: string | null; status: Status; completedDate: string | null; daysUntilDue: number | null
}
const priorities = { HIGH: 'Alta', NORMAL: 'Normal', LOW: 'Baja' }
const scopes = { PERSONAL: 'Personal', BUSINESS: 'Empresa', THIRD_PARTY: 'Terceros' }

export function HomePersonalTasks({ companyId }: { companyId: string }) {
  const client = useQueryClient()
  const key = ['personal-tasks', companyId]
  const [title, setTitle] = useState('')
  const [context, setContext] = useState('')
  const [dueDate, setDueDate] = useState('')
  const [priority, setPriority] = useState<Priority>('NORMAL')
  const [scope, setScope] = useState<Scope>('PERSONAL')
  const [filter, setFilter] = useState<Status>('OPEN')
  const query = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => apiFetch<Task[]>(`/personal-tasks?companyId=${encodeURIComponent(companyId)}`, { signal }),
  })
  const create = useMutation({
    mutationFn: () => apiFetch<Task>('/personal-tasks', {
      method: 'POST', body: JSON.stringify({ companyId, title: title.trim(), context: context.trim() || null, dueDate: dueDate || null, scope, priority }),
    }),
    onSuccess: () => { setTitle(''); setContext(''); setDueDate(''); setFilter('OPEN'); void client.invalidateQueries({ queryKey: key }) },
  })
  const transition = useMutation({
    mutationFn: ({ id, status }: { id: string; status: Status }) => apiFetch<Task>(`/personal-tasks/${id}/status`, {
      method: 'PATCH', body: JSON.stringify({ status }),
    }),
    onSuccess: () => { void client.invalidateQueries({ queryKey: key }) },
  })
  const rows = Array.isArray(query.data) ? query.data : []
  const visible = rows.filter(task => task.status === filter).sort((a, b) =>
    (a.daysUntilDue ?? Infinity) - (b.daysUntilDue ?? Infinity) ||
    ['HIGH', 'NORMAL', 'LOW'].indexOf(a.priority) - ['HIGH', 'NORMAL', 'LOW'].indexOf(b.priority) ||
    a.title.localeCompare(b.title),
  )
  const submit = (event: FormEvent) => { event.preventDefault(); if (title.trim().length >= 2 && !create.isPending) create.mutate() }
  return (
    <Card title="Mis pendientes">
      <p>Agenda privada de actividades. Crear o completar un pendiente no mueve dinero.</p>
      <form className="nx-personal-tasks__form" onSubmit={submit}>
        <label className="nx-personal-tasks__wide">Nuevo pendiente<input required minLength={2} maxLength={200} value={title} onChange={e => setTitle(e.target.value)} placeholder="¿Qué necesitas hacer?" /></label>
        <label className="nx-personal-tasks__wide">Referencia opcional<input maxLength={200} value={context} onChange={e => setContext(e.target.value)} placeholder="Vehículo, terreno, proyecto…" /></label>
        <label>Fecha límite<input type="date" value={dueDate} onChange={e => setDueDate(e.target.value)} /></label>
        <label>Prioridad<select value={priority} onChange={e => setPriority(e.target.value as Priority)}>{Object.entries(priorities).map(([value,label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <label>Ámbito<select value={scope} onChange={e => setScope(e.target.value as Scope)}>{Object.entries(scopes).map(([value,label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <Button type="submit" disabled={title.trim().length < 2 || create.isPending}>Agregar pendiente</Button>
      </form>
      {create.isError || transition.isError ? <p role="alert">{friendlyApiMessage(create.error || transition.error)}</p> : null}
      <label>Mostrar <select value={filter} onChange={e => setFilter(e.target.value as Status)}>
        <option value="OPEN">Abiertos ({rows.filter(t => t.status === 'OPEN').length})</option>
        <option value="DONE">Completados ({rows.filter(t => t.status === 'DONE').length})</option>
        <option value="ARCHIVED">Archivados</option>
      </select></label>
      {query.isPending ? <LoadingState label="Cargando pendientes…" /> : query.isError || !Array.isArray(query.data) ? <p role="alert">No se pudo cargar la agenda. <button type="button" onClick={() => query.refetch()}>Reintentar</button></p> : visible.length ? visible.map(task => (
        <div className="nx-personal-tasks__row" key={task.id}>
          <div>
            <strong>{task.title}</strong>
            <small>{scopes[task.scope]} · Prioridad {priorities[task.priority]}{task.context ? ' · ' + task.context : ''}</small>
            {task.dueDate && task.status === 'OPEN' ? <span className={task.daysUntilDue !== null && task.daysUntilDue < 0 ? 'nx-home-amount--out' : undefined}>{task.dueDate} · {task.daysUntilDue === null ? '' : task.daysUntilDue < 0 ? `Atrasado ${-task.daysUntilDue} días` : task.daysUntilDue === 0 ? 'Hoy' : `Faltan ${task.daysUntilDue} días`}</span> : null}
            {task.completedDate ? <small>Completado: {task.completedDate}</small> : null}
          </div>
          {task.status !== 'ARCHIVED' ? <div className="nx-personal-tasks__actions">
            <Button variant="secondary" disabled={transition.isPending} onClick={() => transition.mutate({ id: task.id, status: task.status === 'OPEN' ? 'DONE' : 'OPEN' })}>{task.status === 'OPEN' ? 'Completar' : 'Reabrir'}</Button>
            <Button variant="secondary" disabled={transition.isPending} onClick={() => transition.mutate({ id: task.id, status: 'ARCHIVED' })}>Archivar</Button>
          </div> : null}
        </div>
      )) : <p>No hay pendientes en esta vista.</p>}
    </Card>
  )
}
