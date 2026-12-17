using System;
using System.Collections.Generic;
using System.Reflection;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Effects;

// The only place a colour, font, font size, spacing value, corner radius,
// border thickness or shadow is written (pc/tests/test_tokens.py checks it).
// Tokens are named by job, not by value. Two palettes are in use at once:
// Theme.Desk for the main window (dark) and Theme.Float for the companion and
// the screen marks (light). Main.xaml reads the Desk palette and the type,
// radius and font tokens as resources (Install); code reads Theme.Desk.X.
// See pc/ARCHITECTURE.md, "Looks and words".

// One set of brushes. Every palette fills every token; a token a surface does
// not use today still gets a value that fits that palette.
sealed class Palette {
    public readonly string Name;
    public Palette(string name){Name=name;}

    // Surfaces
    public SolidColorBrush Paper, PaperRaised, PaperSunken, PaperMenu, Field, Line, LineRaised;
    // Text, from strongest to faintest
    public SolidColorBrush Ink, InkBody, InkField, InkBright, InkDialog, InkMenu,
        InkMuted, InkSubtle, InkStatus, InkNote, InkQuiet, InkKey, InkFootnote, InkHint;
    // Controls
    public SolidColorBrush Control, InkControl, ControlOn, InkControlOn, InkControlOff, InkCheck, InkChoice, InkChoiceGlyph, Caret;
    // The one main action (a filled button), and Stop while a task runs
    public SolidColorBrush Strong, InkOnStrong, Halt, InkOnHalt;
    // Meaning
    public SolidColorBrush Accent, AccentSoft, InkAccentSoft, Brand, BrandSub, InkLabel, InkQuote, Danger, Recording;
    // Drawing: the home waves, the companion orb and the screen marks
    public SolidColorBrush Wave1, Wave2, OrbGlow, OrbCoreLight, OrbCoreMid, OrbCoreDeep, OrbLobeLight, OrbLobeMid, OrbLobeDeep, OrbEdge,
        MarkRing, MarkFill, MarkArrow, MarkInk, MarkPaper;

    // Every token by name, for resources and for a palette built from another.
    public IEnumerable<KeyValuePair<string,SolidColorBrush>> Tokens(){
        foreach(var f in typeof(Palette).GetFields(BindingFlags.Public|BindingFlags.Instance))
            if(f.FieldType==typeof(SolidColorBrush))
                yield return new KeyValuePair<string,SolidColorBrush>(f.Name,(SolidColorBrush)f.GetValue(this));
    }
    public void Set(string token,Color color){
        typeof(Palette).GetField(token).SetValue(this,Theme.Brush(color));
    }
    // Throws when a palette left a token empty: a new token needs a value everywhere.
    public Palette Checked(){
        foreach(var t in Tokens()) if(t.Value==null) throw new InvalidOperationException("Palette "+Name+" has no "+t.Key);
        return this;
    }
}

sealed class TextStyle {
    public readonly FontFamily Family;
    public readonly double Size;
    public readonly FontWeight Weight;
    public TextStyle(FontFamily family,double size,FontWeight weight){Family=family;Size=size;Weight=weight;}
    public T Apply<T>(T text) where T:System.Windows.Controls.Control{
        text.FontFamily=Family;text.FontSize=Size;text.FontWeight=Weight;return text;
    }
    public System.Windows.Controls.TextBlock Apply(System.Windows.Controls.TextBlock text){
        text.FontFamily=Family;text.FontSize=Size;text.FontWeight=Weight;return text;
    }
}

static class Theme {
    // ---- palettes
    public static Palette Desk, Float;

    // Which palettes start. "default": today's dark window and light companion.
    // "system": Windows high contrast colours (SystemColors) for both. A later
    // change can pick by the Windows light/dark setting or SystemParameters.HighContrast here.
    public static Func<string> Startup=delegate{return "default";};

    public static void Select(string name){
        if(name=="system"){Desk=FromSystem("system");Float=Desk;}
        else{Desk=Dark();Float=Light();}
    }

    public static SolidColorBrush Brush(Color c){var b=new SolidColorBrush(c);b.Freeze();return b;}
    static SolidColorBrush Hex(string hex){return Brush((Color)ColorConverter.ConvertFromString(hex));}

