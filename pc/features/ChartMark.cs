using System;
using System.Diagnostics;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Shapes;
using System.Windows.Threading;

// Coordinates originate in the selected chart. Only a linear, primary-axis
// line with equally spaced categories can be projected. Confirm the hit with
// Excel before displaying anything. The answer panel works without a mark.
partial class Desktop {
    sealed class ChartAnchor {
        public Box Bounds,Frame;
        public double First,Step,Top,Height,Maximum;
        public int Count;
        public double Dpi;
        public double X(int i){return First+Step*i;}
        public double Y(double n){return Top+Height*(1-n/Maximum);}
        // Keep the preview next to the actual chart on the primary work area.
        // Do not move a window again after the user has positioned it.
        public Box FreeSpace(Box work,double preferred,double minimum){
            double left=Bounds.X-work.X-Theme.S4*Dpi;
            double right=work.Right-Bounds.Right-Theme.S4*Dpi;
            if(Math.Max(left,right)<minimum)return null;
            double width=Math.Min(preferred,Math.Max(left,right));
            return new Box(left>right?work.X:work.Right-width,work.Y,width,work.H);
        }
        public static ChartAnchor Read(dynamic excel,BudgetSelection scope,int row){
            try{
                var h=new IntPtr(scope.Window);
                if(!Overlay.OnPrimary(h) || !Overlay.Showing(h) || row<0 || row>=scope.Counts.Count)return null;
                dynamic window=excel.ActiveWindow,chart=excel.ActiveChart;
                if(chart==null || window.Panes.Count!=1 || (int)window.Zoom!=100 ||
                   window.ScrollColumn!=1 || window.ScrollRow!=1 || window.DisplayRightToLeft)return null;
                int type=(int)chart.ChartType;
                if(type!=4 && type!=65)return null;
                dynamic parent=chart.Parent;
                if((string)parent.Name!=scope.ChartName)return null;
                dynamic x=chart.Axes(1,1),y=chart.Axes(2,1),plot=chart.PlotArea;
                if((int)y.ScaleType!=-4132 || (double)y.MinimumScale!=0 || (int)x.CategoryType==3 ||
                    x.ReversePlotOrder || y.ReversePlotOrder || chart.SeriesCollection(1).AxisGroup!=1 ||
                    chart.SeriesCollection(2).AxisGroup!=1)return null;
                int n=scope.Counts.Count;
                bool between=(bool)x.AxisBetweenCategories;
                double scale=Overlay.Scale()*96/72;
                double step=(double)plot.InsideWidth*scale/(between?n:n-1);
                double left=window.PointsToScreenPixelsX((int)Math.Round((double)parent.Left));
                double top=window.PointsToScreenPixelsY((int)Math.Round((double)parent.Top));
                var anchor=new ChartAnchor{
                    Dpi=Overlay.Scale(),Bounds=new Box(left,top,(double)parent.Width*scale,(double)parent.Height*scale),
                    Frame=Overlay.Rect(h),Count=n,Maximum=(double)y.MaximumScale,
                    Step=step,First=(double)plot.InsideLeft*scale+(between?step/2:0),
                    Top=(double)plot.InsideTop*scale,Height=(double)plot.InsideHeight*scale};
                var r=anchor.Bounds;
                if(anchor.Frame==null || !r.Valid || !anchor.Frame.Contains(r.X,r.Y) ||
                   !anchor.Frame.Contains(r.Right,r.Bottom) || !Overlay.Screen(false).Contains(r.Right,r.Bottom) ||
                   r.X<0 || r.Y<0 || anchor.Maximum<=0 || anchor.Height<=0 || step<Theme.DotSize ||
                   anchor.Maximum<Enumerable.Range(0,n).Select(scope.Counts.Total).Max())return null;
                // Plot order is independent of source order. Identify the series
                // whose values come from the middle column, even after reordering.
                int series=ChartSource.TotalSeries((string)parent.Parent.Name,(string)chart.SeriesCollection(1).Formula);
                if(!Object.Equals((object)chart.SeriesCollection(series).Smooth,false))return null;
                int px=(int)Math.Round(anchor.X(row)),py=(int)Math.Round(anchor.Y(scope.Counts.Total(row)));
                int kind=0,which=0,point=0;
                chart.GetChartElement(px,py,ref kind,ref which,ref point);
                if(kind!=3 || which!=series || point!=row+1)return null;
                dynamic hit=window.RangeFromPoint((int)left+px,(int)top+py);
                if(hit==null || (string)hit.Name!=scope.ChartName)return null;
                // A docked task pane can clip the chart inside the same top-level HWND.
                // Check the full footprint with Excel, including the space where a
                // dragged alternative can land, not just the original point.
                foreach(double xEdge in new[]{r.X+Theme.S1,r.Right-Theme.S1}){
                    foreach(double yEdge in new[]{r.Y+Theme.S1,r.Bottom-Theme.S1}){
                        dynamic edge=window.RangeFromPoint((int)xEdge,(int)yEdge);
                        if(edge==null || (string)edge.Name!=scope.ChartName)return null;
                    }
                }
                return anchor;
            }catch(Exception){return null;}
        }
    }
    sealed class ChartMark {
        readonly Window page;
        readonly IntPtr handle;
        readonly CountTable data;
        readonly Func<int,CancellationToken,Task<ChartAnchor>> read;
        readonly DispatcherTimer tick=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(150)};
        readonly Stopwatch age=new Stopwatch(),remaining=new Stopwatch();
        readonly TextBlock status;
        Window overlay;
        Canvas canvas;
        ChartAnchor anchor;
        CancellationTokenSource pending;
        int row=-1;
        bool placed;
        int? alternative;
        public ChartMark(Window owner,BudgetSelection source,VisitPreview preview,Func<int,CancellationToken,Task<ChartAnchor>> fetch){
            page=owner;data=source.Counts;handle=new IntPtr(source.Window);read=fetch;
            status=preview.MarkStatus;
            preview.MarkChanged=Update;
            tick.Tick+=delegate{Refresh();};
            page.ContentRendered+=delegate{preview.UpdateMark();};
            page.Deactivated+=delegate{Clear();};
            page.Closed+=delegate{Clear();preview.MarkChanged=null;};
            page.LocationChanged+=delegate{Hide();};
            page.SizeChanged+=delegate{Hide();};
        }
        void Update(int selected,int? proposed){
            if(!page.IsActive || selected<0 || !proposed.HasValue){Clear();return;}
            if(row!=selected)Clear();
            row=selected;alternative=proposed;remaining.Restart();
            tick.Start();Refresh();
        }
        bool Visible(){
            if(anchor==null || !page.IsActive || !Overlay.Showing(handle) || anchor.Dpi!=Overlay.Scale() ||
               !anchor.Frame.SameAs(Overlay.Rect(handle),0))return false;
            var r=anchor.Bounds;
            for(int i=Math.Max(0,row-1);i<=Math.Min(data.Count-1,row+1);i++){
                int x=(int)(r.X+anchor.X(i));
                if(Overlay.RootAt(x,(int)(r.Y+anchor.Y(data.Total(i))))!=handle ||
                   Overlay.RootAt(x,(int)(r.Y+anchor.Y(alternative.Value)))!=handle)return false;
            }
            return true;
        }
        async void Refresh(){
            if(!tick.IsEnabled)return;
            if(!page.IsActive || remaining.Elapsed.TotalSeconds>=10){Clear();return;}
            if(age.ElapsedMilliseconds>1500 || !Visible())Hide();
            if(pending==null && (anchor==null || age.ElapsedMilliseconds>=850)){
                var cancel=pending=new CancellationTokenSource();
                try{
                    var latest=await read(row,cancel.Token);
                    if(pending!=cancel)return;
                    if(latest==null){Unavailable();return;}
                    anchor=latest;age.Restart();
                    if(!placed){
                        placed=true;
                        var space=anchor.FreeSpace(Overlay.Screen(true),page.Width*anchor.Dpi,page.MinWidth*anchor.Dpi);
                        if(space!=null){
                            page.Width=space.W/anchor.Dpi;
                            page.Left=space.X/anchor.Dpi;
                            page.UpdateLayout();
                        }
                    }
                }catch(Exception){if(pending==cancel)Unavailable();return;}
                finally{if(pending==cancel)pending=null;cancel.Dispose();}
            }
            if(anchor==null || !tick.IsEnabled || age.ElapsedMilliseconds>1500)return;
            if(remaining.Elapsed.TotalSeconds>=10){Clear();return;}
            if(!Visible()){Unavailable();return;}
            try{Draw();}catch(Exception){Unavailable();}
        }
        void Draw(){
            double scale=anchor.Dpi;
            var r=anchor.Bounds;
            if(overlay==null){
                canvas=new Canvas{IsHitTestVisible=false};
                overlay=new Window{WindowStyle=WindowStyle.None,AllowsTransparency=true,Background=Brushes.Transparent,
                    ShowInTaskbar=false,Topmost=true,ShowActivated=false,Focusable=false,ResizeMode=ResizeMode.NoResize,
                    IsHitTestVisible=false,Content=canvas,Title="Chart comparison",Owner=page};
                overlay.SourceInitialized+=delegate{Overlay.Seal(overlay,true);};
            }
            overlay.Left=r.X/scale;overlay.Top=r.Y/scale;overlay.Width=r.W/scale;overlay.Height=r.H/scale;
            canvas.Children.Clear();
            double cx=anchor.X(row)/scale,cy=anchor.Y(data.Total(row))/scale;
            double size=Theme.MarkRing;
            var line=new Polyline{StrokeThickness=Theme.MarkStroke,StrokeDashArray=new DoubleCollection{Theme.S1,Theme.MarkStroke}};
            Ui.Paint(line,Shape.StrokeProperty,Token.Signal);
            for(int i=Math.Max(0,row-1);i<=Math.Min(anchor.Count-1,row+1);i++)
                line.Points.Add(new Point(anchor.X(i)/scale,anchor.Y(i==row?alternative.Value:data.Total(i))/scale));
            if(alternative.Value!=data.Total(row))canvas.Children.Add(line);
            Put(canvas,Outline(true,size,size,Token.Ground,Theme.MarkStroke+Theme.MarkEdge*2),cx-size/2,cy-size/2);
            Put(canvas,Outline(true,size,size,Token.Signal,Theme.MarkStroke),cx-size/2,cy-size/2);
            if(!overlay.IsVisible)overlay.Show();
            status.Text="Temporary mark on the Excel chart. Changing windows clears it.";
        }
        void Hide(){if(overlay!=null && overlay.IsVisible)overlay.Hide();}
        void Clear(){
            tick.Stop();remaining.Reset();age.Reset();
            if(pending!=null){pending.Cancel();pending=null;}
            if(overlay!=null){overlay.Close();overlay=null;}
            anchor=null;row=-1;alternative=null;
            status.Text="";
        }
        void Unavailable(){
            Clear();
            status.Text="Using the preview only. Check the chart position and selection in Excel.";
        }
    }
    Task Check_ChartProjection(){
        var a=new ChartAnchor{First=45,Step=50,Height=240,Top=12,Maximum=3000};
        if(a.X(5)!=295 || Math.Abs(a.Y(2460)-55.2)>0.001 || a.Y(1700)<=a.Y(2460))
            throw new Exception("Incorrect chart projection");
        a.Bounds=new Box(550,150,650,330);a.Dpi=1;
        var room=a.FreeSpace(new Box(0,0,1366,720),630,460);
        if(room==null || room.Intersects(a.Bounds) || room.W<460)throw new Exception("Panel covers the chart");
        a.Bounds=new Box(50,0,960,330);
        if(a.FreeSpace(new Box(0,0,1200,720),630,460)!=null)throw new Exception("No room for the panel");
        return Task.FromResult(0);
    }
}
