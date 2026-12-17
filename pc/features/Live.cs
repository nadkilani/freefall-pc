using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Shapes;

// Live voice: one realtime model hears the microphone, watches the screen and
// acts while you talk, and speaks its replies.
//
// A Live session is a run with no task text (App.cs Run, plan.Live) and the
// request fields `live {provider, model, speak}` and `live_key`. It uses the
// chosen mode and scope like any task. While it runs this app owns the
// microphone and the speaker (LiveAudio.cs): about 40 ms of PCM16 24 kHz mono
// per `audio` control line, and `voice` lines played as they come. The worker
// says what was said (`live_text`), whether Live is on (`live_state`) and when
// the person talked over the reply (`live_activity` interrupted: queued voice
// is dropped at once).
//
// Start: the Live control on the home screen or in the companion, the talk
// shortcut when a Live key is set, or the wake word in a hands-free session.
// End: End, Stop, Esc twice (the native client) or the worker ending. No time
// limit and no dialog per session: what is shared is shown once (App.cs).
//
// Echo: with speakers the microphone is not sent while the reply plays (and
// for a short tail after); with Headphones on it is always sent, so the person
// can talk over the reply.
//
// Also here, for Drive: the pointer marker that shows where the next click
// goes (`cursor`), the review window that does not take focus from the app
// being driven (Session.cs asks ReviewTakesFocus), and the stuck-key guard
// when a Drive or Live worker ends.
partial class Desktop {
    public partial class Profile {
        public int LiveProvider;              // LiveRules.Providers: 0 Gemini live
        public string LiveKey="";             // "" uses the saved Gemini or OpenAI key
        public bool LiveSpeak=true, LiveHeadphones;
    }

    bool liveStarting;                        // the next Run is a Live session
    ILiveMicrophone liveMic;
    LiveVoice liveVoice;
    bool liveOn, liveMuted;                   // a Live session runs; its microphone is muted
    long liveSeq;
    readonly Stopwatch liveClock=Stopwatch.StartNew();
    // Seams: the self-test gives a WAV microphone and a null speaker.
    Func<ILiveMicrophone> newLiveMicrophone=delegate{return new WaveInMicrophone();};
    Func<ILiveSpeaker> newLiveSpeaker=delegate{return new WaveOutSpeaker();};

    ComboBox liveProviderBox;
    PasswordBox liveKeyBox;
    CheckBox liveSpeakBox, liveHeadphonesBox;
    Button liveHome, liveBar, liveMuteBar;

    string LiveName{get{return LiveRules.ProviderNames[LiveRules.ProviderIndex(cfg.LiveProvider)];}}
    string LiveKeyNow{get{return LiveRules.KeyFor(cfg.LiveProvider,cfg.LiveKey,cfg.Keys);}}
    bool LiveReady{get{return !Demo && LiveKeyNow!="";}}

