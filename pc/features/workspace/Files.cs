using System;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using Microsoft.Win32;

partial class Desktop {
    sealed partial class Workspace {
        void OpenFiles(){
            var view=Sheet("Files");
            var pane=new DockPanel{Margin=Theme.WindowPad};view.Content=pane;
            DockTop(pane,Ui.Text("Files",Theme.SayLarge,Token.Ink));
            DockTop(pane,Ui.FactLine("Choose a local UTF-8 .txt or .md file of up to 32,000 characters. Close other editors before writing."));
            var actionsRow=new WrapPanel();DockTop(pane,actionsRow);
            DockTop(pane,Ui.Text("File history",Theme.Say,Token.Ink));
            var list=Ui.Choice("File checkpoints",null);DockTop(pane,list);
            var path=Ui.FactLine();DockTop(pane,path);
            var preview=ReadBox("Text before the change","");
            var info=Ui.Note("Before writing, the app saves an encrypted checkpoint here. Up to 20 changes. Restore requires an exact match.");
            var buttons=new WrapPanel{Margin=Theme.Above};
            var bottom=new StackPanel();DockPanel.SetDock(bottom,Dock.Bottom);pane.Children.Add(bottom);
            bottom.Children.Add(buttons);bottom.Children.Add(info);pane.Children.Add(preview);
            var saved=book.FileHistory();
            var restore=Ui.Secondary("Preview restore","Preview restore",null);
            var recover=Ui.Secondary("Recover changes","Choose earlier lines for a new draft",null);
            var draft=Ui.Plain("Open original as draft","Read the earlier text without touching the file",null);
            Action reload=delegate{
                saved=book.FileHistory();
                list.Items.Clear();path.Text=preview.Text="";
                foreach(var e in saved)list.Items.Add(Ui.Facts(Path.GetFileName(e.Path),DateTime.Parse(e.When).ToLocalTime().ToString("g")));
                restore.IsEnabled=recover.IsEnabled=draft.IsEnabled=saved.Length>0;
                if(saved.Length>0)list.SelectedIndex=0;
                else path.Text="No file changes yet.";
            };
            list.SelectionChanged+=delegate{
                if(list.SelectedIndex<0)return;
                var item=saved[list.SelectedIndex];
                path.Text=item.Path;preview.Text=LocalText.Decode(item.Before);
            };
            reload();
            string imported=null,filename=null;
            Action<string,string,byte[],byte[]> review=(file,identity,before,after)=>{
                if(before.SequenceEqual(after)){info.Text="The file already has this text.";return;}
                if(String.IsNullOrWhiteSpace(LocalText.Decode(after)) &&
                   !Confirm(view,"This would clear the visible contents of "+file+". Continue to the preview?"))return;
                if(!Compare("Review file change",file,LocalText.Decode(before),file,LocalText.Decode(after),"Write file",view))return;
                book.WriteChecked(file,identity,before,after);
                reload();info.Text="File written and checked. The earlier text is in file history.";
            };
            Action<Action> attempt=action=>{
                try{action();}
                catch(InvalidOperationException){info.Text="The file changed or history is full. Check the file and the saved versions.";reload();}
                catch(Exception){info.Text="Could not complete the operation. Check file access, text format and disk space. Inspect the file and history before retrying.";reload();}
            };
            Action<bool> choose=write=>attempt(delegate{
                var dialog=new OpenFileDialog{Filter="Documents|*.txt;*.md",CheckFileExists=true,
                    Title=write?"Choose the file to update":"Choose the file to read",DereferenceLinks=false};
                if(dialog.ShowDialog(view)!=true)return;
                string identity;
                var bytes=LocalText.Read(dialog.FileName,out identity);
                if(write)review(dialog.FileName,identity,bytes,LocalText.Encode(editor.Text,bytes));
                else{filename=Path.GetFileName(dialog.FileName);imported=LocalText.Decode(bytes);view.Close();}
            });
            actionsRow.Children.Add(Ui.Secondary("Read into draft","Read into draft",delegate{choose(false);}));
            var writeButton=Ui.Secondary("Update from draft","Update from draft",delegate{choose(true);});
            actionsRow.Children.Add(writeButton);
            restore.Click+=delegate{attempt(delegate{
                var item=saved[list.SelectedIndex];
                string identity;
                var actual=LocalText.Read(item.Path,out identity);
                if(identity!=item.Identity || !actual.SequenceEqual(item.After)){
                    info.Text="The file changed. Recover selected changes or open the original as a draft.";return;
                }
                review(item.Path,identity,actual,item.Before);
            });};
            draft.Click+=delegate{
                var item=saved[list.SelectedIndex];
                filename=Path.GetFileName(item.Path);imported=LocalText.Decode(item.Before);view.Close();
            };
            recover.Click+=delegate{attempt(delegate{
                var item=saved[list.SelectedIndex];
                string identity;
                var actual=LocalText.Read(item.Path,out identity);
                if(identity!=item.Identity){info.Text="The file was replaced. Open the original as a draft instead.";return;}
                var result=RecoverDraft(view,item.Path,LocalText.Decode(actual),LocalText.Decode(item.Before));
                if(result==null)return;
                var latest=LocalText.Read(item.Path,out identity);
                if(identity!=item.Identity || !latest.SequenceEqual(actual)){
                    info.Text="The file changed during review. Choose the changes again.";return;
                }
                imported=result;filename=Path.GetFileName(item.Path);view.Close();
            });};
            buttons.Children.Add(restore);buttons.Children.Add(recover);buttons.Children.Add(draft);
            buttons.Children.Add(Ui.Plain("Clear file history","Delete file checkpoints",delegate{
                if(Confirm(view,"Delete all file checkpoints? Files on disk will stay as they are.")){
                    attempt(delegate{book.ClearFiles();reload();info.Text="File history cleared.";});
                }
            }));
            view.ShowDialog();
            if(imported!=null)Draft(filename.Substring(0,Math.Min(filename.Length,100)),imported);
        }
    }
}
