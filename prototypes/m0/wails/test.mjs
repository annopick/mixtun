import test from 'node:test'
import assert from 'node:assert/strict'
import { summarize } from './probe.ts'

test('严格按周期计入预算，保留长帧和无样本状态', () => {
  assert.deepEqual(summarize([5, 5, 10, 20], 100), {
    n: 4, hz: 100, p50: 5, p95: 20, p99: 20, max: 20, within: 0.75
  })
  assert.equal(summarize([], 120), null)
})

import { sample } from './probe.ts'
test('隐藏取消绘制，恢复后重新计时，停止后空闲', () => {
  const pending = new Map()
  let id = 0
  const draws = []
  const clock = {
    requestAnimationFrame(fn) { pending.set(++id, fn); return id },
    cancelAnimationFrame(key) { pending.delete(key) }
  }
  function tick(ms) {
    for (const [key, fn] of [...pending]) {
      pending.delete(key)
      fn(ms)
    }
  }
  const run = sample(clock, ms => draws.push(ms))
  run.visible(false)
  tick(0)
  run.visible(true)
  tick(1)
  tick(9)
  run.visible(false)
  assert.equal(pending.size, 0)
  tick(50)
  run.visible(true)
  tick(100)
  tick(112)
  assert.deepEqual(run.stop(), [8, 12])
  run.visible(true)
  tick(120)
  assert.deepEqual(draws, [1, 9, 100, 112])
  assert.equal(pending.size, 0)
})

import { firstRow } from './probe.ts'
test('万行滚动在末端保留完整窗口', () => {
  assert.equal(firstRow(240), 10)
  assert.equal(firstRow(240000), 9988)
})

import {readFileSync} from 'node:fs'
import {series, scroll, telemetry} from './verify.mjs'

test('复核实机遥测，禁止把重复读数当逐秒功率', () => {
  const rows = readFileSync('evidence/20261230.ndjson','utf8').trim().split('\n').map(s => JSON.parse(s))
  assert.deepEqual(telemetry(rows), {reads:46, updates:1, seconds:44.998})
  assert.throws(() => scroll(rows))
})

test('校验器单元测试，仅验证时间和积分算法', () => {
  assert.equal(series([[0,1],[1,3],[3,3]],0,3,2).mean, 8/3)
  assert.throws(() => series([[0,1],[3,3]],0,3,2))
  assert.throws(() => series([[0,1],[1,1]],0,1,1,2))
  assert.deepEqual(series([[0,1],[200000,3]],0,200000,100000,3).intervals, [200])
})

test('可见窗口实测回调可重算，截断和漏帧日志拒收', () => {
  const events = readFileSync('evidence/165/1.ndjson','utf8').trim().split('\n').map(s => JSON.parse(s))
  assert.equal(scroll(events).raf.n, 9876)
  assert.throws(() => scroll(events.slice(0,2)))
  events.find(e => e.event === 'idle').intervals.pop()
  assert.throws(() => scroll(events))
})
