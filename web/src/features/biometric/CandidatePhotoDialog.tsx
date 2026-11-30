import { ImageUp, RotateCcw } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { uploadCandidatePhoto, type UserSummary } from '../../api/admin'
import { ApiError } from '../../api/client'
import { Alert } from '../../components/Alert'
import { Button } from '../../components/Button'
import { Modal } from '../../components/Modal'
import { common } from '../../i18n/common'
import { defineMessages, useMessages } from '../../i18n/messages'
import { formatDateTime } from '../../lib/format'
import { cropToFile, type CropRect } from './cropImage'
import { PhotoCropper } from './PhotoCropper'
import { PhotoPicker } from './PhotoPicker'
import { PhotoPrepareError, prepareReferencePhoto, rejectedPhotoType } from './prepareReferencePhoto'

const messages = defineMessages({
  tr: {
    title: (name: string) => `Kayıt fotoğrafı: ${name}`,
    intro: 'Adayın vesikalığını seçin ya da kameradan çekin, ardından kırpma alanını yüze göre ayarlayın. Ham fotoğraf saklanmaz; yalnızca şifreli yüz şablonu tutulur.',
    current: (at: string) => `Mevcut şablon ${at} tarihinde oluşturuldu. Yeni fotoğraf eskisinin yerini alır.`,
    noConsentTitle: 'Aday biyometrik açık rıza vermedi',
    noConsent: 'Fotoğraf ancak aday rıza verdikten sonra yüklenebilir. Adaydan hesabıyla girip Kayıt fotoğrafı sayfasında aydınlatma metnini onaylamasını isteyin.',
    upload: 'Fotoğrafı yükle',
    uploading: 'Yüz şablonu çıkarılıyor…',
    another: 'Başka fotoğraf',
    saved: (name: string) => `${name} için kayıt fotoğrafı yüklendi.`,
    failed: 'Fotoğraf yüklenemedi. Lütfen tekrar deneyin.',
    serviceDown: 'Görüntü servisi şu an yanıt vermiyor. Birkaç dakika sonra aynı fotoğrafla tekrar deneyin.',
    fileName: 'vesikalik.jpg',
  },
  en: {
    title: (name: string) => `Reference photo: ${name}`,
    intro: 'Choose the candidate’s ID photo or take one with the camera, then fit the crop area to the face. The original photo is not kept; only an encrypted face template is stored.',
    current: (at: string) => `The current template was created on ${at}. A new photo replaces it.`,
    noConsentTitle: 'The candidate has not given biometric consent',
    noConsent: 'The photo can only be uploaded after the candidate gives consent. Ask the candidate to sign in and accept the privacy notice on the Reference photo page.',
    upload: 'Upload photo',
    uploading: 'Extracting the face template…',
    another: 'Another photo',
    saved: (name: string) => `Reference photo uploaded for ${name}.`,
    failed: 'The photo could not be uploaded. Please try again.',
    serviceDown: 'The image service is not responding right now. Try again with the same photo in a few minutes.',
    fileName: 'id-photo.jpg',
  },
})

interface CandidatePhotoDialogProps {
  candidate: UserSummary | null
  onClose: () => void
  onUploaded: (message: string) => void
}

/** Yöneticinin adaya kayıt fotoğrafı yüklemesi (ekip kararı 30 Kasım): seç ya da çek → kırp → yükle. */
export function CandidatePhotoDialog({ candidate, onClose, onUploaded }: CandidatePhotoDialogProps) {
  const m = useMessages(messages)
  const c = useMessages(common)
  const [source, setSource] = useState<File | null>(null)
  const [error, setError] = useState<{ title?: string; text: string } | null>(null)
  const [pending, setPending] = useState(false)
  const crop = useRef<{ image: HTMLImageElement; rect: CropRect } | null>(null)

  const sourceUrl = useMemo(() => (source ? URL.createObjectURL(source) : null), [source])
  useEffect(() => {
    if (!sourceUrl) return
    return () => URL.revokeObjectURL(sourceUrl)
  }, [sourceUrl])

  const close = () => {
    setSource(null)
    setError(null)
    crop.current = null
    onClose()
  }

  const pick = (file: File) => {
    const typeError = rejectedPhotoType(file)
    setError(typeError ? { text: typeError } : null)
    crop.current = null
    setSource(typeError ? null : file)
  }

  const upload = async () => {
    if (!candidate || !crop.current) return
    setPending(true)
    setError(null)
    try {
      const cropped = await cropToFile(crop.current.image, crop.current.rect, m.fileName)
      // Büyük fotoğraf göndermeden önce tarayıcıda küçültülür (S2).
      await uploadCandidatePhoto(candidate.id, await prepareReferencePhoto(cropped))
      onUploaded(m.saved(candidate.fullName))
      close()
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 503) setError({ text: m.serviceDown })
      else if (caught instanceof ApiError) setError({ title: caught.title, text: caught.message === caught.title ? m.failed : caught.message })
      else setError({ text: caught instanceof PhotoPrepareError ? caught.message : m.failed })
    } finally {
      setPending(false)
    }
  }

  const consent = candidate?.biometricConsent === true

  return (
    <Modal open={candidate !== null} title={candidate ? m.title(candidate.fullName) : ''} onClose={close}>
      <div className="candidate-photo">
        {!consent ? (
          <Alert tone="warning" title={m.noConsentTitle}>
            {m.noConsent}
          </Alert>
        ) : (
          <>
            <p className="field-hint">{m.intro}</p>
            {candidate?.photoEnrolledAt ? <p className="field-hint">{m.current(formatDateTime(candidate.photoEnrolledAt))}</p> : null}
            {sourceUrl ? (
              <PhotoCropper
                key={sourceUrl}
                src={sourceUrl}
                onChange={(image, rect) => {
                  crop.current = { image, rect }
                }}
                onError={(text) => {
                  setSource(null)
                  setError({ text })
                }}
              />
            ) : (
              <PhotoPicker disabled={false} previewUrl={null} onPick={pick} />
            )}
          </>
        )}

        {error ? (
          <Alert tone="danger" title={error.title}>
            {error.text}
          </Alert>
        ) : null}

        <div className="modal-actions">
          <Button variant="secondary" onClick={close}>
            {c.cancel}
          </Button>
          {sourceUrl ? (
            <>
              <Button variant="secondary" disabled={pending} onClick={() => {
                  crop.current = null
                  setError(null)
                  setSource(null)
                }} icon={<RotateCcw size={16} aria-hidden="true" />}>
                {m.another}
              </Button>
              <Button loading={pending} onClick={() => void upload()} icon={<ImageUp size={18} aria-hidden="true" />}>
                {pending ? m.uploading : m.upload}
              </Button>
            </>
          ) : null}
        </div>
      </div>
    </Modal>
  )
}
