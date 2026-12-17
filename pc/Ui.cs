using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;

// The component kit. Feature files build their controls here instead of
// setting colours, fonts or spacing themselves (pc/ARCHITECTURE.md, "Looks and words").
// Every builder takes an optional palette: Theme.Desk (main window, the
// default) or Theme.Float (companion). Rules: at most one Primary button is
// visible in a window at a time; every button has an accessible name.
static class Ui {
    // The Button style of Main.xaml, set once the window is loaded.
    public static Style ButtonStyle;

    static Palette Of(Palette p){return p??Theme.Desk;}

    static Button Make(object content,string name,Action click){
        var b=new Button{Content=content};
        if(ButtonStyle!=null)b.Style=ButtonStyle;
        AutomationProperties.SetName(b,name);
        if(click!=null)b.Click+=delegate{click();};
        return b;
    }

    // The one main action in view: filled with the Strong token.
    public static Button Primary(string text,string name,Action click,Palette palette=null){
        var p=Of(palette);var b=Make(text,name,click);
        b.Background=p.Strong;b.Foreground=p.InkOnStrong;
        return b;
    }
    // Any other action with a label.
    public static Button Secondary(string text,string name,Action click,Palette palette=null){
        var p=Of(palette);var b=Make(text,name,click);
        b.Background=p.Control;b.Foreground=p.InkControl;
        return b;
    }
    // A quiet action without a fill: a short label, shown with its name as a tooltip.
    public static Button Plain(string text,string name,Action click,Palette palette=null){
        var p=Of(palette);var b=Make(text,name,click);
        b.Background=Brushes.Transparent;b.Foreground=p.InkControl;
        b.FontFamily=Theme.Text;b.FontSize=Theme.SizeSmall;b.Padding=Theme.ToolPad;
        if(name!=text)b.ToolTip=name;
        return b;
    }
    // A Plain button showing one Segoe MDL2 Assets glyph; the name is its tooltip and accessible name.
    public static Button Glyph(string glyph,string name,Action click,Palette palette=null){
        var b=Plain(glyph,name,click,palette);
        b.FontFamily=Theme.Glyphs;b.FontSize=Theme.SizeGlyph;b.ToolTip=name;
        return b;
    }

    public static TextBox TextField(string name,int maxLength,Palette palette=null){
        var t=new TextBox{MaxLength=maxLength};
        AutomationProperties.SetName(t,name);
        if(palette!=null && palette!=Theme.Desk){
            t.Background=palette.Field;t.Foreground=palette.InkField;t.BorderBrush=palette.Line;t.CaretBrush=palette.Caret;
        }
        return t;
    }
    public static TextBox TextArea(string name,int maxLength,Palette palette=null){
        var t=TextField(name,maxLength,palette);
        t.TextWrapping=TextWrapping.Wrap;t.AcceptsReturn=true;t.Height=Theme.AreaHeight;
        t.VerticalScrollBarVisibility=ScrollBarVisibility.Auto;
        return t;
    }
    public static PasswordBox SecretField(string name,int maxLength){
        var t=new PasswordBox{MaxLength=maxLength};
        AutomationProperties.SetName(t,name);
        return t;
    }
    public static CheckBox Toggle(string text){
        return new CheckBox{Content=text};
    }
    public static ComboBox Choice(string name,IEnumerable<string> items){
        var c=new ComboBox{Height=Theme.ChoiceHeight};
        AutomationProperties.SetName(c,name);
        if(items!=null)foreach(var item in items)c.Items.Add(item);
        return c;
    }

    // Text in one of the Theme text styles.
    public static TextBlock Text(string text,TextStyle style,SolidColorBrush ink){
        var t=new TextBlock{Text=text,FontFamily=style.Family,FontSize=style.Size,FontWeight=style.Weight,Foreground=ink,
            VerticalAlignment=VerticalAlignment.Center,TextTrimming=TextTrimming.CharacterEllipsis};
        return t;
    }
    // The label above a field: says what the value is.
    public static TextBlock FieldLabel(string text){
        return new TextBlock{Text=text,Margin=Theme.FieldGap};
    }
    // Muted helper text. Only for a line that changes a choice the person makes.
    public static TextBlock Note(string text,Palette palette=null){
        return new TextBlock{Text=text,Foreground=Of(palette).InkNote,TextWrapping=TextWrapping.Wrap,Margin=Theme.NoteGap};
    }
    // One line of facts joined by " · " (empty facts are left out). Prefer this to a grid of labelled tiles.
    public static TextBlock FactLine(params string[] facts){return FactLine(null,facts);}
    public static TextBlock FactLine(Palette palette,params string[] facts){
        return new TextBlock{Text=Facts(facts),Foreground=Of(palette).InkMuted,TextWrapping=TextWrapping.Wrap};
    }
    public static string Facts(params string[] facts){
        return String.Join(" · ",facts.Where(f=>!String.IsNullOrWhiteSpace(f)).Select(f=>f.Trim()));
    }
    // A titled group of controls (the settings page is a list of these). No title: no heading.
    public static StackPanel Section(string title,bool first,params UIElement[] body){
        var s=new StackPanel();
        if(!String.IsNullOrEmpty(title))s.Children.Add(new TextBlock{Text=title,Margin=first?Theme.SectionFirst:Theme.SectionTitle});
        foreach(var e in body)if(e!=null)s.Children.Add(e);
        return s;
    }
    // A feature's block on the dashboard (a sunken panel) or in the companion
    // (no box of its own: the companion is already a card, and cards never nest).
    public static FrameworkElement Card(UIElement child,Palette palette=null){
        var p=Of(palette);
        if(p==Theme.Float && Theme.Float!=Theme.Desk)return new Border{Child=child,Margin=Theme.CardResult};
        return new Border{Child=child,Background=p.PaperSunken,CornerRadius=Theme.RadiusField,Padding=Theme.CardPad,Margin=Theme.HostGap};
    }
}