    void Init_Live(){
        AddSettingsSection("Live voice",140,delegate{
            liveProviderBox=Ui.Choice("Live model service",LiveRules.ProviderNames);
            liveKeyBox=Ui.SecretField("Live key",1024);
            liveSpeakBox=Ui.Toggle("Speak replies");
            liveHeadphonesBox=Ui.Toggle("Headphones: talk over the reply");
            return Ui.Rows(Ui.Field("Live model service",liveProviderBox),
                Ui.Field("Live key",liveKeyBox,Ui.Note("Leave empty to use the saved Gemini or OpenAI key.")),
                liveSpeakBox,liveHeadphonesBox);
        },delegate(Profile p){
            liveProviderBox.SelectedIndex=LiveRules.ProviderIndex(p.LiveProvider);
            liveKeyBox.Password=p.LiveKey??"";
            liveSpeakBox.IsChecked=p.LiveSpeak;liveHeadphonesBox.IsChecked=p.LiveHeadphones;
        },delegate(Profile p){
            p.LiveProvider=Math.Max(0,liveProviderBox.SelectedIndex);
            p.LiveKey=liveKeyBox.Password.Trim();
            p.LiveSpeak=liveSpeakBox.IsChecked==true;p.LiveHeadphones=liveHeadphonesBox.IsChecked==true;
        },null);

        AddRequestFields(delegate(RunPlan plan,Dictionary<string,object> request){
            if(plan.Live)LiveRules.AddLive(request,cfg.LiveProvider,"",cfg.LiveSpeak,LiveKeyNow);
        });
        TaskStarting+=delegate(RunPlan plan){if(plan.Live)OpenLive();};
        TaskEnded+=delegate(TaskResult r){
            bool wasLive=liveOn;
            CloseLive();
            HideCursorMark();
            if(wasLive || r.Mode==3)ReleaseStuckKeys();
        };
        On("voice",e=>LiveVoiceIn(e.Data));
        On("live_activity",e=>{if(Flag(e.Data,"interrupted") && liveVoice!=null)liveVoice.Interrupt();});
        On("live_state",e=>{
            object error;
            if(!Flag(e.Data,"on") && e.Data.TryGetValue("error",out error) && error is string && ((string)error).Length>0)Add("Issue",(string)error);
            LiveShow();
        });
        On("live_text",e=>LiveText(e.Data));
        On("cursor",e=>CursorMark(e.Data));

        // The Live control on the home screen, beside the microphone.
        liveHome=Ui.Plain("Live","Start or end live voice",delegate{StartOrEndLive();});
        liveHome.Margin=Theme.Before;
        var row=Mic.Parent as DockPanel;
        if(row!=null)row.Children.Insert(row.Children.IndexOf(Hotkey)+1,liveHome);
        SettingsSaved+=LiveShow;HomeReset+=LiveShow;ScopeChanged+=LiveShow;
        TaskStarting+=delegate{LiveShow();};TaskEnded+=delegate{LiveShow();};
        LiveShow();
    }
    // The companion bar's Live and Mute buttons (Companion.cs CreateCompanion places them).
    void LiveBarSetup(){
        liveBar=Ui.Plain("Live","Start or end live voice",delegate{StartOrEndLive();});
        liveMuteBar=Ui.Plain("Mute","Mute or unmute the microphone",ToggleLiveMute);
    }
    static bool Flag(Dictionary<string,object> data,string name){
        object v;return data!=null && data.TryGetValue(name,out v) && v is bool && (bool)v;
    }

    async void StartOrEndLive(){
        try{await StartLiveVoice();}catch(Exception e){Add("Issue",e.Message);}
    }
    // Start a Live session, or end the one running.
    async Task StartLiveVoice(){
        if(liveOn){EndLiveVoice();return;}
        if(Busy || paused || reviewing || speech!=null || recording)return;
        if(!LiveReady){
            Restore();Edit();
            if(Demo)Vendor.Focus();else liveKeyBox.Focus();
            return;
        }
        if(live)Disconnect("");   // hands-free gives the microphone to Live
        liveStarting=true;
        try{await Run();}finally{liveStarting=false;}
    }
    void EndLiveVoice(){
        if(!liveOn)return;
        Send("live_stop");
        Stop();
    }

    // ---- devices
    void OpenLive(){
        liveOn=true;liveMuted=false;liveSeq=0;
        ILiveSpeaker speaker;
        try{speaker=newLiveSpeaker();}
        catch(Exception e){speaker=new NullSpeaker();Add("Voice","Replies are not spoken: "+e.Message);}
        liveVoice=new LiveVoice(speaker,()=>liveClock.Elapsed.TotalMilliseconds);
        OpenLiveMic();
        LiveShow();
    }
    void OpenLiveMic(){
        if(!liveOn || liveMuted || (liveMic!=null && liveMic.Open))return;
        try{
            liveMic=newLiveMicrophone();
            var mic=liveMic;
            liveMic.Start(chunk=>win.Dispatcher.BeginInvoke(new Action(delegate{if(liveMic==mic)LiveAudioOut(chunk);})),
                why=>win.Dispatcher.BeginInvoke(new Action(delegate{if(liveMic==mic)LiveMicFailed(why);})));
        }catch(Exception e){LiveMicFailed(e.Message);}
    }
    void LiveMicFailed(string why){
        CloseLiveMic();liveMuted=true;
        Add("Voice","The microphone is off. "+why);
        LiveShow();
    }
    void CloseLiveMic(){
        var mic=liveMic;liveMic=null;
        if(mic!=null)try{mic.Dispose();}catch(Exception){}
    }
    // When a Live worker ends, for any reason: the microphone and the speaker close.
    void CloseLive(){
        liveOn=liveMuted=false;
        CloseLiveMic();
        var v=liveVoice;liveVoice=null;
        if(v!=null)try{v.Dispose();}catch(Exception){}
        ClearState("live");
    }
    void ToggleLiveMute(){
        if(!liveOn)return;
        liveMuted=!liveMuted;
        if(liveMuted)CloseLiveMic();else OpenLiveMic();
        LiveShow();
    }
    // One microphone chunk to the worker, unless muted or the reply is playing on speakers.
    bool LiveAudioOut(byte[] pcm){
        if(!liveOn || !Busy || liveVoice==null)return false;
        if(!LiveRules.SendMicrophone(liveMuted,cfg.LiveHeadphones,liveVoice.Playing))return false;
        return Send("audio",new Dictionary<string,object>{{"pcm",Convert.ToBase64String(pcm)},{"seq",++liveSeq}});
    }
    void LiveVoiceIn(Dictionary<string,object> data){
        object pcm;
        if(liveVoice==null || !data.TryGetValue("pcm",out pcm) || !(pcm is string))return;
        byte[] bytes;
        try{bytes=Convert.FromBase64String((string)pcm);}catch(FormatException){return;}
        liveVoice.Play(bytes);
    }
    void LiveText(Dictionary<string,object> data){
        object role,text;
        if(!data.TryGetValue("text",out text) || !(text is string) || ((string)text).Trim()=="")return;
        data.TryGetValue("role",out role);
        string words=((string)text).Trim();
        if(Flag(data,"final"))Add((role as string)=="user"?"You":"Jump Master",words);
        else{response=words;UpdateFloat();}
    }

