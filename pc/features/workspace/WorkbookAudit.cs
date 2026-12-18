using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using Cell=ProjectEvidence.Cell;

// Structural checks only. Never evaluate a formula, open a link or edit a workbook.
static class WorkbookAudit {
    public sealed class Finding {
        public string Source,Address,Title,Why;
        public bool Error;
        public override string ToString(){return (Error?"ERROR":"CHECK")+"   "+Source+"   /   "+Address+"\r\n"+Title+"   ·   "+Why;}
    }
    static readonly Regex Reference=new Regex(@"(?<![\w$.!])(\$?[A-Z]{1,3})(\$?)([1-9][0-9]{0,6})(?![\w.(])");
    static bool InGrid(Match m){
        return ProjectEvidence.ColumnIndex(m.Groups[1].Value.TrimStart('$'))<=16384 &&
            Int32.Parse(m.Groups[3].Value)<=1048576;
    }
    static readonly Regex Sum=new Regex(@"^SUM\(([A-Z]{1,3})(\d{1,7}):\1(\d{1,7})\)$",RegexOptions.IgnoreCase);
    static string Pattern(Cell cell){
        if(cell==null || String.IsNullOrEmpty(cell.Formula) || cell.Formula.Contains("\"") ||
            cell.Formula.Contains("!") || cell.Formula.Contains("["))return null;
        return Reference.Replace(cell.Formula,m=>!InGrid(m) || m.Groups[2].Value=="$"?m.Value:
            m.Groups[1].Value+"["+(Int32.Parse(m.Groups[3].Value)-cell.Row)+"]");
    }
    static string Column(Cell c){return c.Address.TrimEnd("0123456789".ToCharArray());}
    // Only expand unambiguous, same-sheet A1 formulas. Leave complex followers unknown.
    internal static string Translate(Cell master,int column,int row){
        string formula=master.Formula;
        if(formula.IndexOfAny(new[]{'!', '"', '[', '…'})>=0 ||
            Regex.IsMatch(formula,@"(?i)(?:[a-z]\s*:|:\s*\$?\d)"))return "";
        int shift=column-ProjectEvidence.ColumnIndex(Column(master));
        return Reference.Replace(formula,m=>{
            if(!InGrid(m))return m.Value;
            string col=m.Groups[1].Value, absolute=m.Groups[2].Value;
            int r=Int32.Parse(m.Groups[3].Value)+(absolute==""?row-master.Row:0);
            if(!col.StartsWith("$")){
                int c=ProjectEvidence.ColumnIndex(col)+shift;
                if(c<1 || c>16384)return "#REF!";
                col=ProjectEvidence.ColumnName(c);
            }
            return r<1 || r>1048576?"#REF!":col+absolute+r;
        });
    }
    static bool Numeric(Cell c){return c!=null && (c.Kind=="" || c.Kind=="n") && (c.Formula!=null || c.Value!="");}
    public static List<Finding> Review(ProjectEvidence evidence,CancellationToken stop){
        var issues=new List<Finding>();
        foreach(var sheet in evidence.Sheets){
            stop.ThrowIfCancellationRequested();
            string source=sheet.File+"   /   "+sheet.Name;
            var rows=sheet.Cells.Where(c=>!c.Hidden).ToLookup(c=>c.Row);
            var lookup=rows.SelectMany(r=>r).ToDictionary(c=>c.Address,StringComparer.OrdinalIgnoreCase);
            Func<string,Cell> at=key=>{Cell value;return lookup.TryGetValue(key,out value)?value:null;};
            var dependents=new Dictionary<string,HashSet<string>>(StringComparer.OrdinalIgnoreCase);
            foreach(var c in lookup.Values.Where(c=>!String.IsNullOrEmpty(c.Formula) && !c.Formula.Contains("!") &&
                    !c.Formula.Contains("\"") && !c.Formula.Contains(":"))){
                foreach(Match m in Reference.Matches(c.Formula)){
                    string key=m.Value.Replace("$","");
                    HashSet<string> list;
                    if(!dependents.TryGetValue(key,out list))dependents[key]=list=new HashSet<string>();
                    list.Add(c.Address);
                }
            }
            Action<string,string,string,bool> flag=(address,title,reason,error)=>{
                HashSet<string> targets;
                if(dependents.TryGetValue(address,out targets))
                    reason+=" Direct references include "+String.Join(", ",targets.Take(4))+".";
                if(issues.Count<500)issues.Add(new Finding{Source=source,Address=address,Title=title,Why=reason,Error=error});
            };
            var first=new Dictionary<string,int>();
            foreach(var row in rows.OrderBy(r=>r.Key)){
                stop.ThrowIfCancellationRequested();
                if(row.Count()<2 || row.Any(c=>c.Formula!=null || c.Value.Length>290))continue;
                string key=String.Join("|",row.OrderBy(c=>c.Address).Select(c=>Column(c)+"="+c.Value.Length+":"+c.Value));
                int earlier;
                if(first.TryGetValue(key,out earlier))flag("Row "+row.Key,"Repeated row","Same stored values as row "+earlier+". Verify whether both entries belong.",false);
                else first.Add(key,row.Key);
            }
            foreach(var c in lookup.Values){
                stop.ThrowIfCancellationRequested();
                string col=Column(c);
                if(c.Kind=="e")flag(c.Address,"Excel error",c.Value,true);
                else if(c.Formula!=null && c.Formula.Contains("#REF!") && !c.Formula.Contains("\""))
                    flag(c.Address,"Broken reference","The formula has a broken reference, shown as #REF.",true);
                if(String.IsNullOrEmpty(c.Formula))continue;
                var sum=Sum.Match(c.Formula);
                if(sum.Success && sum.Groups[1].Value==col && Int32.Parse(sum.Groups[3].Value)==c.Row-2 &&
                    Numeric(at(col+(c.Row-1))))
                    flag(c.Address,"Possible missing row","The sum stops at "+col+(c.Row-2)+" but "+col+(c.Row-1)+" also has a number or formula.",false);
                var next=at(col+(c.Row+2));
                string pattern=Pattern(c);
                if(pattern==null || pattern!=Pattern(next))continue;
                var middle=at(col+(c.Row+1));
                if(middle!=null && (middle.Formula=="" || Pattern(middle)==pattern))continue;
                if(middle==null && !rows.Contains(c.Row+1))continue;
                string problem=middle==null?"Formula gap":middle.Formula==null?"Value between formulas":"Formula pattern changed";
                flag(col+(c.Row+1),problem,"The formulas at "+c.Address+" and "+next.Address+
                    " follow the same relative pattern. Check this cell before relying on the result.",false);
            }
        }
        return issues.OrderByDescending(f=>f.Error).ThenBy(f=>f.Source).ToList();
    }
    public static string Summary(ProjectEvidence data,IList<Finding> issues){
        string heading="Workbook review   /   "+data.Sheets.Count+" sheets   /   "+issues.Count+(issues.Count==500?"+":"")+" findings";
        return heading+"\r\n\r\n"+(data.Sheets.Count==0?"No readable worksheets in this snapshot.":issues.Count==0?
            "No matches for these checks. This does not verify the workbook.":String.Join("\r\n\r\n",issues.Take(80)))+
            "\r\n\r\nShowing up to 80 findings. Checks use stored values and simple formula patterns. Hidden rows and sheets are skipped. Direct references exclude ranges and cross-sheet formulas. Check flags may be intentional.";
    }
}

