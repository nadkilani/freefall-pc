using System;
using System.Diagnostics;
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
        var m=Regex.Match(request.Trim(),@"\A(?:(?:snap|move|put) (?:this |the )?(?:window|app) (?:to |on )?(?:the )?(left|right)(?: half)?|center (?:this |the )?(?:window|app)|undo window move)[.!]?\z",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
        if(!m.Success)return null;
        return m.Groups[1].Success?m.Groups[1].Value.ToLowerInvariant():request.Trim().StartsWith("undo",StringComparison.OrdinalIgnoreCase)?"undo":"center";
    }
    internal static Rectangle Layout(Rectangle screen,string side){
        int half=screen.Width/2;
        if(side=="center")return new Rectangle(screen.X+screen.Width/8,screen.Y+screen.Height/8,screen.Width*3/4,screen.Height*3/4);
        return new Rectangle(screen.X+(side=="left"?0:half),screen.Y,side=="left"?half:screen.Width-half,screen.Height);
    }
    static Rectangle Read(IntPtr h,int id){
        int pid;Bounds r;
        if(h==IntPtr.Zero || GetWindowThreadProcessId(h,out pid)==0 || pid!=id || IsZoomed(h) || IsIconic(h) || !GetWindowRect(h,out r))
            throw new InvalidOperationException();
        return Rectangle.FromLTRB(r.Left,r.Top,r.Right,r.Bottom);
    }
    string identity;
    IntPtr last;
    Rectangle before,after;
    internal async Task<string> Move(string target,string side){
        int pid=Int32.Parse(target.Split('-')[0]);
        using(var p=Process.GetProcessById(pid)){
            if(p.Id+"-"+p.StartTime.ToFileTimeUtc()!=target)throw new InvalidOperationException();
            IntPtr h=p.MainWindowHandle;
            var rect=Read(h,pid);
            bool undo=side=="undo";
            if(undo && (target!=identity || last!=h || rect!=after))return "No matching move to undo. The window may have changed.";
            var dest=undo?before:Layout(Screen.FromHandle(h).WorkingArea,side);
            if(!undo && rect==dest)return "The window is already in that position.";
            if(!Screen.AllScreens.Any(s=>s.WorkingArea.IntersectsWith(dest)))return "The earlier display is unavailable.";
            if(p.HasExited || Read(h,pid)!=rect ||
                !SetWindowPos(h,IntPtr.Zero,dest.X,dest.Y,dest.Width,dest.Height,0x4000|0x14))throw new InvalidOperationException();
            for(int attempt=0;attempt<12;attempt++){
                await Task.Delay(35);
                if(Read(h,pid)==dest){
                    if(undo)identity=null;
                    else{last=h;before=rect;after=dest;identity=target;}
                    return undo?"Restored the previous window position.":"Window position verified. Say “undo window move” to restore it.";
                }
            }
            var actual=Read(h,pid);
            if(actual!=rect){
                if(!undo){last=h;before=rect;identity=target;}
                after=actual;
                return "The app adjusted the size or position. Say “undo window move” to try the earlier position.";
            }
            return "The window did not move.";
        }
    }
}
partial class Desktop {
    readonly WindowCommands windowCommands=new WindowCommands();
    bool arranging;
    async Task ArrangeSelected(RunPlan plan){
        lastError=response=answer="";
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
        return Task.FromResult(0);
    }
}
