#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
struct shop { int stock, safe; pthread_mutex_t m; };
static void take(struct shop *s) { s->stock = s->stock - 1; }
void *gap_setup(void) { struct shop *s = calloc(1, sizeof *s); s->stock = 10; s->safe = SAFE; pthread_mutex_init(&s->m, 0); return s; }
void gap_a(void *w) { struct shop *s = w; if (s->safe) pthread_mutex_lock(&s->m); take(s); if (s->safe) pthread_mutex_unlock(&s->m); }
void gap_observe(void *w, char *out, size_t n) { snprintf(out, n, "stock %d", ((struct shop *)w)->stock); }
