using System;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;

partial class Desktop {
    CancellationTokenSource previewCancel;
    Window previewWindow;
    void Init_ExcelBudget(){
        AppClosing+=delegate{if(previewCancel!=null)previewCancel.Cancel();};
    }
    bool BudgetTarget(RunPlan plan,bool starting=true){
        int i=Scope.SelectedIndex;
        return !closing && !live && !Demo && cfg.Vendor==7 && mode==plan.Mode && i>=0 &&
            (!starting || Prompt.Text.Trim()==plan.Task) && i<identities.Count && identities[i]==plan.Identity && !IsHidden("EXCEL") && ExcelTarget(plan.Identity);
    }
    async Task ExcelBudget(RunPlan plan){
        if(plan.Mode<1 || !BudgetTarget(plan)){
            Add("Issue","Choose Excel and use Guide, Background or Drive to preview a selection.");return;
        }
        bool budget=String.Equals(plan.Task,"preview budget",StringComparison.OrdinalIgnoreCase);
        bool counts=!budget && !BudgetPlan.Accepts(plan.Task);
        reviewing=true;
        var cancel=previewCancel=new CancellationTokenSource();
        try{
            ShowHome();UpdateFloat();
            Status.Text="Checking the Excel selection";
            var scope=await ReadBudget(plan.Identity,null,cancel,counts);
            if(!BudgetTarget(plan) || cancel.IsCancellationRequested)return;
            if(!ApproveTask(counts?"Read the chart data?":"Read this budget?", "Excel · Local commands",
                scope.Description+"\n\n"+(counts?"Read three columns with their headings. The last column must count part of the total in the middle column.":"Read labels and amounts without headers.")+
                (scope.ChartName==null?"":" Recheck the selection while showing a temporary mark on the chart for up to ten seconds after each adjustment.")+
                " Includes rows outside the window. The preview stays on this PC. Excel stays unchanged.",
                "Read selection"))return;
            if(!BudgetTarget(plan) || cancel.IsCancellationRequested)return;
            Status.Text="Reading the Excel selection";
            var source=await ReadBudget(plan.Identity,scope,cancel,counts);
            if(!BudgetTarget(plan) || cancel.IsCancellationRequested)return;
            Prompt.Clear();
            Status.Text="Selection preview";
            if(counts)ShowCountQuestion(source,plan);
            else ShowBudget(source,budget?null:plan.Task);
        }catch(OperationCanceledException){}
        catch(TimeoutException){if(!closing)Add("Issue","Excel did not respond. Close any open dialogs and try again.");}
        catch(FormatException){
            if(!closing)Add("Issue",counts?"Choose a three-column table with headings, unique labels and whole counts, or its two-series line or column chart. Use 2 to 31 visible rows of plain values.":"Select 2 to 100 visible rows in two columns. Use unique labels and nonnegative amounts with up to two decimal places. Leave out headings, formulas, merged cells and dates.");
        }catch(Exception){
            if(!closing && !cancel.IsCancellationRequested)Add("Issue","Check the Excel window and select the same cells again. Keep the selection in place until the preview opens.");
        }finally{
            previewCancel=null;previewWindow=null;reviewing=false;
            if(!closing){ShowHome();Status.Text="Local commands";UpdateFloat();}
        }
    }
    // The first pass fetches only coordinates and names. Keep COM on an STA and
    // read values from the range we checked, never a fresh unverified selection.
    static async Task<BudgetSelection> ReadBudget(string identity,BudgetSelection approved,CancellationTokenSource cancel,bool counts,int row=-1,Action<ChartAnchor> place=null){
        var result=new TaskCompletionSource<BudgetSelection>();
        var token=cancel.Token;
        var thread=new Thread(delegate(){
            try{
                dynamic excel=Marshal.GetActiveObject("Excel.Application");
                CheckExcelWindow(identity,(object)excel);
                object selected;
                BudgetSelection scope=ExcelSource(identity,(object)excel,counts,out selected);
                dynamic range=selected;
                if(approved!=null){
                    if(!approved.Matches(scope))throw new InvalidOperationException();
                    CheckBudgetRange((object)range);
                    token.ThrowIfCancellationRequested();
                    object[,] values=(object[,])range.Value2;
                    token.ThrowIfCancellationRequested();
                    object[,] formatted=(object[,])range.Value;
                    CheckBudgetRange((object)range);
                    object latest;
                    if(!scope.Matches(ExcelSource(identity,(object)excel,counts,out latest)) ||
                       (string)range.Address!=(string)((dynamic)latest).Address)throw new InvalidOperationException();
                    if(counts)scope.ReadCounts(values,formatted);
                    else scope.Read(values,formatted);
                    if(place!=null && scope.Counts.SameAs(approved.Counts)){
                        token.ThrowIfCancellationRequested();
                        place(ChartAnchor.Read((object)excel,scope,row));
                    }
                }
                result.TrySetResult(scope);
            }catch(FormatException){result.TrySetResult(null);}
            catch(Exception){result.TrySetCanceled();}
        });
        thread.IsBackground=true;thread.SetApartmentState(ApartmentState.STA);thread.Start();
        if(await Task.WhenAny(result.Task,Task.Delay(12000,token))!=result.Task){
            token.ThrowIfCancellationRequested();
            cancel.Cancel();throw new TimeoutException();
        }
        token.ThrowIfCancellationRequested();
        if(result.Task.IsCanceled)throw new InvalidOperationException();
        var snapshot=await result.Task;
        if(snapshot==null)throw new FormatException();
        return snapshot;
    }
    static int CheckExcelWindow(string identity,dynamic excel){
        if(!excel.Visible || !excel.Ready)throw new InvalidOperationException();
        int hwnd=(int)excel.ActiveWindow.Hwnd;
        int pid=Overlay.ProcessOf(new IntPtr(hwnd));
        if(!identity.StartsWith(pid+"-",StringComparison.Ordinal) || !ExcelTarget(identity))throw new InvalidOperationException();
        return hwnd;
    }
    static BudgetSelection ExcelSource(string identity,dynamic excel,bool counts,out object selected){
        int hwnd=CheckExcelWindow(identity,(object)excel);
        dynamic range;
        string chartName=null;
        int row=-1;
        dynamic chart=counts?excel.ActiveChart:null;
        if(chart!=null){
            int type=(int)chart.ChartType;
            if((type!=4 && type!=65 && type!=51) || chart.SeriesCollection().Count!=2)throw new FormatException();
            dynamic parent=chart.Parent;
            chartName=(string)parent.Name;
            string address=ChartSource.Address((string)parent.Parent.Name,
                (string)chart.SeriesCollection(1).Formula,(string)chart.SeriesCollection(2).Formula);
            range=parent.Parent.Range[address];
        }else{
            range=excel.Selection;
            if(counts)row=(int)excel.ActiveCell.Row-(int)range.Row-1;
        }
        selected=(object)range;
        if(range.Areas.Count!=1 || (int)range.Columns.Count!=(counts?3:2))throw new FormatException();
        int n=(int)range.Rows.Count;
        dynamic sheet=range.Worksheet;
        dynamic book=sheet.Parent;
        if(counts && (n<3 || n>CountTable.Limit+1 || row>=n-1 || row< -1 ||
           sheet.ProtectContents || book.ProtectStructure || book.HasVBProject ||
           book.LinkSources(1)!=null || book.LinkSources(2)!=null))throw new FormatException();
        return new BudgetSelection(hwnd,(string)book.FullName,(string)book.Name,
            (string)sheet.Name,(string)range.Address,n,chartName,row);
    }
    static void CheckBudgetRange(dynamic range){
        if(!Object.Equals((object)range.EntireRow.Hidden,false) || !Object.Equals((object)range.EntireColumn.Hidden,false) ||
           !Object.Equals((object)range.HasFormula,false) || !Object.Equals((object)range.MergeCells,false))throw new FormatException();
    }

