#include "../lookup.h"
#include <assert.h>

int main(void) {
    uint32_t ip[] = {0x0a010203, 0x0a010204, 0x0a010305, 0x0a020101,
                     0xc0a80101, 0xc0000201, 0xcb007101};
    uint8_t expected[] = {5, 4, 3, 1, 1, 1, 2};
    uint8_t out[sizeof expected + 1] = {0};
    assert(m0_lookup(ip, out, sizeof expected) == 0);
    for (size_t i = 0; i < sizeof expected; ++i)
        assert(out[i] == expected[i]);
    assert(out[sizeof expected] == 0);
    assert(m0_lookup(NULL, NULL, 0) == 0);
    assert(m0_lookup(NULL, out, 1) == -1);
    assert(out[0] == 5);
    assert(m0_lookup(ip, NULL, 1) == -1);
}
