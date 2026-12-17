using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;

// Stop ends input, but it cannot undo earlier steps. Count only events seen
// before cancellation. Never keep a command, field value or screenshot here.
partial class Desktop {
    sealed class StopView {
        public FrameworkElement Card;
        public TextBlock Facts;
        public Button Edit;
    }
    readonly List<StopView> stopViews=new List<StopView>();
    int stopSent,stopAck;
    bool stopTracking;
    string stopSummary,stopRequest,stopIdentity;

    void Init_StopReceipt(){
        AddDashboardCard(440,BuildStopView);
        AddCompanionCard(440,BuildStopView);
        TaskStarting+=TrackStop;
        On("step",e=>{if(stopTracking && InputStep(e.Text))stopSent++;});
        On("completed",e=>{if(stopTracking && InputStep(e.Text))stopAck++;});
        On("correction",e=>{
            // The initial wording alone no longer represents the task.
            if(stopTracking)stopRequest=null;
        });
        TaskEnded+=FinishStop;
        ConversationCleared+=ForgetStop;
        HomeReset+=ForgetStop;
        SettingsSaved+=ForgetStop;
        ScopeChanged+=ForgetStop;
    }

    static bool InputStep(string line){
        switch((line??"").Split(' ')[0]){
            case "click": case "double": case "drag": case "type": case "press":
            case "hold": case "scroll": case "open": case "copy": case "focus":return true;
            default:return false;
        }
    }

    void TrackStop(RunPlan plan){
        ForgetStop();
        if(!Acting(plan.Mode) || plan.Vendor==0 || plan.Live || live)return;
        stopTracking=true;
        if(guideActRun==null && !String.IsNullOrEmpty(plan.App)){
            stopRequest=plan.Task;stopIdentity=plan.Identity;
        }
    }

    void FinishStop(TaskResult result){
        if(!stopTracking || result.Outcome!="stopped" || paused || replacing || closing || usageTripped){
            ForgetStop();return;
        }
        stopTracking=false;
        int uncertain=Math.Max(0,stopSent-stopAck);
        string ack=stopAck==0?"No input acknowledged":stopAck==1?"1 input acknowledged":stopAck+" inputs acknowledged";
        stopSummary=Ui.Facts(ack,uncertain>0?uncertain+" unconfirmed":null,"Check the app before retrying");
        RenderStop();
        if(Floating)Expand(true);
    }

    FrameworkElement BuildStopView(){
        var row=new DockPanel();
        var v=new StopView{Card=Ui.Card(row),Facts=Ui.FactLine(),
            Edit=Ui.Secondary("Edit in dry run","Restore the request in dry run without starting it",EditStopped)};
        DockPanel.SetDock(v.Edit,Dock.Right);row.Children.Add(v.Edit);row.Children.Add(v.Facts);
        stopViews.Add(v);RenderStop();
        return v.Card;
    }

    void RenderStop(){
        foreach(var v in stopViews){
            v.Card.Visibility=Show(stopSummary!=null);
            v.Facts.Text=stopSummary??"";
            v.Edit.Visibility=Show(stopSummary!=null && !String.IsNullOrEmpty(stopRequest));
        }
        if(Dashboard!=null)Dashboard.Visibility=Show(Dashboard.Children.OfType<UIElement>().Any(c=>c.Visibility==Visibility.Visible));
    }

    void ForgetStop(){
        stopTracking=false;stopAck=stopSent=0;
        stopRequest=stopIdentity=stopSummary=null;
        RenderStop();
    }

    void EditStopped(){
        int i=Scope.SelectedIndex;
        if(Busy || reviewing || replacing || live || liveStarting || paused || recording || speech!=null ||
            speechPending || workspaceOpen || stopSummary==null || String.IsNullOrEmpty(stopRequest))return;
        if(i<0 || i>=identities.Count || identities[i]!=stopIdentity){ForgetStop();return;}
        if(!String.IsNullOrEmpty(Prompt.Text)){
            Add("Jump Master","Finish or clear your draft before restoring this request.");return;
        }
        SetMode(0);
        Prompt.Text=stopRequest;stopRequest=null;RenderStop();
        if(Floating){Expand(true);draft.Focus();draft.SelectAll();}
        else{Prompt.Focus();Prompt.SelectAll();}
    }

    Task Check_StopReceipt(){
        Restore();Back();
        var plan=new RunPlan{Mode=2,Vendor=7,App="Sample",Identity=identities[Scope.SelectedIndex],Task="Click Add star"};
        TrackStop(plan);
        Dispatch(new Dictionary<string,object>{{"kind","step"},{"text","point #3"}});
        Dispatch(new Dictionary<string,object>{{"kind","step"},{"text","type \"private test value\""}});
        Dispatch(new Dictionary<string,object>{{"kind","completed"},{"text","type \"private test value\""}});
        Dispatch(new Dictionary<string,object>{{"kind","step"},{"text","press #5"}});
        FinishStop(new TaskResult{Outcome="stopped"});
        if(stopSummary!="1 input acknowledged · 1 unconfirmed · Check the app before retrying" ||
            stopViews[0].Edit.Visibility!=Visibility.Visible)throw new Exception("Wrong stop details");
        Prompt.Text="Unsent draft";EditStopped();
        if(Prompt.Text!="Unsent draft")throw new Exception("An existing draft was overwritten");
        Prompt.Clear();EditStopped();
        if(Busy || mode!=0 || Prompt.Text!=plan.Task || stopRequest!=null)throw new Exception("Unsafe recovery");
        TrackStop(plan);FinishStop(new TaskResult{Outcome="done"});
        if(stopSummary!=null || stopRequest!=null)throw new Exception("Finished task offered for recovery");
        Prompt.Clear();completed="";Back();
        return Task.FromResult(true);
    }
}
