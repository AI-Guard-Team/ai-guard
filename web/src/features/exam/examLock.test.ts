import { renderHook } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { useExamLock } from './useBrowserState'

const keyboard = { lock: vi.fn(async () => undefined), unlock: vi.fn() }
const exitFullscreen = vi.fn(async () => undefined)

function stubFullscreen(active: boolean) {
  Object.defineProperty(navigator, 'keyboard', { configurable: true, value: keyboard })
  Object.defineProperty(document, 'fullscreenElement', { configurable: true, get: () => (active ? document.documentElement : null) })
  Object.defineProperty(document, 'exitFullscreen', { configurable: true, value: exitFullscreen })
}

afterEach(() => {
  vi.clearAllMocks()
})

describe('sınav ekranı kilidi', () => {
  it('sınav sürerken tam ekrandaysa Esc kilitlenir', () => {
    stubFullscreen(true)
    renderHook(() => useExamLock(true, true))

    expect(keyboard.lock).toHaveBeenCalledWith(['Escape'])
    expect(exitFullscreen).not.toHaveBeenCalled()
  })

  it('sınav bitince kilit kalkar ve tam ekrandan çıkılır', () => {
    stubFullscreen(true)
    const { rerender } = renderHook(({ locked }) => useExamLock(locked, true), { initialProps: { locked: true } })

    rerender({ locked: false })

    expect(keyboard.unlock).toHaveBeenCalled()
    expect(exitFullscreen).toHaveBeenCalledTimes(1)
  })

  it('sayfa ilk açılırken (durum henüz bilinmiyor) tam ekranı kapatmaz', () => {
    stubFullscreen(true)
    renderHook(() => useExamLock(false, true))

    expect(exitFullscreen).not.toHaveBeenCalled()
  })
})
