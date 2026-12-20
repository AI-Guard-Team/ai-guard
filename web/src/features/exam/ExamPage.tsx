import { ArrowLeft, ArrowRight, Send } from 'lucide-react'
import { useRef, useState } from 'react'
import { useParams } from 'react-router'
import { Alert } from '../../components/Alert'
import { BrandMark } from '../../components/BrandMark'
import { Button } from '../../components/Button'
import { Skeleton } from '../../components/Skeleton'
import { useCamera } from '../camera/useCamera'
import { agentChip, cameraChip, connectionChip } from './examChips'
import { ExamCameraPreview } from './ExamCameraPreview'
import { FinishedPanel, FullscreenPanel, NotStartedPanel, OfflineBanner, PermissionPanel, ReconnectPanel, TimeUpPanel } from './ExamInterruptions'
import { ExamStatusChips } from './ExamStatusChips'
import { ExamTimeLine, ExamTimer } from './ExamTimer'
import { QuestionCard } from './QuestionCard'
import { QuestionNavigator } from './QuestionNavigator'
import { SubmitDialog } from './SubmitDialog'
import { useCameraPermission, useExamLock, useFullscreen } from './useBrowserState'
import { useExamMonitoring } from './useExamMonitoring'
import { ANSWERABLE, FINISHED, RUNNING, useExamSession } from './useExamSession'
import { defineMessages, useMessages } from '../../i18n/messages'
import './ExamPage.css'

const messages = defineMessages({
  tr: {
    question: (current: string, total: string) => `· Soru ${current}/${total}`,
    submit: 'Sınavı teslim et',
    waitingMedia: 'Sorular kamera ve mikrofon açılınca görünür. Tarayıcı izin isterse "İzin ver"i seçin.',
    previous: 'Önceki',
    next: 'Sonraki',
  },
  en: {
    question: (current: string, total: string) => `· Question ${current}/${total}`,
    submit: 'Submit exam',
    waitingMedia: 'The questions appear once the camera and microphone are on. If the browser asks for permission, choose "Allow".',
    previous: 'Previous',
    next: 'Next',
  },
})

/**
 * Canlı sınav ekranı (Stitch ekran 14) ve kesinti durumları (15). Yan menü yok: aday yalnızca sınava odaklanır.
 * Mantık `useExamSession` ve `useExamMonitoring`'de; bu bileşen durumlara göre çizer.
 */
