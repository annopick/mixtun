import assert from 'node:assert/strict'
import {readFileSync, statSync} from 'node:fs'
import {resolve} from 'node:path'
import {pathToFileURL} from 'node:url'
import {summarize} from './probe.ts'

const check = (value, message) => assert.ok(value, message)
const lines = path => readFileSync(path, 'utf8').trim().split(/\r?\n/)
const time = event => Date.parse(event.at)

export function scroll(events) {
  const starts = events.filter(e => e.event === 'start')
  check(starts.length === 1, '每次进程只采一轮')
  const start = starts[0]
  const end = events[events.indexOf(start) + 1]
  check(end?.event === 'idle' && end.complete === true && start.seconds === 60 &&
    time(end) - time(start) >= 59900 && time(end) - time(start) <= 61000, '需要连续完整的 60 秒，无切换或缩放')
  check(start.visible === true && end.visible === true &&
    ['target','width','height','dpr'].every(k => start[k] === end[k] && start[k] > 0) &&
    [60,120,144,165].includes(start.target), '窗口不可见或参数不一致')
  const {intervals, frames} = end
  check(intervals.length && intervals.length + 1 === frames &&
    intervals.every(x => Number.isFinite(x) && x > 0), '回调序列无效')
  const raf = summarize(intervals, start.target)
  assert.deepEqual(end.summary, raf)
  check(Math.abs(intervals.reduce((a,b) => a+b) - (time(end)-time(start))) <= 200, '回调未覆盖采集窗口')
  return {start, end, raf}
}

export function series(rows, from, until, maxGap, frames) {
  let last, total = 0
  const intervals = []
  for (const [us, value] of rows) {
    check(Number.isSafeInteger(us) && us >= from && us <= until &&
      Number.isFinite(value) && value > 0, '时间或读数无效')
    if (frames) check(Number.isInteger(value) && value <= frames && (!last || value > last[1]), '呈现帧号无效')
    if (last) {
      const gap = us - last[0]
      check(gap > 0 && (frames || gap <= maxGap), '时间戳倒序、重复或断采')
      intervals.push(gap / 1000)
      total += gap * (last[1] + value) / 2
    }
    last = [us, value]
  }
  check(intervals.length && rows[0][0] - from <= maxGap && until - last[0] <= maxGap, '未覆盖采集窗口')
  return {intervals, mean: total / (last[0] - rows[0][0])}
}

function readLog(file) {
  const events = lines(file).map(s => JSON.parse(s))
  check(events.every((e,i) => Number.isFinite(time(e)) && (!i || time(e) >= time(events[i-1]))), '事件时间无效')
  check(events[0]?.event === 'ready' && events.at(-1)?.event === 'quit', '需要从加载到退出的完整日志')
  return events
}

function verify(path) {
  const meta = JSON.parse(readFileSync(path,'utf8'))
  const {kind, source, state, hz, log, raw, csv} = meta
  const local = file => resolve(path, '..', file)
  check(['device','display','source','sync','conditions'].every(k =>
    typeof meta[k] === 'string' && meta[k].trim()), '缺少环境、仪器或同步说明')
  check([60,120,144,165].includes(hz), '需记录已核对的显示模式')
  const events = state === 'closed' ? [] : readLog(local(log))
  const run = state === 'scroll' ? scroll(events) : null
  if (run) check(run.start.target === hz, '预算与显示模式不符')
  if (kind === 'raf' && run && source === 'webview') return {raf:run.raf}
  const presentation = kind === 'present'
  check(presentation ? run && ['camera','display-trace'].includes(source) :
    kind === 'power' && source === 'input-meter', '来源或状态错误')
  const [header,...data] = lines(local(csv))
  assert.equal(header, presentation ? 'epoch_us,frame' : 'epoch_us,watts')
  const rows = data.map(line => {
    check(/^\d+,\d+(\.\d+)?$/.test(line), 'CSV 格式错误')
    return line.split(',').map(Number)
  })
  check(typeof raw === 'string' && raw.trim() && statSync(local(raw)).isFile() && statSync(local(raw)).size > 0, '需提供仪器原始记录索引')
  if (presentation) {
    const {intervals} = series(rows, time(run.start)*1000, time(run.end)*1000, 100000, run.end.frames)
    // A missing presented-frame row could be a frozen frame or a gap in the instrument.
    return {raf:run.raf, observedPresentations:summarize(intervals,hz),
      unseen:run.end.frames-rows.length, traceContinuity:'requires-review'}
  }
  check(['closed','static','minimized','scroll'].includes(state), '未知功耗状态')
  const from = Date.parse(meta.from)
  check(Number.isFinite(from), '需要功耗采样起点')
  if (run) {
    check(from >= time(run.start)+10000 && from+45000 <= time(run.end), '功耗窗口超界')
  } else if (events.length) {
    if (state === 'minimized') {
      check(events[0].visible && events.some(e => e.event === 'visibility' &&
        !e.visible && time(e) <= from-10000), '需要从前台切换至隐藏的事件')
    }
    const prior = events.filter(e => time(e) <= from-10000).at(-1)
    check(['ready','visibility','resize'].includes(prior?.event) && prior.visible === (state === 'static') &&
      !events.some(e => e.event === 'start') && time(events[events.indexOf(prior)+1]) >= from+45000,
      '无法确认静止或隐藏窗口')
  } else check(state === 'closed', '需要窗口日志')
  const {mean} = series(rows, from*1000, (from+45000)*1000, 1500000)
  check(rows.length >= 45, '需要至少 45 个仪器读数')
  return {state, meanInputW:mean, seconds:(rows.at(-1)[0]-rows[0][0])/1e6}
}

export function telemetry(rows) {
  const key = 'SystemPowerInAccumulatorCount'
  const changes = rows.filter((e,i) => i && e[key] !== rows[i-1][key])
  check(rows.length === 46 && rows.every((e,i) => Number.isSafeInteger(e[key]) &&
    Number.isFinite(time(e)) && (!i || (time(e)>time(rows[i-1]) && e[key]>=rows[i-1][key]))), '遥测序列不完整')
  return {reads:rows.length, updates:changes.length, seconds:(time(rows.at(-1))-time(rows[0]))/1000}
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [mode,file] = process.argv.slice(2)
  if (mode === '--telemetry') console.log(telemetry(lines(file).map(s => JSON.parse(s))))
  else if (mode === '--raf') {
    const {start,raf} = scroll(readLog(file))
    console.log({start,raf})
  } else console.log(verify(resolve(mode)))
}
