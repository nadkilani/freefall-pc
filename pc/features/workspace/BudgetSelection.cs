using System;
using System.Globalization;
using System.Linq;
using System.Text;

// Only values and source coordinates cross the Excel thread boundary.
sealed class BudgetSelection {
    public readonly int Window;
    public readonly int ActiveRow;
    readonly string chart;
    public string ChartName {get{return chart;}}
    public CountTable Counts {get;private set;}
    readonly string path,sheet,address;
    readonly int rows;
    public readonly string Description;
    public BudgetPlan Plan;
    public BudgetSelection(int hwnd,string fullName,string bookName,string tab,string cells,int count,string chartName=null,int activeRow=-1){
        if(hwnd==0 || String.IsNullOrEmpty(fullName) || count<2 || count>BudgetPlan.Limit ||
           new[]{bookName,tab,cells,chartName??"range"}.Any(s=>String.IsNullOrWhiteSpace(s) || s.Length>255 ||
               s.Any(c=>Char.IsControl(c) || Char.GetUnicodeCategory(c)==UnicodeCategory.Format ||
                 c=='\u2028' || c=='\u2029')))throw new FormatException();
        Window=hwnd;chart=chartName;ActiveRow=activeRow;path=fullName;sheet=tab;address=cells;rows=count;
        Description=(chart==null?"":chart+" · ")+bookName+"\n"+tab+" · "+cells+" · "+count+" rows";
    }
    public bool Matches(BudgetSelection other){
        return other!=null && Window==other.Window && chart==other.chart && ActiveRow==other.ActiveRow && path==other.path && sheet==other.sheet &&
            address==other.address && rows==other.rows && Description==other.Description;
    }
    public void ReadCounts(object[,] values,object[,] typed){
        Counts=ChartSource.Counts(values,typed,rows);
    }
    public void Read(object[,] values,object[,] formatted){
        if(!Shape(values) || !Shape(formatted))throw new FormatException();
        int r=values.GetLowerBound(0),c=values.GetLowerBound(1);
        var text=new StringBuilder();
        for(int i=0;i<rows;i++){
            var label=values[r+i,c] as string;
            object amount=values[r+i,c+1];
            if(label==null || label.Length>64 || label.Any(Char.IsControl) || !(amount is double) ||
               formatted[formatted.GetLowerBound(0)+i,formatted.GetLowerBound(1)+1] is DateTime)
                throw new FormatException();
            double n=(double)amount;
            if(!(n>=0 && n<1000000000))throw new FormatException();
            string number=n.ToString("0.00",CultureInfo.InvariantCulture);
            if(Double.Parse(number,CultureInfo.InvariantCulture)!=n)throw new FormatException();
            if(i!=0)text.Append('\n');
            text.Append(label).Append('\t').Append(number);
        }
        Plan=new BudgetPlan(text.ToString());
    }
    bool Shape(object[,] values){
        return values!=null && values.GetLength(0)==rows && values.GetLength(1)==2;
    }
}
