import { Monitor, Moon, Sun } from 'lucide-react'
import useTheme, { THEME_OPTIONS } from '../hooks/useTheme'

const icons = { light: Sun, dark: Moon, system: Monitor }

export function ThemeControl({appearance = 'compact'}) {
  const { preference, setTheme } = useTheme()
  if (appearance === 'previews') {
    return <div className="ax-theme-previews" role="radiogroup" aria-label="Appearance">
      {THEME_OPTIONS.map(([value, label]) => {
        const Icon = icons[value]
        return <button key={value} type="button" role="radio" aria-checked={preference === value} className={`ax-theme-preview ${value}`} onClick={() => setTheme(value)}>
          <span className="ax-theme-preview-screen"><Icon size={18}/><span/></span>
          <span className="ax-theme-preview-label"><Icon size={14}/>{label}</span>
          {preference === value && <small>Selected</small>}
        </button>
      })}
    </div>
  }
  return <div className="ax-theme-control" role="radiogroup" aria-label="Appearance">
    {THEME_OPTIONS.map(([value, label]) => {
      const Icon = icons[value]
      return <button key={value} type="button" role="radio" aria-checked={preference === value} aria-label={value === 'system' ? 'System Default' : label} title={value === 'system' ? 'System Default' : label} onClick={() => setTheme(value)}>
        <Icon size={15}/><span>{value === 'system' ? 'System' : label}</span>
      </button>
    })}
  </div>
}
