using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;

sealed partial class Notebook {
    public sealed class Board {
        public string Topic;
        public bool Tasks,Risks,Notes;
        public static Board Build(string prompt){
            const string sections=@"(?:tasks|risks|notes)(?:(?: *, *| +)(?:and +)?(?:tasks|risks|notes))*";
            var m=Regex.Match(prompt.Trim(),@"^(?:(?:build |make |create )?(?:a )?(?:dashboard|board) for )?(.+?)(?: with ("+sections+@")[.!?]?)?$",
                RegexOptions.IgnoreCase|RegexOptions.CultureInvariant,TimeSpan.FromMilliseconds(100));
            string topic=m.Groups[1].Value.Trim(),parts=m.Groups[2].Value.ToLowerInvariant();
            if(topic=="" || topic.Length>100 || topic.Any(Char.IsControl))throw new ArgumentException();
            return new Board{Topic=topic,Tasks=parts=="" || parts.Contains("tasks"),Risks=parts=="" || parts.Contains("risks"),
                Notes=parts=="" || parts.Contains("notes")};
        }
    }
    public sealed partial class Data { public List<Board> Boards=new List<Board>(); }
    public IEnumerable<Board> SavedBoards(){return current.Boards;}
    public void RememberBoard(Board board,bool remove){
        Change(d=>{
            d.Boards.RemoveAll(b=>String.Equals(b.Topic,board.Topic,StringComparison.OrdinalIgnoreCase));
            if(!remove){
                if(d.Boards.Count>=20 || !(board.Notes || board.Tasks || board.Risks))throw new ArgumentException();
                d.Boards.Insert(0,new Board{Topic=board.Topic,Tasks=board.Tasks,Risks=board.Risks,Notes=board.Notes});
            }
        },true);
    }
    public sealed class Tile {
        public string Heading,Text,Stable;
        public Note Note;
        public Agenda Task;
    }
    public IEnumerable<Tile> Tiles(Board b){
        var notes=Find(b.Topic).ToArray();
        if(b.Tasks)foreach(var a in Agenda.Ordered(notes).Where(a=>!a.Suggested))
            yield return new Tile{Heading="Tasks",Text=a.When(DateTime.Today)+"   ·   "+a.Caption(),Stable=a.Text,Note=a.Note,Task=a};
        if(b.Risks)foreach(var n in notes)
            foreach(var line in n.Body.Split('\n').Where(s=>Regex.IsMatch(s,@"\b(risks?|blocked|overdue|delay(?:ed)?|pending)\b",RegexOptions.IgnoreCase)))
                yield return new Tile{Heading="Risks",Text=line.Trim(),Note=n};
        if(b.Notes)foreach(var n in notes.OrderByDescending(x=>x.Updated,StringComparer.Ordinal))
            yield return new Tile{Heading="Notes",Text=n.Body.Split('\n')[0],Note=n};
    }
}

