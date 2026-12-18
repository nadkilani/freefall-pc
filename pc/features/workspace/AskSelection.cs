using System;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;

partial class Desktop {
    VisitPreview QuestionChart(Window page,CountTable data,string source,string request,int selected,bool conversation=true){
        var view=new VisitPreview(data,source,selected);
        view.AddRequests(page);
        if(conversation)view.AddConversation(page,Converse);
        view.AddPresentation(()=>PreviewPage(page,"Chart presentation",true));
        page.Content=new ScrollViewer{Content=view,VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
        page.KeyDown+=(s,e)=>{
            if(e.Key!=Key.Escape)return;
            e.Handled=true;
            if(!e.IsRepeat && !view.CancelPreview())page.Close();
        };
        view.Interpret(request);
        return view;
    }
    sealed partial class Workspace {
        void AskSelection(){
            int start=editor.SelectionLength>0?editor.SelectionStart:0;
            string rows=editor.SelectionLength>0?editor.SelectedText:editor.Text;
            var page=Sheet("Ask selection");
            var panel=new StackPanel{Margin=Theme.WindowPad};
            var field=Ui.TextField("Ask about the selected rows",180);
            var status=Ui.Note("");
            Action ask=delegate{
                string request=field.Text.Trim();
                if(request.Length==0){field.Focus();return;}
                if(BudgetPlan.Accepts(request)){
                    page.DialogResult=true;
                    OpenBudget(request);return;
                }
                try{
                    if(TimeQuestion.Accepts(request)){host.ShowTime(page,request);return;}
                    if(PlainWriting.Accepts(request)){AskWriting(page,start,rows);return;}
                    int end=start+rows.Length;
                    if((start>0 && editor.Text[start-1]!='\n') ||
                       (end<editor.Text.Length && editor.Text[end]!='\n' && editor.Text[end]!='\r' && !rows.EndsWith("\n")))
                        throw new FormatException("Select complete rows with headings.");
                    var data=new CountTable(rows);
                    var chart=Sheet("Ask selection");chart.Owner=page;
                    var preview=host.QuestionChart(chart,data,"Selected rows · "+data.Count+". Closing clears this preview. Your note stays unchanged.",
                        request,data.InitialRow(request,-1),!standalone);
                    preview.AddCopy(chart,delegate{
                        bool same=start+rows.Length<=editor.Text.Length && editor.Text.Substring(start,rows.Length)==rows;
                        return System.Threading.Tasks.Task.FromResult(same);
                    });
                    chart.ShowDialog();
                }catch(FormatException issue){status.Text=issue.Message;field.Focus();}
            };
            panel.Children.Add(Ui.Text("Ask selection",Theme.SayLarge,Token.Ink));
            panel.Children.Add(Ui.Note(editor.SelectionLength>0?"Using your selection in this draft.":"Using this draft. Select part of it first to narrow the question."));
            panel.Children.Add(Ui.Field("What would you like to try?",field));
            panel.Children.Add(Ui.Primary("Preview","Preview an answer on this PC",ask));
            panel.Children.Add(status);
            panel.Children.Add(Ui.Note("Try “find a time for new york and berlin”. This only uses the clocks."));
            panel.Children.Add(Ui.Note("For a paragraph, try “make this less formal”. Choose which phrases to keep."));
            panel.Children.Add(Ui.Note("For a table with labels, totals and included counts, include headings. Try “what if west had no returns?” or “explain the spike”."));
            panel.Children.Add(Ui.Note("For two columns of labels and costs without headings, try “cut travel by 10%”. An empty draft uses a sample budget."));
            field.KeyDown+=(s,e)=>{if(e.Key==Key.Enter){e.Handled=true;ask();}};
            page.Content=ScrollArea(panel);
            page.Loaded+=delegate{field.Focus();};
            page.KeyDown+=(s,e)=>{if(e.Key==Key.Escape)page.Close();};
            if(page.ShowDialog()==true)editor.Focus();
        }
    }
}
