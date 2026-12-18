using System;
using System.Diagnostics;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Media;

partial class Desktop {
    readonly Stopwatch glide=new Stopwatch();
    double scrollFrom,scrollGoal,scrollDuration;
    string currentSection;

    void Init_SettingsMotion(){
        Ui.Role(SectionPicker,Ui.RoleSecondary);
        Ui.Role(SettingsTop,Ui.RolePlain);
        SettingsTop.Click+=delegate{ScrollSettings(0,180);};
        SectionPicker.Click+=delegate{SectionMenu();};
        Prefs.ScrollChanged+=(s,e)=>{if(e.OriginalSource==Prefs)RefreshSection();};
        Prefs.IsVisibleChanged+=delegate{StopSettingsMotion();if(Prefs.IsVisible)RefreshSection();};
        Prefs.PreviewMouseDown+=delegate{StopSettingsMotion();};
        Prefs.PreviewTouchDown+=delegate{StopSettingsMotion();};
        Prefs.PreviewMouseWheel+=SettingsWheel;
        win.PreviewKeyDown+=(s,e)=>{
            if(!Prefs.IsVisible)return;
            StopSettingsMotion();
            if(Keyboard.Modifiers!=ModifierKeys.Control || (e.Key!=Key.F && e.Key!=Key.S))return;
            e.Handled=true;
            if(e.IsRepeat)return;
            if(openRecorder!=null && openRecorder.IsKeyboardFocusWithin){
                openNote.Text="Shortcut unchanged. Press Tab to leave this field before using Ctrl + S or Ctrl + F.";
                openNote.Visibility=Visibility.Visible;
                return;
            }
            if(e.Key==Key.F)SectionMenu();
            else Store();
        };
        win.Loaded+=delegate{if(openRecorder!=null)openRecorder.LostKeyboardFocus+=delegate{ShowOpenChoice();};};
        AppClosing+=StopSettingsMotion;
    }
    void SectionMenu(){
        var menu=new ContextMenu{PlacementTarget=SectionPicker,Placement=PlacementMode.Bottom};
        foreach(var section in sections.OrderBy(x=>x.Order)){
            if(String.IsNullOrEmpty(section.Title) || section.View==null || !section.View.IsVisible)continue;
            var item=new MenuItem{Header=section.Title,IsChecked=section.Title==currentSection};
            item.Click+=delegate{JumpSettings(section,true);};
            menu.Items.Add(item);
        }
        menu.IsOpen=true;
    }
    void JumpSettings(SettingsSection s,bool animate){
        if(s.View==null || !s.View.IsVisible)return;
        ScrollSettings(s.View.TranslatePoint(new Point(),Sections).Y,animate?185:0);
    }
    void RefreshSection(){
        var current=sections.Where(s=>!String.IsNullOrEmpty(s.Title) && s.View!=null && s.View.IsVisible)
            .OrderBy(s=>s.Order).LastOrDefault(s=>s.View.TranslatePoint(new Point(),Sections).Y<=Prefs.VerticalOffset+1 ||
                (Prefs.ScrollableHeight>0 && Prefs.VerticalOffset>=Prefs.ScrollableHeight-1));
        currentSection=current==null?"Sections":current.Title;
        string label=currentSection+"   ▾";
        if(!Object.Equals(SectionPicker.Content,label))SectionPicker.Content=label;
        SettingsTop.Visibility=Prefs.VerticalOffset>1?Visibility.Visible:Visibility.Hidden;
    }
    void SettingsWheel(object sender,MouseWheelEventArgs e){
        if(e.Handled || Keyboard.Modifiers!=ModifierKeys.None || e.Delta==0)return;
        // A nested text area keeps the wheel until it reaches its boundary.
        for(var el=e.OriginalSource as DependencyObject;el is Visual && el!=Prefs;el=VisualTreeHelper.GetParent(el)){
            var inner=el as ScrollViewer;
            if(inner!=null && (e.Delta<0?inner.VerticalOffset<inner.ScrollableHeight:inner.VerticalOffset>0)){
                StopSettingsMotion();return;
            }
        }
        int lines=SystemParameters.WheelScrollLines;
        e.Handled=true;
        if(lines==0)return;
        double pixels=lines<0?Prefs.ViewportHeight*.9:Math.Min(Prefs.ViewportHeight*.9,lines*22.0);
        double step=-e.Delta/120d*pixels;
        // Accumulate successive wheel ticks. A reversal brakes immediately.
        double remaining=scrollGoal-Prefs.VerticalOffset;
        double start=glide.IsRunning && step*remaining>0?scrollGoal:Prefs.VerticalOffset;
        ScrollSettings(start+step,Math.Abs(e.Delta)<120?55:135);
    }
    void ScrollSettings(double offset,double ms){
        StopSettingsMotion();
        scrollGoal=Math.Max(0,Math.Min(offset,Prefs.ScrollableHeight));
        scrollFrom=Prefs.VerticalOffset;
        if(ms<=0 || !SystemParameters.ClientAreaAnimation || Math.Abs(scrollGoal-scrollFrom)<2){
            Prefs.ScrollToVerticalOffset(scrollGoal);return;
        }
        scrollDuration=ms;
        glide.Restart();
        CompositionTarget.Rendering+=GlideFrame;
    }
    void GlideFrame(object sender,EventArgs e){
        if(!Prefs.IsVisible || closing){StopSettingsMotion();return;}
        double t=Math.Min(1,glide.Elapsed.TotalMilliseconds/scrollDuration);
        Prefs.ScrollToVerticalOffset(scrollGoal+(scrollFrom-scrollGoal)*Math.Pow(1-t,3));
        if(t>=1)StopSettingsMotion();
    }
    void StopSettingsMotion(){
        if(!glide.IsRunning)return;
        CompositionTarget.Rendering-=GlideFrame;
        glide.Reset();
    }
    async System.Threading.Tasks.Task Check_SettingsMotion(){
        Edit();
        await Settle();
        try{
            if(!Prefs.IsVisible || !Save.IsVisible || !SectionPicker.IsVisible)throw new Exception("Settings layout");
            ScrollSettings(Prefs.ScrollableHeight+1,0);
            await Settle();
            if(Prefs.ScrollableHeight-Prefs.VerticalOffset>1 || !Save.IsVisible)throw new Exception("Settings end");
            ScrollSettings(0,180);
        }finally{Back();}
        if(glide.IsRunning)throw new Exception("Settings animation outlived page");
    }
}
