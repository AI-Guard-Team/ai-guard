import { render, waitFor } from '@testing-library/react'
import { StrictMode } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { useExamLock } from './useBrowserState'

function Lock() {
  useExamLock(true, true)
  return null
}

afterEach(() => {
  Reflect.deleteProperty(document, 'fullscreenElement')
  Reflect.deleteProperty(document, 'exitFullscreen')
})

function fakeFullscreen() {
  Object.defineProperty(document, 'fullscreenElement', { configurable: true, value: document.documentElement })
  const exit = vi.fn(() => Promise.resolve())
  Object.defineProperty(document, 'exitFullscreen', { configurable: true, value: exit })
  return exit
}

describe('sınav ekranı kilidi', () => {
  it('StrictMode çift takışında kimlik adımında açılan tam ekranı kapatmaz', async () => {
    const exit = fakeFullscreen()
    render(
      <StrictMode>
        <Lock />
      </StrictMode>,
    )
    await new Promise((resolve) => window.setTimeout(resolve, 10))
    expect(exit).not.toHaveBeenCalled()
  })

  it('sınav ekranından çıkılınca tam ekranı kapatır', async () => {
    const exit = fakeFullscreen()
    const { unmount } = render(<Lock />)
    unmount()
    await waitFor(() => expect(exit).toHaveBeenCalled())
  })
})
