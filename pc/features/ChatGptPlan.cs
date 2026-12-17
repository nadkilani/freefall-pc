using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;

// #19: a ChatGPT plan through the Codex CLI the person installed and signed in
// to. Python side: pc/freefall_pc/features/chatgpt_plan.py and the brain's
// chatgpt provider. Jump Master never installs, updates or downloads Codex and never
// reads its sign-in; the status below is one word from `codex login status`.
partial class Desktop {
    TextBlock codexFact;
    FrameworkElement codexRow;
    bool codexChecking;

    static string CodexStatusText(bool found,string status){
        if(!found && status=="unchecked")return "Jump Master could not check this Windows account, so it cannot use Codex.";
        if(!found)return "Codex CLI not found or not safe to run. Install it yourself, then run codex login.";
        if(status=="chatgpt")return "Codex CLI found · Signed in with ChatGPT";
        if(status=="api-key")return "Codex CLI found · Signed in with a key, not a ChatGPT plan";
        if(status=="signed-out")return "Codex CLI found · Not signed in. Run codex login in a terminal.";
        return "Codex CLI found · Sign-in not known";
    }

    void Init_ChatGptPlan(){
        AddSettingsSection(null,115,delegate{
            codexFact=Ui.FactLine("Codex CLI not checked yet");
            var check=Ui.Secondary("Check sign-in","Check the Codex CLI sign-in",async delegate{await CheckCodex();});
            check.HorizontalAlignment=HorizontalAlignment.Left;
            var s=new StackPanel();s.Children.Add(codexFact);s.Children.Add(check);
            codexRow=s;
            Vendor.SelectionChanged+=delegate{ShowCodexRow();};
            return s;
        },delegate(Profile p){ShowCodexRow();},delegate(Profile p){},delegate{return null;});
        AddApprovalLine(delegate(RunPlan plan){
            if(plan.Vendor!=VendorChatGpt)return null;
            return "Your Codex CLI sends the task and screenshots to OpenAI under your ChatGPT plan.";
        });
    }
    void ShowCodexRow(){if(codexRow!=null)codexRow.Visibility=Show(Vendor.SelectedIndex==VendorChatGpt);}

    async Task CheckCodex(){
        if(codexChecking)return;
        codexChecking=true;
        codexFact.Text="Checking the Codex CLI";
        try{
            Dictionary<string,object> answer=await Query("codex-status");
            object ok,found,status;
            answer.TryGetValue("ok",out ok);answer.TryGetValue("found",out found);answer.TryGetValue("status",out status);
            if(!(ok is bool && (bool)ok)){codexFact.Text="Could not check the Codex CLI.";return;}
            codexFact.Text=CodexStatusText(found is bool && (bool)found,status as string??"");
        }catch(Exception){
            codexFact.Text="Could not check the Codex CLI.";
        }finally{codexChecking=false;}
    }

    async Task Check_ChatGptPlan(){
        Edit();
        Vendor.SelectedIndex=VendorChatGpt;
        if(codexRow.Visibility!=Visibility.Visible)throw new Exception("Codex sign-in row hidden for the ChatGPT plan");
        if(Secret.IsEnabled)throw new Exception("The ChatGPT plan takes a key");
        Vendor.SelectedIndex=2;
        if(codexRow.Visibility==Visibility.Visible)throw new Exception("Codex sign-in row shown for another service");
        if(!CodexStatusText(true,"api-key").Contains("not a ChatGPT plan"))throw new Exception("Key sign-in not called out");
        if(CodexStatusText(true,"unexpected")!="Codex CLI found · Sign-in not known")throw new Exception("Unknown status not shown as unknown");
        Vendor.SelectedIndex=cfg.Vendor;
        Back();
        await Task.Yield();
    }
}
