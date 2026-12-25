/* Loads the DLL at whatever address Windows picks, plugs a mock engine into its globals, and simulates a
 * garbage collection that (like the engine) only honours real references.  test.exe <dll> */
#include <windows.h>
#include <stdio.h>
#include <string.h>
typedef unsigned long long u64;
typedef struct { void **data; int num, max; } Array;
static char *B; static int bad;
#define G(rva) (*(void **)(B + (rva)))
#define CHECK(c) do { int ok_ = !!(c); printf("  %s %s\n", ok_ ? "ok  " : "FAIL", #c); bad += !ok_; } while (0)

static Array refs; static int has_prop = 1, rooted, cleared, called;
static unsigned short parms = 0x18;
static char gi[64], obj[256], fnobj[64], pc[64], comp[256]; static void *slot; static double waterline = 500, zpos = 420;
static const wchar_t *lastfn;
static void set_root(void *o) { (void)o; rooted++; }
static void clr_root(void *o) { (void)o; cleared++; }
static void *get_value(void *o, const wchar_t *n) {
    if (o == gi) return has_prop && !wcscmp(n, L"ReferencedObjects") ? (void *)&refs : 0;
    slot = obj; return &slot;
}
static void *get_fn(void *o, const wchar_t *n) { (void)o; lastfn = n; 
    static struct { const wchar_t *n; char pad[56]; } f[16]; 
    for (int i = 0; i < 16; i++) { if (!f[i].n) f[i].n = _wcsdup(n); if (!wcscmp(f[i].n, n)) return &f[i]; } return fnobj; }
static unsigned short *get_parms(void *fn) {
    static unsigned short r; const wchar_t *n = *(const wchar_t **)fn;
    r = !wcscmp(n, L"GetWaterLine") ? parms : !wcscmp(n, L"IsInWater") ? 1 : !wcscmp(n, L"K2_GetComponentToWorld") ? 0x60 : 1;
    return &r;
}
static void process(void *o, void *fn, void *p) { (void)o;
    const wchar_t *n = *(const wchar_t **)fn;
    if (!wcscmp(n, L"GetWaterLine")) { called++; ((double *)p)[2] = waterline; }
    else if (!wcscmp(n, L"K2_GetComponentToWorld")) ((double *)p)[6] = zpos;
    else *(char *)p = 1;
}
static int alive(void *o) { for (int i = 0; i < refs.num; i++) if (refs.data[i] == o) return 1; return 0; }

static int boxes, hands_state, blink_state;
static BOOL CALLBACK child(HWND w, LPARAM show) {
    wchar_t t[200] = L"", cls[32]; GetWindowTextW(w, t, 200); GetClassNameW(w, cls, 32);
    int id = GetDlgCtrlID(w); RECT r; GetWindowRect(w, &r);
    if (show) printf("    id %d %ls '%ls' x%ld y%ld w%ld h%ld\n", id, cls, t, r.left, r.top, r.right - r.left, r.bottom - r.top);
    if (id >= 0x68 && id <= 0x6b) boxes++;
    if (id == 0x69) hands_state = SendMessageW(w, BM_GETCHECK, 0, 0) + (wcsncmp(t, L"Keep hands", 10) ? 100 : 0);
    if (id == 0x6b) blink_state = SendMessageW(w, BM_GETCHECK, 0, 0) + (wcscmp(t, L"Blink") ? 100 : 0);
    return TRUE;
}
static char *slurp(void) { static char b[8192]; memset(b, 0, sizeof b); FILE *f = fopen("settings.json", "rb");
    if (f) { fread(b, 1, sizeof b - 1, f); fclose(f); } return b; }

/* Runs the DLL's own background loader on Avatars/test.vrm and looks at what it hands to the game thread. */
static void loader_test(void) {
    puts(" loading an avatar");
    FILE *f = fopen("settings.json", "wb"); fputs("{\"avatar\":\"test.vrm\"}", f); fclose(f);
    ((void (*)(void))(B + 0x46bd0))();
    ((void (*)(void))(B + 0x40be0))();
    int items = 0, one = 1, filled = 1;
    for (int i = 0; i < 200 && items < 2; i++) { Sleep(100); items = (int)((*(char **)(B + 0xd9278) - *(char **)(B + 0xd9258)) / 0x80); }
    Sleep(300);
    char *job = *(char **)(B + 0xd9210); CHECK(job);
    printf("  message '%s', %d materials baked\n", *(char **)(B + 0xd9220), items);
    CHECK(items == 2); if (items != 2) return;
    for (int i = 0; i < items; i++) {
        char *e = *(char **)(B + 0xd9258) + i * 0x80;
        char **tex = *(char ***)(e + 0x38), **end = *(char ***)(e + 0x40); int n = (int)(end - tex) / 3;
        unsigned hash = 2166136261u; for (char *q = tex[0]; q < tex[1]; q++) hash = (hash ^ (unsigned char)*q) * 16777619u;
        printf("  material %d: fabric '%s', %d texture(s), first %d bytes %08x, normal map %d bytes\n", *(int *)(e + 0x10),
               *(char **)(e + 0x18), n, (int)(tex[1] - tex[0]), hash, (int)(*(char **)(e + 0x58) - *(char **)(e + 0x50)));
        one &= n == 1; filled &= tex[1] - tex[0] > 1000;
    }
    CHECK(one); CHECK(filled);
}

