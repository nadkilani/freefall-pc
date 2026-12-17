using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Documents;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Media;

// Pinned answers (#13): the person pins Jump Master's last answer as a card beside
// the shared app, and can pin more, so two summaries sit next to their sources.
// A card is plain text in the Say type, kept in memory only, left out of every
// capture (so the model never reads it back), never takes focus, and takes
// clicks only on itself: drag it to move it, or close it. Cards follow the app,
// hide while it is minimized, behind another app or the session is locked, and
// go on a scope change, a new conversation or when the app closes. Placement:
// MarkGeometry.Beside (tested on Linux).
partial class Desktop {
    public partial class Profile { public bool CardLarge, CardStrong; }

    const int MaxCardChars=1200;   // no count limit: cards stay while there is room beside the app
    sealed class PinnedCard {
        public string Text; public Window View; public TextBlock Body; public Border Surface;
        public IntPtr Hwnd; public int Pid; public double Dx, Dy; public bool FromRight, Dragging;
    }
    readonly List<PinnedCard> pinned=new List<PinnedCard>();
    readonly List<Tuple<FrameworkElement,StackPanel>> cardLists=new List<Tuple<FrameworkElement,StackPanel>>();
    CheckBox cardLarge, cardStrong;

    void Init_Cards(){
        AddSettingsSection("Pinned answers",730,delegate{
            cardLarge=Ui.Toggle("Larger text on pinned answers");
            cardStrong=Ui.Toggle("Higher contrast on pinned answers");
            return Ui.Rows(cardLarge,cardStrong);
        },delegate(Profile p){cardLarge.IsChecked=p.CardLarge;cardStrong.IsChecked=p.CardStrong;},
        delegate(Profile p){p.CardLarge=cardLarge.IsChecked==true;p.CardStrong=cardStrong.IsChecked==true;},null);
        SettingsSaved+=delegate{RestyleCards();RefreshCardLists();};
        ScopeChanged+=RemoveCards;
        ConversationCleared+=RemoveCards;
        AppClosing+=RemoveCards;
        MarksCleared+=RefreshCardLists;   // Forget() cleared the answer too
        On("reply",e=>RefreshCardLists());
        On("summary",e=>RefreshCardLists());
        TaskEnded+=r=>RefreshCardLists();
        AddDashboardCard(640,CardList);
        AddCompanionCard(640,CardList);
    }

    // Model text as a card shows it: plain, no control or direction characters, bounded.
    static string CardText(string s){
        if(String.IsNullOrEmpty(s))return "";
        var b=new StringBuilder();
        foreach(char c in s.Replace("\r\n","\n")){
            if(c=='\n' || c=='\t')b.Append(c=='\t'?' ':c);
            else if(Char.IsControl(c) || (c>='\u200b' && c<='\u200f') || (c>='\u202a' && c<='\u202e') || (c>='\u2066' && c<='\u2069'))continue;
            else b.Append(c);
        }
        string t=b.ToString().Trim();
        if(t.Length<=MaxCardChars)return t;
        int cut=t.LastIndexOf(' ',MaxCardChars);
        return t.Substring(0,cut>MaxCardChars/2?cut:MaxCardChars).TrimEnd();
    }

    // The app the answer is about: the shared app's largest window, or the primary screen.
    Tuple<IntPtr,int,Box> CardAnchor(){
        List<Tuple<IntPtr,Box>> windows;
        int pid=0;
        if(sharedWindowsForCheck!=null){windows=sharedWindowsForCheck();pid=SelfPid;}
        else{
            windows=new List<Tuple<IntPtr,Box>>();
            int index=Scope.SelectedIndex;
            string id=index>0 && index<identities.Count?identities[index]:"";
            int dash=id.IndexOf('-');
            if(dash>0 && Int32.TryParse(id.Substring(0,dash),out pid))
                try{
                    using(var p=System.Diagnostics.Process.GetProcessById(pid))
                        if(pid+"-"+p.StartTime.ToFileTimeUtc()==id)windows=Overlay.WindowsOf(pid);
                }catch(Exception){}
        }
        var big=windows.Where(w=>w.Item1!=IntPtr.Zero).OrderByDescending(w=>w.Item2.W*w.Item2.H).FirstOrDefault();
        if(big!=null)return Tuple.Create(big.Item1,pid,big.Item2);
        return Tuple.Create(IntPtr.Zero,0,CardScreen());
    }

