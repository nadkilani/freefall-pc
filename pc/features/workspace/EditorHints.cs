using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text.RegularExpressions;

// Off unless explicitly enabled for the current window. Exact arithmetic
// only for plain, invariant sums. Skip anything that looks like a formula,
// ambiguous date, currency, thousands separator or floating-point estimate.
sealed class EditorHint {
    public int Start,Length;
    public string Reason,Replacement;
    static readonly Regex Sum=new Regex(@"^(-?[0-9]{1,12}(?:\.[0-9]{1,4})?(?:[ \t]*\+[ \t]*-?[0-9]{1,12}(?:\.[0-9]{1,4})?){1,30})[ \t]*=[ \t]*(-?[0-9]{1,16}(?:\.[0-9]{1,4})?)$",
        RegexOptions.CultureInvariant,TimeSpan.FromMilliseconds(50));
    static readonly Regex Day=new Regex(@"^([0-9]{4}-[0-9]{2}-[0-9]{2})\s+(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b",
        RegexOptions.CultureInvariant|RegexOptions.IgnoreCase);
    static readonly Regex Amount=new Regex(@"^-?[0-9]{1,16}(?:\.[0-9]{1,4})?$",RegexOptions.CultureInvariant);
    // Only a complete, rectangular paste with a header and an explicit final
    // total qualifies. A blank, formula or formatted value excludes its column.
    static EditorHint TableTotal(List<string[]> rows,int lineNumber,int start,int skip){
        var total=rows[rows.Count-1];
        foreach(var row in rows){
            if(row.Length!=total.Length || String.IsNullOrWhiteSpace(row[0]))return null;
            if(row!=total && row[0].IndexOf("total",StringComparison.OrdinalIgnoreCase)>=0)return null;
        }
        int cellStart=start;
        for(int i=1;i<total.Length;i++){
            cellStart+=total[i-1].Length+1;
            string heading=rows[0][i].Trim(),shown=total[i].Trim();
            if(heading.Length==0 || !Char.IsLetter(heading[0]) || !Amount.IsMatch(shown))continue;
            int offset=cellStart+total[i].IndexOf(shown,StringComparison.Ordinal);
            if(offset<skip)continue;
            decimal sum=0;
            bool exact=true;
            for(int r=1;r<rows.Count-1;r++){
                string value=rows[r][i].Trim();
                if(!Amount.IsMatch(value)){exact=false;break;}
                sum+=decimal.Parse(value,CultureInfo.InvariantCulture);
            }
            if(!exact || sum==decimal.Parse(shown,CultureInfo.InvariantCulture))continue;
            string replacement=sum.ToString(CultureInfo.InvariantCulture);
            return new EditorHint{Start=offset,Length=shown.Length,Replacement=replacement,
                Reason="Column "+(i+1)+" adds up to "+replacement+" across lines "+
                    (lineNumber-rows.Count+2)+" to "+(lineNumber-1)+"."};
        }
        return null;
    }
    public static EditorHint Check(string body,int skip){
        string previous="";
        int lineNumber=0;
        var table=new List<string[]>();
        for(int start=0;start<body.Length;){
            lineNumber++;
            int end=body.IndexOf('\n',start);
            if(end<0)end=body.Length;
            var raw=body.Substring(start,end-start).TrimEnd('\r');
            if(raw.IndexOf('\t')<0)table.Clear();
            else table.Add(raw.Split('\t'));
            var line=raw.Trim();
            int offset=body.IndexOf(line,start,end-start,StringComparison.Ordinal);
            if(line.Length>0 && end>=skip){
                var token=Notebook.Lesson.FieldPattern.Match(line,Math.Min(line.Length,Math.Max(0,skip-offset)));
                if(token.Success)return new EditorHint{Start=offset+token.Index,Length=token.Length,Reason="This draft still has an unfilled value."};
                if(table.Count>=4 && String.Equals(table[table.Count-1][0].Trim(),"total",StringComparison.OrdinalIgnoreCase)){
                    int next=end<body.Length?end+1:end;
                    int nextEnd=body.IndexOf('\n',next);
                    if(nextEnd<0)nextEnd=body.Length;
                    if(body.IndexOf('\t',next,nextEnd-next)<0){
                        var hint=TableTotal(table,lineNumber,start,skip);
                        if(hint!=null)return hint;
                    }
                }
                if(table.Count==0 && start>=skip && line.Length>=4 && previous==raw)
                    return new EditorHint{Start=start,Length=Math.Min(body.Length,end+1)-start,
                        Reason="This line repeats the one above it.",Replacement=""};
                var d=Day.Match(line);
                DateTime date;
                if(start>=skip && d.Success && DateTime.TryParseExact(d.Groups[1].Value,"yyyy-MM-dd",CultureInfo.InvariantCulture,
                    DateTimeStyles.None,out date) && !String.Equals(date.DayOfWeek.ToString(),d.Groups[2].Value,StringComparison.OrdinalIgnoreCase))
                    return new EditorHint{Start=offset+d.Groups[2].Index,Length=d.Groups[2].Length,
                        Reason="That date falls on "+date.DayOfWeek+".",Replacement=date.DayOfWeek.ToString()};
                if(start>=skip && line.Length<=600 && line.Contains("=")){
                    var s=Sum.Match(line);
                    if(s.Success){
                        decimal total=0;
                        foreach(var n in s.Groups[1].Value.Split('+'))total+=decimal.Parse(n,CultureInfo.InvariantCulture);
                        if(total!=decimal.Parse(s.Groups[2].Value,CultureInfo.InvariantCulture)){
                            string value=total.ToString(CultureInfo.InvariantCulture);
                            return new EditorHint{Start=offset+s.Groups[2].Index,Length=s.Groups[2].Length,
                                Reason="These numbers add up to "+value+".",Replacement=value};
                        }
                    }
                }
            }
            previous=raw;start=end+1;
        }
        return null;
    }
}
