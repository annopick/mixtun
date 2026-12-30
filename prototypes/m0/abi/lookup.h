#ifndef M0_LOOKUP_H
#define M0_LOOKUP_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

enum { DIRECT = 1, PROXY, VPN_A, VPN_B, REJECT };
// 主机序 IPv4 数值。输入和输出各有 n 项，互不重叠，仅在调用期间借用。
int m0_lookup(const uint32_t *ip, uint8_t *out, size_t n);

#ifdef __cplusplus
}
#endif
#endif