    // ---- what the person sees
    void LiveShow(){
        if(liveHome!=null){
            liveHome.Visibility=Show(!Demo && (!Busy || liveOn) && !paused);
            liveHome.Content=liveOn?"End":"Live";
        }
        if(liveOn)SetState("live",LiveRules.MicState(liveMic!=null && liveMic.Open,liveMuted),StateBusy+50);
        else ClearState("live");
        LiveBarShow();
    }
    void LiveBarShow(){
        if(liveBar==null)return;
        liveBar.Content=liveOn?"End":"Live";
        liveBar.Visibility=Show(!Demo && (liveOn || (!Busy && !paused && speech==null)));
        liveMuteBar.Visibility=Show(liveOn);
        liveMuteBar.Content=liveMuted?"Unmute":"Mute";
    }

    // ---- Drive: the review window does not take focus from the app being driven
    bool ReviewTakesFocus{get{return mode!=3 && !liveOn;}}

    // ---- Drive: where the next click goes (`cursor {x, y, state}`, physical pixels)
    Window cursorMark;
    void CursorMark(Dictionary<string,object> data){
        object x,y,state;
        if(Demo || !cfg.Marks || !data.TryGetValue("x",out x) || !data.TryGetValue("y",out y))return;
        data.TryGetValue("state",out state);
        double px,py;
        try{px=Convert.ToDouble(x);py=Convert.ToDouble(y);}catch(Exception){return;}
        if((state as string)=="done" || (state as string)=="idle"){HideCursorMark();return;}
        var at=LiveRules.MarkerAt(MonitorsNow(),px,py,Theme.MarkRing);
        if(at==null){HideCursorMark();return;}
        if(cursorMark==null){
            var ring=new Ellipse{Width=Theme.MarkRing,Height=Theme.MarkRing,StrokeThickness=Theme.MarkStroke,IsHitTestVisible=false};
            Ui.Paint(ring,Shape.StrokeProperty,Token.Signal);
            var w=cursorMark=new Window{WindowStyle=WindowStyle.None,AllowsTransparency=true,Background=Brushes.Transparent,
                Width=Theme.MarkRing,Height=Theme.MarkRing,ShowInTaskbar=false,Topmost=true,ShowActivated=false,
                ResizeMode=ResizeMode.NoResize,Content=ring,Title="Pointer"};
            // Click-through, never activated, and left out of screen captures.
            w.SourceInitialized+=delegate{
                var hw=new WindowInteropHelper(w).Handle;SetWindowLong(hw,-20,GetWindowLong(hw,-20)|0x08000020);
                SetWindowDisplayAffinity(hw,0x11);
            };
        }
        cursorMark.Left=at.X;cursorMark.Top=at.Y;
        if(!cursorMark.IsVisible)cursorMark.Show();
    }
    void HideCursorMark(){
        var w=cursorMark;cursorMark=null;
        if(w!=null)w.Close();
    }

