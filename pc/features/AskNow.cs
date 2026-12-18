using System;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using Microsoft.Win32;

partial class Desktop {
    bool AlternateAskKey {get{return cfg.OpenChoice==3 && cfg.OpenModifiers==ModCtrl && cfg.OpenKey=='J';}}
    void UpdateAskKey(){
        if(AskLocal==null || cfg==null)return;
        AskLocal.IsEnabled=previewCancel==null && !Busy && !paused && !live && !liveOn && !livePending && !taskLive;
        AskLocal.ToolTip=!AskLocal.IsEnabled?"Finish the current task or voice session to ask a question.":AlternateAskKey?"Ask on this PC (Ctrl + Shift + J)":"Ask on this PC (Ctrl + J)";
    }
    void Init_AskNow(){
        Ui.Role(AskLocal,Ui.RolePlain);
        ToolTipService.SetShowOnDisabled(AskLocal,true);
        UpdateAskKey();SettingsSaved+=UpdateAskKey;
        AskLocal.Click+=delegate{OpenQuestions();};
        win.PreviewKeyDown+=QuestionKey;
    }
    void QuestionKey(object sender,KeyEventArgs e){
        var modifiers=AlternateAskKey?ModifierKeys.Control|ModifierKeys.Shift:ModifierKeys.Control;
        if(e.Key!=Key.J || Keyboard.Modifiers!=modifiers || (sender==win && !Home.IsVisible))return;
        e.Handled=true;
        if(!e.IsRepeat)OpenQuestions();
    }
    void OpenQuestions(){
        if(PracticeBusy() || sessionLocked || speechPending || liveOn || replacing || mcpTaskId>0){
            // Keep this notice out of the task result and error fields.
            if(!closing && !sessionLocked && !reviewing){
                if(Floating){
                    SetState("shortcuts","Finish the current task or voice session first.",StateAttention+1);
                    escHint.Stop();escHint.Start();
                }else Add("Ask","Finish the current task or voice session first.");
            }
            return;
        }
        reviewing=true;
        try{
            var page=PreviewPage(Floating?bubble:win,"Ask on this PC");
            page.Content=new ScrollViewer{Content=QuestionPanel(page),VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
            page.ShowDialog();
        }catch(Exception){if(!closing)Add("Issue","Could not open the local preview.");}
        finally{reviewing=false;}
    }
    static readonly string[] SampleQuestions={
        "What if "+DayOfWeek.Saturday+" had no school visits?",
        "Cut travel by 10%",
        "Make this less formal",
        "Find a time for "+TimeQuestion.Title("new york")+" and "+TimeQuestion.Title("berlin")
    };
    StackPanel QuestionPanel(Window page){
        var panel=new StackPanel{Margin=Theme.WindowPad};
        panel.Children.Add(Ui.Text("Ask on this PC",Theme.Heading,Token.Ink));
        panel.Children.Add(Ui.Note("No key needed. Use a sample or paste your own material. Other apps and your task history stay private."));
        var field=Ui.TextField("Your question",181);
        var source=Ui.TextArea("Optional source text or rows",12001);
        source.AcceptsTab=false;
        var status=Ui.Note("");
        Action ask=delegate{
            status.Text="";
            try{
                if(field.Text.Length>180 || source.Text.Length>12000)throw new FormatException("Shorten the question or the pasted material.");
                ShowAnswer(page,field.Text.Trim(),source.Text);
            }catch(FormatException problem){status.Text=problem.Message;}
            catch(Exception){status.Text="This preview could not open. Check the source and try again.";}
            field.Focus();
        };
        var line=new DockPanel();
        var go=Ui.Primary("Try","Preview the answer",ask);
        go.Margin=Theme.Before;DockPanel.SetDock(go,Dock.Right);
        line.Children.Add(go);line.Children.Add(field);
        panel.Children.Add(Ui.Field("What would you like to try?",line));
        panel.Children.Add(status);
        var paste=new Expander{Header="Use your own text or rows",Margin=Theme.Above,Content=new StackPanel{Children={
            Ui.Note("Paste a paragraph, two cost columns without headings, or three columns with headings for labels, totals and included counts."),
            source,Ui.Plain("Clear pasted material","Return to samples",delegate{source.Clear();field.Focus();})
        }}};
        panel.Children.Add(paste);
        var examples=Ui.Note("Try a sample");examples.Margin=Theme.Above;panel.Children.Add(examples);
        source.TextChanged+=delegate{
            examples.Text=source.Text.Length==0?"Try a sample":"Try a question with your pasted material";
            paste.Header=source.Text.Length==0?"Use your own text or rows":"Using pasted material · "+source.Text.Length+" characters";
        };
        foreach(string example in SampleQuestions){
            var choice=Ui.Plain(example,example,delegate{field.Text=example;ask();});
            choice.HorizontalAlignment=HorizontalAlignment.Left;panel.Children.Add(choice);
        }
        panel.Children.Add(Ui.Note("Esc closes an answer. Close this window to discard the pasted material. Files you explicitly save stay on disk."));
        field.KeyDown+=(s,e)=>{if(e.Key==Key.Enter){e.Handled=true;if(!e.IsRepeat)ask();}};
        page.Loaded+=delegate{field.Focus();};
        return panel;
    }
    static CountTable SampleCounts(){
        var week=VisitWeek.Sample();
        return new CountTable("Day\tvisits\tschool visits\n"+String.Join("\n",Enumerable.Range(0,VisitWeek.Days)
            .Select(i=>((DayOfWeek)((i+1)%7)).ToString()+"\t"+week.Total(i)+"\t"+week.School(i))));
    }
    void ShowAnswer(Window owner,string request,string source){
        bool sample=source.Length==0;
        string origin=sample?"Sample data":"Pasted material";
        if(TimeQuestion.Accepts(request)){ShowTime(owner,request);return;}
        if(ChartSource.Question(request)){
            var data=sample?SampleCounts():new CountTable(source);
            var chart=PreviewPage(owner,"Ask selection",true);
            var view=QuestionChart(chart,data,origin+" · "+data.Count+" rows",request,data.InitialRow(request,-1));
            view.AddCopy(chart,delegate{return Task.FromResult(true);}); // immutable local snapshot
            chart.ShowDialog();return;
        }
        var page=PreviewPage(owner,"Ask on this PC");
        FrameworkElement answer;
        if(PlainWriting.Accepts(request)){
            var writing=new PlainWriting(sample?"Please do not hesitate to call at 15:30. In order to join, use the link.":source);
            answer=new WritingView(writing,origin+". Save a separate, unencrypted text file to keep the proposal.","Save a copy",delegate(string text){
                var picker=new SaveFileDialog{Title="Choose a new text file",Filter="Text file|*.txt",
                    DefaultExt=".txt",AddExtension=true,FileName="Proposal.txt",OverwritePrompt=false};
                if(picker.ShowDialog(page)!=true || !page.IsVisible)return;
                try{
                    LocalText.SaveCopy(picker.FileName,text);
                    MessageBox.Show(page,"Saved and verified the new file.");
                }catch(Exception){MessageBox.Show(page,"Could not verify the copy. Check the destination for a partial file.");}
            });
        }else if(BudgetPlan.Accepts(request)){
            var model=new BudgetPlan(sample?BudgetPlan.Sample:source);
            var budget=new BudgetView(model,origin+". Percentages use the original amounts.","Review changes",
                delegate{ReviewBudgetFile(page,model,origin);});
            budget.AddPresentation(delegate{return PreviewPage(page,"Budget totals",true);});
            budget.Ask(request);answer=budget;
        }else throw new FormatException("Try one of the questions below. These previews understand a limited set of phrases.");
        page.Content=new ScrollViewer{Content=answer,VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
        page.ShowDialog();
    }

    Task Check_AskNow(){
        var page=new Window{Width=Theme.PageWidth,Height=Theme.PageWidth+Theme.S8,ShowInTaskbar=false,ShowActivated=false};
        try{
            page.Content=QuestionPanel(page);
            page.Show();Snapshot("ask-on-this-pc",page);
            var data=SampleCounts();
            int target,percent;ChartCommand.Intent intent;
            if(!ChartSource.Question(SampleQuestions[0]) ||
               data.Resolve(SampleQuestions[0],-1,out target,out percent,out intent)!=null ||
               data.Scenario(target,percent)!=1700 || !BudgetPlan.Accepts(SampleQuestions[1]) ||
               !PlainWriting.Accepts(SampleQuestions[2]) || !TimeQuestion.Accepts(SampleQuestions[3]))
                throw new Exception("Missing question example");
        }finally{page.Close();}
        return Task.FromResult(0);
    }
}
