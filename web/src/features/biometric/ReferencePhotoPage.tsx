import { CircleCheck, FileCheck2, ScanFace, UserRoundCheck } from 'lucide-react'
import { useCallback, useState } from 'react'
import { ApiError } from '../../api/client'
import { getBiometricStatus, giveBiometricConsent, withdrawBiometricConsent } from '../../api/profile'
import { Alert, FormAlert } from '../../components/Alert'
import { Button } from '../../components/Button'
import { Checkbox } from '../../components/Checkbox'
import { Modal } from '../../components/Modal'
import { ProfileHero } from '../../pages/profile/ProfileHero'
import { Panel } from '../../components/Panel'
import { Skeleton } from '../../components/Skeleton'
import { StatusBadge } from '../../components/StatusBadge'
import { useToast } from '../../components/useToast'
import { useResource } from '../../hooks/useResource'
import { ProfileTabs } from '../../pages/profile/ProfileTabs'
import { ConsentTextPanel } from '../consent/ConsentTextPanel'
import { useConsentText } from '../consent/useConsentText'
import { common } from '../../i18n/common'
import { defineMessages, useMessages } from '../../i18n/messages'
import { formatDateTime } from '../../lib/format'
import './ReferencePhotoPage.css'

const messages = defineMessages({
  tr: {
    steps: [
      { title: 'Açık rızanızı verin', text: 'Biyometrik veri aydınlatma metnini okuyup bu sayfadan onaylayın.' },
      { title: 'Fotoğrafınız yüklenir', text: 'Vesikalık fotoğrafınızı sınav sorumlusu yükler. Ham fotoğraf saklanmaz, yalnızca şifreli yüz şablonu tutulur.' },
      { title: 'Sınav başında doğrulama', text: 'Her sınavın başında kameradan yüzünüz bu şablonla karşılaştırılır.' },
    ],
    statusFailed: 'Kayıt fotoğrafı durumu yüklenemedi.',
    consentSaved: 'Açık rızanız kaydedildi. Fotoğrafınızı sınav sorumlusu yükleyecek.',
    consentFailed: 'Rıza kaydedilemedi. Lütfen tekrar deneyin.',
    withdrawn: 'Biyometrik rızanız geri alındı ve yüz şablonunuz silindi.',
    withdrawFailed: 'Rıza geri alınamadı. Lütfen tekrar deneyin.',
    title: 'Kayıt fotoğrafı ve biyometrik rıza',
    description: 'Sınav başında kimliğiniz, sınav sorumlusunun yüklediği vesikalıktan çıkarılan yüz şablonuyla doğrulanır.',
    ready: 'Şablon hazır',
    waiting: 'Fotoğraf bekleniyor',
    noConsent: 'Rıza yok',
    readyTitle: 'Yüz şablonunuz hazır',
    readyText: (at: string) =>
      `${at} tarihinde sınav sorumlusunun yüklediği fotoğraftan oluşturuldu. Ham fotoğraf şablon çıkarıldıktan sonra saklanmadı; yalnızca şifreli şablon tutuluyor.`,
    waitingTitle: 'Rızanız alındı, fotoğrafınız bekleniyor',
    waitingText: 'Vesikalığınızı sınav sorumlusu yükleyecek. Fotoğraf yüklenene kadar sınavlara başlayamazsınız; gecikirse sınav sorumlusuna başvurun.',
    gateTitle: 'Önce açık rızanız gerekiyor',
    gateText: 'Fotoğrafınızdan yüz şablonu çıkarılabilmesi için biyometrik veri aydınlatma metnini okuyup onaylamanız gerekir. Rıza vermezseniz fotoğrafınız yüklenemez.',
    gateAction: 'Metni oku ve onayla',
    consentGiven: 'Açık rıza verildi · metni gör',
    withdrawTitle: 'Biyometrik rızayı geri al',
    withdrawText: 'Yüz şablonunuz hemen silinir. Sınav sırasında geri alırsanız oturumunuz iptal edilir.',
    withdraw: 'Rızamı geri al',
    guide: 'Nasıl işler?',
    consentTitle: 'Biyometrik veri aydınlatma metni',
    consented: 'Bu metne açık rıza verdiniz.',
    consentLabel: 'Metni okudum; yüz fotoğrafımdan kimlik doğrulaması için biyometrik şablon çıkarılmasına açık rıza veriyorum.',
    approve: 'Onaylıyorum',
    saving: 'Kaydediliyor…',
    withdrawConfirm: 'Yüz şablonunuz silinir. Sınavlara yeniden girebilmek için rıza vermeniz ve fotoğrafınızın yeniden yüklenmesi gerekir. Bu işlem geri alınamaz.',
    withdrawing: 'Geri alınıyor…',
  },
  en: {
    steps: [
      { title: 'Give your explicit consent', text: 'Read the biometric data privacy notice and accept it on this page.' },
      { title: 'Your photo is uploaded', text: 'The exam coordinator uploads your ID photo. The original photo is not kept; only an encrypted face template is stored.' },
      { title: 'Verification at the start', text: 'At the start of each exam, your face on camera is compared with this template.' },
    ],
    statusFailed: 'The reference photo status could not be loaded.',
    consentSaved: 'Your consent was saved. The exam coordinator will upload your photo.',
    consentFailed: 'Consent could not be saved. Please try again.',
    withdrawn: 'Your biometric consent was withdrawn and your face template deleted.',
    withdrawFailed: 'Consent could not be withdrawn. Please try again.',
    title: 'Reference photo and biometric consent',
    description: 'At the start of each exam, your identity is verified with the face template extracted from the ID photo the exam coordinator uploads.',
    ready: 'Template ready',
    waiting: 'Waiting for photo',
    noConsent: 'No consent',
    readyTitle: 'Your face template is ready',
    readyText: (at: string) =>
      `Created on ${at} from the photo uploaded by the exam coordinator. The original photo was not kept after the template was extracted; only the encrypted template is stored.`,
    waitingTitle: 'Consent received, waiting for your photo',
    waitingText: 'The exam coordinator will upload your ID photo. You cannot start exams until it is uploaded; if it takes long, contact the exam coordinator.',
    gateTitle: 'Your explicit consent comes first',
    gateText: 'Before a face template can be extracted from your photo, you need to read and accept the biometric data privacy notice. Without consent your photo cannot be uploaded.',
    gateAction: 'Read and accept',
    consentGiven: 'Consent given · view text',
    withdrawTitle: 'Withdraw biometric consent',
    withdrawText: 'Your face template is deleted immediately. If you withdraw during an exam, your session is cancelled.',
    withdraw: 'Withdraw my consent',
    guide: 'How it works',
    consentTitle: 'Biometric data privacy notice',
    consented: 'You have given explicit consent to this text.',
    consentLabel: 'I have read the text and give explicit consent to extracting a biometric template from my face photo for identity verification.',
    approve: 'I agree',
    saving: 'Saving…',
    withdrawConfirm: 'Your face template will be deleted. To take exams again you need to give consent and have your photo uploaded again. This cannot be undone.',
    withdrawing: 'Withdrawing…',
  },
})

