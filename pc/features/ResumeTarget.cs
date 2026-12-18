using System;
using System.Diagnostics;
using System.Threading.Tasks;
using System.Windows;

// Resume continues a paused task only in the app instance it was approved for (issue 2).
// Session.cs pauses on takeover and Resume starts a new approved task with the steps that
// ran. When the paused app was closed or replaced (a new process with the same name),
// Resume says so, refreshes the app list and asks for the app again; the approval that
// follows names the app chosen, and says that the earlier steps ran in the one that
// closed. Resume never moves to another instance by itself. Stop still discards the
// paused task, and Esc twice while paused is Stop (Native.cs).
partial class Desktop {
    string pausedIdentity="", pausedApp="";
    bool resumeElsewhere;
    const string ResumeLost="(These steps ran in an app that was closed or replaced. They may not show now.) ";

    void Init_ResumeTarget(){
        TaskStarting+=p=>{pausedIdentity=p.Identity??"";pausedApp=p.App??"";resumeElsewhere=false;};
        AddRunCheck(ResumeCheck);
        AddApprovalLine(delegate(RunPlan plan){
            if(!paused || !resumeElsewhere)return null;
            return "This continues the paused task in "+plan.Scope.Replace("   ·   "," · ")+". The app it started in was closed or replaced, so steps that ran before the pause may not show here.";
        });
    }
    // The instance ("pid-starttime") still runs: same process, same start time.
    static bool InstanceAlive(string identity){
        if(String.IsNullOrEmpty(identity))return false;
        try{
            using(var p=Process.GetProcessById(Int32.Parse(identity.Split('-')[0])))
                return !p.HasExited && p.Id+"-"+p.StartTime.ToFileTimeUtc()==identity;
        }catch(Exception){return false;}
    }
    // Before a Resume's approval: the paused app is still there, or the person chose another.
    string ResumeCheck(RunPlan plan){
        if(!paused)return null;
        resumeElsewhere=false;
        switch(TaskChange.Resume(pausedIdentity,plan.Identity,InstanceAlive(pausedIdentity),InstanceAlive(plan.Identity))){
            case ResumeAt.Same:
                return null;
            case ResumeAt.Other:
                resumeElsewhere=true;
                // The model is told too: the acknowledged steps were in the app that closed.
                if(!completed.StartsWith(ResumeLost))completed=ResumeLost+completed;
                return null;
            default:
                string name=String.IsNullOrEmpty(pausedApp)?"The app":pausedApp;
                ChooseAppAgain();
                return name+" was closed or replaced, so the paused task cannot continue in it. Choose the app again to resume it.";
        }
    }
    // A fresh app list with nothing chosen, and the app menu open to a choice while paused.
    void ChooseAppAgain(){
        Apps();
        Options.IsEnabled=AppMenu.IsEnabled=true;
        ModeMenu.IsEnabled=false;  // the paused task keeps its mode
        if(Floating)Restore();
        AppMenu.Focus();
    }

    async Task Check_ResumeTarget(){
        Restore();Back();
        string self;
        using(var me=Process.GetCurrentProcess())self=me.Id+"-"+me.StartTime.ToFileTimeUtc();
        // The same process number with another start time: the app was replaced.
        string replaced=self.Split('-')[0]+"-1";
        if(!InstanceAlive(self) || InstanceAlive(replaced) || InstanceAlive(""))throw new Exception("Instance check failed");
        paused=true;pausedIdentity=replaced;pausedApp="notepad";
        string why=ResumeCheck(new RunPlan{Task="Fill the form",Identity=replaced,Mode=2,Scope="notepad   ·   1"});
        if(why==null || !why.StartsWith("notepad was closed or replaced"))throw new Exception("Resume went on in a replaced app: "+why);
        if(!AppMenu.IsEnabled || ModeMenu.IsEnabled || !Options.IsEnabled)throw new Exception("The app menu is not open to a new choice");
        // Another running app, chosen by the person: allowed, and the approval says so.
        completed="type #1 \"ann\"";
        var other=new RunPlan{Task="Fill the form",Identity=self,Mode=2,Scope="jumpmaster   ·   "+self.Split('-')[0]};
        if(ResumeCheck(other)!=null || !resumeElsewhere)throw new Exception("Resume refused an app the person chose");
        if(!completed.StartsWith(ResumeLost) || ResumeCheck(other)!=null || completed.IndexOf(ResumeLost,1)>=0)
            throw new Exception("The steps from the closed app were not marked once");
        bool named=false;
        foreach(var line in approvalHooks){var text=line(other);if(text!=null && text.StartsWith("This continues the paused task in jumpmaster · "))named=true;}
        if(!named)throw new Exception("The approval does not name the app the task continues in");
        // Stop instead of Resume: the paused task is discarded and nothing runs.
        Stop();
        if(paused || Busy)throw new Exception("Stop did not discard the paused task");
        if(ResumeCheck(other)!=null)throw new Exception("A check ran without a paused task");
        completed="";resumeElsewhere=false;pausedIdentity=pausedApp="";
        PauseState();Back();
        // A remembered sharing choice cannot stand in for choosing a new instance.
        // Use this process and a read-only sample request. Decline the dialog.
        var saved=cfg;string oldTask=currentTask;
        try{
            cfg=json.Deserialize<Profile>(json.Serialize(saved));
            cfg.Vendor=7;Back();SetMode(2,false);
            identities.Add(self);Scope.Items.Add("Sample   ·   "+self.Split('-')[0]);
            Scope.SelectedIndex=identities.Count-1;
            cfg.SharedSeen=LiveRules.Remember(cfg.SharedSeen,SharedKeyFor(Scope.SelectedIndex,false,7));
            paused=true;pausedIdentity=replaced;pausedApp="Sample";currentTask="List controls";
            Prompt.Text="New unsent draft";PauseState();
            bool asked=false;
            var decline=win.Dispatcher.BeginInvoke(System.Windows.Threading.DispatcherPriority.ApplicationIdle,new Action(delegate{
                if(consentWindow==null)return;
                asked=true;
                consentWindow.Close();
            }));
            try{PauseOrResume();}finally{decline.Abort();}
            if(!asked || !paused || Busy || Prompt.Text!="New unsent draft")throw new Exception("Replaced app bypassed review or lost draft");
            Stop();
            if(paused || Busy || Prompt.Text!="New unsent draft")throw new Exception("Stopping lost a draft");
        }finally{
            cfg=saved;currentTask=oldTask;Prompt.Clear();
            completed="";resumeElsewhere=false;pausedIdentity=pausedApp="";
            paused=false;PauseState();Back();
        }
        await Task.Yield();
    }
}
