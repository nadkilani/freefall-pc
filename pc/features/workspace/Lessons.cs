using System;
using System.Collections.Generic;
using System.Linq;

sealed partial class Notebook {
    public sealed partial class Data {
        public List<Lesson> Lessons=new List<Lesson>();
    }
    public sealed class Step {
        public string Before, After;
        public static Step Learn(string before,string after){
            if(before==after)throw new ArgumentException("Edit the sample first.");
            // Match whole changed lines, so a shared letter at either end of
            // a client name never becomes a hidden part of the template.
            if(after.StartsWith(before,StringComparison.Ordinal) && before.Length>0)
                return new Step{Before="",After=after.Substring(before.Length)};
            if(after.EndsWith(before,StringComparison.Ordinal) && before.Length>0)
                return new Step{Before=null,After=after.Substring(0,after.Length-before.Length)};
            int start=0,last=0;
            while(start<before.Length && start<after.Length && before[start]==after[start]){
                if(before[start++]=='\n')last=start;
            }
            int end=0,tail=0;
            while(end<before.Length-last && end<after.Length-last &&
                  before[before.Length-end-1]==after[after.Length-end-1]){
                end++;
                if(before[before.Length-end]=='\n')tail=end;
            }
            string match=before.Substring(last,before.Length-last-tail);
            if(match.Length==0)throw new ArgumentException("Change an existing line or add text at the start or end.");
            var step=new Step{Before=match,After=after.Substring(last,after.Length-last-tail)};
            if(step.Apply(before,"{{input}}")!=after)throw new ArgumentException("Try a smaller edit.");
            return step;
        }
        public string Apply(string text,string value){
            string replacement=After.Replace("{{input}}",value);
            if(Before==null)return replacement+text;
            if(Before=="")return text+replacement;
            int i=text.IndexOf(Before,StringComparison.Ordinal);
            if(i<0 || text.IndexOf(Before,i+1,StringComparison.Ordinal)>=0)
                throw new ArgumentException("The original text must occur exactly once.");
            return text.Substring(0,i)+replacement+text.Substring(i+Before.Length);
        }
        public override string ToString(){
            if(Before==null)return "Add at the start\n"+After;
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
