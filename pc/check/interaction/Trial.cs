using System;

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
        Expect(report==trial.Report && report.Contains("\tCorrect\r\n") && report.Contains("\tFileVerified\r\n"));
        trial.Clear();
        Expect(trial.Report=="");
        trial.Start();
        for(int i=0;i<300;i++)trial.Mark(ChartTrial.Event.Compare);
        Expect(!trial.Running && trial.Report.EndsWith("\tLimit\r\n"));
    }
}
