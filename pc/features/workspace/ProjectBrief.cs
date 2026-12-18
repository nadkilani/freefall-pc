using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;

sealed class ProjectBrief {
    public sealed class Card {
        public string Topic,Text,Source;
    }
    public string Title,Snapshot,Coverage;
    public List<Card> Items=new List<Card>();
    public static string Short(string s,int length){
        s=Regex.Replace(s.Trim(),@"\s+"," ");
        if(s.Length<=length)return s;
        int cut=s.LastIndexOf(' ',length);
        if(cut<length/2)cut=Char.IsHighSurrogate(s[length-1])?length-1:length;
        return s.Substring(0,cut)+"…";
    }
    public static ProjectBrief Build(ProjectVault.Version v,string subject,string version,CancellationToken stop){
        var index=ProjectEvidence.Read(v,stop);
        var brief=new ProjectBrief{Title=subject==""?new DirectoryInfo(v.Root).Name:subject,
            Snapshot=version,Coverage=index.Coverage()};
        // Local workers only. No model sees the folder. A search term ranks
        // evidence, while actions and warnings consider the entire project.
        var work=new Func<IEnumerable<Card>>[]{
            ()=>Pick(index,subject,stop),
            ()=>Extract(index,stop,"Next steps",@"\b(will|must|follow[- ]up|action|due|deadline|assigned to|next step|by (?:mon|tues|wednes|thurs|fri)day)\b"),
            ()=>Extract(index,stop,"Risks to review",@"\b(blocked|delay(?:ed)?|risks?|overdue|conflict|unconfirmed|pending|shortfall|at risk)\b"),
            ()=>WorkbookAudit.Review(index,stop).Take(6).Select(f=>new Card{Topic="Workbook checks",
                Source=f.Source+"  /  "+f.Address,Text=f.Title+". "+f.Why})
        };
        var jobs=work.Select(fn=>Task.Run(()=>fn().ToArray(),stop)).ToArray();
        Task.WhenAll(jobs).GetAwaiter().GetResult();
        foreach(var job in jobs)brief.Items.AddRange(job.Result);
        return brief;
    }
    static IEnumerable<Card> Pick(ProjectEvidence data,string subject,CancellationToken stop){
        var rows=subject==""?data.Lines.AsEnumerable():data.Search(subject);
        var seen=new HashSet<string>();
        foreach(var p in rows){
            stop.ThrowIfCancellationRequested();
            if(!seen.Add(p.File))continue;
            yield return new Card{Topic="Source highlights",Text=p.Text,Source=p.Citation};
            if(seen.Count>=6)yield break;
        }
    }
    static IEnumerable<Card> Extract(ProjectEvidence data,CancellationToken stop,string topic,string pattern){
        var matches=new Regex(pattern,RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
        int n=0;
        foreach(var p in data.Lines){
            stop.ThrowIfCancellationRequested();
            var hit=matches.Match(p.FullText);
            if(!hit.Success)continue;
            yield return new Card{Topic=topic,Source=p.Citation,Text=ProjectEvidence.Excerpt(p,hit.Index).Text};
            if(++n==6)yield break;
        }
    }
}
partial class Desktop {
    Task Check_ProjectBrief(){
        var stop=CancellationToken.None;
        var path=Path.Combine(Path.GetTempPath(),"jm-brief-"+Guid.NewGuid().ToString("N"));
        var v=new ProjectVault.Version{Root=path};
        v.Files.Add("notes.md",System.Text.Encoding.UTF8.GetBytes("Austin & Portland\nDeadline Friday\nRisk: capacity"));
        try{
            var brief=ProjectBrief.Build(v,"Austin","Sample",stop);
            if(brief.Items.Count!=3)throw new Exception("Missing source, action or risk");
            brief.Items.RemoveAt(1);
            brief.Items[0].Text+="\r\n\u001bExtra details";
            var output=OfficeReport.Export(brief,path,stop);
            var data=ProjectEvidence.Read(ProjectVault.ReadFolder(output,stop),stop);
            if(data.Skipped.Count!=0 || data.Search("Portland").Select(p=>p.File).Distinct().Count()!=2 ||
                data.Search("Friday").Length!=0)throw new Exception("Report export content");
        }finally{if(Directory.Exists(path))Directory.Delete(path,true);}
        return Task.FromResult(0);
    }
    sealed partial class Workspace {
        sealed partial class ProjectDesk {
            partial void AddBriefing(){
                Add(tools,"Build briefing",PrepareBrief);
            }
            void PrepareBrief(){
                if(current==null || work!=null)return;
                string subject=query.Text.Trim(),version=versions.Text;
                var v=current;
                Run(stop=>{
                    var report=ProjectBrief.Build(v,subject,version,stop);
                    return ()=>ReviewBrief(report);
                });
            }
            void ReviewBrief(ProjectBrief brief){
                if(brief.Items.Count==0){info.Text="No matching evidence or review items. "+brief.Coverage;return;}
                info.Text=brief.Coverage;
                var sheet=owner.Sheet("Review briefing");sheet.Owner=view;
                var pane=new DockPanel{Margin=Theme.WindowPad};sheet.Content=pane;
                var name=Ui.TextField("Report title",100);name.Text=ProjectBrief.Short(brief.Title,95);
                DockTop(pane,Ui.Field("Report title",name));
                DockTop(pane,Ui.Note("Edit or uncheck items. Highlights use your search. Action phrases, risks and Excel checks cover the whole snapshot. Verify them against the sources before sharing."));
                var buttons=new WrapPanel{Margin=Theme.Above};
                DockPanel.SetDock(buttons,Dock.Bottom);pane.Children.Add(buttons);
                var rows=new StackPanel();pane.Children.Add(ScrollArea(rows));
                var choices=new System.Collections.Generic.List<Func<ProjectBrief.Card>>();
                foreach(var group in brief.Items.GroupBy(c=>c.Topic)){
                    rows.Children.Add(Ui.Text(group.Key,Theme.SayLarge,Token.Ink));
                    foreach(var item in group){
                        var keep=Ui.Toggle(item.Source);keep.IsChecked=true;keep.Margin=Theme.Above;
                        var text=Ui.TextArea(item.Topic+" from "+item.Source,1000);text.Text=item.Text;text.Margin=Theme.Below;
                        rows.Children.Add(keep);rows.Children.Add(text);
                        choices.Add(()=>keep.IsChecked!=true || String.IsNullOrWhiteSpace(text.Text)?null:
                            new ProjectBrief.Card{Source=item.Source,Topic=item.Topic,Text=text.Text.Trim()});
                    }
                }
                Add(buttons,"Cancel",()=>sheet.Close());
                Add(buttons,"Export Word and PowerPoint",delegate{
                    var selected=choices.Select(f=>f()).Where(c=>c!=null).ToList();
                    if(selected.Count==0 || String.IsNullOrWhiteSpace(name.Text)){
                        MessageBox.Show(sheet,"Keep at least one item and provide a title.");return;
                    }
                    string directory=Choose("Create unencrypted Word and PowerPoint documents in a new folder. Slides shorten long excerpts. Nothing is sent.");
                    if(directory==null)return;
                    brief.Items=selected;brief.Title=name.Text.Trim();
                    sheet.Close();
                    Run(stop=>{
                        var path=OfficeReport.Export(brief,directory,stop);
                        return ()=>Report(path+"\r\n\r\n"+String.Join("\r\n\r\n",selected.Select(c=>c.Text+"\r\n"+c.Source)),
                            "Created Briefing.docx and Briefing.pptx in a new folder.");
                    });
                });
                sheet.ShowDialog();
            }
        }
    }
}
