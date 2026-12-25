/* Code added to VRoidAvatar.dll (section .vrfix) by build_patch.py.
 * The extern symbols are existing functions/globals of the original 1.0.0 DLL. */
typedef unsigned short u16;
typedef unsigned long long u64;

extern void *(*g_GetValuePtr)(void *obj, const u16 *name);
extern u16  *(*g_GetParmsSize)(void *fn);
extern void  (*g_SetRootSet)(void *obj);
extern void  (*g_ClearRootSet)(void *obj);
extern void  *g_GameInstance;
extern void  *FindFn(void *obj, const u16 *name);
extern void *(*imp_GetModuleHandleW)(const u16 *);
extern void *(*imp_GetProcAddress)(void *, const char *);

typedef struct { void **data; int num, max; } Array;

/* UGameInstance::ReferencedObjects is a UPROPERTY, so everything in it is seen by the garbage collector. */
static Array *keep_list(void)
{
    if (!g_GameInstance) return 0;
    Array *a = g_GetValuePtr(g_GameInstance, (const u16 *)L"ReferencedObjects");
    if (!a || a->num < 0 || a->max < a->num || a->max > 0x100000 || (a->num && !a->data)) return 0;
    return a;
}

/* Replaces the original keep/release function. Setting the root flag alone is not enough: UE4SS writes the
 * flag bit directly, which the engine's own list of root objects never hears about, so a texture that no
 * material uses yet could be collected and then used later. */
void KeepObject(void *obj, char keep)
{
    if (!obj) return;
    Array *a = keep_list();
    if (keep) {
        g_SetRootSet(obj);
        if (!a) return;
        if (a->num == a->max) {
            void *ue = imp_GetModuleHandleW((const u16 *)L"UE4SS.dll");
            void *(*re)(void *, u64, unsigned) =
                ue ? imp_GetProcAddress(ue, "?Realloc@FMemory@Unreal@RC@@SAPEAXPEAX_KI@Z") : 0;
            if (!re) return;
            int max = a->max + 64;
            void **p = re(a->data, (u64)max * sizeof(void *), 0);
            if (!p) return;
            a->data = p;
            a->max = max;
        }
        a->data[a->num++] = obj;
    } else {
        g_ClearRootSet(obj);
        if (!a) return;
        for (int i = a->num - 1; i >= 0; i--)
            if (a->data[i] == obj) {
                a->data[i] = a->data[--a->num];
                a->data[a->num] = 0;
                return;
            }
    }
}

/* Used in place of "does this function exist" for GetWaterLine. The caller passes room for exactly one FVector
 * result and nothing else; for any other signature use the mod's built-in fallback water height. */
char HasWaterLine(void *obj, const u16 *name)
{
    void *fn = FindFn(obj, name);
    return fn && *g_GetParmsSize(fn) == 0x18;
}
