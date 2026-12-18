using System;

static partial class Program {
    static void CheckQuestions(){
        const string text="Day\tOrders\tReturns\nFriday\t1620\t0\nSaturday\t2460\t760";
        var t=new CountTable(text);
        int row,percent;ChartCommand.Intent intent;
        Expect(t.Resolve("What if Saturday had no returns?",-1,out row,out percent,out intent)==null && row==1 && t.Scenario(row,percent)==1700);
        Expect(t.Resolve("keep half",1,out row,out percent,out intent)==null && t.Scenario(row,percent)==2080);
        Expect(t.Resolve("keep 25%",1,out row,out percent,out intent)==null && t.Scenario(row,percent)==1890);
        Expect(t.Resolve("Wait, keep the numbers. Just explain the spike.",1,out row,out percent,out intent)==null &&
            intent==ChartCommand.Intent.Explain && t.Caption(row).Contains("+840") && t.Caption(row).Contains("+760"));
        var cities=new CountTable(text.Replace("Saturday","Washington, D.C."));
        Expect(cities.Resolve("explain Washington, D.C.",0,out row,out percent,out intent)==null && row==1);
        Expect(cities.Resolve("What about Washington, D.C.?",0,out row,out percent,out intent)==null && row==1);
        Expect(t.Resolve("what about friDAY?",1,out row,out percent,out intent)==null && row==0);
        Expect(t.Resolve("next row",0,out row,out percent,out intent)==null && row==1);
        Expect(t.Resolve("previous row",1,out row,out percent,out intent)==null && row==0);
        Expect(t.Resolve("previous row",0,out row,out percent,out intent)!=null);
        Expect(t.Resolve("next row",-1,out row,out percent,out intent)==CountTable.Pick);
        foreach(var s in new[]{"what about Fri","what about Friday and save","next row","previous row and save",
            "remove  school visits","remove school, visits","keep 101%","remove school visits","remove returns from Fri","explain Saturday and save","explain Sunday"})
            Expect(t.Resolve(s,1,out row,out percent,out intent)!=null);
        Expect(t.Resolve("keep half",-1,out row,out percent,out intent)==CountTable.Pick);
        Expect(t.SameAs(new CountTable(text)) && !t.SameAs(new CountTable(text.Replace("760","759"))));
        Expect(new CountTable(text.Replace("1620","2460")).Peak()==-1);
        foreach(var bad in new[]{text.Replace("Saturday","FRIDAY"),text.Replace("760","2461"),text.Replace("760","-1"),
            text.Replace("760","7.1"),text.Replace("Returns","Orders"),text.Replace("Friday","=A2"),text.Replace("760","1\t2")}){
            try{new CountTable(bad);Expect(false);}catch(FormatException){}
        }
    }
}
