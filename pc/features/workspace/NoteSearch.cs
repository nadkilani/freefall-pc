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
            search.ToolTip="Ctrl + F to search, Enter to open the first result";
            var nav=new WrapPanel{Visibility=Visibility.Collapsed};
            nav.Children.Add(Ui.Plain("Previous","Previous match in this draft (Shift + F3)",delegate{FindInDraft(true);}));
            nav.Children.Add(Ui.Plain("Next","Next match in this draft (F3)",delegate{FindInDraft(false);}));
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
                        else Tell("No saved note matches. Use F3 to search the open draft.");
                    }
                }
            };
        }
        void OpenSearchResult(Notebook.Note note){
            if(String.IsNullOrWhiteSpace(search.Text)){OpenNote(note);return;}
            // Searching the active note must not reload over unsaved edits.
            if(active!=note)OpenNote(note);
            if(active!=note)return;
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
                    for(int i=0;i<lengths.Length;i+=Math.Max(1,lengths[i]))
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
            search.Text="bud budget MAYA maya";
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
            }finally{editor.Text=note.Body;}
        }
    }

    Task Check_NoteSearch(){
        string folder=Path.Combine(Path.GetTempPath(),"note-search-"+Guid.NewGuid().ToString("N"));
        try{
            using(var book=new Notebook(folder)){
                var room=new Workspace(this,book,null,true){ShowActivated=false};
                try{room.Show();room.UpdateLayout();room.CheckNoteSearch();}
                finally{room.Close();}
            }
        }finally{
            foreach(var file in new[]{"workspace.dat","workspace.dat.lock"})File.Delete(Path.Combine(folder,file));
            if(Directory.Exists(folder))Directory.Delete(folder);
        }
        return Task.FromResult(true);
    }
}
