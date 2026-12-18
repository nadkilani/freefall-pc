using System;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Shapes;
using System.Windows.Threading;
using System.Threading.Tasks;
using System.Runtime.InteropServices;

partial class Desktop {
    [DllImport("user32.dll")] static extern bool SetWindowDisplayAffinity(IntPtr hwnd, uint affinity);
    bool Floating {get{return bubble!=null && bubble.IsVisible;}}
    bool expanded, reviewing, syncing, replacing;
    string summon="", currentTask="", response="", lastError="";
    TextBox draft;
    TextBlock caption, result, watermark, draftWarning;
    StackPanel panel;
    Button listen, submit, halt, actionMode, target, hideBar;
    Border card;
    Ellipse liveDot;
    volatile int audioLevel;
    Button chevron, openReply;
    static bool SendKey(Key key,ModifierKeys modifiers){
        return key==Key.Enter && (modifiers==ModifierKeys.None || modifiers==ModifierKeys.Control);
    }
    void UpdateSubmit(){
        submit.IsEnabled=draft.IsEnabled && !String.IsNullOrWhiteSpace(draft.Text);
    }
    Point dragStart;
    bool dragArmed;
    int dock=1;

    // While Live or Drive works the bar is one line instead (the 17 December mock-up): the
    // level meter, the state word over the request being done, Mute (or Pause) and End (or Stop).
    DockPanel workBar;
    StackPanel workMeter, barBody;
    TextBlock workState, workSep, workLine;
    Button workUndo, workType, workHold, workEnd;
    bool workTyping;   // the person opened the field to type to Live or change the task
    const int WorkLineChars=26;

