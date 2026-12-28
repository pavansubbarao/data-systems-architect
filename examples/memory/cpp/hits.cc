#include <atomic>
#include <cstdio>
struct Hits { std::atomic<int> n{0}; };
extern "C" void *gap_setup() { return new Hits; }
extern "C" void gap_a(void *w) { auto *h = static_cast<Hits *>(w);
#if SAFE
  h->n++;
#else
  h->n = h->n + 1;   // atomic read, atomic write, but not one step
#endif
}
extern "C" void gap_observe(void *w, char *out, size_t n) { snprintf(out, n, "hits %d", static_cast<Hits *>(w)->n.load()); }
