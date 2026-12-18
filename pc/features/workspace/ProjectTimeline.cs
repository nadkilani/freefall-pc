using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;

static class ProjectTimeline {
    internal class Entry {
        public string Path,Root,Details;
        public bool Available;
    }
    // Hold excerpts only. Each document index can be collected as soon as its
    // version has been examined. Never persist a second copy of the history.
    internal static List<Entry> Search(ProjectVault vault,string[] paths,string words,CancellationToken stop){
        var rows=new List<Entry>();
        foreach(string path in paths){
            stop.ThrowIfCancellationRequested();
            try{
                var v=vault.Load(path);
                var index=ProjectEvidence.Read(v,stop);
                var hits=words==""?index.Lines.Take(4).ToArray():index.Search(words).Take(6).ToArray();
                if(words!="" && hits.Length==0 && index.Skipped.Count==0 && index.Partial.Count==0 &&
                    v.Root.IndexOf(words,StringComparison.OrdinalIgnoreCase)<0)continue;
                rows.Add(new Entry{Path=path,Root=v.Root,Available=true,Details=index.Coverage()+"\r\n"+
                    (hits.Length==0?"No matching passage.":String.Join("\r\n\r\n",hits.Select(h=>h.Citation+"\r\n"+h.Text)))});
            }catch(OperationCanceledException){throw;}
            catch(Exception){rows.Add(new Entry{Path=path,Root="Unavailable",Details="This snapshot could not be read."});}
        }
        return rows;
    }
}

partial class Desktop {
    Task Check_ProjectTimeline(){
        string dir=Path.Combine(Path.GetTempPath(),Guid.NewGuid().ToString("N"));
        var vault=new ProjectVault(dir);
        try{
            var v=new ProjectVault.Version{Root=dir};
            v.Files.Add("first.md",System.Text.Encoding.UTF8.GetBytes("week one\ninitial decision"));
            string old=vault.Save(v);
            v.Files["first.md"]=System.Text.Encoding.UTF8.GetBytes("week two");
            var second=Path.Combine(Path.GetDirectoryName(old),"old.jmhistory");
            File.Move(old,second);vault.Save(v);
            var found=ProjectTimeline.Search(vault,vault.List(),"decision",CancellationToken.None).Single();
            if(found.Path!=second || !found.Details.Contains("Line 2"))throw new Exception("Wrong snapshot");
            File.Delete(second);
            if(ProjectTimeline.Search(vault,vault.List(),"decision",CancellationToken.None).Count!=0)
                throw new Exception("Forgotten version found");
        }finally{if(Directory.Exists(dir))Directory.Delete(dir,true);}
        return Task.FromResult(0);
    }
    sealed partial class Workspace {
        sealed partial class ProjectDesk {
            string keepPassages;
            void Timeline(){
                if(work!=null)return;
                var words=query.Text.Trim();
                var files=paths.ToArray();
                Run(stop=>{
                    var hits=ProjectTimeline.Search(vault,files,words,stop);
                    return delegate{
                        if(hits.Count==0){info.Text="No saved versions matched. Clear the search to see every version.";return;}
                        var page=owner.Sheet("Search history");page.Owner=view;
                        var pane=new DockPanel{Margin=Theme.WindowPad};page.Content=pane;
                        DockTop(pane,Ui.Text(words==""?"All saved versions":"History for “"+words+"”",Theme.SayLarge,Token.Ink));
                        DockTop(pane,Ui.Note("Pick up a saved version to search, compare or continue working on a draft. Files on disk stay unchanged."));
                        var cards=new StackPanel();
                        pane.Children.Add(new ScrollViewer{Content=cards,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
                        foreach(var entry in hits){
                            var item=new StackPanel{Margin=Theme.Below};
                            item.Children.Add(Ui.FactLine(VersionLabel(entry.Path)));
                            item.Children.Add(Ui.Note(entry.Root+"\n"+entry.Details));
                            if(entry.Available)item.Children.Add(Ui.Secondary("Use this version","Select saved project",delegate{
                                page.Close();
                                int index=Array.IndexOf(paths,entry.Path);
                                if(index<0)return;
                                if(versions.SelectedIndex!=index){
                                    keepPassages=entry.Details;
                                    versions.SelectedIndex=index;
                                }else if(current!=null)Report(entry.Details,entry.Root);
                                else Load();
                            }));
                            cards.Children.Add(item);
                        }
                        page.ShowDialog();
                    };
                });
            }
        }
    }
}
