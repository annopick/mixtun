#include "probe.h"
#include <stdio.h>

int main(void)
{
    uint32_t version = mixtun_m0_abi_version();
    printf("ABI v%u\n", (unsigned)version);
    return version == 1 ? 0 : 1;
}
