using System;
using System.IO;

static partial class Program {
    static void CheckReport(){
        const string valid="Mon\t1024\t893\r\nTue\t22\t8\r\nWed\t0\t0\r\nThu\t5\t0\r\nFri\t2\t1\r\nSat\t9\t7\r\nSun\t8\t3\r\n";
        var week=VisitReport.Read(valid);
        foreach(string bad in new[]{valid.Replace("Mon","Tue"),valid.Replace("893","1025"),valid.Replace("893","-1"),
            valid.Replace("893","=5"),valid.Replace("893","<script>"),valid.Replace("893","8.1"),valid+valid,""})
            try{VisitReport.Read(bad);Expect(false);}catch(FormatException){}
        string path=Path.Combine(Environment.CurrentDirectory,"visits.html");
        VisitReport.SaveNew(path,week,5);
        string saved=File.ReadAllText(path);
        Expect(saved==VisitReport.Render(week,5) && saved.Contains(week.Caption(5)));
        string pair=Path.Combine(Environment.CurrentDirectory,"pair.html");
        VisitReport.SaveNew(pair,week,5,1);
        string report=File.ReadAllText(pair);
        Expect(report.Contains(new CountTable(week).Caption(5,1)) && !report.Contains(week.Caption(5)));
        string brief=Path.Combine(Environment.CurrentDirectory,"short.html");
        VisitReport.SaveNew(brief,week,5,1,true);
        string shortReport=System.Net.WebUtility.HtmlDecode(File.ReadAllText(brief));
        Expect(shortReport.Contains(new CountTable(week).Caption(5,1,true)) && !shortReport.Contains(week.Caption(5)));
        Expect(saved.Contains("1,024") && !saved.Contains("893") && !saved.Contains("<script"));
        try{VisitReport.SaveNew(path,week,0);Expect(false);}catch(IOException){}
        Expect(File.ReadAllText(path)==saved);
        try{VisitReport.SaveNew(path+".exe",week,0);Expect(false);}catch(IOException){}
    }
}
