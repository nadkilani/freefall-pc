using System;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Documents;

sealed class WritingView : StackPanel {
    readonly PlainWriting plan;
    readonly TextBlock words=Ui.Text("",Theme.Say,Token.Ink);
    readonly TextBlock status=Ui.Note("");
    readonly Button commit,toggle;
    bool original;
    public WritingView(PlainWriting source,string description,string action,Action<string> apply){
        plan=source;
        Margin=Theme.WindowPad;
        Children.Add(Ui.Text("Less formal",Theme.SayLarge,Token.Ink));
        Children.Add(Ui.Note(description));
        Children.Add(Ui.Note("Local phrase suggestions. Check names, numbers, links and meaning before keeping any changes."));
        words.TextWrapping=TextWrapping.Wrap;words.TextTrimming=TextTrimming.None;
        words.Margin=Theme.Above;Children.Add(words);
        toggle=Ui.Secondary("Show original","Switch between original and proposed wording",delegate{original=!original;Refresh();});
        commit=Ui.Primary(action,action,delegate{apply(plan.Result());});
        toggle.Margin=Theme.After;
        Children.Add(new WrapPanel{Margin=Theme.Above,Children={toggle,commit}});
        Children.Add(status);
        foreach(var edit in plan.Edits){
            var box=new CheckBox{IsChecked=true,Content=edit.Before+" → "+edit.After,Margin=Theme.Above};
            Ui.Paint(box,Control.ForegroundProperty,Token.Ink);
            box.Click+=delegate{edit.Keep=box.IsChecked==true;original=false;Refresh();};
            Children.Add(box);
        }
        Refresh();
    }
    public static WritingView Exercise(){
        string result=null;
        var view=new WritingView(new PlainWriting("Please do not hesitate to call at 15:30. In order to join, use the link."),
            "Sample paragraph","Review draft",value=>result=value);
        view.toggle.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        if(view.commit.IsEnabled)throw new Exception("Review enabled over original");
        view.toggle.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        view.commit.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        if(result!="Please call at 15:30. To join, use the link.")throw new Exception("Wording mismatch");
        return view;
    }
    void Refresh(){
        words.Inlines.Clear();
        int start=0,count=0;
        foreach(var edit in plan.Edits){
            if(!edit.Keep)continue;
            count++;
            words.Inlines.Add(new Run(plan.Source.Substring(start,edit.Start-start)));
            var change=new Run(original?edit.Before:edit.After){FontWeight=FontWeights.SemiBold};
            if(!original)change.TextDecorations=TextDecorations.Underline;
            words.Inlines.Add(change);start=edit.Start+edit.Before.Length;
        }
        words.Inlines.Add(new Run(plan.Source.Substring(start)));
        commit.IsEnabled=!original && count>0;
        toggle.Content=original?"Show proposal":"Show original";
        status.Text=plan.Edits.Length==0?"No matching phrases. Nothing changed.":original?"Original selection":count+" of "+plan.Edits.Length+" suggestions selected";
    }
}

partial class Desktop {
    System.Threading.Tasks.Task Check_WritingView(){
        var window=new Window{Width=Theme.PageWidth,Height=Theme.PageWidth,ShowInTaskbar=false,ShowActivated=false};
        try{
            window.Content=WritingView.Exercise();window.Show();Snapshot("question-wording",window);
        }finally{window.Close();}
        return System.Threading.Tasks.Task.FromResult(0);
    }
    sealed partial class Workspace {
        void AskWriting(Window owner,int start,string text){
            var source=new PlainWriting(text);
            string before=editor.Text,name=title.Text;
            var note=active;
            var page=Sheet("Less formal");page.Owner=owner;
            var view=new WritingView(source,"Review a change to your draft. Saving is separate.","Review draft",delegate(string result){
                string after=before.Remove(start,text.Length).Insert(start,result);
                if(!Compare("Review wording",name,before,name,after,"Apply to draft",page))return;
                if(active!=note || editor.Text!=before || title.Text!=name){
                    MessageBox.Show(page,"The draft changed. Select the text again.");return;
                }
                editor.Select(start,text.Length);editor.SelectedText=result;
                if(editor.Text!=after){
                    if(editor.Text!=before && editor.CanUndo)editor.Undo();
                    MessageBox.Show(page,"Could not verify the result. Check the draft.");return;
                }
                page.DialogResult=true;
                Tell("Draft checked. Use Ctrl + Z to undo.");
            });
            page.Content=ScrollArea(view);
            page.KeyDown+=(s,e)=>{if(e.Key==System.Windows.Input.Key.Escape)page.Close();};
            if(page.ShowDialog()==true)owner.DialogResult=true;
        }
    }
}
