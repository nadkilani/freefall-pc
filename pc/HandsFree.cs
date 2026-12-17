using System;
using System.Diagnostics;
using System.Linq;
using System.Text.RegularExpressions;
using System.Speech.Recognition;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;
using Microsoft.Win32;

partial class Desktop {
    SpeechRecognitionEngine stream;
    bool live, muted, disconnected, overlap;
    Playback outputMeter;
    DateTime quietAfter;
    readonly DispatcherTimer audioGuard=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(50)};
    void CheckPlayback(){
        try{
            if((speaker!=null && speaker.State==System.Speech.Synthesis.SynthesizerState.Speaking) ||
               (outputMeter!=null && outputMeter.Active())){
                quietAfter=DateTime.UtcNow.AddMilliseconds(700);
                overlap=true;
            }
        }catch{Disconnect("Playback monitor unavailable. Use push-to-talk.");}
    }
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
        audioGuard.Tick+=delegate{CheckPlayback();};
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
            launcher.Text="Say “Jump Master” before each request  ·  "+Current;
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
        string details="Windows recognizes speech locally. While you speak, Jump Master can look up control names locally in the selected window. No audio is sent to the provider. Say “Jump Master” first. "+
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
        if(consentWindow!=null)consentWindow.Close();
        if(Busy || paused)Stop();
        if(reason.Length>0)lastError=reason;
        UpdateFloat();
    }
    void CloseStream(){
        CancelPreview();audioGuard.Stop();
        if(outputMeter!=null){outputMeter.Dispose();outputMeter=null;}
        var old=stream;stream=null;
        if(old==null)return;
        try{old.RecognizeAsyncCancel();}catch{}
        old.Dispose();audioLevel=0;
    }
    static void LoadLiveGrammar(SpeechRecognitionEngine engine){
        // Keep unrestricted dictation alongside the addressed grammar so
        // unrelated conversation can still match without a wake phrase.
        engine.LoadGrammar(new DictationGrammar());
        var addressed=new GrammarBuilder { Culture=engine.RecognizerInfo.Culture };
        addressed.Append("Jump Master");
        addressed.AppendDictation();
        engine.LoadGrammar(new Grammar(addressed));
    }
    void OpenStream(){
        if(!live || muted || stream!=null)return;
        if(!ScopeAlive()){Disconnect("Select the app again.");return;}
        try{
            if(!testing){outputMeter=new Playback();audioGuard.Start();}
            var info=SpeechRecognitionEngine.InstalledRecognizers().FirstOrDefault(r=>r.Culture.TwoLetterISOLanguageName=="en");
            if(info==null)throw new Exception("Install Windows English speech recognition.");
            var engine=stream=new SpeechRecognitionEngine(info);
            LoadLiveGrammar(engine);
            if(testing){
                if(testStream==null)throw new Exception("Missing synthetic audio.");
                engine.SetInputToAudioStream(testStream,testStream.Format);
            }else engine.SetInputToDefaultAudioDevice();
            engine.AudioLevelUpdated+=(s,e)=>{if(s==stream)audioLevel=e.AudioLevel;};
            engine.SpeechDetected+=(s,e)=>win.Dispatcher.BeginInvoke(new Action(delegate{
                if(stream==s){StartPhrase();overlap=DateTime.UtcNow<quietAfter;CheckPlayback();}
            }));
            engine.SpeechHypothesized+=(s,e)=>win.Dispatcher.BeginInvoke(new Action(async delegate{
                if(stream==s)await Prepare(e.Result.Text);
            }));
            engine.SpeechRecognitionRejected+=(s,e)=>win.Dispatcher.BeginInvoke(new Action(delegate{
                if(stream==s)CancelPreview();
            }));
            engine.SpeechRecognized+=(s,e)=>win.Dispatcher.BeginInvoke(new Action(async delegate{
                if(stream==s && live && !muted)await Hear(e.Result.Text,e.Result.Confidence);
            }));
            engine.RecognizeCompleted+=(s,e)=>win.Dispatcher.BeginInvoke(new Action(delegate{
                if(stream==s)Disconnect(e.Error==null?"Speech input ended.":"Speech input failed.");
            }));
            engine.RecognizeAsync(RecognizeMode.Multiple);
        }catch(Exception e){Disconnect(e.Message);}
    }
    async Task CheckLive(){
        Compact();live=true;UpdateFloat();Snapshot("live",bubble);
        using(var meter=new Playback())meter.Active();
        int missed=0, falseStarts=0;
        var clips=new[]{
            Tuple.Create("Jump Master scroll down.",false,true),
            Tuple.Create("Jump Master scroll up.",false,true),
            Tuple.Create("Please delete that draft.",false,false),
            Tuple.Create("Free fall scroll down.",false,false),
            Tuple.Create("She said jump master scroll down.",false,false),
            Tuple.Create("Jump Master scroll down.",true,false)
        };
        using(var synth=new System.Speech.Synthesis.SpeechSynthesizer())
        using(var engine=new SpeechRecognitionEngine(SpeechRecognitionEngine.InstalledRecognizers().First(r=>r.Culture.TwoLetterISOLanguageName=="en"))){
            LoadLiveGrammar(engine);
            foreach(var clip in clips){
                using(var audio=new System.IO.MemoryStream()){
                    synth.SetOutputToWaveStream(audio);synth.Speak(clip.Item1);synth.SetOutputToNull();audio.Position=0;
                    engine.SetInputToWaveStream(audio);
                    var result=engine.Recognize();
                    string body;
                    bool accepted=result!=null && Classify(result.Text,result.Confidence,clip.Item2,out body)==Address.Directed;
                    if(accepted && !clip.Item3)falseStarts++;
                    if(!accepted && clip.Item3)missed++;
                    if(accepted && clip.Item3){
                        await Hear(result.Text,result.Confidence);
                        if(!finished || failed || !live)throw new Exception("Hands-free task failed.");
                    }
                }
            }
        }
        string ignored;
        if(Classify("Freefall scroll up",1,false,out ignored)!=Address.Unrelated ||
           Classify("Jump scroll up",1,false,out ignored)!=Address.Unrelated ||
           Classify("Jump Master approve",1,false,out ignored)!=Address.Uncertain ||
           Classify("Jump Master stop",1,true,out ignored)!=Address.Stop ||
           Classify("Jump Master mute",1,true,out ignored)!=Address.Mute)throw new Exception("Control routing failed.");
        await Hear("Jump Master mute",1);
        if(!muted || stream!=null)throw new Exception("Mute failed.");
        await Hear("Jump Master scroll up",1);
        if(Busy || Prompt.Text!="")throw new Exception("Muted work accepted.");
        Prompt.Text="scroll down";await Run();
        if(!muted || !finished || failed)throw new Exception("Muted typed request failed.");
        muted=false;
        await Hear("Jump Master stop",1);
        if(live || stream!=null)throw new Exception("End failed.");
        System.IO.File.WriteAllText("live-check.txt","Missed "+missed+" of 2, false activations "+falseStarts+" of 4");
        live=true;disconnected=false;await CheckPreview();Disconnect("");
        if(missed+falseStarts!=0)throw new Exception("Speech regression. See live-check.txt.");
    }
    enum Address { Unrelated, Uncertain, Directed, Mute, Stop }
    static Address Classify(string words,float confidence,bool playback,out string request){
        request="";
        var match=Regex.Match(words.Trim(),@"^jump\s?master\b[\s,.:!?-]*(.*)$",RegexOptions.IgnoreCase);
        if(!match.Success)return Address.Unrelated;
        string body=match.Groups[1].Value.Trim().TrimEnd('.','!','?');
        if(confidence>=.5f && body.Equals("mute",StringComparison.OrdinalIgnoreCase))return Address.Mute;
        if(confidence>=.5f && body.Equals("stop",StringComparison.OrdinalIgnoreCase))return Address.Stop;
        if(playback)return Address.Unrelated;
        if(confidence<.55f || body.Length==0 || body.Length>3000 ||
           Regex.IsMatch(body,@"^(approve|allow|confirm|yes|okay|send it|go ahead|said|says|told|quote)\b|[""“”]",RegexOptions.IgnoreCase))
            return Address.Uncertain;
        request=body;
        return Address.Directed;
    }
    async Task Hear(string words,float confidence){
        CancelPreview();
        if(!live || muted || !ScopeAlive())return;
        CheckPlayback();
        if(!live)return;
        string request;
        var intent=Classify(words,confidence,overlap || DateTime.UtcNow<quietAfter,out request);
        if(intent==Address.Mute){ToggleMute();return;}
        if(intent==Address.Stop){Disconnect("");return;}
        if(Busy || reviewing || Prompt.Text.Length>0 || intent==Address.Unrelated)return;
        if(intent==Address.Uncertain){
            response="Please repeat your request after “Jump Master”, or type it here.";
            Expand(true);return;
        }
        Prompt.Text=request;
        await Run();
    }
}
