using System;
using System.IO;
using System.IO.Packaging;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Xml;

partial class Desktop {
    Task Check_ChartJourney(){
        var page=new Window{Width=Theme.PageWidth,Height=Theme.PageWidth,ShowInTaskbar=false,ShowActivated=false};
        var path=Path.Combine(Path.GetTempPath(),Guid.NewGuid().ToString("N")+".xlsx");
        try{
            var source=CountTable.SampleCounts();
            var view=new VisitPreview(source,"Sample",-1);
            page.Content=new ScrollViewer{Content=view};
            page.Show();
            view.CheckJourney(page,path);
        }finally{
            page.Close();
            if(File.Exists(path))File.Delete(path);
        }
        return Task.FromResult(0);
    }
}

sealed partial class VisitPreview {
    public void CheckJourney(Window page,string path){
        var snapshot=data.Rows();
        AddRequests(page);
        bool stale=true;
        AddConversation(page,delegate(Window owner,string input,string syntax,string context,Func<string,bool> valid){
            if(!context.Contains(snapshot) || !context.Contains(data.Name(5)) || valid("save chart copy"))
                throw new Exception("Unexpected model context or permission");
            string next=QuestionWords.Preview("TRY keep half",valid);
            if(stale)day.SelectedIndex=4;
            return next;
        });
        string current=snapshot;
        var actions=CopyControls(page,stop=>{
            if(current==null)throw new InvalidOperationException();
            return Task.FromResult(data.SameAs(new CountTable(current)));
        },()=>path);
        Action<Button> press=b=>b.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        string question="what if "+data.Name(5)+" had no "+data.Part+"?";
        Interpret(question);
        if(Selected!=5 || stage!=Stage.Compare || !report.Text.Contains(1700.ToString("N0")))
            throw new Exception("Missing alternative");
        var ask=requests.Children.OfType<Button>().Single();
        press(ask);
        if(Selected!=4 || stage!=Stage.Source)throw new Exception("Applied a stale reply");
        if(trial.Report!="")throw new Exception("Unexpected timing collection");
        press(beginTrial);
        Interpret(question);
        Interpret("explain "+data.Name(3));
        if(!trial.Report.Contains("Correct"))throw new Exception("Missing redirected correction");
        stale=false;
        Interpret(question);press(ask);
        if(share.Value!=50 || !report.Text.Contains(2080.ToString("N0")))throw new Exception("Lost the model preview");
        phrase.Text="Wait. Keep the numbers. Just explain the spike.";
        press(applyRequest);
        string approved=caption.Text;
        if(stage!=Stage.Draft || control.Visibility==Visibility.Visible ||
            !approved.Contains("+840") || !approved.Contains("+760") || File.Exists(path))
            throw new Exception("Missing correction");
        press(accept);
        if(stage!=Stage.Added || File.Exists(path))throw new Exception("Caption approval wrote a file");
        current=null;
        press(actions.Item1);
        if(File.Exists(path) || !trial.Report.Contains("SourceRejected"))throw new Exception("Missing source rejection");
        current=snapshot.Replace("2460","2459");
        press(actions.Item1);
        if(File.Exists(path) || !actions.Item1.IsEnabled)throw new Exception("Accepted a changed source");
        if(trial.Report.Split(new[]{"SourceRejected"},StringSplitOptions.None).Length!=3)
            throw new Exception("Expected two source rejections");
        current=snapshot;
        press(actions.Item1);
        BudgetWorkbook.CheckJourneyFile(path,data,approved);
        if(actions.Item2.Visibility!=Visibility.Visible)throw new Exception("Missing verified undo");
        press(actions.Item2);
        BudgetWorkbook.CheckJourneyFile(path,data,null);
        press(undo);
        press(endTrial);
        if(!log.Text.Contains("Correct") || !log.Text.Contains("SourceRejected") || !log.Text.Contains("UndoVerified") ||
            log.Text.Contains(data.Name(5)) || log.Text.Contains(question))throw new Exception("Incorrect timing record");
        press(clearTrial);
        if(log.Text!="" || trial.Running)throw new Exception("Retained timings");
        if(stage!=Stage.Source || data.Rows()!=snapshot || caption.Text!="")throw new Exception("Source was changed");
    }
}

static partial class BudgetWorkbook {
    public static void CheckJourneyFile(string path,CountTable data,string caption){
        using(var file=Package.Open(path,FileMode.Open,FileAccess.Read)){
            var doc=ReadXml(file.GetPart(new Uri("/xl/worksheets/sheet1.xml",UriKind.Relative)));
            var cells=doc.GetElementsByTagName("c",Main).Cast<XmlElement>().ToDictionary(e=>e.GetAttribute("r"),e=>e.InnerText);
            if(cells.ContainsKey("E18")!=(caption!=null) || (caption!=null && cells["E18"]!=Literal(caption)))
                throw new Exception("Incorrect saved caption");
            for(int i=0;i<data.Count;i++){
                string row=(i+2).ToString();
                if(cells["A"+row]!=data.Name(i) || cells["B"+row]!=data.Total(i).ToString() || cells["C"+row]!=data.PartOf(i).ToString())
                    throw new Exception("Saved scenario values");
            }
        }
    }
}
