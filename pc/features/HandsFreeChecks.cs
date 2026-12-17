using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Threading.Tasks;
using System.Windows.Media;
using Microsoft.Win32;

// Hands-free in the --check self-test (issues 3, 4 and 5), with no microphone: the session
// is driven with words as the recognizer delivers them, final (Hear) and partial
// (HearPartial). pc/check/voice covers the rules on any OS; JumpMaster.exe --check-live
// (HandsFree.cs) adds synthetic speech through a real recognizer.
partial class Desktop {
    async Task Check_HandsFree(){
        int savedMode=mode;
        Restore();Back();SetMode(0);Compact();

        // A spoken phrase never answers a review: only Jump Master's own window does.
        StartCheckSession();
        var region=json.Deserialize<Dictionary<string,object>>("{\"region\":[110.0,120.0,440.0,200.0]}");
        ReviewAction("Fixture","Send draft","hands-free-check",(System.Collections.IList)region["region"]);
        foreach(var words in new[]{"Jump Master allow once","Jump Master yes","Jump Master approve","Allow once","Yes","Jump Master go ahead","Jump Master send it","Jump Master resume"}){
            await Hear(words,1);
            await HearPartial(words,1);
            if(challenge!="hands-free-check" || actionReview==null || !reviewing || !live || Busy || Prompt.Text!="" || currentTask!="")
                throw new Exception("A spoken phrase changed the open review: "+words);
        }
        await Hear("Jump Master stop",1);
        if(live || challenge!="hands-free-check")throw new Exception("Spoken stop during a review did not end listening, or answered the review");
        Decide(false);
        ExpectEnded("a spoken stop during a review");

        // Requests: the wake word and nothing else starts one; a bare wake word asks.
        StartCheckSession();
        await Hear("She said jump master scroll down.",1);
        await Hear("Jump mastery takes practice",1);
        // The old wake word and half of the new one are side talk now.
        await Hear("Freefall scroll down",1);
        await Hear("Jump scroll up",1);
        if(currentTask!="" || response!="")throw new Exception("Side talk was taken as a request");
        await Hear("Jump Master",1);
        if(currentTask!="" || !response.StartsWith("Please repeat"))throw new Exception("A bare wake word did not ask for the request");
        await Hear("Jump Master [BLANK_AUDIO] jump master scroll down",1);
        if(currentTask!="scroll down" || !finished || failed || !live)throw new Exception("A cleaned request did not run: "+currentTask);

        // While Jump Master's reply or other audio plays, only Mute and Stop are heard.
        currentTask="";response="";
        quietAfter=DateTime.UtcNow.AddSeconds(30);
        await Hear("Jump Master scroll down",1);
        if(currentTask!="" || response!="")throw new Exception("Speech during playback was taken as a request");
        await Hear("Jump Master mute",1);
        if(!muted || stream!=null || caption.Text!="Muted" || Signalled(liveDot))throw new Exception("Mute during playback failed");
        quietAfter=DateTime.MinValue;
        // Muted: the microphone is closed, so nothing spoken counts, stop included.
        await Hear("Jump Master stop",1);
        await Hear("Jump Master scroll up",1);
        if(!live || !muted || currentTask!="")throw new Exception("Speech was heard while muted");
        // Unmuting with no microphone ends the session; it never stays on without one.
        ToggleMute();
        if(lastError=="")throw new Exception("Unmute without a microphone gave no reason");
        ExpectEnded("unmute without a microphone");

        // Stop while a task runs: spoken, final or partial, with or without the wake word,
        // reaches the same Stop as the button and Esc, and the worker is gone within its bound.
        foreach(var say in new[]{"Jump Master stop","Stop.","Jump Master cancel","partial jump master stop","partial stop"}){
            StartCheckSession();
            Prompt.Text="scroll down";
            var running=Run();
            if(!Busy)throw new Exception("The demo task did not start");
            if(!Signalled(liveDot))throw new Exception("No signal colour while a hands-free task runs");
            var clock=Stopwatch.StartNew();
            if(say.StartsWith("partial "))await HearPartial(say.Substring(8),.9f);else await Hear(say,.9f);
            await running;
            if(!cancelled || Busy)throw new Exception("Spoken stop did not stop the task: "+say);
            if(clock.ElapsedMilliseconds>2500)throw new Exception("Spoken stop took "+clock.ElapsedMilliseconds+" ms: "+say);
            ExpectEnded("spoken stop while working: "+say);
        }
        // Mute while a task runs leaves the task running; Stop still works.
        StartCheckSession();
        Prompt.Text="scroll down";
        var task=Run();
        await Hear("Jump Master mute",1);
        if(!muted || stream!=null || !live)throw new Exception("Mute while working failed");
        Stop();await task;
        if(!cancelled || Busy)throw new Exception("Stop while muted and working failed");
        ExpectEnded("Stop while muted");

        // Every other way a session ends.
        StartCheckSession();ToggleLive();ExpectEnded("End");
        StartCheckSession();Stop();ExpectEnded("Stop");
        // Hiding the companion or opening the main window keeps the session; it has no time limit.
        StartCheckSession();HideCompanion();
        if(!live || expires!=DateTime.MaxValue)throw new Exception("Hiding the companion ended hands-free, or the session has an end time");
        Restore();
        if(!live)throw new Exception("Opening the main window ended hands-free");
        Compact();Disconnect("");ExpectEnded("End after hiding the companion");
        // Changing the mode or the scope during a session keeps it; the whole desktop is a scope too.
        StartCheckSession();SetMode(1);UpdateFloat();
        if(!live || !ScopeAlive())throw new Exception("Changing the mode ended hands-free");
        SetMode(0);Disconnect("");ExpectEnded("End after a mode change");
        // The expiry path still ends a session cleanly (nothing sets an end time now).
        StartCheckSession();health.Start();expires=DateTime.UtcNow.AddMilliseconds(-1);
        await Task.Delay(800);
        if(lastError!="App unavailable or session expired.")throw new Exception("An expired session gave: "+lastError);
        ExpectEnded("an expired session");
        foreach(var reason in new[]{SessionSwitchReason.SessionLock,SessionSwitchReason.RemoteDisconnect,SessionSwitchReason.ConsoleDisconnect,SessionSwitchReason.SessionLogoff}){
            StartCheckSession();OnSession(null,new SessionSwitchEventArgs(reason));ExpectEnded(reason.ToString());
        }
        StartCheckSession();OnSession(null,new SessionSwitchEventArgs(SessionSwitchReason.SessionUnlock));
        if(!live)throw new Exception("Unlocking ended the session");
        OnPower(null,new PowerModeChangedEventArgs(PowerModes.Suspend));ExpectEnded("suspend");

        // Preparation from partial speech: a local lookup only, never a request.
        StartCheckSession();
        await HearPartial("Jump Master click send",1);
        if(Busy || Prompt.Text!="" || currentTask!="")throw new Exception("A partial started work");
        await CheckPreview();
        Disconnect("");
        ExpectEnded("the preview check");

        // The start dialog says what features also send with each request, as the task review does.
        int savedVendor=cfg.Vendor;string savedPointer=cfg.PointerServer;
        try{
            cfg.Vendor=1;cfg.PointerServer="wss://pointer.example.com/ws";
            string also=LiveAlsoSent("notepad   \u00B7   4312","4312-1");
            if(!also.Contains("pointer.example.com") || !also.Contains("notepad"))throw new Exception("The hands-free start does not say what else receives images: "+also);
        }finally{cfg.Vendor=savedVendor;cfg.PointerServer=savedPointer;}

        disconnected=false;lastError=response="";currentTask="";Prompt.Clear();
        SetMode(savedMode);Restore();Back();
    }

    void StartCheckSession(){
        live=true;muted=disconnected=overlap=false;
        lastError=response=currentTask="";Prompt.Clear();
        expires=DateTime.MaxValue;quietAfter=DateTime.MinValue;
        UpdateFloat();
    }
    void ExpectEnded(string cause){
        if(live || muted || stream!=null || !disconnected || health.IsEnabled || audioGuard.IsEnabled || Busy)
            throw new Exception("Hands-free did not end cleanly after "+cause);
        if(caption.Text!="Disconnected" || Signalled(liveDot) || mute.IsVisible)
            throw new Exception("The companion does not show the end after "+cause+": "+caption.Text);
    }
    static bool Signalled(System.Windows.Shapes.Shape s){
        var b=s.Fill as SolidColorBrush;
        return b!=null && b.Color==Theme.Current.Signal.Color;
    }
}
