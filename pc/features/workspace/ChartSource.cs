using System;
using System.Globalization;
using System.Text;
using System.Text.RegularExpressions;

// Only accept two series sharing a label column, with adjacent headers and
// values in this worksheet. Construct a new bounded address from the numbers.
// Never evaluate chart formulas, names, links or references from other sheets.
static class ChartSource {
    static int Column(string letters){
        int n=0;
        foreach(char c in letters)n=n*26+c-'A'+1;
        return n;
    }
    static int Number(Group n){return Int32.Parse(n.Value,CultureInfo.InvariantCulture);}
    static GroupCollection Series(string sheet,string expression,int order){
        if(sheet.Length==0 || sheet.Length>31 || expression.Length>1024)throw new FormatException();
        string prefix="(?:"+Regex.Escape(sheet)+"|'"+Regex.Escape(sheet.Replace("'","''"))+"')!";
        const string col=@"\$([A-Z]{1,3})", row=@"\$([1-9][0-9]{0,6})";
        var match=Regex.Match(expression,@"\A=SERIES\("+prefix+col+row+","+prefix+col+row+@":\$\3"+row+","+
            prefix+@"\$\1\$\4:\$\1\$\5,"+order+@"\)\z",RegexOptions.CultureInvariant);
        if(!match.Success)throw new FormatException();
        var g=match.Groups;
        if(Column(g[1].Value)>16384 ||
           Number(g[2])+1!=Number(g[4]) || Number(g[5])>1048576 ||
           Number(g[5])-Number(g[2])<2 || Number(g[5])-Number(g[2])>CountTable.Limit)throw new FormatException();
        return g;
    }
    public static int TotalSeries(string sheet,string first){
        var series=Series(sheet,first,1);
        return Column(series[1].Value)==Column(series[3].Value)+1?1:2;
    }
    public static string Address(string sheet,string first,string second){
        var a=Series(sheet,first,1);var b=Series(sheet,second,2);
        // Plot order can change independently of column order.
        if(Column(a[1].Value)>Column(b[1].Value)){var temp=a;a=b;b=temp;}
        if(Column(a[1].Value)!=Column(a[3].Value)+1 || Column(b[1].Value)!=Column(b[3].Value)+2)
            throw new FormatException();
        for(int i=2;i<=5;i++)if(a[i].Value!=b[i].Value)throw new FormatException();
        return "$"+a[3].Value+"$"+a[2].Value+":$"+b[1].Value+"$"+a[5].Value;
    }
    public static CountTable Counts(object[,] values,object[,] typed,int rows){
        if(rows<3 || rows>CountTable.Limit+1 || values==null || typed==null ||
           values.GetLength(1)!=3 || values.GetLength(0)!=rows ||
           typed.GetLength(1)!=3 || typed.GetLength(0)!=rows)throw new FormatException();
        var text=new StringBuilder();
        for(int i=0;i<rows;i++){
            for(int j=0;j<3;j++){
                var cell=values[values.GetLowerBound(0)+i,values.GetLowerBound(1)+j];
                if(j!=0)text.Append('\t');
                if(i==0 || j==0){
                    var label=cell as string;
                    if(label==null || label.Length>48 || label.Trim()!=label || label.IndexOfAny(new[]{'\t','\n','\r'})>=0)
                        throw new FormatException();
                    text.Append(label);
                }else{
                    if(!(cell is double) || typed[typed.GetLowerBound(0)+i,typed.GetLowerBound(1)+j] is DateTime)
                        throw new FormatException();
                    double n=(double)cell;
                    if(!(n>=0 && n<=Int32.MaxValue && Math.Truncate(n)==n))throw new FormatException();
                    text.Append(((int)n).ToString(CultureInfo.InvariantCulture));
                }
            }
            text.Append('\n');
        }
        return new CountTable(text.ToString());
    }
    public static bool Question(string text){
        return text.Length<=180 && Regex.IsMatch(text,
            @"\A(?:compare (?:.+ )?with .+|what if .+ had no .+|what would .+ look like without .+|why did .+ jump|explain .+|remove .+ from .+|keep half|keep [0-9]{1,3}%)[.?!]?\z",
            RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
    }
}