    static Palette Dark(){
        var p=new Palette("dark");
        p.Paper=Hex("#101317");p.PaperRaised=Hex("#1A1F26");p.PaperSunken=Hex("#151A20");p.PaperMenu=Hex("#FFFFFF");p.Field=Hex("#1C222A");
        p.Line=Hex("#37404C");p.LineRaised=Hex("#3A4853");
        p.Ink=Hex("#F3F5F6");p.InkBody=Hex("#CBD5DF");p.InkField=Hex("#F1F6FA");p.InkBright=Hex("#FFFFFF");p.InkDialog=Hex("#D5DFE7");
        p.InkMenu=Hex("#121820");p.InkMuted=Hex("#ABB7C1");p.InkSubtle=Hex("#A7B5C1");p.InkStatus=Hex("#AFBEC7");p.InkNote=Hex("#B2BFC8");
        p.InkQuiet=Hex("#B4BFC9");p.InkKey=Hex("#99A6B1");p.InkFootnote=Hex("#93A2AF");p.InkHint=Hex("#86929F");
        p.Control=Hex("#232931");p.InkControl=Hex("#E0E6EA");p.ControlOn=Hex("#24413E");p.InkControlOn=Hex("#8AF7DF");p.InkControlOff=Hex("#CFD6DF");
        p.InkCheck=Hex("#E2E7EB");p.InkChoice=Hex("#F0F3F7");p.InkChoiceGlyph=Hex("#C1D1D8");p.Caret=Hex("#70F4DC");
        p.Strong=Hex("#78EBD5");p.InkOnStrong=Hex("#0F2927");p.Halt=Hex("#FFAC98");p.InkOnHalt=Hex("#0F2927");
        p.Accent=Hex("#78EBD5");p.AccentSoft=Hex("#1B302D");p.InkAccentSoft=Hex("#8CE8D6");p.Brand=Hex("#73EBD4");p.BrandSub=Hex("#80DECF");
        p.InkLabel=Hex("#75DECA");p.InkQuote=Hex("#84ECD8");p.Danger=Hex("#FFAC98");p.Recording=Hex("#AA404E");
        Drawing(p);
        return p.Checked();
    }
    static Palette Light(){
        var p=new Palette("light");
        p.Paper=Hex("#F6F7FAFE");p.PaperRaised=Hex("#FFFFFF");p.PaperSunken=Hex("#F6F7FAFE");p.PaperMenu=Hex("#FFFFFF");p.Field=Hex("#FFFFFF");
        p.Line=Hex("#DCE4EF");p.LineRaised=Hex("#FAFFFFFF");
        p.Ink=Hex("#101923");p.InkBody=Hex("#253446");p.InkField=Hex("#121C2C");p.InkBright=Hex("#121C2C");p.InkDialog=Hex("#253446");
        p.InkMenu=Hex("#121820");p.InkMuted=Hex("#586574");p.InkSubtle=Hex("#607286");p.InkStatus=Hex("#586574");p.InkNote=Hex("#586574");
        p.InkQuiet=Hex("#607286");p.InkKey=Hex("#607286");p.InkFootnote=Hex("#607286");p.InkHint=Hex("#657184");
        p.Control=Hex("#EEF2F7");p.InkControl=Hex("#222B37");p.ControlOn=Hex("#DDE7F3");p.InkControlOn=Hex("#101923");p.InkControlOff=Hex("#222B37");
        p.InkCheck=Hex("#222B37");p.InkChoice=Hex("#121C2C");p.InkChoiceGlyph=Hex("#586574");p.Caret=Hex("#006899");
        p.Strong=Hex("#142333");p.InkOnStrong=Hex("#FFFFFF");p.Halt=Hex("#161B22");p.InkOnHalt=Hex("#FFFFFF");
        p.Accent=Hex("#006899");p.AccentSoft=Hex("#DDE7F3");p.InkAccentSoft=Hex("#142333");p.Brand=Hex("#1170E7");p.BrandSub=Hex("#006899");
        p.InkLabel=Hex("#006899");p.InkQuote=Hex("#142333");p.Danger=Hex("#9F3628");p.Recording=Hex("#F7C7C5");
        Drawing(p);
        return p.Checked();
    }
    // The waves, orb and marks draw over any background: the same in both palettes.
    static void Drawing(Palette p){
        p.Wave1=Hex("#AC58EACF");p.Wave2=Hex("#B06396FF");
        p.OrbGlow=Hex("#579EF7FF");p.OrbCoreLight=Hex("#ECFFFF");p.OrbCoreMid=Hex("#65E3FF");p.OrbCoreDeep=Hex("#1170E7");
        p.OrbLobeLight=Hex("#A3FFFFFF");p.OrbLobeMid=Hex("#8816CCFA");p.OrbLobeDeep=Hex("#AC0545D7");p.OrbEdge=Hex("#85EEFFFF");
        p.MarkRing=Hex("#33DEFF");p.MarkFill=Hex("#331BC9FA");p.MarkArrow=Hex("#51E2FF");p.MarkInk=Hex("#152434");p.MarkPaper=Hex("#F4FFFFFF");
    }
    // High contrast: every token from SystemColors, so Windows contrast themes apply.
    static Palette FromSystem(string name){
        var p=new Palette(name);
        foreach(var f in typeof(Palette).GetFields(BindingFlags.Public|BindingFlags.Instance))
            if(f.FieldType==typeof(SolidColorBrush))f.SetValue(p,Brush(SystemColors.WindowTextColor));
        foreach(var token in new[]{"Paper","PaperRaised","PaperSunken","PaperMenu","Field","MarkPaper","MarkFill","OrbGlow"})p.Set(token,SystemColors.WindowColor);
        foreach(var token in new[]{"Control","ControlOn","AccentSoft","Recording"})p.Set(token,SystemColors.ControlColor);
        foreach(var token in new[]{"InkControl","InkControlOn","InkControlOff","InkAccentSoft","InkCheck","InkChoice"})p.Set(token,SystemColors.ControlTextColor);
        foreach(var token in new[]{"Strong","Halt","Accent","Brand","Danger","MarkRing","MarkArrow","Wave1","Wave2"})p.Set(token,SystemColors.HighlightColor);
        foreach(var token in new[]{"InkOnStrong","InkOnHalt"})p.Set(token,SystemColors.HighlightTextColor);
        foreach(var token in new[]{"Line","LineRaised"})p.Set(token,SystemColors.ActiveBorderColor);
        foreach(var token in new[]{"InkMuted","InkSubtle","InkStatus","InkNote","InkQuiet","InkKey","InkFootnote","InkHint"})p.Set(token,SystemColors.GrayTextColor);
        return p.Checked();
    }

