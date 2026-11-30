import { useEffect, useRef } from 'react'
import { defineMessages, useMessages } from '../../i18n/messages'

const messages = defineMessages({
  tr: { label: 'Kamera görüntünüz', hint: 'Kamera açık' },
  en: { label: 'Your camera', hint: 'Camera on' },
})

/**
 * Sınav sırasında adayın kendi kamera görüntüsü (ekip kararı 30 Kasım). İzleme için açılan akışı gösterir; yeni bir
 * kamera açmaz, kare göndermez. Aday kadrajdan çıktığını görebilsin diye köşede sabit; görüntü aynalı (yalnızca ekranda).
 */
export function ExamCameraPreview({ stream }: { stream: MediaStream }) {
  const m = useMessages(messages)
  const videoRef = useRef<HTMLVideoElement>(null)

  useEffect(() => {
    const video = videoRef.current
    if (!video) return
    video.srcObject = stream
    // Bazı ortamlarda (eski tarayıcı, test) play() Promise döndürmüyor.
    void video.play?.()?.catch(() => undefined)
    return () => {
      video.srcObject = null
    }
  }, [stream])

  return (
    <figure className="exam-camera" aria-label={m.label}>
      <video ref={videoRef} muted playsInline autoPlay />
      <figcaption>
        <span className="exam-camera-dot" aria-hidden="true" />
        {m.hint}
      </figcaption>
    </figure>
  )
}
