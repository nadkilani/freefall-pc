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
    // Keep the original encrypted settings path and cross-version single-instance handles.
    static readonly string Folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"FreefallPC");
    static readonly string FileName = Path.Combine(Folder,"settings.dat");
    static readonly string[] Vendors = {"fake","openai","anthropic","gemini","openrouter","ollama","lmstudio","controls"};
    static readonly string[] Names = {"Offline demo","OpenAI","Anthropic","Google Gemini","OpenRouter","Ollama","LM Studio","Local commands"};
    static readonly string[] Models = {"demo","gpt-4.1-mini","claude-sonnet-4-6","gemini-2.5-flash","google/gemini-2.5-flash","qwen3-vl:8b","","controls"};
    static readonly string[] Modes = {"dry-run","guide","background"};
    static readonly string LoginLink = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Startup),"Jump Master.lnk");
    bool closing;
    [System.Runtime.InteropServices.DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr w);
    CheckBox gestures;
    Window consentWindow;
    static EventWaitHandle wake;
    static Mutex unique;
    public class Profile {
        public int Vendor, Shortcut, OpenShortcut;
        public string Instructions="";
        public bool Speak, Marks=true;
        public string[] Models=(string[])Desktop.Models.Clone(), Keys=new string[Vendors.Length];
    }
    Profile cfg = new Profile();
    readonly JavaScriptSerializer json = new JavaScriptSerializer();
    readonly Window win;
    readonly bool testing;
    int mode;
    Process worker;
    bool cancelled, failed, finished;
    readonly List<string> identities = new List<string>();
    readonly Forms.NotifyIcon tray = new Forms.NotifyIcon();
    static SolidColorBrush Ink(string hex) { return (SolidColorBrush)new BrushConverter().ConvertFromString(hex); }
    static Visibility Show(bool yes) { return yes ? Visibility.Visible : Visibility.Collapsed; }
    bool Demo { get {return cfg.Vendor==0;} }
    bool Busy { get {return worker!=null;} }
    string Current { get {return Names[cfg.Vendor];} }

    [STAThread] static int Main(string[] args) {
        bool test = args.Contains("--check-session") || args.Contains("--check-live") || args.Contains("--check") || args.Contains("--check-voice");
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
                        if(args.Contains("--check-session")){
                            await d.CheckContinuous();app.Shutdown(0);return;
                        }
                        if(args.Contains("--check-live")){
                            await d.CheckLive();app.Shutdown(0);return;
                        }
                        if(args.Contains("--check-voice")){
                            await d.CheckVoice();
                            app.Shutdown(0);return;
                        }
                        if(args.Contains("--practice-test")){
                            await d.CheckPractice();app.Shutdown(0);return;
                        }
                        d.Snapshot("home");
                        var reviewData=d.json.Deserialize<Dictionary<string,object>>("{\"region\":[110.0,120.0,440.0,200.0]}");
                        d.ReviewAction("Freefall Fixture","Send draft\n\nVisible fields\nrecipient@example.test","test",
                            (System.Collections.IList)reviewData["region"]);
                        d.Snapshot("review",d.actionReview);
                        d.Decide(false);
                        if(d.reviewing || d.challenge!=null)throw new Exception("Review did not close.");
                        var pause=d.Run();d.PauseOrResume();await pause;
                        if(!d.paused || d.Busy)throw new Exception("Pause did not stop worker.");
                        d.Stop();
                        if(d.paused)throw new Exception("Paused stop failed.");
                        d.Edit(); d.Snapshot("settings");
                        d.Vendor.SelectedIndex=5;
                        if(!d.Model.IsEnabled || d.Secret.IsEnabled)throw new Exception("Local settings failed");
                        d.Back();
                        d.Compact();d.Snapshot("companion",d.bubble);
                        d.draft.Text="sample draft";
                        d.EscapeCompanion(true);
                        if(!d.expanded || d.draft.Text!="sample draft")throw new Exception("Escape hid the draft.");
                        d.cfg.OpenShortcut=4;d.RegisterTalk();
                        if(d.summon!="")throw new Exception("Button-only preference ignored.");
                        d.cfg.OpenShortcut=2;d.RegisterTalk();
                        if(d.summon!="Ctrl + Shift + Space")throw new Exception("Shortcut selection failed.");
                        d.cfg.OpenShortcut=0;d.RegisterTalk();
                        d.draft.Text="scroll down";
                        await d.SubmitBar();
                        if(!d.finished || d.failed || !d.response.Contains("Would scroll down."))throw new Exception("Companion submission failed: "+d.response);
                        d.NewChat(); d.Restore();
                        d.Mark(120,120,"Name");d.ClearMark();
                        await d.Run();
                        d.Snapshot("result");
                        if(!d.finished || d.failed)throw new Exception("Demo failed");
                        var pending=d.Run();d.EscapeTask();
                        if(d.cancelled)throw new Exception("Single Escape stopped task.");
                        d.EscapeTask();await pending;
                        if(!d.cancelled || d.Busy)throw new Exception("Stop failed");
                        await d.Run();
                        app.Shutdown(d.finished && !d.failed ? 0 : 1);
                    } catch(Exception e) { File.WriteAllText("check.log",e.ToString()); app.Shutdown(1); }
                }), System.Windows.Threading.DispatcherPriority.ApplicationIdle);
            } else {
                ThreadPool.RegisterWaitForSingleObject(wake,(o,t)=>d.win.Dispatcher.BeginInvoke(new Action(d.Restore)),null,-1,false);
                if(args.Contains("--tray"))d.win.Hide();
            }
            return app.Run();
        } catch(Exception e) {
            if(test) File.WriteAllText("check.log",e.ToString());
            else MessageBox.Show(e.Message,"Jump Master");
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
        using(var x=typeof(Desktop).Assembly.GetManifestResourceStream("Main.xaml"))
            win=(Window)XamlReader.Load(x);
        Bind();
        if(!test && File.Exists(FileName)) try {
            var data=ProtectedData.Unprotect(File.ReadAllBytes(FileName),null,DataProtectionScope.CurrentUser);
            var profile=json.Deserialize<Profile>(Encoding.UTF8.GetString(data));
            if(profile.Vendor>=0 && profile.Vendor<Vendors.Length && profile.Models.Length>=7 && profile.Keys.Length>=7){
                Array.Resize(ref profile.Models,Vendors.Length);Array.Resize(ref profile.Keys,Vendors.Length);
                if(profile.Shortcut<0 || profile.Shortcut>3)profile.Shortcut=0;
                if(profile.OpenShortcut<0 || profile.OpenShortcut>=OpenKeys.Length)profile.OpenShortcut=0;
                profile.Models[7]="controls";cfg=profile;
            }
        } catch {MessageBox.Show("Could not unlock the saved settings. Starting in demo mode.","Jump Master");}
        foreach(var name in Names) Vendor.Items.Add(name);
        foreach(var name in new[]{"Ctrl + Alt + Space","Ctrl + Alt + V","Ctrl + Alt + F","Button only"}) Shortcut.Items.Add(name);
        foreach(var item in OpenKeys)CompanionKey.Items.Add(item);
        CompanionKey.SelectionChanged+=delegate{ShowShortcutNote();};
        Vendor.SelectionChanged += delegate { SelectVendor(); };
        Settings.Click += delegate { if(Home.IsVisible) Edit(); else Back(); };
        Provider.Click += delegate {Edit();};
        OpenBar.Click += delegate { Compact(); };
        Scope.SelectionChanged+=delegate{Forget();};
        Save.Click += delegate { Store(); };
        Cancel.Click += delegate { Back(); };
        Prompt.TextChanged += delegate { Hint.Visibility=Show(Prompt.Text.Length==0);SyncDraft(); };
        PauseTask.Click+=delegate{PauseOrResume();};
        Go.Click += async delegate { if(Busy || paused) Stop(); else await Run(); };
        win.PreviewKeyDown += async (s,e)=>{
            if(e.Key==System.Windows.Input.Key.Enter && System.Windows.Input.Keyboard.Modifiers==System.Windows.Input.ModifierKeys.Control && !Busy && Home.IsVisible){
                e.Handled=true; await Run();
            }
            if(e.Key==System.Windows.Input.Key.Escape) { if(!e.IsRepeat && !EscapeTask() && Prefs.IsVisible) Back(); ClearMark(); Silence(); }
        };
        Dry.Click += delegate { SetMode(0); }; Guide.Click += delegate { SetMode(1); }; Background.Click += delegate { SetMode(2); };
        Refresh.Click += delegate { Apps(); };
        Practice.Click += async delegate { await OpenPractice(); };
        Clear.Click += delegate { NewChat(); };
        win.SourceInitialized += delegate { NativeSetup(); };
        win.StateChanged += delegate { if(win.WindowState==WindowState.Minimized && !testing) win.Hide(); };
        win.Closed += delegate { closing=true; Stop(); Cleanup(); tray.Dispose(); };
        DrawWaves();
        Back();
        if(!testing) {
            tray.Icon=System.Drawing.Icon.ExtractAssociatedIcon(Forms.Application.ExecutablePath);
            tray.Text="Jump Master"; tray.Visible=true;
            tray.DoubleClick+=delegate{Restore();};
            var menu=new Forms.ContextMenuStrip();
            menu.Items.Add("Open Jump Master",null,delegate{Restore();});
            companionItem=menu.Items.Add("Floating assistant",null,delegate{Compact();});
            menu.Items.Add("Stop task",null,delegate{Stop();});
            menu.Items.Add("Exit",null,delegate{win.Close();});
            tray.ContextMenuStrip=menu;
        }
    }
    void DrawWaves() {
        for(int i=0;i<32;i++){
            var line=new Polyline {StrokeThickness=1.1};
            var brush=new LinearGradientBrush();
            brush.StartPoint=new Point(0,0); brush.EndPoint=new Point(1,0);
            brush.GradientStops.Add(new GradientStop(Colors.Transparent,0));
            brush.GradientStops.Add(new GradientStop(Color.FromArgb(172,88,234,207),.38));
            brush.GradientStops.Add(new GradientStop(Color.FromArgb(176,99,150,255),.72));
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
    void Edit(){
        if(Busy || paused)return;
        EndVoice(); Silence();
        Home.Visibility=Visibility.Collapsed; Prefs.Visibility=Visibility.Visible;
        Vendor.SelectedIndex=cfg.Vendor; SelectVendor(); Shortcut.SelectedIndex=cfg.Shortcut;CompanionKey.SelectedIndex=cfg.OpenShortcut;ShowShortcutNote();
        Instructions.Text=cfg.Instructions; Speak.IsChecked=cfg.Speak; Marks.IsChecked=cfg.Marks;
        Startup.IsChecked=!testing && File.Exists(LoginLink);
        OpenBar.IsEnabled=Provider.IsEnabled=false;
    }
    void SelectVendor(){
        int v=Vendor.SelectedIndex; if(v<0)return;
        Model.Text=cfg.Models[v]; Secret.Password=cfg.Keys[v]??"";
        Model.IsEnabled=v!=0 && v!=7; Secret.IsEnabled=v>0 && v<5;
        Privacy.Text=v==0?"Demo runs a fixed example on a simulated screen. It needs no key or network.":
          v>=5?"Start your local vision model at 127.0.0.1 on port "+(v==5?"11434":"1234")+". Enter its exact model ID above.":
          "Your provider receives the request and selected screen content. API use may cost money. Windows encrypts the saved key for your account.";
    }
    void Store(){
        try{
            int v=Vendor.SelectedIndex;
            if(v!=0 && String.IsNullOrWhiteSpace(Model.Text))throw new Exception("Enter a vision model ID.");
            var next=json.Deserialize<Profile>(json.Serialize(cfg));
            next.Vendor=v; next.Shortcut=Shortcut.SelectedIndex;
            next.OpenShortcut=CompanionKey.SelectedIndex;
            if(!ShortcutAvailable(next.OpenShortcut))throw new Exception(OpenKeys[next.OpenShortcut]+" is unavailable. Choose another shortcut or use the tray.");
            next.Models[v]=Model.Text.Trim(); next.Keys[v]=Secret.Password.Trim();
            next.Instructions=Instructions.Text.Trim(); next.Marks=Marks.IsChecked==true; next.Speak=Speak.IsChecked==true;
            Directory.CreateDirectory(Folder);
            File.WriteAllBytes(FileName,ProtectedData.Protect(Encoding.UTF8.GetBytes(json.Serialize(next)),null,DataProtectionScope.CurrentUser));
            if(Startup.IsChecked==true){
                dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
                dynamic link=shell.CreateShortcut(LoginLink);
                link.TargetPath=Forms.Application.ExecutablePath;
                link.Arguments="--tray";link.WorkingDirectory=Root;link.Save();
            }else if(File.Exists(LoginLink))File.Delete(LoginLink);
            cfg=next; Back(); RegisterTalk();
        }catch(Exception e){ MessageBox.Show(win,e.Message,"Settings"); }
    }
    void Back(){
        Secret.Clear(); Prefs.Visibility=Visibility.Collapsed; Home.Visibility=Visibility.Visible;
        OpenBar.IsEnabled=Provider.IsEnabled=true;
        Provider.Content=Current+"   "+(char)0x2304;
        Guide.IsEnabled=Background.IsEnabled=Refresh.IsEnabled=Scope.IsEnabled=!Demo;
        Practice.Visibility=Show(cfg.Vendor==7);
        Waves.Visibility=Show(cfg.Vendor!=7);
        Apps(); SetMode(0);
        Forget(); Feed.Children.Clear();
        Add("Ready",Demo?"Run the demo to preview a click and a line of typing. Choose a provider above to work with your own apps.":"Select a screen or app and enter your request. You’ll review sharing before starting.");
        Status.Text=Demo?"Simulated screen  ·  No network or desktop access":"Idle  ·  Nothing is being shared";
    }
    void SetMode(int n){
        mode=n;
        var buttons=new[]{Dry,Guide,Background};
        for(int i=0;i<3;i++){
            buttons[i].Background=Ink(i==n?"#24413E":"#232931");
            buttons[i].Foreground=Ink(i==n?"#8AF7DF":"#CFD6DF");
        }
        Sub.Text=Demo?"Try a safe example or connect a model to get started.":
            new[]{"Preview the steps without clicking or typing.","Get guidance while you make the changes.","Allow actions inside one selected app."}[mode];
        Go.Content=Demo?"Run demo  →":new[]{"Preview  →","Guide me  →","Review  →"}[mode];
    }
    Process practiceWindow;
    bool openingPractice;
    async Task CheckPractice(){
        if(Practice.IsVisible)throw new Exception("Practice must start in Local commands only.");
        cfg.Vendor=7;
        Back();
        Prompt.Text="Keep my draft";
        await OpenPractice();
        if(practiceWindow!=null || Prompt.Text!="Keep my draft")throw new Exception("Draft was replaced.");
        Prompt.Clear();
        using(var other=Process.Start(Path.Combine(Root,"JumpMasterPractice.exe"))){
            try{
                if(!other.WaitForInputIdle(5000))throw new Exception("Second sample did not open.");
                await OpenPractice();
                if(!Practice.IsVisible || Scope.SelectedIndex<1 || mode!=1 || Prompt.Text!="Show me Add star" ||
                   !identities[Scope.SelectedIndex].StartsWith(practiceWindow.Id+"-") || Busy)
                    throw new Exception("Wrong practice target, prompt or mode.");
                Snapshot("practice-launcher");
                Prompt.Clear();
                var first=practiceWindow;
                await OpenPractice();
                if(first!=practiceWindow)throw new Exception("Duplicate practice process.");
            }finally{
                other.CloseMainWindow();
                if(practiceWindow!=null && !practiceWindow.HasExited)practiceWindow.CloseMainWindow();
            }
        }
    }
    async Task OpenPractice(){
        if(openingPractice || Busy || live || paused || reviewing || speech!=null || cfg.Vendor!=7)return;
        if(!String.IsNullOrWhiteSpace(Prompt.Text)){
            Add("Practice","Finish or clear the current draft before opening a practice window.");
            return;
        }
        openingPractice=true;
        int original=epoch;
        try{
            if(practiceWindow==null || practiceWindow.HasExited){
                if(practiceWindow!=null)practiceWindow.Dispose();
                practiceWindow=null;
                practiceWindow=Process.Start(new ProcessStartInfo(Path.Combine(Root,"JumpMasterPractice.exe")){
                    UseShellExecute=false,WorkingDirectory=Root
                });
            }
            var p=practiceWindow;
            for(int i=0;i<60 && !p.HasExited && p.MainWindowHandle==IntPtr.Zero;i++){
                await Task.Delay(80);
                p.Refresh();
            }
            // Never redirect an in-progress request or select an existing
            // namesake. Only the instance launched here is a practice target.
            if(closing || original!=epoch || Busy || live || paused || reviewing || speech!=null ||
               !Home.IsVisible || cfg.Vendor!=7 || !String.IsNullOrWhiteSpace(Prompt.Text))return;
            if(p.HasExited || p.MainWindowHandle==IntPtr.Zero)throw new InvalidOperationException();
            string identity=p.Id+"-"+p.StartTime.ToFileTimeUtc();
            Apps();
            int index=identities.IndexOf(identity);
            if(index<1)throw new InvalidOperationException();
            Scope.SelectedIndex=index;
            SetMode(1);
            Prompt.Text="Show me Add star";
            Add("Practice","Start with Guide. The practice window only counts stars. Bring it into view to see the pointer.");
            Prompt.Focus();
        }catch(Exception){
            Add("Practice","Could not select the sample window. Check that JumpMasterPractice.exe is beside JumpMaster.exe and try again.");
        }finally{openingPractice=false;}
    }
    void Apps(){
        Scope.Items.Clear(); identities.Clear(); identities.Add("");
        Scope.Items.Add(Demo?"Simulated screen":cfg.Vendor==7?"Choose one app":"Primary screen"); Scope.SelectedIndex=0;
        if(Demo)return;
        int selfId=Process.GetCurrentProcess().Id;
        foreach(var p in Process.GetProcesses()){
            using(p)try{
                if(testing && p.ProcessName!="JumpMasterPractice")continue;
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
        if(label=="Jump Master" || label=="Result" || label=="Preview" || label=="Plan" || label=="Action"){
            if(label=="Jump Master" || label=="Result" || label=="Preview")answer=message;
            if((label!="Result" && label!="Preview") || String.IsNullOrEmpty(response) || !response.StartsWith("Jump Master  ·  "))
                response=label+"  ·  "+message;
            if(Floating && label=="Jump Master")Expand(true);
            if(Busy && !expanded && (label=="Action" || label=="Plan"))Caption(currentTask);
        }
        if(Floating && expanded)UpdateFloat();
        var row=new Grid { Margin=new Thickness(1,4,0,4) };
        row.ColumnDefinitions.Add(new ColumnDefinition{Width=new GridLength(86)});
        row.ColumnDefinitions.Add(new ColumnDefinition());
        var title=new TextBlock { Text=label, Foreground=Ink(label=="Issue"?"#FFAC98":"#75DECA"), FontWeight=FontWeights.SemiBold };
        var body=new TextBlock { Text=message, TextWrapping=TextWrapping.Wrap, Foreground=Ink("#CBD5DF"),LineHeight=21 };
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
        if(Busy || paused)return;
        Forget(); Prompt.Clear(); Feed.Children.Clear();Silence();UpdateFloat();
    }
    bool ApproveTask(string task,string disclosure){
        var owner=Floating?bubble:win;
        var review=new Window{Title="Jump Master",Owner=owner,ShowInTaskbar=false,
            WindowStartupLocation=WindowStartupLocation.CenterScreen,Width=455,SizeToContent=SizeToContent.Height,
            ResizeMode=ResizeMode.NoResize,Background=Ink("#151A20"),Foreground=Brushes.White,FontSize=14};
        var stack=new StackPanel{Margin=new Thickness(22)};
        stack.Children.Add(new TextBlock{Text=mode==2?"Allow actions in this app?":"Review screen sharing",FontSize=21,FontWeight=FontWeights.SemiBold});
        var request=new TextBlock{Text=task,TextWrapping=TextWrapping.Wrap,Foreground=Ink("#84ECD8"),Margin=new Thickness(0,14,0,0)};
        stack.Children.Add(new ScrollViewer{MaxHeight=96,Content=request,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
        stack.Children.Add(new TextBlock{Text=disclosure,TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,16,0,20),Foreground=Ink("#D5DFE7")});
        gestures=null;
#if GESTURE_TEST
        if(mode==2 && (cfg.Vendor==5 || cfg.Vendor==6) && Scope.SelectedIndex>0 && Scope.SelectedItem.ToString().StartsWith("freefall-fixture ")){
            gestures=new CheckBox{Content="Allow real pointer clicks and drags in this test window once",Foreground=Brushes.White,Margin=new Thickness(0,0,0,18)};
            stack.Children.Add(gestures);
        }
#endif
        var buttons=new StackPanel{Orientation=Orientation.Horizontal,HorizontalAlignment=HorizontalAlignment.Right};
        var cancel=Tool("Cancel","Cancel",delegate{review.DialogResult=false;},false);
        cancel.IsCancel=true;cancel.Foreground=Brushes.White;cancel.Margin=new Thickness(0,0,10,0);
        var accept=Tool(mode==2?"Allow this task":"Start "+Modes[mode],"Approve this task",delegate{review.DialogResult=true;},false);
        accept.Background=Ink("#78EBD5");accept.Padding=new Thickness(14,10,14,10);
        buttons.Children.Add(cancel);buttons.Children.Add(accept);stack.Children.Add(buttons);review.Content=stack;
        review.Loaded+=delegate{cancel.Focus();};
        consentWindow=review;
        try{return review.ShowDialog()==true;}finally{consentWindow=null;}
    }
    void Stop(){
        if(live){Disconnect("");return;}
        paused=false;
        if(!Busy){cancelled=true;Status.Text="Stopped";response="";PauseState();return;}
        StopWorker();
    }
    void StopWorker(){
        if(worker==null)return;
        cancelled=true;DismissReview();
        try{ if(!worker.HasExited)worker.Kill(); }catch(InvalidOperationException){}
    }
    async Task Run(bool resume=false){
        if(paused && !resume)return;
        bool inSession=live;
        if(live && !ScopeAlive()){Disconnect("Select the app again.");return;}
        disconnected=false;
        if(Busy || speech!=null || reviewing || replacing)return;
        var task=Prompt.Text.Trim();
        if(Demo && task=="")task="Show a simulated example";
        if(task==""){if(Floating)draft.Focus();else Prompt.Focus();return;}
        if(task.Equals("clear annotations",StringComparison.OrdinalIgnoreCase) ||
           task.Equals("clear drawings",StringComparison.OrdinalIgnoreCase)){ClearMark();Prompt.Clear();return;}
        int index=Scope.SelectedIndex;
        if(index<0 || (index==0 && (mode==2 || cfg.Vendor==7))){Add("Issue","Choose one app from the list. Use the refresh button if it’s missing.");return;}
        string scope=(string)Scope.SelectedItem, name=index==0?"":scope.Substring(0,scope.LastIndexOf("   ·   ",StringComparison.Ordinal));
        string keyScope=cfg.Vendor+"|"+cfg.Models[cfg.Vendor]+"|"+identities[index];
        string prior=cfg.Vendor!=7 && keyScope==identityKey && (DateTime.UtcNow-previousAt).TotalMinutes<10?previous:"";
        if(resume){
            prior=("Interrupted. Inspect the current screen. Preserve manual edits. Do not repeat acknowledged actions. If uncertain, ask. Completed steps: "+completed+"\n"+prior);
            prior=prior.Substring(0,Math.Min(1250,prior.Length));
        }
        if(!Demo && (!live || mode==2 || resume)){
            if(cfg.Vendor<5 && String.IsNullOrWhiteSpace(cfg.Keys[cfg.Vendor])){Restore();Edit();Secret.Focus();return;}
            string message=Current+" ("+cfg.Models[cfg.Vendor]+") will receive your request and "+(index==0?"screenshots of your entire primary display.":"visible windows and accessible controls of "+scope+".")+
             "\n\n"+(mode==2?"Allow Jump Master to click and type in this app for this task? Sensitive steps require separate approval.":"This session cannot click or type.")+
             "\n\nPress Esc twice or use Stop. Esc may not work while an administrator window has focus.";
            if(cfg.Vendor==7)message="Jump Master will read visible windows and controls in "+scope+
                " on this PC. No model or network is used.\n\n"+(mode==2?"Allow this command to act in the selected app?":"No input will be sent.");
            if(cfg.Vendor!=7 && (prior.Length>0 || !String.IsNullOrEmpty(cfg.Instructions)))
                message+="\n\nIncludes "+(prior.Length>0?"recent requests and replies":"")+(prior.Length>0 && !String.IsNullOrEmpty(cfg.Instructions)?" and ":"")+(!String.IsNullOrEmpty(cfg.Instructions)?"custom instructions":"")+".";
            reviewing=true;
            try{
                if(!ApproveTask(task,message))return;
            }finally{reviewing=false;}
        }
        if(inSession && (!live || !ScopeAlive()))return;
        long gesture=0;
        if(!inSession && !Demo && gestures!=null && gestures.IsChecked==true){
            try{
                using(var p=Process.GetProcessById(Int32.Parse(identities[index].Split('-')[0]))){
                    var hwnd=p.MainWindowHandle;
                    if(p.Id+"-"+p.StartTime.ToFileTimeUtc()!=identities[index] || hwnd==IntPtr.Zero || !SetForegroundWindow(hwnd))
                        throw new Exception("Unable to focus the test window.");
                    gesture=hwnd.ToInt64();
                }
            }catch(Exception ex){Add("Issue",ex.Message);return;}
        }
        localEsc=lastEsc=DateTime.MinValue;
        paused=false;
        if(!resume)completed="";
        int runEpoch=epoch;
        currentTask=task;lastError=response=answer="";Prompt.Clear();
        if(prior=="")Feed.Children.Clear();
        ClearMark(); Silence();
        finished=failed=cancelled=false;
        Clear.IsEnabled=Settings.IsEnabled=Provider.IsEnabled=Options.IsEnabled=Prompt.IsEnabled=Mic.IsEnabled=false;
        Go.Content="Stop  ■"; Go.Background=Ink("#FFAC98");
        Status.Text=Demo?"Running offline demo":"Sharing with "+Current+"  ·  "+scope;
        Add("Request",task);
        var start=new ProcessStartInfo(Path.Combine(Root,"runtime","python.exe"),"-I -B bridge.py"){
            UseShellExecute=false,CreateNoWindow=true,WorkingDirectory=Path.Combine(Root,"runtime"),
            RedirectStandardInput=true,RedirectStandardOutput=true,RedirectStandardError=true,StandardOutputEncoding=Encoding.UTF8 };
        try{
            var request=json.Serialize(new {vendor=Vendors[cfg.Vendor],model=cfg.Models[cfg.Vendor],key=cfg.Keys[cfg.Vendor],task,context=prior,instructions=cfg.Instructions,desktop=true,gesture,mode=Modes[mode],app=name,identity=identities[index],approved=true});
            if(live){CancelPreview();dispatchAt=speechClock.ElapsedMilliseconds;}
            using(worker=Process.Start(start)){
                PauseState();if(Floating)Expand(false);else UpdateFloat();
                var errors=worker.StandardError.ReadToEndAsync();
                var bytes=Encoding.UTF8.GetBytes(request+"\n");
                worker.StandardInput.BaseStream.Write(bytes,0,bytes.Length); worker.StandardInput.BaseStream.Flush();
                string line;
                while((line=await worker.StandardOutput.ReadLineAsync())!=null){
                    if(cancelled || epoch!=runEpoch)continue;
                    var data=json.Deserialize<Dictionary<string,object>>(line);
                    string kind=(string)data["kind"], msg=(string)data["text"];
                    switch(kind){
                        case "completed": completed=(msg+"\n"+completed);completed=completed.Substring(0,Math.Min(750,completed.Length));break;
                        case "paused": paused=true;StopWorker();break;
                        case "review": ReviewAction(scope,msg,(string)data["id"],(System.Collections.IList)data["region"]);break;
                        case "dismiss": if(challenge==(string)data["id"])DismissReview();break;
                        case "preview": Status.Text="Pointer preview  ·  "+msg; Caption(msg);break;
                        case "step": Add(mode==2?"Action":"Plan",msg); break;
                        case "summary": Add(mode==0?"Preview":"Result",Friendly(msg)); break;
                        case "reply": Add("Jump Master",msg); if(cfg.Speak)ReadAloud(msg); break;
                        case "point": if(!Demo && cfg.Marks)Mark((int)data["x"],(int)data["y"],msg);break;
                        case "error": failed=true; Add("Issue",msg.Contains("stale_target")?"The screen or control changed. Check the app and try again.":msg);break;
                        case "stopped":cancelled=true;break;
                        case "done":finished=true;break;
                    }
                }
                await errors; worker.WaitForExit();
                if((!finished || worker.ExitCode!=0) && !cancelled && !failed){failed=true;Add("Issue","The engine stopped. Check that the runtime folder is intact.");}
            }
        }catch(Exception e){if(!cancelled && epoch==runEpoch){failed=true;Add("Issue",e.Message);}}
        finally{
            DismissReview();worker=null;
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
            Go.Background=Ink("#78EBD5");if(!paused)SetMode(mode);
            Status.Text=(cancelled?"Stopped":failed?"Check session activity":"Finished")+"  ·  Nothing is being shared";
            if(live && (failed || cancelled || paused)){
                bool keepPause=paused;
                if(keepPause)paused=false;
                Disconnect(failed?"Voice ended. Check session activity.":"");
                paused=keepPause;
            }
            PauseState();
        }
    }
}
