using System;

static partial class Program {
    static void CheckBudget(){
        var b=new BudgetPlan(BudgetPlan.Sample);
        Expect(!b.Changed && b.Start==3000);
        Expect(b.TryRequest("What if we cut travel by 10%?")==null && b.Total==2940);
        Expect(b.TryRequest("cut TRAVEL by 10%")==null && b.Total==2940);
        Expect(b.TryRequest("set Software to 170.25")==null && b.Total==2910.25m);
        b.Select(1);
        Expect(b.TryRequest("total 2800")==null && b.Amount(1)==429.75m && b.Total==2800);
        string rows=b.Render();
        foreach(string bad in new[]{"cut travel by 101%","total 99","total 99999999999","raise trav by 9%",
            "set rent to -1","set rent to 1.234","cut travel by 10% and send it","set travel to 1,000"}){
            Expect(b.TryRequest(bad)!=null && b.Render()==rows && b.Selected==1);
        }
        b.Undo();Expect(b.Amount(1)==540);
        b.Undo();Expect(b.Amount(3)==200);
        b.Undo();Expect(!b.Changed && !b.CanUndo);
        const string raw="One\t 0.05  \r\nTwo\t010\r\n";
        b=new BudgetPlan(raw);
        Expect(b.Scaled(50)==.03m);
        b.Set(0,b.Scaled(50));Expect(b.Render()==raw.Replace("0.05","0.03"));
        b.Reset();Expect(b.Render()==raw && !b.CanUndo);
        foreach(string bad in new[]{"","a\t1","a\t1\nA\t5","a\t1\nb\t=100","a\t1\n@x\t2","a\t1\nb\t1\t3",
            "a\t1\n\tb","a\t1\nb\t1000000000","a\t1\nb\tNaN","a\t1\nb\t2\n\n"}){
            try{new BudgetPlan(bad);Expect(false);}catch(FormatException){}
        }
    }
}
