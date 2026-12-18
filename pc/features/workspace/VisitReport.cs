using System;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Net;
using System.Text;

// Import only the displayed numbers a person pastes. No formulas, paths,
// arbitrary headers or workbook links enter the chart or the output file.
static class VisitReport {
    public const int Limit=4096;
    public static VisitWeek Read(string text){
        if(text.Length>=Limit)throw new FormatException("Paste just the seven rows.");
        var lines=text.Replace("\r\n","\n").TrimEnd('\n').Split('\n');
        if(lines.Length!=VisitWeek.Days)throw new FormatException("Use seven rows in weekday order without a heading.");
        var totals=new int[VisitWeek.Days];var groups=new int[VisitWeek.Days];
        for(int i=0;i<lines.Length;i++){
            var cells=lines[i].Split('\t');
            var weekday=(DayOfWeek)((i+1)%VisitWeek.Days);
            string expected=VisitWeek.Day(i);
            if(cells.Length!=3 || !new[]{expected,weekday.ToString(),weekday.ToString().Substring(0,3),
                CultureInfo.CurrentCulture.DateTimeFormat.GetAbbreviatedDayName(weekday)}
                .Contains(cells[0].Trim(),StringComparer.OrdinalIgnoreCase))
                throw new FormatException(String.Format("Row {0} needs {1} and two counts separated by tabs.",i+1,expected));
            if(!Int32.TryParse(cells[1].Trim(),NumberStyles.None,CultureInfo.InvariantCulture,out totals[i]) ||
               !Int32.TryParse(cells[2].Trim(),NumberStyles.None,CultureInfo.InvariantCulture,out groups[i]) ||
               groups[i]>totals[i])
                throw new FormatException(String.Format("Check row {0}. Use whole counts without separators. School visits cannot exceed the total.",i+1));
        }
        return new VisitWeek(totals,groups);
    }

    // Static output. The only data in the report are the visible totals
    // and approved caption. Nothing from the input editor is interpolated.
    public static string Render(VisitWeek week,int day,int? baseline=null,bool brief=false){
        var html=new StringBuilder("<!doctype html><html lang='en'><meta charset='utf-8'>"+
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"+
            "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'\">"+
            "<title>Gallery visits</title><main><h1>Gallery visits</h1><figure>");
        html.Append("<svg width='100%' viewBox='0 0 700 230' role='img' aria-label='Visits in weekday order. Totals follow the chart.'><polyline fill='none' stroke='currentColor' stroke-width='2' points='");
        double max=Math.Max(1,Enumerable.Range(0,VisitWeek.Days).Select(week.Total).Max());
        for(int i=0;i<VisitWeek.Days;i++)
            html.AppendFormat(CultureInfo.InvariantCulture,"{0},{1:0.##} ",50+i*100,195-175.0*week.Total(i)/max);
        html.Append("'/>");
        for(int i=0;i<VisitWeek.Days;i++)
            html.AppendFormat(CultureInfo.InvariantCulture,"<text text-anchor='middle' x='{0}' y='222'>{1}</text>",50+i*100,((DayOfWeek)((i+1)%7)).ToString().Substring(0,3));
        html.Append("</svg><figcaption>").Append(WebUtility.HtmlEncode(new CountTable(week).Caption(day,baseline,brief))).Append("</figcaption></figure>");
        html.Append("<table><thead><tr><th>Day</th><th>Visits</th></tr></thead><tbody>");
        for(int i=0;i<VisitWeek.Days;i++)
            html.Append("<tr><th scope='row'>").Append(WebUtility.HtmlEncode(VisitWeek.Day(i))).Append("</th><td>")
                .Append(week.Total(i).ToString("N0")).Append("</td></tr>");
        return html.Append("</tbody></table></main></html>").ToString();
    }

    public static void SaveNew(string path,VisitWeek week,int day,int? baseline=null,bool brief=false){
        if(!String.Equals(Path.GetExtension(path),".html",StringComparison.OrdinalIgnoreCase))throw new IOException();
        byte[] bytes=Encoding.UTF8.GetBytes(Render(week,day,baseline,brief));
        using(var file=new FileStream(path,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None)){
            file.Write(bytes,0,bytes.Length);
            file.Flush(true);
            file.Position=0;
            foreach(byte expected in bytes)if(file.ReadByte()!=expected)throw new IOException();
            if(file.ReadByte()!=-1)throw new IOException();
        }
    }
}
