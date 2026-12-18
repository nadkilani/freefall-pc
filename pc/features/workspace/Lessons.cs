using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;

sealed partial class Notebook {
    public sealed partial class Data {
        public List<Lesson> Lessons=new List<Lesson>();
    }
    public sealed class Step {
        public string Before, After;
        public bool WholeLine;
        // Older encrypted steps and "replace" exports have no such flag.
        // Their original lines may contain arbitrary literal template text.
        public bool MatchFields;
        public static Step Learn(string before,string after){
            if(before==after)throw new ArgumentException("Edit the sample first.");
            // Match whole changed lines, so a shared letter at either end of
            // a client name never becomes a hidden part of the template.
            // Only a separate line is a portable header or footer. Extending
            // an existing word must still require the original line.
            if(before.Length>0 && after.StartsWith(before,StringComparison.Ordinal) &&
               (before.EndsWith("\n",StringComparison.Ordinal) || after[before.Length]=='\n' || after[before.Length]=='\r'))
                return new Step{Before="",After=after.Substring(before.Length)};
            if(before.Length>0 && after.EndsWith(before,StringComparison.Ordinal) &&
               (after[after.Length-before.Length-1]=='\n' || before.StartsWith("\n",StringComparison.Ordinal)))
                return new Step{Before=null,After=after.Substring(0,after.Length-before.Length)};
            var left=before.Replace("\r\n","\n").Split('\n');
            var right=after.Replace("\r\n","\n").Split('\n');
            int head=0,tail=0,common=Math.Min(left.Length,right.Length);
            while(head<common && left[head]==right[head])head++;
            while(tail+head<common && left[left.Length-tail-1]==right[right.Length-tail-1])tail++;
            if(head+tail==left.Length || head+tail==right.Length){
                if(head>0)head--;
                else if(tail>0)tail--;
            }
            string sep=before.Contains("\r\n")?"\r\n":"\n";
            var step=new Step{WholeLine=true,Before=String.Join(sep,left,head,left.Length-head-tail),
                After=String.Join(sep,right,head,right.Length-head-tail)};
            step.MatchFields=step.Before.Contains("{{input:") || step.Before.Contains("{{input}}");
            if(step.Apply(before,"{{input}}")!=after)throw new ArgumentException("Try a smaller edit.");
            return step;
        }
        public string Apply(string text,string value){
            return ApplyWith(text,s=>s.Replace("{{input}}",value),!String.IsNullOrEmpty(value));
        }
        internal string ApplyWith(string text,Func<string,string> fill,bool fillTarget=true){
            string replacement=fill(After);
            if(Before==null)return replacement+text;
            if(!WholeLine && Before=="")return text+replacement;
            string target=fillTarget?fill(Before):Before;
            int match=Locate(text,target);
            if(target!=Before){
                int literal=Locate(text,Before);
                if(literal>=0 && match>=0)throw new ArgumentException("Both example and filled lines are present.");
                // A Find value must actually occur. Only legacy replacements
                // may fall back to the unfilled teaching line.
                if(!MatchFields && literal>=0){match=literal;target=Before;}
            }
            if(match<0)throw new ArgumentException("The original line is missing.");
            return text.Substring(0,match)+replacement+text.Substring(match+target.Length);
        }
        static int Locate(string text,string target){
            int found=-1;
            for(int pos=0;pos<=text.Length;){
                int i=text.IndexOf(target,pos,StringComparison.Ordinal);
                if(i<0)break;
                int end=i+target.Length;
                if((i==0 || text[i-1]=='\n') && (end==text.Length || text[end]=='\r' || text[end]=='\n')){
                    if(found>=0)throw new ArgumentException("The original line occurs more than once.");
                    found=i;
                }
                pos=i+1;
            }
            return found;
        }
        public override string ToString(){
            if(Before==null)return "Add at the start\n"+After;
            if(WholeLine && Before=="")return "Fill the empty line\n"+After;
            if(Before=="")return "Add at the end\n"+After;
            return "Replace\n"+Before+"\nWith\n"+After;
        }
    }
    public sealed class Lesson {
        public string Name;
        public List<Step> Steps=new List<Step>();
        internal static readonly Regex FieldPattern=new Regex(@"\{\{input(?::[A-Za-z][A-Za-z0-9_]{0,23})?\}\}",RegexOptions.CultureInvariant);
        public string[] Fields(){
            var fields=new List<string>();
            // A field can identify the line to replace without surviving in
            // the result. Ask once in reading order across the whole recipe.
            foreach(string template in Steps.SelectMany(step=>new[]{step.MatchFields?step.Before:null,step.After})){
                if(String.IsNullOrEmpty(template))continue;
                if(template.Contains("{{input:") && FieldPattern.Replace(template,"").Contains("{{input:"))
                    throw new ArgumentException("Use a short field name such as {{input:client}}.");
                foreach(Match token in FieldPattern.Matches(template)){
                    if(!fields.Contains(token.Value))fields.Add(token.Value);
                    if(fields.Count>8)throw new ArgumentException("Use at most eight different fields.");
                }
            }
            return fields.ToArray();
        }
        public string Describe(){
            return String.Join("\n\n",Steps.Select((s,i)=>(i+1)+". "+s));
        }
        public string Rehearse(string text,string value){
            return RehearseFields(text,new Dictionary<string,string>{{"{{input}}",value}});
        }
        public string RehearseFields(string text,IDictionary<string,string> values){
            var last=ReviewSteps(text,values).Last();
            if(last.Error!=null)throw new ArgumentException(last.Error);
            return last.After;
        }
        public sealed class StepResult {
            public string Before,After,Error;
        }
        public List<StepResult> ReviewSteps(string text,IDictionary<string,string> values){
            if(Steps.Count<1 || Steps.Count>12)throw new ArgumentException("Record one to twelve steps.");
            var inputs=new Dictionary<string,string>();
            foreach(string key in Fields()){
                string v;
                if(!values.TryGetValue(key,out v) || String.IsNullOrWhiteSpace(v))
                    throw new ArgumentException("Enter a value for "+key+".");
                if(v.Length>500)throw new ArgumentException("Shorten "+key+" to 500 characters or fewer.");
                inputs.Add(key,v);
            }
            // Match the template once. A supplied value is always literal text,
            // even if it resembles another field or a regex substitution.
            Func<string,string> fill=s=>FieldPattern.Replace(s,m=>inputs.ContainsKey(m.Value)?inputs[m.Value]:m.Value);
            var results=new List<StepResult>();
            foreach(var step in Steps){
                var result=new StepResult{Before=text};
                results.Add(result);
                try{
                    text=step.ApplyWith(text,fill);
                    if(text.Length>32000)throw new ArgumentException("The result is too long for a note.");
                    result.After=text;
                }catch(ArgumentException ex){
                    result.Error="Step "+results.Count+" stopped. "+ex.Message;
                    break;
                }
            }
            return results;
        }
    }
    public Lesson[] Recipes(){return current.Lessons.ToArray();}
    public void RememberLesson(Lesson lesson){
        lesson.Fields();
        if(String.IsNullOrWhiteSpace(lesson.Name) || lesson.Name.Length>60 ||
           current.Lessons.Any(l=>String.Equals(l.Name,lesson.Name,StringComparison.OrdinalIgnoreCase)))
            throw new ArgumentException("Give this recipe a unique name.");
        Change(data=>data.Lessons.Add(lesson),true);
    }
    public void ForgetLesson(string name){
        Change(data=>data.Lessons.RemoveAll(l=>l.Name==name),true);
    }
}
