using System.Diagnostics;
using System.Globalization;
using System.Text;

// The caller can supply only an event. No labels, questions, amounts,
// filenames, user IDs, wall clock or audio enter the record.
sealed class ChartTrial {
    public enum Event { Start, Compare, Correct, Propose, Accept, Return, FileVerified, SourceRejected, UndoVerified, Stop, Limit }
    readonly Stopwatch elapsed=new Stopwatch();
    readonly StringBuilder report=new StringBuilder();
    int count;
    public bool Running {get{return elapsed.IsRunning;}}
    public string Report {get{return report.ToString();}}
    public void Start(){
        Clear();
        elapsed.Start();
        Mark(Event.Start);
    }
    public void Mark(Event step){
        if(!Running)return;
        if(++count>=256){step=Event.Limit;elapsed.Stop();}
        report.Append("{\"elapsed_ms\":").Append(elapsed.ElapsedMilliseconds.ToString(CultureInfo.InvariantCulture))
            .Append(",\"event\":\"").Append(step).Append("\"}\r\n");
    }
    public void Stop(){Mark(Event.Stop);elapsed.Stop();}
    public void Clear(){elapsed.Reset();report.Clear();count=0;}
}
