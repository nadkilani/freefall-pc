using System;
using System.Diagnostics;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using Forms = System.Windows.Forms;

// Displays (#23): the app list shows each app's window title and, on a desk
// with more than one display, which display it is on, so two windows of one
// program can be told apart without guessing process numbers. Titles are for
// the list only: the task is still bound to the process the person picked
// (its process number and start time), titles never reach the worker, the
// model or a log, and the list's own separator cannot appear in one
// (DisplayLayout.Title).
//
// The companion docks at the top-left, top-centre or top-right of any
// display: drag it there. Until it is dragged, it docks on the display of
// the shared app. It moves to the primary display when its display is
// unplugged, and docks again when the layout or scaling changes. During
// Live and Drive it sits in the bottom-right corner of that display, above
// the taskbar (DisplayLayout.Corner), out of the way of the app being used.
partial class Desktop {
    string dockScreen;   // the display the companion was dragged to, by device name; null: follow the app

    void Init_Displays(){
        AddAppTag(delegate(Process p){
            var screens=Forms.Screen.AllScreens;
            int display=0;
            if(screens.Length>1 && p.MainWindowHandle!=IntPtr.Zero){
                var on=Forms.Screen.FromHandle(p.MainWindowHandle);
                int at=Array.FindIndex(screens,s=>s.DeviceName==on.DeviceName);
                if(at>=0)display=DisplayLayout.Numbers(Areas(screens,false),Primary(screens))[at];
            }
            return DisplayLayout.Tag(p.MainWindowTitle,display,screens.Length);
        });
        EventHandler moved=delegate{
            if(win==null)return;
            win.Dispatcher.BeginInvoke(new Action(delegate{if(bubble!=null && bubble.IsVisible)PositionBar();}));
        };
        Microsoft.Win32.SystemEvents.DisplaySettingsChanged+=moved;
        ScopeChanged+=delegate{if(dockScreen==null && bubble!=null && bubble.IsVisible)PositionBar();};
        AppClosing+=delegate{Microsoft.Win32.SystemEvents.DisplaySettingsChanged-=moved;};
    }

    static ScreenArea[] Areas(Forms.Screen[] screens,bool work){
        return screens.Select(s=>{var r=work?s.WorkingArea:s.Bounds;return new ScreenArea(r.X,r.Y,r.Width,r.Height);}).ToArray();
    }
    static int Primary(Forms.Screen[] screens){return Math.Max(0,Array.FindIndex(screens,s=>s.Primary));}
    // Screen pixels as this process sees them per device independent pixel: the
    // app is system DPI aware, so this is one number for every display.
    static double SystemScale(){
        double dip=SystemParameters.PrimaryScreenWidth, px=Forms.Screen.PrimaryScreen.Bounds.Width;
        return dip>0 && px>0?px/dip:1;
    }
    // The display of the shared app, or -1 for the primary screen or an app with no window.
    int TargetScreen(Forms.Screen[] screens){
        try{
            if(Scope.SelectedIndex<=0)return -1;
            int pid=Int32.Parse(identities[Scope.SelectedIndex].Split('-')[0]);
            using(var p=Process.GetProcessById(pid)){
                if(p.MainWindowHandle==IntPtr.Zero)return -1;
                var on=Forms.Screen.FromHandle(p.MainWindowHandle);
                return Array.FindIndex(screens,s=>s.DeviceName==on.DeviceName);
            }
        }catch{return -1;}
    }
    // Where the companion goes now, in device independent pixels.
    Point DockAt(double width,double height){
        var screens=Forms.Screen.AllScreens;
        int i=DisplayLayout.DockScreen(screens.Select(s=>s.DeviceName).ToArray(),dockScreen,TargetScreen(screens),Primary(screens));
        var work=DisplayLayout.ToDip(Areas(screens,true)[i],SystemScale());
        // While Live or Drive acts: the bottom-right corner, clear of title bars and tab strips (features/Live.cs).
        var at=barAside?DisplayLayout.Corner(work,width,Math.Max(1,height)):DisplayLayout.Dock(work,width,Math.Max(1,height),dock);
        if(at==null){var area=SystemParameters.WorkArea;return new Point(area.Left+(area.Width-width)*dock/2,area.Top+DisplayLayout.DockGap);}
        return new Point(at.X,at.Y);
    }
    // The companion was dropped: dock on the display under its centre, in the nearest third.
    void DockDropped(){
        double scale=SystemScale();
        var center=new System.Drawing.Point((int)((bubble.Left+bubble.ActualWidth/2)*scale),(int)((bubble.Top+bubble.ActualHeight/2)*scale));
        var on=Forms.Screen.FromPoint(center);
        dockScreen=on.DeviceName;
        var work=DisplayLayout.ToDip(new ScreenArea(on.WorkingArea.X,on.WorkingArea.Y,on.WorkingArea.Width,on.WorkingArea.Height),scale);
        dock=DisplayLayout.Third(work,bubble.Left+bubble.ActualWidth/2);
    }

    async Task Check_Displays(){
        var screens=Forms.Screen.AllScreens;
        var numbers=DisplayLayout.Numbers(Areas(screens,false),Primary(screens));
        if(numbers[Primary(screens)]!=1)throw new Exception("The primary display is not display 1");
        if(numbers.Distinct().Count()!=screens.Length || numbers.Any(n=>n<1))throw new Exception("Display numbers are not one each");
        string saved=dockScreen;
        try{
            dockScreen=@"\\.\NO-SUCH-DISPLAY";
            var at=DockAt(Theme.CompanionWidth,60);
            var area=SystemParameters.WorkArea;
            if(Math.Abs(at.Y-(area.Top+DisplayLayout.DockGap))>2 && Scope.SelectedIndex<=0)
                throw new Exception("An unplugged display did not fall back to the primary display");
        }finally{dockScreen=saved;}
        if(DisplayLayout.Title("a   \u00B7   1   \u00B7   b").Contains("   \u00B7   "))throw new Exception("A title can forge the app list");
        await Task.Yield();
    }
}