partial class Desktop {
    Task Check_Boards(){
        var home=Path.Combine(Path.GetTempPath(),Guid.NewGuid().ToString("N"));
        try{
            using(var store=new Notebook(home)){
                var note=store.Save(null,"launch","[ ] call\nrisk pending");
                var board=Notebook.Board.Build("make a board for launch with tasks and risks.");
                store.RememberBoard(board,false);
                if(Notebook.Board.Build("launch with tasks risks").Notes || Notebook.Board.Build("launch with tasks,  and risks").Notes ||
                    Notebook.Board.Build("launch with tasks, risks, and notes").Topic!="launch" || board.Notes || store.Tiles(board).Count()!=2 || Notebook.Board.Build("topic?").Topic!="topic?")throw new Exception("Board filters");
                board.Notes=true;
                store.Save(note,"launch","[x] call\nrisk pending");
            }
            using(var store=new Notebook(home)){
                var board=store.SavedBoards().Single();
                if(store.Tiles(board).Single().Heading!="Risks")throw new Exception("Board refresh");
                store.RememberBoard(board,true);
            }
        }finally{if(Directory.Exists(home))Directory.Delete(home,true);}
        return Task.FromResult(0);
    }
    sealed partial class Workspace {
        void Boards(){
            var page=Sheet("Boards");var root=new DockPanel{Margin=Theme.WindowPad};page.Content=root;
            var header=new DockPanel();DockTop(root,header);
            var choices=Ui.Choice("Saved boards",null);
            choices.Width=Theme.CardWidth;DockPanel.SetDock(choices,Dock.Right);header.Children.Add(choices);
            header.Children.Add(Ui.Text("Boards",Theme.SayLarge,Token.Ink));
            var prompt=Ui.TextField("Topic or board description",160);
            var entry=new DockPanel();DockTop(root,Ui.Field("Topic or board description",entry));
            var build=Ui.Primary("Build","Build board",null);build.Margin=Theme.Before;
            DockPanel.SetDock(build,Dock.Right);entry.Children.Add(build);entry.Children.Add(prompt);
            var buttons=new WrapPanel();DockTop(root,buttons);
            var tasks=Ui.Toggle("Tasks");var risks=Ui.Toggle("Risks");var notes=Ui.Toggle("Notes");
            var toggles=new[]{tasks,risks,notes};
            foreach(var t in toggles){t.Margin=Theme.After;buttons.Children.Add(t);}
            var info=Ui.Note("");DockTop(root,info);
            var list=new StackPanel();var scroll=ScrollArea(list);root.Children.Add(scroll);
            Notebook.Board board=null;
            var save=Ui.Secondary("Save view","Save view on this PC",null);
            var phone=Ui.Secondary("Phone review","Preview a copy for phone review",null);
            var forget=Ui.Plain("Forget view","Remove the saved view",null);
            foreach(var b in new[]{save,phone,forget}){b.Margin=Theme.After;buttons.Children.Add(b);}
            Func<bool> saved=()=>board!=null && book.SavedBoards().Any(x=>String.Equals(x.Topic,board.Topic,StringComparison.OrdinalIgnoreCase));
            Action render=delegate{
                list.Children.Clear();scroll.ScrollToTop();
                bool ready=board!=null && prompt.Text==board.Topic;
                foreach(var t in toggles)t.IsEnabled=ready;
                build.IsEnabled=!String.IsNullOrWhiteSpace(prompt.Text);
                save.IsEnabled=phone.IsEnabled=false;forget.IsEnabled=ready && saved();
                if(!ready){
                    info.Text=build.IsEnabled?"Press Enter to build this view.":"Enter a topic from your notes or choose a saved board.";
                    list.Children.Add(Ui.Text("Try a board for a project",Theme.Say,Token.Ink));
                    list.Children.Add(Ui.Note("For example, type “make a board for launch with tasks and risks”. Boards read notes you’ve saved on this PC."));
                    return;
                }
                board.Tasks=tasks.IsChecked==true;board.Risks=risks.IsChecked==true;board.Notes=notes.IsChecked==true;
                if(!board.Tasks && !board.Risks && !board.Notes){info.Text="Choose at least one section.";return;}
                save.IsEnabled=true;
                var items=book.Tiles(board).ToArray();
                int sources=items.Select(t=>t.Note.Id).Distinct().Count();
                phone.IsEnabled=items.Length>0 && items.Length<=24;
                info.Text=Ui.Facts(sources+(sources==1?" source note":" source notes"),
                    items.Length>24?"Choose fewer sections for phone review (up to 24 items).":"",
                    board.Risks?"Check possible risks against the original notes.":"");
                foreach(var group in items.GroupBy(t=>t.Heading)){
                    var heading=Ui.Text(group.Key+"   "+group.Count(),Theme.SayLarge,Token.Ink);
                    heading.Margin=Theme.NoteGap;list.Children.Add(heading);
                    int offset=0;
                    var more=Ui.Plain("Show more","Show more "+group.Key.ToLowerInvariant(),null);
                    var rows=new StackPanel();list.Children.Add(rows);list.Children.Add(more);
                    Action next=delegate{
                        foreach(var tile in group.Skip(offset).Take(20)){
                            var open=Ui.Secondary("Open","Open "+tile.Note.Title,delegate{
                                if(tile.Task!=null)VisitTask(page,tile.Task,false);
                                else{page.Close();OpenNote(tile.Note);}
                            });
                            var text=tile.Task==null?tile.Text:tile.Task.Caption();
                            if(text.Length>350)text=text.Substring(0,Char.IsHighSurrogate(text[349])?349:350)+"…";
                            ResultRow(rows,Ui.Facts(tile.Note.Title,tile.Task==null?"":tile.Task.When(DateTime.Today)),text,open);
                            offset++;
                        }
                        more.Visibility=Desktop.Show(offset<group.Count());
                    };
                    more.Click+=delegate{next();};next();
                }
                if(items.Length==0)list.Children.Add(Ui.Note("No matches. Check the topic or include another section."));
            };
            bool updating=false;
            Action<Notebook.Board> select=b=>{
                updating=true;board=b;tasks.IsChecked=b.Tasks;risks.IsChecked=b.Risks;notes.IsChecked=b.Notes;
                prompt.Text=b.Topic;prompt.CaretIndex=prompt.Text.Length;
                choices.SelectedIndex=book.SavedBoards().ToList().FindIndex(x=>x.Topic==b.Topic)+1;
                updating=false;render();
            };
            Action refresh=delegate{
                choices.Items.Clear();choices.Items.Add("Saved boards");
                foreach(var item in book.SavedBoards())choices.Items.Add(item.Topic);
                choices.SelectedIndex=0;
            };
            choices.SelectionChanged+=delegate{
                if(updating || choices.SelectedIndex<=0)return;
                var b=book.SavedBoards().ElementAt(choices.SelectedIndex-1);
                select(new Notebook.Board{Topic=b.Topic,Tasks=b.Tasks,Risks=b.Risks,Notes=b.Notes});
            };
            prompt.TextChanged+=delegate{if(!updating){choices.SelectedIndex=0;render();}};
            Action create=delegate{
                try{select(Notebook.Board.Build(prompt.Text));}
                catch(RegexMatchTimeoutException){info.Text="Try a shorter description.";}
                catch(ArgumentException){info.Text="Enter a topic up to 100 characters and choose tasks, risks or notes.";}
            };
            build.Click+=delegate{create();};
            prompt.KeyDown+=(s,e)=>{if(e.Key==System.Windows.Input.Key.Enter){e.Handled=true;if(build.IsEnabled)create();}};
            foreach(var t in toggles)t.Click+=delegate{render();};
            Action<bool> remember=remove=>{
                if(remove && MessageBox.Show(page,"Forget the saved view for “"+board.Topic+"”? Your notes stay on this PC.",
                    "Forget view",MessageBoxButton.YesNo,MessageBoxImage.Question,MessageBoxResult.No)!=MessageBoxResult.Yes)return;
                try{
                    book.RememberBoard(board,remove);refresh();select(board);
                    info.Text=remove?"Removed the saved view. Your notes stay unchanged.":"Saved this view on your PC.";
                }catch(ArgumentException){info.Text="You can keep 20 boards. Forget a saved view first.";}
                catch(Exception){info.Text="Could not save the change. Check storage and try again.";}
            };
            save.Click+=delegate{remember(false);};forget.Click+=delegate{remember(true);};
            phone.Click+=delegate{ReviewOnPhone(page,board,info);};
            refresh();if(choices.Items.Count>1)choices.SelectedIndex=1;else render();
            page.Loaded+=delegate{prompt.Focus();prompt.SelectAll();};
            page.ShowDialog();
        }
    }
}