    void PinAnswer(){
        string text=CardText(answer);
        if(text.Length==0 || pinned.Any(c=>c.Text==text))return;
        var anchor=CardAnchor();
        // Through the display that shows the app, in its work area (#23, MonitorMap.cs).
        var display=MonitorMap.Holding(MonitorsNow(),anchor.Item3);
        var window=MonitorMap.ToDip(display,anchor.Item3);
        var work=MonitorMap.WorkArea(display);
        if(window==null || work==null){Add("Issue","Could not find where to pin the answer. Bring the app to the front and try again.");return;}
        var card=new PinnedCard{Text=text,Hwnd=anchor.Item1,Pid=anchor.Item2};
        BuildCard(card);
        double height=CardHeight(card);
        if(height>work.H || Theme.CardWidth>work.W){
            card.View.Close();
            Add("Issue","There is too little room to pin an answer on this display.");
            return;
        }
        // Below the cards already beside this app. Only when the screen has no room left is the
        // oldest card beside it closed to make room.
        Box place=null;
        while(true){
            var occupied=pinned.Where(c=>c.Hwnd==card.Hwnd).Select(c=>new Box(
                (c.FromRight?window.Right:window.X)+c.Dx,window.Y+c.Dy,Theme.CardWidth,CardHeight(c)));
            place=MarkGeometry.StackBeside(window,work,Theme.CardWidth,height,Theme.S3,occupied);
            var oldest=pinned.FirstOrDefault(c=>c.Hwnd==card.Hwnd);
            if(place!=null || oldest==null)break;
            ClosePinned(oldest);
        }
        if(place==null)return;
        card.FromRight=place.X>=window.Right;
        card.Dx=place.X-(card.FromRight?window.Right:window.X);card.Dy=place.Y-window.Y;
        pinned.Add(card);
        overlayTimer.Start();
        TrackOverlays();
        RefreshCardLists();
    }

    static double CardHeight(PinnedCard card){
        // A second answer can arrive before WPF arranges the first one.
        // ActualHeight is then zero. Measure with the same width as the window.
        card.Surface.Measure(new Size(Theme.CardWidth,Double.PositiveInfinity));
        return Math.Ceiling(Math.Max(card.Surface.DesiredSize.Height,card.Surface.ActualHeight));
    }

    void BuildCard(PinnedCard c){
        var text=Ui.Text(c.Text,Theme.Say,Token.Ink);
        text.TextWrapping=TextWrapping.Wrap;text.TextTrimming=TextTrimming.None;text.VerticalAlignment=VerticalAlignment.Top;
        var scroll=new ScrollViewer{Content=text,MaxHeight=Theme.CardMaxHeight,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,Focusable=false};
        var close=Ui.Glyph("\uE711","Close this answer",delegate{ClosePinned(c);});
        close.VerticalAlignment=VerticalAlignment.Top;close.Margin=Theme.Before;
        var row=new DockPanel();
        DockPanel.SetDock(close,Dock.Right);row.Children.Add(close);row.Children.Add(scroll);
        var surface=new Border{Child=row,CornerRadius=Theme.RadiusSurface,BorderThickness=Theme.Hairline,Padding=Theme.SurfacePad,Cursor=Cursors.SizeAll};
        scroll.Cursor=Cursors.Arrow;
        var view=new Window{Title="Pinned answer",WindowStyle=WindowStyle.None,AllowsTransparency=true,Background=Brushes.Transparent,
            Topmost=true,ShowActivated=false,ShowInTaskbar=false,ResizeMode=ResizeMode.NoResize,Width=Theme.CardWidth,
            SizeToContent=SizeToContent.Height,Content=surface,UseLayoutRounding=true};
        view.SetResourceReference(Window.FontFamilyProperty,"FontSans");view.FontSize=Theme.SizeBody;
        Ui.Paint(view,Window.ForegroundProperty,Token.Ink);
        view.SourceInitialized+=delegate{Overlay.Seal(view,false);};
        // Drag anywhere but the close button to move it; it then keeps that place beside the app.
        surface.MouseLeftButtonDown+=delegate(object s,MouseButtonEventArgs e){
            c.Dragging=true;
            try{view.DragMove();}catch(InvalidOperationException){}
            finally{c.Dragging=false;}
            var now=c.Hwnd==IntPtr.Zero?CardScreen():Overlay.Rect(c.Hwnd);
            var dip=MonitorMap.ToDip(MonitorsNow(),now);
            if(dip!=null){c.Dx=view.Left-(c.FromRight?dip.Right:dip.X);c.Dy=view.Top-dip.Y;}
        };
        c.View=view;c.Body=text;c.Surface=surface;
        Restyle(c);
    }
    void Restyle(PinnedCard c){
        (cfg.CardLarge?Theme.SayLarge:Theme.Say).Apply(c.Body);
        Ui.Paint(c.Surface,Border.BackgroundProperty,cfg.CardStrong?Token.Ground:Token.Raised);
        Ui.Paint(c.Surface,Border.BorderBrushProperty,cfg.CardStrong?Token.Ink:Token.Line);
    }
    void RestyleCards(){foreach(var c in pinned)Restyle(c);}

