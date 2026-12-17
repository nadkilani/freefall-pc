using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;

partial class Desktop {
    sealed partial class Workspace {
        // Save one edited output independently of the shared brief and other jobs.
        void SaveTeamResult(Window parent,IEnumerable<Lane> lanes,TextBlock feedback){
            var choices=lanes.Where(l=>!String.IsNullOrWhiteSpace(l.Output.Text))
                .Select(l=>new{l.Role,Body=l.Output.Text}).ToArray();
            if(choices.Length==0)return;
            var view=Sheet("Save a result");view.Owner=parent;
            var pane=new DockPanel{Margin=Theme.WindowPad};view.Content=pane;
            DockTop(pane,Ui.Text("Save a result",Theme.SayLarge,Token.Ink));
            DockTop(pane,Ui.FactLine("Save only the text below as a new encrypted note on this PC. Your open draft stays unchanged."));
            var role=Ui.Choice("Result to save",choices.Select(c=>c.Role));
            DockTop(pane,role);
            var name=Ui.TextField("Note title",0);
            DockTop(pane,Ui.Field("Note title",name));
            var preview=ReadBox("Text to save","");
            var info=Ui.FactLine();
            var row=new WrapPanel{Margin=Theme.Above};
            DockPanel.SetDock(row,Dock.Bottom);pane.Children.Add(row);
            DockPanel.SetDock(info,Dock.Bottom);pane.Children.Add(info);
            pane.Children.Add(preview);
            var save=Ui.Primary("Save note","Save as a new note",delegate{
                var selected=choices[role.SelectedIndex];
                try{
                    book.Save(null,name.Text,selected.Body,Ui.Facts("Team",selected.Role));
                }catch(Exception){
                    info.Text="Could not save the note. Your team results are still here.";
                    return;
                }
                // Saving publishes a new notebook snapshot. Keep the original
                // editor and undo stack while rebinding its saved revision.
                if(active!=null){
                    string id=active.Id;
                    active=book.Find("").Single(n=>n.Id==id);
                }
                RefreshNotes();
                feedback.Text=Ui.Facts("Saved as a new note",name.Text.Trim());
                view.DialogResult=true;
            });
            var cancel=Ui.Plain("Cancel","Cancel",delegate{view.DialogResult=false;});
            cancel.IsCancel=true;row.Children.Add(save);row.Children.Add(cancel);
            Action validate=delegate{
                int length=name.Text.Trim().Length;
                string issue=length==0?"Give the note a title.":length>100?"Shorten the title to 100 characters or fewer.":
                    preview.Text.Length>32000?"Shorten this result to 32,000 characters or fewer.":"";
                info.Text=issue;save.IsEnabled=role.SelectedIndex>=0 && issue=="";
            };
            role.SelectionChanged+=delegate{
                preview.Text=role.SelectedIndex<0?"":choices[role.SelectedIndex].Body;
                preview.ScrollToHome();validate();
            };
            name.TextChanged+=delegate{validate();};
            role.SelectedIndex=0;
            view.Loaded+=delegate{name.Focus();};
            view.ShowDialog();
        }

        public void CheckTeamNote(){
            var lanes=new[]{
                new Lane{Role="Outline",Output=new TextBox{Text="Separate outline"}},
                new Lane{Role="Actions",Output=new TextBox{Text="  "}},
                new Lane{Role="Risks",Output=new TextBox{Text="Check the venue"}}
            };
            OpenNote(book.Save(null,"Original","Saved draft"));
            editor.AppendText(" with unsaved changes");
            try{
                foreach(bool commit in new[]{false,true}){
                    bool inspected=false;
                    Dispatcher.BeginInvoke(new Action(delegate{
                        var sheet=OwnedWindows.Cast<Window>().Single();
                        try{
                            var pane=(DockPanel)sheet.Content;
                            var role=pane.Children.OfType<ComboBox>().Single();
                            var name=FindAll<TextBox>(pane).Single(b=>!b.IsReadOnly);
                            var save=(Button)pane.Children.OfType<WrapPanel>().Single().Children[0];
                            if(role.Items.Count!=2 || save.IsEnabled || pane.Children.OfType<TextBox>().Single().Text!="Separate outline")return;
                            role.SelectedIndex=1;name.Text="Venue review";
                            if(!save.IsEnabled || pane.Children.OfType<TextBox>().Single().Text!="Check the venue")return;
                            inspected=true;
                            if(commit)save.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
                        }finally{if(sheet.IsVisible)sheet.Close();}
                    }),System.Windows.Threading.DispatcherPriority.ApplicationIdle);
                    SaveTeamResult(this,lanes,new TextBlock());
                    if(!inspected || book.Find("").Count()!=(commit?2:1) || !Dirty() ||
                        editor.Text!="Saved draft with unsaved changes" || active!=book.Find("Original").Single() ||
                        lanes[0].Output.Text!="Separate outline")throw new Exception("Saving one result disturbed another draft");
                }
                book.Save(active,title.Text,editor.Text);
            }finally{active=null;title.Clear();editor.Clear();}
        }
    }
    Task Check_TeamNote(){
        string folder=Path.Combine(Path.GetTempPath(),"team-note-"+Guid.NewGuid().ToString("N"));
        try{
            using(var book=new Notebook(folder)){
                var room=new Workspace(this,book,null,true){ShowActivated=false};
                try{room.Show();room.UpdateLayout();room.CheckTeamNote();}
                finally{room.Close();}
            }
            using(var reopened=new Notebook(folder)){
                if(reopened.Find("Venue review").Single().Body!="Check the venue" ||
                    reopened.Find("Original").Single().Number!=2 || reopened.Find("Separate outline").Any())
                    throw new Exception("Team result did not reopen independently");
            }
        }finally{
            foreach(var file in new[]{"workspace.dat","workspace.dat.lock"})File.Delete(Path.Combine(folder,file));
            if(Directory.Exists(folder))Directory.Delete(folder);
        }
        return Task.FromResult(true);
    }
}
