import { useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Button, Card, LoadingState } from '../../design-system'
import { apiFetch, friendlyApiMessage } from '../../services/httpClient'

type Scope = 'PERSONAL' | 'BUSINESS' | 'THIRD_PARTY'
type Priority = 'LOW' | 'NORMAL' | 'HIGH'
type Status = 'OPEN' | 'DONE' | 'ARCHIVED'
type Recurrence = 'NONE' | 'DAILY' | 'WEEKLY' | 'MONTHLY' | 'YEARLY'
interface Task {
  id: string; title: string; context: string | null; scope: Scope; priority: Priority
  dueDate: string | null; status: Status; completedDate: string | null; daysUntilDue: number | null
  category: string | null; notes: string | null; recurrence: Recurrence
}
const priorities = { HIGH: 'Alta', NORMAL: 'Normal', LOW: 'Baja' }
const scopes = { PERSONAL: 'Personal', BUSINESS: 'Empresa', THIRD_PARTY: 'Terceros' }
const recurrences: Record<Recurrence, string> = { NONE: 'No repetir', DAILY: 'Diaria', WEEKLY: 'Semanal', MONTHLY: 'Mensual', YEARLY: 'Anual' }

export function HomePersonalTasks({ companyId }: { companyId: string }) {
  const client = useQueryClient()
  const key = ['personal-tasks', companyId]
  const [title, setTitle] = useState('')
  const [context, setContext] = useState('')
  const [dueDate, setDueDate] = useState('')
  const [priority, setPriority] = useState<Priority>('NORMAL')
  const [scope, setScope] = useState<Scope>('PERSONAL')
  const [category, setCategory] = useState('')
  const [notes, setNotes] = useState('')
  const [recurrence, setRecurrence] = useState<Recurrence>('NONE')
  const [editingId, setEditingId] = useState<string | null>(null)
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState<Status>('OPEN')
  const query = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => apiFetch<Task[]>(`/personal-tasks?companyId=${encodeURIComponent(companyId)}`, { signal }),
  })
  const create = useMutation({
    mutationFn: () => apiFetch<Task>('/personal-tasks', {
      method: 'POST', body: JSON.stringify({ companyId, title: title.trim(), context: context.trim() || null, category: category.trim() || null, notes: notes.trim() || null, dueDate: dueDate || null, scope, priority, recurrence }),
    }),
    onSuccess: () => { resetForm(); setFilter('OPEN'); void client.invalidateQueries({ queryKey: key }) },
  })
  const update = useMutation({
    mutationFn: () => apiFetch<Task>(`/personal-tasks/${editingId}`, {
      method: 'PUT', body: JSON.stringify({ companyId, title: title.trim(), context: context.trim() || null, category: category.trim() || null, notes: notes.trim() || null, dueDate: dueDate || null, scope, priority, recurrence }),
    }),
    onSuccess: () => { resetForm(); void client.invalidateQueries({ queryKey: key }) },
  })
  const transition = useMutation({
    mutationFn: ({ id, status }: { id: string; status: Status }) => apiFetch<Task>(`/personal-tasks/${id}/status`, {
      method: 'PATCH', body: JSON.stringify({ status }),
    }),
    onSuccess: () => { void client.invalidateQueries({ queryKey: key }) },
  })
  const rows = Array.isArray(query.data) ? query.data : []
  const needle = search.trim().toLocaleLowerCase('es-HN')
  const visible = rows.filter(task => task.status === filter && (!needle || [task.title, task.context, task.category, task.notes].some(value => value?.toLocaleLowerCase('es-HN').includes(needle)))).sort((a, b) =>
    (a.daysUntilDue ?? Infinity) - (b.daysUntilDue ?? Infinity) ||
    ['HIGH', 'NORMAL', 'LOW'].indexOf(a.priority) - ['HIGH', 'NORMAL', 'LOW'].indexOf(b.priority) ||
    a.title.localeCompare(b.title),
  )
  function resetForm() {
    setTitle(''); setContext(''); setCategory(''); setNotes(''); setDueDate('')
    setPriority('NORMAL'); setScope('PERSONAL'); setRecurrence('NONE'); setEditingId(null)
  }
  function edit(task: Task) {
    setEditingId(task.id); setTitle(task.title); setContext(task.context ?? ''); setCategory(task.category ?? '')
    setNotes(task.notes ?? ''); setDueDate(task.dueDate ?? ''); setPriority(task.priority); setScope(task.scope); setRecurrence(task.recurrence)
  }
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (title.trim().length >= 2 && !create.isPending && !update.isPending) (editingId ? update : create).mutate()
  }
  return (
    <Card title="Mis pendientes">
      <p>Agenda privada de actividades. Crear o completar un pendiente no mueve dinero.</p>
      <form className="nx-personal-tasks__form" onSubmit={submit}>
        <label className="nx-personal-tasks__wide">{editingId ? 'Editar pendiente' : 'Nuevo pendiente'}<input required minLength={2} maxLength={200} value={title} onChange={e => setTitle(e.target.value)} placeholder="¿Qué necesitas hacer?" /></label>
        <label className="nx-personal-tasks__wide">Referencia opcional<input maxLength={200} value={context} onChange={e => setContext(e.target.value)} placeholder="Vehículo, terreno, proyecto…" /></label>
        <label>Categoría<input maxLength={80} value={category} onChange={e => setCategory(e.target.value)} placeholder="Vehículos, obra…" /></label>
        <label>Fecha límite<input type="date" value={dueDate} onChange={e => setDueDate(e.target.value)} /></label>
        <label>Prioridad<select value={priority} onChange={e => setPriority(e.target.value as Priority)}>{Object.entries(priorities).map(([value,label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <label>Ámbito<select value={scope} onChange={e => setScope(e.target.value as Scope)}>{Object.entries(scopes).map(([value,label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <label>Recurrencia<select value={recurrence} onChange={e => setRecurrence(e.target.value as Recurrence)}>{Object.entries(recurrences).map(([value,label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <label className="nx-personal-tasks__wide">Notas<textarea maxLength={4000} rows={3} value={notes} onChange={e => setNotes(e.target.value)} placeholder="Detalle, evidencia o instrucciones…" /></label>
        <div className="nx-personal-tasks__actions"><Button type="submit" disabled={title.trim().length < 2 || create.isPending || update.isPending}>{editingId ? 'Guardar cambios' : 'Agregar pendiente'}</Button>{editingId ? <Button type="button" variant="secondary" onClick={resetForm}>Cancelar</Button> : null}</div>
      </form>
      {create.isError || update.isError || transition.isError ? <p role="alert">{friendlyApiMessage(create.error || update.error || transition.error)}</p> : null}
      <div className="nx-personal-tasks__filters"><label>Buscar <input type="search" value={search} onChange={e => setSearch(e.target.value)} placeholder="Título, categoría o notas" /></label><label>Mostrar <select value={filter} onChange={e => setFilter(e.target.value as Status)}>
        <option value="OPEN">Abiertos ({rows.filter(t => t.status === 'OPEN').length})</option>
        <option value="DONE">Completados ({rows.filter(t => t.status === 'DONE').length})</option>
        <option value="ARCHIVED">Archivados</option>
      </select></label></div>
      {query.isPending ? <LoadingState label="Cargando pendientes…" /> : query.isError || !Array.isArray(query.data) ? <p role="alert">No se pudo cargar la agenda. <button type="button" onClick={() => query.refetch()}>Reintentar</button></p> : visible.length ? visible.map(task => (
        <div className="nx-personal-tasks__row" key={task.id}>
          <div>
            <strong>{task.title}</strong>
            <small>{scopes[task.scope]} · Prioridad {priorities[task.priority]}{task.category ? ' · ' + task.category : ''}{task.context ? ' · ' + task.context : ''}</small>
            {task.notes ? <small>{task.notes}</small> : null}
            {task.recurrence !== 'NONE' ? <small>Recurrencia {recurrences[task.recurrence].toLocaleLowerCase('es-HN')}</small> : null}
            {task.dueDate && task.status === 'OPEN' ? <span className={task.daysUntilDue !== null && task.daysUntilDue < 0 ? 'nx-home-amount--out' : undefined}>{task.dueDate} · {task.daysUntilDue === null ? '' : task.daysUntilDue < 0 ? `Atrasado ${-task.daysUntilDue} días` : task.daysUntilDue === 0 ? 'Hoy' : `Faltan ${task.daysUntilDue} días`}</span> : null}
            {task.completedDate ? <small>Completado: {task.completedDate}</small> : null}
          </div>
          {task.status !== 'ARCHIVED' ? <div className="nx-personal-tasks__actions">
            <Button variant="secondary" disabled={update.isPending} onClick={() => edit(task)}>Editar</Button>
            <Button variant="secondary" disabled={transition.isPending} onClick={() => transition.mutate({ id: task.id, status: task.status === 'OPEN' ? 'DONE' : 'OPEN' })}>{task.status === 'OPEN' ? 'Completar' : 'Reabrir'}</Button>
            <Button variant="secondary" disabled={transition.isPending} onClick={() => transition.mutate({ id: task.id, status: 'ARCHIVED' })}>Archivar</Button>
          </div> : null}
        </div>
      )) : <p>No hay pendientes en esta vista.</p>}
    </Card>
  )
}
