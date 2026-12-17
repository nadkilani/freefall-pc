using System;
using System.Collections.Generic;
using System.Windows;
using System.Windows.Controls;

partial class Desktop {
    bool reportUnchecked;
    string inspectIdentity;
    readonly List<FrameworkElement> inspectCards=new List<FrameworkElement>();
    const string InspectPrompt="Read the current screen. Report only the visible result in this app, including relevant counts, status or errors. If you cannot tell, say so. Do not perform any action.";

    void Init_InspectResult(){
        AddDashboardCard(445,BuildInspectCard);
        AddCompanionCard(445,BuildInspectCard);
        TaskStarting+=plan=>{
            ClearInspection();
            if(Acting(plan.Mode) && !plan.Live && !live && plan.Vendor!=7 && plan.Vendor!=0 &&
                !String.IsNullOrEmpty(plan.App) && guideActRun==null)inspectIdentity=plan.Identity;
        };
        TaskEnded+=r=>{
            if(!reportUnchecked || r.Outcome!="done"){ClearInspection();return;}
            Status.Text=Ui.Facts("Result not checked","Nothing shared");
            foreach(var card in inspectCards)card.Visibility=Show(inspectIdentity!=null);
            if(Floating && inspectIdentity!=null)Expand(true);
        };
        HomeReset+=ClearInspection;
        ScopeChanged+=ClearInspection;
        SettingsSaved+=ClearInspection;
        ConversationCleared+=ClearInspection;
        AddRequestFields((plan,fields)=>{
            if(plan.Mode==1 && plan.Task==InspectPrompt){
                // Keep the earlier model's completion claim out of the fresh read.
                fields["context"]="";
            }
        });
    }

    void ClearInspection(){
        inspectIdentity=null;reportUnchecked=false;
        foreach(var card in inspectCards)card.Visibility=Visibility.Collapsed;
    }

    FrameworkElement BuildInspectCard(){
        var row=new DockPanel();
        var inspect=Ui.Secondary("Inspect in Guide","Ask the model to read this app again without acting",async delegate{
            int i=Scope.SelectedIndex;
            if(!reportUnchecked || inspectIdentity==null || i<0 || identities[i]!=inspectIdentity ||
               Busy || reviewing || live || liveStarting || paused || replacing || recording ||
               speech!=null || speechPending || workspaceOpen)return;
            if(!String.IsNullOrWhiteSpace(Prompt.Text)){
                Add("Jump Master","Finish or clear your draft before inspecting the result.");
                return;
            }
            if(!GuideAlive(inspectIdentity)){
                ClearInspection();Add("Issue","That app closed. Choose the app again.");return;
            }
            SetMode(1);
            Prompt.Text=InspectPrompt;
            await Run();
        });
        DockPanel.SetDock(inspect,Dock.Right);row.Children.Add(inspect);
        row.Children.Add(Ui.FactLine("Read the current screen without repeating the action"));
        var card=Ui.Card(row);
        card.Visibility=Show(!Busy && reportUnchecked && inspectIdentity!=null);
        inspectCards.Add(card);
        return card;
    }
}
