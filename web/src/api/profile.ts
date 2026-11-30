import { apiRequest } from './client'

// Rıza ve geri alma A3 kartından, durum UI1'den (K-36). Kayıt fotoğrafını yönetici yüklüyor (`api/admin.ts`).
export const PROFILE_ENDPOINTS = {
  biometricConsent: '/api/me/biometric-consent',
  biometricStatus: '/api/me/biometric',
} as const

/** `GET /api/me/biometric`: yüz şablonu ve biyometrik rıza var mı; vektör ya da fotoğraf dönmüyor. */
export interface BiometricStatus {
  enrolled: boolean
  enrolledAt?: string | null
  consentTextVersion?: string | null
  /** Geri alınmamış biyometrik açık rıza var; yönetici fotoğrafı ancak bu durumda yükleyebilir. */
  consentGiven?: boolean
}

export async function getBiometricStatus(signal?: AbortSignal): Promise<BiometricStatus> {
  return (await apiRequest<BiometricStatus>(PROFILE_ENDPOINTS.biometricStatus, { signal })) ?? { enrolled: false }
}

/** `textVersion`: ekranda gösterilen biyometrik rıza metninin sürümü (`GET /api/consent-texts/Biometric`). */
export function giveBiometricConsent(textVersion: string): Promise<void> {
  return apiRequest(PROFILE_ENDPOINTS.biometricConsent, { method: 'POST', body: { textVersion } })
}

export function withdrawBiometricConsent(): Promise<void> {
  return apiRequest(PROFILE_ENDPOINTS.biometricConsent, { method: 'DELETE' })
}
