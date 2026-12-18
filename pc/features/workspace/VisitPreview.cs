using System;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Shapes;

partial class Desktop {
    sealed partial class Workspace {
        void OpenVisitChart(){
            ShowWeek(Sheet("Visit chart"),VisitWeek.Sample(),true);
        }
        void ShowWeek(Window page,VisitWeek week,bool practice){
            var preview=new VisitPreview(week,practice);
            preview.AddRequests(page);
            if(practice)preview.Children.Add(Ui.Secondary("Paste visits","Open a separate chart from pasted rows",()=>PasteVisits(page)));
            preview.AddPresentation(delegate{
                var window=Sheet("Visit presentation");
                window.Owner=page;
                return window;
            });
            page.Content=ScrollArea(preview);
            page.KeyDown+=(s,e)=>{
                if(e.Key!=Key.Escape)return;
                e.Handled=true;
                if(!e.IsRepeat && !preview.CancelPreview())page.Close();
            };
            page.ShowDialog();
        }
    }

    Task Check_VisitPreview(){
        VisitPreview.Check();
        // Synthetic data only. The Windows build uploads these renders.
        var page=new Window{Width=Theme.PageWidth+Theme.CardWidth,Height=Theme.PageWidth+Theme.S8,
            ShowInTaskbar=false,ShowActivated=false};
        try{
            var preview=new VisitPreview(VisitWeek.Sample());
            preview.AddRequests(page);
            page.Content=new ScrollViewer{Content=preview,VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
            page.Show();
            preview.ExerciseRequests(delegate(string name){Snapshot(name,page);});
            page.Content=new ArrivalView();
            Snapshot("arrival-rehearsal",page);
        }finally{page.Close();}
        return Task.FromResult(0);
    }
}

sealed partial class VisitPreview : StackPanel {
    enum Stage { Source, Compare, Draft, Added }
    Stage stage;
    readonly VisitWeek week;
    readonly Canvas plot=new Canvas{Height=Theme.FeedMinHeight,Margin=Theme.Below};
    readonly ComboBox day=Ui.Choice("Day to explore",null);
    readonly Slider share=new Slider{Minimum=0,Maximum=100,TickFrequency=5,IsSnapToTickEnabled=true,SmallChange=5,LargeChange=10};
    readonly TextBlock report=Ui.Text("",Theme.Say,Token.Ink);
    readonly TextBlock caption=Ui.Note("");
    readonly FrameworkElement control;
    readonly Button compare,explain,accept,cancel,undo;
    int Selected {get{return day.SelectedIndex;}}