    // The companion: a single bar (the live dot, the field, send), a fact line
    // under it (state, mode, app) and, when expanded, the reply and feature blocks.
    // Same palette as the main window. No orb. One soft shadow under it, the only
    // shadow in the app, in the transparent room around the bar.
    void CreateCompanion(){
        bubble=new Window{Title="Jump Master companion",Width=Theme.CompanionWidth+Theme.ShadowRoom.Left+Theme.ShadowRoom.Right,SizeToContent=SizeToContent.Height,
            WindowStyle=WindowStyle.None,ResizeMode=ResizeMode.NoResize,AllowsTransparency=true,
            Background=null,Topmost=true,ShowInTaskbar=true,UseLayoutRounding=true};
        bubble.SetResourceReference(Window.FontFamilyProperty,"FontSans");bubble.FontSize=Theme.SizeBody;
        Ui.Paint(bubble,Window.ForegroundProperty,Token.Ink);
        bubble.SourceInitialized+=delegate{if(!Demo)SetWindowDisplayAffinity(new WindowInteropHelper(bubble).Handle,0x11);};
        card=new Border{CornerRadius=Theme.RadiusSurface,BorderThickness=Theme.Hairline,Padding=Theme.SurfacePad,Cursor=Cursors.SizeAll};
        Ui.Paint(card,Border.BackgroundProperty,Token.Raised);Ui.Paint(card,Border.BorderBrushProperty,Token.Line);
        card.Effect=Theme.BarShadow();
        bubble.Content=new Border{Padding=Theme.ShadowRoom,Child=card};
        var layers=new Grid();card.Child=layers;
        var body=barBody=new StackPanel{Cursor=Cursors.Arrow};layers.Children.Add(body);
        layers.Children.Add(CreateWorkBar());
        // Drag the bar by any empty part of it to dock at the left, middle or right of the top edge
        // of any display (pc/features/Displays.cs).
        // No mouse capture, so clicks on the reply and the buttons still arrive.
        card.MouseLeftButtonDown+=(s,e)=>{dragStart=System.Windows.Forms.Cursor.Position.ToPoint();dragArmed=true;};
        card.MouseMove+=(s,e)=>{
            if(!dragArmed)return;
            if(e.LeftButton!=MouseButtonState.Pressed){dragArmed=false;return;}
            var p=System.Windows.Forms.Cursor.Position.ToPoint();
            if((p-dragStart).Length<6)return;
            dragArmed=false;bubble.DragMove();
            DockDropped();
            PositionBar();
        };
        card.MouseLeftButtonUp+=delegate{dragArmed=false;};

        var bar=new DockPanel();body.Children.Add(bar);
        liveDot=new Ellipse{Width=Theme.DotSize,Height=Theme.DotSize,Margin=Theme.After,VerticalAlignment=VerticalAlignment.Center};
        bar.Children.Add(liveDot);
        hideBar=Ui.Glyph("\uE711","Hide the companion",HideCompanion);
        chevron=Ui.Glyph("\uE70D","Show or hide the reply",delegate{Expand(!expanded);});
        submit=Ui.AsGlyph(Ui.Primary("\uE74A","Send",async delegate{await SubmitBar();}),"Send (Enter)");
        submit.Padding=Theme.NoBorder;submit.MinWidth=submit.MinHeight=0;submit.Width=submit.Height=Theme.SendSize;submit.VerticalAlignment=VerticalAlignment.Center;
        listen=Ui.Glyph("\uE720","Talk (Ctrl + D)",ToggleTalk);
        halt=Ui.Role(Ui.Primary("Stop","Stop task",delegate{Stop();}),Ui.RoleLive);
        barPause=Ui.Plain("Pause","Pause or resume task",PauseOrResume);
        VoiceSetup();LiveBarSetup();
        foreach(var b in new[]{hideBar,chevron,connect,mute,liveBar,liveMuteBar,halt,barPause,submit,listen}){DockPanel.SetDock(b,Dock.Right);bar.Children.Add(b);}
        foreach(var b in new[]{connect,mute,liveBar,liveMuteBar,halt,barPause})b.Padding=Theme.GlyphPad;
        var input=new Grid();bar.Children.Add(input);
        // Enter is handled by the companion. Keep every pasted line and let
        // the destination validate the whole request before submitting it.
        draft=new TextBox{Background=Brushes.Transparent,BorderThickness=Theme.NoBorder,Padding=Theme.NoBorder,
            TextWrapping=TextWrapping.Wrap,MaxHeight=Theme.DraftMax,AcceptsReturn=true,VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
        System.Windows.Automation.AutomationProperties.SetName(draft,"Ask Jump Master");
        System.Windows.Automation.AutomationProperties.SetHelpText(draft,"Enter sends. Shift + Enter starts a new line.");
        draft.PreviewKeyDown+=PointByNumber;
        draft.PreviewKeyDown+=ReviewPrivateDraft;
        watermark=Ui.Text("Ask Jump Master",Theme.Body,Token.InkFaint);watermark.Margin=Theme.CaretNudge;watermark.IsHitTestVisible=false;
        input.Children.Add(draft);input.Children.Add(watermark);
        // Validation belongs to this draft. The task that is already
        // running can still produce a reply or a real error of its own.
        draftWarning=Ui.FactLine();draftWarning.Visibility=Visibility.Collapsed;
        draftWarning.Margin=Theme.NoteGap;body.Children.Add(draftWarning);
        draft.TextChanged+=delegate{
            UpdateSubmit();
            draftWarning.Visibility=Visibility.Collapsed;
            watermark.Visibility=Show(draft.Text.Length==0);
            if(syncing)return;
            Prompt.Text=draft.Text;
        };

        panel=new StackPanel();body.Children.Add(panel);
        result=Ui.Text("",Theme.Say,Token.Ink);result.TextWrapping=TextWrapping.Wrap;result.TextTrimming=TextTrimming.CharacterEllipsis;
        result.MaxHeight=Theme.ReplyMax;
        openReply=Ui.Plain("","Open the full activity",Restore);
        openReply.Content=result;openReply.Padding=Theme.NoBorder;openReply.Margin=Theme.NoteGap;
        openReply.HorizontalContentAlignment=HorizontalAlignment.Stretch;
        panel.Children.Add(openReply);
        // Feature blocks (AddCompanionCard), under the reply.
        companionHost=new StackPanel();panel.Children.Add(companionHost);FillCompanion();

        var options=new DockPanel();
        var optionsRule=new Border{Child=options,BorderThickness=Theme.RuleAbove,Padding=Theme.CompanionFootPad,Margin=Theme.NoteGap};
        Ui.Paint(optionsRule,Border.BorderBrushProperty,Token.Line);
        body.Children.Add(optionsRule);
        var home=Ui.Glyph("\uE8A7","Open Jump Master",Restore);
        DockPanel.SetDock(home,Dock.Right);options.Children.Add(home);
        var clear=Ui.Glyph("\uE710","New task",delegate{if(!Busy){NewChat();Expand(true);}});
        DockPanel.SetDock(clear,Dock.Right);options.Children.Add(clear);
        // One fact line, evenly spaced: state · mode · app. A StackPanel, so nothing stretches into a gap.
        var facts=new StackPanel{Orientation=Orientation.Horizontal,VerticalAlignment=VerticalAlignment.Center};
        options.Children.Add(facts);
        caption=Ui.Text("Ready",Theme.Small,Token.InkSoft);caption.MaxWidth=Theme.CompanionWidth/3;
        facts.Children.Add(caption);
        actionMode=Ui.Plain("Dry run","Choose how Jump Master helps",ChooseMode);actionMode.Padding=Theme.NoBorder;
        target=Ui.Plain("Screen","Choose the app to share",ChooseTarget);target.Padding=Theme.NoBorder;target.MaxWidth=Theme.CompanionWidth/3;
        facts.Children.Add(Sep());facts.Children.Add(actionMode);facts.Children.Add(Sep());facts.Children.Add(target);
        foreach(var b in new[]{actionMode,target})b.FontSize=Theme.SizeSmall;
        hideBar.ToolTip=summon==""?"Hide the companion":"Hide the companion ("+summon+" opens it again)";
        bubble.PreviewKeyDown+=FindAppKey;
        bubble.PreviewKeyDown+=QuestionKey;
        bubble.PreviewKeyDown+=async(s,e)=>{
            if(e.Key==Key.D && Keyboard.Modifiers==ModifierKeys.Control){e.Handled=true;if(!e.IsRepeat)ToggleTalk();}
            if(SendKey(e.Key,Keyboard.Modifiers) && draft.IsKeyboardFocusWithin){e.Handled=true;if(!e.IsRepeat)await SubmitBar();}
            if(e.Key==Key.Escape){
                e.Handled=true;ClearMark();Silence();
                if(workTyping){
                    workTyping=false;
                    if(recording)EndVoice();
                    if(live)Disconnect("");
                    QuietBar(barAside);UpdateFloat();return;
                }
                if(live)Disconnect("");else if(recording)EndVoice();else if(expanded)Expand(false);else if(!Busy)HideCompanion();
            }
        };
        bubble.Closing+=(s,e)=>{if(!closing){e.Cancel=true;HideCompanion();}};
    }
    DockPanel CreateWorkBar(){
        workBar=new DockPanel{Height=Theme.CompanionBarHeight-Theme.Hairline.Top-Theme.Hairline.Bottom,Cursor=Cursors.Arrow,Visibility=Visibility.Collapsed};
        workMeter=new StackPanel{Orientation=Orientation.Horizontal,Height=Theme.BarMeterHeight,VerticalAlignment=VerticalAlignment.Center,Margin=Theme.WorkGap};
        LiveMeterBars(workMeter,4,Theme.BarMeterHeight);
        DockPanel.SetDock(workMeter,Dock.Left);workBar.Children.Add(workMeter);
        workEnd=Ui.Role(Ui.Primary("End","End live voice",delegate{if(liveOn || livePending)StartOrEndLive();else Stop();}),Ui.RoleLive);
        workHold=Ui.Secondary("Mute","Mute or unmute the microphone",delegate{if(liveOn)ToggleLiveMute();else PauseOrResume();});
        // The keyboard: a square bordered icon button, as high as Mute.
        workType=Ui.AsGlyph(Ui.Secondary("\uE765","Type instead",delegate{
            workTyping=true;UpdateFloat();QuietBar(false);bubble.Activate();draft.Focus();
        }),"Type instead");
        workUndo=Ui.AsGlyph(Ui.Secondary("\uE7A7","Undo last Live step",delegate{UndoLiveStep();}),"Undo last Live step");
        // Keep the adjacent keyboard target fixed across Mute/Unmute and Pause/Resume.
        workHold.MinWidth=Theme.WorkToggleWidth;
        foreach(var b in new[]{workType,workUndo}){
            b.FontSize=Theme.SizeWorkGlyph;b.Padding=Theme.NoBorder;
            b.Width=b.Height=Theme.ControlHeight;b.MinWidth=0;
            b.Resources["RadiusControl"]=Theme.RadiusSurface;
        }
        workUndo.Visibility=Visibility.Collapsed;
        foreach(var b in new[]{workEnd,workHold,workType,workUndo}){
            DockPanel.SetDock(b,Dock.Right);b.Margin=Theme.Before;b.VerticalAlignment=VerticalAlignment.Center;workBar.Children.Add(b);
        }
        foreach(var b in new[]{workEnd,workHold}){b.FontWeight=FontWeights.Medium;b.Resources["RadiusControl"]=Theme.RadiusSurface;}
        // One line, centred: the state word, then what was heard, cut short with an ellipsis.
        var what=new DockPanel{VerticalAlignment=VerticalAlignment.Center,MinWidth=Theme.WorkWhatMin,LastChildFill=true};
        workState=Ui.Text("Listening",Theme.BodyStrong,Token.Ink);workState.VerticalAlignment=VerticalAlignment.Center;
        workSep=Sep();workSep.VerticalAlignment=VerticalAlignment.Center;
        workLine=Ui.Text("",Theme.Small,Token.InkSoft);
        workLine.TextWrapping=TextWrapping.NoWrap;workLine.TextTrimming=TextTrimming.CharacterEllipsis;workLine.VerticalAlignment=VerticalAlignment.Center;
        DockPanel.SetDock(workState,Dock.Left);DockPanel.SetDock(workSep,Dock.Left);
        what.Children.Add(workState);what.Children.Add(workSep);what.Children.Add(workLine);
        workBar.Children.Add(what);
        return workBar;
    }
    // The working bar for the state now: Live (meter, state word, what was heard, Mute, End)
    // or a task in Drive (Working or Paused, the task, Pause, Stop).
    void ShowWorkBar(){
        if(workBar==null)return;
        bool work=barAside && (liveOn || livePending || Busy || paused) && !workTyping;
        barBody.Visibility=Show(!work);workBar.Visibility=Show(work);
        card.Padding=work?Theme.WorkPad:Theme.SurfacePad;
        card.CornerRadius=work?Theme.RadiusBar:Theme.RadiusSurface;
        if(!work)return;
        bool voice=liveOn || livePending;
        workMeter.Visibility=Show(liveOn && !liveMuted);
        LiveMeterDraw(workMeter);
        workState.Text=voice?(liveOn?liveWord:"Starting"):Busy && cancelled?(paused?"Pausing":"Stopping"):paused?"Paused":"Working";
        bool reply=voice && liveShowReply && (liveWord=="Speaking" || !cfg.LiveSpeak) && !String.IsNullOrWhiteSpace(SaidReply.Text);
        string line=voice?(reply?SaidReply.Text:liveHeard):currentTask;
        workLine.Text=String.IsNullOrWhiteSpace(line)?(voice?"Say what you want done":""):reply?LiveRules.Tail(line,WorkLineChars):Quoted(LiveRules.Tail(line,WorkLineChars));
        if(voice && ConnectionStep!=""){
            line=ConnectionStep;
            workLine.Text=line;
        }else if(voice && liveMuted){
            line=liveSharedView.Length>0?LiveViewLabel():"Microphone off";
            workLine.Text=line;
        }
        workLine.ToolTip=String.IsNullOrWhiteSpace(line)?null:line;
        workLine.Visibility=Show(workLine.Text.Length>0);
        workSep.Visibility=workLine.Visibility;
        workHold.Content=voice?(liveMuted?"Unmute":"Mute"):paused?"Resume":"Pause";
        workHold.Visibility=voice?Show(liveOn):PauseTask.Visibility;
        workHold.IsEnabled=voice || PauseTask.IsEnabled;
        if(voice)NameMicButton(workHold);
        else{
            workHold.ToolTip=paused?"Resume task":"Pause task";
            System.Windows.Automation.AutomationProperties.SetName(workHold,(string)workHold.ToolTip);
        }
        workEnd.Content=voice?"End":"Stop";
        System.Windows.Automation.AutomationProperties.SetName(workEnd,voice?"End live voice":"Stop task");
        workEnd.ToolTip=voice?"End live voice":"Stop task";
        workType.Visibility=Show(voice?liveOn:!paused && !cancelled);
        workUndo.Visibility=Show(voice && liveOn && liveUndoCount>0);
        workType.ToolTip=voice?"Type instead":"Change the task";
        System.Windows.Automation.AutomationProperties.SetName(workType,voice?"Type instead":"Change the task");
    }
    static TextBlock Sep(){
        var t=Ui.Text("·",Theme.Small,Token.InkSoft);t.Margin=Theme.Between;
        return t;
    }
    // A capture-excluded companion is still a real window for hit testing. Move
    // only our bar, then verify its physical bounds before releasing the batch.
    bool MoveBarClear(System.Collections.IList points){
        if(!Floating)return true;
        var h=new WindowInteropHelper(bubble).Handle;
        Func<bool> clear=delegate{
            var rect=Overlay.Rect(h);
            if(rect==null)return false;
            foreach(System.Collections.IList p in points){
                if(rect.Contains(Convert.ToDouble(p[0]),Convert.ToDouble(p[1])))return false;
            }
            return true;
        };
        if(clear())return true;
        if(reviewing || workTyping || dragArmed || bubble.IsMouseCaptureWithin)return false;
        var screen=System.Windows.Forms.Screen.FromHandle(h).WorkingArea;
        var work=DisplayLayout.ToDip(new ScreenArea(screen.X,screen.Y,screen.Width,screen.Height),SystemScale());
        if(work==null)return false;
        var old=new Point(bubble.Left,bubble.Top);
        try{
            foreach(int slot in new[]{2,0,1}){
                var pos=DisplayLayout.Dock(work,bubble.ActualWidth,bubble.ActualHeight,slot);
                if(pos==null)continue;
                bubble.Left=pos.X;bubble.Top=pos.Y;
                if(clear())return true;
                bubble.Top=Math.Max(work.Y,work.Bottom-bubble.ActualHeight-DisplayLayout.DockGap);
                if(clear())return true;
            }
        }finally{
            if(!clear()){bubble.Left=old.X;bubble.Top=old.Y;}
        }
        return false;
    }
    void PositionBar(){
        var at=DockAt(bubble.Width,bubble.ActualHeight);
        bubble.Top=at.Y;
        bubble.Left=at.X;
    }
    void ChooseMode(){ChooseMode(actionMode);}
    void ChooseTarget(){ChooseTarget(target);}
    void ChooseMode(UIElement at){
        if(Demo){Restore();Edit();return;}
        var menu=new ContextMenu();
        foreach(int i in Enumerable.Range(0,Modes.Length)){
            var item=new MenuItem{Header=ModeNames[i],IsChecked=i==mode};
            item.Click+=delegate{SetMode(i);UpdateFloat();};menu.Items.Add(item);
        }
        menu.PlacementTarget=at;menu.IsOpen=true;
    }
    void ChooseTarget(UIElement at){
        if(Demo){Restore();Edit();return;}
        var menu=new ContextMenu{MaxHeight=410};
        var find=new MenuItem{Header="Find an app",InputGestureText="Ctrl + K",IsEnabled=CanFindApp()};
        find.Click+=delegate{FindApp();};
        menu.Items.Add(find);menu.Items.Add(new Separator());
        string identity=Scope.SelectedIndex>0?identities[Scope.SelectedIndex]:"";
        Apps();
        Scope.SelectedIndex=identities.IndexOf(identity);
        UpdateFloat();
        AddWatchChoice(menu,identity);
        foreach(int i in Enumerable.Range(0,identities.Count)){
            var item=new MenuItem{Header=Scope.Items[i].ToString().Replace("   ·   "," · "),IsChecked=i==Scope.SelectedIndex};
            item.Click+=delegate{Scope.SelectedIndex=i;UpdateFloat();};menu.Items.Add(item);
        }
        menu.PlacementTarget=at;menu.IsOpen=true;
    }
    void ToggleTalk(){
        if(live || paused)return;
        if(recording)EndVoice();else if(speech==null){Expand(true);BeginVoice(false);}
    }
    async Task SubmitBar(){
        if(speech!=null || reviewing || replacing || paused || previewCancel!=null || String.IsNullOrWhiteSpace(draft.Text))return;
        workTyping=false;
        if(Busy){
            if(CorrectTask(draft.Text))return;  // a change of the running task (features/Correction.cs)
        }
        // Live and in-place corrections have their own limits. Validate a
        // replacement before stopping the task it would replace.
        string submitted=draft.Text;
        if(Busy && HoldPrivateReply(submitted))return;
        if(submitted.Trim().Length>3000){
            workTyping=Busy;
            draftWarning.Text=Busy?"No replacement sent. Shorten your task to 3,000 characters or fewer.":
                "Nothing sent. Shorten your task to 3,000 characters or fewer.";
            draftWarning.Visibility=Visibility.Visible;
            Expand(true);
            return;
        }
        if(Busy){
            replacing=true;Stop();
            try{while(Busy)await Task.Delay(50);}finally{replacing=false;}
            if(draft.Text!=submitted)return; // Edits made during Stop need a new Enter.
        }
        if(!closing && Floating)await Run();
    }
    void Compact(){
        if(WorkspaceHolds(Compact))return;
        if(Prefs.Visibility==Visibility.Visible || reviewing)return;
        if(bubble==null)CreateCompanion();
        PositionBar();bubble.Show();SetWindowDisplayAffinity(new WindowInteropHelper(bubble).Handle,Demo?0u:0x11u);win.Hide();bubble.Activate();Expand(true);
        WarmSoon();   // Live from here starts on a worker that has loaded (features/WarmWorker.cs)
        if(cfg.OfflineSpeech && speechHelper==null)PrepareDictation();
    }
    // Hiding the companion keeps a hands-free session going; Esc, End and Stop end it.
    void HideCompanion(){
        EndVoice();Silence();ClearMark();
        if(Busy){Expand(false);return;}
        bubble.Hide();
    }
    void Expand(bool open){
        expanded=open;
        chevron.ToolTip=open?"Collapse details":"Show details";
        System.Windows.Automation.AutomationProperties.SetName(chevron,(string)chevron.ToolTip);
        chevron.Content=open?"\uE70E":"\uE70D";panel.Visibility=Show(open);UpdateFloat();
        if(open && !barAside){draft.Focus();draft.CaretIndex=draft.Text.Length;}   // never while Live or Drive acts
    }
    void Caption(string text){
        if(caption==null)return;
        caption.Text=text;caption.ToolTip=text;
    }
    void SyncDraft(){
        if(draft==null || draft.Text==Prompt.Text)return;
        syncing=true;draft.Text=Prompt.Text;draft.CaretIndex=draft.Text.Length;syncing=false;
    }
    void UpdateFloat(){
        UpdateAskKey();
        if(bubble==null || closing)return;
        SyncDraft();
        Caption(Captioned(paused?"Paused":recording?"Listening":Busy?currentTask:lastError!=""?"Problem":cancelled?"Stopped":finished?"Done":"Ready",
            paused?StateAttention:recording?StateListening:Busy?StateBusy:lastError!=""?StateAttention:StateIdle));
        // Live: the dot, the state and Stop take the signal colour; Stop is the one filled button.
        halt.Visibility=Show(Busy || paused || previewCancel!=null);
        barPause.Visibility=PauseTask.Visibility;barPause.Content=PauseTask.Content;barPause.IsEnabled=PauseTask.IsEnabled;
        draft.IsEnabled=listen.IsEnabled=!paused && !(Busy && cancelled) && previewCancel==null;
        UpdateSubmit();
        Ui.Role(submit,Busy || paused?Ui.RolePlain:Ui.RolePrimary);
        Ui.Paint(liveDot,Shape.FillProperty,Busy?Token.Signal:Token.InkFaint);
        Ui.Paint(caption,TextBlock.ForegroundProperty,Busy?Token.Signal:Token.InkSoft);
        actionMode.Content=Demo?"Offline demo":ModeNames[mode]+"  ⌄";
        string scope=(Scope.SelectedItem??"Choose app").ToString().Split('·')[0].Trim();
        target.Content=Demo?scope:(scope.Length>17?scope.Substring(0,16)+"…":scope)+"  ⌄";
        target.ToolTip=Demo?"The offline demo uses a simulated screen":"Choose the app to share";
        actionMode.IsEnabled=target.IsEnabled=!Busy && !paused && !Demo;
        result.Text=lastError!=""?lastError:response;openReply.Visibility=Show(result.Text.Length>0);
        System.Windows.Automation.AutomationProperties.SetHelpText(openReply,result.Text);
        watermark.Text=Busy?"Change the task":finished?"Ask a follow-up":"Ask Jump Master";
        if(recording)Ui.Paint(listen,Control.BackgroundProperty,Token.Line);else listen.Background=Brushes.Transparent;
        LiveControls();LiveBarShow();ShowWorkBar();
        string action=liveOn?"Send to Live":Busy?"Change task":"Send";
        submit.ToolTip=action+" (Enter). Shift + Enter starts a new line.";
        System.Windows.Automation.AutomationProperties.SetName(submit,action);
    }
}

static class ScreenPoint {
    public static Point ToPoint(this System.Drawing.Point p){return new Point(p.X,p.Y);}
}