    Window PreviewPage(Window owner,string title,bool presentation=false){
        var page=new Window{Owner=owner,Title=title,ShowInTaskbar=false,UseLayoutRounding=true,
            Width=Theme.PageWidth,Height=Theme.PageWidth+Theme.S8,MinWidth=Theme.DialogWidth,
            WindowStartupLocation=WindowStartupLocation.CenterScreen};
        Ui.Paint(page,Window.BackgroundProperty,Token.Ground);
        Ui.Paint(page,Window.ForegroundProperty,Token.Ink);
        page.SetResourceReference(Window.FontFamilyProperty,"FontSans");
        page.SourceInitialized+=delegate{Chrome(page);};
        if(!presentation)page.KeyDown+=(s,e)=>{if(e.Key==Key.Escape)page.Close();};
        return page;
    }
    // Place the disposable control on the source monitor. Keep the sheet in
    // view without moving, clicking or activating the user's source window.
    static void BesideSource(Window page,int hwnd){
        page.Loaded+=delegate{
            var area=System.Windows.Forms.Screen.FromHandle(new IntPtr(hwnd)).WorkingArea;
            var scale=PresentationSource.FromVisual(page).CompositionTarget.TransformToDevice;
            page.Height=Math.Min(page.Height,area.Height/scale.M22);
            page.Width=Math.Min(page.Width,area.Width/scale.M11);
            page.Left=Math.Max(area.Left,area.Right-page.Width*scale.M11)/scale.M11;
            page.Top=(area.Top+Math.Max(0,area.Height-page.Height*scale.M22)/2)/scale.M22;
        };
    }
    void ShowCountQuestion(BudgetSelection source,RunPlan plan){
        var page=previewWindow=PreviewPage(Floating?bubble:win,"Ask selection",true);
        int selected=source.Counts.InitialRow(plan.Task,source.ActiveRow);
        var preview=QuestionChart(page,source.Counts,source.Description+"\nSnapshot only. Excel stays unchanged.",plan.Task,selected);
        var session=previewCancel;
        preview.AddCopy(page,async stop=>{
            if(previewCancel!=session || !BudgetTarget(plan,false))return false;
            using(var linked=CancellationTokenSource.CreateLinkedTokenSource(stop.Token,session.Token)){
                var latest=await ReadBudget(plan.Identity,source,linked,true);
                return previewCancel==session && !linked.IsCancellationRequested &&
                    BudgetTarget(plan,false) && source.Counts.SameAs(latest.Counts);
            }
        });
        BesideSource(page,source.Window);
        if(source.ChartName!=null){
            preview.Children.Insert(2,preview.MarkStatus);
            new ChartMark(page,source,preview,async (row,stop)=>{
                if(previewCancel!=session || !BudgetTarget(plan,false) || sessionLocked)return null;
                using(var linked=CancellationTokenSource.CreateLinkedTokenSource(stop,session.Token)){
                    ChartAnchor position=null;
                    await ReadBudget(plan.Identity,source,linked,true,row,value=>position=value);
                    if(previewCancel!=session || linked.IsCancellationRequested || !BudgetTarget(plan,false) || sessionLocked)return null;
                    return position;
                }
            });
        }
        page.ShowDialog();
    }
    void ShowBudget(BudgetSelection source,string request){
        var page=previewWindow=PreviewPage(Floating?bubble:win,"What if");
        var plan=source.Plan;
        var preview=new BudgetView(plan,source.Description+"\nSnapshot only. Excel stays unchanged.","Review changes",delegate{
            ReviewBudgetFile(page,plan,source.Description);
        });
        if(request!=null)preview.Ask(request);
        BesideSource(page,source.Window);
        preview.AddConversation(page,Converse);
        preview.AddPresentation(delegate{return PreviewPage(page,"Budget totals",true);});
        page.Content=new ScrollViewer{Content=preview,VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
        page.ShowDialog();
    }
}
