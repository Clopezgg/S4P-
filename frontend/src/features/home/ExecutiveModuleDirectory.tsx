import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { filterNavGroups } from '../../app/navigation'
import { Icon } from '../../design-system'

const workspaces = [
  { title: 'Finanzas y tesorería', description: 'Caja, bancos, movimientos y conciliación.', paths: ['/finanzas/tesoreria', '/finanzas/control', '/finanzas/conciliacion', '/finanzas/contabilidad'] },
  { title: 'Compromisos y pagos', description: 'Vencimientos, obligaciones, cobros y comprobantes.', paths: ['/inicio/compromisos', '/finanzas/cuentas-por-pagar', '/finanzas/cuentas-por-cobrar', '/finanzas/comprobantes'] },
  { title: 'Patrimonio y activos', description: 'Activos registrados y documentación vinculable.', paths: ['/finanzas/activos', '/control/documentos'] },
  { title: 'Proyectos y construcción', description: 'Obras, presupuesto, avances y etapas.', paths: ['/proyectos', '/proyectos/presupuestos', '/proyectos/avances', '/proyectos/wbs'] },
  { title: 'Contratistas y proveedores', description: 'Contratos, cuotas y proveedores.', paths: ['/finanzas/libro-contractual', '/abastecimiento/proveedores', '/abastecimiento/contratos'] },
  { title: 'Compras e inventarios', description: 'Solicitudes, recepciones, existencias y almacenes.', paths: ['/abastecimiento/solicitudes', '/abastecimiento/ordenes-de-compra', '/abastecimiento/recepciones', '/abastecimiento/inventario', '/abastecimiento/almacenes'] },
  { title: 'Equipos y mantenimiento', description: 'Equipos registrados, combustible y órdenes de mantenimiento.', paths: ['/recursos/equipos', '/recursos/combustible', '/recursos/mantenimiento'] },
  { title: 'Personas y clientes', description: 'Personal, tiempo y operaciones comerciales.', paths: ['/recursos/personal', '/recursos/cuadrillas', '/recursos/tiempo', '/comercial/clientes', '/comercial/facturacion'] },
  { title: 'Centro documental', description: 'Documentos, evidencias y comprobantes.', paths: ['/control/documentos', '/control/evidencias', '/finanzas/comprobantes'] },
  { title: 'Inteligencia y reportes', description: 'Flujo de caja, reportes y excepciones.', paths: ['/finanzas/flujo-13-semanas', '/control/reportes', '/finanzas/excepciones'] },
  { title: 'Seguridad y configuración', description: 'Aprobaciones, auditoría y configuración.', paths: ['/inicio/aprobaciones', '/control/auditoria', '/control/configuracion'] },
] as const

const normalize = (value: string) => value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase('es')

/** Only links already registered in the permission-filtered navigation are exposed. */
export function executiveWorkspaces(permissions: string[], search = '', advanced = false) {
  const items = filterNavGroups(permissions).flatMap(group => group.items)
  const byPath = new Map(items.map(item => [item.path, item]))
  const term = normalize(search.trim())
  if (advanced) {
    return filterNavGroups(permissions).map(group => ({
      title: group.label,
      description: 'Funciones avanzadas autorizadas',
      links: group.items.filter(item => !term || normalize(group.label + ' ' + item.label).includes(term)),
    })).filter(group => group.links.length)
  }
  return workspaces.map(workspace => ({
    title: workspace.title,
    description: workspace.description,
    links: workspace.paths.flatMap(path => {
      const item = byPath.get(path)
      return item && (!term || normalize(workspace.title + ' ' + workspace.description + ' ' + item.label).includes(term)) ? [item] : []
    }),
  })).filter(group => group.links.length)
}

export function ExecutiveModuleDirectory({ permissions }: { permissions: string[] }) {
  const [search, setSearch] = useState('')
  const [advanced, setAdvanced] = useState(false)
  const groups = useMemo(() => executiveWorkspaces(permissions, search, advanced), [permissions, search, advanced])
  return (
    <section className="s4p-executive" aria-labelledby="s4p-executive-title">
      <header className="s4p-executive__head">
        <div><p className="nx-home__eyebrow">S4P · Espacios de trabajo</p>
          <h2 id="s4p-executive-title">Centro de mando</h2>
          <p>Accede a las funciones habilitadas de la compañía activa.</p>
        </div>
        <button type="button" className="s4p-executive__switch" aria-pressed={advanced} onClick={() => setAdvanced(value => !value)}>
          {advanced ? 'Modo profesional activo' : 'Activar modo profesional'}
        </button>
      </header>
      <label className="s4p-executive__search">Buscar módulo o función
        <input type="search" value={search} onChange={event => setSearch(event.target.value)} placeholder="Ej. contratos, activos, inventario" />
      </label>
      {groups.length ? <div className="s4p-executive__grid">
        {groups.map(group => <article className="s4p-executive__module" key={group.title}>
          <h3>{group.title}</h3><p>{group.description}</p>
          <ul>{group.links.map(link => <li key={link.path}><Link to={link.path}><Icon name={link.icon} /><span>{link.label}</span><span aria-hidden="true">→</span></Link></li>)}</ul>
        </article>)}
      </div> : <p role="status">No hay funciones autorizadas que coincidan con la búsqueda.</p>}
    </section>
  )
}
