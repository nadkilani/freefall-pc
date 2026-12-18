using System;
using System.Collections.Generic;
using System.Linq;

static class ChartCommand {
    public enum Intent { Unknown, Remove, Half, Explain, Discard }
    // No command can approve an edit, export, or start presenting.
    static readonly Dictionary<string,Intent> commands=new Dictionary<string,Intent>(StringComparer.OrdinalIgnoreCase){
        {"remove school visits",Intent.Remove},
        {"keep half",Intent.Half},
        {"keep them and explain",Intent.Explain},
        {"explain the spike",Intent.Explain},
        {"wait keep them just explain the spike",Intent.Explain},
        {"discard preview",Intent.Discard},
        {"stop",Intent.Discard}
    };
    public static string[] Words {get{return commands.Keys.ToArray();}}
    public static Intent Parse(string text){
        string normalized=String.Join(" ",text.Split(
            new[]{' ','.',',','?','!','\t','\n','\r'},StringSplitOptions.RemoveEmptyEntries));
        Intent intent;
        return commands.TryGetValue(normalized,out intent)?intent:Intent.Unknown;
    }
}
