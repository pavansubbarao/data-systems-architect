#define _GNU_SOURCE
/* C, C++ and Rust: a gap before every read or write of memory in code built with clang's
   coverage hooks (-fsanitize-coverage=func,trace-loads,trace-stores). Used by mem_test.py. */
#include <execinfo.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

extern void *gap_setup(void);
extern void gap_a(void *);
extern void gap_b(void *) __attribute__((weak));
extern void gap_observe(void *, char *, size_t);

static __thread int is_a;
static long n, at = -1;
static int hit, late, go_b, done_b;
static void *where[24], *world;
static int deep;
static double block = 1;

static void nap(void) { struct timespec t = {0, 200000}; nanosleep(&t, 0); }
static void gap(void *pc) {
  if (!is_a || n++ != at) return;
  is_a = 0; hit = 1; where[0] = pc; deep = backtrace(where + 1, 23) + 1;
  __atomic_store_n(&go_b, 1, __ATOMIC_SEQ_CST);
  struct timespec s, t; clock_gettime(CLOCK_MONOTONIC, &s);
  while (!__atomic_load_n(&done_b, __ATOMIC_SEQ_CST)) {
    clock_gettime(CLOCK_MONOTONIC, &t);
    if ((t.tv_sec - s.tv_sec) + (t.tv_nsec - s.tv_nsec) / 1e9 > block) { late = 1; break; }
    nap();
  }
}
#define HOOK(k, s) void __sanitizer_cov_##k##s(void *p) { (void)p; gap((char *)__builtin_return_address(0) - 1); }
HOOK(load, 1) HOOK(load, 2) HOOK(load, 4) HOOK(load, 8) HOOK(load, 16)
HOOK(store, 1) HOOK(store, 2) HOOK(store, 4) HOOK(store, 8) HOOK(store, 16)

static void run_b(void) { if (gap_b) gap_b(world); else gap_a(world); }
static void *thread_a(void *x) { is_a = x != 0; gap_a(world); is_a = 0; return 0; }
static void *thread_b(void *x) { (void)x; run_b(); __atomic_store_n(&done_b, 1, __ATOMIC_SEQ_CST); return 0; }

int main(void) {
  const char *mode = getenv("GAP_MODE"); char out[4096] = ""; pthread_t a, b; int b_on = 0;
  if (getenv("GAP_AT")) at = atol(getenv("GAP_AT"));
  if (getenv("GAP_BLOCK")) block = atof(getenv("GAP_BLOCK"));
  { void *warm[2]; backtrace(warm, 2); }
  world = gap_setup();
  if (!strcmp(mode, "pause")) {
    pthread_create(&a, 0, thread_a, &a);
    while (pthread_tryjoin_np(a, 0)) { if (!b_on && __atomic_load_n(&go_b, __ATOMIC_SEQ_CST)) { b_on = 1; pthread_create(&b, 0, thread_b, 0); } nap(); }
    if (b_on) pthread_join(b, 0);
  } else if (mode[0] == 'A') { pthread_create(&a, 0, thread_a, 0); pthread_join(a, 0); pthread_create(&b, 0, thread_b, 0); pthread_join(b, 0); }
  else { pthread_create(&b, 0, thread_b, 0); pthread_join(b, 0); pthread_create(&a, 0, thread_a, 0); pthread_join(a, 0); }
  gap_observe(world, out, sizeof out);
  printf("\nGAP {\"hit\":%s,\"late\":%s,\"where\":\"%s", hit ? "true" : "false", late ? "true" : "false", "");
  for (int i = 0; hit && i < deep; i++) printf("%p ", where[i]);
  printf("\",\"outcome\":\"");
  for (char *c = out; *c; c++) { if (*c == '"' || *c == '\\') putchar('\\'); if (*c == '\n') fputs("\\n", stdout); else if ((unsigned char)*c >= 32) putchar(*c); }
  printf("\"}\n"); fflush(stdout); _Exit(0);
}
