using System;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;

partial class Desktop {
    CancellationTokenSource budgetCancel;
    Window budgetWindow;
    void Init_ExcelBudget(){
        AppClosing+=delegate{if(budgetCancel!=null)budgetCancel.Cancel();};
    }
    bool BudgetTarget(RunPlan plan){
        int i=Scope.SelectedIndex;
        return !closing && !live && !Demo && cfg.Vendor==7 && mode==plan.Mode && i>=0 &&
            Prompt.Text.Trim()==plan.Task && i<identities.Count && identities[i]==plan.Identity && !IsHidden("EXCEL") && ExcelTarget(plan.Identity);
    }
    async Task ExcelBudget(RunPlan plan){
        if(plan.Mode<1 || !BudgetTarget(plan)){
            Add("Issue","Choose Excel and use Guide, Background or Drive to preview a budget.");return;
        }
        reviewing=true;
        var cancel=budgetCancel=new CancellationTokenSource();
        try{
            ShowHome();UpdateFloat();
            Status.Text="Checking the Excel selection";
            var scope=await ReadBudget(plan.Identity,null,cancel);
            if(!BudgetTarget(plan) || cancel.IsCancellationRequested)return;
            if(!ApproveTask("Read this budget?", "Excel · Local commands",
                scope.Description+"\n\nRead these two columns once, including selected rows outside the window. Use labels and amounts without headers. The preview stays on this PC. Excel stays unchanged.",
                "Read selection"))return;
            if(!BudgetTarget(plan) || cancel.IsCancellationRequested)return;
            Status.Text="Reading the Excel selection";
            var source=await ReadBudget(plan.Identity,scope,cancel);
            if(!BudgetTarget(plan) || cancel.IsCancellationRequested)return;
            Prompt.Clear();
            Status.Text="Budget preview";
            ShowBudget(source);
        }catch(OperationCanceledException){}
        catch(TimeoutException){if(!closing)Add("Issue","Excel did not respond. Close any open dialogs and try again.");}
        catch(FormatException){
            if(!closing)Add("Issue","Select 2 to 100 visible rows in two columns. Use unique labels and nonnegative amounts with up to two decimal places. Leave out headings, formulas, merged cells and dates.");
        }catch(Exception){
            if(!closing && !cancel.IsCancellationRequested)Add("Issue","Check the Excel window and select the same cells again. Keep the selection in place until the preview opens.");
        }finally{
            budgetCancel=null;budgetWindow=null;reviewing=false;
            if(!closing){ShowHome();Status.Text="Local commands";UpdateFloat();}
        }
    }
    // The first pass fetches only coordinates and names. Keep COM on an STA and
    // read values from the range we checked, never a fresh unverified selection.
    static async Task<BudgetSelection> ReadBudget(string identity,BudgetSelection approved,CancellationTokenSource cancel){
        var result=new TaskCompletionSource<BudgetSelection>();
        var token=cancel.Token;
        var thread=new Thread(delegate(){
            try{
                dynamic excel=Marshal.GetActiveObject("Excel.Application");
                CheckExcelWindow(identity,(object)excel);
                dynamic range=excel.Selection;
                BudgetSelection scope=BudgetScope(identity,(object)excel,(object)range);
                if(approved!=null){
                    if(!approved.Matches(scope))throw new InvalidOperationException();
                    CheckBudgetRange((object)range);
                    token.ThrowIfCancellationRequested();
                    object[,] values=(object[,])range.Value2;
                    token.ThrowIfCancellationRequested();
                    object[,] formatted=(object[,])range.Value;
                    CheckBudgetRange((object)range);
                    if(!scope.Matches(BudgetScope(identity,(object)excel,(object)excel.Selection)) ||
                       !scope.Matches(BudgetScope(identity,(object)excel,(object)range)))throw new InvalidOperationException();
                    scope.Read(values,formatted);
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
    static BudgetSelection BudgetScope(string identity,dynamic excel,dynamic range){
        int hwnd=CheckExcelWindow(identity,(object)excel);
        if(range.Areas.Count!=1 || range.Columns.Count!=2)throw new FormatException();
        dynamic sheet=range.Worksheet;
        return new BudgetSelection(hwnd,(string)sheet.Parent.FullName,(string)sheet.Parent.Name,
            (string)sheet.Name,(string)range.Address,(int)range.Rows.Count);
    }
    static void CheckBudgetRange(dynamic range){
        if(!Object.Equals((object)range.EntireRow.Hidden,false) || !Object.Equals((object)range.EntireColumn.Hidden,false) ||
           !Object.Equals((object)range.HasFormula,false) || !Object.Equals((object)range.MergeCells,false))throw new FormatException();
    }

    Window BudgetPage(Window owner,string title){
        var page=new Window{Owner=owner,Title=title,ShowInTaskbar=false,UseLayoutRounding=true,
            Width=Theme.PageWidth,Height=Theme.PageWidth+Theme.S8,MinWidth=Theme.DialogWidth,
            WindowStartupLocation=WindowStartupLocation.CenterScreen};
        Ui.Paint(page,Window.BackgroundProperty,Token.Ground);
        Ui.Paint(page,Window.ForegroundProperty,Token.Ink);
        page.SetResourceReference(Window.FontFamilyProperty,"FontSans");
        page.SourceInitialized+=delegate{Chrome(page);};
        page.KeyDown+=(s,e)=>{if(e.Key==Key.Escape)page.Close();};
        return page;
    }
    void ShowBudget(BudgetSelection source){
        var page=budgetWindow=BudgetPage(Floating?bubble:win,"What if");
        var plan=source.Plan;
        var preview=new BudgetView(plan,source.Description+"\nSnapshot only. Excel stays unchanged.","Review changes",delegate{
            var review=BudgetPage(page,"Review changes");
            var panel=new StackPanel{Margin=Theme.WindowPad};
            panel.Children.Add(Ui.Text("Review changes",Theme.Heading,Token.Ink));
            panel.Children.Add(Ui.Note(source.Description));
            panel.Children.Add(Ui.Note("Total · "+BudgetPlan.Number(plan.Start)+" to "+BudgetPlan.Number(plan.Total)));
            for(int i=0;i<plan.Count;i++){
                if(plan.Before(i)!=plan.Amount(i))
                    panel.Children.Add(Ui.Note(plan.Label(i)+" · "+BudgetPlan.Number(plan.Before(i))+" to "+BudgetPlan.Number(plan.Amount(i))));
            }
            panel.Children.Add(Ui.Secondary("Back","Back to preview",review.Close));
            review.Content=new ScrollViewer{Content=panel,VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
            review.ShowDialog();
        });
        page.Content=new ScrollViewer{Content=preview,VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
        page.ShowDialog();
    }
}
