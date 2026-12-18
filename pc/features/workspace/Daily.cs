using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;

sealed class Agenda {
    public Notebook.Note Note;
    public string Text;
    public DateTime Due;
    public int Index;
    public bool Suggested,Priority;
    static readonly Regex TaskLine=new Regex(@"^\s*(?:[-*] )?\[([ xX])\]\s+(.+)$");
    static readonly Regex Promise=new Regex(@"^\s*(?:I will |we will |follow up |action:|deadline:)",RegexOptions.IgnoreCase);
    static readonly Regex Date=new Regex(@"\bdue (\d{4}-\d{2}-\d{2})\b",RegexOptions.IgnoreCase);
    public static IEnumerable<Agenda> From(Notebook.Note n){
        int start=0;
        foreach(string line in n.Body.Split('\n')){
            string text=line.TrimEnd('\r');
            var check=TaskLine.Match(text);
            if(check.Success?check.Groups[1].Value==" ":Promise.IsMatch(text)){
                DateTime date;
                if(!DateTime.TryParseExact(Date.Match(text).Groups[1].Value,"yyyy-MM-dd",CultureInfo.InvariantCulture,
                    DateTimeStyles.None,out date))date=DateTime.MaxValue;
                yield return new Agenda{Note=n,Text=text,Index=start,Due=date,Suggested=!check.Success,
                    Priority=check.Success && check.Groups[2].Value.StartsWith("!")};
            }
            start+=line.Length+1;
        }
    }
    public static IEnumerable<Agenda> Ordered(IEnumerable<Notebook.Note> notes){
        return notes.SelectMany(From).OrderBy(x=>x.Suggested).ThenBy(x=>x.Due).ThenByDescending(x=>x.Priority);
    }
    public string When(DateTime day){
        return Suggested?"Possible follow-up":Due==DateTime.MaxValue?"No date":Due<day?"Overdue":Due==day?"Today":Due.ToString("d");
    }
}
partial class Desktop {
    Task Check_Agenda(){
        var note=new Notebook.Note{Body="I will call\r\n- [ ] Review due 2027-05-01\n[x] sent\n[ ] ship due 2027-04-30"};
        var list=Agenda.Ordered(new[]{note}).ToArray();
        if(list.Length!=3 || list[0].When(new DateTime(2027,5,1))!="Overdue" || !list[2].Suggested ||
            !note.Body.Substring(list[1].Index).StartsWith("- [ ] Review"))throw new Exception("Agenda order");
        return Task.FromResult(0);
    }
    sealed partial class Workspace {
        Button daily;
        void UpdateToday(){
            int due=book.Find("").SelectMany(Agenda.From).Count(a=>!a.Suggested && a.Due<=DateTime.Today);
            daily.Content=due==0?"Today":"Today   ·   "+due+" due";
        }
        void Daily(){
            var day=DateTime.Today;
            var page=Sheet("Today");
            var pane=new DockPanel{Margin=Theme.WindowPad};page.Content=pane;
            DockTop(pane,Ui.Text(day.ToString("D"),Theme.SayLarge,Token.Ink));
            DockTop(pane,Ui.Note("Saved notes only. Mark a line [ ] and add due "+day.ToString("yyyy-MM-dd",CultureInfo.InvariantCulture)+" to track it. Change [ ] to [x] to finish. Suggestions need your review."));
            var filter=Ui.TextField("Filter commitments",160);
            DockTop(pane,Ui.Field("Find a project or task",filter));
            var suggestions=Ui.Toggle("Include possible follow-ups");DockTop(pane,suggestions);
            var list=new StackPanel();pane.Children.Add(ScrollArea(list));
            var entries=Agenda.Ordered(book.Find("")).ToArray();
            Action render=delegate{
                list.Children.Clear();
                var picks=entries.Where(a=>(!a.Suggested || suggestions.IsChecked==true) &&
                    (a.Note.Title+" "+a.Text).IndexOf(filter.Text.Trim(),StringComparison.OrdinalIgnoreCase)>=0).Take(101).ToArray();
                foreach(var item in picks.Take(100)){
                    var row=new DockPanel{Margin=Theme.Below};
                    var open=Ui.Secondary("Open note","Open task in "+item.Note.Title,delegate{
                        page.Close();OpenNote(item.Note);
                        if(active!=null && active.Id==item.Note.Id && !Dirty()){
                            var matches=Agenda.From(new Notebook.Note{Body=editor.Text}).Where(x=>x.Text==item.Text).ToArray();
                            bool unique=Agenda.From(item.Note).Count(x=>x.Text==item.Text)==1;
                            var target=editor.Text==item.Note.Body?matches.FirstOrDefault(x=>x.Index==item.Index):
                                unique && matches.Length==1?matches[0]:null;
                            if(target==null){Tell("The task changed. Check the current note.");return;}
                            editor.Focus();editor.Select(target.Index,target.Text.Length);
                            editor.ScrollToLine(editor.GetLineIndexFromCharacterIndex(target.Index));
                        }
                    });
                    DockPanel.SetDock(open,Dock.Right);row.Children.Add(open);
                    var detail=new StackPanel{Margin=Theme.After};
                    detail.Children.Add(Ui.FactLine(item.When(day)+"   /   "+item.Note.Title));
                    detail.Children.Add(Ui.Text(item.Text,Theme.Body,Token.Ink));row.Children.Add(detail);list.Children.Add(row);
                }
                if(picks.Length==0)list.Children.Add(Ui.Note("No matching tasks in saved notes."));
                if(picks.Length>100)list.Children.Add(Ui.Note("Showing the first 100. Narrow the search for more."));
            };
            filter.TextChanged+=delegate{render();};suggestions.Click+=delegate{render();};
            render();page.ShowDialog();
        }
    }
}
