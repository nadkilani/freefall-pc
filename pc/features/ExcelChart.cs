using System;
using System.Diagnostics;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;

// A local, explicitly confirmed Excel operation. The source is read once.
// Excel objects stay on one STA thread and all writes target a new workbook.
partial class Desktop {
    CancellationTokenSource chartCancel;
    void Init_ExcelChart(){
        AppClosing+=delegate{if(chartCancel!=null)chartCancel.Cancel();};
    }
    static bool ExcelChartWords(string task){
        return Regex.IsMatch(task.Trim(),@"\A(?:please )?sort (?:this|the) (?:spreadsheet|sheet|table|selection)(?: (?:descending|largest to smallest))?,? and (?:create|make|add) a (?:column )?chart[.!?]?\z",
            RegexOptions.CultureInvariant|RegexOptions.IgnoreCase);
    }
    const string ChartSelection="In Excel, select two columns including the header row. Put labels on the left and numbers on the right. Select 2 to 1,000 data rows without hidden cells or formulas.";
    async Task ExcelChart(RunPlan plan){
        if(plan.Mode<2){Add("Issue","Choose Background or Drive to make a new workbook.");return;}
        if(!ExcelTarget(plan.Identity)){Add("Issue","Choose the running Excel app with your selection.");return;}
        reviewing=true;
        try{
            if(!ApproveTask("Sort and chart a copy?",plan.Scope,
                "Read the selected two columns in Excel, including rows outside the viewport. Sort by the second column, largest first, and create a column chart in a new unsaved workbook. The original stays unchanged. Nothing is sent to a model.",
                "Create copy"))return;
            if(closing || Scope.SelectedIndex<0 || identities[Scope.SelectedIndex]!=plan.Identity ||
               mode!=plan.Mode || !ExcelTarget(plan.Identity))return;
            lastError=answer=response="";
            Prompt.Clear();
            Add("Request",plan.Task);
            Status.Text="Reading the Excel selection…";
            var result=new TaskCompletionSource<string>();
            var cancel=chartCancel=new CancellationTokenSource();
            var thread=new Thread(delegate(){
                try{result.TrySetResult(ChartWorkbook(plan.Identity,cancel.Token));}
                catch(Exception){result.TrySetResult("Excel couldn't finish. Close any open Excel dialogs and check for a new workbook before trying again.");}
            });
            thread.IsBackground=true;
            thread.SetApartmentState(ApartmentState.STA);
            thread.Start();
            if(await Task.WhenAny(result.Task,Task.Delay(12000))!=result.Task){
                cancel.Cancel();
                Add("Issue","Excel didn't respond. Check for an unfinished copy before trying again.");
            }else if(cancel.IsCancellationRequested){
                Add("Issue","Stopped. Check Excel for a partial copy. The source was left unchanged.");
            }else{
                string message=await result.Task;
                Add(message.StartsWith("Created ")? "Jump Master":"Issue",message);
            }
            Status.Text="Local commands";
        }finally{chartCancel=null;reviewing=false;UpdateFloat();}
    }

    static bool ExcelTarget(string identity){
        try{
            using(var p=Process.GetProcessById(Int32.Parse(identity.Split('-')[0]))){
                return String.Equals(p.ProcessName,"EXCEL",StringComparison.OrdinalIgnoreCase) &&
                    identity==p.Id+"-"+p.StartTime.ToFileTimeUtc();
            }
        }catch(Exception){return false;}
    }

