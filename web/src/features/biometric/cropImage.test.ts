import { describe, expect, it } from 'vitest'
import { VIEW_HEIGHT, VIEW_WIDTH, clamp, cropRectOf } from './cropImage'

describe('vesikalık kırpma hesabı', () => {
  it('yakınlaştırma yokken fotoğrafın 3:4 oranında en büyük bölümünü kırpar', () => {
    // 1200×1600 zaten 3:4: tamamı alınır.
    const rect = cropRectOf({ zoom: 1, x: 0, y: 0 }, 1200, 1600)
    expect([rect.sx, rect.sy, rect.sw, rect.sh].map((v) => Math.round(v) + 0)).toEqual([0, 0, 1200, 1600])
  })

  it('iki kat yakınlaşınca alanın yarısını, kaydırılan yerden kırpar', () => {
    const t = clamp({ zoom: 2, x: -VIEW_WIDTH / 2, y: -VIEW_HEIGHT / 2 }, 1200, 1600)
    const rect = cropRectOf(t, 1200, 1600)
    expect(rect.sw).toBeCloseTo(600)
    expect(rect.sh).toBeCloseTo(800)
    expect(rect.sx).toBeCloseTo(300)
    expect(rect.sy).toBeCloseTo(400)
  })

  it('fotoğraf alanın dışına kaydırılamaz; kırpılan bölüm hep fotoğrafın içinde kalır', () => {
    const t = clamp({ zoom: 1.5, x: 500, y: -5000 }, 1600, 1200) // yatay fotoğraf
    const rect = cropRectOf(t, 1600, 1200)
    expect(rect.sx).toBeGreaterThanOrEqual(0)
    expect(rect.sy + rect.sh).toBeLessThanOrEqual(1200 + 1e-6)
    expect(rect.sw / rect.sh).toBeCloseTo(3 / 4)
  })
})
