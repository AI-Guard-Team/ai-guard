import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react'
import { defineMessages, useMessages } from '../../i18n/messages'
import { VIEW_HEIGHT, VIEW_WIDTH, clamp, cropRectOf, type CropRect, type Transform } from './cropImage'
import './PhotoCropper.css'

const MAX_ZOOM = 4
const KEY_STEP = 10

const messages = defineMessages({
  tr: {
    area: 'Kırpma alanı. Fotoğrafı sürükleyerek ya da ok tuşlarıyla kaydırın; yüzü ovalin içine getirin.',
    zoom: 'Yakınlaştır',
    hint: 'Fotoğrafı sürükleyin, yakınlaştırın; yüz ovalin içinde, omuzlar görünür olsun.',
    loadFailed: 'Fotoğraf açılamadı. Başka bir dosya deneyin.',
  },
  en: {
    area: 'Crop area. Drag the photo or use the arrow keys to move it; bring the face inside the oval.',
    zoom: 'Zoom',
    hint: 'Drag and zoom the photo; keep the face inside the oval with the shoulders visible.',
    loadFailed: 'The photo could not be opened. Try another file.',
  },
})

interface PhotoCropperProps {
  /** Kırpılacak fotoğrafın adresi (object URL). */
  src: string
  /** Fotoğraf yüklendiğinde ve kırpma alanı her değiştiğinde: görüntü ve kırpılacak dikdörtgen. */
  onChange: (image: HTMLImageElement, rect: CropRect) => void
  onError: (message: string) => void
}

/**
 * Vesikalık kırpma (ekip kararı 30 Kasım: "fotoğraf çekerken kırpma alanı kullanılmalı"). Oran 3:4 sabit; fotoğraf
 * sürüklenir ve yakınlaştırılır, oval yüzün yerini gösterir. Klavyeyle de kullanılır: ok tuşları kaydırır, +/- yakınlaştırır.
 */
export function PhotoCropper({ src, onChange, onError }: PhotoCropperProps) {
  const m = useMessages(messages)
  const imageRef = useRef<HTMLImageElement>(null)
  const drag = useRef<{ id: number; startX: number; startY: number; from: Transform } | null>(null)
  const [size, setSize] = useState<{ width: number; height: number } | null>(null)
  const [t, setT] = useState<Transform>({ zoom: 1, x: 0, y: 0 })
  const change = useRef(onChange)
  useEffect(() => {
    change.current = onChange
  }, [onChange])

  useEffect(() => {
    if (size && imageRef.current) change.current(imageRef.current, cropRectOf(t, size.width, size.height))
  }, [t, size])

  const apply = (next: Transform) => {
    if (size) setT(clamp(next, size.width, size.height))
  }

  // Yakınlaştırma kırpma alanının ortasını sabit tutar.
  const zoomTo = (zoom: number) => {
    if (!size) return
    const base = Math.max(VIEW_WIDTH / size.width, VIEW_HEIGHT / size.height)
    const ratio = (base * zoom) / (base * t.zoom)
    const cx = VIEW_WIDTH / 2
    const cy = VIEW_HEIGHT / 2
    apply({ zoom, x: cx - (cx - t.x) * ratio, y: cy - (cy - t.y) * ratio })
  }

  const onPointerDown = (event: PointerEvent<HTMLDivElement>) => {
    event.currentTarget.setPointerCapture(event.pointerId)
    drag.current = { id: event.pointerId, startX: event.clientX, startY: event.clientY, from: t }
  }
  const onPointerMove = (event: PointerEvent<HTMLDivElement>) => {
    const d = drag.current
    if (!d || d.id !== event.pointerId) return
    apply({ zoom: d.from.zoom, x: d.from.x + event.clientX - d.startX, y: d.from.y + event.clientY - d.startY })
  }
  const onPointerUp = () => {
    drag.current = null
  }

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const moves: Record<string, [number, number]> = {
      ArrowLeft: [KEY_STEP, 0],
      ArrowRight: [-KEY_STEP, 0],
      ArrowUp: [0, KEY_STEP],
      ArrowDown: [0, -KEY_STEP],
    }
    if (moves[event.key]) {
      event.preventDefault()
      const [dx, dy] = moves[event.key]
      apply({ ...t, x: t.x + dx, y: t.y + dy })
    } else if (event.key === '+' || event.key === '=') {
      event.preventDefault()
      zoomTo(Math.min(MAX_ZOOM, t.zoom + 0.1))
    } else if (event.key === '-') {
      event.preventDefault()
      zoomTo(Math.max(1, t.zoom - 0.1))
    }
  }

  const scale = size ? Math.max(VIEW_WIDTH / size.width, VIEW_HEIGHT / size.height) * t.zoom : 1

  return (
    <div className="cropper">
      <div
        className="cropper-view"
        style={{ width: VIEW_WIDTH, height: VIEW_HEIGHT }}
        role="group"
        tabIndex={0}
        aria-label={m.area}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        onKeyDown={onKeyDown}
      >
        <img
          ref={imageRef}
          src={src}
          alt=""
          draggable={false}
          className="cropper-image"
          style={size ? { width: size.width * scale, height: size.height * scale, transform: `translate(${t.x}px, ${t.y}px)` } : { visibility: 'hidden' }}
          onLoad={(event) => {
            const image = event.currentTarget
            const next = { width: image.naturalWidth, height: image.naturalHeight }
            setSize(next)
            // Başlangıçta fotoğraf ortalanır.
            const base = Math.max(VIEW_WIDTH / next.width, VIEW_HEIGHT / next.height)
            setT(clamp({ zoom: 1, x: (VIEW_WIDTH - next.width * base) / 2, y: (VIEW_HEIGHT - next.height * base) / 2 }, next.width, next.height))
          }}
          onError={() => onError(m.loadFailed)}
        />
        <span className="cropper-oval" aria-hidden="true" />
      </div>
      <label className="cropper-zoom">
        <span>{m.zoom}</span>
        <input
          type="range"
          min={1}
          max={MAX_ZOOM}
          step={0.01}
          value={t.zoom}
          disabled={!size}
          onChange={(event) => zoomTo(Number(event.target.value))}
        />
      </label>
      <p className="field-hint">{m.hint}</p>
    </div>
  )
}
