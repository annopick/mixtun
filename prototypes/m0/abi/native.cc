#include "lookup.h"
#include <algorithm>

// 独立编译单元，保留每批一次真实的 C ABI 调用。
extern "C" int native_loop(const uint32_t *ip, uint8_t *out, size_t n, size_t batch) {
    for (size_t i = 0; i < n; i += batch) {
        if (m0_lookup(ip + i, out + i, std::min(batch, n - i))) return -1;
    }
    return 0;
}

extern "C" int native_empty(size_t n) {
    for (size_t i = 0; i < n; ++i)
        if (m0_lookup(nullptr, nullptr, 0)) return -1;
    return 0;
}
