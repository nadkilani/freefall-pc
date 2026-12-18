using System;

static partial class Program {
    static void CheckBudget(){
        var b=new BudgetPlan(BudgetPlan.Sample);
        Expect(!b.Changed && b.Start==3000);
        const string goal="Get to 2700 without changing rent?";
        Expect(BudgetPlan.Accepts(goal) && b.TryRequest(goal)==null);
        Expect(b.Total==2700 && b.Amount(0)==1800 && b.Amount(1)==450 && b.Amount(2)==300 && b.Amount(3)==150);
        b.Undo();
        Expect(!b.Changed && !b.CanUndo);
        b.Set(0,1700);b.Set(1,300);
        string prior=b.Render();
        Expect(b.TryRequest("get to 2150 without changing Rent")==null && b.Amount(0)==1700 &&
            b.Amount(1)==150 && b.Amount(2)==200 && b.Amount(3)==100);
        string split=b.Render();
        foreach(string bad in new[]{"get to 2000 without changing Ren","get to 1699.99 without changing rent",
            "get to 2700 without changing rent and save","get to 2000.001 without changing rent",
            "get to 99999999999 without changing rent"})
            Expect(b.TryRequest(bad)!=null && b.Render()==split && b.Selected==1);
        Expect(b.TryRequest("get to 2150 without changing rent")==null);
        b.Set(1,165,true);
        b.Undo();Expect(b.Render()==split);
        b.Undo();Expect(b.Render()==prior && b.Selected==1);
        b.Undo();Expect(b.Amount(1)==600 && b.Amount(0)==1700);
        b.Reset();
        var tiny=new BudgetPlan("Fixed\t0.10\nFirst\t1\nSecond\t1\nThird\t2\nEmpty\t0");
        Expect(tiny.TryRequest("get to 0.12 without changing fixed")==null &&
            tiny.Amount(1)==.01m && tiny.Amount(2)==0 && tiny.Amount(3)==.01m && tiny.Amount(4)==0);
        Expect(tiny.TryRequest("get to 0.10 without changing fixed")==null && tiny.Total==.10m);
        Expect(tiny.TryRequest("get to 0.11 without changing fixed")!=null && tiny.Total==.10m);
        tiny.Undo();Expect(tiny.Total==.12m);
        var edge=new BudgetPlan("A\t1\nB\t999999999.99\nC\t999999999.99");
        Expect(edge.TryRequest("get to 2000000000.99 without changing a")!=null && !edge.CanUndo);
        Expect(edge.TryRequest("get to 2000000000.97 without changing a")==null &&
            edge.Amount(1)==BudgetPlan.Maximum && edge.Amount(2)==BudgetPlan.Maximum-.01m);
        var unclear=new BudgetPlan("Rent\t1\nRent?\t2");
        Expect(unclear.TryRequest("get to 4 without changing Rent?")!=null && !unclear.CanUndo);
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
