#!/usr/bin/env python3
"""Patch VRoidAvatar.dll 1.0.0 -> 1.1.1.  Usage: build_patch.py original.dll patched.dll
Needs python3-pefile and x86_64-w64-mingw32-gcc."""
import hashlib, os, struct, subprocess, sys, tempfile
import pefile

SHA = "4396cbb561e6ef77f6f62ef4693fe7104eaafd678d609078e5597a86f84e3955"
HERE = os.path.dirname(os.path.abspath(__file__))
SYMS = dict(g_ClearRootSet=0xd9138, g_SetRootSet=0xd9140, g_GetParmsSize=0xd9148, g_GetValuePtr=0xd9150,
            g_GameInstance=0xd9450, FindFn=0x3b500, imp_GetModuleHandleW=0xdc818, imp_GetProcAddress=0xdc820)
KEEP, HASFN, WATER_SITES = 0x39660, 0x3bdd0, (0x491c5, 0x492ad, 0x4931d)

src, dst = sys.argv[1:3]
data = bytearray(open(src, "rb").read())
if hashlib.sha256(data).hexdigest() != SHA:
    sys.exit("not the original VRoidAvatar.dll 1.0.0")
pe = pefile.PE(data=bytes(data))
opt = pe.OPTIONAL_HEADER
base, rva = opt.ImageBase, opt.SizeOfImage
align = lambda v, a: (v + a - 1) // a * a

with tempfile.TemporaryDirectory() as t:
    obj, exe, lds = (os.path.join(t, n) for n in ("f.o", "f.dll", "f.ld"))
    subprocess.check_call(["x86_64-w64-mingw32-gcc", "-Os", "-mcmodel=small", "-ffreestanding", "-fno-stack-protector", "-fno-ident",
                           "-Wall", "-Werror", "-c", os.path.join(HERE, "fix.c"), "-o", obj])
    # The DLL can load at any address and we add no relocations, so every reference must be RIP-relative.
    relocs = subprocess.check_output(["x86_64-w64-mingw32-objdump", "-r", obj], text=True)
    assert "refptr" not in relocs and "R_X86_64_64" not in relocs and "IMAGE_REL_AMD64_ADDR64" not in relocs
    open(lds, "w").write("SECTIONS { .vrfix 0x%x : { *(.text*) *(.rdata*) . = ALIGN(4); *(.xdata*) }\n"
                         " .pdata BLOCK(0x1000) : { *(.pdata*) } /DISCARD/ : { *(*) } }" % (base + rva))
    subprocess.check_call(["x86_64-w64-mingw32-ld", "-shared", "--image-base", hex(base), "-T", lds, "-e", "0",
                           "--disable-reloc-section", "-Map", exe + ".map", obj, "-o", exe]
                          + [f"--defsym={k}={base + v:#x}" for k, v in SYMS.items()], stderr=subprocess.DEVNULL)
    new = pefile.PE(exe)
    sec = {s.Name.rstrip(b"\0"): s for s in new.sections}
    assert sec[b".vrfix"].VirtualAddress == rva
    added = sec[b".vrfix"].get_data()[:sec[b".vrfix"].Misc_VirtualSize]
    pdata = sec[b".pdata"].get_data()[:sec[b".pdata"].Misc_VirtualSize]
    out = subprocess.check_output(["x86_64-w64-mingw32-nm", exe], text=True)
    addr = {p[2]: int(p[0], 16) - base for p in (l.split() for l in out.splitlines()) if len(p) == 3}

# Section contents: code, then the full unwind table (old entries + ours) so stack unwinding keeps working.
d3 = opt.DATA_DIRECTORY[3]
table = pe.get_data(d3.VirtualAddress, d3.Size) + pdata
DROPPED = (0x24030, 0x27230)          # functions removed below
rows = [r for r in struct.iter_unpack("<III", table) if r[0] and r[0] not in DROPPED]
assert rows == sorted(rows)
table = b"".join(struct.pack("<III", *r) for r in rows)
added += bytes(-len(added) % 16)
body = added + table