    // ---- type
    public static readonly FontFamily Text=new FontFamily("Segoe UI");
    public static readonly FontFamily Glyphs=new FontFamily("Segoe MDL2 Assets");
    public static readonly FontFamily Code=new FontFamily("Consolas");
    // Sizes by job, largest first.
    public const double SizeDisplay=29, SizeTitle=26, SizeHeading=21, SizeLead=18, SizeGlyphLarge=17,
        SizeSubhead=16, SizeGlyph=15, SizeBody=14, SizeSmall=13, SizeCaption=12, SizeTiny=11;
    public static readonly TextStyle Title=new TextStyle(Text,SizeTitle,FontWeights.SemiBold);
    public static readonly TextStyle Heading=new TextStyle(Text,SizeHeading,FontWeights.SemiBold);
    public static readonly TextStyle Body=new TextStyle(Text,SizeBody,FontWeights.Normal);
    public static readonly TextStyle Label=new TextStyle(Text,SizeBody,FontWeights.SemiBold);
    public static readonly TextStyle Entry=new TextStyle(Text,SizeSubhead,FontWeights.Normal);
    public static readonly TextStyle Small=new TextStyle(Text,SizeSmall,FontWeights.Normal);
    public static readonly TextStyle Caption=new TextStyle(Text,SizeCaption,FontWeights.Normal);
    public static readonly TextStyle Tiny=new TextStyle(Text,SizeTiny,FontWeights.Normal);
    public static readonly TextStyle Mono=new TextStyle(Code,SizeSmall,FontWeights.Normal);
    public const double FeedLineHeight=21;

    // ---- spacing scale and radii
    public const double S1=4, S2=8, S3=12, S4=16, S6=24, S8=32;
    public static readonly CornerRadius RadiusMenu=new CornerRadius(6), RadiusControl=new CornerRadius(9),
        RadiusNote=new CornerRadius(10), RadiusField=new CornerRadius(12), RadiusPanel=new CornerRadius(16), RadiusCard=new CornerRadius(19);
    public static readonly Thickness Hairline=new Thickness(1), NoBorder=new Thickness(0);

