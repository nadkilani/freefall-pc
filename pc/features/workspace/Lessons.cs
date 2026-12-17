using System;
using System.Collections.Generic;
using System.Linq;

sealed partial class Notebook {
    public sealed partial class Data {
        public List<Lesson> Lessons=new List<Lesson>();
    }
    public sealed class Step {
        public string Before, After;
        public bool WholeLine;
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
            if(step.Apply(before,"{{input}}")!=after)throw new ArgumentException("Try a smaller edit.");
            return step;
        }
        public string Apply(string text,string value){
            string replacement=After.Replace("{{input}}",value);
            if(Before==null)return replacement+text;
            if(!WholeLine && Before=="")return text+replacement;
            string target=String.IsNullOrEmpty(value)?Before:Before.Replace("{{input}}",value);
            int match=Locate(text,target);
            if(target!=Before){
                int literal=Locate(text,Before);
                if(literal>=0 && match>=0)throw new ArgumentException("Both example and filled lines are present.");
                if(literal>=0){match=literal;target=Before;}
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
        public string Describe(){
            return String.Join("\n\n",Steps.Select((s,i)=>(i+1)+". "+s));
        }
        public string Rehearse(string text,string value){
            if(Steps.Count<1 || Steps.Count>12)throw new ArgumentException("Record one to twelve steps.");
            if(Steps.Any(s=>s.After.Contains("{{input}}")) && String.IsNullOrWhiteSpace(value))
                throw new ArgumentException("Enter a value for the placeholder.");
            foreach(var step in Steps){
                text=step.Apply(text,value);
                if(text.Length>32000)throw new ArgumentException("The result is too long for a note.");
            }
            return text;
        }
    }
    public Lesson[] Recipes(){return current.Lessons.ToArray();}
    public void RememberLesson(Lesson lesson){
        if(String.IsNullOrWhiteSpace(lesson.Name) || lesson.Name.Length>60 ||
           current.Lessons.Any(l=>String.Equals(l.Name,lesson.Name,StringComparison.OrdinalIgnoreCase)))
            throw new ArgumentException("Give this recipe a unique name.");
        Change(data=>data.Lessons.Add(lesson),true);
    }
    public void ForgetLesson(string name){
        Change(data=>data.Lessons.RemoveAll(l=>l.Name==name),true);
    }
}
