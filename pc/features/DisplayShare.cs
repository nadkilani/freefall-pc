using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Interop;

// Sharing one whole display, and Guide pointers, marks and pinned answers on
// any display (#23).
//
// The scope list starts with the whole desktop (request field `whole`: each
// frame is the display that holds the window in front). On a desk with more
// than one display it then offers each display ("Display 2 · 2560 × 1440",
// physical pixels as Windows Settings shows them), in every mode; local
// commands need one app. The
// approval, the status line and the native client's own disclosure name the
// display. The request field `display` carries its number and where it was
// when it was chosen (pc/freefall_pc/features/displays.py); the client
// refuses the run if that changed, pins the display for the run, and stops
// when it is unplugged, never moving to another display.
//
// Pointers, marks and pinned answers are placed through MonitorMap.cs (pure,
// tested on Linux): physical pixels to device independent pixels through the
// display under them, read from Windows on every overlay tick, so a display at
// a negative origin and another scaling lands exactly.
partial class Desktop {
    // Every connected display now, display 1 (the primary) first, then left to
    // right and top to bottom, as the native client numbers them.
    static MonitorArea[] MonitorsNow(){
        try{return DisplayMonitors.Read(SystemScale());}
        catch(Exception){return new MonitorArea[0];}
    }

    void Init_DisplayShare(){
        AddRequestFields(DisplayRequest);
        AddRunCheck(DisplayStillThere);
    }
    // Before the approval: the chosen display is still connected, with its number.
    // The native client checks again when it starts.
    static string DisplayStillThere(RunPlan plan){
        int n;Box chosen;
        if(!MonitorMap.ParseIdentity(plan.Identity,out n,out chosen))return null;
        int at=MonitorMap.Find(MonitorsNow(),chosen);
        if(at<0)return "Display "+n+" is no longer connected. Choose a display again.";
        if(at+1!=n)return "The displays changed. Choose a display again.";
        return null;
    }

    // ---- the app list (App.cs Apps): one entry per display after the first
    void AddScreens(){
        if(Demo || cfg.Vendor==7)return;   // local commands read one app
        var all=MonitorsNow();
        if(all.Length<2)return;
        for(int i=0;i<all.Length;i++){
            Scope.Items.Add(MonitorMap.Entry(i+1,all[i].Physical));
            identities.Add(MonitorMap.Identity(i+1,all[i].Physical));
        }
    }
    // The whole desktop or one display: no app is bound.
    bool ScreenAt(int index){
        return index==0 || (index>0 && index<identities.Count && identities[index].StartsWith(MonitorMap.Prefix,StringComparison.Ordinal));
    }
    // How the approval and the status line name a shared screen. form 0: the
    // fact line; 1: the approval sentence; 2: the approval button; 3: the status line.
    string ShareWords(int index,int form){
        int n;Box chosen;
        if(index<=0 || index>=identities.Count || !MonitorMap.ParseIdentity(identities[index],out n,out chosen)){
            switch(form){
                case 0:return "Whole desktop";
                case 1:return "screenshots of the display with the window in front, on any of your displays.";
                case 2:return "Share the desktop";
                default:return "the whole desktop";
            }
        }
        string size=MonitorMap.Resolution(chosen);
        switch(form){
            case 0:return Ui.Facts("Display "+n,size);
            case 1:return "screenshots of your whole display "+n+" ("+size+"). Your other displays are not shared.";
            case 2:return "Share display "+n;
            default:return "display "+n;
        }
    }
    void DisplayRequest(RunPlan plan,Dictionary<string,object> request){
        int n;Box chosen;
        LiveRules.AddScope(request,plan.Identity,plan.Vendor==0,plan.Vendor==7);
        if(!MonitorMap.ParseIdentity(plan.Identity,out n,out chosen))return;
        request["display"]=new Dictionary<string,object>{{"number",n},
            {"bounds",new[]{(long)chosen.X,(long)chosen.Y,(long)chosen.W,(long)chosen.H}}};
    }

