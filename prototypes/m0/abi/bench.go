package main

import (
	"fmt"
	"math/rand/v2"
	"time"
)

// 手工标注互不重叠的地址集合，不调用被测实现生成预期值。
func corpus(n int) ([]uint32, []byte) {
	sets := []struct {
		base, mask uint32
		want       byte
	}{
		{0x7f000000, 0xffffff, 1},
		{0x0a010203, 0, 5},
		{0xc0a80100, 255, 1},
		{0x0a010280, 127, 4},
		{0x0a018000, 32767, 3},
		{0x0a800000, 0x7fffff, 1},
		{0xac100000, 0xfffff, 1},
		{0xc0a88000, 32767, 1},
		{0xc0000200, 255, 1},
		{0xcb007100, 255, 2},
		{0xc6336400, 255, 2},
	}
	r := rand.New(rand.NewPCG(2, 6))
	ip, want := make([]uint32, n), make([]byte, n)
	for i := range ip {
		set := sets[r.IntN(len(sets))]
		ip[i] = set.base | (r.Uint32() & set.mask)
		want[i] = set.want
	}
	return ip, want
}

func verify(s scenario, out, want []byte) {
	for i, v := range out {
		expected := want[i]
		if s.empty {
			expected = 0
		}
		if v != expected {
			panic(fmt.Sprintf("%+v index=%d got=%d want=%d", s, i, v, expected))
		}
	}
}

func main() {
	const n = 1 << 20
	ip, want := corpus(n)
	out := make([]byte, n)
	list := modes()
	fmt.Println("sample,order,driver,kind,batch,iterations,elapsed_ns,ns_per_iteration")
	for sample := 0; sample <= len(list); sample++ {
		for order := range list {
			s := list[(order+sample)%len(list)]
			clear(out)
			start := time.Now()
			s.run(ip, out)
			elapsed := time.Since(start).Nanoseconds()
			verify(s, out, want)
			if sample == 0 {
				continue
			}
			driver, kind := "cgo", "lookup"
			if s.native {
				driver = "native"
			}
			if s.empty {
				kind = "empty"
			}
			fmt.Printf("%d,%d,%s,%s,%d,%d,%d,%.5f\n", sample, order+1, driver, kind, s.batch, n, elapsed, float64(elapsed)/n)
		}
	}
}
