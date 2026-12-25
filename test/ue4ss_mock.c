#include <stdlib.h>
int reallocs;
void *realloc_mock(void *p, unsigned long long n, unsigned a) { (void)a; reallocs++; return realloc(p, n); }
