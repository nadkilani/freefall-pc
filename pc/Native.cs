using System;
using System.Linq;
using System.Runtime.InteropServices;
using System.Speech.Recognition;
using System.Speech.Synthesis;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Shapes;
using System.Windows.Threading;

partial class Desktop {
    [DllImport("user32.dll")] static extern bool RegisterHotKey(IntPtr h,int id,uint modifiers,uint key);
    [DllImport("user32.dll")] static extern bool UnregisterHotKey(IntPtr h,int id);
    [DllImport("user32.dll")] static extern short GetAsyncKeyState(int key);
    [DllImport("user32.dll")] static extern int GetWindowLong(IntPtr h,int index);
    [DllImport("user32.dll")] static extern int SetWindowLong(IntPtr h,int index,int val);
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr h,int attr,ref int val,int size);
    IntPtr handle;
    Window bubble;

    SpeechRecognitionEngine speech;
    SpeechSynthesizer speaker;
    bool recording, viaKey;
    int hot;
    DateTime began;
    readonly DispatcherTimer timer=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(60)};
    readonly DispatcherTimer hide=new DispatcherTimer{Interval=TimeSpan.FromSeconds(3)};
    readonly DispatcherTimer pausedKeys=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(35)};
    DateTime lastEsc,localEsc;
    bool EscapeTask(){
        if(!Busy && !paused)return false;
        var now=DateTime.UtcNow;
        if((now-localEsc).TotalMilliseconds<=1000){localEsc=DateTime.MinValue;Stop();}
        else localEsc=now;
        return true;
    }
    bool escDown;
    void NativeSetup(){
        pausedKeys.Tick+=delegate{
            if(!paused){pausedKeys.Stop();return;}
            bool down=GetAsyncKeyState(27)<0;
            if(down && !escDown){
                if((DateTime.UtcNow-lastEsc).TotalMilliseconds<=1000)Stop();
                lastEsc=DateTime.UtcNow;
            }
            escDown=down;
        };
        handle=new WindowInteropHelper(win).Handle;
        int dark=1;
        DwmSetWindowAttribute(handle,20,ref dark,4);
        HwndSource.FromHwnd(handle).AddHook(OnMessage);
        timer.Tick+=delegate{
            if((viaKey && (GetAsyncKeyState(hot)>=0 || GetAsyncKeyState(17)>=0 || GetAsyncKeyState(18)>=0)) ||
               (DateTime.UtcNow-began).TotalSeconds>45) EndVoice();
        };
        hide.Tick+=delegate{ClearMark();};
        Mic.ToolTip="Hold to dictate locally. Release and review the transcript before running.";
        Mic.PreviewMouseLeftButtonDown+=(s,e)=>{e.Handled=true;Mic.CaptureMouse();BeginVoice(false);};
        Mic.PreviewMouseLeftButtonUp+=(s,e)=>{e.Handled=true; Mic.ReleaseMouseCapture();EndVoice();};
        Mic.LostMouseCapture+=delegate{if(!viaKey)EndVoice();};
        RegisterTalk();
    }
    static readonly string[] OpenKeys={"Automatic","Ctrl + Space","Ctrl + Shift + Space","Alt + Shift + Space","Tray and button only"};
    static readonly uint[] OpenModifiers={0,2,6,5};
    System.Windows.Forms.ToolStripItem companionItem;
    bool ShortcutAvailable(int index){
        if(index<1 || index>3 || testing || summon==OpenKeys[index])return true;
        if(!RegisterHotKey(handle,104,0x4000|OpenModifiers[index],32))return false;
        UnregisterHotKey(handle,104);
        return true;
    }
    void ShowShortcutNote(){
        int index=CompanionKey.SelectedIndex;
        ShortcutNote.Text=!ShortcutAvailable(index)?OpenKeys[index]+" is unavailable in Windows.":
            index==0?"Automatic tries Ctrl + Space, Ctrl + Shift + Space and Alt + Shift + Space.":
            index==4?"Jump Master will leave these shortcuts available for other apps.":"Press again when idle to hide the companion.";
    }
    void RegisterTalk(){
        UnregisterHotKey(handle,102);
        hot=new[]{32,86,70,0}[cfg.Shortcut];
        bool ok=false;
        if(hot!=0)foreach(int key in new[]{hot,86,70,32}.Distinct()){
            if(testing || RegisterHotKey(handle,102,0x4003,(uint)key)){hot=key;ok=true;break;}
        }
        string talk=ok?"Hold Ctrl + Alt + "+(hot==32?"Space":((char)hot).ToString()):"Hold mic";
        UnregisterHotKey(handle,103);
        string open="";
        for(int i=1;i<=3;i++){
            if(cfg.OpenShortcut!=0 && cfg.OpenShortcut!=i)continue;
            if(testing || RegisterHotKey(handle,103,0x4000|OpenModifiers[i],32)){open=OpenKeys[i];break;}
        }
        if(companionItem!=null)companionItem.Text=open==""?"Floating assistant":"Floating assistant    "+open;
        Hotkey.Text=talk+" to talk";
        OpenBar.ToolTip=open==""?"Open floating assistant":"Open floating assistant  •  "+open;
        Sub.ToolTip=OpenBar.ToolTip;
        if(open=="" && cfg.OpenShortcut>0 && cfg.OpenShortcut<4)
            Hotkey.Text=OpenKeys[cfg.OpenShortcut]+" unavailable";
        summon=open;
        if(launcher!=null)launcher.Text=open==""?"Use tray to open":"Open with "+open;
    }
    IntPtr OnMessage(IntPtr h,int msg,IntPtr p,IntPtr l,ref bool handled){
        if((paused || live) && msg==0x312 && p.ToInt32()==102)return IntPtr.Zero;
        if(msg!=0x312 || Prefs.Visibility==Visibility.Visible || reviewing)return IntPtr.Zero;
        if(p.ToInt32()==103){
            handled=true;
            if(Floating && expanded && !Busy)HideCompanion();
            else Compact();
        }else if(p.ToInt32()==102 && !recording){
            handled=true; Compact(); BeginVoice(true);
        }
        return IntPtr.Zero;
    }
    async System.Threading.Tasks.Task CheckVoice(){
        // Exercise the same recognizer and draft updates without touching a microphone.
        using(var wav=new System.IO.MemoryStream())
        using(var synth=new SpeechSynthesizer()){
            synth.SetOutputToWaveStream(wav);
            synth.Speak("Scroll down.");
            synth.SetOutputToNull();
            wav.Position=0;
            Compact();
            BeginVoice(false,wav);
            for(int i=0;speech!=null && i<150;i++)await System.Threading.Tasks.Task.Delay(80);
            if(speech!=null || Busy || String.IsNullOrWhiteSpace(draft.Text))
                throw new Exception("Voice check failed. "+lastError);
            System.IO.File.WriteAllText("voice-check.txt",draft.Text);
        }
    }
    void BeginVoice(bool key,System.IO.Stream testAudio=null){
        if(recording || speech!=null || reviewing)return;
        try{
            Silence();
            var available=SpeechRecognitionEngine.InstalledRecognizers();
            if(available.Count==0)throw new Exception("Install a Windows speech language to dictate.");
            var info=available.FirstOrDefault(x=>x.Culture.Equals(System.Globalization.CultureInfo.CurrentUICulture))??available[0];
            speech=new SpeechRecognitionEngine(info);
            speech.LoadGrammar(new DictationGrammar());
            if(testing && testAudio!=null)speech.SetInputToWaveStream(testAudio);
            else speech.SetInputToDefaultAudioDevice();
            speech.SpeechHypothesized+=(s,e)=>win.Dispatcher.BeginInvoke(new Action(()=>{
                if(speech==s && recording && Floating)Caption(e.Result.Text);
            }));
            speech.AudioLevelUpdated+=(s,e)=>audioLevel=e.AudioLevel;
            speech.SpeechRecognized+=(s,e)=>win.Dispatcher.BeginInvoke(new Action(()=>{
                if(speech!=s)return; Prompt.Text=(Prompt.Text+" "+e.Result.Text).Trim();Prompt.CaretIndex=Prompt.Text.Length;
            }));
            speech.RecognizeCompleted+=(s,e)=>win.Dispatcher.BeginInvoke(new Action(()=>{
                if(speech!=s)return;
                DisposeVoice();
                if(e.Error!=null)Add("Issue",e.Error.Message);
                if(Floating){Expand(true);draft.Focus();} UpdateFloat();
                Status.Text="Microphone off  ·  Review your request";
            }));
            began=DateTime.UtcNow; viaKey=key;recording=true;
            speech.RecognizeAsync(RecognizeMode.Multiple);
            timer.Start(); UpdateFloat(); Status.Text="Listening locally  ·  Release to finish";Mic.Background=Ink("#AA404E");
        }catch(Exception e){ DisposeVoice(); Add("Voice","Check Windows speech and microphone permissions. "+e.Message); }
    }
    void DisposeVoice(){
        timer.Stop();recording=false;audioLevel=0;Mic.Background=Ink("#232931");
        var old=speech;speech=null;if(old!=null)old.Dispose(); UpdateFloat();
    }
    void EndVoice(){
        if(!recording)return;
        timer.Stop();recording=false;Status.Text="Finishing dictation…";
        try{speech.RecognizeAsyncStop();}catch{DisposeVoice();}
    }
    void Silence(){if(speaker!=null)speaker.SpeakAsyncCancelAll();}
    void ReadAloud(string text){
        try{if(speaker==null)speaker=new SpeechSynthesizer();speaker.SpeakAsync(text);}
        catch(Exception e){Add("Voice",e.Message);}
    }
    void Restore(){
        Disconnect("");
        if(Floating){EndVoice();bubble.Hide();}
        win.Show();win.WindowState=WindowState.Normal;win.Activate();Prompt.Focus();
    }
    readonly System.Collections.Generic.Queue<Window> arrows=new System.Collections.Generic.Queue<Window>();
    void ClearMark(){
        hide.Stop();
        while(arrows.Count>0)arrows.Dequeue().Close();
    }
    void Mark(int x,int y,string label=""){
        var screen=System.Windows.Forms.Screen.PrimaryScreen.Bounds;
        if(!screen.Contains(x,y))return;
        var source=PresentationSource.FromVisual(Floating?bubble:win);
        if(source==null || source.CompositionTarget==null)return;
        var scale=source.CompositionTarget.TransformFromDevice;
        var at=scale.Transform(new Point(x,y));
        bool left=at.X>SystemParameters.PrimaryScreenWidth-325;
        bool down=at.Y<105;
        double dx=left?-1:1, dy=down?1:-1;
        double ox=left?310:24,oy=down?24:100;
        if(mode!=1 || label.Length==0)ClearMark();
        while(arrows.Count>=5)arrows.Dequeue().Close();
        var canvas=new Canvas{IsHitTestVisible=false};
        var ring=new Ellipse{Width=30,Height=30,Stroke=Ink("#33DEFF"),StrokeThickness=2,Fill=Ink("#331BC9FA")};
        Canvas.SetLeft(ring,ox-15);Canvas.SetTop(ring,oy-15);canvas.Children.Add(ring);
        var path=new Path{Data=Geometry.Parse("M15,15 Q48,16 73,48 M15,15 L25,10 M15,15 L20,26"),Stroke=Ink("#51E2FF"),StrokeThickness=2.6,
            StrokeStartLineCap=PenLineCap.Round,StrokeEndLineCap=PenLineCap.Round,RenderTransform=new ScaleTransform(dx,dy)};
        Canvas.SetLeft(path,ox);Canvas.SetTop(path,oy);canvas.Children.Add(path);
        if(label.Length>0){
            var text=Label(label,14,"#152434");text.MaxWidth=190;text.FontWeight=FontWeights.SemiBold;
            var note=new Border{Child=text,Background=Ink("#F4FFFFFF"),CornerRadius=new CornerRadius(10),Padding=new Thickness(10,6,10,6)};
            note.Measure(new Size(225,65));
            Canvas.SetLeft(note,ox+dx*68-(left?note.DesiredSize.Width:0));Canvas.SetTop(note,oy+dy*50-16);
            canvas.Children.Add(note);
        }
        var marker=new Window{WindowStyle=WindowStyle.None,AllowsTransparency=true,Background=Brushes.Transparent,
            Left=at.X-ox,Top=at.Y-oy,Width=340,Height=128,ShowInTaskbar=false,Topmost=true,ShowActivated=false,
            ResizeMode=ResizeMode.NoResize,Content=canvas};
        marker.SourceInitialized+=delegate{
            var h=new WindowInteropHelper(marker).Handle;SetWindowLong(h,-20,GetWindowLong(h,-20)|0x08000020);
            SetWindowDisplayAffinity(h,0x11);
        };
        arrows.Enqueue(marker);marker.Show();
        if(SystemParameters.ClientAreaAnimation){
            var duration=TimeSpan.FromMilliseconds(240);
            marker.BeginAnimation(Window.LeftProperty,new System.Windows.Media.Animation.DoubleAnimation(at.X-ox+dx*28,at.X-ox,duration));
            marker.BeginAnimation(Window.OpacityProperty,new System.Windows.Media.Animation.DoubleAnimation(.12,1,duration));
        }
        hide.Stop();hide.Interval=TimeSpan.FromSeconds(mode==1?12:2);hide.Start();
    }
    void Cleanup(){
        Disconnect("");
        if(!testing){
            Microsoft.Win32.SystemEvents.SessionSwitch-=OnSession;
            Microsoft.Win32.SystemEvents.PowerModeChanged-=OnPower;
        }
        UnregisterHotKey(handle,102); UnregisterHotKey(handle,103); ClearMark();DisposeVoice();Silence();
        if(speaker!=null)speaker.Dispose();
        if(bubble!=null)bubble.Close();
    }
}
