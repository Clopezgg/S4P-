import { NavList } from './NavList'
import { NavLink, useLocation } from 'react-router-dom'
import { filterNavGroups } from '../app/navigation'
import { Icon } from '../design-system'
import { useAuth } from '../features/auth/auth-context'
import { useModuleVisibility } from '../hooks/useModuleVisibility'

export function Sidebar() {
  const { user } = useAuth()
  const { pathname } = useLocation()
  const groups = filterNavGroups(user?.permissions, useModuleVisibility())
  return (
    <aside className="nx-sidebar">
      <div className="nx-sidebar__brand" aria-label="S4P Enterprise Platform">
        <img className="nx-sidebar__brand-logo" src="/s4p-logo.svg" alt="S4P Enterprise Platform" />
      </div>
      <nav className="nx-signature-rail" aria-label="Espacios de trabajo">
        {groups.map(group => {
          const item = group.items[0]
          const active = group.items.some(candidate => candidate.path === pathname || (candidate.path !== '/inicio' && pathname.startsWith(candidate.path + '/')))
          return item ? <NavLink key={group.key} to={item.path} title={group.label} aria-label={'Abrir espacio ' + group.label} end={item.path === '/inicio'} className={active ? 'nx-signature-rail__link is-active' : 'nx-signature-rail__link'}><Icon name={item.icon} /></NavLink> : null
        })}
      </nav>
      <NavList />
    </aside>
  )
}
