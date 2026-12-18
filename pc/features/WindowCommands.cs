using System;
using System.Diagnostics;
using System.Collections.Generic;
using System.Linq;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows.Forms;

sealed class WindowCommands {
    [StructLayout(LayoutKind.Sequential)]
    struct Bounds { public int Left,Top,Right,Bottom; }
    [DllImport("user32.dll")]static extern bool GetWindowRect(IntPtr window,out Bounds bounds);
    [DllImport("user32.dll")]static extern bool SetWindowPos(IntPtr window,IntPtr after,int x,int y,int w,int h,uint flags);
    [DllImport("user32.dll")]static extern bool IsZoomed(IntPtr window);
    [DllImport("user32.dll")]static extern bool IsIconic(IntPtr window);
    [DllImport("user32.dll")]static extern uint GetWindowThreadProcessId(IntPtr window,out int pid);
    internal static string Parse(string request){
        if(String.IsNullOrWhiteSpace(request))return null;
        var text=Regex.Replace(request.Trim(),@" +"," ");
        const string window=@"(?:this |the )?(?:window|app)";
        const string location=@"(?:(?:to |on |in )(?:the )?|the )?";
        const string side=@"(?:(?<side>left|right)(?: half)?|(?<side>(?:top|bottom)[ -](?:left|right))(?: corner)?|centre|center)";
        var m=Regex.Match(text,@"\A(?:(?:snap|move|put) "+window+" "+location+side+
            @"|(?:center|centre) "+window+@"|(?<undo>undo) (?:the )?(?:last )?window move)[.!]?\z",
            RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
        if(!m.Success)return null;
        if(m.Groups["undo"].Success)return "undo";
        return m.Groups["side"].Success?m.Groups["side"].Value.ToLowerInvariant().Replace('-',' '):"center";
    }
    internal static Rectangle Layout(Rectangle screen,string side){
        if(side=="center")return new Rectangle(screen.X+screen.Width/8,screen.Y+screen.Height/8,screen.Width*3/4,screen.Height*3/4);
        int half=screen.Width/2,middle=screen.Height/2;
        bool left=side=="left" || side=="top left" || side=="bottom left";
        bool right=side=="right" || side=="top right" || side=="bottom right";
        if(!left && !right)throw new ArgumentException();
        bool bottom=side.StartsWith("bottom"),top=side.StartsWith("top");
        return new Rectangle(screen.X+(left?0:half),screen.Y+(bottom?middle:0),
            left?half:screen.Width-half,top?middle:bottom?screen.Height-middle:screen.Height);
    }
    internal static Rectangle Fit(Rectangle area,Rectangle actual){
        // An app can enlarge a requested rectangle to enforce its minimum size.
        // Keep the title bar reachable even if that minimum exceeds the display.
        return new Rectangle(Math.Max(area.Left,Math.Min(actual.X,area.Right-actual.Width)),
            Math.Max(area.Top,Math.Min(actual.Y,area.Bottom-actual.Height)),actual.Width,actual.Height);
    }
    static Rectangle Read(IntPtr h,int id){
        int pid;Bounds r;
        if(h==IntPtr.Zero || GetWindowThreadProcessId(h,out pid)==0 || pid!=id || IsZoomed(h) || IsIconic(h) || !GetWindowRect(h,out r))
            throw new InvalidOperationException();
        return Rectangle.FromLTRB(r.Left,r.Top,r.Right,r.Bottom);
    }
    // Keep a short in-memory history. Moving another window must not erase this one's undo.
    sealed class Placement {
        public string Identity;
        public IntPtr Handle;
        public Rectangle Before,After;
    }
    readonly List<Placement> moves=new List<Placement>();
    internal async Task<string> Move(string target,string side){
        int pid=Int32.Parse(target.Split('-')[0]);
        using(var p=Process.GetProcessById(pid)){
            if(p.Id+"-"+p.StartTime.ToFileTimeUtc()!=target)throw new InvalidOperationException();
            IntPtr h=p.MainWindowHandle;
            var rect=Read(h,pid);
            bool undo=side=="undo";
            var previous=moves.LastOrDefault(m=>m.Identity==target && m.Handle==h);
            if(previous!=null && previous.After!=rect){
                moves.RemoveAll(m=>m.Identity==target && m.Handle==h);
                previous=null;
            }
            if(undo && previous==null)return "No matching move to undo. The window may have changed.";
            var area=Screen.FromHandle(h).WorkingArea;
            var dest=undo?previous.Before:Layout(area,side);
            if(!undo && rect==dest)return "The window is already in that position.";
            if(!Screen.AllScreens.Any(s=>s.WorkingArea.IntersectsWith(dest)))return "The earlier display is unavailable.";
            if(p.HasExited || Read(h,pid)!=rect ||
                !SetWindowPos(h,IntPtr.Zero,dest.X,dest.Y,dest.Width,dest.Height,0x4000|0x14))throw new InvalidOperationException();
            var actual=rect;
            for(int attempt=0;attempt<12;attempt++){
                await Task.Delay(35);
                actual=Read(h,pid);
                if(actual==dest)break;
            }
            if(actual==rect)return "The window did not move.";
            if(!undo && actual.Location==dest.Location && !area.Contains(actual)){
                var fit=Fit(area,actual);
                // Mixed DPI moves can round an edge outwards by a device pixel.
                if(fit.X<actual.X && fit.X>area.Left)fit.X--;
                if(fit.Y<actual.Y && fit.Y>area.Top)fit.Y--;
                if(!p.HasExited && Read(h,pid)==actual && Screen.FromHandle(h).WorkingArea==area &&
                    SetWindowPos(h,IntPtr.Zero,fit.X,fit.Y,0,0,0x4000|0x15)){
                    for(int i=0;i<12;i++){
                        await Task.Delay(35);
                        actual=Read(h,pid);
                        if(actual==fit)break;
                    }
                }
                if(actual==rect)return "The app could not fit in that space. Its position is unchanged.";
            }
            if(undo){
                if(actual==dest){moves.Remove(previous);return "Restored the previous window position.";}
                previous.After=actual;
            }else{
                moves.Add(new Placement{Identity=target,Handle=h,Before=rect,After=actual});
                if(moves.Count>12)moves.RemoveAt(0);
                if(actual==dest)return "Moved to the "+side+". Say “undo window move” to restore it.";
            }
            return "The app adjusted the size or position. Say “undo window move” to try the earlier position.";
        }
    }
}
partial class Desktop {
    readonly WindowCommands windowCommands=new WindowCommands();
    bool arranging;
    async Task ArrangeSelected(RunPlan plan){
        lastError=response="";
        cancelled=failed=finished=false;
        if(arranging || !InstanceAlive(plan.Identity)){Add("Issue","Choose a running app first.");return;}
        if(plan.Mode!=2){Add("Result","Only Background can move the selected window. Nothing changed.");return;}
        arranging=true;
        try{
            Prompt.Clear();
            string result=await windowCommands.Move(plan.Identity,WindowCommands.Parse(plan.Task));
            if(!closing)Add("Result",result);
        }catch(Exception){if(!closing)Add("Issue","Choose an open window that is neither minimized nor maximized.");}
        finally{arranging=false;}
    }
    Task Check_WindowCommands(){
        var screen=new Rectangle(-1501,20,1501,900);
        var right=WindowCommands.Layout(screen,"right");
        if(WindowCommands.Layout(screen,"left").Right!=right.Left || right.Right!=0 ||
           WindowCommands.Parse("Move the window to the left")!="left" || WindowCommands.Parse("snap window left and close it")!=null)
            throw new Exception("Window layout");
        var area=new Rectangle(-1501,-901,1501,901);
        var top=WindowCommands.Layout(area,"top left");
        var opposite=WindowCommands.Layout(area,"bottom right");
        var fit=WindowCommands.Fit(area,new Rectangle(opposite.X,opposite.Y,1000,600));
        if(fit.Right!=area.Right || fit.Bottom!=area.Bottom || !area.Contains(fit))throw new Exception("Window fit");
        if(top.Right!=opposite.Left || top.Bottom!=opposite.Top || opposite.Right!=0 || opposite.Bottom!=0 ||
            WindowCommands.Parse("Move this window to the top-right corner.")!="top right" ||
            WindowCommands.Parse("Put the app in the centre")!="center" ||
            WindowCommands.Parse("undo the last window move")!="undo" ||
            WindowCommands.Parse("move window bottom left then close")!=null ||
            WindowCommands.Parse("snap window left\nclick")!=null)throw new Exception("Window corners");
        return Task.FromResult(0);
    }
}