    // ---- named layout values (today's exact spacing; prefer the scale for new work)
    public static readonly Thickness
        FeedRow=new Thickness(1,4,0,4),
        DialogPad=new Thickness(22), DialogQuote=new Thickness(0,14,0,0), DialogBody=new Thickness(0,16,0,20),
        ButtonGap=new Thickness(0,0,10,0), DialogAction=new Thickness(14,10,14,10),
        ToolPad=new Thickness(8,7,8,7), HaltPad=new Thickness(6,3,6,4), ToolGap=new Thickness(2),
        OrbStack=new Thickness(12,4,12,16), CaptionRow=new Thickness(6,2,6,2), CaptionText=new Thickness(8,0,4,0),
        CardBody=new Thickness(13,2,13,11), CardResult=new Thickness(6,3,6,10), DraftPad=new Thickness(7),
        DraftHint=new Thickness(10,0,0,0), ShellPad=new Thickness(4), CardOptions=new Thickness(0,6,0,0), CardFoot=new Thickness(0,2,0,0),
        NotePad=new Thickness(10,6,10,6),
        SectionTitle=new Thickness(0,12,0,6), SectionFirst=new Thickness(0,0,0,6), FieldGap=new Thickness(0,12,0,6),
        // Main.xaml
        ButtonPad=new Thickness(14,9,14,9), FieldPad=new Thickness(9,7,9,7), ToggleGap=new Thickness(0,9,0,9), MenuItemPad=new Thickness(10,7,10,7),
        ChoiceGlyphPad=new Thickness(12), ChoiceTextPad=new Thickness(13,0,36,0), MenuPad=new Thickness(4),
        WindowPad=new Thickness(30,18,30,22), BrandGap=new Thickness(10,0,0,0), BrandSubGap=new Thickness(6,4,0,0),
        HeaderGap=new Thickness(8,0,0,0), HeaderGapEnd=new Thickness(0,0,8,0), SubGap=new Thickness(0,5,0,0),
        PromptPad=new Thickness(16,12,16,12), PromptTextPad=new Thickness(1,2,1,2), PromptHintGap=new Thickness(3,3,0,0),
        HotkeyGap=new Thickness(11,0,11,0), MainActionPad=new Thickness(20,11,20,11), KeyHintGap=new Thickness(0,0,14,0),
        ModeGap=new Thickness(6,0,6,0), ScopeGap=new Thickness(22,0,6,0), ActivityHeaderGap=new Thickness(0,24,0,10),
        QuietPad=new Thickness(8,3,8,3), DotGap=new Thickness(2,0,8,0), PageGap=new Thickness(0,18,0,0),
        TitleGap=new Thickness(0,0,0,14), ActionsRow=new Thickness(0,10,0,8),
        NoteGap=new Thickness(0,8,0,10), NoteLast=new Thickness(0,8,0,0), HostGap=new Thickness(0,14,0,0), CardPad=new Thickness(15,9,15,9);
    public const double AreaHeight=60, ChoiceHeight=38, NoteMinHeight=38, FeedLabelWidth=86, CompanionWidth=480, CardWidth=402, CaptionMax=303, ResultMax=104, DraftMax=103;

    // ---- shadow
    public static Effect CardShadow(){
        var e=new DropShadowEffect{BlurRadius=14,ShadowDepth=3,Opacity=.23};e.Freeze();return e;
    }
    public static Effect OrbBlur(){var e=new BlurEffect{Radius=10};e.Freeze();return e;}

    // Main.xaml reads these: brushes of the Desk palette by token name, sizes
    // as Size*, radii as Radius*, every Thickness by its name, fonts as FontText and FontGlyphs.
    public static void Install(ResourceDictionary r){
        if(Desk==null)Select(Startup());
        foreach(var t in Desk.Tokens())r[t.Key]=t.Value;
        foreach(var f in typeof(Theme).GetFields(BindingFlags.Public|BindingFlags.Static)){
            if(f.FieldType==typeof(double) && f.Name.StartsWith("Size"))r[f.Name]=(double)f.GetValue(null);
            if(f.FieldType==typeof(CornerRadius) || f.FieldType==typeof(Thickness))r[f.Name]=f.GetValue(null);
        }
        r["FontText"]=Text;r["FontGlyphs"]=Glyphs;
    }
}