    readonly TextBlock exportStatus=Ui.Note("");
    readonly StackPanel export=new StackPanel();
    public VisitPreview(VisitWeek source,bool practice=true){
        week=source;
        Margin=Theme.WindowPad;
        Children.Add(Ui.Text("Gallery visits",Theme.SayLarge,Token.Ink));
        Children.Add(Ui.Note(practice?"Practice data. Closing this chart clears the caption. Nothing is saved.":"Pasted values. Closing this chart clears the caption. Saved reports stay on disk."));
        Children.Add(plot);
        for(int i=0;i<VisitWeek.Days;i++)day.Items.Add(week.Summary(i));
        day.SelectedIndex=5;
        Children.Add(Ui.Field("Choose a day",day));
        AutomationProperties.SetName(share,"Percentage of school visits to keep");
        control=Ui.Field("School visits to keep (%)",share);
        Children.Add(control);
        report.TextWrapping=TextWrapping.Wrap;
        report.Margin=Theme.Above;
        Children.Add(report);
        Children.Add(caption);
        var buttons=new WrapPanel{Margin=Theme.Above};
        compare=Ui.Secondary("Try fewer school visits","Preview fewer school visits",()=>Change(Stage.Compare));
        explain=Ui.Secondary("Explain original","Discard the preview and explain the original values",()=>Change(Stage.Draft));
        accept=Ui.Primary("Add caption","Add the proposed caption to this chart",()=>Change(Stage.Added));
        cancel=Ui.Secondary("Discard preview","Discard preview",delegate{CancelPreview();});
        undo=Ui.Secondary("Undo caption","Remove this caption",()=>Change(Stage.Source));
        foreach(var b in new[]{compare,explain,accept,cancel,undo}){
            b.Margin=Theme.After;buttons.Children.Add(b);
        }
        Children.Add(buttons);
        if(!practice){
            export.Children.Add(Ui.Note("Save the original totals and this caption in a new unencrypted HTML file. The caption includes school counts."));
            export.Children.Add(Ui.Secondary("Save report","Save a new report with the caption",ExportReport));
            export.Children.Add(exportStatus);
            Children.Add(export);
        }
        var rows=new StackPanel();
        for(int i=0;i<VisitWeek.Days;i++)rows.Children.Add(Ui.Note(week.Summary(i)));
        Children.Add(new Expander{Header="Inspect source rows",Content=rows,Margin=Theme.Above});
        plot.SizeChanged+=delegate{Draw();};
        plot.Background=Brushes.Transparent;
        plot.MouseLeftButtonUp+=(s,e)=>{
            if(!day.IsEnabled || plot.ActualWidth<=0)return;
            int index=(int)(e.GetPosition(plot).X*VisitWeek.Days/plot.ActualWidth);
            if(index>=0 && index<VisitWeek.Days)day.SelectedIndex=index;
        };
        day.SelectionChanged+=delegate{if(Selected>=0)Change(Stage.Source);};
        share.ValueChanged+=delegate{Refresh();};
        Refresh();
    }

