using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;

sealed partial class Notebook {
    public sealed partial class Data {
        public List<Link> Sources=new List<Link>();
    }
    public sealed class Link {
        public string Path;
        public long Until;
    }
    public string[] Sources(long now){
        if(current.Sources.Any(l=>l.Until<=now))Change(d=>d.Sources.RemoveAll(l=>l.Until<=now),true);
        return current.Sources.Select(l=>l.Path).ToArray();
    }
    public void Unlink(string path){
        Change(d=>d.Sources.RemoveAll(l=>String.Equals(l.Path,path,StringComparison.OrdinalIgnoreCase)),true);
    }
    public void SetSources(IEnumerable<string> paths,long until){
        var links=paths.Distinct(StringComparer.OrdinalIgnoreCase).Select(p=>new Link{Path=p,Until=until}).ToList();
        if(links.Count>30)throw new ArgumentException();
        Change(d=>d.Sources=links,true);
    }
}

// Keep content in memory for one explicit search. Snippets carry the exact
// file and line number and are never used as commands or automatic prompts.
sealed class SourceLine {
    public string File,Text;
    public int Line,Score;
    public string Caption {get{return Path.GetFileName(File)+"  ·  "+Line;}}
    static readonly Regex FollowUp=new Regex(@"\b(pending|owner|due|blocked|action|meeting|deadline|follow up|todo|waiting|will)\b|\[ \]|\?",
        RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
    public static SourceLine[] Search(IEnumerable<string> paths,string words,bool agenda,out int missed){
        var terms=words.Split((char[])null,StringSplitOptions.RemoveEmptyEntries)
            .Distinct(StringComparer.OrdinalIgnoreCase).ToArray();
        if(terms.Length>12 || (!agenda && terms.Length==0))throw new ArgumentException();
        var hits=new List<SourceLine>();missed=0;
        foreach(string path in paths.Distinct(StringComparer.OrdinalIgnoreCase).Take(30)){
            string[] rows;
            try{rows=LocalText.Decode(LocalText.Read(path)).Replace("\r\n","\n").Split('\n');}
            catch(Exception){missed++;continue;}
            int count=0;
            for(int i=0;i<rows.Length && count<20;i++){
                string line=rows[i].Trim();
                if(line.Length==0 || (agenda && !FollowUp.IsMatch(line)))continue;
                string haystack=Path.GetFileName(path)+" "+line;
                if(!terms.All(t=>haystack.IndexOf(t,StringComparison.OrdinalIgnoreCase)>=0))continue;
                count++;
                hits.Add(new SourceLine{File=path,Line=i+1,Text=line,
                    Score=terms.Count(t=>line.IndexOf(t,StringComparison.OrdinalIgnoreCase)>=0)});
            }
        }
        return hits.OrderByDescending(h=>h.Score).ThenBy(h=>h.File,StringComparer.OrdinalIgnoreCase)
            .ThenBy(h=>h.Line).Take(60).ToArray();
    }
}
