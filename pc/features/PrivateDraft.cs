using System;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;

partial class Desktop {
    public partial class Profile {
        public bool LocalTasksOnly;
    }
    // Bounded token patterns. A timeout blocks submission. Never send a
    // shortened or rewritten command without the user explicitly resubmitting.
    static readonly Regex CredentialText=new Regex(
        @"(?<![\w-])(?:sk-[\w-]{16,}|AIza[\w-]{25,}|AQ\.[\w-]{20,}|gh[pousr]_[\w-]{20,}|github_pat_[\w-]{20,})"+
        @"|\bBearer[ \t]+[A-Za-z0-9._~+/=-]{8,}"+
        @"|\b(?:password|passcode|api[_ -]?key|access[_ -]?token|client[_ -]?secret)[""']?[ \t]*[:=][ \t]*\S[^\r\n]*",
        RegexOptions.IgnoreCase|RegexOptions.CultureInvariant,TimeSpan.FromMilliseconds(150));
    static readonly Regex EmailText=new Regex(@"(?<![\w.+-])[\w.+-]{1,100}@[\w.-]{1,200}\.[a-z]{2,24}\b",
        RegexOptions.IgnoreCase|RegexOptions.CultureInvariant,TimeSpan.FromMilliseconds(150));

    string MaskDraft(string text,bool emails=false){
        string value=text??"";
        if(value.Length>65536)return null;
        try{
            foreach(string key in (cfg.Keys??new string[0]).Concat(new[]{cfg.LiveKey}))
                if(!String.IsNullOrWhiteSpace(key) && key.Trim().Length>=8)
                    value=value.Replace(key.Trim(),"[hidden]");
            value=CredentialText.Replace(value,"[hidden]");
            return emails?EmailText.Replace(value,"[email]"):value;
        }catch(RegexMatchTimeoutException){return null;}
    }
    bool SensitiveText(string value){return !String.IsNullOrEmpty(value) && value!=MaskDraft(value);}

    string PrivateTask(RunPlan plan){
        if(!plan.Live && (plan.Vendor==0 || plan.Vendor==7))return null;
        if(cfg.LocalTasksOnly)return "Only the offline demo and Local commands are allowed for desktop tasks. Check Settings.";
        if(SensitiveText(plan.Task))return "Possible key or password in the request. Nothing sent. Press Ctrl + Shift + H to review a hidden copy.";
        var notes=NotesToSend(plan);
        if(SensitiveText(cfg.Instructions) || (notes!=null && notes.Value.Value.Any(SensitiveText)))
            return "Possible key or password in the instructions or app notes. Remove it in Settings.";
        if(SensitiveText(previous))return "Possible key or password in recent activity. Clear the conversation before starting.";
        return null;
    }
    bool HoldPrivateReply(string text){
        if(!liveOn && (Demo || cfg.Vendor==7))return false;
        if(!SensitiveText(text))return false;
        const string warning="Possible key or password. Nothing sent. The current task may continue. Use Stop to end it.";
        if(Floating && draftWarning!=null){
            workTyping=true;
            draftWarning.Text=warning;
            draftWarning.Visibility=Visibility.Visible;
            ShowWorkBar();
            Expand(true);
        }else Add("Privacy",warning);
        return true;
    }
    void Init_PrivateDraft(){
        CheckBox restrict=null;
        AddSettingsSection("Request privacy",325,delegate{
            restrict=Ui.Toggle("Limit desktop tasks to the offline demo and Local commands");
            return Ui.Rows(restrict,Ui.Note("Press Ctrl + Shift + H in the task field to review a copy with likely keys and emails hidden. This checks text only. Screen images and speech can still contain secrets."));
        },p=>{restrict.IsChecked=p.LocalTasksOnly;},p=>{p.LocalTasksOnly=restrict.IsChecked==true;},null);
        AddRunCheck(PrivateTask);
        Prompt.PreviewKeyDown+=ReviewPrivateDraft;
    }
    void ReviewPrivateDraft(object sender,KeyEventArgs e){
        if(e.Handled || e.IsRepeat || e.Key!=Key.H || Keyboard.Modifiers!=(ModifierKeys.Control|ModifierKeys.Shift))return;
        e.Handled=true;
        var box=(TextBox)sender;
        if(Busy || reviewing || live || recording || paused || String.IsNullOrWhiteSpace(box.Text))return;
        string original=box.Text,masked=MaskDraft(original,true);
        if(masked==null){
            Add("Issue","Could not check this draft. Nothing changed or sent.");
            return;
        }
        reviewing=true;
        try{
            bool replace=ApproveTask(masked,"Local preview of the request only",
                "Review this text for anything else you want to remove. Replacing the draft does not start a task or change what is visible on screen.",
                "Replace draft");
            if(replace && box.Text==original && !Busy && !closing)box.Text=masked;
        }finally{reviewing=false;}
    }

    Task Check_PrivateDraft(){
        var plan=new RunPlan{Task="Show me save",Vendor=3,Mode=1};
        bool saved=cfg.LocalTasksOnly;
        try{
            cfg.LocalTasksOnly=false;
            if((Demo || cfg.Vendor==7) && HoldPrivateReply("password = sample"))
                throw new Exception("Offline draft was blocked");
            string tooLong=new string('x',65537);
            if(MaskDraft(tooLong,true)!=null || !SensitiveText(tooLong))throw new Exception("Unchecked draft was accepted");
            foreach(var token in new[]{"sk-"+new string('x',24),"AQ."+new string('Y',28),"password = two words",
                "Bearer abcdefghijkl","api_key: sample-value"}){
                plan.Task="Review "+token;
                if(PrivateTask(plan)==null || MaskDraft(plan.Task)!="Review [hidden]")throw new Exception("Private draft was missed");
            }
            if(MaskDraft("Write to sample@example.test",true)!="Write to [email]" ||
               SensitiveText("Show me the password field"))throw new Exception("Private draft wording");
            cfg.LocalTasksOnly=true;
            plan.Task="Find a button";
            if(PrivateTask(plan)==null)throw new Exception("A model task passed the local limit");
            plan.Vendor=7;
            if(PrivateTask(plan)!=null)throw new Exception("Local commands were blocked");
            plan.Live=true;
            if(PrivateTask(plan)==null)throw new Exception("Live passed the local limit");
        }finally{cfg.LocalTasksOnly=saved;}
        return Task.FromResult(true);
    }
}
