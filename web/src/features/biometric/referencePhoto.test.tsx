import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { CONSENT_TEXTS, withCandidateBasics } from '../../test/candidateServer'
import { jsonResponse, mockFetch, type FetchHandler } from '../../test/fetch'
import { renderApp, signInAs } from '../../test/renderApp'

afterEach(() => {
  vi.unstubAllGlobals()
})

async function open(handler: FetchHandler, options: { enrolled?: boolean; consentGiven?: boolean } = {}) {
  const fetchMock = mockFetch(withCandidateBasics(handler, options))
  signInAs('Candidate')
  await renderApp('/profile/photo')
  await screen.findByRole('heading', { name: 'Kayıt fotoğrafı ve biyometrik rıza' })
  return fetchMock
}

const consentCall = (fetchMock: ReturnType<typeof mockFetch>) =>
  fetchMock.mock.calls.find(([url, init]) => url === '/api/me/biometric-consent' && init?.method === 'POST')

/** Kayıt fotoğrafını yönetici yüklüyor (ekip kararı 30 Kasım); adayın sayfası rıza ve durum için. */
describe('kayıt fotoğrafı ve biyometrik rıza', () => {
  it('aday olmayan kullanıcı kendi ana sayfasına döner', async () => {
    signInAs('Reviewer')
    await renderApp('/profile/photo')

    expect(screen.getByRole('heading', { level: 1, name: /Merhaba/ })).toBeInTheDocument()
  })

  it('aday fotoğraf yükleyemez; sayfada dosya seçme ya da kamera yok', async () => {
    await open(() => jsonResponse(500))

    expect(await screen.findByRole('button', { name: 'Metni oku ve onayla' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Dosya seç' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Kameradan çek' })).not.toBeInTheDocument()
  })

  it('sunucudaki rıza metnini düz yazı olarak gösterir', async () => {
    await open(() => jsonResponse(500))
    await userEvent.click(await screen.findByRole('button', { name: 'Metni oku ve onayla' }))

    expect(screen.getByText('Birinci paragraf.')).toBeInTheDocument()
    expect(screen.getByText('İkinci paragraf.')).toBeInTheDocument()
    expect(screen.getByText(/Metin sürümü kvkk-biometric-v2/)).toBeInTheDocument()
  })

  it('onay kutusu işaretlenmeden rıza gönderilmez; onaylayınca ekrandaki metnin sürümüyle gider', async () => {
    const fetchMock = await open((url, init) => (url === '/api/me/biometric-consent' && init.method === 'POST' ? jsonResponse(204) : jsonResponse(500)))

    await userEvent.click(await screen.findByRole('button', { name: 'Metni oku ve onayla' }))
    expect(screen.getByRole('button', { name: 'Onaylıyorum' })).toBeDisabled()
    await userEvent.click(screen.getByRole('checkbox'))
    await userEvent.click(screen.getByRole('button', { name: 'Onaylıyorum' }))

    expect(await screen.findByRole('status')).toHaveTextContent('Açık rızanız kaydedildi')
    const body = JSON.parse(String(consentCall(fetchMock)![1]!.body))
    expect(body).toEqual({ textVersion: CONSENT_TEXTS.Biometric.version })
  })

  it('rıza var, fotoğraf yoksa sınav sorumlusunun yükleyeceğini söyler ve rıza geri alınabilir', async () => {
    await open(() => jsonResponse(500), { consentGiven: true })

    expect(await screen.findByText('Rızanız alındı, fotoğrafınız bekleniyor')).toBeInTheDocument()
    expect(screen.getByText('Fotoğraf bekleniyor')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Rızamı geri al' })).toBeInTheDocument()
  })

  it('şablon varsa tarihini gösterir ve rıza geri alınabilir', async () => {
    const fetchMock = await open((url, init) => (url === '/api/me/biometric-consent' && init.method === 'DELETE' ? jsonResponse(204) : jsonResponse(500)), {
      enrolled: true,
    })

    expect(await screen.findByText('Yüz şablonunuz hazır')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Rızamı geri al' }))
    const dialog = screen.getByRole('dialog')
    await userEvent.click(dialog.querySelector('.button-danger') as HTMLElement)

    expect(await screen.findByRole('status')).toHaveTextContent('Biyometrik rızanız geri alındı')
    expect(fetchMock.mock.calls.some(([url, init]) => url === '/api/me/biometric-consent' && init?.method === 'DELETE')).toBe(true)
  })

  it('rıza yokken rıza geri alma bölümü görünmez', async () => {
    await open(() => jsonResponse(500))

    expect(screen.queryByRole('button', { name: 'Rızamı geri al' })).not.toBeInTheDocument()
  })
})