export function ExamPage() {
  const m = useMessages(messages)
  const { sessionId = '' } = useParams()
  const videoRef = useRef<HTMLVideoElement>(null)
  const camera = useCamera(videoRef)
  const exam = useExamSession(sessionId, videoRef, camera.live, camera.stop)
  const monitoring = useExamMonitoring({ sessionId, state: exam.view?.state, onStateChange: () => void exam.pull() })
  const permission = useCameraPermission()
  const fullscreen = useFullscreen()
  const [questionIndex, setQuestionIndex] = useState(0)
  const [marked, setMarked] = useState<ReadonlySet<string>>(new Set())
  const [confirming, setConfirming] = useState(false)

  const { view, questions, selections, remaining } = exam
  const state = view?.state
  const timeUp = remaining !== null && remaining <= 0 && state !== undefined && RUNNING.has(state)
  const answering = state !== undefined && ANSWERABLE.has(state) && !timeUp
  const index = questions.length === 0 ? 0 : Math.min(questionIndex, questions.length - 1)
  const question = questions[index]
  const answered = questions.filter((item) => selections.get(item.id) != null).length
  // Sınav sürerken ekran kilitli (Esc tek basışta tam ekrandan çıkarmaz); bitince kilit kalkar ve tam ekrandan çıkılır.
  useExamLock(state !== undefined && RUNNING.has(state) && !timeUp, fullscreen.fullscreen)

  const toggleMark = (id: string) =>
    setMarked((current) => {
      const next = new Set(current)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })

  const submit = async () => {
    if (await exam.submit()) setConfirming(false)
  }

  const chips = [cameraChip(state, camera.live || monitoring.live, permission), agentChip(exam.agent), connectionChip(exam.connected, state)]

  return (
    <div className="exam-room">
      <ExamTimeLine remaining={remaining} totalMs={(view?.durationMinutes ?? 0) * 60_000} />
      <header className="exam-topbar">
        <div className="exam-topbar-title">
          <span className="exam-topbar-brand">
            <BrandMark />
          </span>
          {view ? (
            <div className="kicker exam-topbar-meta">
              <span className="exam-topbar-name">
                <h1>{view.examName}</h1>
              </span>
              {question && answering ? (
                <span className="numeric">{m.question(String(index + 1).padStart(2, '0'), String(questions.length).padStart(2, '0'))}</span>
              ) : null}
            </div>
          ) : (
            <Skeleton height="1rem" width="12rem" />
          )}
        </div>
        <ExamTimer remaining={remaining} />
        <div className="exam-topbar-actions">
          <ExamStatusChips chips={chips} />
          {/* Düğme her zaman yer kaplar; sınav sürmüyorsa görünmez ve tıklanamaz (yüklemede çubuk uzamasın). */}
          {state !== undefined && RUNNING.has(state) ? (
            <Button disabled={exam.pending} onClick={() => setConfirming(true)} icon={<Send size={18} aria-hidden="true" />}>
              {m.submit}
            </Button>
          ) : (
            <span className="exam-topbar-placeholder" aria-hidden="true">
              <Button tabIndex={-1} disabled icon={<Send size={18} />}>
                {m.submit}
              </Button>
            </span>
          )}
        </div>
      </header>

      {exam.notice ? <OfflineBanner message={exam.notice} queued={exam.queued} /> : null}

      <main className="exam-main" id="main">
        {exam.error && !confirming ? <Alert tone="danger">{exam.error}</Alert> : null}
        {/* S4: kamera/mikrofon açılamadıysa ya da tarayıcı desteklemiyorsa. */}
        {state === 'InProgress' && monitoring.error ? <Alert tone="warning">{monitoring.error}</Alert> : null}

        {exam.loading ? (
          <div className="exam-layout" aria-busy="true">
            <Skeleton height="26rem" radius="lg" />
            <Skeleton height="16rem" radius="lg" />
          </div>
        ) : !view ? null : FINISHED.has(view.state) ? (
          <FinishedPanel answered={answered} total={questions.length} />
        ) : !RUNNING.has(view.state) ? (
          <NotStartedPanel sessionId={sessionId} />
        ) : timeUp ? (
          <TimeUpPanel />
        ) : view.state === 'InProgress' && fullscreen.supported && !fullscreen.fullscreen ? (
          // Sınav tam ekranda yapılır (ekip kararı 30 Kasım). Tarayıcı tam ekranı yalnızca tıklamayla açtığı için çıkılınca
          // sorular gizlenip dönüş düğmesi gösteriliyor; süre işliyor, çıkış FULLSCREEN_EXIT olarak kaydediliyor.
          <div className="exam-veiled">
            <div className="exam-veil-paper" aria-hidden="true">
              <span />
              <span />
              <span />
              <span />
            </div>
            <FullscreenPanel onEnter={fullscreen.enter} />
          </div>
        ) : view.state === 'PermissionPending' ? (
          <div className="exam-veiled">
            {/* Sorular çizilmiyor (S4); arkadaki bulanık kâğıt yalnızca süs, içinde soru metni yok. */}
            <div className="exam-veil-paper" aria-hidden="true">
              <span />
              <span />
              <span />
              <span />
            </div>
            <PermissionPanel error={monitoring.error} requesting={monitoring.requesting} onRequest={() => void monitoring.requestPermission()} />
          </div>
        ) : (
          <>
            {view.state === 'Disconnected' ? (
              <ReconnectPanel
                videoRef={videoRef}
                cameraLive={camera.live}
                cameraError={camera.error}
                queued={exam.queued}
                pending={exam.pending}
                onOpenCamera={() => void camera.start()}
                onVerify={() => void exam.verifyAgain()}
              />
            ) : null}
            {/* S4: izin istemi yanıtlanana ya da kamera/mikrofon açılana kadar sorular gösterilmiyor; süre işliyor. */}
            {view.state === 'InProgress' && !monitoring.ready && !monitoring.error ? (
              <Alert>{m.waitingMedia}</Alert>
            ) : null}
            {question && monitoring.ready ? (
              <div className="exam-layout">
                <QuestionCard
                  question={question}
                  index={index}
                  total={questions.length}
                  selected={selections.get(question.id)}
                  disabled={!answering || exam.pending}
                  marked={marked.has(question.id)}
                  queued={exam.queued}
                  lastSavedAt={exam.lastSavedAt}
                  onChoose={(option) => exam.choose(question.id, option)}
                  onToggleMark={() => toggleMark(question.id)}
                />
                <div className="exam-sheet-row">
                  <QuestionNavigator questions={questions} current={index} selections={selections} marked={marked} onSelect={setQuestionIndex} />
                  <div className="exam-pager">
                    <Button variant="secondary" disabled={index === 0} onClick={() => setQuestionIndex(index - 1)} icon={<ArrowLeft size={18} aria-hidden="true" />}>
                      {m.previous}
                    </Button>
                    <Button
                      variant="secondary"
                      disabled={index >= questions.length - 1}
                      onClick={() => setQuestionIndex(index + 1)}
                      iconEnd={<ArrowRight size={18} aria-hidden="true" />}
                    >
                      {m.next}
                    </Button>
                  </div>
                </div>
              </div>
            ) : null}
          </>
        )}
      </main>

      {monitoring.stream && RUNNING.has(state ?? '') ? <ExamCameraPreview stream={monitoring.stream} /> : null}

      <SubmitDialog
        open={confirming}
        total={questions.length}
        answered={answered}
        marked={marked.size}
        queued={exam.queued}
        pending={exam.pending}
        error={confirming ? exam.error : null}
        onConfirm={() => void submit()}
        onClose={() => setConfirming(false)}
      />
    </div>
  )
}
