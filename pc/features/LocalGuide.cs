using System;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows.Controls;

partial class Desktop {
    public partial class Profile {
        public bool LocalGuide;
    }

    void Init_LocalGuide(){
        CheckBox local=null;
        AddSettingsSection("Guide",115,delegate{
            local=Ui.Toggle("Look up controls locally in Guide");
            return Ui.Rows(local,Ui.Note("With one app selected, requests like “show me” and “list controls” use Local commands. Other requests still use your model."));
        },p=>{local.IsChecked=p.LocalGuide;},p=>{p.LocalGuide=local.IsChecked==true;},null);
    }

    // Decide before key lookup, consent and per-feature validation. Never
    // retry a failed local lookup against a network provider.
    static bool LocalGuideLookup(RunPlan plan,bool continuing){
        if(continuing || plan.Live || plan.ReviewPointer || plan.Mode!=1 ||
           plan.Vendor==0 || plan.Vendor==7 || String.IsNullOrEmpty(plan.App) ||
           !Regex.IsMatch(plan.Identity??"",@"\A[0-9]+-[0-9]+\z"))return false;
        string query=(plan.Task??"").Trim().TrimEnd('.','!','?');
        if(Regex.IsMatch(query,@"\Ashow me (?:how (?:to|I|we|you)|(?:the )?steps to|(?:what|where|why|when) (?:I|we|you)) ",
            RegexOptions.IgnoreCase|RegexOptions.CultureInvariant))return false;
        return Regex.IsMatch(query,@"\A(?:list controls|(?:find controls|show me|point to|where is) [^\r\n]+)\z",
            RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
    }

    Task Check_LocalGuide(){
        var plan=new RunPlan{Task="Show me Add star",Mode=1,Vendor=3,App="sample",Identity="13-99"};
        if(!LocalGuideLookup(plan,false) || LocalGuideLookup(plan,true))throw new Exception("Guide lookup routing");
        plan.Task="Show me what's new";
        if(!LocalGuideLookup(plan,false))throw new Exception("A named control went to a model");
        foreach(var query in new[]{"Click Add star","Type hello","Explain this","Show me one\nclick two",
            "Show me how to save a copy","Show me the steps to print"}){
            plan.Task=query;
            if(LocalGuideLookup(plan,false))throw new Exception("Wrong local route");
        }
        plan.Task="list controls";
        if(!LocalGuideLookup(plan,false))throw new Exception("Missing control list");
        plan.Live=true;
        if(LocalGuideLookup(plan,false))throw new Exception("Live route changed");
        plan.Live=false;plan.Mode=3;
        if(LocalGuideLookup(plan,false))throw new Exception("Drive route changed");
        plan.Mode=1;plan.App="";
        if(LocalGuideLookup(plan,false))throw new Exception("No app selected");
        return Task.FromResult(true);
    }
}