    static bool ChartLabel(object value){
        string s=value as string;
        if(String.IsNullOrWhiteSpace(s) || s.Length>128 || s.Any(Char.IsControl))return false;
        return "=+-@".IndexOf(s.TrimStart()[0])<0;
    }
    static object[,] ChartData(object[,] values){
        if(values==null || values.GetLength(1)!=2 || values.GetLength(0)<3 || values.GetLength(0)>1001)return null;
        int row=values.GetLowerBound(0), col=values.GetLowerBound(1), n=values.GetLength(0);
        if(!ChartLabel(values[row,col]) || !ChartLabel(values[row,col+1]))return null;
        for(int i=row+1;i<row+n;i++){
            if(!ChartLabel(values[i,col]) || !(values[i,col+1] is double))return null;
            double number=(double)values[i,col+1];
            if(Double.IsNaN(number) || Double.IsInfinity(number))return null;
        }
        var copy=new object[n,2];
        copy[0,0]=values[row,col];copy[0,1]=values[row,col+1];
        int dest=1;
        foreach(int i in Enumerable.Range(row+1,n-1).OrderByDescending(i=>(double)values[i,col+1])){
            copy[dest,0]=values[i,col];copy[dest++,1]=values[i,col+1];
        }
        return copy;
    }
    static string ChartWorkbook(string identity,CancellationToken token){
        const string wrong="Choose the running Excel app with your selection. If several instances are open, Jump Master needs the active one.";
        dynamic excel=Marshal.GetActiveObject("Excel.Application");
        if(!excel.Visible || !excel.Ready || excel.ActiveWindow==null)return wrong;
        int pid=Overlay.ProcessOf(new IntPtr((int)excel.ActiveWindow.Hwnd));
        if(!identity.StartsWith(pid+"-",StringComparison.Ordinal) || !ExcelTarget(identity))return wrong;
        dynamic source=excel.Selection;
        if(source.Areas.Count!=1 || source.Columns.Count!=2 || source.Rows.Count<3 || source.Rows.Count>1001 ||
           !Object.Equals((object)source.EntireRow.Hidden,false) || !Object.Equals((object)source.EntireColumn.Hidden,false) ||
           !Object.Equals((object)source.HasFormula,false) || !Object.Equals((object)source.MergeCells,false))return ChartSelection;
        object[,] data=ChartData((object[,])source.Value2);
        if(data==null)return ChartSelection;
        int rows=data.GetLength(0);
        token.ThrowIfCancellationRequested();
        dynamic book=excel.Workbooks.Add(-4167);  // xlWBATWorksheet
        token.ThrowIfCancellationRequested();
        dynamic sheet=book.Worksheets[1];
        dynamic table=sheet.Range["A1","B"+rows];
        sheet.Range["A1","A"+rows].NumberFormat="@";
        sheet.Range["B1"].NumberFormat="@";
        token.ThrowIfCancellationRequested();
        table.Value2=data;
        token.ThrowIfCancellationRequested();
        sheet.Range["A1","B1"].Font.Bold=true;
        table.Columns.AutoFit();
        token.ThrowIfCancellationRequested();
        dynamic chart=sheet.ChartObjects().Add((double)table.Width+25d,15d,515d,315d).Chart;
        token.ThrowIfCancellationRequested();
        chart.ChartType=51;  // xlColumnClustered
        chart.SetSourceData(table,2);  // xlColumns
        token.ThrowIfCancellationRequested();
        chart.HasLegend=false;
        chart.HasTitle=true;
        chart.ChartTitle.Text=(string)data[0,1];
        token.ThrowIfCancellationRequested();
        if(rows<=26)chart.SeriesCollection(1).ApplyDataLabels();
        if(chart.SeriesCollection().Count!=1 || chart.SeriesCollection(1).Points().Count!=rows-1)
            return "Excel created a copy but the chart could not be verified. Check the workbook.";
        return "Created a sorted copy of "+(rows-1)+" rows and a column chart in a new Excel workbook. Save it to keep it.";
    }

    Task Check_ExcelChart(){
        object[,] input={{"City","Orders"},{"Denver",172d},{"Austin",210d},{"Miami",172d}};
        var sorted=ChartData(input);
        if(sorted==null || (string)sorted[1,0]!="Austin" || (string)sorted[2,0]!="Denver" ||
           (string)input[1,0]!="Denver" || !ExcelChartWords("Sort this spreadsheet and create a chart.") ||
           ExcelChartWords("Don't sort this spreadsheet and create a chart") ||
           ExcelChartWords("Sort this spreadsheet and create a chart and send it"))throw new Exception("Excel recipe");
        input[1,0]=" =1+1";
        if(ChartData(input)!=null)throw new Exception("Formula-like label");
        return Task.FromResult(0);
    }
}
