import json
import subprocess
import sys
import uuid
from pathlib import Path

from common import ip, policy_args, pushed_options


def xray(server):
    identity = Path('/run/id')
    if server:
        identity.write_text(str(uuid.uuid4()))
    user = {'id': identity.read_text()}
    tls = {'alpn': ['h2'], 'serverName': 'edge.test'}
    stream = dict(network='xhttp', security='tls', tlsSettings=tls,
                  xhttpSettings=dict(path='/lab', mode='packet-up'))
    if server:
        tls['certificates'] = [dict(certificateFile='/run/server.crt', keyFile='/run/server.key')]
        inbound = dict(listen=ip(3), port=8443, protocol='vless', streamSettings=stream,
                       settings=dict(clients=[user], decryption='none'))
        outbound = dict(protocol='freedom')
    else:
        user['encryption'] = 'none'
        node = dict(address=ip(3), port=8443, users=[user])
        tls.update(disableSystemRoot=True, certificates=[
            dict(certificateFile='/run/ca.crt', usage='verify')])
        inbound = dict(listen='127.0.0.1', port=1080, protocol='socks', settings=dict(udp=True))
        outbound = dict(protocol='vless', settings=dict(vnext=[node]), streamSettings=stream)
    return dict(log=dict(loglevel='info'), inbounds=[inbound], outbounds=[outbound])


def sing():
    options = pushed_options()
    command = policy_args(options)
    output = subprocess.check_output(command, text=True)
    print(output)
    home = options[2]
    assert home in [ip(66), ip(82)]
    dns = dict(disable_cache=True, final='world', servers=[
        dict(type='udp', tag='home', server=home, detour='vpn'),
        dict(type='udp', tag='cn', server=ip(98), detour='direct'),
        dict(type='udp', tag='world', server=ip(106), detour='proxy')],
        rules=[dict(domain_suffix=['home.test'], action='route', server='home'),
               dict(domain_suffix=['cn.test'], action='route', server='cn')])
    if command[-1] == 'down':
        dns['rules'][0] = dict(domain_suffix=['home.test'], action='predefined', rcode='SERVFAIL')
    rules = [dict(port=53, action='hijack-dns')]
    for line in output.splitlines():
        cidr, action = line.split()
        if action == 'reject':
            rules.append(dict(ip_cidr=[cidr], action='reject'))
        else:
            rules.append(dict(ip_cidr=[cidr], outbound=action, action='route'))
    rules.append(dict(action='reject'))
    return dict(dns=dns, inbounds=[dict(type='tun', interface_name='mix0', stack=sys.argv[2],
                              address=['10.78.0.1/30'], mtu=1400, auto_route=False)],
                outbounds=[dict(type='direct', tag='direct', bind_interface='eth0'),
                           dict(type='direct', tag='vpn', bind_interface='vpn0'),
                           dict(type='socks', tag='proxy', server='127.0.0.1', server_port=1080)],
                route=dict(rules=rules, default_domain_resolver='cn'))


name = sys.argv[1]
config = sing() if name == 'sing-box' else xray(sys.argv[2] == 'server')
path = '/run/' + name + '.json'
Path(path).write_text(json.dumps(config))
with open('/run/' + name + '.log', 'a') as log:
    process = subprocess.Popen([name, 'run', '-c', path], stdout=log, stderr=log,
                               stdin=subprocess.DEVNULL)
Path('/run/' + name + '.pid').write_text(str(process.pid))
