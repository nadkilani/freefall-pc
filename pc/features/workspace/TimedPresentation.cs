using System;
using System.Diagnostics;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Threading;
using Microsoft.Win32;

abstract class TimedPresentation {
    protected abstract void Render(StackPanel body);
    readonly Window window;
    readonly Stopwatch elapsed=new Stopwatch();
    readonly DispatcherTimer clock=new DispatcherTimer(DispatcherPriority.Normal);
    readonly TextBlock status=Ui.FactLine();
    readonly StackPanel body=new StackPanel();
    readonly Button start,hide,close;
    protected TimedPresentation(Window target,string disclosure,string action){
        window=target;
        var layout=new DockPanel{Margin=Theme.WindowPad};
        window.Content=layout;
        start=Ui.Primary("Show for one minute",action,Begin);
        hide=Ui.Primary("Hide now","Clear the presentation",Clear);
        close=Ui.Secondary("Close","Close the presentation",window.Close);
        var commands=new WrapPanel{Children={start,hide,close},Margin=Theme.Above};
        DockPanel.SetDock(commands,Dock.Bottom);layout.Children.Add(commands);
        DockPanel.SetDock(status,Dock.Top);layout.Children.Add(status);
        layout.Children.Add(new ScrollViewer{Content=body,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
        hide.Visibility=Visibility.Collapsed;
        status.Text=disclosure;
        clock.Interval=TimeSpan.FromMilliseconds(250);
        clock.Tick+=delegate{Tick(elapsed.Elapsed);};
        window.KeyDown+=(s,e)=>{
            if(e.Key!=Key.Escape)return;
            e.Handled=true;
            if(e.IsRepeat)return;
            if(elapsed.IsRunning)Clear();else window.Close();
        };
        window.Deactivated+=delegate{Clear();};
        // Moving a live window could reveal it on a different display.
        window.LocationChanged+=delegate{Clear();};
        window.Closing+=(s,e)=>{
            if(!elapsed.IsRunning)return;
            e.Cancel=true;
            Clear();
        };
        window.Closed+=delegate{Clear();};
    }
    void Changed(object sender,EventArgs e){
        window.Dispatcher.BeginInvoke(new Action(Clear),DispatcherPriority.Send);
    }
    public void Begin(){
        if(elapsed.IsRunning || start.Visibility!=Visibility.Visible)return;
        try{
            SystemEvents.DisplaySettingsChanged+=Changed;
            SystemEvents.SessionSwitch+=Changed;
            SystemEvents.PowerModeChanged+=Changed;
        }catch(Exception){
            Unsubscribe();
            status.Text="Could not monitor display changes. Keep this window private.";
            return;
        }
        start.Visibility=close.Visibility=Visibility.Collapsed;
        hide.Visibility=Visibility.Visible;
        Render(body);
        elapsed.Start();Tick(TimeSpan.Zero);clock.Start();hide.Focus();
    }
    void Unsubscribe(){
        SystemEvents.DisplaySettingsChanged-=Changed;
        SystemEvents.SessionSwitch-=Changed;
        SystemEvents.PowerModeChanged-=Changed;
    }
    public void Tick(TimeSpan duration){
        if(!elapsed.IsRunning)return;
        int remaining=60-(int)duration.TotalSeconds;
        if(remaining<=0)Clear();
        else status.Text="Visible for "+remaining+" s. Press Esc to hide.";
    }
    void Clear(){
        if(!elapsed.IsRunning)return;
        elapsed.Stop();clock.Stop();
        body.Children.Clear();
        hide.Visibility=Visibility.Collapsed;
        close.Visibility=Visibility.Visible;
        status.Text="Presentation cleared. End any screen sharing before closing.";
        Unsubscribe();
    }
    public bool Showing {get{return body.Children.Count!=0;}}
}
