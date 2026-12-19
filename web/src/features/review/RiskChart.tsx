import { useMemo, useRef, useState, type PointerEvent } from 'react'
import type { ScorePoint } from '../../api/review'
import { defineMessages, useMessages } from '../../i18n/messages'
import { formatTimeSeconds } from '../../lib/format'
import '../../components/Table.css'

const messages = defineMessages({
  tr: {
    empty: 'Skor geçmişi yok; oturumda skora katkı yapan olay olmadı.',
    label: (count: number, last: string) => `Risk skorunun zaman içindeki değişimi: ${count} ölçüm, son skor ${last}.`,
    time: 'Saat',
    score: 'Skor',
    tooltip: (time: string, score: string) => `${time} · skor ${score}`,
    table: 'Risk skoru ölçümleri',
  },
  en: {
    empty: 'No score history; no event contributed to the score in this session.',
    label: (count: number, last: string) => `Risk score over time: ${count} measurements, last score ${last}.`,
    time: 'Time',
    score: 'Score',
    tooltip: (time: string, score: string) => `${time} · score ${score}`,
    table: 'Risk score measurements',
  },
})

const WIDTH = 640
const HEIGHT = 200
const PAD = { top: 12, right: 12, bottom: 26, left: 36 }
const PLOT_W = WIDTH - PAD.left - PAD.right
const PLOT_H = HEIGHT - PAD.top - PAD.bottom

/** Eksendeki sayılar için 1, 2, 5 × 10ⁿ adımlı yuvarlak bir üst sınır ve adım. */
function niceScale(max: number): { top: number; step: number } {
  const raw = Math.max(max, 1) / 4
  const power = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 5, 10].map((n) => n * power).find((n) => n >= raw) ?? raw
  return { top: Math.ceil(Math.max(max, 1) / step) * step, step }
}

const score = (value: number) => (Math.round(value * 10) / 10).toLocaleString()

/**
 * Risk skorunun zaman içindeki değişimi (S5'teki "Risk grafiği", ekip kararı 30 Kasım ile geri geldi). Tek seri, tek
 * eksen; skor sunucunun hesabı (azalma dahil). Üzerine gelince o anki ölçüm yazılır; ekran okuyucu için tablo da var.
 */
export function RiskChart({ points, start, end }: { points: ScorePoint[]; start: number; end: number }) {
  const m = useMessages(messages)
  const svgRef = useRef<SVGSVGElement>(null)
  const [hover, setHover] = useState<number | null>(null)

  const data = useMemo(
    () => points.map((point) => ({ at: new Date(point.at).getTime(), score: point.score })).sort((a, b) => a.at - b.at),
    [points],
  )
  if (data.length === 0) return <p className="table-empty">{m.empty}</p>

  const from = Math.min(start, data[0].at)
  const to = Math.max(end, data[data.length - 1].at, from + 60_000)
  const { top, step } = niceScale(Math.max(...data.map((d) => d.score)))
  const x = (t: number) => PAD.left + ((t - from) / (to - from)) * PLOT_W
  const y = (s: number) => PAD.top + PLOT_H - (s / top) * PLOT_H
  const path = data.map((d, i) => `${i === 0 ? 'M' : 'L'}${x(d.at).toFixed(1)},${y(d.score).toFixed(1)}`).join(' ')
  const area = `${path} L${x(data[data.length - 1].at).toFixed(1)},${y(0)} L${x(data[0].at).toFixed(1)},${y(0)} Z`
  const ticks = Array.from({ length: Math.round(top / step) + 1 }, (_, i) => i * step)
  const timeTicks = [from, from + (to - from) / 2, to]
  const last = data[data.length - 1]

  const onMove = (event: PointerEvent<SVGSVGElement>) => {
    const box = svgRef.current?.getBoundingClientRect()
    if (!box || box.width === 0) return
    const px = ((event.clientX - box.left) / box.width) * WIDTH
    let best = 0
    for (let i = 1; i < data.length; i += 1) if (Math.abs(x(data[i].at) - px) < Math.abs(x(data[best].at) - px)) best = i
    setHover(best)
  }

  const active = hover === null ? null : data[hover]

  return (
    <div className="risk-chart">
      <svg
        ref={svgRef}
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        role="img"
        aria-label={m.label(data.length, score(last.score))}
        onPointerMove={onMove}
        onPointerLeave={() => setHover(null)}
      >
        {ticks.map((tick) => (
          <g key={tick} className="risk-chart-grid">
            <line x1={PAD.left} x2={WIDTH - PAD.right} y1={y(tick)} y2={y(tick)} />
            <text x={PAD.left - 6} y={y(tick)} dy="0.32em" textAnchor="end">
              {tick.toLocaleString()}
            </text>
          </g>
        ))}
        {timeTicks.map((tick, i) => (
          <text key={tick} className="risk-chart-axis" x={x(tick)} y={HEIGHT - 6} textAnchor={i === 0 ? 'start' : i === 2 ? 'end' : 'middle'}>
            {formatTimeSeconds(new Date(tick).toISOString())}
          </text>
        ))}
        <path className="risk-chart-area" d={area} />
        <path className="risk-chart-line" d={path} />
        {active ? (
          <g className="risk-chart-hover">
            <line x1={x(active.at)} x2={x(active.at)} y1={PAD.top} y2={PAD.top + PLOT_H} />
            <circle cx={x(active.at)} cy={y(active.score)} r={5} />
          </g>
        ) : null}
      </svg>
      {active ? (
        <p
          className="risk-chart-tooltip"
          style={{ left: `${(x(active.at) / WIDTH) * 100}%`, top: `${(y(active.score) / HEIGHT) * 100}%` }}
          aria-hidden="true"
        >
          {m.tooltip(formatTimeSeconds(new Date(active.at).toISOString()), score(active.score))}
        </p>
      ) : null}
      <table className="visually-hidden">
        <caption>{m.table}</caption>
        <thead>
          <tr>
            <th scope="col">{m.time}</th>
            <th scope="col">{m.score}</th>
          </tr>
        </thead>
        <tbody>
          {data.map((d) => (
            <tr key={d.at}>
              <td>{formatTimeSeconds(new Date(d.at).toISOString())}</td>
              <td>{score(d.score)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
