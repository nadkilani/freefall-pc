using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;

// Task report (#45): after a task finishes or fails, the home screen shows its
// timing on one fact line and offers "Save report". The report comes from the
// worker (pc/freefall_pc/features/task_report.py) and stays in memory. It is
// written only when the person saves it, to the place they pick, and is the
// exact text the preview shows. By default it leaves out the task, typed text,
// key names, labels and window titles; a check box adds the task and the
// steps in full. Screenshots are never in it. Nothing is uploaded.
partial class Desktop {
    string reportText, reportDetailed;
    TextBlock reportFacts;
    FrameworkElement reportCard;

    void Init_TaskReport(){
        reportFacts=Ui.FactLine();
        var row=new DockPanel();
        var save=Ui.Plain("Save report","Save a report of this task",delegate{SaveReport();});save.Padding=Theme.LinkPad;
        DockPanel.SetDock(save,Dock.Right);row.Children.Add(save);row.Children.Add(reportFacts);
        reportCard=Ui.Card(row);reportCard.Visibility=Visibility.Collapsed;
        AddDashboardCard(450,delegate{return reportCard;});

        On("task_report",e=>{
            object uncheckedFlag;
            reportUnchecked=e.Data.TryGetValue("result_unchecked",out uncheckedFlag) && true.Equals(uncheckedFlag);
            reportText=Text(e.Data,"report");reportDetailed=Text(e.Data,"detailed");
            reportFacts.Text=Ui.Facts("Screen to model "+Millis(e.Data,"screen_ms"),"model to first step "+Millis(e.Data,"model_ms"),
                "app response "+Millis(e.Data,"app_ms"));
        });
        TaskStarting+=delegate{reportText=reportDetailed=null;ShowReportCard(false);};
        TaskEnded+=r=>ShowReportCard(r.Outcome!="stopped" && reportText!=null);
        SettingsSaved+=delegate{ShowReportCard(false);};
        // The report belongs to the activity above it: when that is cleared, so is the offer.
        ConversationCleared+=delegate{reportText=reportDetailed=null;ShowReportCard(false);};
        HomeReset+=delegate{reportText=reportDetailed=null;ShowReportCard(false);};
        ShowReportCard(false);
    }
    void ShowReportCard(bool on){
        reportCard.Visibility=Show(on);
        Fill(Dashboard,dashboardSlots);
        // No empty gap on the home screen while no block is showing.
        Dashboard.Visibility=Show(Dashboard.Children.OfType<UIElement>().Any(c=>c.Visibility==Visibility.Visible));
    }
    static string Text(Dictionary<string,object> data,string key){
        object v;return data.TryGetValue(key,out v)?v as string:null;
    }
    // "16 ms", or "not known" when the worker measured nothing. Never 0 for unknown.
    static string Millis(Dictionary<string,object> data,string key){
        object v;
        if(!data.TryGetValue(key,out v) || v==null || v is bool)return "not known";
        try{
            double ms=Convert.ToDouble(v,System.Globalization.CultureInfo.InvariantCulture);
            return ms<1?"under 1 ms":Math.Round(ms).ToString("0")+" ms";
        }
        catch(Exception){return "not known";}
    }

    // What the file will hold: the worker's report and this PC's versions.
    string ReportPreview(bool detailed){
        string body=detailed?reportDetailed:reportText;
        if(body==null)return null;
        var exe=System.Diagnostics.FileVersionInfo.GetVersionInfo(typeof(Desktop).Assembly.Location).FileVersion;
        string build="unknown";
        try{
            using(var k=Microsoft.Win32.Registry.LocalMachine.OpenSubKey(@"SOFTWARE\Microsoft\Windows NT\CurrentVersion"))
                if(k!=null && k.GetValue("CurrentBuildNumber") is string)build=(string)k.GetValue("CurrentBuildNumber");
        }catch(Exception){}
        return body+"Jump Master: "+(String.IsNullOrEmpty(exe) || exe=="0.0.0.0"?"unknown":exe)+"\nWindows build: "+build+"\n";
    }
    static void WriteReport(string path,string text){
        File.WriteAllText(path,text,new UTF8Encoding(false));
    }

