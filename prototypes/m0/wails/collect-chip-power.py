from argparse import ArgumentParser
from datetime import datetime, timezone
from pathlib import Path
import json
import re
from subprocess import DEVNULL, Popen, TimeoutExpired, run
import time

parser = ArgumentParser(description='在前台 Mac 测试桌面采集 CPU/GPU 芯片域功耗')
parser.add_argument('probe', type=Path, help='已构建的 Wails 采样程序')
parser.add_argument('out', type=Path, help='本轮采集的新目录')
args = parser.parse_args()
binary = args.probe.resolve(strict=True)
out = args.out
if run(['/usr/bin/sudo', '-n', '-v']).returncode:
    raise SystemExit('需要在测试机管理员终端为本次采样执行 sudo -v')
for process in ('powermetrics', binary.name):
    if run(['pgrep', '-x', process], stdout=DEVNULL).returncode != 1:
        raise SystemExit(f'请先结束已有的 {process} 采样进程')
out.mkdir(mode=0o700, exist_ok=False)
when = lambda: datetime.now(timezone.utc).isoformat(timespec='milliseconds')


def events(path):
    # A write can be in progress while the probe is running.
    return [json.loads(line) for line in path.read_text().splitlines(keepends=True) if line.endswith('\n')]


def state_ready(path, state):
    rows = events(path)
    if state == 'scroll':
        return any(row['event'] == 'start' and row['visible'] for row in rows)
    views = [row for row in rows if row['event'] in ('ready', 'visibility')]
    return bool(views) and views[-1]['visible'] == (state == 'static')


def finish(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except TimeoutExpired:
            raise RuntimeError('无法确认采集进程已停止')


with (out / 'sensors.txt').open('w') as samples, (out / 'sensors.err').open('w') as errors, (out / 'intervals.ndjson').open('w') as windows:
    capture = Popen(['/usr/bin/sudo', '-n', '/usr/bin/powermetrics', '--samplers', 'cpu_power,gpu_power',
                     '-i', '1000', '-n', '285'], stdout=samples, stderr=errors)
    try:
        for attempt in range(20):
            if capture.poll() is not None:
                raise RuntimeError('采集进程提前退出')
            if 'Sampled system activity' in (out / 'sensors.txt').read_text():
                break
            time.sleep(1)
        else:
            raise RuntimeError('等待功耗采集启动超时')

        for state, argument in [('closed', None), ('static', '--power-static'), ('minimized', '--power-minimized'), ('scroll', '--run165')]:
            log_path = out / (state + '.ndjson')
            with log_path.open('w') as event_log:
                probe = Popen([str(binary), argument], stdout=event_log) if argument else None
                try:
                    if probe:
                        for _ in range(40):
                            if state_ready(log_path, state):
                                break
                            if probe.poll() is not None:
                                raise RuntimeError(f'{state} 探针提前退出')
                            time.sleep(.25)
                        else:
                            raise RuntimeError(f'{state} 未确认窗口状态')
                    time.sleep(10)
                    if capture.poll() is not None or (probe and probe.poll() is not None):
                        raise RuntimeError(f'{state} 采集开始前进程退出')
                    start = when()
                    time.sleep(45)
                    end = when()
                    windows.write(json.dumps(dict(state=state, start=start, end=end)) + '\n')
                    windows.flush()
                    if probe and probe.poll() is not None:
                        raise RuntimeError(f'{state} 采集中进程退出')
                    if probe and probe.wait(timeout=18) != 0:
                        raise RuntimeError(f'{state} 探针退出失败')
                    if probe:
                        for event in events(log_path):
                            stamp = datetime.fromisoformat(event['at'].replace('Z', '+00:00'))
                            if (datetime.fromisoformat(start) <= stamp <= datetime.fromisoformat(end)
                                    and event['event'] in ('visibility', 'resize', 'quit', 'idle')):
                                raise RuntimeError(f'{state} 采集窗口内状态变化')
                finally:
                    if probe:
                        finish(probe)
        if capture.wait(timeout=55) != 0:
            raise RuntimeError('功耗采集失败')
    finally:
        finish(capture)
raw = (out / 'sensors.txt').read_text()
if len(re.findall(r'^Combined Power .*?: \d+ mW$', raw, re.MULTILINE)) < 285:
    raise RuntimeError('传感器记录数量不足')
print(out)
