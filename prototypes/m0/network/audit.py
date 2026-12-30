from collections import Counter
import sys

from common import ip


# 只看当前阶段的目标侧日志，不读配置、推送文件或客户端决策。
phase = sys.argv[1]
assert phase in {'first', 'second', 'vpn-down', 'proxy-down'}, phase
actual = Counter(line.strip() for line in sys.stdin if line.startswith(('ACCEPT ', 'HTTP ', 'DNS ')))
expected = Counter({f'DNS 98 {ip(2)} cdn.cn.test': 2})


def download(destination, source):
    expected[f'ACCEPT {ip(destination)} {ip(source)}'] += 1
    expected[f'HTTP {ip(destination)} {ip(source)} 1048576'] += 1


download(97, 2)
if phase != 'proxy-down':
    download(105, 3)
    expected[f'DNS 106 {ip(3)} www.world.test'] = 2
if phase == 'first':
    download(65, 130)
    download(81, 2)
    expected[f'DNS 66 {ip(130)} nas.home.test'] = 2
elif phase != 'vpn-down':
    download(81, 130)
    download(65, 2)
    expected[f'DNS 82 {ip(130)} nas.home.test'] = 2

assert actual == expected, (phase, actual-expected, expected-actual)
for line, count in sorted(actual.items()):
    print(count, line)
