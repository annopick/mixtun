#include "lookup.h"

namespace {
struct Rule {
    uint32_t network;
    unsigned prefix;
    uint8_t action;
};

// 已按裁决顺序排列的合成规则。相同前缀的推送路由按出口优先级排列。
constexpr Rule rules[] = {
    {0x7f000000, 8, DIRECT},
    {0x0a010203, 32, REJECT},
    {0xc0a80100, 24, DIRECT},
    {0x0a010200, 24, VPN_B},
    {0x0a010000, 16, VPN_A},
    {0x0a010000, 16, VPN_B},
    {0x0a000000, 8, DIRECT},
    {0xac100000, 12, DIRECT},
    {0xc0a80000, 16, DIRECT},
    {0xc0000200, 24, DIRECT},
};

uint8_t decide(uint32_t ip) {
    for (auto rule : rules)
        if ((ip >> (32 - rule.prefix)) == (rule.network >> (32 - rule.prefix)))
            return rule.action;
    return PROXY;
}
}

int m0_lookup(const uint32_t *ip, uint8_t *out, size_t n) {
    if (n && (!ip || !out)) return -1;
    for (size_t i = 0; i < n; ++i)
        out[i] = decide(ip[i]);
    return 0;
}