    // The preview, then the place to save. Nothing is written before Save report and a chosen file.
    void SaveReport(){
        if(reportText==null || Busy)return;
        var dialog=new Window{Title="Save report",Owner=win,ShowInTaskbar=false,WindowStartupLocation=WindowStartupLocation.CenterOwner,
            Width=Theme.DialogWidth,SizeToContent=SizeToContent.Height,ResizeMode=ResizeMode.NoResize,UseLayoutRounding=true};
        Ui.Paint(dialog,Window.BackgroundProperty,Token.Ground);Ui.Paint(dialog,Window.ForegroundProperty,Token.Ink);
        dialog.SetResourceReference(Window.FontFamilyProperty,"FontSans");dialog.FontSize=Theme.SizeBody;
        dialog.SourceInitialized+=delegate{Chrome(dialog);};
        var stack=new StackPanel{Margin=Theme.WindowPad};
        stack.Children.Add(Ui.FactLine("Report of this task","Nothing is saved until you choose a place"));
        var detailed=Ui.Toggle("Include the task, typed text, key names and labels");detailed.Margin=Theme.NoteGap;
        stack.Children.Add(detailed);
        var preview=Ui.TextArea("Report preview",0);
        preview.IsReadOnly=true;preview.IsReadOnlyCaretVisible=true;preview.Height=Theme.MenuMax;preview.Margin=Theme.NoteGap;
        preview.Text=ReportPreview(false);
        detailed.Checked+=delegate{preview.Text=ReportPreview(true);};
        detailed.Unchecked+=delegate{preview.Text=ReportPreview(false);};
        stack.Children.Add(preview);
        var buttons=new StackPanel{Orientation=Orientation.Horizontal,HorizontalAlignment=HorizontalAlignment.Right,Margin=Theme.ActionsRow};
        var cancel=Ui.Secondary("Don't save","Don't save the report",delegate{dialog.DialogResult=false;});
        cancel.IsCancel=true;cancel.IsDefault=true;cancel.Margin=Theme.After;
        var save=Ui.Primary("Save report","Save report",delegate{
            var pick=new Microsoft.Win32.SaveFileDialog{FileName="jump-master-report-"+DateTime.Now.ToString("yyyyMMdd-HHmmss")+".txt",
                DefaultExt=".txt",Filter="Text file|*.txt",AddExtension=true,OverwritePrompt=true};
            if(pick.ShowDialog(dialog)!=true)return;
            try{WriteReport(pick.FileName,preview.Text);dialog.DialogResult=true;}
            catch(Exception x){MessageBox.Show(dialog,"Could not save the report. "+x.Message,"Save report");}
        });
        buttons.Children.Add(cancel);buttons.Children.Add(save);stack.Children.Add(buttons);
        dialog.Content=stack;
        dialog.Loaded+=delegate{cancel.Focus();};
        dialog.ShowDialog();
    }

    async Task Check_TaskReport(){
        const string sentinel="SENTINEL-73519";
        Restore();Back();
        Prompt.Text="Fill in "+sentinel;
        await Run();
        if(!finished || failed)throw new Exception("Demo failed before the report check");
        if(reportText==null || reportCard.Visibility!=Visibility.Visible)throw new Exception("No report after a finished task");
        if(!reportFacts.Text.StartsWith("Screen to model ") || reportFacts.Text.Contains(" 0 ms"))throw new Exception("Bad timing line: "+reportFacts.Text);
        if(!reportFacts.Text.EndsWith("app response not known"))throw new Exception("Unknown app response not said as not known: "+reportFacts.Text);
        string plain=ReportPreview(false), full=ReportPreview(true);
        // "hello from " starts the line the demo model types (src/freefall/providers/fake.py).
        if(plain.Contains(sentinel) || plain.Contains("hello from "))throw new Exception("The default report holds typed text");
        if(!full.Contains(sentinel) || !full.Contains("hello from "))throw new Exception("The detailed report lacks the task or typed text");
        if(!plain.Contains("screen to model ") || !plain.Contains("Model: demo"))throw new Exception("The report lacks timings or the model");
        string path=Path.Combine(Path.GetTempPath(),"jump-master-report-check.txt");
        try{
            WriteReport(path,plain);
            if(File.ReadAllText(path,Encoding.UTF8)!=plain || File.ReadAllBytes(path).Length!=new UTF8Encoding(false).GetByteCount(plain))
                throw new Exception("The saved report differs from the preview");
        }finally{if(File.Exists(path))File.Delete(path);}
        // A stopped task has no report; a new task hides the old one.
        var pending=Run();
        if(reportCard.Visibility==Visibility.Visible)throw new Exception("The old report is still offered during a new task");
        Stop();await pending;
        if(reportCard.Visibility==Visibility.Visible)throw new Exception("A stopped task offers a report");
        await Run();
        if(reportCard.Visibility!=Visibility.Visible)throw new Exception("No report after the second finished task");
        Back();
        if(reportCard.Visibility==Visibility.Visible || reportText!=null)throw new Exception("The report outlived the cleared activity");
    }
}
