using System;
using System.Windows;
using System.Windows.Controls;
using Microsoft.Win32;

sealed partial class VisitPreview {
    readonly ChartTrial trial=new ChartTrial();
    readonly Expander timing=new Expander{Header="Optional timing",Margin=Theme.Above};
    readonly TextBox log=Ui.TextArea("Recorded chart events",32000);
    readonly Button beginTrial=Ui.Secondary("Start timing","Record action names and elapsed time for this chart",null);
    readonly Button endTrial=Ui.Secondary("Stop timing","Stop and review recorded actions",null);
    readonly Button clearTrial=Ui.Plain("Clear timings","Stop and clear the timing record",null);
    readonly Button saveTrial=Ui.Secondary("Save timings","Save reviewed times to a new text file",null);
    readonly TextBlock savedTrial=Ui.Note("");

    void AddTiming(Window page){
        var body=new StackPanel();
        body.Children.Add(Ui.Note("Record up to 256 events and elapsed milliseconds on this chart. No questions, audio, labels or values. Stop to review. Clear or close to discard. A saved text file stays on disk."));
        var actions=new WrapPanel{Children={beginTrial,endTrial,clearTrial,saveTrial}};
        body.Children.Add(actions);
        log.IsReadOnly=true;log.IsUndoEnabled=false;
        body.Children.Add(log);body.Children.Add(savedTrial);
        timing.Content=body;Children.Add(timing);
        beginTrial.Click+=delegate{trial.Start();TrialState();};
        endTrial.Click+=delegate{trial.Stop();TrialState();};
        Action clear=delegate{trial.Clear();savedTrial.Text="";TrialState();};
        clearTrial.Click+=delegate{clear();};
        page.Closed+=delegate{clear();};
        saveTrial.Click+=delegate{
            string approved=trial.Report;
            if(approved=="" || trial.Running)return;
            var picker=new SaveFileDialog{Title="Save timings",Filter="Text file|*.txt",DefaultExt=".txt",
                FileName="Timings.txt",AddExtension=true,OverwritePrompt=false};
            if(picker.ShowDialog(page)!=true || !page.IsVisible || approved!=trial.Report)return;
            try{
                LocalText.SaveCopy(picker.FileName,approved);
                savedTrial.Text="Saved and verified the timing file.";
            }catch(Exception){savedTrial.Text="Could not verify a new file. Check for a partial copy.";}
        };
        TrialState();
    }
    void TrialState(){
        bool running=trial.Running,empty=trial.Report=="";
        timing.Header=running?"Recording chart timings":"Optional timing";
        beginTrial.Visibility=empty?Visibility.Visible:Visibility.Collapsed;
        clearTrial.Visibility=empty?Visibility.Collapsed:Visibility.Visible;
        endTrial.Visibility=running?Visibility.Visible:Visibility.Collapsed;
        saveTrial.Visibility=log.Visibility=running || empty?Visibility.Collapsed:Visibility.Visible;
        log.Text=running?"":trial.Report;
    }
    void Record(ChartTrial.Event step){
        if(!trial.Running)return;
        trial.Mark(step);
        if(!trial.Running)TrialState();
    }
}
