import { filterNavGroups } from '../../app/navigation'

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
export function executiveWorkspaces(permissions: string[], search = '', advanced = false, hiddenModules: ReadonlySet<string> = new Set()) {
  const items = filterNavGroups(permissions, hiddenModules).flatMap(group => group.items)
  const byPath = new Map(items.map(item => [item.path, item]))
  const term = normalize(search.trim())
  if (advanced) {
    return filterNavGroups(permissions, hiddenModules).map(group => ({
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