def put(at, old, val):
    o = pe.get_offset_from_rva(at)
    assert data[o:o + len(old)] == old, hex(at)
    data[o:o + len(val)] = val
rel = lambda at, to: struct.pack("<i", to - (at + 5))

put(KEEP, bytes.fromhex("4885c9741b"), b"\xe9" + rel(KEEP, addr["KeepObject"]))
for s in WATER_SITES:
    put(s, b"\xe8" + rel(s, HASFN), b"\xe8" + rel(s, addr["HasWaterLine"]))
v = data.index(b"Subnautica 2, version 1.0.0\0")
data[v:v + 27] = b"Subnautica 2, version 1.1.1"

h = bytes.fromhex
off = pe.get_offset_from_rva
def fill(at, end, byte):
    data[off(at):off(end - 1) + 1] = bytes([byte]) * (end - at)
def nop(at, end):
    fill(at, end, 0x90)
def code(at, end, new):               # new instructions, rest of the range padded
    assert len(new) <= end - at
    nop(at, end)
    data[off(at):off(at) + len(new)] = new
def jump(at, to, end):                # skip to `to`; at..end holds nothing else that is reachable
    fill(at, end, 0xCC)
    data[off(at):off(at) + 5] = b"\xe9" + rel(at, to)

# ---- Code trimmed from the original ----
for at, end in ((0x24030, 0x24535), (0x27230, 0x27d12), (0x5bf55, 0x5bfab), (0x448f9, 0x44940), (0x4494d, 0x44a18),
                (0x4c890, 0x4c8e9), (0x4cb45, 0x4cbc0), (0x4cd23, 0x4cd30), (0x3e135, 0x3e1c9), (0x3e1ec, 0x3e202)):
    fill(at, end, 0xCC)
for at, end in ((0xd174c, 0xd178c), (0xd18a8, 0xd1914),                               # their unwind data
                (0xb96d4, 0xb9759), (0xbb7c0, 0xbb7d0), (0xbb7d8, 0xbb7f8), (0xbb8e8, 0xbb8ec), (0xbb8f0, 0xbb8f8),
                (0xbf5c8, 0xbf5d8), (0xbf5e0, 0xbf5e8), (0xc0918, 0xc0920), (0xc0f88, 0xc0fc6), (0xbf16d, 0xbf173)):  # and constants
    fill(at, end, 0)

# Avatar loading.
jump(0x44678, 0x447ae, 0x447ae)
jump(0x3db8e, 0x3dc46, 0x3dc46)
jump(0x3dc6e, 0x3dada, 0x3dfcb)
nop(0x3dc5e, 0x3dc66)
nop(0x40e95, 0x40e9b)
nop(0x40eaf, 0x40ed5)
nop(0x40f50, 0x40f55)
nop(0x40f70, 0x40f90)
jump(0x40fda, 0x41080, 0x41022)

# Per-frame material update: every garment has one texture, set once.
nop(0x52419, 0x52421)
nop(0x4c856, 0x4c859)
nop(0x4c86c, 0x4c870)
nop(0x4c90e, 0x4c913)
jump(0x4ca7a, 0x4cae3, 0x4cae3)
code(0x4ca74, 0x4ca7f, h("8b7b38" "31d2" "eb") + bytes([0x4cae3 - 0x4ca7b]))
nop(0x23df7, 0x23dfb)
nop(0x23e00, 0x23e1b)
nop(0x23e24, 0x23e29)

# Menu: three check boxes.
HANDS_TEXT, BLINK_TEXT = 0xc0fc8, 0xc1008
def lea(at, to):                      # retarget a 7-byte "lea reg, [rip+x]"
    assert data[off(at) + 1] == 0x8D
    struct.pack_into("<i", data, off(at) + 3, to - (at + 7))
lea(0x5a87a, HANDS_TEXT)
lea(0x5a889, BLINK_TEXT)
put(0x5a8af, h("c78424880100006a000000"), h("c784248801000069000000"))
put(0x5a8c1, h("0fb6842472210000"), h("0fb6842471210000"))
put(0x5a8c9, h("c78424a001000069000000"), h("c78424a00100006b000000"))
put(0x5a8db, h("0fb6842471210000"), h("0fb6842473210000"))
put(0x5a852, h("4c8dbc24d0010000"), h("4c8dbc24b8010000"))
nop(0x5a898, 0x5a8a7)
nop(0x5a8e3, 0x5a8ee)
nop(0x5a8f5, 0x5a904)
nop(0x5be21, 0x5be2a)

