using System;
using System.Diagnostics;
using System.Windows.Threading;

// A worker started ahead of the next request, so pressing Live does not wait for
// Python to start and load the brain (pc/freefall_pc/worker.py main, --warm).
//
// Only with a Live key saved, and never in the offline demo. It starts when the
// app starts, when the companion opens, after settings are saved and after each
// run. It loads the features and the brain's Live modules and then waits on its
// stdin for a request: until then it holds no key, no microphone and no screen,
// starts no client and connects to nothing. The next run of any kind takes it
// (App.cs Run, TakeSpare); then the next one starts after that run.
//
// It ends with the app: closing the app kills it, and if the app goes away any
// other way its stdin closes and it exits without a word. Removing the Live key
// ends it too.
partial class Desktop {
    Process spare;

    void Init_WarmWorker(){
        AppClosing+=DropSpare;
        TaskEnded+=delegate{WarmSoon();};
        SettingsSaved+=delegate{WarmSoon();};
        if(!testing)win.Dispatcher.BeginInvoke(new Action(WarmSoon),DispatcherPriority.ApplicationIdle);
    }
    // Start one if Live could use it and none is waiting.
    void WarmSoon(){
        if(testing || closing)return;
        if(!LiveReady){DropSpare();return;}
        if(Busy || SpareAlive)return;
        DropSpare();
        try{spare=Process.Start(WorkerStart(true));}
        catch(Exception){spare=null;}   // the run starts its own worker and says what is wrong
    }
    bool SpareAlive{get{
        try{return spare!=null && !spare.HasExited;}
        catch(InvalidOperationException){return false;}
    }}
    // The waiting worker for this run, or null. Whoever takes it owns it.
    Process TakeSpare(){
        if(!SpareAlive){DropSpare();return null;}
        var p=spare;spare=null;
        return p;
    }
    void DropSpare(){
        var p=spare;spare=null;
        if(p==null)return;
        try{if(!p.HasExited)p.Kill();}catch(Exception){}
        p.Dispose();
    }
}
