import { useEffect, useRef, useState } from 'react'
import logo from '../assets/logo.png'
import './LogoFlight.css'

interface LogoFlightProps {
  /** Animasyon bitince veya oynatılmayınca bir kez. */
  onSettle?: () => void
}

/** Bu sekmede bir kez oynar. Karar modülde durur; StrictMode ikinci kurulumda da aynı kalır. */
let flightAllowed = import.meta.env.MODE !== 'test'

const APPEAR_MS = 500
const HOLD_MS = 600
const FLY_MS = 800
const EASE = 'cubic-bezier(0.22, 1, 0.36, 1)'

function reducedMotion(): boolean {
  return typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches
}

/** Ekranda duran marka yuvası. Çekmece menüdeki kopya solda kaldığı için elenir. */
function visibleDock(): HTMLElement | null {
  const docks = document.querySelectorAll<HTMLElement>('[data-logo-dock]')
  for (const dock of docks) {
    const box = dock.getBoundingClientRect()
    if (box.width < 8 || box.height < 8) continue
    if (box.left < 0 || box.top < 0) continue
    if (getComputedStyle(dock).display === 'none') continue
    return dock
  }
  return null
}

function finishFlight(settle?: () => void) {
  flightAllowed = false
  document.documentElement.removeAttribute('data-logo-flight')
  settle?.()
}

/**
 * Sayfa açılışı: mühür ortada belirir, sonra kenardaki marka yerine uçar.
 * Hedef konum uçuş anında ölçülür; yuva uçuş bitene kadar tamamen gizlidir.
 * Testte ve azaltılmış harekette oynatılmaz.
 */
export function LogoFlight({ onSettle }: LogoFlightProps) {
  const [play] = useState(() => {
    const yes = flightAllowed && !reducedMotion()
    if (yes) document.documentElement.dataset.logoFlight = '1'
    return yes
  })
  const [done, setDone] = useState(false)
  const settle = useRef(onSettle)
  useEffect(() => {
    settle.current = onSettle
  }, [onSettle])

  useEffect(() => {
    if (!play) {
      settle.current?.()
      return
    }

    let cancelled = false
    let appearAnimation: Animation | undefined
    let flyAnimation: Animation | undefined
    let veilAnimation: Animation | undefined
    let flyTimer = 0

    const frame = requestAnimationFrame(() => {
      const badge = document.querySelector<HTMLElement>('.logo-flight')
      const veil = document.querySelector<HTMLElement>('.logo-flight-veil')
      if (cancelled) return
      if (!badge || !visibleDock()) {
        finishFlight(settle.current)
        setDone(true)
        return
      }

      flightAllowed = false
      appearAnimation = badge.animate(
        [
          { transform: 'translate(-50%, -50%) scale(0.86)', opacity: 0 },
          { transform: 'translate(-50%, -50%) scale(1)', opacity: 1 },
        ],
        { duration: APPEAR_MS, easing: EASE, fill: 'forwards' },
      )

      // Uçuş hedefi, yuva yerine oturduktan sonra ölçülür; giriş kayması eski konumu kilitlemesin.
      flyTimer = window.setTimeout(() => {
        if (cancelled) return
        const dock = visibleDock()
        if (!dock) {
          finishFlight(settle.current)
          setDone(true)
          return
        }

        const from = badge.getBoundingClientRect()
        const to = dock.getBoundingClientRect()
        const dx = to.left + to.width / 2 - (from.left + from.width / 2)
        const dy = to.top + to.height / 2 - (from.top + from.height / 2)
        const scale = to.width / from.width

        if (veil) {
          veilAnimation = veil.animate([{ opacity: 1 }, { opacity: 0 }], {
            duration: FLY_MS,
            easing: EASE,
            fill: 'forwards',
          })
        }

        flyAnimation = badge.animate(
          [
            { transform: 'translate(-50%, -50%) scale(1)', opacity: 1 },
            {
              transform: `translate(calc(-50% + ${dx}px), calc(-50% + ${dy}px)) scale(${scale})`,
              opacity: 1,
            },
          ],
          { duration: FLY_MS, easing: EASE, fill: 'forwards' },
        )

        void flyAnimation.finished
          .then(() => {
            if (cancelled) return
            // Önce yuva görünsün, sonra uçan mühür kaldırılsın; boş daire ya da kayma olmasın.
            finishFlight(settle.current)
            requestAnimationFrame(() => {
              if (!cancelled) setDone(true)
            })
          })
          .catch(() => {
            finishFlight()
          })
      }, APPEAR_MS + HOLD_MS)
    })

    return () => {
      cancelled = true
      cancelAnimationFrame(frame)
      window.clearTimeout(flyTimer)
      appearAnimation?.cancel()
      flyAnimation?.cancel()
      veilAnimation?.cancel()
    }
  }, [play])

  if (!play || done) return null

  return (
    <>
      <div className="logo-flight-veil" aria-hidden="true" />
      <span className="logo-badge logo-flight" aria-hidden="true">
        <img src={logo} alt="" />
      </span>
    </>
  )
}
