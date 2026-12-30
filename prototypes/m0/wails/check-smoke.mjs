import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { summarize } from './probe.ts'

const events = readFileSync(process.argv[2], 'utf8').trim().split(/\r?\n/).map(line => JSON.parse(line))
const phases = events.filter(e => ['ready', 'start', 'idle'].includes(e.event))
assert.deepEqual(phases.map(e => e.event), ['ready', 'start', 'idle'])
const [, start, end] = phases
assert.equal(start.target, end.target)
assert.ok(end.intervals.every(ms => Number.isFinite(ms) && ms >= 0))
assert.deepEqual(end.summary, summarize(end.intervals, end.target))
const changes = events.filter(e => e.event === 'visibility')
console.log('原生桥接正常，可见性变化次数', changes.length)
console.log('回调间隔统计', end.summary ?? '无样本，刷新率未验证')