    // ---- placing overlays
    // The shared screen now in physical pixels: the chosen display, or the
    // primary screen for any other scope. Null when the chosen display is gone.
    static Box SharedScreen(string identity){
        var all=MonitorsNow();
        int n;Box chosen;
        if(MonitorMap.ParseIdentity(identity,out n,out chosen)){
            int at=MonitorMap.Find(all,chosen);
            return at<0?null:all[at].Physical;
        }
        var primary=all.FirstOrDefault(m=>m.Primary);
        return primary!=null?primary.Physical:Overlay.Screen(false);
    }
    // The screen a pinned answer of a screen share sits beside.
    Box CardScreen(){
        int i=Scope.SelectedIndex;
        return SharedScreen(i>0 && i<identities.Count?identities[i]:"");
    }
    // A pointer at physical screen pixel x, y (the worker's `point`): where it
    // goes in device independent pixels, and the display it is on. False when
    // no display shows that pixel.
    static bool PointerAt(int x,int y,out Point at,out Box area){
        at=new Point();area=null;
        var on=MonitorMap.Holding(MonitorsNow(),new Box(x,y,0,0));
        area=MonitorMap.Whole(on);
        if(area==null)return false;
        at=new Point(MonitorMap.DipX(on,x),MonitorMap.DipY(on,y));
        return true;
    }

    // ---- self-test (Windows runner, one display): the list names display 1 with
    // its resolution, a window placed through the map covers exactly the physical
    // pixels it was meant to on every connected display, and a pointer agrees with
    // WPF's own transform on the primary display.
    static void DisplayExpect(bool ok,string what){if(!ok)throw new Exception("Displays: "+what);}
    async Task Check_DisplayShare(){
        var all=MonitorsNow();
        DisplayExpect(all.Length>=1 && all[0].Primary && all.All(m=>m.Usable),"the displays could not be read");
        var primary=all[0];
        var screen=System.Windows.Forms.Screen.PrimaryScreen.Bounds;
        string entry=MonitorMap.Entry(1,primary.Physical);
        DisplayExpect(entry=="Display 1   \u00B7   "+MonitorMap.Resolution(primary.Physical),"the list entry is "+entry);
        if(Math.Abs(primary.Kx-1)<0.001)
            DisplayExpect(Math.Abs(primary.Physical.W-screen.Width)<1 && Math.Abs(primary.Physical.H-screen.Height)<1,
                "display 1 is "+primary.Physical+", Windows says "+screen.Width+" x "+screen.Height);
        CheckLog("displays: "+String.Join("; ",all.Select((m,i)=>MonitorMap.Entry(i+1,m.Physical)+" at "+m.Physical+", scale "+m.Scale)));

        // A window of this app placed through the map covers the pixels it was meant to.
        foreach(var m in all){
            var target=new Box(m.Physical.X+Theme.S8*2,m.Physical.Y+Theme.S8*2,Theme.S8*8,Theme.S8*5);
            var dip=MonitorMap.ToDip(all,target);
            DisplayExpect(dip!=null,"no place for a window on "+m.Physical);
            var probe=new Window{WindowStyle=WindowStyle.None,ResizeMode=ResizeMode.NoResize,ShowInTaskbar=false,ShowActivated=false,
                Topmost=true,WindowStartupLocation=WindowStartupLocation.Manual,Left=dip.X,Top=dip.Y,Width=dip.W,Height=dip.H,Title="Jump Master display check"};
            try{
                probe.Show();
                await Settle();
                var got=Overlay.Rect(new WindowInteropHelper(probe).Handle);
                DisplayExpect(got!=null && got.SameAs(target,1.5),"a window meant for "+target+" is at "+got);
            }finally{probe.Close();}
        }

        // A pointer at the primary display's centre: the map and WPF's own transform agree.
        var source=PresentationSource.FromVisual(win);
        if(source!=null && source.CompositionTarget!=null && Math.Abs(primary.Kx-1)<0.001){
            int cx=(int)primary.Physical.CenterX, cy=(int)primary.Physical.CenterY;
            Point at;Box area;
            DisplayExpect(PointerAt(cx,cy,out at,out area),"no display under the primary display's centre");
            var wpf=source.CompositionTarget.TransformFromDevice.Transform(new Point(cx,cy));
            DisplayExpect(Math.Abs(at.X-wpf.X)<0.5 && Math.Abs(at.Y-wpf.Y)<0.5,"a pointer is at "+at+", WPF says "+wpf);
        }
        Point none;Box nowhere;
        DisplayExpect(!PointerAt(Int32.MinValue/2,Int32.MinValue/2,out none,out nowhere),"a pointer off every display was placed");

        // A display entry: named in the approval, sent as `display`, and refused once it is gone.
        int before=identities.Count;
        identities.Add(MonitorMap.Identity(1,primary.Physical));
        try{
            int i=identities.Count-1;
            DisplayExpect(ScreenAt(i) && ShareWords(i,2)=="Share display 1" && ShareWords(i,1).Contains("display 1"),"a display entry is not named");
            var request=new Dictionary<string,object>();
            DisplayRequest(new RunPlan{Identity=identities[i]},request);
            DisplayExpect(request.ContainsKey("display"),"a display entry sent no display");
            var gone=new RunPlan{Identity=MonitorMap.Identity(2,new Box(-100000,0,10,10))};
            string why=DisplayStillThere(gone);
            DisplayExpect(why!=null && why.Contains("no longer connected"),"a display that is gone was not refused");
            DisplayExpect(DisplayStillThere(new RunPlan{Identity=identities[i]})==null,"display 1 was refused");
        }finally{identities.RemoveRange(before,identities.Count-before);}
        DisplayExpect(ScreenAt(0) && ShareWords(0,0)=="Whole desktop","the whole desktop lost its name");
        var whole=new Dictionary<string,object>();
        DisplayRequest(new RunPlan{Identity="",Vendor=1},whole);
        DisplayExpect(whole.ContainsKey("whole") && !whole.ContainsKey("display"),"the whole desktop did not send whole");
        var demo=new Dictionary<string,object>();
        DisplayRequest(new RunPlan{Identity="",Vendor=0},demo);
        DisplayExpect(demo.Count==0,"the offline demo sent a scope");
    }
}