# Settings file: ten entries. The last one takes the third place in the list.
nop(0x46eea, 0x46efc)
nop(0x46f03, 0x46f08)
nop(0x46f1a, 0x46f21)
code(0x45650, 0x457a3, h("4c8dbc24a0020000"          # lea r15, [rsp+2A0h]
                         "488d842450010000"          # lea rax, [rsp+150h]
                         "4889442468" "31c0")        # mov [rsp+68h], rax ; xor eax, eax
     + b"".join(h("48898424") + struct.pack("<I", d)  # mov [rsp+d], rax
                for d in (0x150, 0x158, 0x160, 0x168, 0x170, 0x178, 0x328, 0x330, 0x338)))
put(0x462b4, h("488d9c24f0030000"), h("488d9c2430030000"))
put(0x4632f, h("48c784240004000000000000"), h("488d9c24d8030000" "0f1f4000"))
put(0x46343, h("48c78424c80000000b000000"), h("48c78424c80000000a000000"))
put(0xb28f7, h("c7058f68020001010101"), h("c7058f68020001010001"))

# ---- Fabrics: all react to water, and move, the same way ----
# Dry looks (gloss, sheen, weave) stay as they were. Skin, hair and solids (leather, plastic...) are untouched.
PRESETS, STRIDE, COUNT = 0xb4020, 0x90, 26
SAME = {0x20: 0.25,   # gloss when wet
        0x28: 0.60,   # darkening when wet
        0x68: 2.2,    # water absorbed
        0x70: 1.52,   # density
        0x78: 220.0,  # drying time
        0x80: 0.9,    # stiffness
        0x88: 1.3}    # drag
fabrics = 0
for i in range(COUNT):
    o = off(PRESETS + i * STRIDE)
    data[o + 0x58:o + 0x68] = bytes(16)           # unused
    group = struct.unpack_from("<Q", data, o + 0x10)[0] - base
    if pe.get_data(group, 7) == b"Fabric\0":
        fabrics += 1
        for f, val in SAME.items():
            struct.pack_into("<d", data, o + f, val)
assert fabrics == 14

# Fabric names.
def text(at, room, new):
    data[off(at):off(at) + room] = new.ljust(room, b"\0")
text(0xb941f, 30, b"cotton_shirt\0Cotton shirt")
struct.pack_into("<Q", data, off(PRESETS + 8 * STRIDE + 8), base + 0xb941f + 13)
text(0xb94ac, 16, b"Chiffon")

hdr = pe.sections[-1].get_file_offset() + 40
assert hdr + 40 <= opt.SizeOfHeaders and not any(data[hdr:hdr + 40])
raw = align(len(data), opt.FileAlignment)
data += bytes(raw - len(data))
size = align(len(body), opt.FileAlignment)
data[hdr:hdr + 40] = struct.pack("<8sIIIIIIHHI", b".vrfix", len(body), rva, size, raw, 0, 0, 0, 0, 0x60000020)
data += body + bytes(size - len(body))

pe = pefile.PE(data=bytes(data))
pe.FILE_HEADER.NumberOfSections += 1
pe.OPTIONAL_HEADER.SizeOfImage = rva + align(len(body), opt.SectionAlignment)
pe.OPTIONAL_HEADER.DATA_DIRECTORY[3].VirtualAddress = rva + len(added)
pe.OPTIONAL_HEADER.DATA_DIRECTORY[3].Size = len(table)
pe.OPTIONAL_HEADER.CheckSum = 0
data = bytearray(pe.write())
pe = pefile.PE(data=bytes(data))
pe.OPTIONAL_HEADER.CheckSum = pe.generate_checksum()
pe.write(dst)
print("patched", dst, {k: hex(addr[k]) for k in ("KeepObject", "HasWaterLine")})