    // Called by TrackOverlays (pc/features/Marks.cs) with the screen as it is now.
    void TrackCards(MonitorArea[] monitors,int frontPid){
        foreach(var c in pinned.ToArray()){
            if(c.Dragging)continue;
            Box window;
            bool show=!sessionLocked;
            if(c.Hwnd==IntPtr.Zero)window=CardScreen();
            else{
                if(!Overlay.IsWindow(c.Hwnd)){ClosePinned(c);continue;}
                if(!Overlay.Showing(c.Hwnd)){Conceal(c.View);continue;}
                window=Overlay.Rect(c.Hwnd);
                if(frontPid!=0 && frontPid!=c.Pid && frontPid!=SelfPid)show=false;
            }
            var dip=MonitorMap.ToDip(monitors,window);
            if(dip==null){Conceal(c.View);continue;}
            c.View.Left=(c.FromRight?dip.Right:dip.X)+c.Dx;c.View.Top=dip.Y+c.Dy;
            if(show)Reveal(c.View);else Conceal(c.View);
        }
    }

    void ClosePinned(PinnedCard c){
        if(!pinned.Remove(c))return;
        c.View.Close();
        RefreshCardLists();
    }
    void RemoveCards(){
        foreach(var c in pinned.ToArray())c.View.Close();
        pinned.Clear();
        RefreshCardLists();
    }

    // ---- beside the activity and in the companion: pin the answer, close one, close all.
    FrameworkElement CardList(){
        var panel=new StackPanel();
        var card=Ui.Card(panel);
        cardLists.Add(Tuple.Create(card,panel));
        FillCardList(card,panel);
        return card;
    }
    void RefreshCardLists(){foreach(var l in cardLists)FillCardList(l.Item1,l.Item2);}
    void FillCardList(FrameworkElement card,StackPanel panel){
        panel.Children.Clear();
        string text=Demo?"":CardText(answer);
        bool canPin=text.Length>0 && !Busy && !pinned.Any(c=>c.Text==text);
        card.Visibility=Show(canPin || pinned.Count>0);
        if(canPin){
            var pin=Ui.Secondary("Pin answer","Pin the answer beside the app",PinAnswer);
            pin.HorizontalAlignment=HorizontalAlignment.Left;
            panel.Children.Add(pin);
        }
        int n=0;
        foreach(var c in pinned){
            var shown=c;n++;
            var row=new DockPanel();
            var close=Ui.Plain("Close","Close pinned answer "+n,delegate{ClosePinned(shown);});
            DockPanel.SetDock(close,Dock.Right);row.Children.Add(close);
            row.Children.Add(Ui.Text(c.Text.Split('\n')[0],Theme.Body,Token.Ink));
            panel.Children.Add(row);
        }
        if(pinned.Count>1){
            var all=Ui.Plain("Close all","Close all pinned answers",RemoveCards);
            all.HorizontalAlignment=HorizontalAlignment.Left;
            panel.Children.Add(all);
        }
    }

