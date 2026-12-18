using System;
using System.IO;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;

partial class Desktop {
    Task Check_ProjectEvidence(){
        var v=new ProjectVault.Version();
        v.Files.Add("launch.md",System.Text.Encoding.UTF8.GetBytes("Schedule\nBudget approved in Austin\nFollow up Friday"));
        v.Files.Add("invalid.xlsx",new byte[]{0,12});
        v.Files.Add("huge.csv",System.Text.Encoding.UTF8.GetBytes(String.Concat(Enumerable.Repeat("x\n",50001))));
        v.Files.Add("notes.md",System.Text.Encoding.UTF8.GetBytes(new string('a',920)+" downstream"));
        var index=ProjectEvidence.Read(v,CancellationToken.None);
        var match=index.Search("budget Austin").Single();
        if(match.Place!="Line 2" || index.Skipped.Count!=2 || index.Search("denied").Length!=0 ||
            !index.Search("downstream").Single().Text.Contains("downstream") || index.Search(new string('a',850)).Length!=0)
            throw new Exception("Evidence citations");
        return Task.FromResult(0);
    }
    sealed partial class Workspace {
        sealed partial class ProjectDesk {
            readonly TextBox query=Ui.TextField("Search the selected snapshot",160);
            partial void SetupTools(){
                var row=new DockPanel();DockPanel.SetDock(history,Dock.Right);row.Children.Add(history);row.Children.Add(query);
                options.Children.Add(Ui.Field("Search the selected version or all saved versions",row));
                query.KeyDown+=(s,e)=>{if(e.Key==Key.Enter){e.Handled=true;Search();}};
                Add(tools,"Find evidence",Search);
                Add(tools,"Use as draft",ToDraft);
                AddAnalysis();
            }
            partial void AddAnalysis();
            void ToDraft(){
                if(work!=null || current==null || String.IsNullOrWhiteSpace(result.Text))return;
                string body=result.Text;
                if(body.Length>32000){info.Text="Narrow the search to fit a 32,000 character note.";return;}
                view.Close();owner.Draft("Project report",body);
            }
            void Search(){
                string words=query.Text.Trim();
                if(current==null || work!=null)return;
                if(words==""){info.Text="Enter a project name, topic or phrase.";query.Focus();return;}
                var v=current;
                var version=versions.Text;
                Run(stop=>{
                    var index=ProjectEvidence.Read(v,stop);
                    var rows=index.Search(words);
                    string report="Evidence for “"+words+"”   /   "+version+"\r\n\r\n"+
                        (rows.Length==0?"No matching passages.":String.Join("\r\n\r\n",rows.Select((p,n)=>
                            "["+(n+1)+"]   "+p.Citation+"\r\n"+p.Text)));
                    return ()=>Report(report,rows.Length+" results shown   ·   "+index.Coverage());
                });
            }
        }
    }
}
