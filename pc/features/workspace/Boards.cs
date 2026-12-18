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
            const string sections=@"(?:tasks|risks|notes|and| |,)+";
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
    }
    public IEnumerable<Tile> Tiles(Board b){
        var notes=Find(b.Topic).ToArray();
        if(b.Tasks)foreach(var a in Agenda.Ordered(notes).Where(a=>!a.Suggested))
            yield return new Tile{Heading="Tasks",Text=a.When(DateTime.Today)+"   ·   "+a.Text,Stable=a.Text,Note=a.Note};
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
                if(board.Notes || store.Tiles(board).Count()!=2 || Notebook.Board.Build("topic?").Topic!="topic?")throw new Exception("Board filters");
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
            DockTop(root,Ui.Text("Boards",Theme.SayLarge,Token.Ink));
            var prompt=Ui.TextField("Topic or board description",160);
            DockTop(root,Ui.Field("Try “make a board for launch with tasks and risks” or just enter a topic",prompt));
            var choices=Ui.Choice("Saved boards",null);
            choices.Width=Theme.CardWidth/2;choices.Margin=Theme.After;
            var buttons=new WrapPanel();DockTop(root,buttons);
            var tasks=Ui.Toggle("Tasks");var risks=Ui.Toggle("Risks");var notes=Ui.Toggle("Notes");
            var info=Ui.Note("Boards read saved notes. Risk labels come from keywords and need review.");
            DockTop(root,info);
            var list=new StackPanel();root.Children.Add(ScrollArea(list));
            Notebook.Board board=null;
            Action render=delegate{
                list.Children.Clear();
                if(board==null)return;
                board.Tasks=tasks.IsChecked==true;board.Risks=risks.IsChecked==true;board.Notes=notes.IsChecked==true;
                var cards=book.Tiles(board).ToLookup(t=>t.Heading);
                info.Text=board.Topic+"   ·   "+cards.SelectMany(g=>g).Select(t=>t.Note.Id).Distinct().Count()+
                    " source notes. Review possible risks before acting.";
                foreach(var group in cards){
                    var heading=Ui.Text(group.Key+"   "+group.Count(),Theme.SayLarge,Token.Ink);
                    heading.Margin=Theme.Below;list.Children.Add(heading);
                    foreach(var tile in group.Take(30)){
                        var row=new DockPanel{Margin=Theme.Below};
                        var open=Ui.Secondary("Open","Open "+tile.Note.Title,delegate{page.Close();OpenNote(tile.Note);});
                        DockPanel.SetDock(open,Dock.Right);row.Children.Add(open);
                        var detail=new StackPanel{Margin=Theme.After};
                        detail.Children.Add(Ui.FactLine(tile.Note.Title));
                        int len=tile.Text.Length>350 && Char.IsHighSurrogate(tile.Text[349])?349:350;
                        detail.Children.Add(Ui.Text(tile.Text.Length>350?tile.Text.Substring(0,len)+"…":tile.Text,Theme.Body,Token.Ink));
                        row.Children.Add(detail);
                        list.Children.Add(row);
                    }
                    if(group.Count()>30)list.Children.Add(Ui.Note("Showing the first 30. Try a narrower topic."));
                }
                if(!cards.Any())list.Children.Add(Ui.Note("No matching items. Check the topic and selected sections."));
            };
            Action<Notebook.Board> select=b=>{
                board=b;tasks.IsChecked=b.Tasks;risks.IsChecked=b.Risks;notes.IsChecked=b.Notes;prompt.Text=b.Topic;render();
            };
            Action refresh=delegate{
                choices.Items.Clear();choices.Items.Add("Saved boards");
                foreach(var item in book.SavedBoards())choices.Items.Add(item.Topic);
                choices.SelectedIndex=0;
            };
            choices.SelectionChanged+=delegate{
                if(choices.SelectedIndex<=0)return;
                var b=book.SavedBoards().ElementAt(choices.SelectedIndex-1);
                select(new Notebook.Board{Topic=b.Topic,Tasks=b.Tasks,Risks=b.Risks,Notes=b.Notes});
            };
            refresh();buttons.Children.Add(choices);
            Action<string,Action> button=(name,fn)=>{var b=Ui.Secondary(name,name,fn);b.Margin=Theme.After;buttons.Children.Add(b);};
            button("Build",delegate{
                try{select(Notebook.Board.Build(prompt.Text));}
                catch(Exception){info.Text="Enter a short topic.";}
            });
            foreach(var t in new[]{tasks,risks,notes}){t.Margin=Theme.After;t.Click+=delegate{render();};buttons.Children.Add(t);}
            Action<bool> save=remove=>{
                if(board==null || board.Topic!=prompt.Text){info.Text="Build the board first.";return;}
                try{
                    book.RememberBoard(board,remove);refresh();
                    info.Text=remove?"Removed the saved view. Your notes stay unchanged.":"Saved this view on your PC.";
                }catch(Exception){info.Text="Choose a section and keep up to 20 boards. Check storage.";}
            };
            button("Save view",()=>save(false));button("Forget view",()=>save(true));
            button("Phone review",delegate{
                if(board==null || prompt.Text!=board.Topic){info.Text="Build the board first.";return;}
                ReviewOnPhone(page,board,info);
            });
            if(choices.Items.Count>1)choices.SelectedIndex=1;
            page.ShowDialog();
        }
    }
}
