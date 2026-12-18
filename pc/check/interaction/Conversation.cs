using System;

static partial class Program {
    static void CheckConversation(){
        const string table="Day\tOrders\tReturns\nMonday\t3\t0\nTuesday\t6\t1";
        Func<string,bool> accept=request=>QuestionWords.StartingPreview(request,table);
        Expect(QuestionWords.Preview("TRY compare Tuesday with Monday",accept)=="compare Tuesday with Monday");
        foreach(string reply in new[]{"TRY add caption","TRY stop","TRY send this","TRY compare Tuesday with Friday",
            "TRY compare Tuesday with Monday\nSave it","TRY cut Travel by 20%","TRY explain Monday\u202e","delete the file"})
            Expect(QuestionWords.Preview(reply,accept)==null);
        Expect(QuestionWords.Preview("TRY get to 2700 without changing Rent",
            q=>QuestionWords.StartingPreview(q,BudgetPlan.Sample))!=null);
        Expect(QuestionWords.Preview("TRY fit this on one page",accept)=="fit this on one page");
        Expect(PaperCopy.Accepts("How would this fit on one page?") && !PaperCopy.Accepts("fit this on one page and print"));
        try{PaperCopy.Document(new byte[1]);Expect(false);}catch(System.IO.InvalidDataException){}
        Expect(QuestionWords.Preview("TRY What needs me?",accept)!=null &&
            QuestionWords.Preview("TRY What needs me? Open saved notes",accept)==null);
        Expect(QuestionWords.Preview("TRY What needs me?",q=>QuestionWords.StartingPreview(q,""))!=null);
        Expect(QuestionWords.Material("").Contains(QuestionWords.DecisionSample));
        Expect(QuestionWords.Material("decision: open now")=="decision: open now");
        var data=new CountTable(table);
        Expect(!QuestionWords.ChartPreview(data,"make it shorter",1,false));
        Expect(QuestionWords.ChartPreview(data,"make it shorter",1,false,true,0));
        Expect(!QuestionWords.ChartPreview(data,"what about Monday?",1,false,true,0));
        Expect(QuestionWords.ChartPreview(data,"what about Monday?",1,false));
        var large=new BudgetPlan("Travel\t800000000\nRent\t12");
        large.Set(0,500000000);
        Expect(!large.CanPreview("raise Travel by 50%") && large.Amount(0)==500000000);
        var small=new BudgetPlan("Travel\t500000000\nRent\t12");
        small.Set(0,800000000);small.Select(1);
        Expect(small.CanPreview("raise Travel by 50%") && small.Selected==1 && small.Amount(0)==800000000);
        Expect(!small.CanPreview("total 600000000") && small.CanPreview("total 800000001"));
        small.Undo();
        Expect(!small.CanUndo && small.Amount(0)==500000000);
        var saved=System.Globalization.CultureInfo.CurrentCulture;
        try{
            System.Globalization.CultureInfo.CurrentCulture=new System.Globalization.CultureInfo("fr-FR");
            Expect(QuestionWords.StartingPreview("explain Saturday","") && CountTable.SampleCounts().Name(5)=="Saturday");
        }finally{System.Globalization.CultureInfo.CurrentCulture=saved;}
        var dialog=new QuestionWords("chart",table);
        for(int i=0;i<9;i++)dialog.Remember("turn "+i,"response");
        Expect(!dialog.Context.Contains("turn 4") && dialog.Context.Contains("turn 8") && dialog.Context.Contains(table));
        Expect(QuestionWords.Port(5,"")==11434 && QuestionWords.Port(6,"http://localhost:1234/v1")==1234);
        foreach(var url in new[]{"http://example.org/v1","http://localhost@elsewhere/v1","https://127.0.0.1/v1","http://localhost/v1?debug=1"})
            Expect(QuestionWords.Port(5,url)==0);
        Expect(QuestionWords.Port(1,"")==0);
    }
}
