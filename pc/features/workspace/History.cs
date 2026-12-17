using System;
using System.Linq;
using System.Windows;
using System.Windows.Controls;

partial class Desktop {
    sealed partial class Workspace {
        partial void InitHistory(){ActionButton("History",ShowHistory);}

        Window Sheet(string name){
            var view=new Window{Owner=this,Title=name,Width=ActualWidth,Height=ActualHeight,
                WindowStartupLocation=WindowStartupLocation.CenterOwner,ShowInTaskbar=false,
                MinWidth=Theme.PracticeWidth,MinHeight=Theme.DialogWidth,UseLayoutRounding=true};
            StyleWindow(view);
            return view;
        }
        static TextBox ReadBox(string label,string value){
            var b=Ui.TextArea(label,32000);
            b.Height=Double.NaN;b.IsReadOnly=true;b.Text=value;
            return b;
        }
        // Both columns show the complete text, including an empty replacement.
        bool Compare(string heading,string oldTitle,string before,string newTitle,string after,string commit,Window parent=null){
            var view=Sheet(heading);
            if(parent!=null)view.Owner=parent;
            var pane=new DockPanel{Margin=Theme.WindowPad};view.Content=pane;
            DockTop(pane,Ui.Text(heading,Theme.SayLarge,Token.Ink));
            var bottom=new WrapPanel{Margin=Theme.Above};
            DockPanel.SetDock(bottom,Dock.Bottom);pane.Children.Add(bottom);
            bottom.Children.Add(Ui.Primary(commit,commit,delegate{view.DialogResult=true;}));
            var cancel=Ui.Plain("Cancel","Cancel",delegate{view.DialogResult=false;});cancel.IsCancel=true;
            bottom.Children.Add(cancel);
            var split=new System.Windows.Controls.Primitives.UniformGrid{Columns=2};pane.Children.Add(split);
            foreach(bool right in new[]{false,true}){
                var col=new DockPanel{Margin=right?Theme.Before:Theme.After};
                string text=right?after:before;
                string caption=right?"After":"Before";
                DockTop(col,Ui.FactLine(caption,text.Length+" characters"));
                DockTop(col,Ui.FactLine(right?newTitle:oldTitle));
                col.Children.Add(ReadBox(caption,text));split.Children.Add(col);
            }
            return view.ShowDialog()==true;
        }
        partial void PreviewChange(ref bool allow){
            if(active==null)return;
            allow=Compare("Review changes",active.Title,active.Body,title.Text.Trim(),editor.Text,"Save version");
        }
        void ShowHistory(){
            if(active==null || active.History.Count==0){Tell("Save an edit to create a previous version.");return;}
            if(Dirty()){Tell("Save or discard your edits before restoring a version.");return;}
            var original=active;
            var view=Sheet("Note history");
            var pane=new DockPanel{Margin=Theme.WindowPad};view.Content=pane;
            DockTop(pane,Ui.Text("Note history",Theme.SayLarge,Token.Ink));
            DockTop(pane,Ui.FactLine("Current version "+original.Number,"Up to 20 earlier versions on this PC"));
            var list=Ui.Choice("Previous version",original.History.Select(r=>Ui.Facts("Version "+r.Number,
                DateTime.Parse(r.Updated).ToLocalTime().ToString("g"),r.Source)));
            DockTop(pane,list);
            var preview=ReadBox("Saved text","");
            var heading=Ui.FactLine();DockTop(pane,heading);
            list.SelectionChanged+=delegate{
                if(list.SelectedIndex<0)return;
                var r=original.History[list.SelectedIndex];
                heading.Text=r.Title;preview.Text=r.Body;
            };
            list.SelectedIndex=0;
            var restore=Ui.Secondary("Preview restore","Preview restore",delegate{view.DialogResult=true;});
            restore.Margin=Theme.Above;DockPanel.SetDock(restore,Dock.Bottom);pane.Children.Add(restore);
            pane.Children.Add(preview);
            if(view.ShowDialog()!=true)return;
            var old=original.History[list.SelectedIndex];
            if(!Compare("Restore version "+old.Number,original.Title,original.Body,old.Title,old.Body,"Restore as new version"))return;
            if(active!=original || Dirty()){Tell("The draft changed. Open history again.");return;}
            try{
                var restored=book.Save(original,old.Title,old.Body,"Restored version "+old.Number);
                OpenNote(restored);search.Clear();RefreshNotes();Tell("Restored as version "+restored.Number+".");
            }catch(Exception){Tell("Could not restore. The saved version is unchanged.");}
        }
    }
}
