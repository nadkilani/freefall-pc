using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;

// Demonstrate named requests, never raw desktop input. A recording contains
// app names and control names/roles only. Rebind processes at every replay.
partial class Desktop {
    public class TaughtStep { public string App,Label,Role,Input; public int Slot; }
    static string BindingName(TaughtStep step){return step.Slot==0?step.App:step.App+" (instance "+(step.Slot+1)+")";}
    readonly Dictionary<string,List<string>> teachingInstances=new Dictionary<string,List<string>>();
    string teachingIdentity,expectedIdentity;
    public class Playbook { public string Name;public List<TaughtStep> Steps=new List<TaughtStep>(); }
    public partial class Profile {public List<Playbook> Playbooks=new List<Playbook>();}
    bool teaching,replaying,abortPlaybook,stepAcknowledged,stepAccepted;
    string teachingApp;
    TaughtStep matchedStep,expectedStep;
    readonly List<TaughtStep> lesson=new List<TaughtStep>();
    const int StepLimit=12;

    void Init_Playbooks(){
        Ui.Role(PlaybookButton,Ui.RolePlain);
        PlaybookButton.Click+=delegate{
            if(replaying){Stop();return;}
            if(teaching){teaching=false;PlaybookCaption();}
            if(!Busy && !reviewing && !recording && !live && !liveOn && !paused && mcpTaskId==0)PlaybookDialog();
        };
        SettingsSaved+=delegate{teaching=false;PlaybookCaption();};
        win.IsVisibleChanged+=delegate{if(!win.IsVisible && teaching){teaching=false;PlaybookCaption();}};
        AppClosing+=delegate{abortPlaybook=true;teaching=false;};
        AddRunCheck(plan=>{
            if(!replaying)return null;
            return expectedStep!=null && cfg.Vendor==7 && plan.App==expectedStep.App && plan.Identity==expectedIdentity &&
                plan.Task=="Click "+expectedStep.Label && !plan.Live && mcpTaskId==0?null:"Finish the playbook first.";
        });
        TaskStarting+=plan=>{
            matchedStep=null;stepAcknowledged=stepAccepted=false;
            teachingIdentity=plan.Identity;
            teachingApp=teaching && win.IsVisible && !live && !plan.Live && !plan.ReviewPointer &&
                plan.Mode==2 && plan.Vendor==7 && mcpTaskId==0 && lesson.Count<StepLimit &&
                Regex.IsMatch(plan.Task,@"^(?:click|tap|select)\s+\S",RegexOptions.IgnoreCase)?plan.App:null;
        };
        AddRequestFields((plan,request)=>{
            if(replaying && expectedStep!=null)request["playbook_role"]=expectedStep.Role;
            else if(!String.IsNullOrEmpty(teachingApp))request["playbook_role"]="";
        });
        On("playbook_match",e=>{
            if(expectedStep==null && teachingApp==null)return;
            matchedStep=new TaughtStep{Label=e.Text,Role=(string)e.Data["role"],
                App=expectedStep==null?teachingApp:expectedStep.App};
        });
        On("completed",e=>{if(matchedStep!=null && e.Text.StartsWith("press #",StringComparison.Ordinal))stepAcknowledged=true;});
        TaskEnded+=r=>{
            stepAccepted=r.Outcome=="done" && matchedStep!=null &&
                (r.Mode==1 || (r.Mode==2 && stepAcknowledged));
            if(teaching && teachingApp!=null && stepAccepted && !replaying && lesson.Count<StepLimit){
                List<string> instances;
                if(!teachingInstances.TryGetValue(teachingApp,out instances))teachingInstances[teachingApp]=instances=new List<string>();
                if(!instances.Contains(teachingIdentity))instances.Add(teachingIdentity);
                matchedStep.Slot=instances.IndexOf(teachingIdentity);
                lesson.Add(matchedStep);
                if(lesson.Count>=StepLimit)teaching=false;
                PlaybookCaption();
            }
            teachingApp=null;
        };
    }
    void PlaybookCaption(){
        PlaybookButton.Content=replaying?"Stop playbook":teaching?"Stop teaching · "+lesson.Count:
            lesson.Count==0?"Playbooks":"Review · "+lesson.Count;
    }
    void PlaybookDialog(){
        var page=new Window{Title="Playbooks",Owner=win,Width=Theme.PageWidth,Height=520,MinWidth=495,MinHeight=380,
            WindowStartupLocation=WindowStartupLocation.CenterOwner,ShowInTaskbar=false};
        Ui.Paint(page,Window.BackgroundProperty,Token.Ground);Ui.Paint(page,Window.ForegroundProperty,Token.Ink);
        page.SetResourceReference(Window.FontFamilyProperty,"FontSans");page.FontSize=Theme.SizeBody;
        page.SourceInitialized+=delegate{Chrome(page);};
        var pane=new DockPanel{Margin=Theme.WindowPad};page.Content=pane;
        Action<FrameworkElement> top=e=>{e.Margin=Theme.Below;DockPanel.SetDock(e,Dock.Top);pane.Children.Add(e);};
        top(Ui.Text("Playbooks",Theme.SayLarge,Token.Ink));
        top(Ui.Note("Teach up to 12 clicks using Local commands in Background. Choose an app and say or type “click” and a control name. Change apps between steps. Only confirmed named presses are kept. Stop teaching to review."));
        var bar=new WrapPanel();top(bar);
        var choices=Ui.Choice("Saved playbook",null);choices.Width=200;choices.Margin=Theme.After;
        bar.Children.Add(choices);
        var title=Ui.TextField("Playbook name",60);title.Width=190;title.Margin=Theme.After;bar.Children.Add(title);
        var tip=Ui.Note("");top(tip);
        var bottom=new WrapPanel{Margin=Theme.Above};DockPanel.SetDock(bottom,Dock.Bottom);pane.Children.Add(bottom);
        var list=new StackPanel();
        pane.Children.Add(new ScrollViewer{Content=list,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
        var bindings=new Dictionary<string,ComboBox>();
        var apps=RunningApps();
        var all=cfg.Playbooks??(cfg.Playbooks=new List<Playbook>());
        List<TaughtStep> selected=null;
        Action refresh=null;
        Action<string,Action> button=(label,click)=>{
            var b=Ui.Secondary(label,label,click);b.Margin=Theme.After;bottom.Children.Add(b);
        };
        bool execute=false,preview=false,coach=false;
        var inputs=new Dictionary<string,TextBox>(StringComparer.OrdinalIgnoreCase);
        TaughtStep[] resolved=null;
        var targets=new Dictionary<string,string>();
        Action<bool> launch=dry=>{
            if(cfg.Vendor!=7){tip.Text="Choose Local commands first.";return;}
            if(coach && !cfg.Marks){tip.Text="Turn on pointer marks in Settings to see each step.";return;}
            if(selected==null || selected.Count==0 || !String.IsNullOrWhiteSpace(Prompt.Text)){
                tip.Text="Choose steps and clear the task field before running.";return;
            }
            targets.Clear();
            foreach(var pair in bindings){
                if(pair.Value.SelectedIndex<0){tip.Text="Choose a running instance for "+pair.Key+".";return;}
                var pick=apps.Single(a=>a.Item1==(string)pair.Value.SelectedItem);
                if(targets.ContainsValue(pick.Item2)){tip.Text="Choose a different running instance for each binding.";return;}
                targets.Add(pair.Key,pick.Item2);
            }
            try{resolved=BindInputs(selected,inputs.ToDictionary(p=>p.Key,p=>p.Value.Text,StringComparer.OrdinalIgnoreCase));}
            catch(ArgumentException e){tip.Text=e.Message;return;}
            if(!dry && inputs.Count!=0 && MessageBox.Show(page,String.Join("\n",resolved.Select(s=>
                BindingName(s)+" / "+s.Role+" / "+s.Label)),"Press these controls?",MessageBoxButton.YesNo,
                MessageBoxImage.Question,MessageBoxResult.No)!=MessageBoxResult.Yes)return;
            preview=dry;execute=true;page.Close();
        };
        refresh=delegate{
            list.Children.Clear();bindings.Clear();bottom.Children.Clear();inputs.Clear();
            int i=choices.SelectedIndex;
            if(i<0)return;
            bool draft=i==0;
            title.Visibility=Show(draft);
            selected=draft?lesson:all[i-1].Steps;
            tip.Text=draft?"Name the demonstrated steps to keep them in your encrypted settings.":
                "Rehearse points without clicking. Run presses each listed control in order. A changed or missing control stops the sequence.";
            foreach(var group in selected.GroupBy(BindingName)){
                var app=group.First().App;
                var pick=Ui.Choice("Choose "+group.Key,null);
                foreach(var a in apps.Where(a=>a.Item1.StartsWith(app+"   ·   ",StringComparison.Ordinal)))pick.Items.Add(a.Item1);
                pick.SelectedIndex=pick.Items.Count==1?0:-1;
                bindings.Add(group.Key,pick);
                list.Children.Add(Ui.Field(group.Key,pick));
            }
            int n=0;
            if(draft && selected.Count>0)list.Children.Add(Ui.Note("Give a changing label an input name, such as customer. Repeat the name to reuse the answer. Leave it blank to keep the label."));
            if(!draft)foreach(var step in selected.Where(s=>!String.IsNullOrEmpty(s.Input))){
                if(inputs.ContainsKey(step.Input))continue;
                // Keep an overflow character and line breaks for validation.
                var answer=Ui.TextField("Exact label for "+step.Input,97);answer.AcceptsReturn=true;
                inputs.Add(step.Input,answer);
                list.Children.Add(Ui.Field("Exact control label for "+step.Input,answer));
            }
            foreach(var step in selected){
                var row=new DockPanel{Margin=Theme.NoteGap};
                if(draft){
                    var remove=Ui.Plain("Remove","Remove step",delegate{lesson.Remove(step);refresh();});
                    DockPanel.SetDock(remove,Dock.Right);row.Children.Add(remove);
                }
                row.Children.Add(Ui.Note((++n)+".   "+BindingName(step)+"    /    "+step.Role+"    /    "+
                    (draft || String.IsNullOrEmpty(step.Input)?step.Label:"["+step.Input+"]")));
                list.Children.Add(row);
                if(draft){
                    var field=Ui.TextField("Optional input name for step "+n,32);field.Text=step.Input??"";
                    field.TextChanged+=delegate{step.Input=field.Text.Trim();};
                    list.Children.Add(Ui.Field("Input name (optional)",field));
                }
            }
            if(draft){
                if(lesson.Count==0)button("Import",()=>ImportPlaybook(page,tip,all));
                button(lesson.Count==0?"Teach":"Keep teaching",delegate{
                    if(cfg.Vendor!=7 || mode!=2){tip.Text="Choose Local commands and Background on the home screen first.";return;}
                    if(lesson.Count==StepLimit){tip.Text="Remove a step or save this playbook.";return;}
                    if(lesson.Count==0)teachingInstances.Clear();
                    teaching=true;page.Close();
                });
                if(lesson.Count>0){
                    button("Save",delegate{
                        var name=title.Text.Trim();
                        if(name=="" || all.Count>=20 || all.Any(p=>String.Equals(p.Name,name,StringComparison.OrdinalIgnoreCase))){
                            tip.Text="Give it a unique name. Keep up to 20 playbooks.";return;
                        }
                        if(lesson.Any(s=>!ValidInput(s.Input))){tip.Text="Use letters, numbers and spaces for input names.";return;}
                        all.Add(new Playbook{Name=name,Steps=lesson.Select(TemplateStep).ToList()});
                        if(!SaveProfile()){all.RemoveAt(all.Count-1);tip.Text="Could not save. Your steps are still here.";return;}
                        lesson.Clear();page.Close();
                    });
                    button("Discard",delegate{lesson.Clear();refresh();});
                }
            }else{
                button("Rehearse",()=>launch(true));button("Run steps",()=>launch(false));
                button("Guide me",delegate{coach=true;launch(true);if(!execute)coach=false;});
                button("Export",()=>ExportPlaybook(page,tip,all[i-1]));
                button("Delete",delegate{
                    if(MessageBox.Show(page,"Delete this saved playbook?",all[i-1].Name,MessageBoxButton.YesNo,
                        MessageBoxImage.Question,MessageBoxResult.No)!=MessageBoxResult.Yes)return;
                    var prior=all[i-1];all.RemoveAt(i-1);
                    if(!SaveProfile()){all.Insert(i-1,prior);tip.Text="Could not remove the playbook.";return;}
                    page.Close();
                });
            }
        };
        choices.Items.Add("New playbook");
        foreach(var item in all)choices.Items.Add(item.Name);
        choices.SelectionChanged+=delegate{refresh();};
        choices.SelectedIndex=lesson.Count!=0 || all.Count==0?0:1;
        page.ShowDialog();
        PlaybookCaption();
        if(execute)RunLesson(resolved,targets,preview,coach);
    }
    async void RunLesson(TaughtStep[] steps,Dictionary<string,string> targets,bool preview,bool coach){
        if(coach)preview=true;
        if(closing || replaying || Busy || liveOn || live || paused || recording || reviewing || mcpTaskId!=0 ||
           cfg.Vendor!=7 || steps.Length==0 || steps.Length>StepLimit || Prompt.Text.Trim()!="")return;
        int original=mode;
        int count=0;
        replaying=true;abortPlaybook=false;PlaybookCaption();
        try{
            while(count<steps.Length){
                var step=steps[count];
                if(closing || abortPlaybook || paused || Busy || cfg.Vendor!=7)break;
                string id=targets[BindingName(step)];
                expectedIdentity=id;
                Apps();
                int pick=identities.IndexOf(id);
                if(pick<=0 || !Scope.Items[pick].ToString().StartsWith(step.App+"   ·   ",StringComparison.Ordinal))break;
                listing=true;
                try{Scope.SelectedIndex=pick;}finally{listing=false;}
                expectedStep=step;stepAccepted=false;
                SetMode(preview?1:2,false);
                Prompt.Text="Click "+step.Label;
                await Run();
                if(!stepAccepted || abortPlaybook || paused || closing)break;
                if(coach){
                    expectedStep=null;
                    int choice=LessonPrompt(step,count,steps.Length);
                    if(choice<0 || abortPlaybook || paused || closing)break;
                    if(choice==0)continue;
                }
                count++;
            }
        }catch(Exception){Add("Issue","Could not continue this playbook. Check the selected applications.");}
        finally{
            if(expectedStep!=null && Prompt.Text=="Click "+expectedStep.Label)Prompt.Clear();
            replaying=false;expectedStep=null;expectedIdentity=null;PlaybookCaption();
            if(!closing){
                if(!paused){SetMode(original,false);Apps();}
                Add(count==steps.Length?"Jump Master":"Issue",(coach?"You confirmed ":preview?"Rehearsal found ":"Windows acknowledged ")+count+
                    " of "+steps.Length+" steps."+(count<steps.Length?" Stopped before continuing. Check the latest step.":""));
            }
        }
    }
}
