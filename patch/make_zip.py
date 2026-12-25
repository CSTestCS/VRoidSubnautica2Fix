#!/usr/bin/env python3
"""Copy the original mod zip, replacing only VRoidAvatar.dll.  make_zip.py original.zip patched.dll out.zip"""
import copy, sys, zipfile
src, dll, out = sys.argv[1:]
a = zipfile.ZipFile(src)
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as b:
    for i in a.infolist():
        d = open(dll, "rb").read() if i.filename.endswith("/VRoidAvatar.dll") else a.read(i)
        b.writestr(copy.copy(i), d, compress_type=i.compress_type)
b = zipfile.ZipFile(out)
assert b.testzip() is None and a.namelist() == b.namelist()
print("changed:", [n for n in a.namelist() if a.read(n) != b.read(n)], "of", len(a.namelist()))
