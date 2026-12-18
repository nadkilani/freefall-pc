using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;

static class SelectedRecovery {
    public static ProjectVault.Version Prepare(ProjectVault.Version old,ProjectVault.Version disk,IEnumerable<string> chosen){
        var copy=new ProjectVault.Version{Root=old.Root};
        foreach(var f in disk.Files)copy.Files.Add(f.Key,f.Value);
        foreach(var key in chosen){
            copy.Files.Remove(key);copy.Files.Add(key,old.Files[key]);
        }
        if(copy.Files.Count>150 || copy.Files.Values.Sum(f=>(long)f.Length)>32*1024*1024)
            throw new IOException("The combined project exceeds the snapshot limits. Recover only the selected files.");
        return copy;
    }
    public static string Write(ProjectVault.Version copy,string target,CancellationToken stop){
        var output=ProjectVault.Restore(copy,target,stop);
        if(ProjectVault.Compare(copy,ProjectVault.ReadFolder(output,stop)).Any())
            throw new IOException("The recovered copy could not be verified. Check "+output);
        return output;
    }
}
partial class Desktop {
    Task Check_SelectedRecovery(){
        string home=Directory.CreateDirectory(Path.Combine(Path.GetTempPath(),Guid.NewGuid().ToString("N"))).FullName;
        try{
            var stop=CancellationToken.None;
            var file=Path.Combine(home,"one.md");
            File.WriteAllText(file,"before");
            File.WriteAllText(Path.Combine(home,"two.md"),"old");
            var old=ProjectVault.ReadFolder(home,stop);
            File.WriteAllText(file,"after");File.WriteAllText(Path.Combine(home,"two.md"),"keep");
            var picked=new[]{"one.md"};
            using(var grow=File.OpenWrite(file))grow.SetLength(34000000);
            var copy=SelectedRecovery.Prepare(old,ProjectVault.Remaining(home,stop,picked),picked);
            var output=SelectedRecovery.Write(copy,home,stop);
            if(File.ReadAllText(Path.Combine(output,"one.md"))!="before" ||
               File.ReadAllText(Path.Combine(output,"two.md"))!="keep" || new FileInfo(file).Length!=34000000)
                throw new Exception("Selective restore");
        }finally{Directory.Delete(home,true);}
        return Task.FromResult(0);
    }
    sealed partial class Workspace {
        sealed partial class ProjectDesk {
            void RecoverMenu(){
                if(work!=null || current==null)return;
                var saved=current;
                var page=owner.Sheet("Recover files");page.Owner=view;
                var pane=new DockPanel{Margin=Theme.WindowPad};page.Content=pane;
                DockTop(pane,Ui.Text("Recover files",Theme.SayLarge,Token.Ink));
                DockTop(pane,Ui.Note("Pick earlier files to copy into a new folder. The originals stay unchanged. The new copy is unencrypted."));
                var include=Ui.Toggle("Also include current supported files from the original folder");
                DockTop(pane,include);
                DockTop(pane,Ui.Note(saved.Root));
                var bar=new WrapPanel{Margin=Theme.Above};DockPanel.SetDock(bar,Dock.Bottom);pane.Children.Add(bar);
                var find=Ui.TextField("Filter saved files",160);DockTop(pane,Ui.Field("Find a file",find));
                var selection=Ui.FactLine("");DockTop(pane,selection);
                var items=new StackPanel();var picks=new Dictionary<string,CheckBox>();
                foreach(var row in saved.Files.OrderBy(x=>x.Key)){
                    var box=Ui.Toggle(row.Key);box.Margin=Theme.NoteGap;
                    var name=Ui.Text(row.Key,Theme.Body,Token.Ink);name.TextWrapping=TextWrapping.Wrap;
                    box.Content=name;box.ToolTip=row.Key;
                    picks.Add(row.Key,box);items.Children.Add(box);
                }
                var scroll=ScrollArea(items);pane.Children.Add(scroll);
                var all=Ui.Secondary("Select shown","Select all matching files",null);
                var clear=Ui.Plain("Clear all","Clear all selections including hidden files",null);
                var recover=Ui.Primary("Recover copy","Choose where to save the copy",null);
                foreach(var b in new[]{all,clear,recover}){b.Margin=Theme.After;bar.Children.Add(b);}
                Func<CheckBox,bool> shown=b=>b.Visibility==Visibility.Visible;
                Action update=delegate{
                    var selected=picks.Where(p=>p.Value.IsChecked==true).ToArray();
                    int hidden=selected.Count(x=>!shown(x.Value));
                    long size=selected.Sum(x=>(long)saved.Files[x.Key].Length);
                    int matches=picks.Values.Count(shown);
                    selection.Text=Ui.Facts(matches+(matches==1?" match":" matches"),selected.Length+" selected",
                        hidden>0?hidden+" hidden by search":"",size.ToString("N0")+(size==1?" byte from history":" bytes from history"));
                    clear.IsEnabled=recover.IsEnabled=selected.Length>0;
                    all.IsEnabled=picks.Values.Any(b=>shown(b) && b.IsChecked!=true);
                };
                foreach(var b in picks.Values)b.Click+=delegate{update();};
                find.TextChanged+=delegate{
                    foreach(var pair in picks)pair.Value.Visibility=Desktop.Show(pair.Key.IndexOf(find.Text.Trim(),StringComparison.OrdinalIgnoreCase)>=0);
                    scroll.ScrollToTop();update();
                };
                all.Click+=delegate{foreach(var b in picks.Values.Where(shown))b.IsChecked=true;update();};
                clear.Click+=delegate{foreach(var b in picks.Values)b.IsChecked=false;update();};
                string target=null;
                recover.Click+=delegate{
                    target=Choose("Choose where to save a new unencrypted copy.");
                    if(target!=null)page.DialogResult=true;
                };
                update();page.Loaded+=delegate{find.Focus();};
                if(page.ShowDialog()!=true)return;
                var names=picks.Where(p=>p.Value.IsChecked==true).Select(p=>p.Key).ToArray();
                bool combined=include.IsChecked==true;
                Run(stop=>{
                    var disk=combined?ProjectVault.Remaining(saved.Root,stop,names):new ProjectVault.Version();
                    var copy=SelectedRecovery.Prepare(saved,disk,names);
                    var output=SelectedRecovery.Write(copy,target,stop);
                    return ()=>Report(output+"\r\n\r\nEarlier versions\r\n"+String.Join("\r\n",names),
                        "Verified "+copy.Files.Count+(copy.Files.Count==1?" file.":" files.")+" Originals unchanged.");
                });
            }
        }
    }
}
