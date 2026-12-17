import { useEffect, useRef, useState } from 'react'
import logo from '../assets/logo.png'
import './LogoFlight.css'

interface LogoFlightProps {
  /** Animasyon bitince veya oynatılmayınca bir kez. */
  onSettle?: () => void
}

/** Bu sekmede bir kez oynar. Karar modülde durur; StrictMode ikinci kurulumda da aynı kalır. */
let flightAllowed = import.meta.env.MODE !== 'test'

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

/**
 * Sayfa açılışı: mühür ortada belirir, sonra kenardaki marka yerine uçar.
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
    let animation: Animation | undefined
    let veilAnimation: Animation | undefined
    const frame = requestAnimationFrame(() => {
      const dock = visibleDock()
      const badge = document.querySelector<HTMLElement>('.logo-flight')
      const veil = document.querySelector<HTMLElement>('.logo-flight-veil')
      if (cancelled) return
      if (!dock || !badge) {
        flightAllowed = false
        document.documentElement.removeAttribute('data-logo-flight')
        setDone(true)
        settle.current?.()
        return
      }

      flightAllowed = false
      const from = badge.getBoundingClientRect()
      const to = dock.getBoundingClientRect()
      const dx = to.left + to.width / 2 - (from.left + from.width / 2)
      const dy = to.top + to.height / 2 - (from.top + from.height / 2)
      const scale = to.width / from.width
      // Belirme, ortada duruş, sonra kenara uçuş. Duruş uzun: mühür okunabilsin.
      const appear = 500
      const hold = 2000
      const fly = 800
      const total = appear + hold + fly
      const held = (appear + hold) / total
      if (veil) {
        veilAnimation = veil.animate(
          [
            { opacity: 1, offset: 0 },
            { opacity: 1, offset: held },
            { opacity: 0, offset: 1 },
          ],
          { duration: total, easing: 'cubic-bezier(0.22, 1, 0.36, 1)', fill: 'forwards' },
        )
      }
      animation = badge.animate(
        [
          { transform: 'translate(-50%, -50%) scale(0.86)', opacity: 0, offset: 0 },
          { transform: 'translate(-50%, -50%) scale(1)', opacity: 1, offset: appear / total },
          { transform: 'translate(-50%, -50%) scale(1)', opacity: 1, offset: (appear + hold) / total },
          {
            transform: `translate(calc(-50% + ${dx}px), calc(-50% + ${dy}px)) scale(${scale})`,
            opacity: 1,
            offset: 1,
          },
        ],
        { duration: total, easing: 'cubic-bezier(0.22, 1, 0.36, 1)', fill: 'forwards' },
      )
      void animation.finished
        .then(() => {
          if (cancelled) return
          document.documentElement.removeAttribute('data-logo-flight')
          setDone(true)
          settle.current?.()
        })
        .catch(() => {
          // Sayfa değişince animasyon iptal edilir; köşedeki mühür görünür kalır.
          document.documentElement.removeAttribute('data-logo-flight')
        })
    })

    return () => {
      cancelled = true
      cancelAnimationFrame(frame)
      animation?.cancel()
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
