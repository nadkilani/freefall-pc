using System;

static partial class Program {
    static void CheckSelection(){
        var range=new BudgetSelection(7,"a/book","book","Plan","$A$1:$B$2",2);
        Expect(range.Matches(new BudgetSelection(7,"a/book","book","Plan","$A$1:$B$2",2)));
        Expect(!range.Matches(new BudgetSelection(8,"a/book","book","Plan","$A$1:$B$2",2)));
        Expect(!range.Matches(new BudgetSelection(7,"b/book","book","Plan","$A$1:$B$2",2)));
        Expect(!range.Matches(new BudgetSelection(7,"a/book","book","Other","$A$1:$B$2",2)));
        Expect(!range.Matches(new BudgetSelection(7,"a/book","book","Plan","$A$2:$B$3",2)));
        try{new BudgetSelection(7,"a/book","book","Plan\u202E","A1:B2",2);Expect(false);}catch(FormatException){}
        var data=(object[,])Array.CreateInstance(typeof(object),new[]{2,2},new[]{1,1});
        data[1,1]="Travel";data[1,2]=12.09d;
        data[2,1]="Rent";data[2,2]=999999999.99d;
        range.Read(data,data);
        Expect(range.Plan.Start==1000000012.08m);
        var formatted=(object[,])data.Clone();formatted[2,2]=DateTime.Today;
        try{range.Read(data,formatted);Expect(false);}catch(FormatException){}
        foreach(object bad in new object[]{null,Double.NaN,Double.PositiveInfinity,-1d,1.234d,1000000000d,"30"}){
            data[2,2]=bad;
            try{range.Read(data,data);Expect(false);}catch(FormatException){}
        }
        data[2,2]=1d;data[1,1]="a\t1\nb";
        try{range.Read(data,data);Expect(false);}catch(FormatException){}
        Expect(range.Plan.Start==1000000012.08m);
    }
}
