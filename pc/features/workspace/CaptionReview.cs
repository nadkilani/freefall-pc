using System;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using Microsoft.Win32;

sealed partial class VisitPreview {
    int revision;
    public void AddCopy(Window page,Func<CancellationTokenSource,Task<bool>> current){
        CopyControls(page,current,delegate{
            var picker=new SaveFileDialog{Title="Choose a new workbook",Filter="Excel workbook (*.xlsx)|*.xlsx",
                DefaultExt=".xlsx",AddExtension=true,FileName="Comparison.xlsx",OverwritePrompt=false};
            return picker.ShowDialog(page)==true?picker.FileName:null;
        });
    }
    Tuple<Button,Button> CopyControls(Window page,Func<CancellationTokenSource,Task<bool>> current,Func<string> destination){
        CaptionCopy saved=null;
        var panel=new StackPanel();
        var status=Ui.Note("");
        var save=Ui.Primary("Save chart copy","Check the source and save this caption in a new workbook",null);
        var undoFile=Ui.Secondary("Undo saved caption","Remove the caption from the verified workbook",null);
        undoFile.Visibility=Visibility.Collapsed;
        export.Children.Add(Ui.Note("Include all three columns, the chart and this caption in a new unencrypted workbook. The source will be checked again."));
        export.Children.Add(save);
        panel.Children.Add(status);panel.Children.Add(undoFile);
        Children.Add(export);Children.Add(panel);
        var lifetime=new CancellationTokenSource();
        page.Closed+=delegate{lifetime.Cancel();};
        save.Click+=async delegate{
            if(stage!=Stage.Added || saved!=null || !save.IsEnabled)return;
            int expected=revision,index=Selected;
            int? reference=baseline;
            bool shortCaption=brief;
            string path=destination();
            if(path==null || !page.IsVisible || expected!=revision)return;
            save.IsEnabled=false;status.Text="Checking the original rows again";
            bool writing=false;
            try{
                var candidate=new CaptionCopy(path,data,index,reference,shortCaption);
                bool same;
                try{same=await current(lifetime);}
                catch(Exception){Record(ChartTrial.Event.SourceRejected);throw;}
                if(!page.IsVisible || lifetime.IsCancellationRequested)return;
                if(expected!=revision || stage!=Stage.Added || index!=Selected || baseline!=reference || brief!=shortCaption){
                    status.Text="The proposal changed. No file was created.";return;
                }
                if(!same){Record(ChartTrial.Event.SourceRejected);status.Text="The source changed. Select it again. No file was created.";return;}
                writing=true;
                candidate.Save(lifetime.Token);
                saved=candidate;Record(ChartTrial.Event.FileVerified);
                status.Text="Verified the caption and original rows in "+path+". Undo here before closing. Changes to the preview leave this file alone.";
                undoFile.Visibility=Visibility.Visible;
            }catch(Exception){
                status.Text=writing?"Could not verify a new workbook. Check the destination for a partial file before trying again.":
                    "Could not confirm the source and selection. No file was created.";
            }finally{
                save.IsEnabled=saved==null;
                if(page.IsVisible)status.BringIntoView();
            }
        };
        undoFile.Click+=delegate{
            if(saved==null)return;
            try{
                if(!saved.Undo()){
                    status.Text="The saved copy changed. It was left alone.";return;
                }
                Record(ChartTrial.Event.UndoVerified);
                saved=null;save.IsEnabled=true;undoFile.Visibility=Visibility.Collapsed;
                status.Text="Removed the saved caption. Verified the chart and original rows.";
            }catch(Exception){
                status.Text="Could not verify undo. Check the saved workbook before continuing.";
            }finally{
                if(saved!=null && saved.Recovery!=null){
                    status.Text="Undo was interrupted. Check the original copy at "+saved.Recovery;
                    undoFile.IsEnabled=false;
                }
            }
        };
        return Tuple.Create(save,undoFile);
    }
}
partial class Desktop {
    Task Check_CaptionWorkbook(){
        CaptionCopy.Check();return Task.FromResult(0);
    }
}
