from pathlib import Path


def ip(last):
    return f'172.30.77.{last}'


def pushed_options():
    return Path('/lab/push').read_text().split()


def policy_args(options):
    network, mask, _, _ = options
    state = 'up' if Path('/sys/class/net/vpn0').exists() else 'down'
    return ['./policy', network, mask, state]


payload = bytes(range(256)) * 4096