// Win32 for MonitorMap: each display's physical rectangle, work area and scale
// (read with per-monitor awareness on this thread) and its rectangle as this
// process sees it (in the thread's own awareness, the one WPF places windows in).
static class DisplayMonitors {
    [StructLayout(LayoutKind.Sequential)] struct RECT {public int Left,Top,Right,Bottom;}
    [StructLayout(LayoutKind.Sequential)] struct MONITORINFO {public int Size; public RECT Monitor, Work; public uint Flags;}
    delegate bool MonitorProc(IntPtr monitor,IntPtr dc,IntPtr rect,IntPtr data);
    [DllImport("user32.dll")] static extern bool EnumDisplayMonitors(IntPtr dc,IntPtr clip,MonitorProc proc,IntPtr data);
    [DllImport("user32.dll")] static extern bool GetMonitorInfo(IntPtr m,ref MONITORINFO info);
    [DllImport("shcore.dll")] static extern int GetDpiForMonitor(IntPtr m,int type,out uint x,out uint y);
    [DllImport("user32.dll")] static extern IntPtr SetThreadDpiAwarenessContext(IntPtr context);
    const uint PrimaryFlag=1;

    static Box BoxOf(RECT r){return new Box(r.Left,r.Top,r.Right-r.Left,r.Bottom-r.Top);}
    static bool Info(IntPtr m,out MONITORINFO info){
        info=new MONITORINFO{Size=Marshal.SizeOf(typeof(MONITORINFO))};
        return GetMonitorInfo(m,ref info);
    }

    // `dip`: logical pixels per device independent pixel for this process's windows.
    public static MonitorArea[] Read(double dip){
        var handles=new List<IntPtr>();
        MonitorProc each=delegate(IntPtr m,IntPtr dc,IntPtr r,IntPtr d){handles.Add(m);return true;};
        EnumDisplayMonitors(IntPtr.Zero,IntPtr.Zero,each,IntPtr.Zero);
        GC.KeepAlive(each);
        var found=new List<MonitorArea>();
        foreach(var h in handles){
            MONITORINFO logical, physical;
            if(!Info(h,out logical))continue;
            double scale=Double.NaN;
            IntPtr old=IntPtr.Zero;
            try{old=SetThreadDpiAwarenessContext(new IntPtr(-4));}catch(EntryPointNotFoundException){}
            try{
                if(!Info(h,out physical))continue;
                uint x,y;
                try{if(GetDpiForMonitor(h,0,out x,out y)==0 && x>0)scale=x/96.0;}catch(DllNotFoundException){}
            }finally{if(old!=IntPtr.Zero)SetThreadDpiAwarenessContext(old);}
            found.Add(new MonitorArea(BoxOf(physical.Monitor),BoxOf(logical.Monitor),BoxOf(physical.Work),scale,dip,(physical.Flags&PrimaryFlag)!=0));
        }
        return found.OrderBy(m=>m.Primary?0:1).ThenBy(m=>m.Physical.X).ThenBy(m=>m.Physical.Y).ToArray();
    }
}