    // ---- the stuck-key guard
    [StructLayout(LayoutKind.Explicit,Size=40)]
    struct Input {
        [FieldOffset(0)] public int Type;
        [FieldOffset(8)] public MouseInput Mouse;
        [FieldOffset(8)] public KeyInput Key;
    }
    [StructLayout(LayoutKind.Sequential)]
    struct MouseInput {public int X, Y, Data, Flags, Time; public IntPtr Extra;}
    [StructLayout(LayoutKind.Sequential)]
    struct KeyInput {public ushort Vk, Scan; public int Flags, Time; public IntPtr Extra;}
    [DllImport("user32.dll",SetLastError=true)] static extern uint SendInput(uint count,Input[] inputs,int size);
    [DllImport("user32.dll")] static extern int GetSystemMetrics(int index);
    // The native client's tag on its own input (clients/core safety.rs EVENT_TAG): a client still
    // running elsewhere does not take these key-ups for the person's own input.
    static readonly IntPtr InjectedTag=new IntPtr(0x05C7D1FE);

    // When a Drive or Live worker ends, for any reason: send the up for every modifier and
    // mouse button Windows still reports down. A killed client cannot release what it held.
    List<int> ReleaseStuckKeys(){
        var keys=StuckKeys.ToRelease(vk=>GetAsyncKeyState(vk)<0,GetSystemMetrics(23)!=0);
        if(keys.Count==0 || testing)return keys;
        var inputs=new List<Input>();
        foreach(int vk in keys){
            if(StuckKeys.IsButton(vk)){
                int data;int flag=StuckKeys.UpFlag(vk,out data);
                inputs.Add(new Input{Type=0,Mouse=new MouseInput{Data=data,Flags=flag,Extra=InjectedTag}});
            }else{
                inputs.Add(new Input{Type=1,Key=new KeyInput{Vk=(ushort)vk,Flags=2|(StuckKeys.Extended(vk)?1:0),Extra=InjectedTag}});
            }
        }
        SendInput((uint)inputs.Count,inputs.ToArray(),Marshal.SizeOf(typeof(Input)));
        return keys;
    }

