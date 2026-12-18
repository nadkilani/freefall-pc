using System;
using System.Windows;
using System.Windows.Controls;

partial class Desktop {
    Window lessonWindow;
    Point? lessonPosition;
    int GuideLesson(TaughtStep[] steps,int current){
        int position=current;
        while(!closing && !abortPlaybook && !paused){
            int result=LessonPrompt(steps[position],position,steps.Length,position<current);
            if(result<0)return -1;
            if(result==2 && position>0){position--;continue;}
            if(position==current)return result;
            // Looking back never replays an action or advances the live step.
            position=current;
        }
        return -1;
    }
    // A human advances the lesson. Never treat a displayed marker as a click.
    int LessonPrompt(TaughtStep step,int position,int count,bool previous=false){
        int result=-1;
        var page=new Window{Owner=win,Title="Guide me",Width=Theme.PracticeWidth,ShowInTaskbar=false,
            WindowStartupLocation=WindowStartupLocation.CenterOwner,SizeToContent=SizeToContent.Height};
        Ui.Paint(page,Window.BackgroundProperty,Token.Ground);
        Ui.Paint(page,Window.ForegroundProperty,Token.Ink);
        page.SetResourceReference(Window.FontFamilyProperty,"FontSans");page.FontSize=Theme.SizeBody;
        page.SourceInitialized+=delegate{Chrome(page);};
        var pane=new StackPanel{Margin=Theme.WindowPad};page.Content=pane;
        pane.Children.Add(Ui.FactLine("Step "+(position+1)+" of "+count+"   /   "+BindingName(step)));
        var label=Ui.Text(step.Label,Theme.SayLarge,Token.Ink);
        label.Margin=Theme.NoteGap;label.TextWrapping=TextWrapping.Wrap;pane.Children.Add(label);
        pane.Children.Add(Ui.Note(previous?"Previous instruction. You already confirmed this step. The app may have changed.":"Use the "+step.Role+" yourself, then confirm to continue. Jump Master only points. Move this window if it covers the app."));
        var bar=new WrapPanel{Margin=Theme.Above};
        pane.Children.Add(bar);
        if(position>0)bar.Children.Add(Ui.Plain("Back","Show the previous step",delegate{result=2;page.Close();}));
        bar.Children.Add(Ui.Primary(previous?"Return to current step":position+1==count?"Finish":"Next step",previous?"Return to current step":"Confirm this step",delegate{result=1;page.Close();}));
        if(!previous)bar.Children.Add(Ui.Secondary("Show again","Find this control again",delegate{result=0;page.Close();}));
        bar.Children.Add(Ui.Plain("End lesson","End this lesson",delegate{page.Close();}));
        foreach(Button button in bar.Children)button.Margin=Theme.After;
        if(lessonPosition.HasValue){
            page.WindowStartupLocation=WindowStartupLocation.Manual;
            page.Left=lessonPosition.Value.X;page.Top=lessonPosition.Value.Y;
        }
        page.PreviewKeyDown+=(s,e)=>{
            if(e.Key==System.Windows.Input.Key.Escape){e.Handled=true;page.Close();}
        };
        page.Closing+=delegate{if(page.WindowState==WindowState.Normal && !Double.IsNaN(page.Left) && !Double.IsNaN(page.Top))
            lessonPosition=new Point(page.Left,page.Top);};
        lessonWindow=page;
        try{page.ShowDialog();}finally{lessonWindow=null;}
        return result;
    }
}
