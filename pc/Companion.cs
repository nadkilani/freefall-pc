using System;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Shapes;
using System.Windows.Threading;
using System.Threading.Tasks;
using System.Runtime.InteropServices;

partial class Desktop {
    [DllImport("user32.dll")] static extern bool SetWindowDisplayAffinity(IntPtr hwnd, uint affinity);
    bool Floating {get{return bubble!=null && bubble.IsVisible;}}
    bool expanded, reviewing, syncing, replacing;
    string summon="", currentTask="", response="", lastError="";
    TextBox draft;
    TextBlock launcher, caption, result, watermark, scopeName;
    StackPanel orbStack, panel;
    Button listen, submit, halt, actionMode, target;
    Border card;
    DispatcherTimer animation;
    volatile int audioLevel;
    double phase;
    Button chevron;
    readonly Path[] lobes=new Path[4];
    Point dragStart;
    int dock=1;

    Button Tool(string glyph,string tip,Action click,bool symbol=true){
        var b=new Button{Style=(Style)win.FindResource(typeof(Button)),Content=glyph,ToolTip=tip,
            Background=Brushes.Transparent,Foreground=Ink("#222B37"),FontSize=symbol?15:13,
            Padding=new Thickness(8,7,8,7),FontFamily=new FontFamily(symbol?"Segoe MDL2 Assets":"Segoe UI")};
        System.Windows.Automation.AutomationProperties.SetName(b,tip);
        b.Click+=delegate{click();};
        return b;
    }
    static TextBlock Label(string text,int size,string color){
        return new TextBlock{Text=text,FontSize=size,Foreground=Ink(color),VerticalAlignment=VerticalAlignment.Center,
            TextTrimming=TextTrimming.CharacterEllipsis};
    }
    void CreateCompanion(){
        bubble=new Window{Title="Jump Master companion",Width=480,SizeToContent=SizeToContent.Height,
            WindowStyle=WindowStyle.None,ResizeMode=ResizeMode.NoResize,AllowsTransparency=true,
            Background=null,Topmost=true,ShowInTaskbar=true,FontFamily=new FontFamily("Segoe UI")};
        bubble.SourceInitialized+=delegate{if(!Demo)SetWindowDisplayAffinity(new WindowInteropHelper(bubble).Handle,0x11);};
        orbStack=new StackPanel{HorizontalAlignment=HorizontalAlignment.Center,Margin=new Thickness(12,4,12,16)};
        bubble.Content=orbStack;
        var orb=new Canvas{Width=62,Height=56,Background=Brushes.Transparent,HorizontalAlignment=HorizontalAlignment.Center,
            Cursor=Cursors.Hand,ToolTip="Click to expand or collapse. Drag to a top corner."};
        var glow=new Ellipse{Width=56,Height=50,Fill=Ink("#579EF7FF"),
            Effect=new System.Windows.Media.Effects.BlurEffect{Radius=10}};
        Canvas.SetLeft(glow,3);Canvas.SetTop(glow,4);orb.Children.Add(glow);
        for(int j=0;j<4;j++){
            var fill=new RadialGradientBrush{GradientOrigin=new Point(.26,.14),Center=new Point(.45,.4),RadiusX=.7,RadiusY=.7};
            fill.GradientStops.Add(new GradientStop(Ink(j==0?"#ECFFFF":"#A3FFFFFF").Color,0));
            fill.GradientStops.Add(new GradientStop(Ink(j==0?"#65E3FF":"#8816CCFA").Color,.5));
            fill.GradientStops.Add(new GradientStop(Ink(j==0?"#1170E7":"#AC0545D7").Color,1));
            lobes[j]=new Path{Fill=fill,Stroke=Ink("#85EEFFFF"),StrokeThickness=.8};
            orb.Children.Add(lobes[j]);
        }
        orbStack.Children.Add(orb);
        orb.MouseLeftButtonDown+=(s,e)=>{dragStart=System.Windows.Forms.Cursor.Position.ToPoint();orb.CaptureMouse();};
        orb.MouseMove+=(s,e)=>{
            if(!orb.IsMouseCaptured || e.LeftButton!=MouseButtonState.Pressed)return;
            var p=System.Windows.Forms.Cursor.Position.ToPoint();
            if((p-dragStart).Length<6)return;
            orb.ReleaseMouseCapture();bubble.DragMove();
            var area=SystemParameters.WorkArea;
            dock=Math.Max(0,Math.Min(2,(int)((bubble.Left+bubble.ActualWidth/2-area.Left)/area.Width*3)));
            PositionBar();
        };
        orb.MouseLeftButtonUp+=delegate{if(orb.IsMouseCaptured){orb.ReleaseMouseCapture();Expand(!expanded);}};
        card=new Border{CornerRadius=new CornerRadius(19),Background=Ink("#F6F7FAFE"),BorderBrush=Ink("#FAFFFFFF"),
            BorderThickness=new Thickness(1),HorizontalAlignment=HorizontalAlignment.Center,
            Effect=new System.Windows.Media.Effects.DropShadowEffect{BlurRadius=14,ShadowDepth=3,Opacity=.23}};
        orbStack.Children.Add(card);
        var body=new StackPanel(); card.Child=body;
        var cap=new StackPanel{Orientation=Orientation.Horizontal,HorizontalAlignment=HorizontalAlignment.Center,Margin=new Thickness(6,2,6,2)};
        caption=Label("Ready",13,"#101923");caption.MaxWidth=303;caption.Margin=new Thickness(8,0,4,0);caption.FontWeight=FontWeights.SemiBold;
        caption.Cursor=Cursors.Hand;caption.MouseLeftButtonUp+=delegate{Expand(!expanded);};cap.Children.Add(caption);
        halt=Tool("■","Stop task",delegate{Stop();},false);
        halt.Background=Ink("#161B22");halt.Foreground=Brushes.White;halt.FontSize=11;halt.Padding=new Thickness(6,3,6,4);
        barPause=Tool("Pause","Pause or resume task",PauseOrResume,false);
        barPause.Padding=new Thickness(5,2,5,2);cap.Children.Add(barPause);
        cap.Children.Add(halt);VoiceSetup(cap);
        chevron=Tool("\uE70D","Expand or collapse",delegate{Expand(!expanded);});cap.Children.Add(chevron);
        cap.Children.Add(Tool("\uE711","Minimize to tray",HideCompanion));
        body.Children.Add(cap);
        panel=new StackPanel{Margin=new Thickness(13,2,13,11),Width=402};body.Children.Add(panel);
        result=Label("",14,"#253446");result.TextWrapping=TextWrapping.Wrap;result.MaxHeight=104;
        result.Margin=new Thickness(6,3,6,10);result.Cursor=Cursors.Hand;result.ToolTip="Open the full activity view";
        result.MouseLeftButtonUp+=delegate{Restore();};panel.Children.Add(result);
        var editor=new DockPanel();
        listen=Tool("\uE720","Toggle microphone (Ctrl+D)",ToggleTalk);
        submit=Tool("\uE74A","Send request (Enter)",async delegate{await SubmitBar();});
        submit.Background=Ink("#142333");submit.Foreground=Brushes.White;
        foreach(var b in new[]{submit,listen}){DockPanel.SetDock(b,Dock.Right);b.Margin=new Thickness(2);editor.Children.Add(b);}
        var input=new Grid();editor.Children.Add(input);
        draft=new TextBox{Background=Brushes.Transparent,BorderThickness=new Thickness(0),FontSize=16,Foreground=Ink("#121C2C"),
            CaretBrush=Ink("#006899"),Padding=new Thickness(7),VerticalContentAlignment=VerticalAlignment.Center,
            TextWrapping=TextWrapping.Wrap,MaxHeight=103,MaxLength=3000,VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
        System.Windows.Automation.AutomationProperties.SetName(draft,"Ask Jump Master");
        watermark=Label("Ask Jump Master…",16,"#657184");watermark.Margin=new Thickness(10,0,0,0);watermark.IsHitTestVisible=false;
        input.Children.Add(draft);input.Children.Add(watermark);
        draft.TextChanged+=delegate{
            watermark.Visibility=Show(draft.Text.Length==0);
            if(syncing)return;
            Prompt.Text=draft.Text;
        };
        var shell=new Border{Background=Brushes.White,CornerRadius=new CornerRadius(12),Child=editor,Padding=new Thickness(4),
            BorderBrush=Ink("#DCE4EF"),BorderThickness=new Thickness(1)};
        panel.Children.Add(shell);
        var options=new DockPanel{Margin=new Thickness(0,6,0,0)};
        var home=Tool("\uE8A7","Open Jump Master",Restore);
        DockPanel.SetDock(home,Dock.Right);options.Children.Add(home);
        var clear=Tool("\uE710","New conversation",delegate{if(!Busy){NewChat();Expand(true);}});
        DockPanel.SetDock(clear,Dock.Right);options.Children.Add(clear);
        actionMode=Tool("Dry run","Choose how Jump Master helps",ChooseMode,false);options.Children.Add(actionMode);
        target=Tool("Screen","Choose sharing scope",ChooseTarget,false);target.MaxWidth=182;options.Children.Add(target);
        scopeName=Label("",12,"#586574");options.Children.Add(scopeName);
        panel.Children.Add(options);
        launcher=Label("",11,"#607286");launcher.HorizontalAlignment=HorizontalAlignment.Center;
        launcher.Text=summon==""?"Use tray to open":"Open with "+summon;
        launcher.Margin=new Thickness(0,2,0,0);panel.Children.Add(launcher);
        bubble.PreviewKeyDown+=async(s,e)=>{
            if(e.Key==Key.D && Keyboard.Modifiers==ModifierKeys.Control){e.Handled=true;if(!e.IsRepeat)ToggleTalk();}
            if(e.Key==Key.Enter && draft.IsKeyboardFocusWithin){e.Handled=true;if(!e.IsRepeat)await SubmitBar();}
            if(e.Key==Key.Escape){
                e.Handled=true;
                if(!e.IsRepeat)EscapeCompanion(draft.IsKeyboardFocusWithin);
            }
        };
        bubble.Closing+=(s,e)=>{if(!closing){e.Cancel=true;HideCompanion();}};
        animation=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(50)};
        animation.Tick+=delegate{PaintOrb();};
        bubble.IsVisibleChanged+=delegate{if(Floating && SystemParameters.ClientAreaAnimation)animation.Start();else animation.Stop();};
        PaintOrb();
    }
    void PaintOrb(){
        phase+=Busy?.15:.054;
        for(int j=0;j<4;j++){
            var blob=new StreamGeometry();
            using(var path=blob.Open()){
                for(int k=0;k<64;k++){
                    double a=k*Math.PI/32, t=phase*(j%2==0?1:-1)+j*1.7;
                    double r=21-j*1.25+2.5*Math.Sin(3*a+t)+1.5*Math.Sin(5*a-2*t)+Math.Sin(t*.8);
                    if(recording)r+=Math.Min(4,audioLevel*.09);
                    var pt=new Point(31+r*Math.Cos(a),28+r*Math.Sin(a));
                    if(k==0)path.BeginFigure(pt,true,true);else path.LineTo(pt,true,true);
                }
            }
            blob.Freeze();lobes[j].Data=blob;
        }
    }
    void PositionBar(){
        var area=SystemParameters.WorkArea;
        bubble.Top=area.Top+6;
        bubble.Left=area.Left+(area.Width-bubble.Width)*dock/2;
    }
    void ChooseMode(){
        if(Demo){Restore();Edit();return;}
        var menu=new ContextMenu();
        foreach(int i in Enumerable.Range(0,3)){
            var item=new MenuItem{Header=new[]{"Dry run","Guide","Background"}[i],IsChecked=i==mode};
            item.Click+=delegate{SetMode(i);UpdateFloat();};menu.Items.Add(item);
        }
        menu.PlacementTarget=actionMode;menu.IsOpen=true;
    }
    void ChooseTarget(){
        if(Demo){Restore();Edit();return;}
        string identity=Scope.SelectedIndex>0?identities[Scope.SelectedIndex]:"";
        Apps();
        Scope.SelectedIndex=identities.IndexOf(identity);
        UpdateFloat();
        var menu=new ContextMenu{MaxHeight=410};
        foreach(int i in Enumerable.Range(0,identities.Count)){
            var item=new MenuItem{Header=Scope.Items[i].ToString(),IsChecked=i==Scope.SelectedIndex};
            item.Click+=delegate{Scope.SelectedIndex=i;UpdateFloat();};menu.Items.Add(item);
        }
        menu.PlacementTarget=target;menu.IsOpen=true;
    }
    void EscapeCompanion(bool editing){
        ClearMark();Silence();
        if(EscapeTask())return;
        if(recording){EndVoice();return;}
        if(editing && draft.Text.Length>0)return;
        if(live)Disconnect("");
        else if(expanded)Expand(false);
        else HideCompanion();
    }
    void ToggleTalk(){
        if(live || paused)return;
        if(recording)EndVoice();else if(speech==null){Expand(true);BeginVoice(false);}
    }
    async Task SubmitBar(){
        if(speech!=null || reviewing || replacing)return;
        if(Busy){
            if(String.IsNullOrWhiteSpace(draft.Text)){Stop();return;}
            replacing=true;Stop();
            try{while(Busy)await Task.Delay(50);}finally{replacing=false;}
        }
        if(!closing && Floating)await Run();
    }
    void Compact(){
        if(Prefs.Visibility==Visibility.Visible || reviewing)return;
        if(bubble==null)CreateCompanion();
        PositionBar();bubble.Show();SetWindowDisplayAffinity(new WindowInteropHelper(bubble).Handle,Demo?0u:0x11u);win.Hide();bubble.Activate();Expand(true);
    }
    void HideCompanion(){
        Disconnect("");
        EndVoice();Silence();ClearMark();
        if(Busy){Expand(false);return;}
        bubble.Hide();
    }
    void Expand(bool open){
        expanded=open;chevron.Content=open?"\uE70E":"\uE70D";panel.Visibility=Show(open);UpdateFloat();
        if(open){draft.Focus();draft.CaretIndex=draft.Text.Length;}
    }
    void Caption(string text){
        if(caption==null)return;
        caption.Text=text;caption.ToolTip=text;
    }
    void SyncDraft(){
        if(draft==null || draft.Text==Prompt.Text)return;
        syncing=true;draft.Text=Prompt.Text;draft.CaretIndex=draft.Text.Length;syncing=false;
    }
    void UpdateFloat(){
        if(bubble==null || closing)return;
        SyncDraft();
        Caption(paused?"Paused":recording?"Listening…":Busy?currentTask:lastError!=""?"Needs attention":cancelled?"Stopped":finished?"Done":"Ready");
        halt.Visibility=Show(Busy || paused);
        barPause.Visibility=PauseTask.Visibility;barPause.Content=PauseTask.Content;
        draft.IsEnabled=submit.IsEnabled=listen.IsEnabled=!paused;
        actionMode.Content=Demo?"Offline demo  ⌄":new[]{"Dry run  ⌄","Guide  ⌄","Background  ⌄"}[mode];
        string scope=(Scope.SelectedItem??"Choose app").ToString().Split('·')[0].Trim();
        target.Content=(scope.Length>17?scope.Substring(0,16)+"…":scope)+"  ⌄";
        target.ToolTip=Scope.SelectedItem??"Choose app";
        scopeName.Text=Demo?"":Current;
        actionMode.IsEnabled=target.IsEnabled=!Busy && !paused;
        result.Text=lastError!=""?lastError:response;result.Visibility=Show(result.Text.Length>0);
        result.Foreground=Ink(lastError!=""?"#9F3628":"#253446");
        watermark.Text=Busy?"Change the request…":finished?"Ask a follow-up…":Demo?"Press Enter to try a demo…":"Ask Jump Master…";
        listen.Background=recording?Ink("#F7C7C5"):Brushes.Transparent;
        LiveControls();
        submit.ToolTip=Busy?"Replace the current task (Enter)":"Send request (Enter)";
    }
}

static class ScreenPoint {
    public static Point ToPoint(this System.Drawing.Point p){return new Point(p.X,p.Y);}
}
