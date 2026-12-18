using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;

// Build the strip in absolute instants. Spring gaps disappear, autumn hours
// occur twice, and both ends of the half-hour have their own UTC offsets.
sealed class TimeQuestion {
    static readonly Dictionary<string,string[]> Cities=new Dictionary<string,string[]>(StringComparer.OrdinalIgnoreCase){
        {"Berlin",new[]{"w. europe standard time","europe/berlin"}},
        {"London",new[]{"gmt standard time","europe/london"}},
        {"Paris",new[]{"romance standard time","europe/paris"}},
        {"new york",new[]{"eastern standard time","america/new_york"}},
        {"Chicago",new[]{"central standard time","america/chicago"}},
        {"Denver",new[]{"mountain standard time","america/denver"}},
        {"los angeles",new[]{"pacific standard time","america/los_angeles"}},
        {"Tokyo",new[]{"tokyo standard time","asia/tokyo"}},
        {"Singapore",new[]{"singapore standard time","asia/singapore"}},
        {"Sydney",new[]{"aus eastern standard time","australia/sydney"}},
        {"Mumbai",new[]{"india standard time","asia/kolkata"}},
        {"Dubai",new[]{"arabian standard time","asia/dubai"}}
    };
    public static string Options {get{return String.Join(", ",Cities.Keys.Select(Title));}}
    public static string Title(string key){return CultureInfo.InvariantCulture.TextInfo.ToTitleCase(key.ToLowerInvariant());}
    static TimeZoneInfo Zone(string city){
        string[] ids;
        if(!Cities.TryGetValue(city,out ids))throw new FormatException("Choose a city from this list. "+Options);
        var zone=TimeZoneInfo.GetSystemTimeZones().FirstOrDefault(z=>ids.Contains(z.Id,StringComparer.OrdinalIgnoreCase));
        if(zone==null)throw new FormatException("This time zone is unavailable on this PC.");
        return zone;
    }
    static Match Request(string text){
        return Regex.Match(text??"",@"\Afind a time (?:that (?:still )?works )?for ([a-z ]{2,45})[.?]?\z",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
    }
    public static bool Accepts(string text){return Request(text).Success;}
    public readonly TimeZoneInfo First,Second;
    public readonly string Left,Right;
    public DateTime Day {get;private set;}
    readonly List<DateTimeOffset> starts=new List<DateTimeOffset>();
    public int Count {get{return starts.Count;}}
    public DateTimeOffset Start(int index){return starts[index];}
    public TimeQuestion(string question){
        var match=Request(question);
        if(!match.Success)throw new FormatException("Name one or two cities.");
        var cities=Regex.Split(match.Groups[1].Value.Trim(),@" +and +",RegexOptions.CultureInvariant|RegexOptions.IgnoreCase);
        if(cities.Length>2)throw new FormatException("Choose two cities.");
        First=cities.Length==1?TimeZoneInfo.Local:Zone(cities[0]);
        Second=Zone(cities.Last());
        Left=cities.Length==1?"This PC":Title(cities[0]);Right=Title(cities.Last());
        Choose(TimeZoneInfo.ConvertTime(DateTimeOffset.UtcNow,First).Date.AddDays(1));
    }
    public void Choose(DateTime day){
        Day=DateTime.SpecifyKind(day.Date,DateTimeKind.Unspecified);
        starts.Clear();
        var midnight=new DateTimeOffset(Day,TimeSpan.Zero);
        for(int quarter=-56;quarter<152;quarter++){
            var utc=midnight.AddMinutes(quarter*15);
            if(TimeZoneInfo.ConvertTime(utc,First).Date==Day)starts.Add(utc);
        }
        if(Count==0)throw new FormatException("That date is unavailable.");
    }
    static bool Within(DateTimeOffset instant,TimeZoneInfo zone){
        var a=TimeZoneInfo.ConvertTime(instant,zone);
        var b=TimeZoneInfo.ConvertTime(instant.AddMinutes(30),zone);
        return a.Date==b.Date && a.Hour>=9 && b.TimeOfDay<=TimeSpan.FromHours(17);
    }
    public bool Shared(int i){return Within(Start(i),First) && Within(Start(i),Second);}
    public int Preferred(){
        int first=starts.FindIndex(t=>Within(t,First) && Within(t,Second));
        return first<0?starts.FindIndex(t=>Within(t,First)):first;
    }
    public string Range(int index,TimeZoneInfo zone){
        var a=TimeZoneInfo.ConvertTime(Start(index),zone);
        var b=TimeZoneInfo.ConvertTime(Start(index).AddMinutes(30),zone);
        return a.ToString("ddd d MMM yyyy · HH:mm zzz")+" → "+b.ToString(a.Date==b.Date?"HH:mm zzz":"ddd d MMM yyyy · HH:mm zzz");
    }
    static string Stamp(DateTimeOffset t){return t.UtcDateTime.ToString("yyyyMMdd'T'HHmmss'Z'",CultureInfo.InvariantCulture);}
    public string Draft(int index){
        return String.Join("\r\n",new[]{"BEGIN:VCALENDAR","VERSION:2.0","PRODID:-//Jump Master//meeting draft//EN","BEGIN:VEVENT",
            "UID:"+Guid.NewGuid().ToString("N")+"@jump-master.local","DTSTAMP:"+Stamp(DateTimeOffset.UtcNow),
            "DTSTART:"+Stamp(Start(index)),"DTEND:"+Stamp(Start(index).AddMinutes(30)),
            "SUMMARY:meeting","STATUS:TENTATIVE","END:VEVENT","END:VCALENDAR",""});
    }
    public void Save(string path,int index){
        if(!String.Equals(Path.GetExtension(path),".ics",StringComparison.OrdinalIgnoreCase) ||
            Path.GetFileName(path).Contains(":"))throw new IOException();
        var bytes=Encoding.ASCII.GetBytes(Draft(index));
        using(var file=new FileStream(path,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None)){
            file.Write(bytes,0,bytes.Length);file.Flush(true);file.Position=0;
            using(var reader=new BinaryReader(file)){
                if(file.Length!=bytes.Length || !bytes.SequenceEqual(reader.ReadBytes(bytes.Length)))throw new IOException();
            }
        }
    }
}
