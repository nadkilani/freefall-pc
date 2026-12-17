using System;
using System.Runtime.InteropServices;

// Read only the level of the default render endpoint. Never record loopback audio.
sealed class Playback : IDisposable {
    [ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")]
    class Enumerator {}
    [ComImport, Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface Devices {
        void EnumAudioEndpoints(int flow,int mask,out IntPtr devices);
        void GetDefaultAudioEndpoint(int flow,int role,out Device device);
    }
    [ComImport, Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface Device {
        void Activate(ref Guid iid,uint flags,IntPtr args,[MarshalAs(UnmanagedType.IUnknown)] out object result);
    }
    [ComImport, Guid("C02216F6-8C67-4B5B-9D00-D008E73E0064"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface Meter { void GetPeakValue(out float peak); }
    Meter meter;
    public Playback(){
        var devices=(Devices)new Enumerator();
        Device endpoint=null;
        try{
            devices.GetDefaultAudioEndpoint(0,1,out endpoint);
            object value;
            var id=typeof(Meter).GUID;
            endpoint.Activate(ref id,23,IntPtr.Zero,out value);
            meter=(Meter)value;
        }finally{
            if(endpoint!=null)Marshal.ReleaseComObject(endpoint);
            Marshal.ReleaseComObject(devices);
        }
    }
    public bool Active(){
        float peak;
        meter.GetPeakValue(out peak);
        return peak>.0001f;
    }
    public void Dispose(){if(meter!=null)Marshal.ReleaseComObject(meter);meter=null;}
}
