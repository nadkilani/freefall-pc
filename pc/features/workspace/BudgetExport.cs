using System;
using System.Windows;
using System.Windows.Controls;
using Microsoft.Win32;

partial class Desktop {
    void ReviewBudgetFile(Window owner,BudgetPlan plan,string source,
        Func<System.Threading.CancellationTokenSource,System.Threading.Tasks.Task<bool>> check=null){
        var review=PreviewPage(owner,"Review changes");
        var panel=new StackPanel{Margin=Theme.WindowPad};
        panel.Children.Add(Ui.Text("Review changes",Theme.Heading,Token.Ink));
        panel.Children.Add(Ui.Note(source));
        panel.Children.Add(Ui.Note("Total · "+BudgetPlan.Number(plan.Start)+" to "+BudgetPlan.Number(plan.Total)));
        var same=new StackPanel();
        var changed=new StackPanel();
        for(int i=0;i<plan.Count;i++){
            bool edit=plan.Before(i)!=plan.Amount(i);
            var line=Ui.Text(plan.Label(i)+" · "+BudgetPlan.Number(plan.Before(i))+
                (edit?" to "+BudgetPlan.Number(plan.Amount(i)):""),Theme.Body,Token.Ink);
            line.TextWrapping=TextWrapping.Wrap;line.TextTrimming=TextTrimming.None;
            (edit?changed:same).Children.Add(line);
        }
        panel.Children.Add(changed);
        if(same.Children.Count>0)panel.Children.Add(new Expander{
            Header="Unchanged rows included in the file · "+same.Children.Count,Content=same,Margin=Theme.Above});
        panel.Children.Add(Ui.Note("Save all "+plan.Count+" rows with original amounts, proposed amounts, differences and totals. This new workbook is unencrypted. Resetting the preview leaves saved files unchanged."));
        var status=Ui.Note("");
        var save=Ui.Primary("Save a copy","Save a new Excel workbook",async delegate{
            var picker=new SaveFileDialog{Title="Save a new workbook",Filter="Excel workbook (*.xlsx)|*.xlsx",
                DefaultExt=".xlsx",AddExtension=true,FileName="Budget comparison.xlsx",OverwritePrompt=false};
            if(picker.ShowDialog(review)!=true || !review.IsVisible || closing)return;
            panel.IsEnabled=false;
            try{
                if(!await CheckCopySource(review,check))return;
                BudgetWorkbook.SaveNew(picker.FileName,plan);
                status.Text="Saved and checked the new workbook.";
            }catch(Exception){
                status.Text="Could not verify a new workbook. Check for a partial file and use a new .xlsx name.";
            }finally{panel.IsEnabled=true;}
            status.BringIntoView();
        });
        var back=Ui.Secondary("Back","Back to preview",review.Close);
        back.IsCancel=true;back.Margin=Theme.After;
        panel.Children.Add(new WrapPanel{Margin=Theme.Above,Children={back,save}});
        panel.Children.Add(status);
        review.Content=new ScrollViewer{Content=panel,VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
        review.ShowDialog();
    }
}
