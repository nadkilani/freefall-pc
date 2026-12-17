using System;
using System.Text;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;

partial class Desktop {
    bool paused;
    string completed="";
    Button barPause;
    void PauseOrResume(){
        if(paused){
            if(Busy)return;
            if(cfg.Vendor==7 && completed.Length>0){
                Stop();Add("Result","The local command already completed.");return;
            }
            Prompt.Text=currentTask;
            ResumeTask();
        }else if(Busy && !cancelled){
            paused=true;StopWorker();
        }
    }
    async void ResumeTask(){
        try{await Run(true);}catch(Exception ex){Add("Issue",ex.Message);}
    }
    void PauseState(){
        string label=paused?"Resume":"Pause";
        PauseTask.Content=label;
        PauseTask.Visibility=Show((paused || Busy) && mode==2);
        PauseTask.IsEnabled=!paused || !Busy;
        if(barPause!=null){
            barPause.Content=label;
            barPause.Visibility=PauseTask.Visibility;
            barPause.IsEnabled=PauseTask.IsEnabled;
        }
        if(paused && !Busy){
            pausedKeys.Start();
            cancelled=failed=finished=false;
            Status.Text="Paused  ·  Screen sharing stopped";
            response="Resume to review the task again from the current screen.";
            Add("Paused",response);
        }
        if(!Busy){
            Clear.IsEnabled=Settings.IsEnabled=Provider.IsEnabled=Options.IsEnabled=Prompt.IsEnabled=Mic.IsEnabled=!paused;
            Go.Background=Ink(paused?"#FFAC98":"#78EBD5");
            if(!paused)SetMode(mode);
        }
        UpdateFloat();
    }
    Window actionReview;
    string challenge;
    void DismissReview(){
        var w=actionReview;
        actionReview=null;challenge=null;reviewing=false;
        if(w!=null)w.Close();
    }
    void Decide(bool allow){
        string id=challenge;
        DismissReview();
        if(id==null || !Busy || cancelled)return;
        try{
            byte[] packet=Encoding.UTF8.GetBytes(json.Serialize(new{id,approve=allow})+"\n");
            worker.StandardInput.BaseStream.Write(packet,0,packet.Length);
            worker.StandardInput.BaseStream.Flush();
        }catch(Exception){Stop();}
    }
    void ReviewAction(string scope,string description,string id,System.Collections.IList region){
        if(actionReview!=null){Stop();return;}
        Silence();ClearMark();reviewing=true;challenge=id;
        var w=actionReview=new Window{Title="Review one action",Width=398,SizeToContent=SizeToContent.Height,
            Topmost=true,ResizeMode=ResizeMode.NoResize,Background=Ink("#151A20"),Foreground=Brushes.White,
            FontSize=14,WindowStartupLocation=WindowStartupLocation.CenterScreen};
        var stack=new StackPanel{Margin=new Thickness(20)};
        stack.Children.Add(Label("Review one action",21,"#FFFFFF"));
        stack.Children.Add(new TextBlock{Text=scope,Foreground=Ink("#78EBD5"),Margin=new Thickness(0,8,0,12),TextWrapping=TextWrapping.Wrap});
        stack.Children.Add(new ScrollViewer{MaxHeight=210,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,
            Content=new TextBlock{Text=description,TextWrapping=TextWrapping.Wrap}});
        stack.Children.Add(new TextBlock{Text="Check the destination and contents in the app. This request expires in 45 seconds.",
            Foreground=Ink("#AFBEC7"),TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,14,0,14)});
        var buttons=new StackPanel{Orientation=Orientation.Horizontal,HorizontalAlignment=HorizontalAlignment.Right};
        var stop=Tool("Stop task","Stop task",Stop,false);stop.Foreground=Ink("#FFAC98");
        var no=Tool("Decline","Decline",delegate{Decide(false);},false);no.Foreground=Brushes.White;
        var yes=Tool("Allow once","Allow once",delegate{Decide(true);},false);
        yes.Background=Ink("#78EBD5");yes.Margin=new Thickness(10,0,0,0);
        buttons.Children.Add(stop);buttons.Children.Add(no);buttons.Children.Add(yes);
        stack.Children.Add(buttons);w.Content=stack;
        w.Loaded+=delegate{
            no.Focus();
            var area=SystemParameters.WorkArea;
            var transform=PresentationSource.FromVisual(w).CompositionTarget.TransformFromDevice;
            Point left=transform.Transform(new Point(Convert.ToDouble(region[0]),Convert.ToDouble(region[1])));
            Point right=transform.Transform(new Point(Convert.ToDouble(region[0])+Convert.ToDouble(region[2]),0));
            if(left.X>=area.Left && right.X<=area.Right){
                w.Left=right.X+10+w.Width<area.Right?right.X+10:Math.Max(area.Left,left.X-w.Width-10);
                w.Top=Math.Max(area.Top,Math.Min(left.Y,area.Bottom-w.ActualHeight));
            }
        };
        w.PreviewKeyDown+=(s,e)=>{if(e.Key==System.Windows.Input.Key.Escape){e.Handled=true;Decide(false);}};
        w.Closed+=delegate{if(actionReview==w){actionReview=null;Decide(false);}};
        w.Show();
    }
}