    void Change(Stage next){
        EndListening();
        exportStatus.Text="";
        stage=next;
        if(stage==Stage.Compare)share.Value=0;
        Refresh();
        if(next==Stage.Compare)share.Focus();
        if(next==Stage.Draft)cancel.Focus();
        if(next==Stage.Added)undo.Focus();
        if(next==Stage.Source)day.Focus();
    }
    public bool CancelPreview(){
        if(stage!=Stage.Compare && stage!=Stage.Draft)return false;
        Change(Stage.Source);
        return true;
    }
    void Refresh(){
        int i=Selected;
        day.IsEnabled=stage!=Stage.Added;
        requests.Visibility=stage==Stage.Added?Visibility.Collapsed:Visibility.Visible;
        compare.Visibility=stage==Stage.Source?Visibility.Visible:Visibility.Collapsed;
        compare.IsEnabled=week.School(i)>0;
        explain.Visibility=stage==Stage.Source || stage==Stage.Compare?Visibility.Visible:Visibility.Collapsed;
        control.Visibility=stage==Stage.Compare?Visibility.Visible:Visibility.Collapsed;
        accept.Visibility=stage==Stage.Draft?Visibility.Visible:Visibility.Collapsed;
        cancel.Visibility=stage==Stage.Compare || stage==Stage.Draft?Visibility.Visible:Visibility.Collapsed;
        export.Visibility=stage==Stage.Added?Visibility.Visible:Visibility.Collapsed;
        if(present!=null)present.Visibility=export.Visibility;
        undo.Visibility=stage==Stage.Added?Visibility.Visible:Visibility.Collapsed;
        report.Text=stage==Stage.Compare ?
            String.Format("Preview at {0}%. Dashed line shows {1:N0} visits. Original stays at {2:N0}.",share.Value,week.Scenario(i,(int)share.Value),week.Total(i)):
            stage==Stage.Draft?"Proposed caption":stage==Stage.Added?"Caption on this chart":"The ring marks the selected day.";
        caption.Text=stage==Stage.Added || stage==Stage.Draft?week.Caption(i):"";
        Draw();
    }
    void Draw(){
        DrawPlot(plot,Enumerable.Range(0,VisitWeek.Days).Select(week.Total).ToArray(),Selected,
            stage==Stage.Compare?(int?)week.Scenario(Selected,(int)share.Value):null);
    }
    static void DrawPlot(Canvas plot,int[] totals,int selected,int? alternative){
        plot.Children.Clear();
        double width=plot.ActualWidth;
        if(width<=0)return;
        double step=width/VisitWeek.Days,height=plot.Height-Theme.ControlHeight;
        double max=Math.Max(1,totals.Max());
        var line=new Polyline{StrokeThickness=Theme.MarkStroke};
        Ui.Paint(line,Shape.StrokeProperty,Token.Ink);
        plot.Children.Add(line);
        for(int i=0;i<VisitWeek.Days;i++){
            double x=(i+0.5)*step;
            double y=Theme.S4+height*(1-totals[i]/max);
            line.Points.Add(new Point(x,y));
            double size=i==selected?Theme.CheckSize:Theme.DotSize;
            var dot=new Ellipse{Width=size,Height=size,StrokeThickness=Theme.MarkStroke};
            Ui.Paint(dot,Shape.FillProperty,Token.Ground);Ui.Paint(dot,Shape.StrokeProperty,Token.Ink);
            Canvas.SetLeft(dot,x-size/2);Canvas.SetTop(dot,y-size/2);plot.Children.Add(dot);
            var label=Ui.Text(VisitWeek.Day(i),Theme.Small,Token.InkSoft);
            label.Width=step;label.TextAlignment=TextAlignment.Center;
            Canvas.SetLeft(label,i*step);Canvas.SetTop(label,plot.Height-Theme.S4);plot.Children.Add(label);
        }
        if(alternative.HasValue){
            int i=selected;
            var alt=new Polyline{StrokeThickness=Theme.MarkStroke,StrokeDashArray=new DoubleCollection{Theme.S1,Theme.MarkStroke}};
            Ui.Paint(alt,Shape.StrokeProperty,Token.InkSoft);
            if(i>0)alt.Points.Add(line.Points[i-1]);
            alt.Points.Add(new Point(line.Points[i].X,Theme.S4+height*(1-alternative.Value/max)));
            if(i+1<VisitWeek.Days)alt.Points.Add(line.Points[i+1]);
            plot.Children.Add(alt);
        }
    }

    public void ExerciseRequests(Action<string> render){
        Interpret("keep half");
        render("visit-scenario");
        Interpret("wait, keep them, just explain the spike");
        if(stage!=Stage.Draft || listening!=null)throw new Exception("Correction changed microphone state");
        render("visit-correction");
        Interpret("save report");
        if(stage!=Stage.Draft || requests.Visibility!=Visibility.Visible)
            throw new Exception("Missing correction controls");
        phrase.Text="discard preview";
        applyRequest.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        if(stage!=Stage.Source || caption.Text!="")throw new Exception("Draft remained after discard");
    }

    public static void Check(){
        var view=new VisitPreview(VisitWeek.Sample());
        view.Interpret("keep half");
        if(!view.report.Text.Contains(2080.ToString("N0")))throw new Exception("Chart preview");
        if(!view.CancelPreview() || view.stage!=Stage.Source)throw new Exception("Cancel preview");
        view.Change(Stage.Compare);view.Interpret("keep them and explain");
        if(view.control.Visibility!=Visibility.Collapsed || view.caption.Text!=view.week.Caption(5))throw new Exception("Draft mismatch");
        view.day.SelectedIndex=3;
        if(view.stage!=Stage.Source || view.caption.Text!="")throw new Exception("Stale caption");
        view.Change(Stage.Draft);view.Change(Stage.Added);
        if(view.day.IsEnabled || view.CancelPreview())throw new Exception("Caption lost");
        view.Change(Stage.Source);
        if(view.caption.Text!="" || view.week.Total(5)!=2460)throw new Exception("Undo caption");
    }
}
