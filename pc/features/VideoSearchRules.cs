using System;
using System.Globalization;
using System.Text.RegularExpressions;

// Times for the video moment search (#16): what the person types in the search
// dialog, and how a found moment is said. Plain C#: pc/tests/test_usage.py builds
// it for .NET 8 with the cases in pc/check/meter. The window side is VideoSearch.cs.
static class VideoTimes {
    // Seconds from "1:30", "01:02:03" or "45" (seconds); -1 for empty; -2 when it is not a time.
    public static double Parse(string text){
        var t=(text??"").Trim();
        if(t.Length==0)return -1;
        var m=Regex.Match(t,@"^(?:(?:(\d{1,2}):)?(\d{1,2}):)?(\d{1,2})$");
        if(!m.Success)return -2;
        int h=m.Groups[1].Success?Int32.Parse(m.Groups[1].Value,CultureInfo.InvariantCulture):0;
        int min=m.Groups[2].Success?Int32.Parse(m.Groups[2].Value,CultureInfo.InvariantCulture):0;
        int s=Int32.Parse(m.Groups[3].Value,CultureInfo.InvariantCulture);
        if(m.Groups[2].Success && s>=60)return -2;
        if(m.Groups[1].Success && min>=60)return -2;
        return h*3600+min*60+s;
    }
    // 0:24, 10:05, 1:02:03 (the worker's own clock(), video_search.py).
    public static string Say(double seconds){
        int s=(int)Math.Round(Math.Max(0,seconds),MidpointRounding.AwayFromZero);
        return s>=3600?String.Format(CultureInfo.InvariantCulture,"{0}:{1:00}:{2:00}",s/3600,s/60%60,s%60)
            :String.Format(CultureInfo.InvariantCulture,"{0}:{1:00}",s/60,s%60);
    }
    // An error for the dialog, or null. from/to: Parse results.
    public static string Check(string what,double from,double to){
        if(String.IsNullOrWhiteSpace(what))return "Describe what to find.";
        if(what.Length>300)return "Describe what to find in up to 300 characters.";
        if(from==-2 || to==-2)return "Enter the time range as minutes and seconds, like 1:30.";
        if(from>=0 && to>=0 && to-from<1)return "End the time range after it starts.";
        if(from>6*3600 || to>6*3600)return "Enter a time within 6 hours.";
        return null;
    }
}
