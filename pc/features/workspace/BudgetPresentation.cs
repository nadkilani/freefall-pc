using System;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Shapes;

// A presentation never gets a plan, row labels, file coordinates or requests.
sealed class BudgetPresentation : TimedPresentation {
    readonly decimal original,proposed;
    public BudgetPresentation(Window window,decimal before,decimal after):base(window,
        "Show only the original total, proposed total and difference. Share only this window if needed. No screen sharing starts here.",
        "Show budget totals for one minute"){
        original=before;proposed=after;
    }
    protected override void Render(StackPanel body){
        body.Children.Add(Ui.Text("Budget totals",Theme.SayLarge,Token.Ink));
        AddAmount(body,"Original",original,Token.InkSoft);
        AddAmount(body,"Proposed",proposed,Token.Ink);
        decimal change=proposed-original;
        var delta=Ui.Text("Change · "+(change>0?"+":"")+BudgetPlan.Number(change),Theme.Heading,Token.Ink);
        delta.Margin=Theme.Above;delta.TextWrapping=TextWrapping.Wrap;
        body.Children.Add(delta);
    }
    void AddAmount(StackPanel body,string label,decimal amount,string color){
        var line=Ui.Text(label+" · "+BudgetPlan.Number(amount),Theme.SayLarge,color);
        line.TextWrapping=TextWrapping.Wrap;line.Margin=Theme.Above;
        body.Children.Add(line);
        decimal max=Math.Max(original,proposed);
        double fraction=max==0?0:(double)(amount/max);
        var plot=new Grid{Height=Theme.S3,Margin=Theme.LabelGap};
        plot.ColumnDefinitions.Add(new ColumnDefinition{Width=new GridLength(fraction,GridUnitType.Star)});
        plot.ColumnDefinitions.Add(new ColumnDefinition{Width=new GridLength(1-fraction,GridUnitType.Star)});
        var fill=new Rectangle();
        Ui.Paint(fill,Shape.FillProperty,color);
        plot.Children.Add(fill);body.Children.Add(plot);
    }
}

partial class Desktop {
    Task Check_BudgetPresentation(){
        var window=new Window{Width=Theme.PageWidth,Height=Theme.PageWidth,ShowInTaskbar=false,ShowActivated=false};
        try{
            var view=new BudgetPresentation(window,3000,2940);
            window.Show();
            if(view.Showing)throw new Exception("Premature totals");
            view.Begin();
            if(!view.Showing)throw new Exception("Missing totals");
            Snapshot("budget-totals",window);
            view.Tick(TimeSpan.FromSeconds(60));
            view.Begin();
            if(view.Showing)throw new Exception("Expired totals");
        }finally{window.Close();}
        return Task.FromResult(0);
    }
}
