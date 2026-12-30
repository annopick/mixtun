package main

import (
	"slices"
	"testing"
)

func TestExitDecisions(t *testing.T) {
	ip := []uint32{0x0a0101ff, 0x0a010200, 0x0a010203, 0x0a0102ff, 0x0a010300, 0xac0fffff, 0xac100000, 0xac1fffff, 0xac200000, 0xc00002ff, 0xc0000300}
	want := []byte{3, 4, 5, 4, 3, 2, 1, 1, 2, 1, 2}
	for _, mode := range modes() {
		if mode.empty {
			continue
		}
		out := make([]byte, len(ip))
		mode.run(ip, out)
		if !slices.Equal(out, want) {
			t.Errorf("%+v got %v want %v", mode, out, want)
		}
	}
}

func TestEmptyCallsPreserveOutput(t *testing.T) {
	for _, native := range []bool{true, false} {
		out := []byte{99, 99}
		scenario{native, true, 1}.run([]uint32{1, 2}, out)
		if !slices.Equal(out, []byte{99, 99}) {
			t.Errorf("native=%v: %v", native, out)
		}
	}
}

func TestCorpus(t *testing.T) {
	ip, want := corpus(8193)
	for _, s := range modes() {
		out := make([]byte, len(ip))
		s.run(ip, out)
		verify(s, out, want)
	}
}
