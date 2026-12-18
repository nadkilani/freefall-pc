using System;
using System.IO;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using Forms=System.Windows.Forms;

partial class Desktop {
    Task Check_ProjectVault(){
        string home=Path.Combine(Path.GetTempPath(),"jm-history-"+Guid.NewGuid().ToString("N"));
        var src=Directory.CreateDirectory(Path.Combine(home,"Source")).FullName;
        string f=Path.Combine(src,"meeting.md"),key="private-"+Guid.NewGuid().ToString("N");
        try{
            var vault=new ProjectVault(home);
            File.WriteAllText(f,key);
            var path=vault.Save(ProjectVault.ReadFolder(src,CancellationToken.None));
            if(File.ReadAllText(path).Contains(key))throw new Exception("Plaintext history");
            File.WriteAllText(f,"newer");
            var version=vault.Load(path);
            if(ProjectVault.Compare(version,ProjectVault.ReadFolder(src,CancellationToken.None)).Count()!=1)
                throw new Exception("Undetected change");
            string copy=ProjectVault.Restore(version,home,CancellationToken.None);
            if(File.ReadAllText(f)!="newer" || File.ReadAllText(Path.Combine(copy,"meeting.md"))!=key)
                throw new Exception("Recovery overwrote work");
            File.Move(f,f+".tmp");File.Move(f+".tmp",Path.Combine(src,"Meeting.md"));
            using(var large=File.Create(Path.Combine(src,"large.csv")))large.SetLength(34000000);
            if(ProjectVault.CompareFolder(version,CancellationToken.None).Count()!=3)
                throw new Exception("Missing rename, change or addition");
            File.WriteAllText(path,"broken");
            bool refused=false;
            try{vault.Load(path);}catch(System.Security.Cryptography.CryptographicException){refused=true;}
            if(!refused)throw new Exception("Corrupt history");
        }finally{Directory.Delete(home,true);}
        return Task.FromResult(0);
    }
    sealed partial class Workspace {
        void ProjectHistory(){new ProjectDesk(this,book.Vault).Show();}
        sealed partial class ProjectDesk {
            readonly Workspace owner;
            readonly ProjectVault vault;
            readonly Window view;
            readonly DockPanel root=new DockPanel{Margin=Theme.WindowPad};
            readonly ComboBox versions=Ui.Choice("Saved version",null);
            readonly TextBlock info=Ui.Note("");
            readonly TextBox result=Ui.TextArea("Project report",200000);
            readonly WrapPanel tools=new WrapPanel();
            readonly StackPanel options=new StackPanel();
            Button cancel;
            ProjectVault.Version current;
            string[] paths;
            CancellationTokenSource work;
            public ProjectDesk(Workspace parent,ProjectVault store){
                owner=parent;vault=store;view=parent.Sheet("Project history");
                view.Content=root;
                DockTop(root,Ui.Text("Project history",Theme.SayLarge,Token.Ink));
                DockTop(root,Ui.Note("Save a local snapshot of a project folder. Compare changes or recover a separate copy. Only your Windows account can open the encrypted history."));
                var commands=new WrapPanel();
                DockTop(root,commands);
                versions.Width=245;versions.Margin=Theme.After;commands.Children.Add(versions);
                Add(commands,"New snapshot",Capture);
                Add(commands,"Compare with folder",Compare);
                Add(commands,"Recover copy",Restore);
                Add(commands,"Forget",Forget);
                Add(commands,"Search history",Timeline);
                DockTop(root,options);DockTop(root,tools);
                var footer=new DockPanel{Margin=Theme.Above};
                DockPanel.SetDock(footer,Dock.Bottom);root.Children.Add(footer);
                cancel=Ui.Secondary("Stop","Stop project work",delegate{if(work!=null)work.Cancel();});
                DockPanel.SetDock(cancel,Dock.Right);footer.Children.Add(cancel);cancel.Visibility=Visibility.Collapsed;
                footer.Children.Add(info);
                result.IsReadOnly=true;result.Height=Double.NaN;result.VerticalAlignment=VerticalAlignment.Stretch;
                result.VerticalScrollBarVisibility=ScrollBarVisibility.Auto;root.Children.Add(result);
                versions.SelectionChanged+=delegate{if(versions.SelectedIndex>=0)Load();};
                view.Closing+=(s,e)=>{if(work!=null){work.Cancel();e.Cancel=true;info.Text="Stopping. Close again when finished.";return;}current=null;};
                SetupTools();
                Refresh();
            }
            partial void SetupTools();
            public void Show(){view.ShowDialog();}
            static void Add(Panel target,string label,Action click){
                var b=Ui.Secondary(label,label,click);b.Margin=Theme.After;target.Children.Add(b);
            }
            void Refresh(){
                current=null;tools.IsEnabled=options.IsEnabled=false;
                result.Clear();versions.Items.Clear();
                paths=vault.List();
                foreach(var path in paths)versions.Items.Add(Path.GetFileNameWithoutExtension(path));
                if(paths.Length>0)versions.SelectedIndex=0;
                else info.Text="Take a snapshot to get started. No folders are monitored.";
            }
            void Report(string text,string status){
                result.Text=text;result.ScrollToHome();info.Text=status;
            }
            async void Run(Func<CancellationToken,Action> fn){
                if(work!=null)return;
                work=new CancellationTokenSource();
                var token=work.Token;
                tools.IsEnabled=options.IsEnabled=versions.IsEnabled=false;
                cancel.Visibility=Visibility.Visible;
                info.Text="Working on this PC";
                Action done=null;
                try{done=await Task.Run(()=>fn(token),token);}
                catch(OperationCanceledException){info.Text="Stopped. An interrupted export may leave a partial copy.";}
                catch(IOException e){info.Text=e.Message;}
                catch(Exception){info.Text="Couldn't complete this operation. Check the file format and access.";}
                finally{
                    work.Dispose();work=null;versions.IsEnabled=true;
                    tools.IsEnabled=options.IsEnabled=current!=null;
                    cancel.Visibility=Visibility.Collapsed;
                }
                if(done!=null && !token.IsCancellationRequested)done();
                else if(token.IsCancellationRequested)info.Text="Stopped. Check the destination for any files already saved.";
            }
            void Load(){
                var path=paths[versions.SelectedIndex];
                current=null;result.Clear();
                Run(stop=>{
                    var v=vault.Load(path);
                    return delegate{
                        current=v;tools.IsEnabled=options.IsEnabled=true;
                        Report(String.Join("\r\n",v.Files.Keys.OrderBy(f=>f)),v.Files.Count+" files   ·   "+v.Root);
                    };
                });
            }
            static string Choose(string message){
                using(var d=new Forms.FolderBrowserDialog{Description=message,ShowNewFolderButton=true})
                    return d.ShowDialog()==Forms.DialogResult.OK?d.SelectedPath:null;
            }
            void Capture(){
                if(work!=null)return;
                string path=Choose("Include subfolders and local TXT, MD, CSV, DOCX, PPTX and XLSX files. Limit 150 files, 32 MB. Hidden, offline and linked entries are skipped.");
                if(path==null)return;
                Run(stop=>{
                    var v=ProjectVault.ReadFolder(path,stop);
                    stop.ThrowIfCancellationRequested();
                    vault.Save(v);return Refresh;
                });
            }
            void Compare(){
                if(work!=null || current==null)return;
                var v=current;
                Run(stop=>{
                    var lines=ProjectVault.CompareFolder(v,stop).ToArray();
                    return ()=>Report(lines.Length==0?"No changes in supported files.":String.Join("\r\n",lines),lines.Length+" differences   ·   "+v.Root);
                });
            }
            void Restore(){
                if(work!=null || current==null)return;
                var path=Choose("Create a new, unencrypted folder with all "+current.Files.Count+" files. Original files stay unchanged.");
                if(path==null)return;
                var v=current;
                Run(stop=>{
                    var output=ProjectVault.Restore(v,path,stop);
                    return ()=>Report(output,"Recovered "+v.Files.Count+" files to a new folder.");
                });
            }
            void Forget(){
                if(work!=null || versions.SelectedIndex<0)return;
                string path=paths[versions.SelectedIndex];
                if(MessageBox.Show(view,"Delete this encrypted snapshot? The original folder and exported copies stay unchanged.",
                    "Forget "+versions.SelectedItem,MessageBoxButton.YesNo,MessageBoxImage.Question,MessageBoxResult.No)!=MessageBoxResult.Yes)return;
                try{File.Delete(path);Refresh();}catch(Exception){info.Text="Couldn't remove that version.";}
            }
        }
    }
}
