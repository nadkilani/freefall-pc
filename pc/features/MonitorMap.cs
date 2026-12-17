using System;
using System.Globalization;
using System.Linq;

// Physical screen pixels to WPF device independent pixels on any display
// (#23). Pure arithmetic: no WPF and no Win32 here, so
// pc/tests/test_monitor_map.py compiles this file on Linux and checks it on
// the issue's desk: display 2 at origin [-1920, 0] with 150% scaling beside a
// 100% primary, and the other way round.
//
// Units. The native client, DWM and the worker's `point` and `mark_frame`
// events give physical pixels: one global space for every display, whatever
// its scaling. A window of this app is placed in device independent pixels
// (DIPs). Between the two sit each display's logical rectangle, as this
// process sees it (GetMonitorInfo in its own DPI awareness), and how many
// logical pixels one DIP is on that display. For the app as it runs (system
// DPI aware) the logical rectangle of a display whose scaling differs from
// the system's is a scaled copy of its physical one, and one DIP is the
// system scale everywhere. A per-monitor aware process sees logical =
// physical and one DIP is that display's own scale. Both are one formula, per
// display, so this never assumes either: DisplayShare.cs reads both
// rectangles from Windows.
sealed class MonitorArea {
    public readonly Box Physical, Logical, Work;
    public readonly double Scale, Dip;
    public readonly bool Primary;
    // Physical and work area in physical pixels, Logical as this process sees
    // it; Scale is the display's own (1.5 at 150%), Dip the logical pixels in
    // one DIP for this process's windows on it.
    public MonitorArea(Box physical,Box logical,Box work,double scale,double dip,bool primary){
        Physical=physical;Logical=logical;Work=work;Scale=scale;Dip=dip;Primary=primary;
    }
    public double Kx{get{return Logical.W/Physical.W;}}
    public double Ky{get{return Logical.H/Physical.H;}}
    // Every number usable: no division by zero, no wild ratio.
    public bool Usable{get{
        if(Physical==null || Logical==null || !Physical.Valid || !Logical.Valid || Physical.W<=0 || Physical.H<=0 || Logical.W<=0 || Logical.H<=0)return false;
        if(!MonitorMap.GoodScale(Scale) || !MonitorMap.GoodScale(Dip))return false;
        return Kx>=MonitorMap.MinRatio && Kx<=MonitorMap.MaxRatio && Ky>=MonitorMap.MinRatio && Ky<=MonitorMap.MaxRatio;
    }}
}

static class MonitorMap {
    public const double MinScale=0.5, MaxScale=5, MinRatio=0.1, MaxRatio=10;
    // A display chosen in the list is still that display when its rectangle
    // is within this many physical pixels.
    public const double SamePlace=0.5;

    public static bool GoodScale(double s){return Box.Finite(s) && s>=MinScale && s<=MaxScale;}

    // The display that shows this physical point, or -1. A point on the shared
    // edge of two displays belongs to the one it starts (right and bottom
    // edges are outside), as Windows counts it.
    public static int At(MonitorArea[] all,double x,double y){
        if(all==null || !Box.Finite(x) || !Box.Finite(y))return -1;
        for(int i=0;i<all.Length;i++){
            var p=all[i]==null?null:all[i].Physical;
            if(p!=null && p.Valid && x>=p.X && x<p.Right && y>=p.Y && y<p.Bottom)return i;
        }
        return -1;
    }
    // The display that holds the centre of a physical rectangle, or null.
    public static MonitorArea Holding(MonitorArea[] all,Box physical){
        if(physical==null || !physical.Valid)return null;
        int i=At(all,physical.CenterX,physical.CenterY);
        return i<0 || !all[i].Usable?null:all[i];
    }
    // The display whose physical rectangle is this one (a display chosen in
    // the list, a whole-screen share), or -1 when it is not connected now.
    public static int Find(MonitorArea[] all,Box physical){
        if(all==null || physical==null)return -1;
        for(int i=0;i<all.Length;i++)
            if(all[i]!=null && all[i].Physical!=null && all[i].Physical.SameAs(physical,SamePlace))return i;
        return -1;
    }

