package shop

import "sync"

type Shop struct {
	mu    sync.Mutex
	safe  bool
	stock int
	sold  int
}

func (s *Shop) Sell() {
	if s.safe {
		s.mu.Lock()
		defer s.mu.Unlock()
	}
	if s.stock > 0 {
		s.stock--
		s.sold++
	}
}
