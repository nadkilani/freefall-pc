using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Data;
using System.Windows.Threading;

// From a Guide pointer to one confirmed step (issue 9). While a Guide task runs in
// one app, the worker (pc/freefall_pc/features/guide_act.py) says which control each
// pointer came from (`guide_target`): role, name, UI Automation id and the state it
// was in. The newest pointers are the suggestion, tied to that app instance and to
// where its window was. A newer Guide task, another task, Back, Clear activity, a
// change of app or a closed or replaced app ends it (the worker checks the control again
// on a fresh screen, so a moved window or an old pointer does not).
//
// A short follow-up in Guide ("turn that on", "enable it", "turn on dark mode") is
// read here (GuideActRules). Several controls that fit: Jump Master asks which one, as a
// reply, and starts nothing. Otherwise the follow-up becomes one Background task in
// the same app, through the normal approval dialog: the task text names the one step.
// Guide itself never acts. The worker checks the control again on a fresh screen,
// presses it once unless it is already in the wanted state, reads it again, and
// the app returns to Guide. The suggestion is used up by the approval: never a second
// step from the same pointer.
partial class Desktop {
    readonly List<GuideTarget> guideTargets=new List<GuideTarget>();
    GuideTarget guideActRun;
    string guideActWant, guideRunIdentity="", guideRunApp="";
    bool guideActStarted,guideRunLocal;
    TextBlock guideActFacts;
    Button reviewGuideStep;
    FrameworkElement guideActCard;
    readonly DispatcherTimer guideActWatch=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(150)};

    Button ReviewStepButton(){
        return Ui.Secondary("Review step","Review one action before allowing it",async delegate{
            if(!String.IsNullOrWhiteSpace(Prompt.Text)){Add("Jump Master","Finish or clear your draft before reviewing the step.");return;}
            await Run(reviewPointer:true);
        });
    }

    void Init_GuideAct(){
        guideActFacts=Ui.FactLine();
        var row=new DockPanel();
        reviewGuideStep=ReviewStepButton();
        DockPanel.SetDock(reviewGuideStep,Dock.Right);row.Children.Add(reviewGuideStep);row.Children.Add(guideActFacts);
        guideActCard=Ui.Card(row);guideActCard.Visibility=Visibility.Collapsed;
        AddDashboardCard(540,delegate{return guideActCard;});
        AddCompanionCard(540,delegate{
            var quick=ReviewStepButton();
            quick.SetBinding(FrameworkElement.VisibilityProperty,new Binding("Visibility"){Source=reviewGuideStep});
            var facts=Ui.FactLine();
            facts.SetBinding(TextBlock.TextProperty,new Binding("Text"){Source=guideActFacts});
            var compact=new DockPanel();
            DockPanel.SetDock(quick,Dock.Right);compact.Children.Add(quick);compact.Children.Add(facts);
            compact.SetBinding(FrameworkElement.VisibilityProperty,new Binding("Visibility"){Source=guideActCard});
            return compact;
        });

        On("guide_target",e=>{
            if(!Busy || mode!=1 || guideActRun!=null)return;
            var t=GuideTargetOf(e);
            if(t==null)return;
            t.Identity=guideRunIdentity;t.App=guideRunApp;t.Window=GuideWindow(guideRunIdentity);
            GuideActRules.Keep(guideTargets,t);
            ShowGuideTargets();
        });
        TaskStarting+=plan=>{
            if(guideActRun!=null){guideActStarted=true;return;}
            // A new task: a Guide task points afresh; any other task ends the suggestion.
            ForgetGuideTargets();
            guideRunIdentity=plan.Identity??"";guideRunApp=plan.App??"";
            guideRunLocal=plan.Vendor==7;
        };
        TaskEnded+=r=>{
            if(guideActRun==null){
                // A list may contain several results but only one pressable control.
                // Wait for a deliberate choice instead of offering that one by default.
                if(r.Outcome!="done" || listedControls.Count>1)ForgetGuideTargets();
                else if(guideTargets.Count>0)ShowGuideTargets();
                return;
            }
            guideActRun=null;guideActStarted=false;guideActWatch.Stop();
            SetMode(1);   // back to Guide
        };
        HomeReset+=ForgetGuideTargets;
        ConversationCleared+=ForgetGuideTargets;
        ScopeChanged+=ForgetGuideTargets;
        SettingsSaved+=ForgetGuideTargets;

        AddRunCheck(GuideFollowUp);
        AddRequestFields(delegate(RunPlan plan,Dictionary<string,object> request){
            var t=guideActRun;
            if(t==null)return;
            request["guide_act"]=new Dictionary<string,object>{{"role",t.Role},{"name",t.Name},{"automation_id",t.AutomationId},
                {"want",guideActWant},{"state",t.State},{"rect",t.Rect},{"frame",t.Frame},{"region",t.Region}};
        });
        AddApprovalLine(delegate(RunPlan plan){
            var t=guideActRun;
            if(t==null)return null;
            string step=guideActWant=="press"?"press "+t.Role+" "+t.Name+" once":"turn "+guideActWant+" "+t.Role+" "+t.Name;
            return "One step that Guide pointed at: "+step+". Jump Master first checks it on a fresh screen and changes nothing if it moved or is already "+
                (guideActWant=="press"?"gone":guideActWant)+". Then it goes back to Guide.";
        });
        // Declined, or stopped before it began: back to Guide, nothing kept.
        guideActWatch.Tick+=delegate{
            if(guideActRun==null){guideActWatch.Stop();return;}
            if(guideActStarted || reviewing || Busy)return;
            guideActRun=null;guideActWatch.Stop();SetMode(1);
        };
    }

    static GuideTarget GuideTargetOf(WorkerEvent e){
        try{
            var d=e.Data;
            var t=new GuideTarget{Name=e.Text,Role=(string)d["role"],AutomationId=(d["automation_id"] as string)??"",
                State=d["state"] as string,Rect=GuideInts(d["rect"],4),Frame=GuideInts(d["frame"],2),Region=GuideNumbers(d["region"],4),At=DateTime.UtcNow};
            if(t.Name.Length==0 || t.Rect==null || t.Frame==null || t.Region==null)return null;
            return t;
        }catch(Exception){return null;}
    }
    static int[] GuideInts(object v,int n){
        var list=v as IList;
        if(list==null || list.Count!=n)return null;
        return list.Cast<object>().Select(x=>Convert.ToInt32(x,System.Globalization.CultureInfo.InvariantCulture)).ToArray();
    }
    static double[] GuideNumbers(object v,int n){
        var list=v as IList;
        if(list==null || list.Count!=n)return null;
        return list.Cast<object>().Select(x=>Convert.ToDouble(x,System.Globalization.CultureInfo.InvariantCulture)).ToArray();
    }
    // The app's main window as drawn, physical pixels, or null.
    static double[] GuideWindow(string identity){
        try{
            using(var p=Process.GetProcessById(Int32.Parse(identity.Split('-')[0]))){
                if(p.Id+"-"+p.StartTime.ToFileTimeUtc()!=identity || p.MainWindowHandle==IntPtr.Zero)return null;
                var b=Overlay.Rect(p.MainWindowHandle);
                return b==null?null:new[]{b.X,b.Y,b.W,b.H};
            }
        }catch(Exception){return null;}
    }
    static bool GuideAlive(string identity){
        try{
            using(var p=Process.GetProcessById(Int32.Parse(identity.Split('-')[0])))
                return !p.HasExited && p.Id+"-"+p.StartTime.ToFileTimeUtc()==identity;
        }catch(Exception){return false;}
    }
    void ForgetGuideTargets(){
        guideTargets.Clear();
        if(guideActCard!=null)ShowGuideTargets();
    }
    void ShowGuideTargets(){
        var t=guideTargets.LastOrDefault();
        GuideTarget target;string want;
        GuideActRules.Resolve(guideTargets,GuideActRules.Parse("Press it"),out target,out want);
        reviewGuideStep.Visibility=Show(target!=null && !Busy);
        if(t!=null){
            // One fact line: what Guide pointed at, its state when seen, and the follow-up that changes it.
            string hint=target!=null?(want=="press"?"press once":"turn "+want):
                guideTargets.Count>1?"say which one to change":t.Role=="button"?"say press it to press it once":
                t.State=="on"?"say turn it off to change it":"say turn it on to change it";
            guideActFacts.Text=Ui.Facts("Guide pointed at "+(guideTargets.Count==1?t.Name:guideTargets.Count+" controls"),
                guideTargets.Count==1?t.State:null,hint);
        }
        guideActCard.Visibility=Show(t!=null);
        Fill(Dashboard,dashboardSlots);
        Dashboard.Visibility=Show(Dashboard.Children.OfType<UIElement>().Any(c=>c.Visibility==Visibility.Visible));
    }

    // A follow-up in Guide becomes one Background step through the normal approval.
    string GuideFollowUp(RunPlan plan){
        guideActRun=null;
        if(plan.Mode!=1 || plan.Live || guideTargets.Count==0)return null;
        if(plan.Vendor==7 && !plan.ReviewPointer)return null;
        var ask=GuideActRules.Parse(plan.Task);
        if(ask==null)return null;
        GuideTarget chosen;string want;
        var say=GuideActRules.Resolve(guideTargets,ask,out chosen,out want);
        if(say!=null){Add("Jump Master",say);plan.Task="";return null;}
        if(chosen==null)return null;
        var expired=GuideActRules.Expired(chosen,plan.Identity??"",GuideAlive(chosen.Identity),GuideWindow(chosen.Identity),DateTime.UtcNow);
        if(expired!=null){ForgetGuideTargets();return expired;}
        // One approval, one step: the pointer is used up now, whatever the answer.
        ForgetGuideTargets();
        guideActRun=chosen;guideActWant=want;guideActStarted=false;
        plan.Task=GuideActRules.ActText(chosen,want);
        plan.Mode=2;SetMode(2,false);
        guideActWatch.Start();
        return null;
    }

    async Task Check_GuideAct(){
        Restore();Back();
        if(guideActCard.Visibility==Visibility.Visible)throw new Exception("A Guide suggestion shows on the first screen");
        // Not running a Guide task: a pointer event is ignored.
        Dispatch(new Dictionary<string,object>{{"kind","guide_target"},{"text","Dark mode"},{"role","checkbox"},{"automation_id","DarkMode"},
            {"state","off"},{"rect",new object[]{20,30,60,16}},{"frame",new object[]{128,96}},{"region",new object[]{100,80,640,480}}});
        if(guideTargets.Count!=0)throw new Exception("A pointer was kept with no Guide task running");
        // A follow-up with no suggestion runs as a normal Guide task.
        var plan=new RunPlan{Task="turn that on",Mode=1,Vendor=1,App="notepad",Identity="1-1"};
        if(GuideFollowUp(plan)!=null || plan.Task!="turn that on" || guideActRun!=null)throw new Exception("A follow-up without a pointer changed the task");
        // A suggestion of a closed app expires: nothing starts.
        var gone=new GuideTarget{Name="Dark mode",Role="checkbox",AutomationId="DarkMode",State="off",Identity="1-1",App="notepad",
            Rect=new[]{20,30,60,16},Frame=new[]{128,96},Region=new double[]{100,80,640,480},Window=new double[]{100,80,640,480},At=DateTime.UtcNow};
        guideTargets.Add(gone);
        var problem=GuideFollowUp(plan);
        if(problem==null || guideActRun!=null || guideTargets.Count!=0 || mode!=0)throw new Exception("A closed app's pointer was used: "+problem);
        // A live one becomes one Background step with the exact text the worker requires.
        string self=Process.GetCurrentProcess().Id+"-"+Process.GetCurrentProcess().StartTime.ToFileTimeUtc();
        var here=new GuideTarget{Name="Dark mode",Role="checkbox",AutomationId="DarkMode",State="off",Identity=self,App="JumpMaster",
            Rect=new[]{20,30,60,16},Frame=new[]{128,96},Region=new double[]{100,80,640,480},Window=GuideWindow(self),At=DateTime.UtcNow};
        guideTargets.Add(here);
        ShowGuideTargets();
        if(reviewGuideStep.Visibility!=Visibility.Visible)throw new Exception("Missing review action");
        var local=new RunPlan{Task="Press it",Mode=1,Vendor=7,App="JumpMaster",Identity=self};
        if(GuideFollowUp(local)!=null || guideActRun!=null)throw new Exception("A local prompt started a step without the card");
        plan=new RunPlan{Task="Turn that on.",Mode=1,Vendor=1,App="JumpMaster",Identity=self};
        problem=GuideFollowUp(plan);
        if(problem!=null || guideActRun!=here || plan.Mode!=2 || mode!=2 || plan.Task!="Turn on checkbox \""+here.Name+"\"")
            throw new Exception("The follow-up did not become one step: "+problem+" "+plan.Task);
        var fields=new Dictionary<string,object>();
        foreach(var fill in requestHooks)fill(plan,fields);
        var spec=fields["guide_act"] as Dictionary<string,object>;
        if(spec==null || (string)spec["want"]!="on" || fields.ContainsKey("marks"))throw new Exception("The step request is wrong");
        if(guideTargets.Count!=0)throw new Exception("The pointer was not used up");
        // Declined: back to Guide, nothing kept.
        await Task.Delay(400);
        if(guideActRun!=null || mode!=1)throw new Exception("A declined step did not return to Guide");
        SetMode(0);Back();
    }
}
