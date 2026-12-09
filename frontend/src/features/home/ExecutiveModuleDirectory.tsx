import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { executiveWorkspaces } from './executiveWorkspaces'
import { Icon } from '../../design-system'
import { useModuleVisibility } from '../../hooks/useModuleVisibility'

export function ExecutiveModuleDirectory({ permissions }: { permissions: string[] }) {
  const [search, setSearch] = useState('')
  const [advanced, setAdvanced] = useState(false)
  const hiddenModules = useModuleVisibility()
  const groups = useMemo(() => executiveWorkspaces(permissions, search, advanced, hiddenModules), [permissions, search, advanced, hiddenModules])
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
