import { useMemo, useState } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import { filterNavGroups, filterSimpleNavGroups } from '../app/navigation'
import { Icon } from '../design-system'
import { useAuth } from '../features/auth/auth-context'
import { useModuleVisibility } from '../hooks/useModuleVisibility'

interface NavListProps {
  onNavigate?: () => void
  /** 'drawer' añade buscador de módulos y secciones colapsables (móvil). */
  variant?: 'sidebar' | 'drawer'
}

/**
 * NavList del shell moderno (sidebar/drawer). SAP GUI usa su propia
 * SapWorkstation y nunca atraviesa esta composición.
 */
export function NavList({ onNavigate, variant = 'sidebar' }: NavListProps) {
  const { user } = useAuth()
  const { pathname } = useLocation()
  const [query, setQuery] = useState('')
  const [showAdvanced, setShowAdvanced] = useState(false)
  const hiddenGroups = useModuleVisibility()
  const groups = useMemo(
    () => filterSimpleNavGroups(user?.permissions, showAdvanced || query.trim().length > 0, hiddenGroups),
    [user?.permissions, showAdvanced, query, hiddenGroups],
  )

  const normalized = query.trim().toLowerCase()
  const filteredGroups = normalized
    ? groups
        .map((group) => ({
          ...group,
          items: group.items.filter((item) => item.label.toLowerCase().includes(normalized)),
        }))
        .filter((group) => group.items.length > 0)
    : groups

  const isDrawer = variant === 'drawer'
  const allGroups = filterNavGroups(user?.permissions, hiddenGroups)
  const currentGroup = allGroups.find(group => group.items.some(item => item.path === pathname)) ?? allGroups.find(group => group.items.some(item => pathname.startsWith(item.path + '/')))
  const visiblePaths = new Set(filteredGroups.flatMap(group => group.items.map(item => item.path)))
  const contextual = currentGroup?.items.filter(item => !visiblePaths.has(item.path)) ?? []

  return (
    <nav className="nx-sidebar__nav" aria-label="Navegación principal">
      {isDrawer ? (
        <input
          type="search"
          className="nx-sidebar__search"
          placeholder="Buscar módulo…"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          aria-label="Buscar módulo"
        />
      ) : null}

      {filteredGroups.map((group) => (
        <div key={group.key} className="nx-sidebar__group">
          <p className="nx-sidebar__group-label">{group.label}</p>
          <ul className="nx-sidebar__list">
            {group.items.map((item) => (
              <li key={item.path}>
                <NavLink
                  to={item.path}
                  end
                  onClick={onNavigate}
                  className={({ isActive }) =>
                    ['nx-sidebar__link', isActive ? 'nx-sidebar__link--active' : '']
                      .filter(Boolean)
                      .join(' ')
                  }
                >
                  <Icon name={item.icon} />
                  {item.label}
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      ))}
      {!isDrawer && !showAdvanced && contextual.length > 0 ? <div className="nx-sidebar__group nx-signature-context-group">
        <p className="nx-sidebar__group-label">{currentGroup?.label}</p>
        <ul className="nx-sidebar__list">{contextual.map(item => <li key={item.path}><NavLink to={item.path} end onClick={onNavigate} className={({isActive}) => 'nx-sidebar__link' + (isActive ? ' nx-sidebar__link--active' : '')}><Icon name={item.icon}/>{item.label}</NavLink></li>)}</ul>
      </div> : null}
      <button
        type="button"
        className="nx-sidebar__link"
        aria-expanded={showAdvanced}
        onClick={() => setShowAdvanced(current => !current)}
      >
        <Icon name="settings" />
        {showAdvanced ? 'Ocultar funciones avanzadas' : 'Ver funciones avanzadas'}
      </button>
    </nav>
  )
}
