using System;
using System.Diagnostics;
using System.Linq;
using System.Speech.Recognition;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;
using Microsoft.Win32;

partial class Desktop {
    SpeechRecognitionEngine stream;
    bool live, muted, disconnected;
    string bound="";
    DateTime expires;
    Button connect, mute;
    readonly DispatcherTimer health=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(300)};
    string LiveCaption {
        get{return muted?"Muted":Busy?"Working":"Listening";}
    }
    bool ScopeAlive(){
        if(testing && Demo)return true;
        if(Scope.SelectedIndex<=0 || identities[Scope.SelectedIndex]!=bound || DateTime.UtcNow>=expires)return false;
        try{
            using(var p=Process.GetProcessById(Int32.Parse(bound.Split('-')[0]))){
                return p.MainWindowHandle!=IntPtr.Zero && p.Id+"-"+p.StartTime.ToFileTimeUtc()==bound;
            }
        }catch{return false;}
    }
    void VoiceSetup(StackPanel cap){
        connect=Tool("Hands-free","Start or end a hands-free session",ToggleLive,false);
        mute=Tool("Mute","Mute or unmute local recognition",ToggleMute,false);
        connect.Padding=mute.Padding=new Thickness(5,2,5,2);
        cap.Children.Add(mute);cap.Children.Add(connect);
        health.Tick+=delegate{if(live && !ScopeAlive())Disconnect("App unavailable or session expired.");};
        if(!testing){
            SystemEvents.SessionSwitch+=OnSession;
            SystemEvents.PowerModeChanged+=OnPower;
        }
    }
    void OnSession(object sender,SessionSwitchEventArgs e){
        if(e.Reason==SessionSwitchReason.SessionLock || e.Reason==SessionSwitchReason.RemoteDisconnect ||
           e.Reason==SessionSwitchReason.ConsoleDisconnect || e.Reason==SessionSwitchReason.SessionLogoff)
            win.Dispatcher.Invoke(new Action(()=>Disconnect("PC locked or disconnected.")));
    }
    void OnPower(object sender,PowerModeChangedEventArgs e){
        if(e.Mode==PowerModes.Suspend)win.Dispatcher.Invoke(new Action(()=>Disconnect("PC suspended.")));
    }
    void LiveControls(){
        connect.Content=live?"End":"Hands-free";
        connect.Visibility=Show(live || (!Busy && !paused && !Demo && speech==null));
        mute.Visibility=Show(live);
        mute.Content=muted?"Unmute":"Mute";
        caption.MaxWidth=live?128:Busy?170:205;
        if(live){
            Caption(LiveCaption);
            launcher.Text="Say “Freefall” before each request  ·  "+Current;
            actionMode.IsEnabled=target.IsEnabled=false;
            listen.IsEnabled=false;
        }else{
            launcher.Text=summon==""?"Use tray to open":"Open with "+summon;
            if(disconnected && !Busy && !recording && !paused)Caption("Disconnected");
        }
    }
    void ToggleLive(){
        if(live){Disconnect("");return;}
        if(Busy || paused || reviewing || speech!=null || Demo)return;
        if(Scope.SelectedIndex<=0){Add("Voice","Select one running app before starting hands-free.");return;}
        if(cfg.Vendor<5 && String.IsNullOrWhiteSpace(cfg.Keys[cfg.Vendor])){Add("Voice","Add the model key in Settings first.");return;}
        string id=identities[Scope.SelectedIndex];
        string details="Windows recognizes speech locally. No audio is sent to the provider. Say “Freefall” first. "+
            "For up to ten minutes, "+Current+" ("+cfg.Models[cfg.Vendor]+") will receive each accepted request, visible windows and accessible controls of "+
            Scope.SelectedItem+", recent conversation and any saved instructions. "+
            (cfg.Vendor==7?"Local commands stay on this PC.":"Provider usage charges may apply.")+
            (mode==2?" Each Background task still needs approval.":" Requests start automatically in "+Modes[mode]+" mode. No clicks or typing.")+
            " Mute stops the microphone. End stops the session.";
        reviewing=true;
        try{
            if(MessageBox.Show(bubble,details,"Start hands-free?",MessageBoxButton.YesNo,MessageBoxImage.Question,MessageBoxResult.No)!=MessageBoxResult.Yes)return;
        }finally{reviewing=false;}
        bound=id; expires=DateTime.UtcNow.AddMinutes(10);lastError="";
        live=true;muted=disconnected=false;Silence();
        health.Start();OpenStream();UpdateFloat();
    }
    void ToggleMute(){
        if(!live)return;
        muted=!muted;
        if(muted){CloseStream();Silence();}else OpenStream();
        UpdateFloat();
    }
    void Disconnect(string reason){
        if(!live)return;
        live=muted=false;disconnected=true;health.Stop();CloseStream();Silence();
        if(Busy || paused)Stop();
        if(reason.Length>0)lastError=reason;
        UpdateFloat();
    }
    void CloseStream(){
        var old=stream;stream=null;
        if(old==null)return;
        try{old.RecognizeAsyncCancel();}catch{}
        old.Dispose();audioLevel=0;
    }
    void OpenStream(System.IO.Stream audio=null){
        if(!live || muted || stream!=null)return;
        if(!ScopeAlive()){Disconnect("Select the app again.");return;}
        try{
            var info=SpeechRecognitionEngine.InstalledRecognizers().FirstOrDefault(r=>r.Culture.TwoLetterISOLanguageName=="en");
            if(info==null)throw new Exception("Install Windows English speech recognition.");
            var engine=stream=new SpeechRecognitionEngine(info);
            engine.LoadGrammar(new DictationGrammar());
            if(testing){
                if(audio==null)throw new Exception("Missing synthetic audio.");
                engine.SetInputToWaveStream(audio);
            }else engine.SetInputToDefaultAudioDevice();
            engine.AudioLevelUpdated+=(s,e)=>{if(s==stream)audioLevel=e.AudioLevel;};
            engine.SpeechRecognized+=(s,e)=>win.Dispatcher.BeginInvoke(new Action(async delegate{
                if(stream==s && live && !muted)await Hear(e.Result.Text,e.Result.Confidence);
            }));
            engine.RecognizeCompleted+=(s,e)=>win.Dispatcher.BeginInvoke(new Action(delegate{
                if(stream==s)Disconnect(e.Error==null?"Speech input ended.":"Speech input failed.");
            }));
            engine.RecognizeAsync(RecognizeMode.Multiple);
        }catch(Exception e){Disconnect(e.Message);}
    }
    async Task Hear(string words,float confidence){
        if(!live || muted || !ScopeAlive())return;
        if(!words.StartsWith("Freefall ",StringComparison.OrdinalIgnoreCase) || confidence<.65f)return;
        string request=words.Substring(9).Trim();
        if(request.Equals("mute",StringComparison.OrdinalIgnoreCase)){ToggleMute();return;}
        if(request.Equals("stop",StringComparison.OrdinalIgnoreCase)){Disconnect("");return;}
        if(Busy || reviewing || Prompt.Text.Length>0 || request.Length==0)return;
        Prompt.Text=request;
        await Run();
    }
}
