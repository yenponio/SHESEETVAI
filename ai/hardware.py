"""Map DirectML adapter numbers using IDXGIFactory::EnumAdapters."""
import os, platform, subprocess, json, ctypes as c, uuid

def adapters():
    if os.name != 'nt':
        return {}
    ptr=c.c_void_p
    def call(obj, index, *types):
        table=c.cast(obj,c.POINTER(c.POINTER(ptr))).contents
        return c.WINFUNCTYPE(c.c_long,ptr,*types)(table[index])
    factory=ptr()
    iid=uuid.UUID('7b7166ec-21c7-44ae-b21a-c9ae321ae369').bytes_le
    if c.windll.dxgi.CreateDXGIFactory(iid,c.byref(factory)):
        return {}
    devices={}
    try:
        for i in range(32):
            adapter=ptr()
            if call(factory,7,c.c_uint,c.POINTER(ptr))(factory,i,c.byref(adapter)):
                break
            try:
                desc=c.create_unicode_buffer(512)
                if not call(adapter,8,ptr)(adapter,desc):
                    if "Microsoft Basic Render" not in desc.value:
                        devices[i]=desc.value
            finally:
                call(adapter,2)(adapter)
    finally:
        call(factory,2)(factory)
    return devices

def inventory():
    info=dict(cpu=platform.processor(),gpu={},drivers=[],cores=max(1,(os.cpu_count() or 2)//2))
    try:
        info['gpu']=adapters()
        if os.name=='nt':
            cmd="""$p=Get-CimInstance Win32_Processor | Select-Object -First 1
[PSCustomObject]@{cpu=$p.Name;cores=$p.NumberOfCores;drivers=@(Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion)} | ConvertTo-Json -Compress"""
            info.update(json.loads(subprocess.check_output(['powershell.exe','-NoProfile','-Command',cmd],
                timeout=10,creationflags=subprocess.CREATE_NO_WINDOW)))
    except Exception as exc:
        print("Hardware inventory incomplete:",exc)
    return info

