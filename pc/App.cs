using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;
using Path = System.IO.Path;
using Forms = System.Windows.Forms;
using System.Threading;

partial class Desktop {
    static readonly string Root = AppDomain.CurrentDomain.BaseDirectory;
    static readonly string Folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"FreefallPC");
    static readonly string FileName = Path.Combine(Folder,"settings.dat");
    static readonly string[] Vendors = {"fake","openai","anthropic","gemini","openrouter","ollama","lmstudio","controls"};
    static readonly string[] Names = {"Offline demo","OpenAI","Anthropic","Google Gemini","OpenRouter","Ollama","LM Studio","Local commands"};
    static readonly string[] Models = {"demo","gpt-4.1-mini","claude-sonnet-4-6","gemini-2.5-flash","google/gemini-2.5-flash","qwen3-vl:8b","","controls"};
    static readonly string[] Modes = {"dry-run","guide","background"};
    static readonly string LoginLink = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Startup),"Freefall PC.lnk");
    bool closing;
    static EventWaitHandle wake;
    static Mutex unique;
    Profile cfg = new Profile();
    readonly JavaScriptSerializer json = new JavaScriptSerializer();
    readonly Window win;
    readonly bool testing;
    int mode;
    Process worker;
    bool cancelled, failed, finished;
    readonly List<string> identities = new List<string>();
    readonly Forms.NotifyIcon tray = new Forms.NotifyIcon();
    static Visibility Show(bool yes) { return yes ? Visibility.Visible : Visibility.Collapsed; }
    bool Demo { get {return cfg.Vendor==0;} }
    bool Busy { get {return worker!=null;} }
    string Current { get {return Names[cfg.Vendor];} }

    [STAThread] static int Main(string[] args) {
        bool test = args.Contains("--check") || args.Contains("--check-voice");
        try {
            if(!test) {
                bool first;
                string suffix=System.Security.Principal.WindowsIdentity.GetCurrent().User.Value;
                wake=new EventWaitHandle(false,EventResetMode.AutoReset,@"Local\FreefallPC.Open."+suffix);
                unique=new Mutex(true,@"Local\FreefallPC.Instance."+suffix,out first);
                if(!first){wake.Set();return 0;}
            }
            Application app = new Application();
            Desktop d = new Desktop(test);
            app.MainWindow=d.win;
            d.win.Show();
            if (test) {
                d.win.Dispatcher.BeginInvoke(new Action(async delegate {
                    try {
                        if(args.Contains("--check-voice")){
                            await d.CheckVoice();
                            app.Shutdown(0);return;
                        }
                        d.Snapshot("home");
                        d.Edit(); d.Snapshot("settings");
                        d.Vendor.SelectedIndex=5;
                        if(!d.Model.IsEnabled || d.Secret.IsEnabled)throw new Exception("Local settings failed");
                        d.Back();
                        d.Compact();d.Snapshot("companion",d.bubble);
                        d.draft.Text="scroll down";
                        await d.SubmitBar();
                        if(!d.finished || d.failed || !d.response.Contains("Would scroll down."))throw new Exception("Companion submission failed: "+d.response);
                        d.NewChat(); d.Restore();
                        d.Mark(120,120,"Name");d.ClearMark();
                        await d.Run();
                        d.Snapshot("result");
                        if(!d.finished || d.failed)throw new Exception("Demo failed");
                        var pending=d.Run();d.Stop();await pending;
                        if(!d.cancelled || d.Busy)throw new Exception("Stop failed");
                        await d.Run();
                        bool passed=d.finished && !d.failed;
                        if(passed)await d.RunChecks();
                        app.Shutdown(passed ? 0 : 1);
                    } catch(Exception e) { File.WriteAllText("check.log",e.ToString()); app.Shutdown(1); }
                }), System.Windows.Threading.DispatcherPriority.ApplicationIdle);
            } else {
                ThreadPool.RegisterWaitForSingleObject(wake,(o,t)=>d.win.Dispatcher.BeginInvoke(new Action(d.Restore)),null,-1,false);
                if(args.Contains("--tray"))d.win.Hide();
            }
            return app.Run();
        } catch(Exception e) {
            if(test) File.WriteAllText("check.log",e.ToString());
            else MessageBox.Show(e.Message,"Freefall PC");
            return 1;
        }
    }
    void Snapshot(string name,Window source=null) {
        if(source==null)source=win;
        source.UpdateLayout();
        FrameworkElement surface=(FrameworkElement)source.Content;
        var image=new RenderTargetBitmap((int)surface.ActualWidth+60,(int)surface.ActualHeight+40,96,96,PixelFormats.Pbgra32);
        var visual=new DrawingVisual();
        using(var pen=visual.RenderOpen()){
            pen.DrawRectangle(win.Background,null,new Rect(0,0,image.PixelWidth,image.PixelHeight));
            pen.DrawRectangle(new VisualBrush(surface){Stretch=Stretch.Fill},null,new Rect(30,18,surface.ActualWidth,surface.ActualHeight));
        }
        image.Render(visual);
        var png=new PngBitmapEncoder(); png.Frames.Add(BitmapFrame.Create(image));
        using(var file=File.Create(name+".png")) png.Save(file);
    }
    Desktop(bool test) {
        testing=test;
        Theme.Install(Application.Current.Resources);
        using(var x=typeof(Desktop).Assembly.GetManifestResourceStream("Main.xaml"))
            win=(Window)XamlReader.Load(x);
        Bind();
        Ui.ButtonStyle=(Style)win.FindResource(typeof(Button));
        if(!test && File.Exists(FileName)) try {
            var data=ProtectedData.Unprotect(File.ReadAllBytes(FileName),null,DataProtectionScope.CurrentUser);
            var profile=json.Deserialize<Profile>(Encoding.UTF8.GetString(data));
            if(profile.Vendor>=0 && profile.Vendor<Vendors.Length && profile.Models.Length>=7 && profile.Keys.Length>=7){
                Array.Resize(ref profile.Models,Vendors.Length);Array.Resize(ref profile.Keys,Vendors.Length);
                profile.Models[7]="controls";cfg=profile;
            }
        } catch {MessageBox.Show("Could not unlock the saved settings. Starting in demo mode.","Freefall PC");}
        CoreSettings();
        CoreEvents();
        Settings.Click += delegate { if(Home.IsVisible) Edit(); else Back(); };
        Provider.Click += delegate {Edit();};
        OpenBar.Click += delegate { Compact(); };
        Scope.SelectionChanged+=delegate{Forget();Raise(ScopeChanged);};
        Save.Click += delegate { Store(); };
        Cancel.Click += delegate { Back(); };
        Prompt.TextChanged += delegate { Hint.Visibility=Show(Prompt.Text.Length==0);SyncDraft(); };
        Go.Click += async delegate { if(Busy) Stop(); else await Run(); };
        win.PreviewKeyDown += async (s,e)=>{
            if(e.Key==System.Windows.Input.Key.Enter && System.Windows.Input.Keyboard.Modifiers==System.Windows.Input.ModifierKeys.Control && !Busy && Home.IsVisible){
                e.Handled=true; await Run();
            }
            if(e.Key==System.Windows.Input.Key.Escape) { if(Prefs.IsVisible) Back(); ClearMark(); Silence(); }
        };
        Dry.Click += delegate { SetMode(0); }; Guide.Click += delegate { SetMode(1); }; Background.Click += delegate { SetMode(2); };
        Refresh.Click += delegate { Apps(); };
        Clear.Click += delegate { NewChat(); };
        win.SourceInitialized += delegate { NativeSetup(); };
        win.StateChanged += delegate { if(win.WindowState==WindowState.Minimized && !testing) win.Hide(); };
        win.Closed += delegate { closing=true; Raise(AppClosing); Stop(); Cleanup(); tray.Dispose(); };
        DrawWaves();
        RunInits();
        BuildSettings();
        Back();
        foreach(var problem in initErrors)Add("Issue","A feature could not start. "+problem);
        if(!testing) {
            tray.Icon=System.Drawing.Icon.ExtractAssociatedIcon(Forms.Application.ExecutablePath);
            tray.Text="Freefall PC"; tray.Visible=true;
            tray.DoubleClick+=delegate{Restore();};
            var menu=new Forms.ContextMenuStrip();
            menu.Items.Add("Open Freefall",null,delegate{Restore();});
            menu.Items.Add("Floating assistant",null,delegate{Compact();});
            menu.Items.Add("Stop task",null,delegate{Stop();});
            foreach(var item in trayItems){var click=item.Item2;menu.Items.Add(item.Item1,null,delegate{click();});}
            menu.Items.Add("Exit",null,delegate{win.Close();});
            tray.ContextMenuStrip=trayMenu=menu;
        }
    }
    void DrawWaves() {
        for(int i=0;i<32;i++){
            var line=new Polyline {StrokeThickness=1.1};
            var brush=new LinearGradientBrush();
            brush.StartPoint=new Point(0,0); brush.EndPoint=new Point(1,0);
            brush.GradientStops.Add(new GradientStop(Colors.Transparent,0));
            brush.GradientStops.Add(new GradientStop(Theme.Desk.Wave1.Color,.38));
            brush.GradientStops.Add(new GradientStop(Theme.Desk.Wave2.Color,.72));
            brush.GradientStops.Add(new GradientStop(Colors.Transparent,1));
            line.Stroke=brush;
            for(int x=0;x<=305;x+=2) {
                double u=x/305.0, v=i/31.0;
                double y=54+Math.Sin(u*Math.PI)*(32*Math.Sin(u*10+v*2.8)+22*(v-.5)+9*Math.Cos(u*18-v*3));
                line.Points.Add(new Point(x,y));
            }
            Waves.Children.Add(line);
        }
    }
    void Back(){
        Secret.Clear(); Prefs.Visibility=Visibility.Collapsed; Home.Visibility=Visibility.Visible;
        OpenBar.IsEnabled=Provider.IsEnabled=true;
        Provider.Content=Current+"   "+(char)0x2304;
        Guide.IsEnabled=Background.IsEnabled=Refresh.IsEnabled=Scope.IsEnabled=!Demo;
        Apps(); SetMode(0);
        Forget(); Feed.Children.Clear();
        Add("Ready",Demo?"Run the demo to preview a click and a line of typing. Choose a provider above to work with your own apps.":"Select a screen or app and enter your request. You’ll review sharing before starting.");
        Status.Text=Demo?"Simulated screen  ·  No network or desktop access":"Idle  ·  Nothing is being shared";
    }
    void SetMode(int n){
        mode=n;
        var buttons=new[]{Dry,Guide,Background};
        for(int i=0;i<3;i++){
            buttons[i].Background=i==n?Theme.Desk.ControlOn:Theme.Desk.Control;
            buttons[i].Foreground=i==n?Theme.Desk.InkControlOn:Theme.Desk.InkControlOff;
        }
        Sub.Text=Demo?"Try a safe example or connect a model to get started.":
            new[]{"Preview the steps without clicking or typing.","Get guidance while you make the changes.","Allow actions inside one selected app."}[mode];
        Go.Content=Demo?"Run demo  →":new[]{"Preview  →","Guide me  →","Review  →"}[mode];
    }
    void Apps(){
        Scope.Items.Clear(); identities.Clear(); identities.Add("");
        Scope.Items.Add(Demo?"Simulated screen":cfg.Vendor==7?"Choose one app":"Primary screen"); Scope.SelectedIndex=0;
        if(Demo)return;
        int selfId=Process.GetCurrentProcess().Id;
        foreach(var p in Process.GetProcesses()){
            using(p)try{
                if(p.Id==selfId || p.MainWindowHandle==IntPtr.Zero ||
                    p.ProcessName.Equals("WindowsTerminal",StringComparison.OrdinalIgnoreCase)) continue;
                string id=p.Id+"-"+p.StartTime.ToFileTimeUtc();
                Scope.Items.Add(p.ProcessName+"   ·   "+p.Id); identities.Add(id);
            } catch { }
        }
    }
    string Friendly(string message){
        if(!message.StartsWith("instant: "))return message;
        string line=message.Substring(9);
        if(!line.EndsWith(" (ok)"))return message;
        line=line.Substring(0,line.Length-5);
        string[] fields=line.Split(' ');
        if(fields[0]=="scroll" && fields.Length==5){
            int amount;
            if(Int32.TryParse(fields[4],out amount) && amount!=0)
                return (mode==0?"Would scroll ":"Scrolled ")+(amount>0?"down.":"up.");
        }
        return (mode==0?"Would run ":"Ran ")+line;
    }
    void Add(string label,string message){
        if(label=="Issue" || label=="Voice"){lastError=message;if(Floating)Expand(true);}
        if(label=="Freefall" || label=="Result" || label=="Preview" || label=="Plan" || label=="Action"){
            if(label=="Freefall" || label=="Result" || label=="Preview")answer=message;
            if((label!="Result" && label!="Preview") || String.IsNullOrEmpty(response) || !response.StartsWith("Freefall  ·  "))
                response=label+"  ·  "+message;
            if(Floating && label=="Freefall")Expand(true);
            if(Busy && !expanded && (label=="Action" || label=="Plan"))Caption(Captioned(currentTask,StateBusy));
        }
        if(Floating && expanded)UpdateFloat();
        var row=new Grid { Margin=Theme.FeedRow };
        row.ColumnDefinitions.Add(new ColumnDefinition{Width=new GridLength(Theme.FeedLabelWidth)});
        row.ColumnDefinitions.Add(new ColumnDefinition());
        var title=new TextBlock { Text=label, Foreground=label=="Issue"?Theme.Desk.Danger:Theme.Desk.InkLabel, FontWeight=FontWeights.SemiBold };
        var body=new TextBlock { Text=message, TextWrapping=TextWrapping.Wrap, Foreground=Theme.Desk.InkBody,LineHeight=Theme.FeedLineHeight };
        Grid.SetColumn(body,1); row.Children.Add(title); row.Children.Add(body);
        Feed.Children.Add(row); Scroll.ScrollToEnd();
    }
    string previous="", answer="", identityKey="";
    DateTime previousAt;
    int epoch;
    void Forget(){
        previous=answer=identityKey=lastError=response="";
        finished=failed=cancelled=false;
        epoch++;
        ClearMark();
    }
    void NewChat(){
        if(Busy)return;
        Forget(); Prompt.Clear(); Feed.Children.Clear();Silence();UpdateFloat();
    }
    bool ApproveTask(string task,string disclosure){
        var owner=Floating?bubble:win;
        var review=new Window{Title="Freefall PC",Owner=owner,ShowInTaskbar=false,
            WindowStartupLocation=WindowStartupLocation.CenterScreen,Width=455,SizeToContent=SizeToContent.Height,
            ResizeMode=ResizeMode.NoResize,Background=Theme.Desk.PaperSunken,Foreground=Theme.Desk.InkBright,FontFamily=Theme.Text,FontSize=Theme.SizeBody};
        var stack=new StackPanel{Margin=Theme.DialogPad};
        stack.Children.Add(Ui.Text(mode==2?"Allow actions in this app?":"Review screen sharing",Theme.Heading,Theme.Desk.InkBright));
        var request=new TextBlock{Text=task,TextWrapping=TextWrapping.Wrap,Foreground=Theme.Desk.InkQuote,Margin=Theme.DialogQuote};
        stack.Children.Add(new ScrollViewer{MaxHeight=96,Content=request,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
        stack.Children.Add(new TextBlock{Text=disclosure,TextWrapping=TextWrapping.Wrap,Margin=Theme.DialogBody,Foreground=Theme.Desk.InkDialog});
        var buttons=new StackPanel{Orientation=Orientation.Horizontal,HorizontalAlignment=HorizontalAlignment.Right};
        var cancel=Ui.Plain("Cancel","Cancel",delegate{review.DialogResult=false;});
        cancel.IsCancel=true;cancel.Foreground=Theme.Desk.InkBright;cancel.Margin=Theme.ButtonGap;
        var accept=Ui.Primary(mode==2?"Allow this task":"Start "+Modes[mode],"Approve this task",delegate{review.DialogResult=true;});
        accept.FontSize=Theme.SizeSmall;accept.Padding=Theme.DialogAction;
        buttons.Children.Add(cancel);buttons.Children.Add(accept);stack.Children.Add(buttons);review.Content=stack;
        review.Loaded+=delegate{cancel.Focus();};
        return review.ShowDialog()==true;
    }
    // Ask the worker to stop (control op "stop"); kill it if it is still running
    // 1.5 s later. Closing the app kills at once. Killing stays the fallback in every path.
    void Stop(){
        var w=worker;
        if(w==null)return;
        cancelled=true;
        if(closing || !Send("stop")){Kill(w);return;}
        var timer=new System.Windows.Threading.DispatcherTimer{Interval=TimeSpan.FromMilliseconds(1500)};
        timer.Tick+=delegate{timer.Stop();if(worker==w)Kill(w);};
        timer.Start();
    }
    static void Kill(Process w){
        try{ if(!w.HasExited)w.Kill(); }catch(InvalidOperationException){}
    }
    // The worker's event kinds. A feature adds its own with On("kind", handler).
    void CoreEvents(){
        On("step",e=>Add(mode==2?"Action":"Plan",e.Text));
        On("summary",e=>Add(mode==0?"Preview":"Result",Friendly(e.Text)));
        On("reply",e=>{Add("Freefall",e.Text);if(cfg.Speak)ReadAloud(e.Text);});
        On("point",e=>{if(!Demo && cfg.Marks)Mark((int)e.Data["x"],(int)e.Data["y"],e.Text);});
        On("error",e=>{failed=true;Add("Issue",e.Text);});
        On("stopped",e=>{cancelled=true;});
        On("done",e=>{finished=true;});
    }
    async Task Run(){
        if(Busy || speech!=null || reviewing || replacing)return;
        var task=Prompt.Text.Trim();
        if(Demo && task=="")task="Show a simulated example";
        if(task==""){if(Floating)draft.Focus();else Prompt.Focus();return;}
        if(task.Equals("clear annotations",StringComparison.OrdinalIgnoreCase) ||
           task.Equals("clear drawings",StringComparison.OrdinalIgnoreCase)){ClearMark();Prompt.Clear();return;}
        int index=Scope.SelectedIndex;
        if(index<0 || (index==0 && (mode==2 || cfg.Vendor==7))){Add("Issue","Choose one app from the list. Use the refresh button if it’s missing.");return;}
        string scope=(string)Scope.SelectedItem, name=index==0?"":scope.Substring(0,scope.LastIndexOf("   ·   ",StringComparison.Ordinal));
        var plan=new RunPlan{Task=task,Scope=scope,App=name,Identity=identities[index],Mode=mode,Vendor=cfg.Vendor};
        foreach(var check in runChecks){
            string problem;
            try{problem=check(plan);}catch(Exception e){problem=e.Message;}
            if(!String.IsNullOrEmpty(problem)){Add("Issue",problem);return;}
        }
        task=(plan.Task??"").Trim();
        if(task==""){Prompt.Focus();return;}
        string keyScope=cfg.Vendor+"|"+cfg.Models[cfg.Vendor]+"|"+identities[index];
        string prior=cfg.Vendor!=7 && keyScope==identityKey && (DateTime.UtcNow-previousAt).TotalMinutes<10?previous:"";
        if(!Demo){
            if(cfg.Vendor<5 && String.IsNullOrWhiteSpace(cfg.Keys[cfg.Vendor])){Restore();Edit();Secret.Focus();return;}
            string message=Current+" ("+cfg.Models[cfg.Vendor]+") will receive your request and "+(index==0?"screenshots of your entire primary display.":"visible windows and accessible controls of "+scope+".")+
             "\n\n"+(mode==2?"Allow Freefall to click and type in this app for this task? Actions requiring additional confirmation are blocked.":"This session cannot click or type.")+
             "\n\nPress Esc twice or use Stop. Esc may not work while an administrator window has focus.";
            if(cfg.Vendor==7)message="Freefall will read visible windows and controls in "+scope+
                " on this PC. No model or network is used.\n\n"+(mode==2?"Allow this command to act in the selected app?":"No input will be sent.");
            if(cfg.Vendor!=7 && (prior.Length>0 || !String.IsNullOrEmpty(cfg.Instructions)))
                message+="\n\nIncludes "+(prior.Length>0?"recent requests and replies":"")+(prior.Length>0 && !String.IsNullOrEmpty(cfg.Instructions)?" and ":"")+(!String.IsNullOrEmpty(cfg.Instructions)?"custom instructions":"")+".";
            foreach(var line in approvalHooks){
                string extra=null;
                try{extra=line(plan);}catch(Exception e){Add("Issue",e.Message);return;}
                if(!String.IsNullOrEmpty(extra))message+="\n\n"+extra;
            }
            reviewing=true;
            try{
                if(!ApproveTask(task,message))return;
            }finally{reviewing=false;}
        }
        int runEpoch=epoch;
        currentTask=task;lastError=response=answer="";Prompt.Clear();
        if(prior=="")Feed.Children.Clear();
        ClearMark(); Silence();
        finished=failed=cancelled=false;
        Clear.IsEnabled=Settings.IsEnabled=Provider.IsEnabled=Options.IsEnabled=Prompt.IsEnabled=Mic.IsEnabled=false;
        Go.Content="Stop  ■"; Go.Background=Theme.Desk.Halt; Go.Foreground=Theme.Desk.InkOnHalt;
        plan.Task=task; Raise(TaskStarting,plan);
        Status.Text=Demo?"Running offline demo":"Sharing with "+Current+"  ·  "+scope;
        Add("Request",task);
        var start=new ProcessStartInfo(Path.Combine(Root,"runtime","python.exe"),"-I -B bridge.py"){
            UseShellExecute=false,CreateNoWindow=true,WorkingDirectory=Path.Combine(Root,"runtime"),
            RedirectStandardInput=true,RedirectStandardOutput=true,RedirectStandardError=true,StandardOutputEncoding=Encoding.UTF8 };
        try{
            var fields=new Dictionary<string,object>{{"vendor",Vendors[cfg.Vendor]},{"model",cfg.Models[cfg.Vendor]},{"key",cfg.Keys[cfg.Vendor]},
                {"task",task},{"context",prior},{"instructions",cfg.Instructions},{"desktop",true},{"mode",Modes[mode]},{"app",name},
                {"identity",identities[index]},{"approved",true}};
            foreach(var fill in requestHooks)fill(plan,fields);
            var request=json.Serialize(fields);
            using(worker=Process.Start(start)){
                if(Floating)Expand(false);else UpdateFloat();
                var errors=worker.StandardError.ReadToEndAsync();
                var bytes=Encoding.UTF8.GetBytes(request+"\n");
                worker.StandardInput.BaseStream.Write(bytes,0,bytes.Length); worker.StandardInput.BaseStream.Flush();
                string line;
                while((line=await worker.StandardOutput.ReadLineAsync())!=null){
                    if(cancelled || epoch!=runEpoch)continue;
                    Dispatch(json.Deserialize<Dictionary<string,object>>(line));
                }
                await errors; worker.WaitForExit();
                if((!finished || worker.ExitCode!=0) && !cancelled && !failed){failed=true;Add("Issue","The engine stopped. Check that the runtime folder is intact.");}
            }
        }catch(Exception e){if(!cancelled && epoch==runEpoch){failed=true;Add("Issue",e.Message);}}
        finally{
            worker=null;
            if(!Demo && !failed && epoch==runEpoch && (finished || replacing)){
                string turn="User request ("+Modes[mode]+"): "+task.Substring(0,Math.Min(task.Length,250))+
                    "\nPrevious result: "+(cancelled?"Interrupted. Check current screen.":answer.Substring(0,Math.Min(answer.Length,300)));
                previous=prior.Length+turn.Length<1250 && prior.Length>0?prior+"\n"+turn:turn;
                identityKey=keyScope;previousAt=DateTime.UtcNow;
            }
            if(cancelled){ClearMark();Silence();response="";}
            if(failed && Prompt.Text=="")Prompt.Text=task;
            if(Floating && !replacing)Expand(true);
            Clear.IsEnabled=Settings.IsEnabled=Provider.IsEnabled=Options.IsEnabled=Prompt.IsEnabled=Mic.IsEnabled=true;
            Go.Background=Theme.Desk.Strong;Go.Foreground=Theme.Desk.InkOnStrong;SetMode(mode);
            Status.Text=(cancelled?"Stopped":failed?"Check session activity":"Finished")+"  ·  Nothing is being shared";
            UpdateFloat();
            Raise(TaskEnded,new TaskResult{Task=task,Mode=mode,Answer=answer,Outcome=cancelled?"stopped":failed?"failed":finished?"done":"failed"});
        }
    }
}
