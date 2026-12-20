/** Vesikalık oranı (en:boy = 3:4). Kırpma alanı bu oranda sabit; yüz ovale göre konumlanır. */
export const CROP_ASPECT = 3 / 4
/** Kırpma alanının ekrandaki genişliği (px); çıktı çözünürlüğü fotoğrafın kendisinden gelir. */
export const VIEW_WIDTH = 270
export const VIEW_HEIGHT = VIEW_WIDTH / CROP_ASPECT

/** Kırpma alanındaki konum: yakınlaştırma ve fotoğrafın sol üst köşesinin alana göre yeri (px). */
export interface Transform {
  zoom: number
  x: number
  y: number
}

export interface CropRect {
  sx: number
  sy: number
  sw: number
  sh: number
}

/** Görüntü kırpma alanını her zaman doldursun: boşluk kalacak kadar kaydırılamaz ya da uzaklaştırılamaz. */
export function clamp(t: Transform, width: number, height: number): Transform {
  const scale = Math.max(VIEW_WIDTH / width, VIEW_HEIGHT / height) * t.zoom
  const minX = VIEW_WIDTH - width * scale
  const minY = VIEW_HEIGHT - height * scale
  return { zoom: t.zoom, x: Math.min(0, Math.max(minX, t.x)), y: Math.min(0, Math.max(minY, t.y)) }
}

/** Ekrandaki konumdan, fotoğrafın kendi piksellerinde kırpılacak dikdörtgen. */
export function cropRectOf(t: Transform, width: number, height: number): CropRect {
  const scale = Math.max(VIEW_WIDTH / width, VIEW_HEIGHT / height) * t.zoom
  return { sx: -t.x / scale, sy: -t.y / scale, sw: VIEW_WIDTH / scale, sh: VIEW_HEIGHT / scale }
}

/** Seçilen kırpma alanını JPEG olarak çıkarır; çözünürlük fotoğrafın kendisinden (küçültme sonra yapılıyor). */
export function cropToFile(image: HTMLImageElement, rect: CropRect, name: string): Promise<File> {
  const canvas = document.createElement('canvas')
  canvas.width = Math.max(1, Math.round(rect.sw))
  canvas.height = Math.max(1, Math.round(rect.sh))
  const context = canvas.getContext('2d')
  if (!context) return Promise.reject(new Error('canvas'))
  context.drawImage(image, rect.sx, rect.sy, rect.sw, rect.sh, 0, 0, canvas.width, canvas.height)
  return new Promise((resolve, reject) =>
    canvas.toBlob((blob) => (blob ? resolve(new File([blob], name, { type: 'image/jpeg' })) : reject(new Error('blob'))), 'image/jpeg', 0.92),
  )
}