    // ---- self-test (Windows runner): two answers beside the practice app, then
    // closing one, resizing and minimizing the app, a scope change and a new conversation.
    async Task Check_Cards(){
        try{
            await PracticeUp();
            answer="The invoice is 1,240 and due on the 30th. It needs your approval.";PinAnswer();
            answer="The review moved to 3 pm tomorrow.";PinAnswer();
            PinAnswer();
            await Pause();
            Expect(pinned.Count==2 && pinned.All(c=>c.View.IsVisible),"2 pinned answers on screen, got "+pinned.Count(c=>c.View.IsVisible));
            var app=new Rect(practice.Left,practice.Top,practice.ActualWidth,practice.ActualHeight);
            var a=new Rect(pinned[0].View.Left,pinned[0].View.Top,pinned[0].View.ActualWidth,pinned[0].View.ActualHeight);
            var b=new Rect(pinned[1].View.Left,pinned[1].View.Top,pinned[1].View.ActualWidth,pinned[1].View.ActualHeight);
            Expect(!a.IntersectsWith(app) && !b.IntersectsWith(app) && !a.IntersectsWith(b),
                "pinned answers overlap. App "+app+", first "+a+", second "+b);
            foreach(var c in pinned){
                var h=new WindowInteropHelper(c.View).Handle;
                int ex=Overlay.GetWindowLong(h,-20);
                uint affinity;
                Expect((ex&Overlay.ExNoActivate)!=0 && (ex&Overlay.ExTransparent)==0,"a pinned answer takes focus, or no clicks at all");
                Expect(Overlay.GetWindowDisplayAffinity(h,out affinity) && affinity==Overlay.ExcludeFromCapture,"a pinned answer is in the capture");
                Expect(c.Body.Inlines.Count==1 && c.Body.Inlines.FirstInline is Run && c.Body.FontFamily==Theme.Say.Family,"a pinned answer is not plain text in the say type");
            }
            // Long text is bounded; the larger text option applies at once.
            answer=String.Join(" ",Enumerable.Repeat("summary",400));PinAnswer();
            Expect(pinned.Last().Text.Length<=MaxCardChars,"a pinned answer is not bounded");
            ClosePinned(pinned.Last());
            cfg.CardLarge=true;RestyleCards();
            Expect(pinned.All(c=>c.Body.FontSize==Theme.SizeSayLarge),"larger text did not apply");
            cfg.CardLarge=false;RestyleCards();

            // Close only the first: the second stays readable.
            var second=pinned[1];
            ClosePinned(pinned[0]);
            await Pause();
            Expect(pinned.Count==1 && second.View.IsVisible,"closing one answer closed both");
            // The app changes size: the card stays beside it.
            double left=second.View.Left;
            practice.Width+=Theme.S8*2;
            await Pause();
            Expect(second.View.IsVisible && Math.Abs(second.View.Left-left-(second.FromRight?Theme.S8*2:0))<1.5,"the card did not stay beside the resized app");
            // Minimized: hidden. Back: shown.
            practice.WindowState=WindowState.Minimized;
            await Pause();
            Expect(!second.View.IsVisible,"a card stayed up over a minimized app");
            practice.WindowState=WindowState.Normal;practice.Activate();
            await Pause();
            Expect(second.View.IsVisible,"a card did not come back with its app");
            // A scope change: no card and nothing of it in the next task's context.
            Forget();Raise(ScopeChanged);
            Expect(pinned.Count==0 && previous=="","a card or its text outlived a scope change");
            answer="The review moved to 3 pm tomorrow.";PinAnswer();
            NewChat();
            Expect(pinned.Count==0,"a card outlived a new conversation");
        }finally{cfg.CardLarge=false;PracticeDown();}
    }
}
