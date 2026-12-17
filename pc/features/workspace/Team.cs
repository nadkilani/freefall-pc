using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;

partial class Desktop {
    int workspaceCalls;
    sealed partial class Workspace {
        readonly string[] roles={"Outline","Actions","Risks"};
        readonly string[] prompts={"Summarize the key decisions and supporting evidence.",
            "Extract next actions with owners and deadlines. Flag missing owners.",
            "Review the brief for risks, contradictions and unsupported claims."};
        sealed class Lane {
            public string Role;
            public TextBlock State;
            public TextBox Request,Output;
            public TextWorker Worker;
            public Button Stop,Use;
        }
        partial void InitTeam(){ActionButton("Team",OpenTeam);}
        static bool Confirm(Window view,string text){
            return MessageBox.Show(view,text,view.Title,MessageBoxButton.YesNo,MessageBoxImage.Question,
                MessageBoxResult.No)==MessageBoxResult.Yes;
        }
        void OpenTeam(){
            var view=Sheet("Team");
            var pane=new DockPanel{Margin=Theme.WindowPad};view.Content=pane;
            DockTop(pane,Ui.Text("Parallel desk",Theme.SayLarge,Token.Ink));
            var vendor=host.cfg.Vendor;
            bool local=vendor==5 || vendor==6;
            var model=local?host.cfg.Models[vendor]:"";
            var options=new List<string>{"Offline tools"};
            if(local)options.Add(Names[vendor]+"  ·  "+model);
            var choice=Ui.Choice("Processing",options);choice.SelectedIndex=0;
            DockTop(pane,choice);
            var explanation=Ui.FactLine();DockTop(pane,explanation);
            var source=Ui.TextArea("Shared brief",32000);source.Text=editor.Text;
            DockTop(pane,Ui.Field("Shared brief",source));
            var bottom=new StackPanel();
            DockPanel.SetDock(bottom,Dock.Bottom);pane.Children.Add(bottom);
            var toolbar=new WrapPanel{Margin=Theme.Above};bottom.Children.Add(toolbar);
            var feedback=Ui.Note("Results stay here until you take them into a draft.");
            bottom.Children.Add(feedback);
            var columns=new System.Windows.Controls.Primitives.UniformGrid{Columns=3};
            pane.Children.Add(columns);
            var lanes=new List<Lane>();
            bool running=false,taken=false,closing=false;
            string carry=null;
            for(int i=0;i<roles.Length;i++){
                var col=new DockPanel{Margin=Theme.After};
                var lane=new Lane{Role=roles[i],State=Ui.FactLine("Ready"),
                    Request=Ui.TextArea(roles[i]+" task",500),Output=Ui.TextArea(roles[i]+" result",32000)};
                lanes.Add(lane);columns.Children.Add(col);
                lane.Output.Height=Double.NaN;lane.Output.IsReadOnly=true;lane.Request.Text=prompts[i];
                DockTop(col,Ui.Text(lane.Role,Theme.BodyStrong,Token.Ink));
                DockTop(col,lane.Request);DockTop(col,lane.State);
                var buttons=new WrapPanel{Margin=Theme.Above};
                lane.Stop=Ui.Plain("Stop","Stop "+lane.Role,delegate{
                    if(lane.Worker!=null){lane.Worker.Stop();lane.State.Text="Stopping";}
                });
                lane.Stop.IsEnabled=false;buttons.Children.Add(lane.Stop);
                lane.Use=Ui.Plain("Use as brief","Use as the next brief",delegate{
                    if(!String.IsNullOrWhiteSpace(lane.Output.Text) && Confirm(view,"Replace the shared brief with this result?"))
                        source.Text=lane.Output.Text;
                });
                lane.Use.IsEnabled=false;buttons.Children.Add(lane.Use);
                DockPanel.SetDock(buttons,Dock.Bottom);col.Children.Add(buttons);
                col.Children.Add(lane.Output);
            }
            Action explain=delegate{
                bool ai=choice.SelectedIndex==1;
                explanation.Text=ai?"Three requests send the brief and each task to the selected local server. It may forward text. No screen access.":
                    "On this PC, headings and keywords identify actions and risks. For model tasks choose Ollama or LM Studio in Settings.";
                foreach(var l in lanes)l.Request.Visibility=Desktop.Show(ai);
            };
            choice.SelectionChanged+=delegate{explain();};explain();
            var stop=Ui.Secondary("Stop all","Stop all",delegate{
                foreach(var l in lanes)if(l.Worker!=null)l.Worker.Stop();
            });
            var take=Ui.Secondary("Collect results","Collect results into a draft",delegate{
                var parts=lanes.Where(l=>!String.IsNullOrWhiteSpace(l.Output.Text)).Select(l=>l.Role+"\r\n"+l.Output.Text).ToArray();
                var combined=String.Join("\r\n\r\n",parts);
                if(combined.Length==0 || combined.Length>32000){feedback.Text="Keep one to 32,000 characters across the results.";return;}
                if((editor.Text.Length>0 || title.Text.Length>0) &&
                   !Compare("Collect results",title.Text,editor.Text,title.Text,combined,"Replace draft",view))return;
                carry=combined;taken=true;view.Close();
            });
            take.IsEnabled=stop.IsEnabled=false;
            var start=Ui.Primary("Run team","Run team",null);
            toolbar.Children.Add(start);toolbar.Children.Add(stop);toolbar.Children.Add(take);
            start.Click+=async delegate{
                if(running)return;
                if(String.IsNullOrWhiteSpace(source.Text)){feedback.Text="Add a brief first.";return;}
                bool ai=choice.SelectedIndex==1;
                if(ai && (String.IsNullOrWhiteSpace(model) || lanes.Any(l=>String.IsNullOrWhiteSpace(l.Request.Text)))){
                    feedback.Text="Choose a model and fill in all three tasks.";return;
                }
                if(lanes.Any(l=>l.Output.Text.Length>0) && !Confirm(view,"Replace the current results with new ones?"))return;
                if(ai && !Confirm(view,"Send the visible brief and three tasks to "+Names[vendor]+" using "+model+"?"))return;
                host.UsageMeasure();
                if(ai && (host.usage.Check()!=null || (host.usage.RequestLimit>0 && host.usage.RequestsLeft<3))){
                    feedback.Text="The session needs room for three requests. Check your usage limit.";return;
                }
                running=true;
                start.IsEnabled=take.IsEnabled=choice.IsEnabled=source.IsEnabled=false;
                stop.IsEnabled=true;
                feedback.Text="Working on three tasks. Stop any one to keep the others running.";
                int limit=ai && host.usage.MinuteLimit>0?(int)Math.Min(95000,host.usage.SecondsLeft*1000):95000;
                var jobs=lanes.Select(l=>DoJob(l,source.Text,ai?Vendors[vendor]:"offline",model,limit)).ToArray();
                await Task.WhenAll(jobs);
                if(closing)return;
                running=false;
                stop.IsEnabled=false;
                choice.IsEnabled=source.IsEnabled=start.IsEnabled=true;
                take.IsEnabled=lanes.Any(l=>l.Output.Text.Length>0);
                foreach(var l in lanes)l.Use.IsEnabled=l.Output.Text.Length>0;
                feedback.Text="Edit any result, use one as a new brief, or collect the results into a draft.";
            };
            view.Closing+=(sender,e)=>{
                if(!taken && (running || lanes.Any(l=>l.Output.Text.Length>0) || source.Text!=editor.Text)
                    && !Confirm(view,"Stop all tasks and discard the team drafts?")){e.Cancel=true;return;}
                closing=true;
                foreach(var l in lanes)if(l.Worker!=null)l.Worker.Stop();
            };
            if(teamTest!=null)teamTest(view,source,start,take);
            view.ShowDialog();
            if(carry!=null){
                editor.SelectAll();editor.SelectedText=carry;
                if(title.Text.Length==0)title.Text="Team brief";
                editSource="Team";Tell("Results are in your draft. Review before saving.");
            }
        }
        async Task DoJob(Lane lane,string source,string vendor,string model,int limit){
            var call=Guid.NewGuid().ToString("N");
            bool ai=vendor!="offline";
            lane.Worker=new TextWorker();
            lane.Output.Clear();lane.Output.IsReadOnly=true;lane.Use.IsEnabled=false;
            lane.Stop.IsEnabled=true;lane.Request.IsEnabled=false;lane.State.Text="Working";
            try{
                if(ai){host.workspaceCalls++;host.usage.Start(call,0);host.UsageMeasure();}
                string text=await lane.Worker.Run(Path.Combine(Root,"runtime"),
                    new{approved=true,role=lane.Role,task=lane.Request.Text,source=source,vendor=vendor,model=model},limit);
                lane.Output.Text=text;lane.State.Text="Ready to edit";
            }catch(Exception){
                lane.State.Text=lane.Worker.Stopped?"Stopped":"Failed. Check the service.";
            }finally{
                if(ai){host.workspaceCalls--;host.usage.End(call,null,null);host.UsageMeasure();host.UsageShow();}
                lane.Output.IsReadOnly=false;lane.Request.IsEnabled=true;lane.Stop.IsEnabled=false;lane.Worker=null;
            }
        }
    }
    async Task Check_WorkspaceTeam(){
        var tasks=new[]{"Outline","Actions","Risks"}.Select(role=>new TextWorker().Run(Path.Combine(Root,"runtime"),
            new{approved=true,role=role,vendor="offline",source="# Budget\nAction due today\nRisk pending"},15000)).ToArray();
        var result=await Task.WhenAll(tasks);
        if(!result.SequenceEqual(new[]{"# Budget","Action due today","Risk pending"}))throw new Exception("Unexpected team output");
        var worker=new TextWorker();
        var run=worker.Run(Path.Combine(Root,"runtime"),new{approved=true,vendor="offline",role="Outline",source="# Demo"},15000);
        worker.Stop();
        try{await run;}catch(Exception){if(worker.Stopped)return;throw;}
        throw new Exception("Cancelled job returned an answer");
    }
}
