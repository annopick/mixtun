export function summarize(intervals: number[], target: number) {
  const n = intervals.length
  if (!n) return null
  const sorted = [...intervals].sort((a, b) => a - b)
  const percentile = (p: number) => sorted[Math.ceil(n * p) - 1]
  return {
    n, hz: 1000 * n / intervals.reduce((a, b) => a + b),
    p50: percentile(.5), p95: percentile(.95), p99: percentile(.99),
    max: sorted[n - 1], within: intervals.filter(ms => ms <= 1000 / target).length / n
  }
}

type Clock = Pick<Window, 'requestAnimationFrame' | 'cancelAnimationFrame'>

export function sample(clock: Clock, draw: (ms: number) => void) {
  const intervals: number[] = []
  let previous: number | undefined
  let pending: number | undefined
  let stopped = false
  function frame(ms: number) {
    if (previous !== undefined) intervals.push(ms - previous)
    previous = ms
    draw(ms)
    pending = clock.requestAnimationFrame(frame)
  }
  function visible(show: boolean) {
    if (!show) {
      if (pending !== undefined) clock.cancelAnimationFrame(pending)
      pending = previous = undefined
    } else if (!stopped && pending === undefined) {
      pending = clock.requestAnimationFrame(frame)
    }
  }
  return {
    visible,
    stop() {
      stopped = true
      visible(false)
      return intervals
    }
  }
}

export const rows = 10000, height = 24, pool = 12
export function firstRow(offset: number) {
  return Math.max(0, Math.min(rows - pool, Math.floor(offset / height)))
}
