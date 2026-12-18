using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;

partial class Desktop {
    Task Check_DecisionView(){
        var note=new Notebook.Note{Title="Events",Body="Project: opening\n[x] choose a time\n[ ] choose a time\nrisk: weather\nproject: closing\ndecision: choose a door"};
        var items=DecisionView.Read(note).ToArray();
        if(items.Length!=3 || items[0].Line!=3 || items[0].Project!="opening" || items[1].Kind!="Risk" ||
            items[2].Project!="closing" || items[2].Kind!="Decision")throw new Exception("Decision grouping");
        var preview=new DecisionView(new[]{note},"Sample");
        preview.Inspect(items[0]);
        if(preview.Source.SelectedText!="[ ] choose a time" || preview.Source.SelectionStart==0)throw new Exception("Missing source");
        if(DecisionView.Read(new Notebook.Note{Title="Done",Body="[x] risk: done\ndecision made: proceed"}).Any())
            throw new Exception("Included completed tasks");
        return Task.FromResult(0);
    }

    sealed partial class Workspace {
        void Decisions(Window owner){
            var page=Sheet("What needs me?");
            page.Owner=owner;
            page.Content=ScrollArea(new DecisionView(book.Find(""),"Saved notes only"));
            page.ShowDialog();
        }
    }
}

sealed class DecisionView : StackPanel {
    public const string Sample="Project: gallery\ndecision: choose the opening time\nrisk: delivery may arrive late\n[x] print tickets\nproject: cafe\n[ ] confirm staffing";
    public sealed class Item {
        public Notebook.Note Note;
        public string Project,Kind,Text;
        public int Line;
    }
    static readonly Regex Marker=new Regex(@"\A(decision|risk|blocked|project):\s*(.+)\z",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
    public static IEnumerable<Item> Read(Notebook.Note note){
        string project=note.Title;
        int line=0;
        foreach(string raw in note.Body.Split('\n')){
            line++;
            string text=raw.Trim();
            var match=Marker.Match(text);
            string kind;
            if(match.Success){
                string label=match.Groups[1].Value.ToLowerInvariant();
                if(label=="project"){project=match.Groups[2].Value;continue;}
                kind=label=="decision"?"Decision":"Risk";
            }else if(Agenda.IsOpen(text))kind="Task";
            else continue;
            yield return new Item{Note=note,Project=project,Kind=kind,Text=raw.TrimEnd('\r'),Line=line};
        }
    }

    public readonly TextBox Source=Ui.TextArea("Source note",32000);
    readonly TextBlock location=Ui.Note("");
    public void Inspect(Item item){
        // Count logical lines. The WPF editor can turn LF into CRLF.
        Source.Text=item.Note.Body;
        string body=Source.Text;
        int start=0;
        for(int i=1;i<item.Line;i++)start=body.IndexOf('\n',start)+1;
        location.Text=Ui.Facts(item.Note.Title,"Line "+item.Line);
        Source.Visibility=Visibility.Visible;
        Source.Focus();Source.Select(start,item.Text.Length);
        Source.BringIntoView();
    }
    public DecisionView(IEnumerable<Notebook.Note> notes,string origin){
        Margin=Theme.WindowPad;
        Children.Add(Ui.Text("What needs me?",Theme.SayLarge,Token.Ink));
        Children.Add(Ui.Note(origin+" · Looks for open checkboxes and lines starting with decision:, risk: or blocked:. Use project: to group related lines. Review the source for context."));
        var rows=notes.SelectMany(Read).Take(301).ToArray();
        if(rows.Length==0){Children.Add(Ui.Note("No marked items found."));return;}
        if(rows.Length>300)Children.Add(Ui.Note("Showing only the first 300 marked items."));
        var projects=rows.Take(300).GroupBy(item=>item.Project,StringComparer.OrdinalIgnoreCase).ToArray();
        var list=Ui.Choice("Project",projects.Select(group=>ProjectBrief.Short(group.Key,70)+" · "+group.Count()));
        Children.Add(Ui.Field("Project",list));
        var entries=new StackPanel();
        Source.IsReadOnly=true;Source.IsUndoEnabled=false;
        Children.Add(location);Children.Add(Source);Children.Add(entries);
        list.SelectionChanged+=delegate{
            entries.Children.Clear();Source.Clear();Source.Visibility=Visibility.Collapsed;location.Text="";
            if(list.SelectedIndex<0)return;
            foreach(var item in projects[list.SelectedIndex].OrderBy(x=>x.Kind)){
                string label=Ui.Facts(item.Kind,item.Note.Title,"Line "+item.Line);
                entries.Children.Add(Ui.Plain(label,"Inspect "+label,()=>Inspect(item)));
                entries.Children.Add(Ui.Note(ProjectBrief.Short(item.Text,200)));
            }
        };
        list.SelectedIndex=0;
    }
}
