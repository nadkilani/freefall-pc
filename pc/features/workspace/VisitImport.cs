using System;
using System.Windows;
using System.Windows.Controls;
using Microsoft.Win32;

partial class Desktop {
    sealed partial class Workspace {
        void PasteVisits(Window owner){
            var entry=Sheet("Paste visits");entry.Owner=owner;
            var text=Ui.TextArea("Seven rows of weekday, visits and school visits",VisitReport.Limit);
            text.Height=Theme.FeedMinHeight;
            var status=Ui.Note("");
            var show=Ui.Primary("Preview week","Preview a copy of the pasted week",null);
            var cancel=Ui.Secondary("Cancel","Discard pasted data",null);cancel.IsCancel=true;
            var pane=new StackPanel{Margin=Theme.WindowPad};entry.Content=ScrollArea(pane);
            pane.Children.Add(Ui.Text("Paste visits from a spreadsheet",Theme.SayLarge,Token.Ink));
            pane.Children.Add(Ui.Note("Copy seven rows starting with "+VisitWeek.Day(0)+". Select the weekday, total visits and school visits. Omit headings and thousands separators."));
            pane.Children.Add(Ui.Note("Only the pasted values are used. This copy does not track changes in the workbook."));
            pane.Children.Add(text);pane.Children.Add(status);
            pane.Children.Add(new WrapPanel{Children={show,cancel}});
            text.TextChanged+=delegate{status.Text="";};
            show.Click+=delegate{
                VisitWeek source;
                try{source=VisitReport.Read(text.Text);}
                catch(FormatException problem){status.Text=problem.Message;text.Focus();return;}
                var page=Sheet("Pasted visits");page.Owner=entry;
                ShowWeek(page,source,false);
            };
            entry.Loaded+=delegate{text.Focus();};
            entry.ShowDialog();
        }
    }
}

sealed partial class VisitPreview {
    void ExportReport(){
        if(stage!=Stage.Added)return;
        var save=new SaveFileDialog{Filter="HTML (*.html)|*.html",DefaultExt=".html",AddExtension=true,
            Title="Save a new chart and caption",OverwritePrompt=false,FileName="Visits.html"};
        if(save.ShowDialog(Window.GetWindow(this))!=true)return;
        try{
            VisitReport.SaveNew(save.FileName,week,Selected,baseline,brief);
            exportStatus.Text="Saved and checked the new file. Undo only changes this window.";
        }catch(Exception){
            exportStatus.Text="Could not verify a new report. Check for a partial file and choose a new name.";
        }
    }
}
