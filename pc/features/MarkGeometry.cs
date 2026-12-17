using System;
using System.Globalization;
using System.Collections.Generic;
using System.Linq;

// Where a screen mark or a pinned answer goes. Pure arithmetic: no WPF and no
// Win32 here, so pc/tests/test_mark_geometry.py compiles this file on Linux and
// checks it at 100%, 125%, 150% and 200% scaling, after moves, resizes and
// scaling changes. Every rectangle is x, y, width, height.
//
// Units. A frame is in its own pixels (the model's coordinates). Its region,
// window rectangles and the result of Follow are physical screen pixels (the
// native client and DWM both report physical pixels). The overlay windows are
// placed in WPF device independent pixels: physical / monitor scale, for a
// window on the primary screen whatever the app's own DPI awareness (#23 does
// the other screens).
sealed class Box {
    public readonly double X, Y, W, H;
    public Box(double x,double y,double w,double h){X=x;Y=y;W=w;H=h;}
    public double Right{get{return X+W;}}
    public double Bottom{get{return Y+H;}}
    public double CenterX{get{return X+W/2;}}
    public double CenterY{get{return Y+H/2;}}
    public bool Valid{get{return Finite(X) && Finite(Y) && Finite(W) && Finite(H) && W>=0 && H>=0;}}
    public bool Contains(double x,double y){return x>=X && x<=Right && y>=Y && y<=Bottom;}
    public bool Intersects(Box o){return o!=null && X<o.Right && o.X<Right && Y<o.Bottom && o.Y<Bottom;}
    // The part of this box inside `o`, or null when they do not meet.
    public Box Clip(Box o){
        double x=Math.Max(X,o.X), y=Math.Max(Y,o.Y), r=Math.Min(Right,o.Right), b=Math.Min(Bottom,o.Bottom);
        return r<x || b<y?null:new Box(x,y,r-x,b-y);
    }
    public Box Offset(double dx,double dy){return new Box(X+dx,Y+dy,W,H);}
    public bool SameAs(Box o,double tolerance){
        return o!=null && Math.Abs(X-o.X)<=tolerance && Math.Abs(Y-o.Y)<=tolerance && Math.Abs(W-o.W)<=tolerance && Math.Abs(H-o.H)<=tolerance;
    }
    public static bool Finite(double v){return !Double.IsNaN(v) && !Double.IsInfinity(v);}
    public override string ToString(){
        return String.Format(CultureInfo.InvariantCulture,"{0:0.##} {1:0.##} {2:0.##} {3:0.##}",X,Y,W,H);
    }
}

static class MarkGeometry {
    // A window whose size is off by more than this from what a scaling change
    // explains was resized: its controls may have moved, so its marks go.
    public const double SizeSlack=2, SizeSlackShare=0.01;
    public const double MinScale=0.5, MaxScale=5;

    static bool GoodScale(double s){return Box.Finite(s) && s>=MinScale && s<=MaxScale;}

    // Frame pixels to physical screen pixels, through the frame's region. Null
    // for a bad frame or a mark that is not inside the frame.
    public static Box FrameToScreen(double frameW,double frameH,Box region,Box mark){
        if(!Box.Finite(frameW) || !Box.Finite(frameH) || frameW<=0 || frameH<=0)return null;
        if(region==null || mark==null || !region.Valid || !mark.Valid || region.W<=0 || region.H<=0)return null;
        if(mark.X<0 || mark.Y<0 || mark.Right>frameW || mark.Bottom>frameH)return null;
        double sx=region.W/frameW, sy=region.H/frameH;
        return new Box(region.X+mark.X*sx,region.Y+mark.Y*sy,mark.W*sx,mark.H*sy);
    }

