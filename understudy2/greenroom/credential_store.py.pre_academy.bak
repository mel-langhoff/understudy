"""Windows Credential Manager, current Windows user; never write secrets to project files."""
import ctypes as C
from ctypes import wintypes as W
import os
TARGET="Understudy/Alphonse/BraveSearch"
class Credential(C.Structure):
    _fields_=[("Flags",W.DWORD),("Type",W.DWORD),("TargetName",W.LPWSTR),("Comment",W.LPWSTR),("LastWritten",W.FILETIME),("CredentialBlobSize",W.DWORD),("CredentialBlob",C.POINTER(C.c_ubyte)),("Persist",W.DWORD),("AttributeCount",W.DWORD),("Attributes",C.c_void_p),("TargetAlias",W.LPWSTR),("UserName",W.LPWSTR)]
def api():
    if os.name!="nt":raise OSError("Windows Credential Manager is available only on Windows.")
    a=C.WinDLL("Advapi32",use_last_error=True)
    a.CredReadW.argtypes=[W.LPCWSTR,W.DWORD,W.DWORD,C.POINTER(C.POINTER(Credential))];a.CredReadW.restype=W.BOOL
    a.CredWriteW.argtypes=[C.POINTER(Credential),W.DWORD];a.CredWriteW.restype=W.BOOL
    a.CredDeleteW.argtypes=[W.LPCWSTR,W.DWORD,W.DWORD];a.CredDeleteW.restype=W.BOOL
    a.CredFree.argtypes=[C.c_void_p];a.CredFree.restype=None
    return a
def read():
    a=api();ptr=C.POINTER(Credential)()
    if not a.CredReadW(TARGET,1,0,C.byref(ptr)):
        if C.get_last_error()==1168:return ""
        raise OSError("Cannot read Windows credential (error %d)."%C.get_last_error())
    try:return C.string_at(ptr.contents.CredentialBlob,ptr.contents.CredentialBlobSize).decode("utf-8")
    finally:a.CredFree(ptr)
def save(key):
    data=key.encode("utf-8")
    if not 1<=len(data)<=2560:raise ValueError("Invalid credential size.")
    a=api();buf=(C.c_ubyte*len(data)).from_buffer_copy(data)
    x=Credential();x.Type=1;x.TargetName=TARGET;x.CredentialBlobSize=len(data);x.CredentialBlob=buf;x.Persist=2;x.UserName="Brave Search API"
    try:
        if not a.CredWriteW(C.byref(x),0):raise OSError("Cannot save Windows credential (error %d)."%C.get_last_error())
    finally:C.memset(buf,0,len(data))
def forget():
    a=api()
    if not a.CredDeleteW(TARGET,1,0) and C.get_last_error()!=1168:raise OSError("Cannot remove Windows credential (error %d)."%C.get_last_error())
