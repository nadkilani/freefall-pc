using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;

// Carry reviewed items from one app to another (issue 11). A finished task in one
// app may propose items to carry (pc/freefall_pc/features/handoff.py,
// `handoff_offer`): the home screen then offers Carry to another app. Nothing
// travels unless the person reviews it.
//
// The review shows each proposed item as data, the model's own words: the person
// keeps, edits or drops each one, picks the other app from the app list (the
// model's suggestion is only a line of text; it never picks or approves the app),
// and says what to do there. Review task then starts a normal task in that app:
// the first task has ended, so its app is no longer shared, the scope moves to the
// chosen app instance, earlier context is cleared, and the approval dialog shows
// the task with exactly the items that travel. That approval is the one decision
// for the handoff; anything the new task sends, invites or publishes is reviewed
// on its own by the safety gate. Cancel, Don't start or a closed app leave the
// other app untouched. The offer clears with the activity.
partial class Desktop {
    List<CarryItem> handoffOffer;
    string handoffHint="", handoffSource="", handoffSourceIdentity="", handoffGoal="";
    string handoffRunIdentity, handoffRunTask, handoffRunFrom;
    List<CarryItem> handoffRunItems;
    bool handoffStarted;
    string handoffPlanIdentity="", handoffPlanApp="";
    TextBlock handoffFacts;
    FrameworkElement handoffCard;
    readonly DispatcherTimer handoffWatch=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(150)};

    void Init_Handoff(){
        handoffFacts=Ui.FactLine();
        var row=new DockPanel();
        var review=Ui.Plain("Carry to another app","Review the items to carry to another app",delegate{HandoffDialog();});
        DockPanel.SetDock(review,Dock.Right);row.Children.Add(review);row.Children.Add(handoffFacts);
        handoffCard=Ui.Card(row);handoffCard.Visibility=Visibility.Collapsed;
        AddDashboardCard(560,delegate{return handoffCard;});

        On("handoff_offer",e=>{
            object items,hint;
            var list=new List<CarryItem>();
            if(e.Data.TryGetValue("items",out items) && items is IEnumerable)
                foreach(var o in ((IEnumerable)items).OfType<Dictionary<string,object>>()){
                    object l,v;o.TryGetValue("label",out l);o.TryGetValue("value",out v);
                    var label=HandoffRules.Clean(l as string,HandoffRules.MaxLabel);var value=HandoffRules.Clean(v as string,HandoffRules.MaxValue);
                    if(label.Length>0 && value.Length>0 && list.Count<HandoffRules.MaxItems)list.Add(new CarryItem{Label=label,Value=value});
                }
            e.Data.TryGetValue("hint",out hint);
            handoffOffer=list.Count>0?list:null;
            handoffHint=HandoffRules.Clean(hint as string,80);
            handoffGoal=e.Text;handoffSource=handoffPlanApp;handoffSourceIdentity=handoffPlanIdentity;
        });
        TaskStarting+=plan=>{
            if(handoffRunIdentity!=null){handoffStarted=true;return;}
            ForgetHandoff();
            handoffPlanIdentity=plan.Identity??"";handoffPlanApp=plan.App??"";
        };
        TaskEnded+=r=>{
            if(handoffRunIdentity!=null){HandoffDone();return;}
            if(r.Outcome!="done" || handoffOffer==null || String.IsNullOrEmpty(handoffSource))ForgetHandoff();
            else{
                handoffFacts.Text=Ui.Facts(handoffOffer.Count==1?"1 item to carry":handoffOffer.Count+" items to carry","from "+handoffSource);
                ShowHandoffCard(true);
            }
        };
        HomeReset+=ForgetHandoff;
        ConversationCleared+=ForgetHandoff;

        AddRunCheck(delegate(RunPlan plan){
            if(handoffRunIdentity==null)return null;
            // Only the task the review built, in the app it chose: anything else is a normal task.
            if(plan.Identity!=handoffRunIdentity || plan.Task!=handoffRunTask || mode!=2){HandoffDone();return null;}
            plan.Mode=2;
            return null;
        });
        AddRequestFields(delegate(RunPlan plan,Dictionary<string,object> request){
            if(handoffRunIdentity==null)return;
            request["handoff"]=new Dictionary<string,object>{{"from",handoffRunFrom},
                {"items",handoffRunItems.Select(i=>new Dictionary<string,object>{{"label",i.Label},{"value",i.Value}}).ToArray()}};
        });
        AddApprovalLine(delegate(RunPlan plan){
            if(handoffRunIdentity==null)return null;
            int n=handoffRunItems.Count;
            return "Carried from "+handoffRunFrom+": "+(n==1?"the 1 item":"the "+n+" items")+" in the task above, as you reviewed them. "+
                handoffRunFrom+" is not shared. Freefall asks you again before anything is sent, invited or published.";
        });
        // Don't start, or a run check that stopped it: nothing was carried.
        handoffWatch.Tick+=delegate{
            if(handoffRunIdentity==null){handoffWatch.Stop();return;}
            if(handoffStarted || reviewing || Busy)return;
            if(Prompt.Text==handoffRunTask)Prompt.Clear();
            HandoffDone();
        };
    }

    void ForgetHandoff(){
        handoffOffer=null;handoffHint=handoffGoal=handoffSource=handoffSourceIdentity="";
        if(handoffCard!=null)ShowHandoffCard(false);
    }
    void HandoffDone(){
        handoffRunIdentity=handoffRunTask=handoffRunFrom=null;handoffRunItems=null;handoffStarted=false;handoffWatch.Stop();
    }
    void ShowHandoffCard(bool on){
        handoffCard.Visibility=Show(on);
        Fill(Dashboard,dashboardSlots);
        Dashboard.Visibility=Show(Dashboard.Children.OfType<UIElement>().Any(c=>c.Visibility==Visibility.Visible));
    }

    // Open apps other than the source instance: (name · pid, identity).
    List<Tuple<string,string>> HandoffApps(){
        var list=new List<Tuple<string,string>>();
        int self=Process.GetCurrentProcess().Id;
        foreach(var p in Process.GetProcesses()){
            using(p)try{
                if(p.Id==self || p.MainWindowHandle==IntPtr.Zero ||
                   p.ProcessName.Equals("WindowsTerminal",StringComparison.OrdinalIgnoreCase) ||
                   p.ProcessName.Equals("ApplicationFrameHost",StringComparison.OrdinalIgnoreCase))continue;
                string id=p.Id+"-"+p.StartTime.ToFileTimeUtc();
                if(id==handoffSourceIdentity)continue;
                list.Add(Tuple.Create(p.ProcessName+" · "+p.Id,id));
            }catch{}
        }
        return list.OrderBy(t=>t.Item1,StringComparer.OrdinalIgnoreCase).ToList();
    }

    // The review: each item as data, kept, edited or dropped; the app; what to do there.
    void HandoffDialog(){
        if(handoffOffer==null || Busy || paused)return;
        var offered=handoffOffer;
        var dialog=new Window{Title="Carry to another app",Owner=Floating?bubble:win,ShowInTaskbar=false,WindowStartupLocation=WindowStartupLocation.CenterOwner,
            Width=Theme.DialogWidth,SizeToContent=SizeToContent.Height,ResizeMode=ResizeMode.NoResize,UseLayoutRounding=true};
        Ui.Paint(dialog,Window.BackgroundProperty,Token.Ground);Ui.Paint(dialog,Window.ForegroundProperty,Token.Ink);
        dialog.SetResourceReference(Window.FontFamilyProperty,"FontSans");dialog.FontSize=Theme.SizeBody;
        dialog.SourceInitialized+=delegate{Chrome(dialog);};
        var stack=new StackPanel{Margin=Theme.WindowPad};
        stack.Children.Add(Ui.FactLine("From "+handoffSource,offered.Count==1?"1 item":offered.Count+" items","nothing travels until you approve"));
        var keeps=new List<CheckBox>();var values=new List<TextBox>();
        var rows=new StackPanel{Margin=Theme.Above};
        foreach(var it in offered){
            var keep=Ui.Toggle("Carry "+it.Label);keep.IsChecked=true;
            var value=Ui.TextField(it.Label,HandoffRules.MaxValue);value.Text=it.Value;value.Margin=Theme.NoteGap;
            keep.Checked+=delegate{value.IsEnabled=true;};keep.Unchecked+=delegate{value.IsEnabled=false;};
            var block=new StackPanel{Margin=Theme.Below};block.Children.Add(keep);block.Children.Add(value);
            rows.Children.Add(block);keeps.Add(keep);values.Add(value);
        }
        stack.Children.Add(new ScrollViewer{MaxHeight=Theme.MenuMax,Content=rows,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
        var apps=HandoffApps();
        var app=Ui.Choice("App to carry to",apps.Select(a=>a.Item1));
        var appField=Ui.Field("App to carry to",app,String.IsNullOrEmpty(handoffHint)?null:Ui.Note("The task suggested "+handoffHint+". You choose the app."));
        appField.Margin=Theme.Above;stack.Children.Add(appField);
        var goal=Ui.TextArea("What to do there",HandoffRules.MaxGoal);goal.Text=handoffGoal;
        var goalField=Ui.Field("What to do there",goal);goalField.Margin=Theme.Above;stack.Children.Add(goalField);
        stack.Children.Add(Ui.Note("Only the items you keep travel, as text in the new task. Nothing else from "+handoffSource+" goes with it."));
        var problem=Ui.Note("");problem.Visibility=Visibility.Collapsed;stack.Children.Add(problem);
        var buttons=new StackPanel{Orientation=Orientation.Horizontal,HorizontalAlignment=HorizontalAlignment.Right,Margin=Theme.ActionsRow};
        var cancel=Ui.Secondary("Cancel","Cancel this handoff",delegate{dialog.DialogResult=false;});
        cancel.IsCancel=true;cancel.IsDefault=true;cancel.Margin=Theme.After;
        string why=null;
        var next=Ui.Primary("Review task","Review the task in the other app",delegate{
            int i=app.SelectedIndex;
            var kept=HandoffRules.Kept(offered,keeps.Select(k=>k.IsChecked==true).ToList(),values.Select(v=>v.Text).ToList());
            why=HandoffBegin(goal.Text,kept,i<0?"":apps[i].Item2,i<0?"":apps[i].Item1);
            if(why==null){dialog.DialogResult=true;return;}
            problem.Text=why;problem.Visibility=Visibility.Visible;
        });
        buttons.Children.Add(cancel);buttons.Children.Add(next);stack.Children.Add(buttons);
        dialog.Content=stack;
        dialog.Loaded+=delegate{app.Focus();};
        if(dialog.ShowDialog()==true)HandoffRun();
    }

    // Check the choice and set up the new task in the chosen app. Returns a problem, or null when ready.
    string HandoffBegin(string goal,List<CarryItem> kept,string identity,string shown){
        string name=shown.Contains(" · ")?shown.Substring(0,shown.LastIndexOf(" · ",StringComparison.Ordinal)):shown;
        var why=HandoffRules.Problem(goal,kept,identity,name,handoffSourceIdentity,!String.IsNullOrEmpty(identity) && GuideAlive(identity));
        if(why!=null)return why;
        if(Busy || paused)return "Wait for the running task to end.";
        // The chosen instance in the app list; it must still be there.
        Apps();
        int index=identities.IndexOf(identity);
        if(index<=0)return name+" closed. Nothing was carried.";
        Scope.SelectedIndex=index;   // a new scope: earlier context is cleared (Forget)
        SetMode(2);
        handoffRunFrom=handoffSource;handoffRunItems=kept;handoffRunIdentity=identity;
        handoffRunTask=HandoffRules.Compose(goal,handoffRunFrom,kept);
        handoffStarted=false;
        ForgetHandoff();
        return null;
    }
    async void HandoffRun(){
        if(handoffRunIdentity==null)return;
        Prompt.Text=handoffRunTask;
        handoffWatch.Start();
        try{await Run();}catch(Exception ex){Add("Issue",ex.Message);}
    }

    async Task Check_Handoff(){
        Restore();Back();
        if(handoffCard.Visibility==Visibility.Visible)throw new Exception("A handoff is offered on the first screen");
        // An offer from a task that was not done is never shown.
        handoffPlanApp="notepad";handoffPlanIdentity="1-1";
        Dispatch(new Dictionary<string,object>{{"kind","handoff_offer"},{"text","Take the date and title"},{"hint","calendar"},
            {"items",new object[]{new Dictionary<string,object>{{"label","Title"},{"value","Team lunch"}},
                                  new Dictionary<string,object>{{"label","Room"},{"value","SENTINEL-7731"}}}}});
        if(handoffOffer==null || handoffOffer.Count!=2 || handoffSource!="notepad")throw new Exception("The offer was not read");
        // Only kept, edited items travel; the model's hint never picks the app.
        var kept=HandoffRules.Kept(handoffOffer,new[]{true,false},new[]{"Team lunch at noon","SENTINEL-7731"});
        var task=HandoffRules.Compose("Prepare a calendar draft",handoffSource,kept);
        if(task.Contains("SENTINEL") || !task.EndsWith("- Title: Team lunch at noon"))throw new Exception("The wrong items travel: "+task);
        // A closed destination: nothing starts and the scope does not move.
        int scope=Scope.SelectedIndex;
        var why=HandoffBegin("Prepare a calendar draft",kept,"1-1","calendar · 1");
        if(why==null || handoffRunIdentity!=null || Scope.SelectedIndex!=scope || Busy)throw new Exception("A closed app was used: "+why);
        why=HandoffBegin("Prepare a calendar draft",kept,"999999-1","calendar · 999999");
        if(why==null || !why.Contains("closed") || handoffRunIdentity!=null)throw new Exception("A closed app was used: "+why);
        ForgetHandoff();Back();
        await Task.Yield();
    }
}
