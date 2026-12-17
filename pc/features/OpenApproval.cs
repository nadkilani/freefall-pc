using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading.Tasks;

// Approved opening (#18). In Background, a request such as "Open Downloads and find
// the report" names what Jump Master may open. The approval dialog lists those names,
// and approving the task approves opening exactly them. They go to the worker as
// request field "open_allowed" (pc/freefall_pc/features/review_open.py), which
// checks each against the request text again. Anything else the model wants to open
// needs a single-use review of that step, or is refused. Opening never changes the
// shared app: Jump Master still sees and acts only in the app the person chose.
partial class Desktop {
    static readonly Regex OpenPhrase=new Regex(
        "\\bopen\\s+(?:up\\s+)?(?:\"([^\"]{1,200})\"|((?:(?!\\b(?:and|then|to|in|into|with|for|so|from|at|on|of|by|while)\\b)[^\\s,;!?\"]+\\s*){1,4}))",
        RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);

    // What the person's own words ask to open, at most 5, in order, without repeats.
    static List<string> OpenTargets(string task){
        var found=new List<string>();
        if(String.IsNullOrWhiteSpace(task))return found;
        foreach(Match m in OpenPhrase.Matches(task)){
            string t=(m.Groups[1].Success?m.Groups[1].Value:m.Groups[2].Value).Trim();
            t=Regex.Replace(t,"^(the|my)\\s+","",RegexOptions.IgnoreCase);
            t=Regex.Replace(t,"\\s+(folder|app|application)$","",RegexOptions.IgnoreCase);
            t=t.TrimEnd('.',' ');
            if(t.Length==0 || t.Length>200 || Regex.IsMatch(t,"^(it|this|that|a|an|new)\\b|\\b(tab|window)$",RegexOptions.IgnoreCase))continue;
            if(task.IndexOf(t,StringComparison.OrdinalIgnoreCase)<0)continue;
            if(!found.Any(f=>String.Equals(f,t,StringComparison.OrdinalIgnoreCase)))found.Add(t);
            if(found.Count==5)break;
        }
        return found;
    }

    void Init_OpenApproval(){
        AddRequestFields(delegate(RunPlan plan,Dictionary<string,object> request){
            if(plan.Mode!=2)return;
            var targets=OpenTargets(plan.Task);
            if(targets.Count>0)request["open_allowed"]=targets.ToArray();
        });
        AddApprovalLine(delegate(RunPlan plan){
            if(plan.Mode!=2)return null;
            var targets=OpenTargets(plan.Task);
            if(targets.Count==0)return null;
            return "May open "+String.Join(", ",targets)+" if the task needs it. Jump Master still sees and acts only in the app you share.";
        });
    }

    async Task Check_OpenApproval(){
        Action<string,string[]> expect=delegate(string task,string[] want){
            var got=OpenTargets(task);
            if(!got.SequenceEqual(want))throw new Exception("Open targets for \""+task+"\": "+String.Join("|",got));
        };
        expect("Open notepad and type hello",new[]{"notepad"});
        expect("open the downloads folder, then find the report",new[]{"downloads"});
        expect("Open example.com.",new[]{"example.com"});
        expect("open \"C:\\Users\\me\\Reports\" and sort by date",new[]{"C:\\Users\\me\\Reports"});
        expect("Open a new tab",new string[0]);
        expect("Fill in the form",new string[0]);
        var plan=new RunPlan{Task="Open downloads",App="notepad",Identity="1-2",Vendor=1,Mode=1};
        var fields=new Dictionary<string,object>();
        foreach(var fill in requestHooks)fill(plan,fields);
        if(fields.ContainsKey("open_allowed"))throw new Exception("Guide asked to open something");
        plan.Mode=2;fields.Clear();
        foreach(var fill in requestHooks)fill(plan,fields);
        object value;
        if(!fields.TryGetValue("open_allowed",out value) || ((string[])value)[0]!="downloads")throw new Exception("Background did not list the folder");
        await Task.Yield();
    }
}
