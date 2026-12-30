// 只读诊断。仅保留白名单数字字段，不导出设备标识。
import { execFileSync } from 'node:child_process'
import { setTimeout as sleep } from 'node:timers/promises'

const keys = ['SystemPowerIn', 'SystemPowerInAccumulatorCount', 'AccumulatedSystemPowerIn',
  'PowerTelemetryErrorCount', 'WallEnergyEstimate']
const start = performance.now()
for (let i = 0; i <= 45; i++) {
  await sleep(Math.max(0, start + i * 1000 - performance.now()))
  const output = execFileSync('ioreg', ['-rc', 'AppleSmartBattery'], {encoding:'utf8'})
  const line = output.split('\n').find(s => s.includes('"PowerTelemetryData" ='))
  if (!line) throw Error('未找到 PowerTelemetryData')
  const row = {at: new Date().toISOString()}
  for (const key of keys) {
    const match = line.match(new RegExp('"' + key + '"=(\\d+)(?=[,}])'))
    if (!match || !Number.isSafeInteger(Number(match[1]))) throw Error('无有效字段 ' + key)
    row[key] = Number(match[1])
  }
  console.log(JSON.stringify(row))
}
