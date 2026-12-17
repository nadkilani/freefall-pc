using System;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Threading.Tasks;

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
        bool Compare(string heading,string oldTitle,string before,string newTitle,string after,string commit,Window parent=null,Recovery picks=null){
            var view=Sheet(heading);
            if(parent!=null)view.Owner=parent;
            var pane=new DockPanel{Margin=Theme.WindowPad};view.Content=pane;
            DockTop(pane,Ui.Text(heading,Theme.SayLarge,Token.Ink));
            string left=picks==null?"Before":"Current",rightLabel=picks==null?"After":"Earlier";
            var oldBox=ReadBox(left,before);var newBox=ReadBox(rightLabel,after);
            var accept=Ui.Primary(commit,commit,delegate{view.DialogResult=true;});
            if(picks!=null){
                accept.IsEnabled=false;
                DockTop(pane,Ui.FactLine("Choose earlier lines to put in a draft. Unselected changes keep the current text. Nothing is saved."));
            }
            AddChangeNavigation(view,pane,oldBox,newBox,oldTitle!=newTitle,picks,accept);
            var bottom=new WrapPanel{Margin=Theme.Above};
            DockPanel.SetDock(bottom,Dock.Bottom);pane.Children.Add(bottom);
            bottom.Children.Add(accept);
            var cancel=Ui.Plain("Cancel","Cancel",delegate{view.DialogResult=false;});cancel.IsCancel=true;
            bottom.Children.Add(cancel);
            var split=new System.Windows.Controls.Primitives.UniformGrid{Columns=2};pane.Children.Add(split);
            foreach(bool right in new[]{false,true}){
                var col=new DockPanel{Margin=right?Theme.Before:Theme.After};
                string text=right?after:before;
                string caption=right?rightLabel:left;
                DockTop(col,Ui.FactLine(caption,text.Length+" characters"));
                DockTop(col,Ui.FactLine(right?newTitle:oldTitle));
                col.Children.Add(right?newBox:oldBox);split.Children.Add(col);
            }
            return view.ShowDialog()==true;
        }
        static void SelectChange(TextBox box,int offset,int length){
            box.IsInactiveSelectionHighlightEnabled=true;
            box.Select(offset,length);
            int line=box.GetLineIndexFromCharacterIndex(offset);
            if(line>=0)box.ScrollToLine(Math.Max(0,line-1));
        }
        public static void AddChangeNavigation(Window view,DockPanel pane,TextBox before,TextBox after,bool titleChanged,
                                               Recovery picks=null,Button accept=null){
            var changes=picks==null?ChangeBlock.Between(before.Text,after.Text):picks.Changes;
            if(changes.Count==0){
                DockTop(pane,Ui.FactLine(titleChanged?"Only the title changed":"No visible text changes"));
                return;
            }
            int index=0;
            var row=new WrapPanel();DockTop(pane,row);
            var previous=Ui.Plain("Previous change","Previous change (Shift + F7)",null);
            var next=Ui.Plain("Next change","Next change (F7)",null);
            var info=Ui.FactLine();info.VerticalAlignment=VerticalAlignment.Center;
            row.Children.Add(previous);row.Children.Add(next);row.Children.Add(info);
            Action updatePicks=null;
            if(picks!=null){
                var include=Ui.Toggle("Use earlier lines");
                var count=Ui.FactLine();
                var options=new WrapPanel();
                include.Margin=Theme.After;options.Children.Add(include);options.Children.Add(count);
                DockTop(pane,options);
                updatePicks=delegate{
                    include.IsChecked=picks.Includes(changes[index]);
                    include.Content=changes[index].Added==0?"Remove current lines":"Use earlier lines";
                    count.Text=Ui.Facts(picks.Count+" selected",picks.Length>32000?"Draft exceeds 32,000 characters":null);
                    accept.IsEnabled=picks.Ready;
                };
                include.Click+=delegate{picks.Toggle(changes[index]);updatePicks();};
            }
            Action<int> show=i=>{
                if(i<0 || i>=changes.Count)return;
                index=i;
                var change=changes[i];
                if(updatePicks!=null)updatePicks();
                previous.IsEnabled=i>0;next.IsEnabled=i+1<changes.Count;
                info.Text=Ui.Facts("Change "+(i+1)+" of "+changes.Count,
                    change.Removed==0?"Added lines":change.Added==0?"Removed lines":"Replaced lines",
                    titleChanged?"Title changed":null);
                SelectChange(before,change.Before,change.Removed);
                SelectChange(after,change.After,change.Added);
            };
            previous.Click+=delegate{show(index-1);};
            next.Click+=delegate{show(index+1);};
            view.Loaded+=delegate{show(0);};
            view.PreviewKeyDown+=(s,e)=>{
                if(e.Key!=Key.F7 || (Keyboard.Modifiers!=ModifierKeys.None && Keyboard.Modifiers!=ModifierKeys.Shift))return;
                e.Handled=true;show(index+(Keyboard.Modifiers==ModifierKeys.Shift?-1:1));
            };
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
            string recovered=null;
            var buttons=new WrapPanel{Margin=Theme.Above};
            buttons.Children.Add(restore);
            buttons.Children.Add(Ui.Secondary("Recover changes","Recover selected changes into the draft",delegate{
                var revision=original.History[list.SelectedIndex];
                recovered=RecoverDraft(view,original.Title,original.Body,revision.Body);
                if(recovered!=null)view.DialogResult=true;
            }));
            DockPanel.SetDock(buttons,Dock.Bottom);pane.Children.Add(buttons);
            pane.Children.Add(preview);
            if(view.ShowDialog()!=true)return;
            var old=original.History[list.SelectedIndex];
            if(recovered!=null){
                if(active!=original || Dirty()){Tell("The draft changed. Open history again.");return;}
                editor.SelectAll();editor.SelectedText=recovered;
                editSource="Recovered from version "+old.Number;
                Tell("Selected changes are in your draft. Save to create a new version.");return;
            }
            if(!Compare("Restore version "+old.Number,original.Title,original.Body,old.Title,old.Body,"Restore as new version"))return;
            if(active!=original || Dirty()){Tell("The draft changed. Open history again.");return;}
            try{
                var restored=book.Save(original,old.Title,old.Body,"Restored version "+old.Number);
                OpenNote(restored);search.Clear();RefreshNotes();Tell("Restored as version "+restored.Number+".");
            }catch(Exception){Tell("Could not restore. The saved version is unchanged.");}
        }
    }
    Task Check_ChangeNavigation(){
        var before=new TextBox{Text="Keep\r\nOld\r\nKeep\r\nLost\r\nEnd",IsReadOnly=true};
        var after=new TextBox{Text="Keep\r\nNew\r\nKeep\r\nEnd",IsReadOnly=true};
        var pane=new DockPanel();
        var view=new Window{Content=pane,ShowActivated=false,ShowInTaskbar=false};
        try{
            Workspace.AddChangeNavigation(view,pane,before,after,false);
            pane.Children.Add(before);pane.Children.Add(after);view.Show();view.UpdateLayout();
            var row=(WrapPanel)pane.Children[0];
            var prev=(Button)row.Children[0];var next=(Button)row.Children[1];
            prev.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
            next.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
            if(before.SelectedText!="Lost\r\n" || after.SelectionLength!=0 || next.IsEnabled)
                throw new Exception("Missing removal in review");
            prev.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
            if(before.SelectedText!="Old\r\n" || after.SelectedText!="New\r\n" || prev.IsEnabled)
                throw new Exception("Missing replacement in review");
            var large=String.Concat(Enumerable.Repeat("x\n",3000));
            if(ChangeBlock.Between(large,large.Replace("x","y")).Single().Removed!=large.Length ||
                ChangeBlock.Between("","new").Single().Added!=3 || ChangeBlock.Between("same","same").Any())
                throw new Exception("Incomplete review range");
        }finally{view.Close();}
        return Task.FromResult(true);
    }
}
