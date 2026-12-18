using System;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;

sealed partial class VisitPreview {
    FrameworkElement present;
    CheckBox showAll;

    // The presentation has its own visual tree and only receives the approved
    // text and totals. Never reparent the editor or mirror the desktop.
    public void AddPresentation(Func<Window> create){
        var button=Ui.Secondary("Present chart","Open a local presentation window",delegate{
            if(stage!=Stage.Added)return;
            bool all=week!=null || showAll.IsChecked==true;
            var material=new ChartAudience(data,Selected,baseline,brief,all);
            if(showAll!=null)showAll.IsChecked=false;
            var window=create();
            new Presentation(window,material);
            window.ShowDialog();
        });
        present=button;
        if(week==null){
            showAll=Ui.Toggle("Include all "+data.Count+" row labels and totals");
            present=new StackPanel{Children={
                Ui.Note("Present the heading, caption and original totals for the rows it names."),
                showAll,button}};
        }
        present.Visibility=Visibility.Collapsed;
        Children.Add(present);
    }

    sealed class Presentation : TimedPresentation {
        readonly ChartAudience material;
        public Presentation(Window target,ChartAudience approved):base(target,
            "Show the heading, "+approved.Names.Length+" row labels and totals, and the caption including any counts it mentions. Move this blank window into place first. No sharing starts here.",
            "Show the chart and caption for one minute"){
            material=approved;
        }
        protected override void Render(StackPanel body){
            body.Children.Add(Ui.Text(material.Heading,Theme.SayLarge,Token.Ink));
            var plot=new Canvas{Height=Theme.FeedMinHeight,Margin=Theme.Below};
            plot.SizeChanged+=delegate{DrawPlot(plot,material.Totals,-1,null,i=>material.Names[i]);};
            body.Children.Add(plot);
            body.Children.Add(Ui.Note(material.Caption));
            for(int i=0;i<material.Names.Length;i++)
                body.Children.Add(Ui.Row(material.Names[i],material.Totals[i].ToString("N0")));
        }
    }
    public static void CheckPresentation(){
        var window=new Window();
        try{
            var chart=new VisitPreview(new CountTable(VisitWeek.Sample()),"Sample",5);
            chart.AddPresentation(()=>window);
            chart.Interpret("explain this");
            chart.Change(Stage.Added);
            chart.showAll.IsChecked=true;
            chart.Change(Stage.Source);
            if(chart.showAll.IsChecked!=false)throw new Exception("Retained expanded sharing");
            var view=new Presentation(window,new ChartAudience(new CountTable(VisitWeek.Sample()),5,null,false,true));
            if(view.Showing)throw new Exception("Premature presentation");
            view.Begin();
            view.Tick(TimeSpan.FromSeconds(59));
            if(!view.Showing)throw new Exception("Missing presentation");
            view.Tick(TimeSpan.FromSeconds(60));
            view.Begin();
            if(view.Showing)throw new Exception("Expired presentation");
        }finally{window.Close();}
    }
}

partial class Desktop {
    Task Check_VisitPresentation(){
        VisitPreview.CheckPresentation();
        return Task.FromResult(0);
    }
}
