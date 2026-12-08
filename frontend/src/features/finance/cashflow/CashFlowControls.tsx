import { Select } from '../../../design-system'
import './cashflow.css'
import type {
  CashFlowGranularityOption,
  CashFlowMode,
  CashFlowRange,
  ProjectionHorizon,
} from './useCashFlowSeries'

export interface CashFlowControlsProps {
  mode: CashFlowMode
  onModeChange: (mode: CashFlowMode) => void
  range: CashFlowRange
  onRangeChange: (range: CashFlowRange) => void
  granularity: CashFlowGranularityOption
  onGranularityChange: (granularity: CashFlowGranularityOption) => void
  /** Home uses a tighter layout; the full page shows the descriptive select label. */
  compact?: boolean
  projectionDays?: ProjectionHorizon
  onProjectionDaysChange?: (days: ProjectionHorizon) => void
}

const RANGES: CashFlowRange[] = ['1M', '3M', '6M', '12M']
const PROJECTION_HORIZONS: Array<{ days: ProjectionHorizon; label: string }> = [
  { days: 7, label: '7 días' },
  { days: 15, label: '15 días' },
  { days: 30, label: '30 días' },
  { days: 60, label: '60 días' },
  { days: 90, label: '90 días' },
  { days: 91, label: '13 semanas' },
  { days: 365, label: '12 meses' },
]

/**
 * Controles compartidos: REALIZADO | PROYECTADO, rango 1M/3M/6M/12M y
 * agrupación Auto/Día/Semana/Mes (ORDEN MAESTRA §5/§10). La agrupación solo
 * aplica al modo REALIZADO.
 */
export function CashFlowControls({
  mode,
  onModeChange,
  range,
  onRangeChange,
  granularity,
  onGranularityChange,
  compact = false,
  projectionDays = 91,
  onProjectionDaysChange,
}: CashFlowControlsProps) {
  return (
    <div className="nx-cashflow-controls">
      <div className="nx-segmented" role="tablist" aria-label="Modo de flujo de caja">
        {(['REALIZADO', 'PROYECTADO'] as const).map((option) => (
          <button
            key={option}
            type="button"
            role="tab"
            aria-selected={mode === option}
            className={`nx-segmented__option${mode === option ? ' nx-segmented__option--active' : ''}`}
            onClick={() => onModeChange(option)}
          >
            {option === 'REALIZADO' ? 'Realizado' : 'Proyectado'}
          </button>
        ))}
      </div>

      {mode === 'REALIZADO' ? (
        <>
          <div className="nx-segmented" role="group" aria-label="Rango de fechas">
            {RANGES.map((r) => (
              <button
                key={r}
                type="button"
                className={`nx-segmented__option${range === r ? ' nx-segmented__option--active' : ''}`}
                onClick={() => onRangeChange(r)}
              >
                {r}
              </button>
            ))}
          </div>
          <Select
            label={compact ? 'Agrupar' : 'Agrupación'}
            value={granularity}
            onChange={(e) => onGranularityChange(e.target.value as CashFlowGranularityOption)}
          >
            <option value="auto">Auto</option>
            <option value="day">Día</option>
            <option value="week">Semana</option>
            <option value="month">Mes</option>
          </Select>
        </>
      ) : (
        <div className="nx-segmented" role="group" aria-label="Horizonte de proyección">
          {PROJECTION_HORIZONS.map((option) => (
            <button
              key={option.days}
              type="button"
              className={`nx-segmented__option${projectionDays === option.days ? ' nx-segmented__option--active' : ''}`}
              onClick={() => onProjectionDaysChange?.(option.days)}
            >
              {option.label}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
