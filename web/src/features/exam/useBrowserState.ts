import { useEffect, useRef, useState } from 'react'

/** Tarayıcının kamera izni (Permissions API). Desteklenmiyorsa null. İzin değişince güncellenir. */
export function useCameraPermission(): PermissionState | null {
  const [permission, setPermission] = useState<PermissionState | null>(null)
  useEffect(() => {
    const permissions = navigator.permissions
    if (!permissions?.query) return
    let current: PermissionStatus | undefined
    let alive = true
    void permissions
      .query({ name: 'camera' as PermissionName })
      .then((status) => {
        if (!alive) return
        current = status
        setPermission(status.state)
        status.onchange = () => setPermission(status.state)
      })
      .catch(() => undefined)
    return () => {
      alive = false
      if (current) current.onchange = null
    }
  }, [])
  return permission
}

/**
 * Tam ekran durumu. Tarayıcı tam ekranı yalnızca kullanıcı tıklamasıyla açıyor; FULLSCREEN_EXIT olayı
 * ancak tam ekrana girilmişse oluşur (S4).
 */
export function useFullscreen() {
  const [fullscreen, setFullscreen] = useState(() => typeof document !== 'undefined' && document.fullscreenElement != null)
  useEffect(() => {
    const onChange = () => setFullscreen(document.fullscreenElement != null)
    document.addEventListener('fullscreenchange', onChange)
    return () => document.removeEventListener('fullscreenchange', onChange)
  }, [])
  const enter = () => {
    void document.documentElement.requestFullscreen?.()?.catch(() => undefined)
  }
  return { fullscreen, supported: typeof document !== 'undefined' && document.fullscreenEnabled === true, enter }
}

/** Keyboard Lock API'nin kullanılan kısmı (Chrome ve Edge'de var; TypeScript'in DOM tiplerinde yok). */
interface KeyboardLock {
  lock?: (keys?: string[]) => Promise<void>
  unlock?: () => void
}

function keyboard(): KeyboardLock | undefined {
  return (navigator as Navigator & { keyboard?: KeyboardLock }).keyboard
}

/**
 * Sınav ekranı kilidi (ekip kararı 1 Aralık: çevrim içi sınav uygulamalarındaki gibi). Sınav sürerken ve tam ekrandayken
 * Esc tuşu kilitlenir: Chrome ve Edge'de tam ekrandan çıkmak için Esc'yi basılı tutmak gerekir, tek basış yetmez.
 * Sınav bitince (`locked` false) kilit kalkar ve tam ekrandan çıkılır. Tarayıcı Alt+Tab, Windows tuşu gibi işletim
 * sistemi kısayollarını engelleyemez; sekme ve pencere değişikliği yine `TAB_BLUR` olarak kaydediliyor.
 */
export function useExamLock(locked: boolean, fullscreen: boolean) {
  useEffect(() => {
    if (!locked || !fullscreen) return
    void keyboard()?.lock?.(['Escape'])?.catch(() => undefined)
    return () => keyboard()?.unlock?.()
  }, [locked, fullscreen])

  // Kilit kalkınca (teslim, süre bitti, oturum kapandı) ya da sınav ekranından çıkılınca tam ekran da kapanır.
  // Yalnızca kilitliden kilitsize geçişte: sayfa ilk yüklenirken durum henüz bilinmiyor ve kimlik adımında açılan
  // tam ekran o sırada kapatılmamalı.
  const wasLocked = useRef(false)
  useEffect(() => {
    if (locked) {
      wasLocked.current = true
      return
    }
    if (!wasLocked.current) return
    wasLocked.current = false
    if (typeof document !== 'undefined' && document.fullscreenElement) void document.exitFullscreen?.()?.catch(() => undefined)
  }, [locked])
  useEffect(
    () => () => {
      keyboard()?.unlock?.()
      if (typeof document !== 'undefined' && document.fullscreenElement) void document.exitFullscreen?.()?.catch(() => undefined)
    },
    [],
  )
}