    // One physical point to DIPs through display `m`.
    public static double DipX(MonitorArea m,double x){return (m.Logical.X+(x-m.Physical.X)*m.Kx)/m.Dip;}
    public static double DipY(MonitorArea m,double y){return (m.Logical.Y+(y-m.Physical.Y)*m.Ky)/m.Dip;}
    // And back: DIPs to physical pixels through display `m`.
    public static double PhysicalX(MonitorArea m,double x){return m.Physical.X+(x*m.Dip-m.Logical.X)/m.Kx;}
    public static double PhysicalY(MonitorArea m,double y){return m.Physical.Y+(y*m.Dip-m.Logical.Y)/m.Ky;}

    // A physical rectangle in DIPs through the display `m`, or null.
    public static Box ToDip(MonitorArea m,Box physical){
        if(m==null || !m.Usable || physical==null || !physical.Valid)return null;
        double x=DipX(m,physical.X), y=DipY(m,physical.Y);
        return new Box(x,y,DipX(m,physical.Right)-x,DipY(m,physical.Bottom)-y);
    }
    // A physical rectangle in DIPs through the display that holds its centre:
    // where a window of this app must go to cover it. Null when no display
    // holds it (unplugged, off screen): the caller shows nothing.
    public static Box ToDip(MonitorArea[] all,Box physical){return ToDip(Holding(all,physical),physical);}
    // DIPs back to physical pixels through the display `m`, or null.
    public static Box ToPhysical(MonitorArea m,Box dip){
        if(m==null || !m.Usable || dip==null || !dip.Valid)return null;
        double x=PhysicalX(m,dip.X), y=PhysicalY(m,dip.Y);
        return new Box(x,y,PhysicalX(m,dip.Right)-x,PhysicalY(m,dip.Bottom)-y);
    }
    // The display's own scale under a physical rectangle (for a window that
    // changes display or scaling), or NaN when no display holds it.
    public static double ScaleAt(MonitorArea[] all,Box physical){
        var m=Holding(all,physical);
        return m==null?Double.NaN:m.Scale;
    }
    // A whole display and its work area, in DIPs.
    public static Box Whole(MonitorArea m){return m==null?null:ToDip(m,m.Physical);}
    public static Box WorkArea(MonitorArea m){return m==null || m.Work==null?null:ToDip(m,m.Work);}

    // ---- the app list: "Display 2   ·   2560 × 1440" (physical pixels, as Windows Settings says it)
    public const string Prefix="display:";
    public static string Resolution(Box physical){
        return String.Format(CultureInfo.InvariantCulture,"{0} \u00D7 {1}",(long)Math.Round(physical.W),(long)Math.Round(physical.H));
    }
    public static string Entry(int number,Box physical){return "Display "+number+"   \u00B7   "+Resolution(physical);}
    // A display's identity in the list: its number and where it is, so a
    // refreshed list never confuses it with a display that took its number.
    public static string Identity(int number,Box physical){
        return Prefix+number+":"+String.Join(",",new[]{physical.X,physical.Y,physical.W,physical.H}.Select(v=>((long)Math.Round(v)).ToString(CultureInfo.InvariantCulture)));
    }
    public static bool ParseIdentity(string id,out int number,out Box physical){
        number=0;physical=null;
        if(id==null || !id.StartsWith(Prefix,StringComparison.Ordinal))return false;
        var parts=id.Substring(Prefix.Length).Split(':');
        if(parts.Length!=2 || !Int32.TryParse(parts[0],NumberStyles.None,CultureInfo.InvariantCulture,out number) || number<1 || number>16)return false;
        var n=parts[1].Split(',');
        if(n.Length!=4)return false;
        var v=new long[4];
        for(int i=0;i<4;i++)if(!Int64.TryParse(n[i],NumberStyles.AllowLeadingSign,CultureInfo.InvariantCulture,out v[i]) || Math.Abs(v[i])>1000000)return false;
        if(v[2]<1 || v[3]<1)return false;
        physical=new Box(v[0],v[1],v[2],v[3]);
        return true;
    }
}
