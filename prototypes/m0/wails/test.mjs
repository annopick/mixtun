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
