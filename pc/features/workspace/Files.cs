using System;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using Microsoft.Win32;

partial class Desktop {
    sealed partial class Workspace {
        void SaveDraftCopy(Window parent,TextBlock info){
            string text=editor.Text;
            if(String.IsNullOrWhiteSpace(text)){info.Text="Add text to the draft before saving a copy.";return;}
            var picker=new SaveFileDialog{Title="Choose a new file",Filter="Text|*.txt|Markdown|*.md",
                FileName="draft",AddExtension=true,CheckPathExists=true,DereferenceLinks=false,OverwritePrompt=false};
            if(picker.ShowDialog(parent)!=true)return;
            string path=picker.FileName;
            try{
                LocalText.ValidatePath(path,true);
                if(File.Exists(path) || Directory.Exists(path)){
                    info.Text="This name is already in use. Choose a new name for the copy.";return;
                }
            }catch(Exception){info.Text="Choose a local .txt or .md file in a regular folder.";return;}
            var view=Sheet("Review new file");view.Owner=parent;
            var pane=new DockPanel{Margin=Theme.WindowPad};view.Content=pane;
            DockTop(pane,Ui.Text("Review new file",Theme.SayLarge,Token.Ink));
            DockTop(pane,Ui.Note("This creates a plain text copy outside the encrypted workspace. Anyone with access to this folder can read it."));
            DockTop(pane,Ui.Note(path));
            var buttons=new WrapPanel{Margin=Theme.Above};
            buttons.Children.Add(Ui.Primary("Create file","Create the new file",delegate{view.DialogResult=true;}));
            var cancel=Ui.Plain("Cancel","Cancel",null);cancel.IsCancel=true;buttons.Children.Add(cancel);
            DockPanel.SetDock(buttons,Dock.Bottom);pane.Children.Add(buttons);
            pane.Children.Add(ReadBox("Text to write",text));
            if(view.ShowDialog()!=true)return;
            if(editor.Text!=text){info.Text="The draft changed. Review it again before writing.";return;}
            try{
                LocalText.SaveCopy(path,text);
                info.Text="Created and checked "+path+". The workspace draft is unchanged.";
            }catch(Exception){
                info.Text="Could not finish the copy. Check for a new or incomplete file before choosing another name.";
            }
        }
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
            var draft=Ui.Plain("Open original as draft","Read the earlier text without touching the file",null);
            Action reload=delegate{
                saved=book.FileHistory();
                list.Items.Clear();path.Text=preview.Text="";
                foreach(var e in saved)list.Items.Add(Ui.Facts(Path.GetFileName(e.Path),DateTime.Parse(e.When).ToLocalTime().ToString("g")));
                restore.IsEnabled=draft.IsEnabled=saved.Length>0;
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
            actionsRow.Children.Add(Ui.Secondary("Save as copy","Review and create a new file",delegate{SaveDraftCopy(view,info);}));
            var writeButton=Ui.Secondary("Update from draft","Update from draft",delegate{choose(true);});
            actionsRow.Children.Add(writeButton);
            restore.Click+=delegate{attempt(delegate{
                var item=saved[list.SelectedIndex];
                string identity;
                var actual=LocalText.Read(item.Path,out identity);
                if(identity!=item.Identity || !actual.SequenceEqual(item.After)){
                    info.Text="The file no longer matches this version. Open the original as a draft to recover the earlier text.";return;
                }
                review(item.Path,identity,actual,item.Before);
            });};
            draft.Click+=delegate{
                var item=saved[list.SelectedIndex];
                filename=Path.GetFileName(item.Path);imported=LocalText.Decode(item.Before);view.Close();
            };
            buttons.Children.Add(restore);buttons.Children.Add(draft);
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
