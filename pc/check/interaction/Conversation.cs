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
        var dialog=new QuestionWords("chart",table);
        for(int i=0;i<9;i++)dialog.Remember("turn "+i,"response");
        Expect(!dialog.Context.Contains("turn 4") && dialog.Context.Contains("turn 8") && dialog.Context.Contains(table));
        Expect(QuestionWords.Port(5,"")==11434 && QuestionWords.Port(6,"http://localhost:1234/v1")==1234);
        foreach(var url in new[]{"http://example.org/v1","http://localhost@elsewhere/v1","https://127.0.0.1/v1","http://localhost/v1?debug=1"})
            Expect(QuestionWords.Port(5,url)==0);
        Expect(QuestionWords.Port(1,"")==0);
    }
}