/** Sunucunun reddi rıza metninin eskimesinden mi (A3: "Rıza metni güncel değil"); dilden bağımsız, ham gövdeden okunur. */
function staleConsentText(error: ApiError): boolean {
  const title = (error.body as { title?: unknown } | undefined)?.title
  return error.status === 400 && typeof title === 'string' && (title.includes('Rıza metni') || title.includes('consent text is out of date'))
}

/**
 * Adayın biyometrik rızası ve kayıt fotoğrafı durumu (Stitch ekran 8; A3, K-27, K-36). Fotoğrafı aday değil sınav
 * sorumlusu (yönetici) yüklüyor (ekip kararı 30 Kasım); aday burada yalnızca açık rıza verir ya da geri alır.
 */
export function ReferencePhotoPage() {
  const m = useMessages(messages)
  const c = useMessages(common)
  const showToast = useToast()
  const consentText = useConsentText('Biometric')
  const loadStatus = useCallback((signal: AbortSignal) => getBiometricStatus(signal), [])
  const status = useResource(loadStatus, m.statusFailed)
  const [consentOpen, setConsentOpen] = useState(false)
  const [consentChecked, setConsentChecked] = useState(false)
  const [consentError, setConsentError] = useState<string | null>(null)
  const [granting, setGranting] = useState(false)
  const [withdrawOpen, setWithdrawOpen] = useState(false)
  const [withdrawError, setWithdrawError] = useState<string | null>(null)
  const [withdrawing, setWithdrawing] = useState(false)

  const enrolled = status.data?.enrolled === true
  const consentGiven = status.data?.consentGiven === true

  const grant = async () => {
    const version = consentText.data?.version
    if (!version) return
    setGranting(true)
    setConsentError(null)
    try {
      await giveBiometricConsent(version)
      setConsentOpen(false)
      setConsentChecked(false)
      status.reload()
      showToast(m.consentSaved, 'success')
    } catch (caught) {
      setConsentError(caught instanceof ApiError ? caught.message : m.consentFailed)
      if (caught instanceof ApiError && staleConsentText(caught)) consentText.reload()
    } finally {
      setGranting(false)
    }
  }

  const withdraw = async () => {
    setWithdrawing(true)
    setWithdrawError(null)
    try {
      await withdrawBiometricConsent()
      setWithdrawOpen(false)
      status.reload()
      showToast(m.withdrawn, 'success')
    } catch (caught) {
      setWithdrawError(caught instanceof ApiError ? caught.message : m.withdrawFailed)
    } finally {
      setWithdrawing(false)
    }
  }

  return (
    <>
      <ProfileHero />
      <ProfileTabs />

      <div className="photo-layout">
        <div className="photo-main">
          <Panel
            title={m.title}
            description={m.description}
            aside={
              status.loading && !status.data ? (
                <Skeleton width="7rem" height="1.5rem" radius="lg" />
              ) : (
                <StatusBadge tone={enrolled ? 'success' : 'warning'} dot>
                  {enrolled ? m.ready : consentGiven ? m.waiting : m.noConsent}
                </StatusBadge>
              )
            }
          >
            {status.error ? <Alert tone="danger">{status.error}</Alert> : null}
            {status.data ? (
              enrolled && status.data.enrolledAt ? (
                <Alert tone="success" live={false} title={m.readyTitle}>
                  <p>{m.readyText(formatDateTime(status.data.enrolledAt))}</p>
                </Alert>
              ) : consentGiven ? (
                <Alert tone="info" live={false} title={m.waitingTitle}>
                  <p>{m.waitingText}</p>
                </Alert>
              ) : (
                // Açık rıza (KVKK). Metin ve onay açılır pencerede.
                <div className="consent-gate">
                  <span className="consent-gate-icon" aria-hidden="true">
                    <FileCheck2 size={26} />
                  </span>
                  <div>
                    <strong>{m.gateTitle}</strong>
                    <p>{m.gateText}</p>
                  </div>
                  <Button onClick={() => setConsentOpen(true)} icon={<FileCheck2 size={18} aria-hidden="true" />}>
                    {m.gateAction}
                  </Button>
                </div>
              )
            ) : null}
            {consentGiven ? (
              <button type="button" className="consent-given" onClick={() => setConsentOpen(true)}>
                <CircleCheck size={16} aria-hidden="true" />
                {m.consentGiven}
              </button>
            ) : null}
          </Panel>

          {consentGiven ? (
            <Panel title={m.withdrawTitle} description={m.withdrawText}>
              <Button variant="danger" onClick={() => setWithdrawOpen(true)}>
                {m.withdraw}
              </Button>
            </Panel>
          ) : null}
        </div>

        <Panel title={m.guide} tone="accent" className="photo-guide" headingLevel={2}>
          <span className="photo-guide-icon" aria-hidden="true">
            <ScanFace size={30} />
          </span>
          <ol className="photo-rules photo-steps">
            {m.steps.map((step, index) => (
              <li key={step.title}>
                <span className="photo-rule-ok">
                  {index === 1 ? <UserRoundCheck size={16} aria-hidden="true" /> : <CircleCheck size={16} aria-hidden="true" />}
                  {step.title}
                </span>
                <span className="photo-step-text">{step.text}</span>
              </li>
            ))}
          </ol>
        </Panel>
      </div>

      <Modal open={consentOpen} title={m.consentTitle} onClose={() => setConsentOpen(false)}>
        <div className="consent-modal">
          <ConsentTextPanel resource={consentText} />
          {consentGiven ? (
            <p className="consent-modal-done">
              <CircleCheck size={16} aria-hidden="true" /> {m.consented}
            </p>
          ) : (
            <>
              <Checkbox
                checked={consentChecked}
                disabled={!consentText.data}
                onChange={(event) => setConsentChecked(event.target.checked)}
                label={m.consentLabel}
              />
              <FormAlert message={consentError} />
              <div className="modal-actions">
                <Button variant="secondary" onClick={() => setConsentOpen(false)}>
                  {c.cancel}
                </Button>
                <Button disabled={!consentChecked || !consentText.data} loading={granting} onClick={() => void grant()}>
                  {granting ? m.saving : m.approve}
                </Button>
              </div>
            </>
          )}
        </div>
      </Modal>

      <Modal open={withdrawOpen} title={m.withdrawTitle} onClose={() => setWithdrawOpen(false)}>
        <FormAlert message={withdrawError} />
        <p>{m.withdrawConfirm}</p>
        <div className="modal-actions">
          <Button variant="secondary" onClick={() => setWithdrawOpen(false)}>
            {c.cancel}
          </Button>
          <Button variant="danger" loading={withdrawing} onClick={() => void withdraw()}>
            {withdrawing ? m.withdrawing : m.withdraw}
          </Button>
        </div>
      </Modal>
    </>
  )
}
