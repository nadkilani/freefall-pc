using System;

static partial class Program {
    static void CheckQuantities(){
        const string text="2026-09-02 at 08:00. Sold 120 tickets at 18.50 each. Reserved 120.";
        var tool=new QuantityTool(text);
        Expect(tool.Names.Length==3 && tool.Names[0]!=tool.Names[2]);
        Expect(tool.Parse("calculate #1 * #2 with #1 = 150"));
        Expect(tool.Equation(false)=="120 × 18.5 = 2220" && tool.Equation(true)=="150 × 18.5 = 2775");
        Expect(tool.Parse("calculate #3 / #2 with #2 = 0") && tool.Equation(true).Contains("undefined"));
        Expect(tool.Parse("calculate #3 - #1") && tool.Equation(true)=="120 − 120 = 0");
        Func<string,bool> valid=q=>QuestionWords.StartingPreview(q,text);
        foreach(string q in new[]{"calculate #0 * #2","calculate #1 + #4","calculate #1 * #1",
            "calculate #1 / #2 with #3 = 5","calculate #1 - #2 then save","calculate #1 / #2 with #2 = 1e3"})
            Expect(QuestionWords.Preview("TRY "+q,valid)==null);
        Expect(QuestionWords.Preview("TRY calculate #2 + #1",valid)!=null);
        Expect(new QuantityTool("v2.4 2/7 -3 12% 1,250 1.5.7 1234567890 2x").Names.Length==0);
        Expect(new QuantityTool("3 4").Parse("Explore numbers"));
        Expect(QuestionWords.StartingPreview("calculate #1 * #2 with #1 = 150",""));
        Expect(!QuestionWords.StartingPreview("calculate #1 * #3",""));
        var free=new QuantityTool("0 tickets at 18 each");
        Expect(free.Parse("Explore numbers") && free.Set("5","18.025") && free.Equation(true)=="5 × 18.025 = 90.125");
        foreach(var invalid in new[]{"-1","five","1,000","1000000000","0.00001","9\n"})
            Expect(!free.Set("0",invalid) && free.A==5 && free.B==18.025m);
    }
}
