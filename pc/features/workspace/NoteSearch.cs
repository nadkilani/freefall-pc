using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;

partial class Desktop {
    sealed partial class Workspace {
        struct NoteHit {
            public TextBox Field;
            public int Start,Length;
        }
        readonly List<NoteHit> noteHits=new List<NoteHit>();
        int noteCursor=-1;

        void InitNoteSearch(DockPanel sidebar){
            search.ToolTip="Ctrl + F to search. Enter to open the first result.";
            var nav=new WrapPanel{Visibility=Visibility.Collapsed};
            nav.Children.Add(Ui.Plain("Previous","Previous match in this draft (Shift + F3)",delegate{FindInDraft(true);}));
            nav.Children.Add(Ui.Plain("Next","Next match in this draft (F3)",delegate{FindInDraft(false);}));
            nav.Children.Add(Ui.Plain("Past versions","Search earlier versions of all saved notes",SearchPast));
            DockTop(sidebar,nav);
            foreach(var field in new[]{search,title,editor})field.TextChanged+=delegate{
                noteHits.Clear();noteCursor=-1;
                nav.Visibility=Desktop.Show(!String.IsNullOrWhiteSpace(search.Text));
            };
            PreviewKeyDown+=(s,e)=>{
                if(e.Key==Key.F && Keyboard.Modifiers==ModifierKeys.Control){
                    e.Handled=true;search.Focus();search.SelectAll();
                }else if(e.Key==Key.F3 && (Keyboard.Modifiers==ModifierKeys.None || Keyboard.Modifiers==ModifierKeys.Shift)){
                    e.Handled=true;FindInDraft(Keyboard.Modifiers==ModifierKeys.Shift);
                }else if(e.Key==Key.Enter && search.IsKeyboardFocusWithin && Keyboard.Modifiers==ModifierKeys.None){
                    e.Handled=true;
                    if(!e.IsRepeat && !String.IsNullOrWhiteSpace(search.Text)){
                        var first=book.Find(search.Text).FirstOrDefault();
                        if(first!=null)OpenSearchResult(first);
                        else Tell("No current note matches. Try past versions or use F3 to search the open draft.");
                    }
                }
            };
        }
        void SearchPast(){
            const int limit=50;
            var hits=book.FindPast(search.Text).Take(limit+1).ToArray();
            if(hits.Length==0){Tell("No earlier versions match these words.");return;}
            var view=Sheet("Past versions");
            var pane=new DockPanel{Margin=Theme.WindowPad};view.Content=pane;
            DockTop(pane,Ui.Text("Past versions",Theme.SayLarge,Token.Ink));
            DockTop(pane,Ui.Note(hits.Length>limit?"Showing the newest 50 matches. Add more search words to narrow the list.":
                "Open a separate draft to keep earlier text. The saved versions stay unchanged."));
            var list=Ui.Choice("Matching versions",hits.Take(limit).Select(m=>Ui.Facts(m.Earlier.Title,
                "Version "+m.Earlier.Number,DateTime.Parse(m.Earlier.Updated).ToLocalTime().ToString("g"))));
            DockTop(pane,list);
            var detail=Ui.FactLine();DockTop(pane,detail);
            var buttons=new WrapPanel{Margin=Theme.Above};
            var copy=Ui.Primary("Open as copy","Open this version in a new draft",delegate{view.DialogResult=true;});
            var cancel=Ui.Plain("Cancel","Cancel",null);cancel.IsCancel=true;
            buttons.Children.Add(copy);buttons.Children.Add(cancel);
            DockPanel.SetDock(buttons,Dock.Bottom);pane.Children.Add(buttons);
            var split=new System.Windows.Controls.Primitives.UniformGrid{Columns=2};pane.Children.Add(split);
            var current=ReadBox("Current saved text","");
            var earlier=ReadBox("Earlier text","");
            earlier.IsInactiveSelectionHighlightEnabled=true;
            var terms=search.Text.Split((char[])null,StringSplitOptions.RemoveEmptyEntries);
            foreach(var box in new[]{current,earlier}){
                var col=new DockPanel{Margin=box==current?Theme.After:Theme.Before};
                DockTop(col,Ui.FactLine(box==current?"Current saved text":"Earlier text"));
                col.Children.Add(box);split.Children.Add(col);
            }
            Action preview=delegate{
                copy.IsEnabled=list.SelectedIndex>=0;
                if(!copy.IsEnabled)return;
                var hit=hits[list.SelectedIndex];
                detail.Text=Ui.Facts("Current title",hit.Current.Title,hit.Earlier.Source);
                current.Text=hit.Current.Body;earlier.Text=hit.Earlier.Body;
                current.ScrollToHome();earlier.ScrollToHome();
                var first=terms.Select(term=>new{Start=earlier.Text.IndexOf(term,StringComparison.OrdinalIgnoreCase),Length=term.Length})
                    .Where(m=>m.Start>=0).OrderBy(m=>m.Start).ThenByDescending(m=>m.Length).FirstOrDefault();
                if(first!=null){
                    earlier.Select(first.Start,first.Length);
                    int line=earlier.GetLineIndexFromCharacterIndex(first.Start);
                    if(line>=0)earlier.ScrollToLine(Math.Max(0,line-1));
                }
            };
            list.SelectionChanged+=delegate{preview();};
            view.Loaded+=delegate{list.SelectedIndex=0;list.Focus();};
            if(view.ShowDialog()!=true || list.SelectedIndex<0)return;
            var old=hits[list.SelectedIndex].Earlier;
            Draft(old.Title.Length<=92?"Copy of "+old.Title:old.Title,old.Body);
        }
        void OpenSearchResult(Notebook.Note note){
            if(String.IsNullOrWhiteSpace(search.Text)){OpenNote(note);return;}
            // Searching the active note must not reload over unsaved edits.
            if(active!=note)OpenNote(note);
            if(active==null || active.Id!=note.Id)return;
            noteCursor=-1;
            FindInDraft(false);
        }
        void FindInDraft(bool backwards){
            if(String.IsNullOrWhiteSpace(search.Text)){search.Focus();return;}
            if(noteHits.Count==0){
                var terms=search.Text.Split((char[])null,StringSplitOptions.RemoveEmptyEntries)
                    .Distinct(StringComparer.OrdinalIgnoreCase).ToArray();
                foreach(var field in new[]{title,editor}){
                    string text=field.Text;
                    // Keep the longest term at each offset, in document order.
                    var lengths=new int[text.Length];
                    foreach(string term in terms){
                        int pos=0;
                        while((pos=text.IndexOf(term,pos,StringComparison.OrdinalIgnoreCase))>=0){
                            lengths[pos]=Math.Max(lengths[pos],term.Length);
                            pos++;
                        }
                    }
                    for(int i=0;i<lengths.Length;i++)
                        if(lengths[i]>0)noteHits.Add(new NoteHit{Field=field,Start=i,Length=lengths[i]});
                }
            }
            if(noteHits.Count==0){Tell("No matching words in the open draft.");return;}
            noteCursor=noteCursor<0?(backwards?noteHits.Count-1:0):
                (noteCursor+(backwards?-1:1)+noteHits.Count)%noteHits.Count;
            var hit=noteHits[noteCursor];
            hit.Field.Focus();hit.Field.Select(hit.Start,hit.Length);
            int line=hit.Field.GetLineIndexFromCharacterIndex(hit.Start);
            if(line>=0)hit.Field.ScrollToLine(Math.Max(0,line-1));
            Tell(Ui.Facts("Match "+(noteCursor+1)+" of "+noteHits.Count,hit.Field==title?"Title":"Note text"));
        }
        public void CheckNoteSearch(){
            var note=book.Save(null,"Budget report","Start\r\nMaya reviews the budget");
            search.Text="budget";
            UpdateLayout();
            noteBrowser.ScrollToBottom();
            UpdateLayout();
            search.Text="bud budget MAYA maya";
            UpdateLayout();
            var first=(Button)results.Children[0];
            var top=first.TranslatePoint(new Point(0,0),noteBrowser).Y;
            if(first.ActualHeight<=0 || top<0 || top+first.ActualHeight>noteBrowser.ViewportHeight+1)
                throw new Exception("First saved match is clipped at minimum height");
            OpenSearchResult(book.Find(search.Text).Single());
            if(title.SelectedText!="Budget" || noteHits.Count!=3)throw new Exception("Title or duplicate match");
            FindInDraft(false);
            if(editor.SelectedText!="Maya")throw new Exception("Missing body match");
            FindInDraft(true);FindInDraft(true);
            if(editor.SelectedText!="budget")throw new Exception("Previous did not wrap");
            try{
                editor.Text="Changed draft\r\nMAYA";
                OpenSearchResult(note);
                if(!Dirty() || noteHits.Count!=2)throw new Exception("Search replaced an edit or kept stale matches");
                FindInDraft(false);
                if(editor.SelectedText!="MAYA")throw new Exception("Wrong edited match");
                editor.Text="banana";search.Text="ana";
                FindInDraft(false);
                if(editor.SelectionStart!=1 || noteHits.Count!=2)throw new Exception("Overlapping match missing");
                FindInDraft(false);
                if(editor.SelectionStart!=3)throw new Exception("Second overlapping match skipped");
                FindInDraft(true);
                if(editor.SelectionStart!=1 || !Dirty())throw new Exception("Previous match changed the draft");
            }finally{editor.Text=note.Body;}
            var latest=book.Save(note,"Revised plan","Budget approved");
            OpenNote(latest);
            search.Text="REPORT maya";
            if(book.Find(search.Text).Any() || book.FindPast(search.Text).Single().Earlier.Body!=note.Body ||
                book.FindPast("revised maya").Any() || book.FindPast(" ").Any())
                throw new Exception("Earlier versions must match all terms independently");
            Dispatcher.BeginInvoke(new Action(delegate{
                var sheet=OwnedWindows.Cast<Window>().Single();
                try{
                    var items=((DockPanel)sheet.Content).Children.Cast<UIElement>();
                    var buttons=items.OfType<WrapPanel>().Single();
                    ((Button)buttons.Children[0]).RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
                }finally{if(sheet.IsVisible)sheet.Close();}
            }),System.Windows.Threading.DispatcherPriority.ApplicationIdle);
            try{
                SearchPast();
                if(active!=null || editor.Text!=note.Body || !Dirty() || book.Find("").Single().Body!=latest.Body)
                    throw new Exception("Opening a past match must create a separate unsaved draft");
                book.Remove(latest);
                if(book.FindPast(search.Text).Any())throw new Exception("Deleted versions still searchable");
            }finally{active=null;title.Clear();editor.Clear();}
        }
    }

    Task Check_NoteSearch(){
        string folder=Path.Combine(Path.GetTempPath(),"note-search-"+Guid.NewGuid().ToString("N"));
        try{
            using(var book=new Notebook(folder)){
                var room=new Workspace(this,book,null,true){ShowActivated=false};
                try{room.Height=room.MinHeight;room.Show();room.UpdateLayout();room.CheckNoteSearch();}
                finally{room.Close();}
            }
        }finally{
            foreach(var file in new[]{"workspace.dat","workspace.dat.lock"})File.Delete(Path.Combine(folder,file));
            if(Directory.Exists(folder))Directory.Delete(folder);
        }
        return Task.FromResult(true);
    }
}
