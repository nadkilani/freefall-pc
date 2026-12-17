using System;
using System.Collections.Generic;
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
    public string Review(string result){
        var report=new StringBuilder();
        foreach(string row in Rows(result)){
            string value=row.Trim();
            if(value.Length==0)continue;
            int line;
            if(lines.TryGetValue(value,out line))report.Append("Line ").Append(line);
            else {
                report.Append("Check wording");
                var seen=new HashSet<string>(StringComparer.Ordinal);
                foreach(Match m in Number.Matches(value))
                    if(!figures.Contains(m.Value) && seen.Add(m.Value))
                        report.Append("  ·  New figure ").Append(m.Value);
            }
            report.AppendLine().AppendLine(value).AppendLine();
        }
        return report.ToString();
    }
}
