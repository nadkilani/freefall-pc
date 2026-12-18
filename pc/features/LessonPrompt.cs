using System;
using System.Windows;
using System.Windows.Controls;

partial class Desktop {
    Window lessonWindow;
    // A human advances the lesson. Never treat a displayed marker as a click.
    int LessonPrompt(TaughtStep step,int position,int count){
        int result=-1;
        var page=new Window{Owner=win,Title="Guide me",Width=Theme.DialogWidth,ShowInTaskbar=false,
            WindowStartupLocation=WindowStartupLocation.CenterOwner,SizeToContent=SizeToContent.Height};
        Ui.Paint(page,Window.BackgroundProperty,Token.Ground);
        Ui.Paint(page,Window.ForegroundProperty,Token.Ink);
        page.SetResourceReference(Window.FontFamilyProperty,"FontSans");page.FontSize=Theme.SizeBody;
        page.SourceInitialized+=delegate{Chrome(page);};
        var pane=new StackPanel{Margin=Theme.WindowPad};page.Content=pane;
        pane.Children.Add(Ui.FactLine("Step "+(position+1)+" of "+count+"   /   "+BindingName(step)));
        pane.Children.Add(Ui.Text(step.Label,Theme.SayLarge,Token.Ink));
        pane.Children.Add(Ui.Note("Use the "+step.Role+" yourself, then confirm to continue. Jump Master only points. Move this window if it covers the app."));
        var bar=new WrapPanel{Margin=Theme.Above};
        pane.Children.Add(bar);
        bar.Children.Add(Ui.Primary(position+1==count?"Finish":"Next step","Confirm this step",delegate{result=1;page.Close();}));
        bar.Children.Add(Ui.Secondary("Show again","Find this control again",delegate{result=0;page.Close();}));
        bar.Children.Add(Ui.Plain("End lesson","End this lesson",delegate{page.Close();}));
        lessonWindow=page;
        try{page.ShowDialog();}finally{lessonWindow=null;}
        return result;
    }
}