partial class Desktop {
    Task Check_WorkbookAudit(){
        var master=new Cell{Row=2,Address="D2",Formula="B2*$C2+A$1+$A$1"};
        if(WorkbookAudit.Translate(master,5,4)!="C4*$C4+B$1+$A$1")throw new Exception("Shared formula offset");
        master.Formula="YTD2025+B2";
        if(WorkbookAudit.Translate(master,5,4)!="YTD2025+C4")throw new Exception("Named range shifted");
        master.Formula="SUM(A:A)";
        if(WorkbookAudit.Translate(master,5,4)!="")throw new Exception("Whole column inferred");
        var data=ProjectEvidence.Read(new ProjectVault.Version(),CancellationToken.None);
        var tab=new ProjectEvidence.Sheet{File="sample.xlsx",Name="Regions"};
        data.Sheets.Add(tab);
        for(int r=2;r<=7;r++)tab.Cells.Add(new Cell{Address="D"+r,Kind="n",Value="3",Row=r,Formula=r==4?null:"B"+r+"*C"+r});
        tab.Cells.Add(new Cell{Address="D8",Formula="SUM(D2:D6)",Row=8});
        tab.Cells.Add(new Cell{Address="E4",Formula="D4*2",Row=4});
        var review=WorkbookAudit.Review(data,CancellationToken.None);
        if(review.Count!=2 || !review.Any(f=>f.Address=="D4" && f.Why.Contains("E4")) ||
            !review.Any(f=>f.Address=="D8"))throw new Exception("Audit missed the hardcode or the short total");
        tab.Cells[2].Formula="B4*C4";tab.Cells[6].Formula="SUM(D2:D7)";
        if(WorkbookAudit.Review(data,CancellationToken.None).Count!=0)throw new Exception("Stale findings");
        return Task.FromResult(0);
    }
    sealed partial class Workspace {
        sealed partial class ProjectDesk {
            partial void AddAnalysis(){
                Add(tools,"Check Excel",Audit);
                AddBriefing();
            }
            partial void AddBriefing();
            void Audit(){
                if(work!=null || current==null)return;
                var v=current;
                Run(stop=>{
                    var data=ProjectEvidence.Read(v,stop);
                    var findings=WorkbookAudit.Review(data,stop);
                    string summary=WorkbookAudit.Summary(data,findings);
                    return ()=>Report(summary,data.Coverage());
                });
            }
        }
    }
}
