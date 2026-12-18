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
    string draftName="";
    void PlaybookDialog(){
        var page=new Window{Title="Playbooks",Owner=win,Width=Theme.PageWidth+Theme.S8*2,Height=Math.Min(Theme.PageWidth,SystemParameters.WorkArea.Height),MinWidth=Theme.PracticeWidth,MinHeight=Theme.DialogWidth,
            WindowStartupLocation=WindowStartupLocation.CenterOwner,ShowInTaskbar=false};
        Ui.Paint(page,Window.BackgroundProperty,Token.Ground);Ui.Paint(page,Window.ForegroundProperty,Token.Ink);
        page.SetResourceReference(Window.FontFamilyProperty,"FontSans");page.FontSize=Theme.SizeBody;
        page.SourceInitialized+=delegate{Chrome(page);};
        var pane=new DockPanel{Margin=Theme.WindowPad};page.Content=pane;
        Action<FrameworkElement> top=e=>{e.Margin=Theme.Below;DockPanel.SetDock(e,Dock.Top);pane.Children.Add(e);};
        var bar=new DockPanel();top(bar);
        var choices=Ui.Choice("Saved playbook",null);choices.Width=Theme.CardWidth;DockPanel.SetDock(choices,Dock.Right);
        bar.Children.Add(choices);bar.Children.Add(Ui.Text("Playbooks",Theme.SayLarge,Token.Ink));
        var title=Ui.TextField("Playbook name",60);title.Text=draftName;
        var titleField=Ui.Field("Playbook name",title);
        title.TextChanged+=delegate{draftName=title.Text;};
        var tip=Ui.Note("");top(tip);
        var bottom=new WrapPanel{Margin=Theme.Above};DockPanel.SetDock(bottom,Dock.Bottom);pane.Children.Add(bottom);
        var list=new StackPanel();
        var scroll=new ScrollViewer{Content=list,VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
        pane.Children.Add(scroll);
        var bindings=new Dictionary<string,ComboBox>();
        var apps=RunningApps();
        var all=cfg.Playbooks??(cfg.Playbooks=new List<Playbook>());
        List<TaughtStep> selected=null;
        Action refresh=null;
        TaughtStep reveal=null;
        Action<string,Action> button=(label,click)=>{
            var b=label=="Rehearse" || label=="Save" || label=="Teach"?Ui.Primary(label,label,click):
                label=="Delete" || label=="Discard"?Ui.Plain(label,label,click):Ui.Secondary(label,label,click);
            b.Margin=Theme.After;bottom.Children.Add(b);
        };
        bool execute=false,preview=false,coach=false;
        var inputs=new Dictionary<string,TextBox>(StringComparer.OrdinalIgnoreCase);
        TaughtStep[] resolved=null;
        var targets=new Dictionary<string,string>();
        Action loadApps=delegate{
            int missing=0;
            foreach(var pair in bindings){
                var pick=pair.Value;
                var app=selected.First(s=>BindingName(s)==pair.Key).App;
                var prior=pick.SelectedValue as string;
                pick.ItemsSource=apps.Where(a=>a.Item1.StartsWith(app+"   ·   ",StringComparison.Ordinal)).ToList();
                pick.SelectedValue=prior;
                if(prior==null && pick.Items.Count==1 && selected.Where(s=>s.App==app).Select(BindingName).Distinct().Count()==1)
                    pick.SelectedIndex=0;
                pick.IsEnabled=pick.Items.Count>0;
                pick.Visibility=Show(pick.IsEnabled);
                if(!pick.IsEnabled)missing++;
            }
            if(missing>0)tip.Text="Open the missing apps, then refresh the list. Your answers stay here.";
        };
        Action<bool> launch=dry=>{
            if(cfg.Vendor!=7){tip.Text="Choose Local commands first.";return;}
            if(coach && !cfg.Marks){tip.Text="Turn on pointer marks in Settings to see each step.";return;}
            if(selected==null || selected.Count==0 || !String.IsNullOrWhiteSpace(Prompt.Text)){
                tip.Text="Choose steps and clear the task field before running.";return;
            }
            targets.Clear();
            foreach(var pair in bindings){
                if(pair.Value.SelectedIndex<0){
                    tip.Text=pair.Value.Items.Count==0?"Open "+pair.Key+" and refresh the list.":"Choose a running instance for "+pair.Key+".";
                    pair.Value.BringIntoView();pair.Value.Focus();return;
                }
                var pick=(Tuple<string,string>)pair.Value.SelectedItem;
                if(!InstanceAlive(pick.Item2)){tip.Text="That app closed. Refresh the list and choose again.";return;}
                if(targets.ContainsValue(pick.Item2)){tip.Text="Choose a different running instance for each binding.";return;}
                targets.Add(pair.Key,pick.Item2);
            }
            try{resolved=BindInputs(selected,inputs.ToDictionary(p=>p.Key,p=>p.Value.Text,StringComparer.OrdinalIgnoreCase));}
            catch(ArgumentException e){
                tip.Text=e.Message;
                foreach(var pair in inputs)if(!ValidAnswer(pair.Value.Text)){
                    pair.Value.BringIntoView();pair.Value.Focus();pair.Value.SelectAll();break;
                }
                return;
            }
            if(!dry && inputs.Count!=0 && MessageBox.Show(page,String.Join("\n",resolved.Select(s=>
                BindingName(s)+" / "+s.Role+" / "+s.Label)),"Press these controls?",MessageBoxButton.YesNo,
                MessageBoxImage.Question,MessageBoxResult.No)!=MessageBoxResult.Yes)return;
            preview=dry;execute=true;page.Close();
        };
        refresh=delegate{
            scroll.ScrollToTop();list.Children.Clear();bindings.Clear();bottom.Children.Clear();inputs.Clear();
            int i=choices.SelectedIndex;
            if(i<0)return;
            bool draft=i==0;
            selected=draft?lesson:all[i-1].Steps;
            tip.Text=draft?(lesson.Count==0?"Teach up to 12 clicks across your apps.":"Review the steps before saving. Only confirmed clicks are recorded."):
                "Rehearse points without clicking. Guide me waits for you at each step. Run steps presses the controls in order.";
            if(draft && selected.Count==0){
                list.Children.Add(Ui.Text("Teach a routine",Theme.SayLarge,Token.Ink));
                foreach(var line in new[]{"1. Choose Local commands and Background on the home screen.",
                    "2. Start teaching, select an app and ask to click a named control.",
                    "3. Switch apps as needed. Stop teaching to name and save the steps."}){
                    var instruction=Ui.Text(line,Theme.Body,Token.Ink);instruction.TextWrapping=TextWrapping.Wrap;
                    instruction.Margin=Theme.Above;list.Children.Add(instruction);
                }
            }
            if(draft && selected.Count>0)list.Children.Add(titleField);
            if(!draft){
                var heading=new DockPanel();
                var reload=Ui.Secondary("Refresh apps","Look for running apps again",delegate{
                    apps=RunningApps();tip.Text="Refreshed. Check the selected apps before you continue.";loadApps();
                });
                DockPanel.SetDock(reload,Dock.Right);heading.Children.Add(reload);
                heading.Children.Add(Ui.Text("Choose running apps",Theme.Say,Token.Ink));
                list.Children.Add(heading);
                foreach(var group in selected.GroupBy(BindingName)){
                    var pick=Ui.Choice("Choose "+group.Key,null);
                    pick.DisplayMemberPath="Item1";pick.SelectedValuePath="Item2";
                    bindings.Add(group.Key,pick);
                    var caption=Ui.FieldLabel(group.Key);caption.Margin=Theme.RowPad;
                    pick.IsEnabledChanged+=delegate{caption.Text=group.Key+(pick.Items.Count==0?"   ·   Not running":"");};
                    list.Children.Add(caption);list.Children.Add(pick);
                }
                loadApps();
            }
            int n=0;
            if(draft && selected.Count>0)list.Children.Add(Ui.Note("Give a changing label an input name, such as customer. Repeat the name to reuse the answer. Leave it blank to keep the label."));
            if(!draft)foreach(var step in selected.Where(s=>!String.IsNullOrEmpty(s.Input))){
                if(inputs.ContainsKey(step.Input))continue;
                // Keep an overflow character and line breaks for validation.
                var answer=Ui.TextField("Exact label for "+step.Input,97);answer.AcceptsReturn=true;
                inputs.Add(step.Input,answer);
                int uses=selected.Count(s=>String.Equals(s.Input,step.Input,StringComparison.OrdinalIgnoreCase));
                var entry=Ui.Field("Exact control label for "+step.Input+(uses==1?"":"   ·   "+uses+" steps"),answer);
                entry.Margin=Theme.Above;list.Children.Add(entry);
            }
            foreach(var step in selected){
                int index=n++;
                var row=new DockPanel{Margin=Theme.Above};
                if(draft){
                    var tools=new WrapPanel();DockPanel.SetDock(tools,Dock.Right);row.Children.Add(tools);
                    var up=Ui.Plain("Move up","Move step "+n+" up",delegate{
                        if(index==0)return;
                        lesson.RemoveAt(index);lesson.Insert(index-1,step);reveal=step;refresh();
                    });
                    up.IsEnabled=index>0;tools.Children.Add(up);
                    tools.Children.Add(Ui.Plain("Remove","Remove step "+n,delegate{lesson.Remove(step);refresh();}));
                }
                var details=new StackPanel{Margin=Theme.After};
                details.Children.Add(Ui.FactLine("Step "+n+" of "+selected.Count,BindingName(step),step.Role));
                var label=Ui.Text(draft || String.IsNullOrEmpty(step.Input)?step.Label:"Ask for "+step.Input,Theme.BodyStrong,Token.Ink);
                if(!draft && !String.IsNullOrEmpty(step.Input)){
                    var answer=inputs[step.Input];
                    answer.TextChanged+=delegate{
                        label.Text=ValidAnswer(answer.Text)?answer.Text.Trim():"Ask for "+step.Input;
                    };
                }
                label.TextWrapping=TextWrapping.Wrap;label.Margin=Theme.NoteGap;details.Children.Add(label);
                row.Children.Add(details);list.Children.Add(row);
                if(reveal==step){
                    reveal=null;
                    row.Loaded+=delegate{row.BringIntoView();};
                }
                if(draft){
                    var field=Ui.TextField("Optional input name for step "+n,32);field.Text=step.Input??"";
                    field.TextChanged+=delegate{step.Input=field.Text.Trim();};
                    var input=Ui.Field("Input name (optional)",field);input.Margin=Theme.NoteGap;list.Children.Add(input);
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
                        draftName="";lesson.Clear();page.Close();
                    });
                    button("Discard",delegate{
                        if(MessageBox.Show(page,"Discard these unsaved steps?","Discard playbook",MessageBoxButton.YesNo,
                            MessageBoxImage.Question,MessageBoxResult.No)!=MessageBoxResult.Yes)return;
                        title.Clear();lesson.Clear();refresh();
                    });
                }
            }else{
                button("Rehearse",()=>launch(true));
                button("Guide me",delegate{coach=true;launch(true);if(!execute)coach=false;});
                button("Run steps",()=>launch(false));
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
        lessonPosition=null;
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
                    if(choice==2 && count>0){count--;continue;}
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
