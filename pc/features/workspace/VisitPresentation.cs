using System;
using System.Diagnostics;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Threading;
using Microsoft.Win32;

sealed partial class VisitPreview {
    Button present;

    // The presentation has its own visual tree and only receives the approved
    // text and totals. Never reparent the editor or mirror the desktop.
    public void AddPresentation(Func<Window> create){
        present=Ui.Secondary("Present chart","Open a local presentation window",delegate{
            if(stage!=Stage.Added)return;
            var window=create();
            new Presentation(window,Enumerable.Range(0,VisitWeek.Days).Select(week.Total).ToArray(),caption.Text);
            window.ShowDialog();
        });
        present.Visibility=Visibility.Collapsed;
        Children.Add(present);
    }

    sealed class Presentation {
        readonly Window window;
        readonly int[] totals;
        readonly string caption;
        readonly Stopwatch elapsed=new Stopwatch();
        readonly DispatcherTimer clock=new DispatcherTimer(DispatcherPriority.Normal);
        readonly TextBlock status=Ui.FactLine();
        readonly StackPanel body=new StackPanel();
        readonly Button start,hide,close;
        public Presentation(Window target,int[] values,string text){
            window=target;totals=values;caption=text;
            var layout=new DockPanel{Margin=Theme.WindowPad};
            window.Content=layout;
            start=Ui.Primary("Show for one minute","Show the chart and caption for one minute",Begin);
            hide=Ui.Primary("Hide now","Clear the presentation",Clear);
            close=Ui.Secondary("Close","Close the presentation",window.Close);
            var commands=new WrapPanel{Children={start,hide,close},Margin=Theme.Above};
            DockPanel.SetDock(commands,Dock.Bottom);layout.Children.Add(commands);
            DockPanel.SetDock(status,Dock.Top);layout.Children.Add(status);
            layout.Children.Add(new ScrollViewer{Content=body,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
            hide.Visibility=Visibility.Collapsed;
            status.Text="This window will show the seven daily totals and the caption, including the school counts it mentions. No screen sharing starts here.";
            clock.Interval=TimeSpan.FromMilliseconds(250);
            clock.Tick+=delegate{Tick(elapsed.Elapsed);};
            window.KeyDown+=(s,e)=>{
                if(e.Key!=Key.Escape)return;
                e.Handled=true;
                if(e.IsRepeat)return;
                if(elapsed.IsRunning)Clear();else window.Close();
            };
            window.Deactivated+=delegate{Clear();};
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
            body.Children.Add(Ui.Text("Gallery visits",Theme.SayLarge,Token.Ink));
            var plot=new Canvas{Height=Theme.FeedMinHeight,Margin=Theme.Below};
            plot.SizeChanged+=delegate{DrawPlot(plot,totals,-1,null);};
            body.Children.Add(plot);
            body.Children.Add(Ui.Note(caption));
            for(int i=0;i<totals.Length;i++)body.Children.Add(Ui.Row(VisitWeek.Day(i),totals[i].ToString("N0")));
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
    public static void CheckPresentation(){
        var window=new Window();
        try{
            var view=new Presentation(window,new int[VisitWeek.Days],"sample");
            if(view.Showing)throw new Exception("Premature presentation");
            view.Begin();
            view.Tick(TimeSpan.FromSeconds(59));
            if(!view.Showing)throw new Exception("Missing presentation");
            view.Tick(TimeSpan.FromSeconds(60));
            view.Begin();
            if(view.Showing)throw new Exception("Expired presentation");
        }finally{window.Close();}
    }
}

partial class Desktop {
    Task Check_VisitPresentation(){
        VisitPreview.CheckPresentation();
        return Task.FromResult(0);
    }
}
