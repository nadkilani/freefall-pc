using System;
using System.Collections.Generic;
using System.Linq;

static class ChartCommand {
    public enum Intent { Unknown, Remove, Share, Explain, Discard, Move, Shorten, Expand, Guide }
    // No command can approve an edit, export, or start presenting.
    static readonly Dictionary<string,Intent> commands=new Dictionary<string,Intent>(StringComparer.OrdinalIgnoreCase){
        {"show me how to do that",Intent.Guide},
        {"remove school visits",Intent.Remove},
        {"keep half",Intent.Share},
        {"what would that look like at half",Intent.Share},
        {"keep the groups just explain the spike",Intent.Explain},
        {"keep the numbers just explain the spike",Intent.Explain},
        {"keep them just explain the spike",Intent.Explain},
        {"keep them and explain",Intent.Explain},
        {"wait keep the numbers just explain the spike",Intent.Explain},
        {"wait keep the groups just explain the spike",Intent.Explain},
        {"remove the included count",Intent.Remove},
        {"make it shorter",Intent.Shorten},
        {"show details",Intent.Expand},
        {"next row",Intent.Move},
        {"previous row",Intent.Move},
        {"wait",Intent.Discard},
        {"explain the spike",Intent.Explain},
        {"wait keep them just explain the spike",Intent.Explain},
        {"discard preview",Intent.Discard},
        {"stop",Intent.Discard}
    };
    public static string[] Words {get{return commands.Keys.ToArray();}}
    public static string Normalize(string text){
        return String.Join(" ",text.Split(
            new[]{' ','.',',','?','!','\t','\n','\r'},StringSplitOptions.RemoveEmptyEntries));
    }
    public static Intent Parse(string text){
        string normalized=Normalize(text);
        Intent intent;
        return commands.TryGetValue(normalized,out intent)?intent:Intent.Unknown;
    }
}
