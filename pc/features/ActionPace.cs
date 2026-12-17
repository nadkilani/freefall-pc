using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using System.Windows.Controls;

// Action pace (#14): how fast Jump Master's own clicks and typing go out, apart from
// how fast the model thinks. Normal is today's timing. Slow pauses about a second
// before each step and types a character at a time, so a person can learn a
// workflow by watching it. It reaches the worker as request field "pace"
// (pc/freefall_pc/features/pace.py) and the native client as --pace-slow
// (clients/core/src/pace.rs). It never changes the model, the provider,
// confirmations or any check.
partial class Desktop {
    public partial class Profile { public int ActionPace; }   // 0: normal, 1: slow

    static readonly string[] PaceNames={"Normal","Slow, to learn by watching"};
    ComboBox paceChoice;

    void Init_ActionPace(){
        AddSettingsSection("Action pace",460,delegate{
            paceChoice=Ui.Choice("Action pace",PaceNames);
            // The section heading names the choice: no second label under it.
            var panel=new StackPanel();panel.Children.Add(paceChoice);
            panel.Children.Add(Ui.Note(
                "Slow waits about a second before each click, key and typed line in Background and Drive, and types one character at a time. The model and every check stay the same."));
            return panel;
        },delegate(Profile p){paceChoice.SelectedIndex=p.ActionPace==1?1:0;},
        delegate(Profile p){p.ActionPace=paceChoice.SelectedIndex==1?1:0;},
        delegate{return null;});
        AddRequestFields(delegate(RunPlan plan,Dictionary<string,object> request){
            if(cfg.ActionPace==1 && plan.Mode==2)request["pace"]="slow";
        });
        AddApprovalLine(delegate(RunPlan plan){
            return cfg.ActionPace==1 && plan.Mode==2?"Steps run slowly so you can follow them.":null;
        });
    }

    async Task Check_ActionPace(){
        int saved=cfg.ActionPace;
        try{
            Func<RunPlan,Dictionary<string,object>> request=delegate(RunPlan plan){
                var fields=new Dictionary<string,object>();
                foreach(var fill in requestHooks)fill(plan,fields);
                return fields;
            };
            var background=new RunPlan{App="fixtureapp",Identity="10-20",Vendor=1,Mode=2};
            var guide=new RunPlan{App="fixtureapp",Identity="10-20",Vendor=1,Mode=1};
            cfg.ActionPace=1;
            object value;
            if(!request(background).TryGetValue("pace",out value) || (string)value!="slow")throw new Exception("Slow pace was not sent");
            if(request(guide).ContainsKey("pace"))throw new Exception("A pace was sent for Guide, which posts nothing");
            cfg.ActionPace=0;
            if(request(background).ContainsKey("pace"))throw new Exception("Normal pace must send nothing");
        }finally{cfg.ActionPace=saved;}
        await Task.Yield();
    }
}
