using System;
using System.Text.Json;

static partial class Program {
    static void CheckTrial(){
        var trial=new ChartTrial();
        trial.Mark(ChartTrial.Event.Compare);
        Expect(!trial.Running && trial.Report=="");
        trial.Start();
        trial.Mark(ChartTrial.Event.Compare);
        trial.Mark(ChartTrial.Event.Correct);
        trial.Mark(ChartTrial.Event.Propose);
        trial.Mark(ChartTrial.Event.FileVerified);
        trial.Stop();
        string report=trial.Report;
        trial.Mark(ChartTrial.Event.UndoVerified);
        Expect(report==trial.Report && report.Contains("\"Correct\"") && report.Contains("\"FileVerified\""));
        trial.Clear();
        Expect(trial.Report=="");
        trial.Start();
        for(int i=0;i<300;i++)trial.Mark(ChartTrial.Event.Compare);
        Expect(!trial.Running && trial.Report.EndsWith("\"Limit\"}\r\n"));
        var lines=trial.Report.Split(new[]{'\n'},StringSplitOptions.RemoveEmptyEntries);
        Expect(lines.Length==256);
        foreach(string line in lines){
            using(var doc=JsonDocument.Parse(line)){
                var root=doc.RootElement;
                Expect(root.GetProperty("elapsed_ms").GetInt64()>=0);
                Expect(Enum.IsDefined(typeof(ChartTrial.Event),root.GetProperty("event").GetString()));
            }
        }
    }
}
