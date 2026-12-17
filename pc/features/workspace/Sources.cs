using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text.RegularExpressions;
using System.Threading;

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
    public string Label;
    string identity;
    byte[] digest;
    public string Caption {get{return Label+"  ·  "+Line;}}
    static byte[] Hash(byte[] bytes){
        using(var sha=SHA256.Create())return sha.ComputeHash(bytes);
    }
    byte[] CheckedBytes(){
        string id;
        var data=LocalText.Read(File,out id);
        if(id!=identity || !Hash(data).SequenceEqual(digest))throw new IOException();
        return data;
    }
    public string Context(){
        var lines=LocalText.Decode(CheckedBytes()).Replace("\r\n","\n").Replace('\r','\n').Split('\n');
        int first=Math.Max(1,Line-2),last=Math.Min(lines.Length,Line+2);
        return String.Join("\r\n",Enumerable.Range(first,last-first+1)
            .Select(i=>(i==Line?"> ":"  ")+i+"   "+lines[i-1]));
    }
    public static string Draft(SourceLine[] selected,CancellationToken stop){
        foreach(var group in selected.GroupBy(h=>h.File,StringComparer.OrdinalIgnoreCase)){
            stop.ThrowIfCancellationRequested();
            var first=group.First();
            first.CheckedBytes();
            if(group.Any(h=>h.identity!=first.identity || !h.digest.SequenceEqual(first.digest)))throw new IOException();
        }
        return String.Join("\r\n\r\n",selected.Select(h=>h.Caption+"\r\n"+h.Text));
    }
    static readonly Regex FollowUp=new Regex(@"\b(pending|owner|due|blocked|action|meeting|deadline|follow up|todo|waiting|will)\b|\[ \]|\?",
        RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
    public static SourceLine[] Search(IEnumerable<string> paths,string words,bool agenda,out int missed,
                                      CancellationToken stop=default(CancellationToken)){
        var terms=words.Split((char[])null,StringSplitOptions.RemoveEmptyEntries)
            .Distinct(StringComparer.OrdinalIgnoreCase).ToArray();
        if(terms.Length>12 || (!agenda && terms.Length==0))throw new ArgumentException();
        var hits=new List<SourceLine>();missed=0;
        var selected=paths.Distinct(StringComparer.OrdinalIgnoreCase).Take(30).ToArray();
        foreach(string path in selected){
            stop.ThrowIfCancellationRequested();
            string content,id;
            byte[] bytes;
            try{
                using(var input=LocalText.Open(path,false)){
                    id=LocalText.Identity(input,path);
                    bytes=LocalText.Bytes(input);
                }
                content=LocalText.Decode(bytes);
            }
            catch(Exception){missed++;continue;}
            byte[] hash=null;
            var label=Path.GetFileName(path);
            var inName=terms.Select(t=>label.IndexOf(t,StringComparison.OrdinalIgnoreCase)>=0).ToArray();
            int number=0,occurrences=0;
            foreach(var candidate in selected){
                if(!String.Equals(Path.GetFileName(candidate),label,StringComparison.OrdinalIgnoreCase))continue;
                occurrences++;
                if(candidate==path)number=occurrences;
            }
            if(occurrences>1)label+=" ("+number+")";
            // Equal scores keep line order. Only a full bucket of perfect
            // matches guarantees that a later line cannot beat the top 20.
            const int limit=20;
            var buckets=new List<SourceLine>[terms.Length+1];
            using(var rows=new StringReader(content)){
                string raw;
                int lineNumber=0;
                while((raw=rows.ReadLine())!=null){
                    stop.ThrowIfCancellationRequested();
                    lineNumber++;
                    string line=raw.Trim();
                    if(line.Length==0)continue;
                    int score=0;
                    for(int i=0;i<terms.Length;i++){
                        if(line.IndexOf(terms[i],StringComparison.OrdinalIgnoreCase)>=0)score++;
                        else if(!inName[i]){score=-1;break;}
                    }
                    if(score<0 || (agenda && !FollowUp.IsMatch(line)))continue;
                    var bucket=buckets[score] ?? (buckets[score]=new List<SourceLine>());
                    if(bucket.Count==limit)continue;
                    if(hash==null)hash=Hash(bytes);
                    bucket.Add(new SourceLine{File=path,Label=label,Line=lineNumber,Text=line,Score=score,
                        identity=id,digest=hash});
                    if(score==terms.Length && bucket.Count==limit)break;
                }
            }
            hits.AddRange(buckets.Reverse().Where(b=>b!=null).SelectMany(b=>b).Take(limit));
        }
        return hits.OrderByDescending(h=>h.Score).ThenBy(h=>h.File,StringComparer.OrdinalIgnoreCase)
            .ThenBy(h=>h.Line).Take(60).ToArray();
    }
}
