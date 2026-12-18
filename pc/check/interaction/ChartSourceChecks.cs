using System;

static partial class Program {
    static void CheckChartSource(){
        const string a="=SERIES('West side'!$AB$5,'West side'!$AA$6:$AA$9,'West side'!$AB$6:$AB$9,1)";
        string b=a.Replace("$AB","$AC").Replace(",1)",",2)");
        Expect(ChartSource.TotalSeries("West side",a)==1 && ChartSource.TotalSeries("West side",b.Replace(",2)",",1)"))==2);
        Expect(ChartSource.Address("West side",a,b)=="$AA$5:$AC$9");
        Expect(ChartSource.Address("Data",a.Replace("'West side'","Data"),b.Replace("'West side'","Data"))=="$AA$5:$AC$9");
        Expect(ChartSource.Address("West side",b.Replace(",2)",",1)"),a.Replace(",1)",",2)"))=="$AA$5:$AC$9");
        foreach(string wrong in new[]{b.Replace("West side","Other"),b.Replace("$AC","$AD"),b.Replace("$9","$8"),
            b.Replace("$6","$7"),b.Replace("'West side'","[Other]Data"),b.Replace("$9","$68"),b+"+1",a,"=1"}){
            try{ChartSource.Address("West side",a,wrong);Expect(false);}catch(FormatException){}
        }
        object[,] data={{"Day","Views","Mobile"},{"Monday",100d,40d},{"Tuesday",200d,125d}};
        var t=ChartSource.Counts(data,data,3);
        Expect(t.Count==2 && t.Scenario(1,0)==75);
        int row,percent;ChartCommand.Intent intent;
        Expect(t.Resolve("what if this had no mobile?",1,out row,out percent,out intent)==null && row==1);
        Expect(t.Resolve("explain this",-1,out row,out percent,out intent)==CountTable.Pick);
        var spiky=new CountTable("Day\tViews\tSpikes\nMonday\t100\t40\nThis\t200\t60");
        Expect(spiky.InitialRow("what if this had no spikes?",0)==0 && spiky.InitialRow("explain the spike",0)==1);
        Expect(spiky.Resolve("explain this",0,out row,out percent,out intent)==null && row==0);
        Expect(spiky.InitialRow("explain  the spike",0)==1);
        Expect(spiky.InitialRow("Wait, keep the numbers. Just explain the spike.",-1)==1);
        var anchor=new BudgetSelection(1,"book","book","day","A1:C3",3,null,0);
        Expect(!anchor.Matches(new BudgetSelection(1,"book","book","day","A1:C3",3,null,1)));
        Expect(!anchor.Matches(new BudgetSelection(1,"book","book","day","A1:C3",3,"chart",0)));
        foreach(var bad in new object[]{1.25,Double.NaN,Double.PositiveInfinity,DateTime.Today,"1",null,-1d}){
            data[1,2]=bad;
            try{ChartSource.Counts(data,data,3);Expect(false);}catch(FormatException){}
        }
        Expect(ChartSource.Question("Compare Saturday with Thursday?") && ChartSource.Question("compare with Friday"));
        Expect(ChartSource.Question("What if Saturday had no school visits?") && !ChartSource.Question("delete all rows"));
    }
}
