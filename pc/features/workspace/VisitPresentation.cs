using System;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;

sealed partial class VisitPreview {
    Button present;

    // The presentation has its own visual tree and only receives the approved
    // text and totals. Never reparent the editor or mirror the desktop.
    public void AddPresentation(Func<Window> create){
        present=Ui.Secondary("Present chart","Open a local presentation window",delegate{
            if(stage!=Stage.Added)return;
            var window=create();
            new Presentation(window,Enumerable.Range(0,VisitWeek.Days).Select(week.Total).ToArray(),caption.Text);
            window.ShowDialog();
        });
        present.Visibility=Visibility.Collapsed;
        Children.Add(present);
    }

    sealed class Presentation : TimedPresentation {
        readonly int[] totals;
        readonly string caption;
        public Presentation(Window target,int[] values,string text):base(target,
            "This window will show the seven daily totals and the caption, including the school counts it mentions. No screen sharing starts here.",
            "Show the chart and caption for one minute"){
            totals=values;caption=text;
        }
        protected override void Render(StackPanel body){
            body.Children.Add(Ui.Text("Gallery visits",Theme.SayLarge,Token.Ink));
            var plot=new Canvas{Height=Theme.FeedMinHeight,Margin=Theme.Below};
            plot.SizeChanged+=delegate{DrawPlot(plot,totals,-1,null);};
            body.Children.Add(plot);
            body.Children.Add(Ui.Note(caption));
            for(int i=0;i<totals.Length;i++)body.Children.Add(Ui.Row(VisitWeek.Day(i),totals[i].ToString("N0")));
        }
    }
    public static void CheckPresentation(){
        var window=new Window();
        try{
            var view=new Presentation(window,new int[VisitWeek.Days],"sample");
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
