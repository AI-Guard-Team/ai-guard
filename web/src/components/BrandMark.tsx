import logo from '../assets/logo.png'
import './BrandMark.css'

interface BrandMarkProps {
  /** "dark": lacivert zemin üzerinde (yan menü, giriş paneli). */
  tone?: 'dark' | 'light'
  subtitle?: string
  /** Açılış animasyonu bu işarete konar. Aynı anda görünen tek yuva seçilir. */
  anchor?: boolean
}

/** Marka: daire mühür ve ad. Mühür `src/assets/logo.png`. */
export function BrandMark({ tone = 'dark', subtitle, anchor = false }: BrandMarkProps) {
  return (
    <div className={`brand brand-${tone}`}>
      <span className="logo-badge brand-mark" {...(anchor ? { 'data-logo-dock': '' } : {})} aria-hidden="true">
        <img src={logo} alt="" />
      </span>
      <span className="brand-text">
        <span className="brand-name">AI-Guard</span>
        {subtitle ? <span className="brand-subtitle">{subtitle}</span> : null}
      </span>
    </div>
  )
}
