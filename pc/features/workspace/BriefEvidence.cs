using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;

// Compare edited results to the immutable input from the last run. A direct
// match means only that this exact line occurred in that brief.
sealed class BriefEvidence {
    readonly Dictionary<string,int> lines=new Dictionary<string,int>(StringComparer.Ordinal);
    readonly HashSet<string> figures=new HashSet<string>(StringComparer.Ordinal);
    static readonly Regex Number=new Regex(@"[+\-\u2212]?(?:\d+|\.\d+)(?:[.,:/-]\d+)*%?");
    static string[] Rows(string text){return text.Replace("\r\n","\n").Replace('\r','\n').Split('\n');}
    public readonly string Numbered;
    public BriefEvidence(string source){
        var preview=new StringBuilder();
        int line=0;
        foreach(var raw in Rows(source)){
            line++;
            preview.Append(line).Append("   ").AppendLine(raw);
            string value=raw.Trim();
            if(value.Length>0 && !lines.ContainsKey(value))lines.Add(value,line);
            foreach(Match m in Number.Matches(value))figures.Add(m.Value);
        }
        Numbered=preview.ToString();
    }
    public enum Filter {All,Changed,NewFigures,Matches}
    public string Review(string result){
        int count;
        return Review(result,Filter.All,out count);
    }
    public string Review(string result,Filter filter,out int count){
        count=0;
        var report=new StringBuilder();
        foreach(string row in Rows(result)){
            string value=row.Trim();
            if(value.Length==0)continue;
            int line;
            if(lines.TryGetValue(value,out line)){
                if(filter==Filter.Changed || filter==Filter.NewFigures)continue;
                report.Append("Line ").Append(line);
            }else{
                if(filter==Filter.Matches)continue;
                var added=Number.Matches(value).Cast<Match>().Select(m=>m.Value)
                    .Where(n=>!figures.Contains(n)).Distinct(StringComparer.Ordinal).ToArray();
                if(filter==Filter.NewFigures && added.Length==0)continue;
                report.Append("Check wording");
                foreach(string number in added)report.Append("  ·  New figure ").Append(number);
            }
            count++;
            report.AppendLine().AppendLine(value).AppendLine();
        }
        return report.ToString();
    }
}