/* The per-frame material update: the texture is set once, wetness only changes the look. */
static int tex_sets, scalar_sets, vector_sets; static void *last_tex;
static void *find_object(void) { return comp; }
static unsigned short *parms_mat(void *fn) { static unsigned short r; const wchar_t *n = *(const wchar_t **)fn;
    r = wcsstr(n, L"Texture") ? 0x10 : wcsstr(n, L"Vector") || wcsstr(n, L"Conv_") ? 0x18 : 0xc; return &r; }
static void process_mat(void *o, void *fn, void *p) { (void)o; const wchar_t *n = *(const wchar_t **)fn;
    if (wcsstr(n, L"Conv_")) ((u64 *)p)[2] = 1; else if (wcsstr(n, L"Texture")) { tex_sets++; last_tex = ((void **)p)[1]; } else if (wcsstr(n, L"Vector")) vector_sets++; else scalar_sets++; }
static void material_test(void) {
    puts(" per-frame material update");
    static double state[8], wet; static void *tex[12]; static int parts[14]; static float mat[18] = {[10] = 1, 1, 1, 1};
    static char mid[256]; char *cotton = ((char **(*)(void))(B + 0x23bc0))()[0] + 7 * 0x90; void *preset = cotton;
    *(void **)&state[0] = mid; *(char *)&state[1] = 1; for (int i = 2; i < 7; i++) state[i] = -9; *(int *)&state[7] = -1;
    tex[0] = obj; *(int *)&tex[7] = 1;
    G(0xd9980) = state; G(0xd9988) = state + 8; G(0xd94b0) = tex; G(0xd96b0) = &preset; G(0xd9630) = parts; G(0xd95d0) = mat; G(0xd9830) = &wet;
    G(0xd9148) = parms_mat; G(0xd9170) = process_mat; G(0xd9168) = find_object;
    void (*apply)(void) = (void *)(B + 0x4c7e0);
    apply(); apply(); CHECK(tex_sets == 1 && last_tex == obj);
    int v = vector_sets; double dry = state[2], rough = state[3];
    for (wet = 0; wet < 1; wet += .1) apply();
    wet = 1; apply();
    printf("  texture set %d time(s); tint %.2f -> %.2f, roughness %.2f -> %.2f\n", tex_sets, dry, state[2], rough, state[3]);
    CHECK(tex_sets == 1); CHECK(vector_sets > v && scalar_sets > 0); CHECK(state[2] == .6 && state[3] == .25);
    G(0xd9988) = state; /* leave nothing for the loader test */
}

static void feature_tests(void) {
    puts(" all fabrics respond to water alike");
    char **vec = ((char **(*)(void))(B + 0x23bc0))(); char *first = 0; int n = 0, same = 1;
    void (*look)(double *, void *, double) = (void *)(B + 0x23d60);
    for (char *e = vec[0]; e < vec[1]; e += 0x90) {
        double wet[4], ref[4];
        if (strcmp(*(char **)(e + 0x10), "Fabric")) continue;
        n++; look(wet, e, 1);
        if (!first) first = e;
        look(ref, first, 1); same &= !memcmp(ref, wet, sizeof ref);
        same &= !memcmp(e + 0x68, first + 0x68, 0x28);
    }
    printf("  %d fabrics\n", n);
    CHECK(n == 14); CHECK(same);

    puts(" settings: an old file loads, options survive a save, unknown keys are dropped");
    FILE *f = fopen("settings.json", "wb");
    fputs("{\"enabled\":true,\"match_hands\":false,\"unknown\":true,\"blink\":true,\"height_scale\":1.05}", f); fclose(f);
    void (*load)(void) = (void *)(B + 0x46bd0), (*save)(void) = (void *)(B + 0x453c0);
    load(); unsigned char *o = (void *)(B + 0xd9190);
    printf("  enabled=%d hands=%d blink=%d\n", o[0], o[1], o[3]);
    CHECK(o[0] == 1 && o[1] == 0 && o[3] == 1);
    save(); char *j = slurp(); printf("%s\n", j);
    CHECK(strstr(j, "\"blink\": true") && strstr(j, "\"match_hands\": false")); CHECK(!strstr(j, "unknown"));
    { int keys = 0; for (char *q = j; (q = strstr(q, "\n  \"")); q++) keys++; printf("  %d keys\n", keys); CHECK(keys == 10); }
    o[3] = 0; save(); CHECK(strstr(slurp(), "\"blink\": false")); o[3] = 1;

    puts(" menu window");
    WNDCLASSW wc = {0}; wc.lpfnWndProc = (WNDPROC)(B + 0x5a380); wc.lpszClassName = L"vrtest"; wc.hInstance = (HINSTANCE)B;
    wc.hbrBackground = (HBRUSH)16; RegisterClassW(&wc);
    HWND w = CreateWindowW(L"vrtest", L"x", 0xca0000, 0, 0, 780, 660, 0, 0, (HINSTANCE)B, 0);
    CHECK(w); if (!w) return;
    if (getenv("SHOT")) { ShowWindow(w, SW_SHOW); for (int i = 0; i < 40; i++) { MSG m; while (PeekMessageW(&m, 0, 0, 0, 1)) DispatchMessageW(&m); Sleep(100); } }
    EnumChildWindows(w, child, 1);
    printf("  boxes=%d hands=%d blink=%d\n", boxes, hands_state, blink_state);
    CHECK(boxes == 3); CHECK(hands_state == 0 && blink_state == 1);
    HWND h = GetDlgItem(w, 0x69); SendMessageW(h, BM_SETCHECK, 1, 0); SendMessageW(w, WM_COMMAND, 0x69, (LPARAM)h);
    h = GetDlgItem(w, 0x6b); SendMessageW(h, BM_SETCHECK, 0, 0); SendMessageW(w, WM_COMMAND, 0x6b, (LPARAM)h);
    printf("  after clicks: enabled=%d hands=%d blink=%d\n", o[0], o[1], o[3]);
    CHECK(o[0] == 1 && o[1] == 1 && o[3] == 0);
}