    // Where a mark that was at `atCapture` (physical) on a window at
    // `windowAtCapture` (physical, monitor scale `scaleAtCapture`) is now that
    // the window is at `windowNow` with scale `scaleNow`. A move carries the
    // mark along; a scaling change scales it about the window's corner, as the
    // app's controls are. Null when the window changed size for any other
    // reason: the mark would point at the wrong place, so it is removed.
    public static Box Follow(Box atCapture,Box windowAtCapture,double scaleAtCapture,Box windowNow,double scaleNow){
        if(atCapture==null || windowAtCapture==null || windowNow==null)return null;
        if(!atCapture.Valid || !windowAtCapture.Valid || !windowNow.Valid || !GoodScale(scaleAtCapture) || !GoodScale(scaleNow))return null;
        if(windowAtCapture.W<=0 || windowAtCapture.H<=0)return null;
        double ratio=scaleNow/scaleAtCapture;
        double w=windowAtCapture.W*ratio, h=windowAtCapture.H*ratio;
        if(Math.Abs(windowNow.W-w)>SizeSlack+w*SizeSlackShare || Math.Abs(windowNow.H-h)>SizeSlack+h*SizeSlackShare)return null;
        return new Box(windowNow.X+(atCapture.X-windowAtCapture.X)*ratio,windowNow.Y+(atCapture.Y-windowAtCapture.Y)*ratio,
            atCapture.W*ratio,atCapture.H*ratio);
    }

    // Physical pixels to device independent pixels on a screen with this scale.
    public static Box ToDip(Box physical,double scale){
        if(physical==null || !GoodScale(scale))return null;
        return new Box(physical.X/scale,physical.Y/scale,physical.W/scale,physical.H/scale);
    }

    // At capture: the mark in physical pixels, kept inside the shared window.
    // Null when the mark is outside the frame or its centre is outside the
    // window: a private mark never lands on another app.
    public static Box Anchor(double frameW,double frameH,Box region,Box mark,Box window){
        var at=FrameToScreen(frameW,frameH,region,mark);
        if(at==null || window==null || !window.Valid || window.W<=0 || window.H<=0)return null;
        if(!window.Contains(at.CenterX,at.CenterY))return null;
        return at.Clip(window);
    }

    // The whole way: frame pixels to where the overlay goes now, in device
    // independent pixels, or null when the mark must not be shown.
    public static Box Place(double frameW,double frameH,Box region,Box mark,
            Box windowAtCapture,double scaleAtCapture,Box windowNow,double scaleNow){
        var at=Anchor(frameW,frameH,region,mark,windowAtCapture);
        return ToDip(Follow(at,windowAtCapture,scaleAtCapture,windowNow,scaleNow),scaleNow);
    }

    // Find a free run in the column. Clamping a second card to the bottom
    // can cover an earlier answer. Try space above the anchor before eviction.
    public static Box StackBeside(Box window,Box work,double w,double h,double gap,IEnumerable<Box> occupied){
        if(work==null)return null;
        var first=Beside(window,work,w,h,work.Y,gap);
        if(first==null || h>work.H || w>work.W)return null;
        var cards=occupied.ToArray();
        var place=FreeRow(first,work,gap,cards);
        if(place!=null)return place;
        double left=window.X-gap-w;
        if(first.X<window.Right || left<work.X)return null;
        return FreeRow(new Box(left,first.Y,w,h),work,gap,cards);
    }

    static Box FreeRow(Box first,Box work,double gap,Box[] occupied){
        var rows=occupied.Where(r=>r.X<first.Right && first.X<r.Right).OrderBy(r=>r.Y).ToArray();
        foreach(var start in new[]{first.Y,work.Y}){
            double y=start;
            foreach(var row in rows){
                if(y+first.H+gap<=row.Y)break;
                y=Math.Max(y,row.Bottom+gap);
            }
            if(y+first.H<=work.Bottom)return new Box(first.X,y,first.W,first.H);
        }
        return null;
    }

