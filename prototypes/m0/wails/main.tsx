import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { firstRow, height, pool, rows, sample, summarize } from './probe'

declare global {
  interface Window {
    go: { main: { Probe: {
      Smoke(): Promise<boolean>
      SampleHz(): Promise<number>
      Record(line: string): Promise<void>
    } } }
  }
}

const bridge = window.go.main.Probe
function record(event: string, data = {}) {
  return bridge.Record(JSON.stringify({
    event, at: new Date().toISOString(), visible: !document.hidden,
    dpr: devicePixelRatio, width: innerWidth, height: innerHeight, ...data
  }))
}

function App({sampleHz}: {sampleHz: number}) {
  const [target, setTarget] = useState(sampleHz || 60)
  const [running, setRunning] = useState(false)
  const [result, setResult] = useState('')
  const [first, setFirst] = useState(0)
  const list = useRef<HTMLDivElement>(null)
  const active = useRef<ReturnType<typeof sample> | null>(null)
  const marker = useRef<HTMLSpanElement>(null)
  const timer = useRef<number>(0)

  function finish(complete = false) {
    if (!active.current) return
    clearTimeout(timer.current)
    const intervals = active.current.stop()
    active.current = null
    const summary = summarize(intervals, target)
    record('idle', {target, summary, intervals, complete, frames: Number(marker.current!.textContent)})
    setResult(summary ? JSON.stringify(summary, null, 2) : '无有效帧间隔')
    setRunning(false)
  }

  function start(seconds: number) {
    if (active.current) return
    setRunning(true)
    setResult('')
    record('start', {target, seconds})
    let sequence = 0
    marker.current!.textContent = '00000'
    let origin: number | undefined
    active.current = sample(window, ms => {
      marker.current!.textContent = String(++sequence).padStart(5, '0')
      origin ??= ms
      list.current!.scrollTop = ((ms - origin) * 1.2) % ((rows - 10) * height)
    })
    active.current.visible(!document.hidden)
    timer.current = window.setTimeout(() => finish(true), seconds * 1000)
  }

  useEffect(() => {
    function visibility() {
      active.current?.visible(!document.hidden)
      record('visibility', {running: !!active.current})
    }
    function resize() { record('resize') }
    document.addEventListener('visibilitychange', visibility)
    window.addEventListener('resize', resize)
    void record('ready', {ua: navigator.userAgent}).then(async () => {
      if (sampleHz) start(60)
      else if (await bridge.Smoke()) start(19)
    })
    return () => {
      document.removeEventListener('visibilitychange', visibility)
      window.removeEventListener('resize', resize)
      active.current?.stop()
      clearTimeout(timer.current)
    }
  }, [])

  return <>
    <p>预算 <select disabled={running} value={target} onChange={e => setTarget(+e.target.value)}>
      {[60, 120, 144, 165].map(hz => <option key={hz} value={hz}>{hz} Hz</option>)}
    </select> <button onClick={() => running ? finish() : start(60)}>
      {running ? '停止采样' : '自动滚动 60 秒'}
    </button>　{running ? '采样中' : '空闲'} · 万条模拟连接　<span ref={marker} style={{font: 'bold 24px monospace', color: 'white', background: 'black'}} /></p>
    <div ref={list} style={{height: height * 10, overflowY: 'scroll', border: '1px solid'}}
      onScroll={e => setFirst(firstRow(e.currentTarget.scrollTop))}>
      <div style={{height: rows * height}}>
        <div style={{transform: 'translateY(' + first * height + 'px)'}}>
          {Array.from({length: pool}, (_, i) =>
            <div key={i} style={{lineHeight: height + 'px', whiteSpace: 'nowrap'}}>
              连接 {first + i + 1}　模拟流量 {(first + i) % 100} KiB
            </div>)}
        </div>
      </div>
    </div>
    <pre>{result}</pre>
  </>
}

void bridge.SampleHz().then(sampleHz => createRoot(document.getElementById('root')!).render(<App sampleHz={sampleHz} />))