int main(int c, char **v) { (void)c;
    setvbuf(stdout, 0, _IONBF, 0);
    if (!LoadLibraryA("UE4SS.dll")) return printf("no mock\n"), 2;
    void *hog = VirtualAlloc((void *)0x2fd5c0000, 0x1000, MEM_RESERVE, PAGE_NOACCESS); /* force relocation */
    B = (char *)LoadLibraryA(v[1]);
    if (!B) return printf("load failed %lu\n", GetLastError()), 2;
    printf("%s\n  loaded, relocated=%d hog=%d\n", v[1], (u64)B != 0x2fd5c0000, !!hog);
    CHECK(GetProcAddress((HMODULE)B, "vroid_tick"));
    puts(" loads, ticks and unwind table finds old and new code");
    void (*tick)(void *) = (void *)GetProcAddress((HMODULE)B, "vroid_tick");
    for (int i = 0; i < 5; i++) tick(0);
    DWORD64 ib = 0; PRUNTIME_FUNCTION rf = RtlLookupFunctionEntry((u64)B + 0x54b80, &ib, 0);
    CHECK(rf && rf->BeginAddress == 0x54b80);
    if (*(unsigned char *)(B + 0x39660) == 0xe9) {
        unsigned t = 0x39665 + *(int *)(B + 0x39661);
        rf = RtlLookupFunctionEntry((u64)B + t + 8, &ib, 0);
        CHECK(rf && rf->BeginAddress == t);
    }
    G(0xd9138) = clr_root; G(0xd9140) = set_root; G(0xd9148) = get_parms; G(0xd9150) = get_value;
    G(0xd9158) = get_fn; G(0xd9170) = process; G(0xd9450) = gi; G(0xd94e0) = pc; G(0xd9510) = comp;
    void (*keep)(void *, char) = (void *)(B + 0x39660);
    char *(*water)(char *, double, void *) = (void *)(B + 0x49010);
    static char tex[200][16];

    puts(" textures nothing uses yet survive collection");
    void *mine = &c; refs.data = 0;
    keep(0, 1); CHECK(rooted == 0);
    for (int i = 0; i < 200; i++) keep(tex[i], 1);
    int n = 0; for (int i = 0; i < 200; i++) n += alive(tex[i]);
    CHECK(rooted == 200); CHECK(n == 200); CHECK(refs.num == 200 && refs.max >= 200);
    puts(" released textures are let go, others' entries stay");
    if (refs.num < refs.max) refs.data[refs.num++] = mine;
    for (int i = 0; i < 200; i += 2) keep(tex[i], 0);
    n = 0; for (int i = 0; i < 200; i++) n += alive(tex[i]) == (i & 1);
    CHECK(cleared == 100); CHECK(n == 200); CHECK(alive(mine)); CHECK(refs.num == 101);
    keep(tex[0], 0); CHECK(refs.num == 101);
    has_prop = 0; keep(tex[0], 1); keep(tex[0], 0); CHECK(rooted == 201); has_prop = 1;
    G(0xd9450) = 0; keep(tex[0], 1); CHECK(rooted == 202); G(0xd9450) = gi;

    puts(" water height");
    char r[64] = {0};
    water(r, 0, 0); CHECK(r[0] == 1 && called == 1); printf("  height %g\n", *(double *)(r + 8));
    CHECK(*(double *)(r + 8) == 500);
    parms = 0x10; called = 0; memset(r, 0, sizeof r);
    water(r, 0, 0); printf("  height %g\n", *(double *)(r + 8));
    CHECK(r[0] == 1 && called == 0);
    feature_tests();
    material_test();
    loader_test();
    puts(bad ? "FAILED" : "PASSED"); return bad != 0;
}