    // A pinned answer of w x h beside a window (all device independent
    // pixels): to its right when there is room in the work area, else to its
    // left, else inside the work area's right edge. `below` is the top edge
    // of the cards already there, so cards stack down and stay in the work area.
    public static Box Beside(Box window,Box work,double w,double h,double below,double gap){
        if(window==null || work==null || !window.Valid || !work.Valid || !(w>0) || !(h>0))return null;
        double x;
        if(window.Right+gap+w<=work.Right)x=window.Right+gap;
        else if(window.X-gap-w>=work.X)x=window.X-gap-w;
        else x=work.Right-gap-w;
        x=Math.Max(work.X,x);
        double y=Math.Max(Math.Max(below,window.Y),work.Y);
        if(y+h>work.Bottom)y=Math.Max(work.Y,work.Bottom-h);
        return new Box(x,y,w,h);
    }

    // Where a mark's label of w x h goes (all device independent pixels). It
    // never covers its own target, anything in `avoid` (other marks' targets,
    // rings and labels already placed) or leaves `screen`. Each side (below,
    // above, right, left) offers its first free place, sliding along the edge
    // past what is in the way; the place nearest the target (its gap plus the
    // slide) wins, and on a tie the side earlier in that order. A long slide below (say past a chart to
    // the left of the whole app) loses to a free place just above. Null when no
    // place is free: the mark is then drawn without its label rather than over something.
    public static Box Label(Box target,double w,double h,double gap,Box screen,IList<Box> avoid){
        if(target==null || screen==null || !target.Valid || !screen.Valid || !(w>0) || !(h>0))return null;
        if(w>screen.W || h>screen.H)return null;
        var others=(avoid??new List<Box>()).Where(b=>b!=null && b.Valid).ToList();
        var sides=new[]{
            new{Along=true,Fixed=target.Bottom+gap,Start=target.X},
            new{Along=true,Fixed=target.Y-gap-h,Start=target.X},
            new{Along=false,Fixed=target.Right+gap,Start=target.CenterY-h/2},
            new{Along=false,Fixed=target.X-gap-w,Start=target.CenterY-h/2}};
        double reach=Math.Max(w,h)*2+Math.Max(target.W,target.H);
        Box best=null;
        double bestCost=Double.PositiveInfinity;
        foreach(var side in sides){
            double lo=side.Along?screen.X:screen.Y, hi=side.Along?screen.Right-w:screen.Bottom-h;
            double fixLo=side.Along?screen.Y:screen.X, fixHi=side.Along?screen.Bottom-h:screen.Right-w;
            if(side.Fixed<fixLo || side.Fixed>fixHi)continue;
            double start=Math.Min(Math.Max(side.Start,lo),hi);
            var tries=new List<double>{start};
            foreach(var o in others.Concat(new[]{target})){
                if(side.Along){tries.Add(o.Right+gap);tries.Add(o.X-gap-w);}
                else{tries.Add(o.Bottom+gap);tries.Add(o.Y-gap-h);}
            }
            foreach(var at in tries.Where(t=>t>=lo && t<=hi && Math.Abs(t-start)<=reach).OrderBy(t=>Math.Abs(t-start)).ThenBy(t=>t)){
                var box=side.Along?new Box(at,side.Fixed,w,h):new Box(side.Fixed,at,w,h);
                if(box.Intersects(target) || others.Any(o=>o.Intersects(box)))continue;
                // How far from where it belongs: the gap to the target plus how far it slid
                // along the edge. Strictly nearer only (to a hundredth): a tie keeps the earlier side.
                double cost=Math.Round(Distance(box,target)+Math.Abs(at-side.Start),2);
                if(cost<bestCost){best=box;bestCost=cost;}
                break;
            }
        }
        return best;
    }
    // The shortest distance between two rectangles, 0 when they touch or overlap.
    public static double Distance(Box a,Box b){
        double dx=Math.Max(0,Math.Max(a.X-b.Right,b.X-a.Right)), dy=Math.Max(0,Math.Max(a.Y-b.Bottom,b.Y-a.Bottom));
        return Math.Sqrt(dx*dx+dy*dy);
    }
}
