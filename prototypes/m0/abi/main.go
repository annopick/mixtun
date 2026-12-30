package main

/*
#cgo CXXFLAGS: -std=c++20 -O3
#include "lookup.h"
int native_loop(const uint32_t *, uint8_t *, size_t, size_t);
int native_empty(size_t);
*/
import "C"

import "unsafe"

type scenario struct {
	native, empty bool
	batch         int
}

func modes() []scenario {
	list := []scenario{{true, true, 1}, {false, true, 1}}
	for _, batch := range []int{1, 8, 32, 128, 512} {
		for _, native := range []bool{true, false} {
			list = append(list, scenario{native, false, batch})
		}
	}
	return list
}

func (s scenario) run(ip []uint32, out []byte) {
	if s.empty {
		if s.native {
			if C.native_empty(C.size_t(len(ip))) != 0 {
				panic("native empty")
			}
		} else {
			for range ip {
				if C.m0_lookup(nil, nil, 0) != 0 {
					panic("cgo empty")
				}
			}
		}
		return
	}
	if s.native {
		if C.native_loop((*C.uint32_t)(unsafe.Pointer(&ip[0])), (*C.uint8_t)(&out[0]), C.size_t(len(ip)), C.size_t(s.batch)) != 0 {
			panic("native")
		}
		return
	}
	for i := 0; i < len(ip); i += s.batch {
		if C.m0_lookup((*C.uint32_t)(unsafe.Pointer(&ip[i])), (*C.uint8_t)(&out[i]), C.size_t(min(s.batch, len(ip)-i))) != 0 {
			panic("cgo")
		}
	}
}