    // ---- self-test (FreefallPC.exe --check): no microphone, speaker or worker needed
    async Task Check_Live(){
        var failures=new List<string>();
        Action<bool,string> expect=(ok,what)=>{if(!ok)failures.Add(what);};
        LiveRuleChecks.Run(expect);
        if(Marshal.SizeOf(typeof(Input))!=40)failures.Add("SendInput's INPUT is "+Marshal.SizeOf(typeof(Input))+" bytes, want 40 on x64");

        // The request a Live session sends, through the same hooks as a task.
        int savedProvider=cfg.LiveProvider;bool savedSpeak=cfg.LiveSpeak;string savedKey=cfg.LiveKey,savedGemini=cfg.Keys[3];
        var savedMic=newLiveMicrophone;var savedSpeaker=newLiveSpeaker;bool savedHeadphones=cfg.LiveHeadphones;
        var sink=new NullSpeaker();
        try{
            cfg.LiveProvider=0;cfg.LiveSpeak=true;cfg.LiveKey="";cfg.Keys[3]="gem-check";
            var request=new Dictionary<string,object>{{"task",""},{"mode","drive"}};
            foreach(var fill in requestHooks)fill(new RunPlan{Task="",Scope="Whole desktop",App="",Identity="",Mode=3,Vendor=3,Live=true},request);
            var live=request.ContainsKey("live")?request["live"] as Dictionary<string,object>:null;
            expect(live!=null && (string)live["provider"]=="gemini-live" && (bool)live["speak"],"a live run sends live");
            expect(request.ContainsKey("live_key") && (string)request["live_key"]=="gem-check","a live run reuses the saved Gemini key");
            expect(request.ContainsKey("whole") && (bool)request["whole"],"Live on the whole desktop sends whole");
            var typed=new Dictionary<string,object>();
            foreach(var fill in requestHooks)fill(new RunPlan{Task="scroll down",Scope="notepad   \u00B7   1",App="notepad",Identity="1-1",Mode=3,Vendor=3},typed);
            expect(!typed.ContainsKey("live") && !typed.ContainsKey("live_key") && !typed.ContainsKey("whole"),"a typed task in one app sends no live and no whole");

            // The session's devices, with a WAV microphone and a null speaker.
            newLiveMicrophone=delegate{return new WavMicrophone(LivePcm.FromWav(LiveRuleChecks.Tone(16000,1,400)),true);};
            newLiveSpeaker=delegate{return sink;};
            OpenLive();
            expect(liveOn && liveMic!=null && liveMic.Open && liveVoice!=null,"Live opened its devices");
            expect(states.ContainsKey("live") && states["live"].Item1=="Live \u00B7 mic on","the companion says the microphone is on");
            for(int i=0;i<10;i++)Dispatch(new Dictionary<string,object>{{"kind","voice"},{"pcm",Convert.ToBase64String(new byte[LivePcm.ChunkBytes])},{"seq",i}});
            expect(sink.Chunks==10 && liveVoice.Playing,"voice lines play");
            cfg.LiveHeadphones=false;
            expect(!LiveAudioOut(new byte[LivePcm.ChunkBytes]),"with speakers the microphone is held back while the reply plays");
            Dispatch(new Dictionary<string,object>{{"kind","live_activity"},{"who","user"},{"active",true},{"interrupted",true}});
            expect(sink.Drops==1 && liveVoice.Clock.Queued==0 && liveVoice.Clock.Dropped==10,"an interrupt drops the queued voice");
            Dispatch(new Dictionary<string,object>{{"kind","voice"},{"pcm","not base64"},{"seq",11}});
            expect(sink.Chunks==10,"a bad voice line is skipped");
            ToggleLiveMute();
            expect(liveMuted && liveMic==null && states["live"].Item1=="Muted","Mute closes the microphone");
            ToggleLiveMute();
            expect(!liveMuted && liveMic!=null && liveMic.Open,"Unmute opens it again");
            response="";
            Dispatch(new Dictionary<string,object>{{"kind","live_text"},{"role","agent"},{"text","Opening the file menu"},{"final",false}});
            expect(response=="Opening the file menu","what the live model says shows in the companion");
            await Task.Delay(100);
            CloseLive();
            expect(!liveOn && liveMic==null && liveVoice==null && !states.ContainsKey("live"),"Live closed its devices");
        }finally{
            CloseLive();
            cfg.LiveProvider=savedProvider;cfg.LiveSpeak=savedSpeak;cfg.LiveKey=savedKey;cfg.Keys[3]=savedGemini;cfg.LiveHeadphones=savedHeadphones;
            newLiveMicrophone=savedMic;newLiveSpeaker=savedSpeaker;
        }

        // The pointer marker: one click-through window, moved to the point, never activated.
        int savedMode=mode;bool savedMarks=cfg.Marks;int savedVendor=cfg.Vendor;
        try{
            cfg.Vendor=1;cfg.Marks=true;
            var primary=MonitorsNow().FirstOrDefault(m=>m.Primary);
            if(primary!=null){
                int cx=(int)primary.Physical.CenterX, cy=(int)primary.Physical.CenterY;
                CursorMark(new Dictionary<string,object>{{"x",cx},{"y",cy},{"state","move"}});
                await Settle();
                var want=LiveRules.MarkerAt(MonitorsNow(),cx,cy,Theme.MarkRing);
                expect(cursorMark!=null && cursorMark.IsVisible && Math.Abs(cursorMark.Left-want.X)<0.5 && Math.Abs(cursorMark.Top-want.Y)<0.5,"the marker is on the point");
                var first=cursorMark;
                CursorMark(new Dictionary<string,object>{{"x",cx+40},{"y",cy},{"state","click"}});
                expect(cursorMark==first,"the marker moves; it is not a new window");
                if(cursorMark!=null){
                    int style=GetWindowLong(new WindowInteropHelper(cursorMark).Handle,-20);
                    expect((style&0x08000020)==0x08000020,"the marker is click-through and never activated");
                }
                CursorMark(new Dictionary<string,object>{{"x",cx},{"y",cy},{"state","done"}});
                expect(cursorMark==null,"done hides the marker");
            }
            // The review in Drive does not take focus; in the other modes it does.
            SetMode(3);
            expect(!ReviewTakesFocus,"Drive: the review takes focus");
            SetMode(2);
            expect(ReviewTakesFocus,"Background: the review does not take focus");
        }finally{HideCursorMark();cfg.Marks=savedMarks;cfg.Vendor=savedVendor;SetMode(savedMode);}

        // The stuck-key guard reads the keys; the self-test never sends input.
        expect(ReleaseStuckKeys()!=null,"the stuck-key guard could not read the keys");
        if(failures.Count>0)throw new Exception("Live: "+String.Join("; ",failures));
    }
}
